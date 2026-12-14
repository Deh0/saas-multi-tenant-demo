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

from django.contrib.auth import get_user_model
from django.contrib.auth.models import update_last_login
from django.db import connection
from rest_framework import exceptions, permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenObtainSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.shared.core.throttling import LimiteDeTaxa

from . import bloqueio, totp
from .auditoria import registrar
from .models import AuditLog

MENSAGEM_GENERICA = "E-mail ou senha inválidos."


class ContaBloqueada(exceptions.AuthenticationFailed):
    default_detail = "Muitas tentativas de login. Aguarde alguns minutos ou redefina sua senha."
    default_code = "conta_bloqueada"


class CodigoNecessario(exceptions.AuthenticationFailed):
    """Senha certa, mas a conta tem verificação em duas etapas: o app pede o código."""

    def __init__(self, mensagem="Digite o código de 6 dígitos do seu app autenticador."):
        super().__init__({"detail": mensagem, "code": "otp_required"})


class TenantTokenObtainPairSerializer(TokenObtainPairSerializer):
    default_error_messages = {"no_active_account": MENSAGEM_GENERICA}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Código do app autenticador (só para contas com verificação em duas etapas)
        self.fields["otp"] = serializers.CharField(required=False, allow_blank=True, write_only=True)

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
            # Só confere e-mail e senha (ainda NÃO gera os tokens: falta o 2FA)
            TokenObtainSerializer.validate(self, attrs)
        except exceptions.AuthenticationFailed:
            bloqueio.registrar_falha(request, user, email)
            raise exceptions.AuthenticationFailed(MENSAGEM_GENERICA, code="no_active_account")

        if totp.ativo(self.user):
            codigo = attrs.get("otp")
            if not codigo:
                raise CodigoNecessario()  # não conta como erro: é a primeira etapa
            if not totp.verificar(self.user, codigo):
                # Conta como tentativa errada: 6 dígitos não podem ser testados na força bruta
                bloqueio.registrar_falha(request, self.user, email)
                raise CodigoNecessario("Código inválido ou expirado. Confira o app e tente de novo.")

        refresh = self.get_token(self.user)
        if api_settings.UPDATE_LAST_LOGIN:
            update_last_login(None, self.user)
        bloqueio.registrar_sucesso(request, self.user)
        return {"refresh": str(refresh), "access": str(refresh.access_token)}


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
