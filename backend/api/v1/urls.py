from django.urls import include, path
from rest_framework import routers

from api.v1.users.views import UserViewSet

router = routers.DefaultRouter()
router.register(r"users", UserViewSet)

urlpatterns = [
    path("", include(router.urls)),
    path("auth/", include("api.v1.users.urls")),
    path("catalog/", include("api.v1.catalog.urls")),
    path("inventory/", include("api.v1.inventory.urls")),
    path("orders/", include("api.v1.orders.urls")),
]
