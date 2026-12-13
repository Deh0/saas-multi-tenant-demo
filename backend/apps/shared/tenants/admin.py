from django.contrib import admin
from django.db import transaction
from django.utils.decorators import method_decorator

from .models import CorporateEmail, DomainTenant, Plan, Tenant


class DomainInline(admin.TabularInline):
    model = DomainTenant
    extra = 1


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("corporate_name", "schema_name", "status", "plan")
    search_fields = ("corporate_name", "schema_name", "email")
    inlines = [DomainInline]

    # O schema é criado (ALTER TABLE) no save(); isso não pode rodar
    # dentro da transação que o admin abre por padrão.
    @method_decorator(transaction.non_atomic_requests)
    def add_view(self, request, form_url="", extra_context=None):
        return super().add_view(request, form_url, extra_context)


@admin.register(DomainTenant)
class DomainTenantAdmin(admin.ModelAdmin):
    list_display = ("domain", "tenant", "is_primary", "domain_type", "status")


admin.site.register(Plan)
admin.site.register(CorporateEmail)