from django.urls import path

from api.v1.payments.gestao_views import NotasFiscaisView

from .views import CancelInvoiceView, EmitInvoiceView, RefreshInvoiceView

urlpatterns = [
    path("invoices/", NotasFiscaisView.as_view(), name="nfe-list"),
    path("orders/<int:order_id>/emit/", EmitInvoiceView.as_view(), name="nfe-emit"),
    path("invoices/<int:invoice_id>/refresh/", RefreshInvoiceView.as_view(), name="nfe-refresh"),
    path("invoices/<int:invoice_id>/cancel/", CancelInvoiceView.as_view(), name="nfe-cancel"),
]
