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


# ------------------------------------------------------------------ módulos do ERP (RF035.1)
# O dono da loja (UserMaster ativo) acessa todos os módulos. Um funcionário acessa só os
# módulos liberados no CARGO dele (Role.permissions, ex.: ["financeiro", "compras"]).
# Assim um contador externo pode ver o financeiro sem mexer em pedidos, e um vendedor
# pode atender clientes sem ver o caixa da empresa.
MODULOS_ERP = {
    "financeiro": "Financeiro",
    "compras": "Fornecedores e compras",
    "clientes": "Clientes",
    "producao": "Produção",
}
# Funcionários e cargos ficam SÓ com o dono: quem pudesse editar cargos poderia se dar
# acesso a qualquer módulo (escalada de privilégio).


def eh_dono(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    from apps.shared.users.models import UserMaster

    return UserMaster.objects.filter(user=user, status="active").exists()


def pode_acessar_modulo(user, modulo):
    if eh_dono(user):
        return True
    if not user or not user.is_authenticated:
        return False
    from apps.shared.users.models import Employee

    funcionario = (
        Employee.objects.filter(user=user, status="active", user__is_active=True).select_related("role").first()
    )
    if funcionario is None:
        return False
    if funcionario.permissions_override is not None:  # ajuste individual (RF084.1)
        return modulo in funcionario.permissions_override
    if funcionario.role is None or funcionario.role.status != "active":
        return False
    return modulo in (funcionario.role.permissions or [])


def modulos_do_usuario(user):
    return [m for m in MODULOS_ERP if pode_acessar_modulo(user, m)]


def ModuloERP(modulo):  # noqa: N802 - usado como classe: permission_classes = [ModuloERP("financeiro")]
    """Permissão do DRF para um módulo do ERP."""

    class _Permissao(permissions.BasePermission):
        message = f"Seu cargo não tem acesso ao módulo {MODULOS_ERP[modulo]}."

        def has_permission(self, request, view):
            tenant = getattr(request, "tenant", None)
            if tenant is not None and connection.schema_name != tenant.schema_name:
                return False
            return pode_acessar_modulo(request.user, modulo)

    _Permissao.__name__ = f"ModuloERP_{modulo}"
    return _Permissao
