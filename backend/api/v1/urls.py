from django.urls import include, path
from rest_framework import routers

from api.v1.users.views import UserViewSet
from apps.shared.core.views import saude

router = routers.DefaultRouter()
router.register(r"users", UserViewSet)

urlpatterns = [
    path("", include(router.urls)),
    path("health/", saude, name="health"),
    path("auth/", include("api.v1.users.urls")),
    path("catalog/", include("api.v1.catalog.urls")),
    path("inventory/", include("api.v1.inventory.urls")),
    path("orders/", include("api.v1.orders.urls")),
    path("payments/", include("api.v1.payments.urls")),
    path("nfe/", include("api.v1.nfe.urls")),
    path("shipping/", include("api.v1.shipping.urls")),
    path("settings/", include("api.v1.settings.urls")),
    path("store/", include("api.v1.store.urls")),
    path("coupons/", include("api.v1.coupons.urls")),
    path("reviews/", include("api.v1.reviews.urls")),
    # ERP (sistema de gestão)
    path("finance/", include("api.v1.finance.urls")),
    path("purchases/", include("api.v1.purchases.urls")),
    path("customers/", include("api.v1.customers.urls")),
    path("staff/", include("api.v1.staff.urls")),
    path("notifications/", include("api.v1.notifications.urls")),
    path("production/", include("api.v1.production.urls")),
    path("campaigns/", include("api.v1.campaigns.urls")),
    path("support/", include("api.v1.support.urls")),
    path("emails/", include("api.v1.emails.urls")),
]
