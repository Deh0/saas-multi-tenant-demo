from django.contrib.auth import get_user_model
from rest_framework import permissions, viewsets
from rest_framework.generics import CreateAPIView, RetrieveAPIView

from .serializers import RegisterSerializer, UserSerializer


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
