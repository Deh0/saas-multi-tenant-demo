from django.contrib import admin
from .models import Stock, StockMovement


@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):
    list_display = ("product_variant", "quantity", "reserved_quantity", "minimum_quantity")
    search_fields = ("product_variant__sku", "product_variant__product__name")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("stock", "movement_type", "quantity", "reference_type", "created_at")
    list_filter = ("movement_type", "reference_type")
    readonly_fields = ("created_at",)