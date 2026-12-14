"""Clientes no ERP (RF064), com privacidade por padrão (LGPD art. 6º: necessidade e minimização).

- A listagem mostra CPF, e-mail e telefone MASCARADOS.
- Dados completos de contato e endereço só aparecem enquanto o cliente tem pedido EM ANDAMENTO
  (é quando a equipe precisa deles para nota fiscal e entrega, RF064.2).
- O CPF completo exige uma ação explícita ("revelar"), só com pedido em andamento, e cada
  revelação fica na auditoria com quem viu e quando (RF064.2.1).
"""

import secrets
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Count, Max, Q, Sum
from django.utils import timezone

from apps.modules.coupons.models import Coupon
from apps.shared.core.emails import enviar_email, nome_da_loja, url_da_loja

from .models import ConfiguracaoClientes

STATUS_VENDIDOS = ["payment_confirmed", "in_production", "ready_to_ship", "shipped", "delivered"]
# Pedido "em andamento": pago e ainda não entregue (é quando a equipe precisa dos dados)
STATUS_EM_ANDAMENTO = ["payment_confirmed", "in_production", "ready_to_ship", "shipped"]


class ErroClientes(Exception):
    pass


# ------------------------------------------------------------------ máscaras


def mascarar_cpf(cpf):
    d = "".join(c for c in (cpf or "") if c.isdigit())
    return f"***.{d[3:6]}.{d[6:9]}-**" if len(d) == 11 else "***"


def mascarar_email(email):
    if not email or "@" not in email:
        return ""
    nome, dominio = email.split("@", 1)
    return f"{nome[:2]}***@{dominio}"


def mascarar_telefone(telefone):
    d = "".join(c for c in (telefone or "") if c.isdigit())
    return f"(**) *****-{d[-4:]}" if len(d) >= 8 else ""


# ------------------------------------------------------------------ consultas


def clientes():
    """Clientes da loja: usuários ativos que NÃO são da equipe."""
    return (
        get_user_model()
        .objects.filter(is_active=True, master_profile__isnull=True, employee_profile__isnull=True)
        .exclude(email="consumidor-final@balcao.invalid")  # conta genérica do balcão
        .annotate(
            pedidos=Count("orders", filter=Q(orders__status__in=STATUS_VENDIDOS), distinct=True),
            total_gasto=Sum("orders__total_price", filter=Q(orders__status__in=STATUS_VENDIDOS)),
            ultimo_pedido=Max("orders__created_at"),
        )
    )


def buscar(termo):
    qs = clientes()
    termo = (termo or "").strip()
    if termo:
        digitos = "".join(c for c in termo if c.isdigit())
        filtro = Q(name__icontains=termo) | Q(surname__icontains=termo) | Q(email__icontains=termo)
        if len(digitos) >= 3:
            filtro |= Q(cpf__contains=digitos)
        qs = qs.filter(filtro)
    return qs.order_by("-ultimo_pedido", "name")


def ids_recorrentes():
    config = ConfiguracaoClientes.atual()
    desde = timezone.now() - timedelta(days=config.dias)
    return set(
        clientes()
        .annotate(
            recentes=Count(
                "orders", filter=Q(orders__status__in=STATUS_VENDIDOS, orders__created_at__gte=desde), distinct=True
            )
        )
        .filter(recentes__gte=config.pedidos_minimos)
        .values_list("pk", flat=True)
    )


def indicadores(dias=30):
    """RF064.5: total de clientes, novos no período e recorrentes."""
    desde = timezone.now() - timedelta(days=dias)
    config = ConfiguracaoClientes.atual()
    return {
        "total": clientes().count(),
        "novos": clientes().filter(created_at__gte=desde).count(),
        "recorrentes": len(ids_recorrentes()),
        "regra_recorrente": {"pedidos_minimos": config.pedidos_minimos, "dias": config.dias},
        "dias": dias,
    }


def tem_pedido_em_andamento(cliente):
    return cliente.orders.filter(status__in=STATUS_EM_ANDAMENTO).exists()


