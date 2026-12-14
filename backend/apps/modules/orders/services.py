"""Regras de negócio do carrinho e dos pedidos.

Fluxo:

    carrinho -> checkout -> pedido "aguardando pagamento" (estoque RESERVADO)
                                 |-> "pagamento confirmado" (a reserva vira saída de estoque)
                                 |-> "cancelado"            (a reserva é liberada)

Cada mudança de status é registrada em OrderHistory.
O carrinho e os pedidos ficam no schema da loja, então cada loja tem os seus.

O carrinho trabalha com VARIAÇÕES (ProductVariant), porque é na variação que
ficam o preço final (preço do produto + ajuste) e o estoque.
"""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.modules.coupons import services as cupons
from apps.modules.finance import services as financeiro
from apps.modules.inventory import services as estoque
from apps.modules.shipping import services as frete
from apps.modules.shipping.models import Shipping

from . import notificacoes
from .models import Cart, CartItem, Order, OrderHistory, OrderItem

AGUARDANDO_PAGAMENTO = "awaiting_payment"
PAGO = "payment_confirmed"
CANCELADO = "canceled"

# Caminho do pedido depois do pagamento. A equipe da loja avança o status pelo painel;
# "pronto para envio" permite ir direto para "entregue" (retirada na loja).
TRANSICOES_DA_EQUIPE = {
    PAGO: {"in_production", "ready_to_ship", "shipped"},
    "in_production": {"ready_to_ship", "shipped"},
    "ready_to_ship": {"shipped", "delivered"},
    "shipped": {"delivered"},
}


class RegraDeNegocio(Exception):
    """Erro de regra de negócio, com mensagem para mostrar ao usuário."""


# ---------------------------------------------------------------- carrinho


def obter_carrinho(user):
    """Retorna o carrinho ativo do usuário, criando um se ainda não existir.

    A UniqueConstraint "one_active_cart_per_user" garante no banco que só existe
    um carrinho ativo por usuário.
    """
    cart, _ = Cart.objects.get_or_create(user=user, status="active")
    return cart


def _validar_variacao(variante, quantidade):
    product = variante.product
    if product.status != "active" or variante.status != "active":
        raise RegraDeNegocio(f"O produto '{product.name}' não está disponível.")
    if quantidade < 1:
        raise RegraDeNegocio("A quantidade deve ser pelo menos 1.")
    disponivel = estoque.disponivel_da_variacao(variante)
    if quantidade > disponivel:
        raise RegraDeNegocio(f"Só há {disponivel} unidade(s) de '{product.name}' disponível(is).")


def adicionar_item(user, variante, quantidade=1):
    """Adiciona uma variação ao carrinho (se já estiver lá, soma a quantidade)."""
    cart = obter_carrinho(user)
    item = cart.items.filter(product_variant=variante).first()
    nova_quantidade = (item.quantity if item else 0) + quantidade
    _validar_variacao(variante, nova_quantidade)
    if item is None:
        item = CartItem(cart=cart, product_variant=variante)
    item.quantity = nova_quantidade
    item.save()
    return item


def alterar_quantidade(item, quantidade):
    _validar_variacao(item.product_variant, quantidade)
    item.quantity = quantidade
    item.save()
    return item


def itens_do_carrinho(cart):
    return cart.items.select_related("product_variant__product", "product_variant__product__details")


def total_do_carrinho(cart):
    # unit_price e subtotal do CartItem são calculados com o preço ATUAL da variação.
    return sum((item.subtotal for item in itens_do_carrinho(cart)), Decimal("0.00"))


# ---------------------------------------------------------------- pedidos


def _registrar_historico(order, status, user=None):
    OrderHistory.objects.create(order=order, status=status, changed_by=user)
    notificacoes.status_alterado(order, status)  # e-mail para o cliente (após o commit)


def _descricao_variacao(variante):
    partes = [p for p in (variante.color, variante.size) if p]
    return " / ".join(partes) or None


