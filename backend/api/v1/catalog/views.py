from django.db.models import F, Q, Sum
from django.db.models.functions import Coalesce
from rest_framework import viewsets

from apps.modules.catalog.models import Category, Product
from apps.shared.core.permissions import IsTenantStaffOrReadOnly, is_tenant_staff

from .serializers import CategorySerializer, ProductSerializer


class TenantStaffViewMixin:
    """Base para os recursos do catálogo.

    - Isolamento: o django-tenants já separa os dados pelo schema do PostgreSQL
      (cada loja tem suas próprias tabelas). Mesmo assim filtramos por
      `request.tenant`, como uma segunda camada de proteção.
    - Visibilidade: clientes e visitantes só veem itens ativos; a equipe da loja
      vê todos (inclusive inativos), para poder gerenciá-los no painel.
    """

    permission_classes = [IsTenantStaffOrReadOnly]

    def base_queryset(self):
        qs = self.queryset.filter(tenant=self.request.tenant)
        if not is_tenant_staff(self.request.user, self.request.tenant):
            qs = qs.filter(status="active")
        return qs

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)


class CategoryViewSet(TenantStaffViewMixin, viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    def get_queryset(self):
        return self.base_queryset().order_by("name")


class ProductViewSet(TenantStaffViewMixin, viewsets.ModelViewSet):
    """CRUD de produtos.

    Filtros (query string): ?category=<id>, ?search=<texto>, ?slug=<slug>
    """

    queryset = Product.objects.all()
    serializer_class = ProductSerializer

    def get_queryset(self):
        qs = (
            self.base_queryset()
            .select_related("category")
            .prefetch_related("images")
            .annotate(
                available_stock=Coalesce(
                    Sum(
                        F("stocks__quantity") - F("stocks__reserved_quantity"),
                        filter=Q(stocks__product_variant__isnull=True),
                    ),
                    0,
                )
            )
            .order_by("name")
        )
        params = self.request.query_params
        if params.get("category"):
            qs = qs.filter(category_id=params["category"])
        if params.get("search"):
            qs = qs.filter(Q(name__icontains=params["search"]) | Q(short_description__icontains=params["search"]))
        if params.get("slug"):
            qs = qs.filter(slug=params["slug"])
        return qs
