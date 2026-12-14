from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import CategoriaViewSet, ContasProximasView, ExportarView, FluxoDeCaixaView, LancamentoViewSet, MetaView

router = SimpleRouter()
router.register(r"categories", CategoriaViewSet, basename="finance-categories")
router.register(r"entries", LancamentoViewSet, basename="finance-entries")

urlpatterns = router.urls + [
    path("cashflow/", FluxoDeCaixaView.as_view(), name="finance-cashflow"),
    path("upcoming/", ContasProximasView.as_view(), name="finance-upcoming"),
    path("export/", ExportarView.as_view(), name="finance-export"),
    path("goal/", MetaView.as_view(), name="finance-goal"),
]
