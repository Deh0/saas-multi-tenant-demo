from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import CartViewSet, ConcluirDevolucaoView, DecidirDevolucaoView, DevolucoesDaEquipeView, OrderViewSet

# SimpleRouter (sem a "página raiz" do DefaultRouter), porque a raiz aqui é a lista de pedidos.
router = SimpleRouter()
router.register(r"cart", CartViewSet, basename="cart")
router.register(r"", OrderViewSet, basename="orders")

urlpatterns = [
    # Antes das rotas do router (que usa o prefixo vazio para os pedidos)
    path("returns/", DevolucoesDaEquipeView.as_view(), name="returns"),
    path("returns/<int:pk>/decide/", DecidirDevolucaoView.as_view(), name="returns-decide"),
    path("returns/<int:pk>/complete/", ConcluirDevolucaoView.as_view(), name="returns-complete"),
] + router.urls
