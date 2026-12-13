from django.contrib import admin
from .models import Payment, PaymentAttempt


class PaymentAttemptInline(admin.TabularInline):
    model = PaymentAttempt
    extra = 0
    readonly_fields = ("created_at", "updated_at")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "payment_method", "amount", "status", "paid_at", "created_at")
    list_filter = ("status", "payment_method", "gateway")
    search_fields = ("external_id", "order__id", "order__user__email")
    readonly_fields = ("raw_response", "created_at", "updated_at")
    inlines = [PaymentAttemptInline]


@admin.register(PaymentAttempt)
class PaymentAttemptAdmin(admin.ModelAdmin):
    list_display = ("payment", "attempt_number", "status", "created_at")
    list_filter = ("status",)
    readonly_fields = ("raw_response", "created_at", "updated_at")