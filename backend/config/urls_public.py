# Responde no domínio da plataforma como localhost. 
# Fica o que gerencia aas lojas, lista de tenants, cadastro de lojas, etc. 
# Admin, api, v1...

from django.contrib import admin
from django.urls import path
from apps.shared.tenants.views import tenant_list
from django.http import HttpResponse


def home(request):
    return HttpResponse("Bribatti SaaS - Plataforma em desenvolvimento")


urlpatterns = [
    path("", home, name="home"),
    path('admin/', admin.site.urls),
    path('tenants/', tenant_list),
]