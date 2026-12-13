from django.urls import path

from .views import LabelView, TrackingView

urlpatterns = [
    path("orders/<int:order_id>/label/", LabelView.as_view(), name="shipping-label"),
    path("orders/<int:order_id>/tracking/", TrackingView.as_view(), name="shipping-tracking"),
]