def cotar_frete(tenant, user, cep):
    """Cota o frete dos itens do carrinho para o CEP informado."""
    itens = [(i.product_variant, i.quantity) for i in itens_do_carrinho(obter_carrinho(user))]
    if not itens:
        raise RegraDeNegocio("O carrinho está vazio.")
    try:
        return frete.cotar(tenant, cep, itens)
    except frete.ErroFrete as erro:
        raise RegraDeNegocio(str(erro)) from erro


@transaction.atomic
def finalizar_compra(user, tenant=None, endereco=None, servico_frete=None, cupom=None):
    """Transforma o carrinho em pedido e reserva o estoque.

    endereco: dict com cep, street, number, complement, district, city, state.
    servico_frete: ID do serviço escolhido na cotação (obrigatório se a loja usa o Melhor Envio).
    cupom: código do cupom de desconto (opcional). O desconto é calculado aqui, no servidor.

    Tudo acontece em uma transação: se algum produto não tiver estoque, nada é
    gravado (nem o pedido, nem as reservas dos outros itens).
    """
    cart = obter_carrinho(user)
    itens = list(itens_do_carrinho(cart).order_by("id"))
    if not itens:
        raise RegraDeNegocio("O carrinho está vazio.")

    subtotal = Decimal("0.00")
    for item in itens:
        variante = item.product_variant
        if variante.product.status != "active" or variante.status != "active":
            raise RegraDeNegocio(f"O produto '{variante.product.name}' não está mais disponível.")
        subtotal += item.subtotal

    # Frete: se a loja usa o Melhor Envio, o endereço e o serviço são obrigatórios e o
    # preço é cotado de novo aqui (nunca confiamos no preço enviado pelo navegador).
    opcao_frete = None
    if tenant is not None and frete.configuracao(tenant) is not None:
        if not endereco or not servico_frete:
            raise RegraDeNegocio("Informe o endereço de entrega e escolha uma opção de frete.")
        try:
            opcao_frete = frete.cotacao_do_servico(
                tenant, endereco["cep"], [(i.product_variant, i.quantity) for i in itens], servico_frete
            )
        except frete.ErroFrete as erro:
            raise RegraDeNegocio(str(erro)) from erro

    valor_frete = Decimal(opcao_frete["price"]) if opcao_frete else Decimal("0.00")
    desconto = Decimal("0.00")
    cupom_valido = None
    if cupom:
        try:
            # travar=True: o cupom fica bloqueado até o fim da transação (limite de usos seguro)
            cupom_valido = cupons.validar(cupom, user, subtotal, travar=True)
        except cupons.CupomInvalido as erro:
            raise RegraDeNegocio(str(erro)) from erro
        # Frete grátis: o cliente não paga o frete, mas a loja continua pagando a etiqueta
        # (Shipping.price guarda o custo real). Assim a NF-e sai sem frete, e não com "desconto".
        desconto, valor_frete = cupons.calcular(cupom_valido, subtotal, valor_frete)
        # O Mercado Pago não cobra pedidos de R$ 0,00: o total nunca fica abaixo do mínimo
        desconto = max(min(desconto, subtotal + valor_frete - cupons.TOTAL_MINIMO), Decimal("0.00"))
    order = Order.objects.create(
        user=user,
        # Cópia do endereço no momento da compra: é o registro válido da entrega,
        # mesmo que o cliente altere os endereços dele depois.
        delivery_address_snapshot=dict(endereco or {}),
        status=AGUARDANDO_PAGAMENTO,
        subtotal_price=subtotal,
        freight_value=valor_frete,
        discount_value=desconto,
        total_price=subtotal + valor_frete - desconto,
        coupon=cupom_valido,
    )
    if cupom_valido:
        cupons.registrar_uso(cupom_valido, user, order, desconto)
    if opcao_frete:
        Shipping.objects.create(
            order=order,
            shipping_method=f"{opcao_frete['company']} {opcao_frete['name']}".strip(),
            carrier=opcao_frete["company"],
            service_id=opcao_frete["id"],
            price=Decimal(opcao_frete["price"]),  # custo real do envio (mesmo com frete grátis)
            delivery_days=opcao_frete["delivery_days"],
        )

    for item in itens:
        variante = item.product_variant
        try:
            estoque.movimentar(
                variante,
                "reservation",
                item.quantity,
                user=user,
                motivo="Reserva para pedido",
                referencia_tipo="order",
                referencia_id=order.id,
            )
        except estoque.EstoqueInsuficiente as erro:
            raise RegraDeNegocio(str(erro)) from erro
        OrderItem.objects.create(
            order=order,
            product_variant=variante,
            quantity=item.quantity,
            unit_price=item.unit_price,
            campaign_id=(variante.campaign or {}).get("id"),  # para o desempenho da campanha
            discount_value=Decimal("0.00"),
            # "snapshot": guarda nome e variação como estavam na compra, mesmo que o produto mude depois
            product_name_snapshot=variante.product.name,
            variant_snapshot=_descricao_variacao(variante),
            subtotal=item.subtotal,
        )

    cart.status = "converted"
    cart.save(update_fields=["status", "updated_at"])
    _registrar_historico(order, AGUARDANDO_PAGAMENTO, user)
    return order


