from rest_framework import serializers

from apps.modules.catalog.models import (
    Category,
    Collection,
    Favorite,
    Product,
    ProductDetail,
    ProductImage,
    ProductVariant,
)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = "__all__"


class CollectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Collection
        fields = "__all__"


class ProductVariantSerializer(serializers.ModelSerializer):
    final_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = ProductVariant
        fields = [
            "id", "product", "sku", "color", "size",
            "price_adjustment", "final_price", "status",
            "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = [
            "id", "product", "variant", "image_url", "alt_text",
            "is_primary", "position", "status",
        ]


class ProductDetailInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductDetail
        fields = [
            "id", "product", "full_description", "material", "origin",
            "weight", "height", "width", "length",
        ]


class ProductListSerializer(serializers.ModelSerializer):
    """Listagem leve para a vitrine. Nao expoe base_cost (custo interno)."""

    primary_image = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id", "name", "sku", "slug", "short_description", "price",
            "is_featured", "status", "category", "collection", "primary_image",
        ]

    def get_primary_image(self, obj):
        # usa o prefetch de images (sem query extra por produto)
        for image in obj.images.all():
            if image.is_primary:
                return image.image_url
        return None


class ProductRetrieveSerializer(ProductListSerializer):
    variants = ProductVariantSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    details = ProductDetailInfoSerializer(read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + [
            "variants", "images", "details", "created_at", "updated_at",
        ]


class ProductWriteSerializer(serializers.ModelSerializer):
    """Criacao/edicao (staff). Aqui o base_cost e permitido."""

    class Meta:
        model = Product
        fields = [
            "id", "name", "sku", "slug", "short_description", "price",
            "base_cost", "is_featured", "status", "category", "collection",
        ]


class FavoriteSerializer(serializers.ModelSerializer):
    # O usuario vem do token, nunca do corpo da requisicao.
    user = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = Favorite
        fields = ["id", "user", "product", "created_at"]
        read_only_fields = ["created_at"]
