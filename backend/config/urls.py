from django.contrib import admin
from django.urls import include, path

# Rotas das LOJAS (cada tenant). As do domínio público ficam em config/urls_public.py.

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("api.v1.urls")),
    path("api-auth/", include("rest_framework.urls")),
]
