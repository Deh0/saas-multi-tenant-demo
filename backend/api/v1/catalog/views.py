from rest_framework import permissions, viewsets

from apps.modules.catalog.models import Product
from apps.modules.catalog.serializers import ProductSerializer


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProductSerializer
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        return Product.objects.filter(status="active").order_by("name")
