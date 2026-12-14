# apps/shared/users/tenant_jwt.py
"""
Autenticação JWT ciente de tenant (somente a classe de autenticação).

IMPORTANTE: este módulo é carregado pelo próprio DRF via REST_FRAMEWORK
(DEFAULT_AUTHENTICATION_CLASSES). Por isso NÃO pode importar rest_framework_simplejwt.views
nem nada que importe as views do DRF (senão dá import circular).
A view de login fica em tenant_jwt_views.py.

Cada loja tem seus próprios usuários e os IDs se repetem entre schemas. Sem a
checagem abaixo, um token emitido no tenant A seria aceito no tenant B e poderia
autenticar como "o usuário de mesmo ID" de lá.
"""
from django.db import connection
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken

# Com senha provisória, só estas rotas funcionam até a pessoa criar a própria senha (RF033.1)
LIBERADAS_COM_SENHA_PROVISORIA = ("/api/v1/auth/me/", "/api/v1/auth/password-change/", "/api/v1/auth/logout/")


class TenantJWTAuthentication(JWTAuthentication):
    def get_validated_token(self, raw_token):
        token = super().get_validated_token(raw_token)
        if token.get("schema") != connection.schema_name:
            raise InvalidToken("Este token não pertence a este tenant.")
        return token

    def authenticate(self, request):
        resultado = super().authenticate(request)
        if resultado is not None:
            user, _ = resultado
            if getattr(user, "must_change_password", False) and request.path not in LIBERADAS_COM_SENHA_PROVISORIA:
                # 403 (e não 401): a sessão é válida, mas falta criar a senha definitiva
                raise PermissionDenied(
                    {"detail": "Crie a sua senha para continuar.", "code": "password_change_required"}
                )
        return resultado
