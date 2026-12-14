from rest_framework.routers import SimpleRouter

from .views import CouponViewSet

router = SimpleRouter()
router.register(r"", CouponViewSet, basename="coupons")

urlpatterns = router.urls