@transaction.atomic
def cancelar_pedido(order, user=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != AGUARDANDO_PAGAMENTO:
        raise RegraDeNegocio("Só é possível cancelar pedidos que aguardam pagamento.")
    for item in order.items.select_related("product_variant__product"):
        estoque.movimentar(
            item.product_variant,
            "release",
            item.quantity,
            user=user,
            motivo="Pedido cancelado",
            referencia_tipo="order",
            referencia_id=order.id,
        )
    order.status = CANCELADO
    order.save(update_fields=["status", "updated_at"])
    cupons.liberar_uso(order)  # o cliente pode usar o cupom de novo
    _registrar_historico(order, CANCELADO, user)
    return order


@transaction.atomic
def marcar_como_pago(order, user=None):
    """Confirma o pagamento (pelo Mercado Pago ou manualmente pela equipe da loja)."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != AGUARDANDO_PAGAMENTO:
        raise RegraDeNegocio("Só é possível confirmar pagamento de pedidos que aguardam pagamento.")
    for item in order.items.select_related("product_variant__product"):
        estoque.baixar_reserva(item.product_variant, item.quantity, user=user, referencia_id=order.id)
    order.status = PAGO
    order.save(update_fields=["status", "updated_at"])
    financeiro.registrar_venda(order)  # a venda entra no caixa na mesma transação
    from apps.modules.notifications.services import notificar_equipe

    notificar_equipe(
        "novo_pedido",
        f"Novo pedido pago: #{order.id}",
        f"{order.user.get_full_name()} · R$ {order.total_price}",
        link="/painel",
    )
    _registrar_historico(order, PAGO, user)
    return order


@transaction.atomic
def avancar_status(order, novo_status, user=None):
    """A equipe da loja move o pedido pago pelas etapas até a entrega."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    permitidos = TRANSICOES_DA_EQUIPE.get(order.status, set())
    if novo_status not in permitidos:
        atual = order.get_status_display()
        raise RegraDeNegocio(f'Não é possível mudar um pedido "{atual}" para este status.')
    order.status = novo_status
    order.save(update_fields=["status", "updated_at"])
    _registrar_historico(order, novo_status, user)
    return order


def pedidos_para_expirar(horas=None):
    """Pedidos aguardando pagamento há mais de `horas` e sem pagamento ainda em andamento.

    Não expiramos se houver pagamento aprovado, em análise (cartão em revisão antifraude) ou
    um Pix ainda dentro do prazo: o dinheiro pode estar a caminho.
    """
    horas = settings.PEDIDO_EXPIRA_HORAS if horas is None else horas
    agora = timezone.now()
    pagamento_vivo = Q(payments__status__in=["approved", "in_process"]) | Q(
        Q(payments__status="pending")
        & (Q(payments__pix_expires_at__isnull=True) | Q(payments__pix_expires_at__gt=agora))
    )
    return (
        Order.objects.filter(status=AGUARDANDO_PAGAMENTO, created_at__lt=agora - timedelta(hours=horas))
        .exclude(pk__in=Order.objects.filter(pagamento_vivo).values("pk"))
        .order_by("pk")
    )


def expirar_pedidos_nao_pagos(horas=None):
    """Cancela os pedidos abandonados e devolve o estoque reservado. Retorna quantos cancelou."""
    total = 0
    for order in pedidos_para_expirar(horas):
        try:
            cancelar_pedido(order)
            total += 1
        except RegraDeNegocio:
            pass  # o pedido mudou de status no meio do caminho (ex.: acabou de ser pago)
    return total


# ---------------------------------------------------------------- resumo de vendas (painel)

# Pedidos que viraram venda: o pagamento foi confirmado (e o pedido seguiu adiante)
STATUS_VENDIDOS = [PAGO, "in_production", "ready_to_ship", "shipped", "delivered"]
STATUS_A_ENVIAR = [PAGO, "in_production", "ready_to_ship"]


def _totais(inicio, fim):
    from django.db.models import Count, Sum

    dados = Order.objects.filter(status__in=STATUS_VENDIDOS, created_at__gte=inicio, created_at__lt=fim).aggregate(
        receita=Sum("total_price"), pedidos=Count("id")
    )
    return dados["receita"] or Decimal("0.00"), dados["pedidos"]


def resumo_de_vendas(dias=30):
    """Números do painel da loja nos últimos `dias`, comparados com os `dias` anteriores.

    A data da venda é a data do pedido (created_at): o pagamento costuma sair no mesmo dia.
    """
    from django.db.models import F, Sum

    from apps.modules.inventory.models import Stock

    agora = timezone.now()
    inicio = agora - timedelta(days=dias)
    receita, pedidos = _totais(inicio, agora)
    receita_anterior, pedidos_anterior = _totais(inicio - timedelta(days=dias), inicio)

    mais_vendidos = (
        OrderItem.objects.filter(order__status__in=STATUS_VENDIDOS, order__created_at__gte=inicio)
        .values("product_name_snapshot")
        .annotate(quantidade=Sum("quantity"), receita=Sum("subtotal"))
        .order_by("-quantidade", "product_name_snapshot")[:5]
    )
    estoque_baixo = (
        Stock.objects.filter(minimum_quantity__gt=0, quantity__lte=F("reserved_quantity") + F("minimum_quantity"))
        .select_related("product_variant__product")
        .order_by("product_variant__product__name")[:10]
    )
    return {
        "dias": dias,
        "serie": _serie_de_vendas(inicio, agora, por_mes=dias > 90),
        "meta_do_mes": _meta_do_mes(),
        "producao_atrasada": _producao_atrasada(),
        "parados": _produtos_parados(),
        "receita": str(receita),
        "receita_anterior": str(receita_anterior),
        "pedidos": pedidos,
        "pedidos_anterior": pedidos_anterior,
        "ticket_medio": str((receita / pedidos).quantize(Decimal("0.01")) if pedidos else Decimal("0.00")),
        "a_enviar": Order.objects.filter(status__in=STATUS_A_ENVIAR).count(),
        "aguardando_pagamento": Order.objects.filter(status=AGUARDANDO_PAGAMENTO).count(),
        "mais_vendidos": [
            {"produto": m["product_name_snapshot"], "quantidade": m["quantidade"], "receita": str(m["receita"])}
            for m in mais_vendidos
        ],
        "estoque_baixo": [
            {
                "produto": str(s.product_variant),
                "disponivel": s.available_quantity,
                "minimo": s.minimum_quantity,
            }
            for s in estoque_baixo
        ],
    }


@transaction.atomic
def cancelar_pedido_pago(order, user=None, devolver_ao_estoque=True):
    """Cancela um pedido que já tinha sido pago (ex.: arrependimento, CDC art. 49).

    O reembolso em si é feito pelo módulo de pagamentos ANTES de chamar esta função.
    devolver_ao_estoque: True se os produtos não saíram ou voltaram em bom estado.
    """
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status not in STATUS_VENDIDOS:
        raise RegraDeNegocio("Só é possível cancelar desta forma pedidos que já foram pagos.")
    if devolver_ao_estoque:
        for item in order.items.select_related("product_variant__product"):
            estoque.movimentar(
                item.product_variant,
                "entry",
                item.quantity,
                user=user,
                motivo="Devolução de pedido cancelado",
                referencia_tipo="order",
                referencia_id=order.id,
            )
    order.status = CANCELADO
    order.save(update_fields=["status", "updated_at"])
    cupons.liberar_uso(order)
    financeiro.registrar_estorno(order)  # o valor devolvido sai do caixa
    _registrar_historico(order, CANCELADO, user)
    return order


def _meta_do_mes():
    """RF045: progresso da meta de vendas do mês corrente (None se a loja não definiu meta)."""
    from django.db.models import Sum

    from apps.modules.finance.models import MetaDeVendas

    hoje = timezone.localdate()
    meta = MetaDeVendas.objects.filter(month=hoje.replace(day=1)).first()
    if meta is None:
        return None
    vendido = Order.objects.filter(
        status__in=STATUS_VENDIDOS, created_at__date__gte=hoje.replace(day=1), created_at__date__lte=hoje
    ).aggregate(t=Sum("total_price"))["t"] or Decimal("0.00")
    return {
        "meta": str(meta.amount),
        "vendido": str(vendido),
        "percentual": round(float(vendido / meta.amount * 100), 1),
    }


def _produtos_parados(dias=60, limite=10):
    """RF047/RF058: produtos ativos COM estoque e SEM venda nos últimos `dias`."""
    from django.db.models import F, Sum

    from apps.modules.catalog.models import Product

    desde = timezone.now() - timedelta(days=dias)
    vendidos = OrderItem.objects.filter(order__status__in=STATUS_VENDIDOS, order__created_at__gte=desde).values_list(
        "product_variant__product_id", flat=True
    )
    parados = (
        Product.objects.filter(status="active", created_at__lt=desde)
        .exclude(pk__in=vendidos)
        .annotate(disponivel=Sum(F("variants__stock__quantity") - F("variants__stock__reserved_quantity")))
        .filter(disponivel__gt=0)
        .order_by("-disponivel")[:limite]
    )
    return {"dias": dias, "produtos": [{"produto": p.name, "disponivel": p.disponivel} for p in parados]}


def _producao_atrasada():
    """RF070.1.1: ordens de produção atrasadas também aparecem no Resumo."""
    from apps.modules.production.services import atrasadas

    return [
        {"id": o.id, "peca": str(o.product_variant), "pendente": o.quantity, "dias": o.dias_de_atraso}
        for o in atrasadas()[:10]
    ]


def _serie_de_vendas(inicio, fim, por_mes=False):
    """RF039/RF040: faturamento por dia (ou por mês, em períodos longos) para o gráfico do Resumo.

    Dias sem venda entram com zero: sem isso o gráfico "pularia" datas e enganaria a leitura.
    """
    from django.db.models import Count, Sum
    from django.db.models.functions import TruncDate, TruncMonth

    trunc = TruncMonth("created_at") if por_mes else TruncDate("created_at")
    dados = {
        (linha["periodo"].date() if hasattr(linha["periodo"], "date") else linha["periodo"]): linha
        for linha in Order.objects.filter(status__in=STATUS_VENDIDOS, created_at__gte=inicio, created_at__lte=fim)
        .annotate(periodo=trunc)
        .values("periodo")
        .annotate(receita=Sum("total_price"), pedidos=Count("id"))
    }
    serie = []
    atual = timezone.localtime(inicio).date()
    ultimo = timezone.localtime(fim).date()
    if por_mes:
        atual = atual.replace(day=1)
    while atual <= ultimo:
        linha = dados.get(atual, {})
        serie.append(
            {
                "data": atual.isoformat(),
                "receita": str(linha.get("receita") or "0.00"),
                "pedidos": linha.get("pedidos", 0),
            }
        )
        if por_mes:
            atual = (atual.replace(day=28) + timedelta(days=4)).replace(day=1)
        else:
            atual += timedelta(days=1)
    return {"granularidade": "mes" if por_mes else "dia", "pontos": serie}
