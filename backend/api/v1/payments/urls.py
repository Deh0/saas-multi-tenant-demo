from django.urls import path

from .views import (
    CardPaymentView,
    MercadoPagoWebhookView,
    PaymentConfigView,
    PaymentStatusView,
    PixPaymentView,
    RefundView,
)

urlpatterns = [
    path("config/", PaymentConfigView.as_view(), name="payment-config"),
    path("orders/<int:order_id>/card/", CardPaymentView.as_view(), name="payment-card"),
    path("orders/<int:order_id>/pix/", PixPaymentView.as_view(), name="payment-pix"),
    path("orders/<int:order_id>/status/", PaymentStatusView.as_view(), name="payment-status"),
    path("orders/<int:order_id>/refund/", RefundView.as_view(), name="payment-refund"),
    path("webhooks/mercadopago/", MercadoPagoWebhookView.as_view(), name="webhook-mercadopago"),
]
