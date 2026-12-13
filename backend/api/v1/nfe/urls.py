from django.urls import path

from .views import CancelInvoiceView, EmitInvoiceView, RefreshInvoiceView

urlpatterns = [
    path("orders/<int:order_id>/emit/", EmitInvoiceView.as_view(), name="nfe-emit"),
    path("invoices/<int:invoice_id>/refresh/", RefreshInvoiceView.as_view(), name="nfe-refresh"),
    path("invoices/<int:invoice_id>/cancel/", CancelInvoiceView.as_view(), name="nfe-cancel"),
]
