from rest_framework import serializers

from apps.modules.catalog.models import Product, ProductVariant
from apps.modules.inventory.models import Stock, StockMovement


class StockSerializer(serializers.ModelSerializer):
    """Posição de estoque de uma variação do produto."""

    variant = serializers.IntegerField(source="product_variant_id", read_only=True)
    product = serializers.IntegerField(source="product_variant.product_id", read_only=True)
    product_name = serializers.CharField(source="product_variant.product.name", read_only=True)
    product_sku = serializers.CharField(source="product_variant.sku", read_only=True)
    color = serializers.CharField(source="product_variant.color", read_only=True, default=None)
    size = serializers.CharField(source="product_variant.size", read_only=True, default=None)
    available = serializers.IntegerField(source="available_quantity", read_only=True)
    low_stock = serializers.BooleanField(source="is_below_minimum", read_only=True)

    class Meta:
        model = Stock
        fields = [
            "id",
            "variant",
            "product",
            "product_name",
            "product_sku",
            "color",
            "size",
            "quantity",
            "reserved_quantity",
            "available",
            "minimum_quantity",
            "low_stock",
            "updated_at",
        ]
        read_only_fields = fields


class StockMovementSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True, default=None)

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "movement_type",
            "quantity",
            "reason",
            "reference_type",
            "reference_id",
            "user_email",
            "created_at",
        ]


class MovementInputSerializer(serializers.Serializer):
    """Dados para uma movimentação manual feita pela equipe da loja.

    Informe `variant` (a variação exata) OU `product` (usa a variação padrão do produto).
    """

    variant = serializers.PrimaryKeyRelatedField(queryset=ProductVariant.objects.all(), required=False)
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all(), required=False)
    # Reserva/liberação são feitas só pelo fluxo de pedidos, não manualmente.
    movement_type = serializers.ChoiceField(choices=["entry", "exit", "adjustment"])
    quantity = serializers.IntegerField(min_value=0)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def validate(self, attrs):
        if not attrs.get("variant") and not attrs.get("product"):
            raise serializers.ValidationError("Informe a variação (variant) ou o produto (product).")
        return attrs
