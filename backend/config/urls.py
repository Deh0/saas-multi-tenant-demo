
# responde nos domínios das lojas. API de catalog, pedidos, login da API
# Admin e tenants 
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenRefreshView
from apps.shared.users.tenant_jwt_views import TenantTokenObtainPairView
from django.contrib import admin


urlpatterns = [
    path('admin/', admin.site.urls),
    path("api/v1/auth/token/", TenantTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/v1/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path('api/v1/', include('api.v1.catalog.urls')),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),


]