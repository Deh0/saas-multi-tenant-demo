from django.contrib import admin

from .models import CategoriaFinanceira, Lancamento


@admin.register(CategoriaFinanceira)
class CategoriaFinanceiraAdmin(admin.ModelAdmin):
    list_display = ["name", "kind", "is_active", "system_key"]


@admin.register(Lancamento)
class LancamentoAdmin(admin.ModelAdmin):
    list_display = ["due_date", "kind", "category", "description", "amount", "paid_at"]
    list_filter = ["kind", "category"]
    search_fields = ["description"]
