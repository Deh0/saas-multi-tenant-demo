from django.db.models import F, Prefetch, Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.catalog.models import (
    Category,
    Collection,
    Favorite,
    Product,
    ProductDetail,
    ProductImage,
    ProductVariant,
)
from apps.modules.inventory.services import obter_estoque, variacao_padrao
from apps.shared.core.permissions import IsTenantStaff, is_tenant_staff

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

# Isolamento entre lojas: não há filtro por tenant aqui porque cada loja tem as
# PRÓPRIAS tabelas, no schema dela. O django-tenants troca o schema da conexão a
# cada requisição (pelo domínio acessado), então estas consultas só enxergam a loja atual.


class ActiveOnlyForPublicMixin:
    """Visitantes e clientes só enxergam registros ativos; a equipe da loja vê todos."""

    public_filter = {"status": "active"}

    def get_queryset(self):
        qs = super().get_queryset()
        if not is_tenant_staff(self.request.user, getattr(self.request, "tenant", None)):
            qs = qs.filter(**self.public_filter)
        return qs


class CategoryViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = Category.objects.all().order_by("name")
    serializer_class = CategorySerializer
    permission_classes = [IsStaffOrReadOnly]


class CollectionViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = Collection.objects.all().order_by("pk")
    serializer_class = CollectionSerializer
    permission_classes = [IsStaffOrReadOnly]


class ProductViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    """Produtos da vitrine e do painel.

    Filtros (query string): ?category=<id>, ?collection=<id>, ?status=, ?is_featured=,
    ?slug=<slug>, ?search=<texto>, ?ordering=price|-price|name|created_at
    """

    queryset = (
        Product.objects.select_related("category", "collection")
        .prefetch_related(
            "images",
            Prefetch("variants", queryset=ProductVariant.objects.select_related("stock").order_by("id")),
        )
        .annotate(
            # Disponível = quantidade - reservado, somado nas variações ativas
            available_stock=Coalesce(
                Sum(
                    F("variants__stock__quantity") - F("variants__stock__reserved_quantity"),
                    filter=Q(variants__status="active"),
                ),
                0,
            )
        )
        .order_by("-created_at")
    )
    permission_classes = [IsStaffOrReadOnly]
    lookup_field = "slug"  # o React busca por /products/<slug>/
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["category", "collection", "status", "is_featured", "slug"]
    search_fields = ["name", "sku", "short_description"]
    ordering_fields = ["price", "created_at", "name"]

    def get_queryset(self):
        # Média das avaliações publicadas (subconsulta: não duplica as linhas do join das variações)
        from apps.modules.reviews.services import anotar_notas

        return anotar_notas(super().get_queryset())

    def get_serializer_class(self):
        if self.action == "list":
            return ProductListSerializer
        if self.action == "retrieve":
            return ProductRetrieveSerializer
        return ProductWriteSerializer

    def perform_create(self, serializer):
        product = serializer.save()
        # Todo produto nasce com a variação padrão (sem cor/tamanho), que é onde
        # ficam o estoque e o preço final. Variações extras são criadas em /variants/.
        obter_estoque(variacao_padrao(product))  # estoque zerado, pronto para receber entradas


class ProductVariantViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = ProductVariant.objects.select_related("product", "stock").order_by("pk")
    serializer_class = ProductVariantSerializer
    permission_classes = [IsStaffOrReadOnly]
    public_filter = {"status": "active", "product__status": "active"}
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["product", "status"]

    def perform_create(self, serializer):
        # Cada variação tem o seu estoque (começa zerado).
        obter_estoque(serializer.save())


class ProductImageViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = ProductImage.objects.select_related("product").order_by("position", "pk")
    serializer_class = ProductImageSerializer
    permission_classes = [IsStaffOrReadOnly]
    public_filter = {"status": "active", "product__status": "active"}
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["product", "variant", "is_primary"]

    def update(self, request, *args, **kwargs):
        # O banco aceita só UMA foto principal por produto: para trocar, a atual é desmarcada
        # ANTES da validação (senão a restrição de unicidade recusa), tudo na mesma transação.
        from django.db import transaction

        with transaction.atomic():
            if str(request.data.get("is_primary", "")).lower() in ("true", "1"):
                imagem = self.get_object()
                ProductImage.objects.filter(product=imagem.product).exclude(pk=imagem.pk).update(is_primary=False)
            return super().update(request, *args, **kwargs)

    def perform_destroy(self, instance):
        from apps.shared.core.uploads import apagar_arquivo

        apagar_arquivo(instance.image_url)  # não deixa o arquivo órfão no disco/Spaces
        instance.delete()


class ProductDetailViewSet(ActiveOnlyForPublicMixin, viewsets.ModelViewSet):
    queryset = ProductDetail.objects.select_related("product").order_by("pk")
    serializer_class = ProductDetailInfoSerializer
    permission_classes = [IsStaffOrReadOnly]
    public_filter = {"product__status": "active"}
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["product"]


class FavoriteViewSet(viewsets.ModelViewSet):
    """Favoritos do próprio usuário logado."""

    serializer_class = FavoriteSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        # drf-spectacular gera o schema sem usuário real
        if getattr(self, "swagger_fake_view", False):
            return Favorite.objects.none()
        return Favorite.objects.filter(user=self.request.user).order_by("-created_at")


class UploadImagemProdutoView(APIView):
    """POST multipart {image, alt_text?, is_primary?} em /api/v1/catalog/products/<slug>/upload-image/.

    A imagem é validada e regravada em WebP (sem metadados) por apps/shared/core/uploads.py.
    """

    permission_classes = [IsTenantStaff]
    parser_classes = [MultiPartParser]

    def post(self, request, slug):
        from apps.shared.core.uploads import ImagemInvalida, salvar_imagem, url_publica

        produto = get_object_or_404(Product, slug=slug)
        try:
            caminho = salvar_imagem(request.FILES.get("image"))
        except ImagemInvalida as erro:
            return Response({"image": [str(erro)]}, status=status.HTTP_400_BAD_REQUEST)
        primeira = not produto.images.exists()
        principal = primeira or str(request.data.get("is_primary", "")).lower() in ("true", "1")
        if principal:
            produto.images.update(is_primary=False)
        imagem = ProductImage.objects.create(
            product=produto,
            image_url=url_publica(caminho, request),
            alt_text=(request.data.get("alt_text") or produto.name)[:255],
            is_primary=principal,
            position=produto.images.count(),
        )
        return Response(ProductImageSerializer(imagem).data, status=status.HTTP_201_CREATED)
