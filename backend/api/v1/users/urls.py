from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from apps.shared.users.tenant_jwt_views import TenantTokenObtainPairView

from .views import AuditLogView, MeView, RegisterView

urlpatterns = [
    # POST {"email": "...", "password": "..."} -> {"access": "...", "refresh": "..."}
    # O token leva o schema da loja e só é aceito nela (apps/shared/users/tenant_jwt.py).
    path("token/", TenantTokenObtainPairView.as_view(), name="token_obtain_pair"),
    # POST {"refresh": "..."} -> {"access": "..."}
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    # GET com o header "X-Access-Token: Bearer <access>" -> dados do usuário logado
    path("me/", MeView.as_view(), name="me"),
    # POST {"email", "password", "name", "surname", "cpf"} -> cria a conta de cliente NESTA loja
    path("register/", RegisterView.as_view(), name="register"),
    # GET -> trilha de auditoria da loja (somente a equipe)
    path("audit/", AuditLogView.as_view(), name="audit"),
]
