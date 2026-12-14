from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import CargoViewSet, FuncionarioViewSet, IndicadoresView, ModulosView

router = SimpleRouter()
router.register(r"roles", CargoViewSet, basename="staff-roles")
router.register(r"employees", FuncionarioViewSet, basename="staff-employees")

urlpatterns = router.urls + [
    path("indicators/", IndicadoresView.as_view(), name="staff-indicators"),
    path("modules/", ModulosView.as_view(), name="staff-modules"),
]
