from rest_framework import serializers

from apps.modules.catalog.models import Product


class ProductSerializer(serializers.ModelSerializer):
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
            "category",
            "collection",
            "created_at",
            "updated_at",
        ]
        # O tenant não vem do cliente: é definido pela view a partir do domínio acessado.
        read_only_fields = ["id", "created_at", "updated_at"]
