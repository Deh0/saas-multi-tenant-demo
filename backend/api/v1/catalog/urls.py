from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    CategoryViewSet,
    CollectionViewSet,
    FavoriteViewSet,
    ProductDetailViewSet,
    ProductImageViewSet,
    ProductVariantViewSet,
    ProductViewSet,
    UploadImagemProdutoView,
)

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("collections", CollectionViewSet, basename="collection")
router.register("products", ProductViewSet, basename="product")
router.register("variants", ProductVariantViewSet, basename="variant")
router.register("images", ProductImageViewSet, basename="product-image")
router.register("product-details", ProductDetailViewSet, basename="product-detail")
router.register("favorites", FavoriteViewSet, basename="favorite")

urlpatterns = [
    # Antes do router, que também usa o prefixo products/
    path("products/<slug:slug>/upload-image/", UploadImagemProdutoView.as_view(), name="product-upload-image"),
] + router.urls
