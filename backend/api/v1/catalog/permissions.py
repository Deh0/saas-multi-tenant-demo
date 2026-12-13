"""Permissões do catálogo.

Leitura liberada para todos (vitrine); escrita só para a equipe DA LOJA acessada
(UserMaster ou Employee ativo). Não usamos `user.is_staff`, que no Django significa
"pode entrar no admin" e não diz se a pessoa é da equipe desta loja.
"""
from apps.shared.core.permissions import IsTenantStaffOrReadOnly

IsStaffOrReadOnly = IsTenantStaffOrReadOnly

__all__ = ["IsStaffOrReadOnly"]
