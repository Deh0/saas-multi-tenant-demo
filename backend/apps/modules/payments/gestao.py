"""Gestão de pagamentos no ERP (RF074): busca, tentativas, suspeitas, indicadores e conciliação.

Cada tentativa de pagamento (um cartão recusado, um Pix gerado) é um `Payment` do pedido,
então "tentativas por pedido" são simplesmente os pagamentos daquele pedido.
"""

from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import Payment

RECUSAS_SUSPEITAS = 3  # 3+ recusas no mesmo pedido em 24 h: possível teste de cartões roubados
DETALHES_DE_RISCO = ("cc_rejected_high_risk", "high_risk", "cc_rejected_blacklist")


def buscar(termo="", status="", metodo="", inicio=None, fim=None):
    qs = Payment.objects.select_related("order__user").order_by("-created_at")
    termo = (termo or "").strip()
    if termo:
        filtro = Q(order__user__name__icontains=termo) | Q(order__user__email__icontains=termo)
        if termo.isdigit():
            filtro |= Q(order_id=int(termo))
        qs = qs.filter(filtro)
    if status:
        qs = qs.filter(status=status)
    if metodo:
        qs = qs.filter(payment_method=metodo)
    if inicio:
        qs = qs.filter(created_at__date__gte=inicio)
    if fim:
        qs = qs.filter(created_at__date__lte=fim)
    return qs


def pedidos_suspeitos():
    """RF074.3: pedidos com muitas recusas recentes ou recusa por risco de fraude."""
    desde = timezone.now() - timedelta(hours=24)
    muitas = (
        Payment.objects.filter(status="rejected", created_at__gte=desde)
        .values("order_id")
        .annotate(recusas=Count("id"))
        .filter(recusas__gte=RECUSAS_SUSPEITAS)
    )
    motivos = {p["order_id"]: f"{p['recusas']} recusas em 24 h" for p in muitas}
    for p in Payment.objects.filter(status_detail__in=DETALHES_DE_RISCO, created_at__gte=desde).values("order_id"):
        motivos.setdefault(p["order_id"], "recusado por risco de fraude")
    return motivos


def indicadores(dias=30):
    """RF074.6: aprovados, taxa de aprovação, recusas, estornos e total por forma de pagamento."""
    desde = timezone.now() - timedelta(days=dias)
    periodo = Payment.objects.filter(created_at__gte=desde)
    aprovados = periodo.filter(status="approved")
    decididos = periodo.filter(status__in=["approved", "rejected"]).count()
    por_metodo = aprovados.values("payment_method").annotate(total=Sum("amount"), qtd=Count("id")).order_by("-total")
    return {
        "dias": dias,
        "aprovado": str(aprovados.aggregate(t=Sum("amount"))["t"] or "0.00"),
        "aprovados": aprovados.count(),
        "recusados": periodo.filter(status="rejected").count(),
        "taxa_aprovacao": round(aprovados.count() / decididos * 100, 1) if decididos else None,
        "estornado": str(periodo.filter(status="refunded").aggregate(t=Sum("amount"))["t"] or "0.00"),
        "pendentes": periodo.filter(status__in=["pending", "in_process"]).count(),
        "por_forma": [
            {"forma": m["payment_method"], "total": str(m["total"]), "quantidade": m["qtd"]} for m in por_metodo
        ],
    }


def conciliar(tenant):
    """RF074.5: consulta no Mercado Pago os pagamentos ainda pendentes e aplica o status real.

    Cobre webhooks que não chegaram (servidor fora do ar, erro de rede). Retorna quantos mudaram.
    """
    from apps.modules.orders.models import Order

    from . import services

    pendentes = Payment.objects.filter(status__in=["pending", "in_process"], gateway="mercadopago").exclude(
        external_id=None
    )
    antes = dict(pendentes.values_list("pk", "status"))
    for order in Order.objects.filter(payments__pk__in=antes.keys()).distinct():
        services.sincronizar(tenant, order)
    depois = dict(Payment.objects.filter(pk__in=antes.keys()).values_list("pk", "status"))
    return sum(1 for pk, status in antes.items() if depois.get(pk) != status)
