from rest_framework.routers import DefaultRouter

from .views import (
    CategoryViewSet,
    CollectionViewSet,
    FavoriteViewSet,
    ProductDetailViewSet,
    ProductImageViewSet,
    ProductVariantViewSet,
    ProductViewSet,
)

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("collections", CollectionViewSet, basename="collection")
router.register("products", ProductViewSet, basename="product")
router.register("variants", ProductVariantViewSet, basename="variant")
router.register("images", ProductImageViewSet, basename="product-image")
router.register("product-details", ProductDetailViewSet, basename="product-detail")
router.register("favorites", FavoriteViewSet, basename="favorite")

urlpatterns = router.urls
