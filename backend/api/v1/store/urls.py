from django.urls import path

from .views import StoreInfoView

urlpatterns = [path("", StoreInfoView.as_view(), name="store-info")]
