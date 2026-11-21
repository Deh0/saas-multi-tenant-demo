from django.contrib import admin
from .models import Plan, Tenant, DomainTenant, SubDomainTenant

admin.site.register(DomainTenant)
admin.site.register(SubDomainTenant)

class DomainInline(admin.TabularInline):
    model = DomainTenant
    extra = 1

@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ('corporate_name', 'schema_name', 'status', 'plan')
    search_fields = ('corporate_name', 'schema_name', 'email')
    inlines = [DomainInline]

admin.site.register(Plan)

