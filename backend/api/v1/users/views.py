from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import permissions, status, viewsets
from rest_framework.generics import CreateAPIView, ListAPIView, RetrieveAPIView
from rest_framework.response import Response

from apps.shared.core.permissions import IsTenantStaff
from apps.shared.core.throttling import LimiteDeTaxa
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog

from .serializers import AuditLogSerializer, RegisterSerializer, UserSerializer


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
