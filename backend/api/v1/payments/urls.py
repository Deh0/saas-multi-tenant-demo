from django.urls import path

from .gestao_views import ConciliarView, IndicadoresPagamentosView, PagamentosView, TentativasDoPedidoView
from .views import (
    CardPaymentView,
    MercadoPagoWebhookView,
    PaymentConfigView,
    PaymentStatusView,
    PixPaymentView,
    RefundView,
)

urlpatterns = [
    # Gestão de pagamentos no ERP (RF074)
    path("manage/", PagamentosView.as_view(), name="payments-manage"),
    path("manage/indicators/", IndicadoresPagamentosView.as_view(), name="payments-indicators"),
    path("manage/reconcile/", ConciliarView.as_view(), name="payments-reconcile"),
    path("manage/order/<int:order_id>/", TentativasDoPedidoView.as_view(), name="payments-attempts"),
    path("config/", PaymentConfigView.as_view(), name="payment-config"),
    path("orders/<int:order_id>/card/", CardPaymentView.as_view(), name="payment-card"),
    path("orders/<int:order_id>/pix/", PixPaymentView.as_view(), name="payment-pix"),
    path("orders/<int:order_id>/status/", PaymentStatusView.as_view(), name="payment-status"),
    path("orders/<int:order_id>/refund/", RefundView.as_view(), name="payment-refund"),
    path("webhooks/mercadopago/", MercadoPagoWebhookView.as_view(), name="webhook-mercadopago"),
]
