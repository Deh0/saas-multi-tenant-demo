from rest_framework.routers import SimpleRouter

from .views import NotificacaoViewSet

router = SimpleRouter()
router.register(r"", NotificacaoViewSet, basename="notifications")

urlpatterns = router.urls
