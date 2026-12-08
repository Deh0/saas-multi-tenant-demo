# Rotas do domínio PÚBLICO (a própria plataforma, ex.: minhaplataforma.com.br).
#
# O django-tenants usa este arquivo quando o domínio acessado é o do tenant público ou
# não pertence a nenhuma loja (SHOW_PUBLIC_IF_NO_TENANT_FOUND). As APIs de loja
# (catálogo, carrinho, pedidos) NÃO ficam aqui, porque as tabelas delas só existem
# nos schemas das lojas.
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),  # admin da plataforma: planos, lojas, domínios
    path("", include("apps.shared.tenants.urls")),
]
