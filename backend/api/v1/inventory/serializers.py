from rest_framework import serializers

from apps.modules.catalog.models import Product
from apps.modules.inventory.models import Stock, StockMovement


class StockSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    available = serializers.SerializerMethodField()
    low_stock = serializers.SerializerMethodField()

    class Meta:
        model = Stock
        fields = [
            "id",
            "product",
            "product_name",
            "product_sku",
            "quantity",
            "reserved_quantity",
            "available",
            "minium_quantity",
            "low_stock",
            "updated_at",
        ]
        read_only_fields = fields

    def get_available(self, obj):
        return obj.quantity - obj.reserved_quantity

    def get_low_stock(self, obj):
        return (obj.quantity - obj.reserved_quantity) <= obj.minium_quantity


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
    """Dados para uma movimentação manual feita pela equipe da loja."""

    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    # Reserva/liberação são feitas só pelo fluxo de pedidos, não manualmente.
    movement_type = serializers.ChoiceField(choices=["entry", "exit", "adjustment"])
    quantity = serializers.IntegerField(min_value=0)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)
