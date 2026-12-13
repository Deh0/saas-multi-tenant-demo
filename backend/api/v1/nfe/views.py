from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.v1.orders.serializers import InvoiceSerializer
from apps.modules.nfe import services
from apps.modules.nfe.models import Invoice
from apps.modules.orders.models import Order
from apps.shared.core.permissions import IsTenantStaff


def resposta(funcao, *args):
    try:
        nota = funcao(*args)
    except services.ErroNotaFiscal as erro:
        return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(InvoiceSerializer(nota).data)


class EmitInvoiceView(APIView):
    """POST /api/v1/nfe/orders/{id}/emit/ -> emite a NF-e do pedido pago."""

    permission_classes = [IsTenantStaff]

    def post(self, request, order_id):
        return resposta(services.emitir, request.tenant, get_object_or_404(Order, pk=order_id))


class RefreshInvoiceView(APIView):
    """POST /api/v1/nfe/invoices/{id}/refresh/ -> consulta o status na Focus NFe."""

    permission_classes = [IsTenantStaff]

    def post(self, request, invoice_id):
        return resposta(services.consultar, request.tenant, get_object_or_404(Invoice, pk=invoice_id))


class CancelInput(serializers.Serializer):
    justification = serializers.CharField()


class CancelInvoiceView(APIView):
    """POST /api/v1/nfe/invoices/{id}/cancel/ {"justification": "..."}"""

    permission_classes = [IsTenantStaff]

    def post(self, request, invoice_id):
        entrada = CancelInput(data=request.data)
        entrada.is_valid(raise_exception=True)
        nota = get_object_or_404(Invoice, pk=invoice_id)
        return resposta(services.cancelar, request.tenant, nota, entrada.validated_data["justification"])
