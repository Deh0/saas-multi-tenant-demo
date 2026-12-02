from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/', include('api.v1.urls')),
    path('api-auth/', include('rest_framework.urls')),
    path('', include("apps.shared.tenants.urls")),
]
