from django.urls import path

from .views import ModelosView, ModeloView, PreviaView

urlpatterns = [
    path("templates/", ModelosView.as_view(), name="email-templates"),
    path("templates/<str:evento>/", ModeloView.as_view(), name="email-template"),
    path("templates/<str:evento>/preview/", PreviaView.as_view(), name="email-template-preview"),
]
