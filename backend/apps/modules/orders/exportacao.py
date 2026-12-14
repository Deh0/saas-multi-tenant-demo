"""Exportação dos pedidos em CSV (para o contador e a conciliação financeira).

Formato do Excel brasileiro e proteção contra "CSV injection": veja apps/shared/core/csv.py.
"""

from django.utils import timezone

from apps.shared.core.csv import celula_dinheiro as _dinheiro
from apps.shared.core.csv import celula_texto as _texto
from apps.shared.core.csv import planilha_csv

from .models import Order

COLUNAS = [
    "Pedido",
    "Data",
    "Status",
    "Cliente",
    "CPF",
    "E-mail",
    "Itens",
    "Produtos (R$)",
    "Frete (R$)",
    "Desconto (R$)",
    "Total (R$)",
    "Cupom",
    "Pagamento",
    "NF-e",
    "Rastreio",
]


def pedidos_em_csv(inicio=None, fim=None):
    """Retorna o conteúdo do CSV (str) com os pedidos criados entre as datas (inclusive)."""
    pedidos = (
        Order.objects.select_related("user", "coupon")
        .prefetch_related("items", "payments", "invoices", "shippings")
        .order_by("created_at")
    )
    if inicio:
        pedidos = pedidos.filter(created_at__date__gte=inicio)
    if fim:
        pedidos = pedidos.filter(created_at__date__lte=fim)

    linhas = []
    for p in pedidos:
        pagamentos = [pg for pg in p.payments.all() if pg.status == "approved"] or list(p.payments.all())
        nota = next((n for n in p.invoices.all() if n.status == "autorizado"), None)
        envio = next(iter(p.shippings.all()), None)
        itens = "; ".join(f"{i.quantity}x {i.product_name_snapshot}" for i in p.items.all())
        linhas.append(
            [
                p.id,
                timezone.localtime(p.created_at).strftime("%d/%m/%Y %H:%M"),
                p.get_status_display(),
                _texto(p.user.get_full_name()),
                p.user.cpf,
                _texto(p.user.email),
                _texto(itens),
                _dinheiro(p.subtotal_price),
                _dinheiro(p.freight_value),
                _dinheiro(p.discount_value),
                _dinheiro(p.total_price),
                p.coupon.code if p.coupon else "",
                _texto(pagamentos[-1].payment_method) if pagamentos else "",
                nota.invoice_number if nota else "",
                _texto(envio.tracking_number) if envio and envio.tracking_number else "",
            ]
        )
    return planilha_csv(COLUNAS, linhas)
