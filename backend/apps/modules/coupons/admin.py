from django.contrib import admin

from .models import Coupon, CouponUsage


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ["code", "discount_type", "discount_value", "usage_count", "usage_limit", "is_active", "end_date"]
    list_filter = ["discount_type", "is_active"]
    search_fields = ["code", "description"]
    readonly_fields = ["usage_count"]


@admin.register(CouponUsage)
class CouponUsageAdmin(admin.ModelAdmin):
    list_display = ["coupon", "order", "user", "discount_value", "free_shipping", "created_at"]
    readonly_fields = ["coupon", "order", "user", "discount_value", "free_shipping", "created_at"]

    def has_add_permission(self, request):
        return False  # usos são criados só pelo checkout
