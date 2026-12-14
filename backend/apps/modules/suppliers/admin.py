from django.contrib import admin

from .models import Supplier, SupplierProduct


class SupplierProductInline(admin.TabularInline):
    model = SupplierProduct
    extra = 0


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ["name", "whatsapp", "email", "is_active"]
    search_fields = ["name", "document"]
    inlines = [SupplierProductInline]
