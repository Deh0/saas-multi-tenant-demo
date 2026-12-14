from django.contrib import admin

from .models import Campanha


@admin.register(Campanha)
class CampanhaAdmin(admin.ModelAdmin):
    list_display = ["name", "discount_type", "discount_value", "start_at", "end_at", "is_active"]
    filter_horizontal = ["products", "collections"]
