from django.urls import path

from .views import ChamadosView, ChamadoView, EncerrarView, OrcamentoView, ResponderView

urlpatterns = [
    path("", ChamadosView.as_view(), name="support"),
    path("<int:pk>/", ChamadoView.as_view(), name="support-detail"),
    path("<int:pk>/reply/", ResponderView.as_view(), name="support-reply"),
    path("<int:pk>/close/", EncerrarView.as_view(), name="support-close"),
    path("<int:pk>/quote/", OrcamentoView.as_view(), name="support-quote"),
]
