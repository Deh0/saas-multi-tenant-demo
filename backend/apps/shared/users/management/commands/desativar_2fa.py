"""Desativa a verificação em duas etapas de uma conta (ex.: a pessoa perdeu o celular).

    python manage.py desativar_2fa --loja lojax --email dono@lojax.com

Use só depois de confirmar a identidade da pessoa por outro canal. Fica na auditoria.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django_tenants.utils import get_tenant_model, tenant_context

from apps.shared.users import totp
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog


class Command(BaseCommand):
    help = "Desativa o 2FA de um usuário de uma loja (schema)."

    def add_arguments(self, parser):
        parser.add_argument("--loja", required=True, help="schema da loja (ex.: lojax; 'public' para a plataforma)")
        parser.add_argument("--email", required=True)

    def handle(self, *args, **opcoes):
        loja = get_tenant_model().objects.filter(schema_name=opcoes["loja"]).first()
        if loja is None:
            raise CommandError(f"Loja '{opcoes['loja']}' não encontrada.")
        with tenant_context(loja):
            user = get_user_model().objects.filter(email=opcoes["email"].strip().lower()).first()
            if user is None:
                raise CommandError("Usuário não encontrado nesta loja.")
            if not totp.ativo(user):
                self.stdout.write("Este usuário não tem a verificação em duas etapas ativa.")
                return
            totp.desativar(user)
            registrar(None, AuditLog.DOIS_FATORES_DESATIVADO, user=user, origem="comando_suporte")
        self.stdout.write(self.style.SUCCESS(f"2FA desativado para {user.email} na loja {loja.schema_name}."))
