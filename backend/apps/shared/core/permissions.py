"""Permissões da API que levam em conta o tenant (a loja) acessado.

Cada loja tem a PRÓPRIA tabela de usuários, no schema dela (o app "users" está
em SHARED_APPS e também em TENANT_APPS). Por isso:

- o usuário autenticado numa requisição sempre vem do schema da loja acessada;
- o token JWT guarda o schema em que foi emitido e só é aceito nele
  (apps/shared/users/tenant_jwt.py), já que os IDs se repetem entre schemas;
- estar logado NÃO basta para alterar dados da loja: o usuário precisa ser da
  equipe (UserMaster ou Employee ativo). Clientes também são usuários da loja.
"""

from django.db import connection
from rest_framework import permissions


def is_tenant_staff(user, tenant=None):
    """Retorna True se o usuário faz parte da equipe ativa da loja acessada.

    `tenant` é mantido por compatibilidade com as views: a consulta já roda no
    schema da loja, onde UserMaster/Employee só têm a equipe daquela loja.
    """
    if not user or not user.is_authenticated:
        return False
    if tenant is not None and connection.schema_name != tenant.schema_name:
        return False  # proteção extra: a conexão precisa estar no schema da loja acessada
    if user.is_superuser:
        return True
    # Import aqui dentro para evitar import circular durante o carregamento dos apps.
    from apps.shared.users.models import Employee, UserMaster

    return (
        UserMaster.objects.filter(user=user, status="active").exists()
        or Employee.objects.filter(user=user, status="active").exists()
    )


class IsTenantStaff(permissions.BasePermission):
    """Somente a equipe da loja acessada."""

    message = "Apenas a equipe desta loja pode realizar esta ação."

    def has_permission(self, request, view):
        return is_tenant_staff(request.user, getattr(request, "tenant", None))


class IsTenantStaffOrReadOnly(IsTenantStaff):
    """Qualquer pessoa pode ler (ex.: vitrine); só a equipe da loja pode alterar."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return super().has_permission(request, view)
