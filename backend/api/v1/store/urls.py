from django.urls import path

from .views import LogoView, StoreInfoView

urlpatterns = [
    path("", StoreInfoView.as_view(), name="store-info"),
    path("logo/", LogoView.as_view(), name="store-logo"),
]