def perfil(cliente):
    """RF064.3: perfil em seções (contato, pedidos, avaliações, carrinho, pagamentos, cupons)."""
    from apps.modules.payments.models import Payment
    from apps.shared.users.lgpd import aceita_marketing

    andamento = tem_pedido_em_andamento(cliente)
    pedidos = cliente.orders.order_by("-created_at")
    carrinho = cliente.carts.filter(status="active").first()
    vendidos = pedidos.filter(status__in=STATUS_VENDIDOS)
    return {
        "id": cliente.pk,
        "nome": cliente.get_full_name(),
        "recorrente": cliente.pk in ids_recorrentes(),
        "cliente_desde": cliente.created_at,
        "email_confirmado": cliente.email_verified_at is not None,
        "aceita_ofertas": aceita_marketing(cliente),
        "pedido_em_andamento": andamento,
        "contato": {
            # Dados completos só com pedido em andamento (nota fiscal e entrega)
            "email": cliente.email if andamento else mascarar_email(cliente.email),
            "telefone": (cliente.phone_number or "") if andamento else mascarar_telefone(cliente.phone_number),
            "cpf": mascarar_cpf(cliente.cpf),  # o completo só pela ação "revelar"
            "enderecos": ([_endereco(e) for e in cliente.addresses.all()] if andamento else []),
        },
        "resumo": {
            "pedidos": vendidos.count(),
            "total_gasto": str(vendidos.aggregate(t=Sum("total_price"))["t"] or Decimal("0.00")),
            "cancelados": pedidos.filter(status="canceled").count(),
            "itens_no_carrinho": carrinho.items.count() if carrinho else 0,
            "pagamentos_recusados": Payment.objects.filter(order__user=cliente, status="rejected").count(),
            "cupons_usados": cliente.coupon_usages.count(),
        },
        "pedidos": [
            {"id": p.id, "data": p.created_at, "status": p.get_status_display(), "total": str(p.total_price)}
            for p in pedidos[:50]
        ],
        "avaliacoes": [
            {"produto": r.product.name, "nota": r.rating, "status": r.get_status_display(), "data": r.created_at}
            for r in cliente.reviews.select_related("product")[:20]
        ],
    }


def _endereco(e):
    complemento = f" {e.complement}" if e.complement else ""
    return f"{e.street}, {e.number}{complemento} - {e.district}, {e.city}/{e.state} - CEP {e.cep}"


def revelar_cpf(cliente):
    """RF064.2.1: CPF completo, só com pedido em andamento (a view registra quem viu)."""
    if not tem_pedido_em_andamento(cliente):
        raise ErroClientes("O CPF completo só pode ser visto enquanto o cliente tiver um pedido em andamento.")
    return cliente.cpf


def criar_cupom_exclusivo(cliente, tipo, valor, dias_validade=30, descricao=""):
    """RF064.4: cupom que só este cliente consegue usar (ex.: compensação por um atraso)."""
    if tipo not in (Coupon.PORCENTAGEM, Coupon.VALOR_FIXO, Coupon.FRETE_GRATIS):
        raise ErroClientes("Tipo de cupom inválido.")
    valor = Decimal(str(valor or 0))
    if tipo == Coupon.PORCENTAGEM and not (0 < valor <= 100):
        raise ErroClientes("A porcentagem deve estar entre 0 e 100.")
    if tipo == Coupon.VALOR_FIXO and valor <= 0:
        raise ErroClientes("Informe o valor do desconto.")
    cupom = Coupon.objects.create(
        code=f"CLI{secrets.token_hex(3).upper()}",
        description=descricao or f"Cupom exclusivo para {cliente.name}",
        discount_type=tipo,
        discount_value=valor if tipo != Coupon.FRETE_GRATIS else 0,
        usage_limit=1,
        usage_limit_per_user=1,
        end_date=timezone.now() + timedelta(days=dias_validade),
        customer=cliente,
    )
    desconto = {"percentage": f"{valor:g}% de desconto", "fixed": f"R$ {valor:.2f} de desconto"}.get(
        tipo, "frete grátis"
    )
    enviar_email(
        cliente.email,
        f"{nome_da_loja()}: um cupom só para você",
        f"Olá, {cliente.name}!\n\nVocê ganhou {desconto} na sua próxima compra.\n"
        f"Cupom: {cupom.code} (válido por {dias_validade} dias, uso único)\n\n"
        f"Use no fechamento do pedido: {url_da_loja('/')}\n",
    )
    return cupom
