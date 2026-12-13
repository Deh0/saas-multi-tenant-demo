from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.modules.catalog.models import (
    Category,
    Collection,
    Favorite,
    Product,
    ProductDetail,
    ProductImage,
    ProductVariant,
)

from .permissions import IsStaffOrReadOnly
from .serializers import (
    CategorySerializer,
    CollectionSerializer,
    FavoriteSerializer,
    ProductDetailInfoSerializer,
    ProductImageSerializer,
    ProductListSerializer,
    ProductRetrieveSerializer,
    ProductVariantSerializer,
    ProductWriteSerializer,
)


class ActiveOnlyForPublicMixin:
    """Visitantes e usuarios sem staff so enxergam registros ativos."""

    public_filter = {"status": "active"}

    def get_queryset(self):
        qs = super().get_queryset()
        user = getattr(self.request, "user", None)
        if not (user and user.is_staff):
            qs = qs.filter(**self.public_filter)
        return qs


class CategoryViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = Category.objects.all().order_by("pk")
    serializer_class = CategorySerializer
    permission_classes = [IsStaffOrReadOnly]


class CollectionViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = Collection.objects.all().order_by("pk")
    serializer_class = CollectionSerializer
    permission_classes = [IsStaffOrReadOnly]


class ProductViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = (
        Product.objects.select_related("category", "collection")
        .prefetch_related("images", "variants")
        .order_by("-created_at")
    )
    permission_classes = [IsStaffOrReadOnly]
    lookup_field = "slug"  # o React busca por /products/<slug>/
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["category", "collection", "status", "is_featured"]
    search_fields = ["name", "sku", "short_description"]
    ordering_fields = ["price", "created_at", "name"]

    def get_serializer_class(self):
        if self.action == "list":
            return ProductListSerializer
        if self.action == "retrieve":
            return ProductRetrieveSerializer
        return ProductWriteSerializer


class ProductVariantViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = ProductVariant.objects.select_related("product").order_by("pk")
    serializer_class = ProductVariantSerializer
    permission_classes = [IsStaffOrReadOnly]
    public_filter = {"status": "active", "product__status": "active"}
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["product", "status"]


class ProductImageViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = ProductImage.objects.select_related("product").order_by("position", "pk")
    serializer_class = ProductImageSerializer
    permission_classes = [IsStaffOrReadOnly]
    public_filter = {"status": "active", "product__status": "active"}
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["product", "variant", "is_primary"]


class ProductDetailViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = ProductDetail.objects.select_related("product").order_by("pk")
    serializer_class = ProductDetailInfoSerializer
    permission_classes = [IsStaffOrReadOnly]
    public_filter = {"product__status": "active"}
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["product"]


class FavoriteViewSet(viewsets.ModelViewSet):
    """Favoritos do proprio usuario logado."""

    serializer_class = FavoriteSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        # drf-spectacular gera o schema sem usuario real
        if getattr(self, "swagger_fake_view", False):
            return Favorite.objects.none()
        return Favorite.objects.filter(user=self.request.user).order_by("-created_at")
