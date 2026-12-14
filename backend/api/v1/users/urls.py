from django.urls import path

from apps.shared.users.tenant_jwt_views import LogoutView, TenantTokenObtainPairView, TenantTokenRefreshView

from .views import (
    AuditLogView,
    ChangePasswordView,
    DeleteAccountView,
    ExportMyDataView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetView,
    PrivacyView,
    RegisterView,
    ResendVerificationView,
    VerifyEmailView,
)

urlpatterns = [
    # POST {"email": "...", "password": "..."} -> {"access": "...", "refresh": "..."}
    # O token leva o schema da loja e só é aceito nela (apps/shared/users/tenant_jwt.py).
    path("token/", TenantTokenObtainPairView.as_view(), name="token_obtain_pair"),
    # POST {"refresh": "..."} -> {"access": "...", "refresh": "..."} (o refresh antigo é revogado)
    path("token/refresh/", TenantTokenRefreshView.as_view(), name="token_refresh"),
    # POST {"refresh": "..."} -> encerra a sessão no servidor
    path("logout/", LogoutView.as_view(), name="logout"),
    # GET com o header "X-Access-Token: Bearer <access>" -> dados do usuário logado
    path("me/", MeView.as_view(), name="me"),
    # LGPD: exportar dados, preferências de privacidade e excluir conta
    path("me/export/", ExportMyDataView.as_view(), name="me_export"),
    path("me/privacy/", PrivacyView.as_view(), name="me_privacy"),
    path("me/delete/", DeleteAccountView.as_view(), name="me_delete"),
    # POST {"email", "password", "name", "surname", "cpf"} -> cria a conta de cliente NESTA loja
    path("register/", RegisterView.as_view(), name="register"),
    # GET -> trilha de auditoria da loja (somente a equipe)
    # Recuperação de senha por e-mail e troca de senha logado
    path("password-reset/", PasswordResetView.as_view(), name="password_reset"),
    path("password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("password-change/", ChangePasswordView.as_view(), name="password_change"),
    path("verify-email/", VerifyEmailView.as_view(), name="verify_email"),
    path("verify-email/resend/", ResendVerificationView.as_view(), name="verify_email_resend"),
    path("audit/", AuditLogView.as_view(), name="audit"),
]
