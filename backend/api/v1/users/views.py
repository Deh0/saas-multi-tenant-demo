from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import permissions, status, viewsets
from rest_framework.generics import CreateAPIView, ListAPIView, RetrieveAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.shared.core.permissions import IsTenantStaff
from apps.shared.core.throttling import LimiteDeTaxa
from apps.shared.users import senhas
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog

from .serializers import (
    AuditLogSerializer,
    ChangePasswordSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetSerializer,
    RegisterSerializer,
    UserSerializer,
)


class UserViewSet(viewsets.ModelViewSet):
    """Gestão de usuários: somente administradores."""

    queryset = get_user_model().objects.all().order_by("email")
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAdminUser]


class MeView(RetrieveAPIView):
    """Retorna os dados do usuário logado (útil para o frontend após o login)."""

    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class RegisterView(CreateAPIView):
    """Cadastro de cliente. Aberto ao público; depois o cliente faz login em /auth/token/."""

    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    authentication_classes = []  # cadastro não usa sessão/JWT (evita exigir CSRF)
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "cadastro"  # evita cadastros em massa por robôs (RNF007)

    def create(self, request, *args, **kwargs):
        # Enquanto a plataforma não é lançada, ninguém cria conta (CADASTRO_ABERTO=False)
        if not settings.CADASTRO_ABERTO:
            return Response(
                {"detail": "O cadastro de novos clientes ainda não está aberto."}, status=status.HTTP_403_FORBIDDEN
            )
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        user = serializer.save()
        registrar(self.request, AuditLog.CADASTRO, user=user)


class AuditLogView(ListAPIView):
    """Trilha de auditoria da loja (somente leitura, só para a equipe). Filtro: ?action=login"""

    serializer_class = AuditLogSerializer
    permission_classes = [IsTenantStaff]

    def get_queryset(self):
        qs = AuditLog.objects.all()
        if self.request.query_params.get("action"):
            qs = qs.filter(action=self.request.query_params["action"])
        return qs


# ------------------------------------------------------------------ senhas (RF004 / RF005)

RESPOSTA_REDEFINICAO = (
    "Se existir uma conta com este e-mail, enviamos um link para criar uma nova senha. "
    "Confira também a caixa de spam."
)


class PasswordResetView(APIView):
    """POST {"email"}: envia o link de "Esqueci minha senha". Resposta sempre igual."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "senha"

    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        senhas.pedir_redefinicao(request, serializer.validated_data["email"])
        return Response({"detail": RESPOSTA_REDEFINICAO})


class PasswordResetConfirmView(APIView):
    """POST {"uid", "token", "new_password"}: define a nova senha a partir do link do e-mail."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "senha"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dados = serializer.validated_data
        try:
            user = senhas.usuario_do_link(dados["uid"], dados["token"])
        except senhas.LinkInvalido:
            return Response(
                {"detail": 'Este link é inválido ou expirou. Peça um novo em "Esqueci minha senha".'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            senhas.definir_nova_senha(request, user, dados["new_password"], AuditLog.SENHA_REDEFINIDA)
        except DjangoValidationError as erro:
            return Response({"new_password": erro.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Senha alterada. Você já pode entrar com a nova senha."})


class ChangePasswordView(APIView):
    """POST {"current_password", "new_password"}: troca a senha de quem está logado."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "senha"

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dados = serializer.validated_data
        if not request.user.check_password(dados["current_password"]):
            return Response({"current_password": ["Senha atual incorreta."]}, status=status.HTTP_400_BAD_REQUEST)
        try:
            senhas.definir_nova_senha(request, request.user, dados["new_password"], AuditLog.SENHA_ALTERADA)
        except DjangoValidationError as erro:
            return Response({"new_password": erro.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Senha alterada. Entre novamente nos outros dispositivos."})
