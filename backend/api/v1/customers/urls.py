from django.urls import path

from .views import ClientesView, ConfiguracaoView, CupomExclusivoView, IndicadoresView, PerfilView, RevelarCpfView

urlpatterns = [
    path("", ClientesView.as_view(), name="customers"),
    path("indicators/", IndicadoresView.as_view(), name="customers-indicators"),
    path("settings/", ConfiguracaoView.as_view(), name="customers-settings"),
    path("<int:pk>/", PerfilView.as_view(), name="customers-profile"),
    path("<int:pk>/reveal-cpf/", RevelarCpfView.as_view(), name="customers-reveal-cpf"),
    path("<int:pk>/coupon/", CupomExclusivoView.as_view(), name="customers-coupon"),
]
