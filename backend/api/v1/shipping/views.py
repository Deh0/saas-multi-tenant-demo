from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.v1.orders.serializers import ShippingSerializer
from apps.modules.orders.models import Order
from apps.modules.shipping import services
from apps.shared.core.permissions import IsTenantStaff


class ShippingActionView(APIView):
    permission_classes = [IsTenantStaff]
    acao = None

    def post(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        try:
            envio = self.acao(request.tenant, order)
        except services.ErroFrete as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ShippingSerializer(envio).data)


class LabelView(ShippingActionView):
    """POST /api/v1/shipping/orders/{id}/label/ -> compra e gera a etiqueta no Melhor Envio."""

    acao = staticmethod(services.gerar_etiqueta)


class TrackingView(ShippingActionView):
    """POST /api/v1/shipping/orders/{id}/tracking/ -> atualiza o rastreio."""

    acao = staticmethod(services.atualizar_rastreio)
