from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["product", "rating", "status", "user", "created_at"]
    list_filter = ["status", "rating"]
    search_fields = ["product__name", "title", "comment"]
    readonly_fields = ["user", "product", "order", "rating", "title", "comment", "created_at"]
