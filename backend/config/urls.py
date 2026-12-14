# Rotas das LOJAS (cada tenant). As do domínio público ficam em config/urls_public.py.
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("api.v1.urls")),
    # Documentação da API (OpenAPI/Swagger), gerada pelo drf-spectacular
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api-auth/", include("rest_framework.urls")),
]

# Em desenvolvimento (DEBUG), o próprio Django entrega as fotos enviadas. Em produção quem
# entrega é o nginx (só as fotos de produto; veja frontend/docker/nginx.conf).
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
