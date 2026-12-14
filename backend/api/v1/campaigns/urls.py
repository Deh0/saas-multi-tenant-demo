from rest_framework.routers import SimpleRouter

from .views import CampanhaViewSet

router = SimpleRouter()
router.register(r"", CampanhaViewSet, basename="campaigns")

urlpatterns = router.urls
