from rest_framework.routers import SimpleRouter

from .views import CartViewSet, OrderViewSet

# SimpleRouter (sem a "página raiz" do DefaultRouter), porque a raiz aqui é a lista de pedidos.
router = SimpleRouter()
router.register(r"cart", CartViewSet, basename="cart")
router.register(r"", OrderViewSet, basename="orders")

urlpatterns = router.urls
