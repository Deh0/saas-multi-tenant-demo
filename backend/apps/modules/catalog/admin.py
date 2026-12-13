from django.contrib import admin
from .models import (
    Category, Collection, Product, ProductVariant,
    ProductImage, ProductDetail, Favorite,
)


class VariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1


class ImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class DetailInline(admin.StackedInline):
    model = ProductDetail
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "sku", "category", "price", "status", "is_featured")
    list_filter = ("status", "is_featured", "category", "collection")
    search_fields = ("name", "sku", "slug")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [DetailInline, VariantInline, ImageInline]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "status")
    prepopulated_fields = {"slug": ("name",)}


admin.site.register(Collection)
admin.site.register(Favorite)