from django.utils.text import slugify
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
from apps.modules.inventory.services import disponivel_da_variacao

MEDIDAS = ("weight", "height", "width", "length")


class CategorySerializer(serializers.ModelSerializer):
    # Opcional: se não vier, é gerado a partir do nome ("Cozinha Azul" -> "cozinha-azul").
    slug = serializers.SlugField(max_length=255, required=False)

    class Meta:
        model = Category
        fields = "__all__"

    def validate(self, attrs):
        if not attrs.get("slug") and attrs.get("name"):
            attrs["slug"] = slugify(attrs["name"])
        return attrs


class CollectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Collection
        fields = "__all__"


class ProductVariantSerializer(serializers.ModelSerializer):
    final_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    available_stock = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = [
            "id", "product", "sku", "color", "size",
            "price_adjustment", "final_price", "available_stock", "status",
            "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_available_stock(self, obj):
        return disponivel_da_variacao(obj)


class VariantSummarySerializer(serializers.ModelSerializer):
    """Variação resumida, embutida no produto (a vitrine escolhe qual vai ao carrinho)."""

    final_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    # Preço sem campanha e nome da campanha: a vitrine mostra "de R$ X por R$ Y" (RF072)
    base_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    campaign_name = serializers.SerializerMethodField()
    available_stock = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = ["id", "sku", "color", "size", "final_price", "base_price", "campaign_name", "available_stock"]

    def get_campaign_name(self, obj):
        return (obj.campaign or {}).get("nome")

    def get_available_stock(self, obj):
        # Usa o estoque já carregado pelo select_related/prefetch (sem query extra).
        stock = getattr(obj, "stock", None)
        return stock.available_quantity if stock else 0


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
    """Listagem leve para a vitrine. Não expõe base_cost (custo interno)."""

    primary_image = serializers.SerializerMethodField()
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    # Soma do disponível (quantidade - reservado) de todas as variações ativas
    available_stock = serializers.IntegerField(read_only=True, default=0)
    variants = serializers.SerializerMethodField()
    # Média e quantidade de avaliações publicadas (anotadas na view, ver reviews.services)
    rating_average = serializers.FloatField(read_only=True, default=None)
    rating_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Product
        fields = [
            "id", "name", "sku", "slug", "short_description", "price",
            "is_featured", "ncm", "status", "category", "category_name", "collection",
            "primary_image", "available_stock", "variants", "rating_average", "rating_count",
        ]

    def get_primary_image(self, obj):
        # usa o prefetch de images (sem query extra por produto)
        for image in obj.images.all():
            if image.is_primary:
                return image.image_url
        return None

    def get_variants(self, obj):
        ativas = [v for v in obj.variants.all() if v.status == "active"]
        return VariantSummarySerializer(ativas, many=True).data


class ProductRetrieveSerializer(ProductListSerializer):
    images = ProductImageSerializer(many=True, read_only=True)
    details = ProductDetailInfoSerializer(read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + [
            "images", "details", "created_at", "updated_at",
        ]


class ProductWriteSerializer(serializers.ModelSerializer):
    """Criação/edição (equipe da loja). Aqui o base_cost é permitido.

    Peso e medidas (usados no frete) ficam no ProductDetail; por conveniência,
    o painel pode enviá-los junto com o produto e eles são gravados lá.
    """

    weight = serializers.DecimalField(max_digits=10, decimal_places=3, required=False, allow_null=True, write_only=True)
    height = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True, write_only=True)
    width = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True, write_only=True)
    length = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True, write_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "name", "sku", "slug", "short_description", "price",
            "base_cost", "is_featured", "ncm", "status", "category", "collection",
            *MEDIDAS,
        ]

    def _separar_medidas(self, validated_data):
        return {campo: validated_data.pop(campo) for campo in MEDIDAS if campo in validated_data}

    def _salvar_medidas(self, product, medidas):
        if not any(valor is not None for valor in medidas.values()):
            return
        detalhes, _ = ProductDetail.objects.get_or_create(
            product=product, defaults={"full_description": product.short_description or product.name}
        )
        for campo, valor in medidas.items():
            setattr(detalhes, campo, valor)
        detalhes.save()

    def create(self, validated_data):
        medidas = self._separar_medidas(validated_data)
        product = super().create(validated_data)
        self._salvar_medidas(product, medidas)
        return product

    def update(self, instance, validated_data):
        medidas = self._separar_medidas(validated_data)
        product = super().update(instance, validated_data)
        self._salvar_medidas(product, medidas)
        return product


class FavoriteSerializer(serializers.ModelSerializer):
    # O usuário vem do token, nunca do corpo da requisição.
    user = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = Favorite
        fields = ["id", "user", "product", "created_at"]
        read_only_fields = ["created_at"]
