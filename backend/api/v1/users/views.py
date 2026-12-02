from django.contrib.auth import get_user_model
from rest_framework import permissions, viewsets
from rest_framework.generics import RetrieveAPIView

from .serializers import UserSerializer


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
