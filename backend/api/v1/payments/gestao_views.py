"""Gestão de pagamentos e notas fiscais no ERP (RF074, RF076.3 a RF076.5).
Acesso: dono ou cargo com o módulo "financeiro" (envolve valores e dados fiscais de clientes).

GET  /api/v1/payments/manage/?search=&status=&method=&start=&end=   pagamentos (cada tentativa)
GET  /api/v1/payments/manage/indicators/?days=30
POST /api/v1/payments/manage/reconcile/                             conciliação com o Mercado Pago
GET  /api/v1/payments/manage/order/<id>/                            tentativas de um pedido
GET  /api/v1/nfe/invoices/?search=&status=&start=&end=              notas fiscais
"""

from django.db import connection
from django.db.models import Q
from django.utils.dateparse import parse_date
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.nfe.models import Invoice
from apps.modules.payments import gestao
from apps.modules.payments.models import Payment
from apps.shared.core.permissions import ModuloERP
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog

Financeiro = ModuloERP("financeiro")


def _pagamento(p, suspeitos):
    return {
        "id": p.id,
        "pedido": p.order_id,
        "cliente": p.order.user.get_full_name(),
        "forma": p.payment_method,
        "valor": str(p.amount),
        "status": p.status,
        "detalhe": p.status_detail,
        "parcelas": p.installments,
        "canal": p.gateway,
        "data": p.created_at,
        "suspeita": suspeitos.get(p.order_id),
    }


class PagamentosView(ListAPIView):
    permission_classes = [Financeiro]

    def list(self, request, *args, **kwargs):
        q = request.query_params
        qs = gestao.buscar(
            q.get("search"),
            q.get("status"),
            q.get("method"),
            parse_date(q.get("start") or ""),
            parse_date(q.get("end") or ""),
        )
        if q.get("suspicious"):
            qs = qs.filter(order_id__in=gestao.pedidos_suspeitos().keys())
        suspeitos = gestao.pedidos_suspeitos()
        pagina = self.paginate_queryset(qs)
        return self.get_paginated_response([_pagamento(p, suspeitos) for p in pagina])


class IndicadoresPagamentosView(APIView):
    permission_classes = [Financeiro]

    def get(self, request):
        try:
            dias = int(request.query_params.get("days", 30))
        except ValueError:
            dias = 30
        return Response({**gestao.indicadores(dias), "suspeitos": len(gestao.pedidos_suspeitos())})


class TentativasDoPedidoView(APIView):
    """RF074.2: histórico de tentativas de pagamento de um pedido."""

    permission_classes = [Financeiro]

    def get(self, request, order_id):
        suspeitos = gestao.pedidos_suspeitos()
        tentativas = Payment.objects.filter(order_id=order_id).select_related("order__user").order_by("created_at")
        return Response([_pagamento(p, suspeitos) for p in tentativas])


class ConciliarView(APIView):
    permission_classes = [Financeiro]

    def post(self, request):
        alterados = gestao.conciliar(connection.tenant)
        registrar(request, AuditLog.FINANCEIRO, operacao="conciliacao", alterados=alterados)
        return Response({"atualizados": alterados})


class NotasFiscaisView(ListAPIView):
    """RF076.3/RF076.4: notas por pedido, cliente ou data, com o status de cada uma."""

    permission_classes = [Financeiro]

    def list(self, request, *args, **kwargs):
        q = request.query_params
        qs = Invoice.objects.select_related("order__user").order_by("-created_at")
        termo = (q.get("search") or "").strip()
        if termo:
            filtro = Q(order__user__name__icontains=termo) | Q(invoice_number__icontains=termo)
            if termo.isdigit():
                filtro |= Q(order_id=int(termo))
            qs = qs.filter(filtro)
        if q.get("status"):
            qs = qs.filter(status=q["status"])
        if q.get("start"):
            qs = qs.filter(created_at__date__gte=parse_date(q["start"]))
        if q.get("end"):
            qs = qs.filter(created_at__date__lte=parse_date(q["end"]))
        pagina = self.paginate_queryset(qs)
        return self.get_paginated_response(
            [
                {
                    "id": n.id,
                    "pedido": n.order_id,
                    "pedido_status": n.order.status,
                    "cliente": n.order.user.get_full_name(),
                    "numero": n.invoice_number,
                    "serie": n.series,
                    "valor": str(n.amount),
                    "status": n.status,
                    "motivo_rejeicao": n.rejection_reason,
                    "danfe_url": n.danfe_url,
                    "xml_url": n.xml_url,
                    "data": n.created_at,
                }
                for n in pagina
            ]
        )
