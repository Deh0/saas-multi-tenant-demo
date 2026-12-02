from rest_framework import viewsets

from api.v1.serializer import ProductSerializer
from apps.modules.catalog.models import Product


class ProductViewSet(viewsets.ModelViewSet):
    """CRUD de produtos do tenant atual.

    O django-tenants já isola os dados pelo schema do PostgreSQL (cada empresa
    tem suas próprias tabelas). Mesmo assim, filtramos por `request.tenant`
    como uma segunda camada de proteção.
    """

    serializer_class = ProductSerializer

    def get_queryset(self):
        return Product.objects.filter(tenant=self.request.tenant).order_by("name")

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)
