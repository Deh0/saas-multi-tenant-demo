
# responde nos domínios das lojas. API de catalog, pedidos, login da API
# Admin e tenants 

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/', include('api.v1.catalog.urls')),
    path('api-auth/', include('rest_framework.urls')),
]