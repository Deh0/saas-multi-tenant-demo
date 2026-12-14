from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AlertasView, PurchaseOrderViewSet, SugestoesView, SupplierViewSet

router = SimpleRouter()
router.register(r"suppliers", SupplierViewSet, basename="suppliers")
router.register(r"orders", PurchaseOrderViewSet, basename="purchase-orders")

urlpatterns = router.urls + [
    path("alerts/", AlertasView.as_view(), name="purchase-alerts"),
    path("suggestions/", SugestoesView.as_view(), name="purchase-suggestions"),
]
