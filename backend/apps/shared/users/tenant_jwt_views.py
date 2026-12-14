# apps/shared/users/tenant_jwt_views.py
"""Login da API: emite o token JWT com o schema do tenant dentro.

Proteções contra tentativas em massa de senha (RF002/RNF004/RNF111):
- depois de LOGIN_MAX_TENTATIVAS senhas erradas seguidas, a conta fica bloqueada
  por LOGIN_BLOQUEIO_MINUTOS (bloqueio TEMPORÁRIO: um bloqueio permanente deixaria
  qualquer pessoa trancar a conta de outra só errando a senha de propósito);
- limite de requisições por IP (throttle "login");
- mensagem de erro sempre genérica ("e-mail ou senha inválidos"), para não revelar
  quais e-mails existem;
- toda tentativa fica na trilha de auditoria (AuditLog).
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.utils import timezone
from rest_framework import exceptions, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.shared.core.throttling import LimiteDeTaxa

from .auditoria import registrar
from .models import AuditLog

MENSAGEM_GENERICA = "E-mail ou senha inválidos."


class ContaBloqueada(exceptions.AuthenticationFailed):
    default_detail = "Muitas tentativas de login. Aguarde alguns minutos ou redefina sua senha."
    default_code = "conta_bloqueada"


class TenantTokenObtainPairSerializer(TokenObtainPairSerializer):
    default_error_messages = {"no_active_account": MENSAGEM_GENERICA}

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["schema"] = connection.schema_name
        return token

    def validate(self, attrs):
        request = self.context.get("request")
        email = (attrs.get(self.username_field) or "").strip().lower()
        attrs[self.username_field] = email
        user = get_user_model().objects.filter(email=email).first()

        if user is not None and user.is_locked:
            registrar(request, AuditLog.LOGIN_FALHOU, user=user, motivo="conta_bloqueada")
            raise ContaBloqueada()

        try:
            dados = super().validate(attrs)
        except exceptions.AuthenticationFailed:
            self._registrar_falha(request, user, email)
            raise exceptions.AuthenticationFailed(MENSAGEM_GENERICA, code="no_active_account")

        if self.user.failed_login_attempts or self.user.locked_until:
            self.user.failed_login_attempts = 0
            self.user.locked_until = None
            self.user.save(update_fields=["failed_login_attempts", "locked_until"])
        registrar(request, AuditLog.LOGIN, user=self.user)
        return dados

    def _registrar_falha(self, request, user, email):
        if user is None:
            registrar(request, AuditLog.LOGIN_FALHOU, email=email, motivo="email_inexistente")
            return
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.LOGIN_MAX_TENTATIVAS:
            user.locked_until = timezone.now() + timedelta(minutes=settings.LOGIN_BLOQUEIO_MINUTOS)
            user.failed_login_attempts = 0
            registrar(request, AuditLog.CONTA_BLOQUEADA, user=user, minutos=settings.LOGIN_BLOQUEIO_MINUTOS)
        else:
            registrar(request, AuditLog.LOGIN_FALHOU, user=user, motivo="senha_incorreta")
        user.save(update_fields=["failed_login_attempts", "locked_until"])


class TenantTokenObtainPairView(TokenObtainPairView):
    serializer_class = TenantTokenObtainPairSerializer
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "login"


# ------------------------------------------------------------------ renovação e logout


def _refresh_da_loja(token_texto):
    """Valida um refresh token e garante que ele é desta loja e de um usuário apto."""
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import RefreshToken

    try:
        refresh = RefreshToken(token_texto)
    except TokenError as erro:
        raise exceptions.AuthenticationFailed("Sessão expirada. Entre novamente.") from erro
    if refresh.get("schema") != connection.schema_name:
        raise exceptions.AuthenticationFailed("Este token não pertence a esta loja.")
    user = get_user_model().objects.filter(pk=refresh.get("user_id")).first()
    if user is None or not user.is_active or user.is_locked:
        raise exceptions.AuthenticationFailed("Sessão encerrada. Entre novamente.")
    return refresh, user


class TenantTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        _refresh_da_loja(attrs["refresh"])
        return super().validate(attrs)


class TenantTokenRefreshView(TokenRefreshView):
    """POST {"refresh"} -> {"access", "refresh"}: com rotação, o refresh antigo deixa de valer."""

    serializer_class = TenantTokenRefreshSerializer


class LogoutView(APIView):
    """POST {"refresh"}: revoga a sessão no servidor (RF007), e não só no navegador."""

    permission_classes = [permissions.AllowAny]  # funciona mesmo com o access token já vencido
    authentication_classes = []

    def post(self, request):
        texto = request.data.get("refresh")
        if not texto:
            return Response({"detail": "Informe o refresh token."}, status=400)
        try:
            refresh, user = _refresh_da_loja(texto)
        except exceptions.AuthenticationFailed as erro:
            # Sem classes de autenticação o DRF transformaria isso em 403; respondemos 401 explicitamente.
            return Response({"detail": erro.detail}, status=401)
        refresh.blacklist()
        registrar(request, AuditLog.LOGOUT, user=user)
        return Response(status=204)


def revogar_sessoes(user):
    """Encerra todas as sessões do usuário (ex.: depois de trocar ou redefinir a senha)."""
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)
