from rest_framework import serializers

from apps.modules.catalog.models import Category, Product, ProductImage


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "description", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image_url", "alt_text", "is_primary"]


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    images = ProductImageSerializer(many=True, read_only=True)
    # Calculado no queryset da view (quantidade - reservado), para não fazer uma
    # consulta extra por produto.
    available_stock = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "sku",
            "slug",
            "short_description",
            "price",
            "status",
            "ncm",
            "weight",
            "height",
            "width",
            "length",
            "category",
            "category_name",
            "collection",
            "images",
            "available_stock",
            "created_at",
            "updated_at",
        ]
        # O tenant não vem do cliente: é definido pela view a partir do domínio acessado.
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_ncm(self, value):
        if value and (not value.isdigit() or len(value) != 8):
            raise serializers.ValidationError("O NCM deve ter 8 dígitos.")
        return value

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("O preço não pode ser negativo.")
        return value
