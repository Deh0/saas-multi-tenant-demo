"""Regras do financeiro: categorias padrão, lançamentos automáticos das vendas e relatórios."""

from datetime import timedelta
from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from .models import DESPESA, RECEITA, CategoriaFinanceira, Lancamento

ZERO = Decimal("0.00")

# (chave, nome, tipo). As chaves identificam as categorias que o sistema usa sozinho.
CATEGORIAS_PADRAO = [
    ("vendas", "Vendas", RECEITA),
    ("outras_receitas", "Outras receitas", RECEITA),
    ("estornos", "Estornos de vendas", DESPESA),
    ("fornecedores", "Fornecedores", DESPESA),
    ("aluguel", "Aluguel", DESPESA),
    ("salarios", "Salários", DESPESA),
    ("marketing", "Marketing", DESPESA),
    ("impostos", "Impostos", DESPESA),
    ("taxas", "Taxas de pagamento", DESPESA),
    ("frete", "Frete e envios", DESPESA),
    ("operacionais", "Custos operacionais", DESPESA),
]


class ErroFinanceiro(Exception):
    pass


def garantir_categorias_padrao():
    for chave, nome, tipo in CATEGORIAS_PADRAO:
        CategoriaFinanceira.objects.get_or_create(system_key=chave, defaults={"name": nome, "kind": tipo})


def categoria(chave):
    garantir_categorias_padrao()
    return CategoriaFinanceira.objects.get(system_key=chave)


# ------------------------------------------------------------------ lançamentos automáticos


def registrar_venda(order):
    """Pedido pago vira ENTRADA no caixa (chamado dentro da transação do pagamento)."""
    Lancamento.objects.get_or_create(
        order=order,
        source="venda",
        defaults={
            "kind": RECEITA,
            "category": categoria("vendas"),
            "description": f"Venda - pedido #{order.id}",
            "amount": order.total_price,
            "due_date": timezone.localdate(),
            "paid_at": timezone.localdate(),
        },
    )


def registrar_estorno(order):
    """Pedido pago cancelado/reembolsado: SAÍDA de mesmo valor (o histórico da venda fica)."""
    if not Lancamento.objects.filter(order=order, source="venda").exists():
        return  # a venda nunca entrou no caixa (ex.: dados antigos): nada a estornar
    Lancamento.objects.get_or_create(
        order=order,
        source="estorno",
        defaults={
            "kind": DESPESA,
            "category": categoria("estornos"),
            "description": f"Estorno - pedido #{order.id}",
            "amount": order.total_price,
            "due_date": timezone.localdate(),
            "paid_at": timezone.localdate(),
        },
    )


# ------------------------------------------------------------------ relatórios


def _soma(qs):
    return qs.aggregate(total=Sum("amount"))["total"] or ZERO


def fluxo_de_caixa(inicio, fim):
    """RF067.2 e RF067.2.2: saldo inicial, entradas, saídas, saldo final e lucro do período.

    Regime de CAIXA: conta só o que foi efetivamente pago/recebido (paid_at). Contas em
    aberto aparecem à parte, como previsão.
    """
    pagos = Lancamento.objects.filter(paid_at__isnull=False)
    anteriores = pagos.filter(paid_at__lt=inicio)
    saldo_inicial = _soma(anteriores.filter(kind=RECEITA)) - _soma(anteriores.filter(kind=DESPESA))
    periodo = pagos.filter(paid_at__gte=inicio, paid_at__lte=fim)
    entradas = _soma(periodo.filter(kind=RECEITA))
    saidas = _soma(periodo.filter(kind=DESPESA))

    por_categoria = periodo.values("category__name", "kind").annotate(total=Sum("amount")).order_by("kind", "-total")
    em_aberto = Lancamento.objects.filter(paid_at__isnull=True, due_date__lte=fim)
    return {
        "inicio": inicio.isoformat(),
        "fim": fim.isoformat(),
        "saldo_inicial": str(saldo_inicial),
        "entradas": str(entradas),
        "saidas": str(saidas),
        "saldo_final": str(saldo_inicial + entradas - saidas),
        # Lucro líquido do período (caixa): tudo que entrou menos tudo que saiu
        "lucro_liquido": str(entradas - saidas),
        "por_categoria": [
            {"categoria": c["category__name"], "tipo": c["kind"], "total": str(c["total"])} for c in por_categoria
        ],
        "a_pagar_em_aberto": str(_soma(em_aberto.filter(kind=DESPESA))),
        "a_receber_em_aberto": str(_soma(em_aberto.filter(kind=RECEITA))),
    }


def contas_proximas(dias=7):
    """RF067.2.1: contas a pagar vencidas ou que vencem nos próximos `dias`."""
    hoje = timezone.localdate()
    return Lancamento.objects.filter(
        Q(kind=DESPESA) & Q(paid_at__isnull=True) & Q(due_date__lte=hoje + timedelta(days=dias))
    ).order_by("due_date")


def pagar(lancamento, data=None):
    if lancamento.paid_at:
        raise ErroFinanceiro("Este lançamento já está pago.")
    lancamento.paid_at = data or timezone.localdate()
    lancamento.save(update_fields=["paid_at", "updated_at"])
    return lancamento
