from django.contrib import admin
from django.db import connection

from .models import DigitalCertificate, FiscalInformation, Invoice


class TenantOnlyAdmin(admin.ModelAdmin):
    """
    Exibe os modelos somente nos schemas dos tenants.
    """

    def get_model_perms(self, request):
        if connection.schema_name == "public":
            return {}

        return super().get_model_perms(request)


class SingleRowAdmin(TenantOnlyAdmin):
    """
    Permite somente um registro por tenant.
    """

    def has_add_permission(self, request):
        if connection.schema_name == "public":
            return False

        return not self.model.objects.exists()


@admin.register(Invoice)
class InvoiceAdmin(TenantOnlyAdmin):
    list_display = (
        "focus_ref",
        "order",
        "invoice_number",
        "status",
        "amount",
        "issued_date",
    )

    list_filter = ("status",)

    search_fields = (
        "focus_ref",
        "invoice_number",
        "access_key",
    )

    readonly_fields = ("created_at", "updated_at")


@admin.register(FiscalInformation)
class FiscalInformationAdmin(SingleRowAdmin):
    list_display = (
        "legal_name",
        "cnpj",
        "tax_regime",
        "focus_sandbox",
        "status",
    )


@admin.register(DigitalCertificate)
class DigitalCertificateAdmin(SingleRowAdmin):
    list_display = (
        "certificate_name",
        "expiration_date",
        "status",
    )
