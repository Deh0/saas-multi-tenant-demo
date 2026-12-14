from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import EquipeView, EtapaConcluirView, IndicadoresView, OrdemViewSet, TemposView

router = SimpleRouter()
router.register(r"orders", OrdemViewSet, basename="production-orders")

urlpatterns = router.urls + [
    path("stages/<int:pk>/done/", EtapaConcluirView.as_view(), name="production-stage-done"),
    path("indicators/", IndicadoresView.as_view(), name="production-indicators"),
    path("times/", TemposView.as_view(), name="production-times"),
    path("team/", EquipeView.as_view(), name="production-team"),
]
