"""Permissões da API que levam em conta o tenant (a loja) acessado.

Os usuários ficam no schema público, ou seja, são compartilhados entre todas as
lojas. Por isso, estar logado NÃO basta para alterar dados de uma loja: o usuário
precisa fazer parte da equipe DAQUELA loja, como master (UserMaster) ou
funcionário (Employee).
"""

from rest_framework import permissions


def is_tenant_staff(user, tenant):
    """Retorna True se o usuário faz parte da equipe ativa do tenant."""
    if not user or not user.is_authenticated or tenant is None:
        return False
    if user.is_superuser:
        return True
    # Import aqui dentro para evitar import circular durante o carregamento dos apps.
    from apps.shared.users.models import Employee, UserMaster

    return (
        UserMaster.objects.filter(user=user, tenant=tenant, status="active").exists()
        or Employee.objects.filter(user=user, tenant=tenant, status="active").exists()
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
