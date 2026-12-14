from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import permissions, status, viewsets
from rest_framework.generics import CreateAPIView, ListAPIView, RetrieveUpdateAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.shared.core.emails import nome_da_loja
from apps.shared.core.permissions import IsTenantStaff
from apps.shared.core.throttling import LimiteDeTaxa
from apps.shared.users import lgpd, senhas, totp, verificacao_email
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog

from .serializers import (
    AuditLogSerializer,
    ChangePasswordSerializer,
    DeleteAccountSerializer,
    MeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetSerializer,
    PrivacySerializer,
    RegisterSerializer,
    UserSerializer,
)


class UserViewSet(viewsets.ModelViewSet):
    """Gestão de usuários: somente administradores."""

    queryset = get_user_model().objects.all().order_by("email")
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAdminUser]


class MeView(RetrieveUpdateAPIView):
    """GET: dados do usuário logado. PATCH: corrige nome, telefone etc. (LGPD art. 18, III)."""

    serializer_class = MeSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


class ExportMyDataView(APIView):
    """GET: baixa todos os dados pessoais do usuário nesta loja em JSON (portabilidade)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        registrar(request, AuditLog.DADOS_EXPORTADOS)
        resposta = Response(lgpd.exportar_dados(request.user))
        resposta["Content-Disposition"] = 'attachment; filename="meus-dados.json"'
        return resposta


class PrivacyView(APIView):
    """GET/PATCH {"marketing": bool}: consentimento para receber ofertas, revogável a qualquer hora."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response({"marketing": lgpd.aceita_marketing(request.user)})

    def patch(self, request):
        serializer = PrivacySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lgpd.atualizar_marketing(request, request.user, serializer.validated_data["marketing"])
        return Response({"marketing": lgpd.aceita_marketing(request.user)})


class DeleteAccountView(APIView):
    """POST {"password"}: exclui (anonimiza) a conta do cliente. Exige a senha como confirmação."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "senha"

    def post(self, request):
        serializer = DeleteAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["password"]):
            return Response({"password": ["Senha incorreta."]}, status=status.HTTP_400_BAD_REQUEST)
        try:
            lgpd.excluir_conta(request, request.user)
        except lgpd.ExclusaoNaoPermitida as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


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
        verificacao_email.enviar_confirmacao(user)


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
            if request.user.must_change_password:  # primeira senha definitiva criada
                request.user.must_change_password = False
                request.user.save(update_fields=["must_change_password"])
        except DjangoValidationError as erro:
            return Response({"new_password": erro.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Senha alterada. Entre novamente nos outros dispositivos."})


# ------------------------------------------------------------------ confirmação de e-mail


class VerifyEmailView(APIView):
    """POST {"token"}: confirma o e-mail pelo link enviado (não precisa estar logado)."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "senha"

    def post(self, request):
        try:
            verificacao_email.confirmar(request, str(request.data.get("token") or ""))
        except verificacao_email.TokenInvalido:
            return Response(
                {"detail": 'Link inválido ou expirado. Entre na sua conta e peça um novo em "Minha conta".'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"detail": "E-mail confirmado. Obrigado!"})


class ResendVerificationView(APIView):
    """POST: reenvia o link de confirmação para o e-mail da conta logada."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "senha"

    def post(self, request):
        if request.user.email_verified_at:
            return Response({"detail": "Seu e-mail já está confirmado."})
        verificacao_email.enviar_confirmacao(request.user)
        return Response({"detail": f"Enviamos um novo link para {request.user.email}."})


# ------------------------------------------------------------------ verificação em duas etapas


class TwoFactorSetupView(APIView):
    """POST: gera um segredo novo (ainda NÃO ativa). Devolve a chave e o endereço do QR code."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user
        if totp.ativo(user):
            return Response({"detail": "A verificação em duas etapas já está ativa."}, status=400)
        user.totp_secret = totp.novo_segredo()
        user.totp_last_step = None
        user.save(update_fields=["totp_secret", "totp_last_step"])
        url = totp.uri_de_configuracao(user.totp_secret, user.email, nome_da_loja())
        return Response({"secret": user.totp_secret, "otpauth_url": url})


class TwoFactorEnableView(APIView):
    """POST {"password", "code"}: confirma o app autenticador e ativa.

    Exige a senha: sem ela, quem roubasse uma sessão aberta poderia ativar o 2FA com o
    celular DELE e trancar o dono legítimo fora da conta.
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "senha"

    def post(self, request):
        user = request.user
        if totp.ativo(user) or not user.totp_secret:
            return Response({"detail": "Comece pela configuração (gerar o QR code)."}, status=400)
        if not user.check_password(request.data.get("password") or ""):
            return Response({"password": ["Senha incorreta."]}, status=400)
        if not totp.verificar(user, request.data.get("code"), salvar=False):
            return Response({"code": ["Código inválido. Confira a hora do celular e tente de novo."]}, status=400)
        totp.ativar(user)
        registrar(request, AuditLog.DOIS_FATORES_ATIVADO)
        return Response({"detail": "Verificação em duas etapas ativada."})


class TwoFactorDisableView(APIView):
    """POST {"password", "code"}: desativa. Exige senha E código (quem roubou a sessão não consegue)."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = "senha"

    def post(self, request):
        user = request.user
        if not totp.ativo(user):
            return Response({"detail": "A verificação em duas etapas não está ativa."}, status=400)
        if not user.check_password(request.data.get("password") or ""):
            return Response({"password": ["Senha incorreta."]}, status=400)
        if not totp.verificar(user, request.data.get("code")):
            return Response({"code": ["Código inválido."]}, status=400)
        totp.desativar(user)
        registrar(request, AuditLog.DOIS_FATORES_DESATIVADO)
        return Response({"detail": "Verificação em duas etapas desativada."})
