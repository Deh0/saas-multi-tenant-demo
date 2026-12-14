from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.v1.orders.serializers import OrderSerializer, PaymentSerializer
from apps.modules.orders.models import Order
from apps.modules.payments import services
from apps.modules.shipping import services as frete
from apps.shared.core.permissions import IsTenantStaff, is_tenant_staff
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog


def pedido_do_usuario(request, order_id):
    """O cliente só paga/consulta os próprios pedidos; a equipe da loja vê todos."""
    qs = Order.objects.all()
    if not is_tenant_staff(request.user, request.tenant):
        qs = qs.filter(user=request.user)
    return get_object_or_404(qs, pk=order_id)


class PaymentConfigView(APIView):
    """Dados PÚBLICOS para o checkout no navegador: public key do Mercado Pago e se há frete."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        config = services.configuracao(request.tenant)
        return Response(
            {
                "enabled": config is not None,
                "public_key": config.mp_public_key if config else None,
                "shipping_enabled": frete.configuracao(request.tenant) is not None,
            }
        )


class CardPaymentView(APIView):
    """POST com os dados do Card Payment Brick (token, installments, payment_method_id...)."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, order_id):
        order = pedido_do_usuario(request, order_id)
        try:
            payment = services.pagar_com_cartao(request.tenant, order, request.data)
        except services.ErroPagamento as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        order.refresh_from_db()
        return Response({"payment": PaymentSerializer(payment).data, "order": OrderSerializer(order).data})


class PixPaymentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, order_id):
        order = pedido_do_usuario(request, order_id)
        try:
            payment = services.gerar_pix(request.tenant, order)
        except services.ErroPagamento as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)


class PaymentStatusView(APIView):
    """Consulta o pedido, atualizando antes os pagamentos pendentes (usado pela tela do Pix)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, order_id):
        order = pedido_do_usuario(request, order_id)
        if services.configuracao(request.tenant):
            order = services.sincronizar(request.tenant, order)
        return Response(OrderSerializer(order).data)


class MercadoPagoWebhookView(APIView):
    """Recebe os avisos do Mercado Pago. Público, mas validado pela assinatura secreta."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []  # chamado pelo Mercado Pago, sem login e sem CSRF

    def post(self, request):
        aceito = services.processar_webhook(request.tenant, request.data, request.headers, request.query_params)
        # Respondemos rápido: se não for 2xx, o Mercado Pago tenta de novo mais tarde
        return Response(status=status.HTTP_200_OK if aceito else status.HTTP_400_BAD_REQUEST)


class RefundView(APIView):
    """POST {"return_to_stock": true}: reembolsa o cliente e cancela o pedido pago (só a equipe).

    Uso típico: direito de arrependimento (CDC art. 49, 7 dias após o recebimento).
    """

    permission_classes = [IsTenantStaff]

    def post(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        devolver = str(request.data.get("return_to_stock", True)).lower() not in ("false", "0", "")
        try:
            pelo_mercado_pago = services.reembolsar(
                request.tenant, order, user=request.user, devolver_ao_estoque=devolver
            )
        except services.ErroPagamento as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        registrar(request, AuditLog.PEDIDO_STATUS, pedido=order.id, operacao="reembolso", estoque_devolvido=devolver)

        avisos = []
        if not pelo_mercado_pago:
            avisos.append("Pedido pago fora do Mercado Pago: devolva o valor ao cliente pelo mesmo meio.")
        if order.invoices.filter(status="autorizado").exists():
            avisos.append(
                "Este pedido tem NF-e autorizada: cancele a nota (até 24 h após a emissão) ou emita uma "
                "nota de devolução com o seu contador."
            )
        order.refresh_from_db()
        return Response({"order": OrderSerializer(order).data, "warnings": avisos})
