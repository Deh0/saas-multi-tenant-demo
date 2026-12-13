"""Cria uma empresa (tenant), o schema dela no PostgreSQL e o domínio de acesso.

Exemplos:

    # Tenant público (a "plataforma"). Precisa existir antes de qualquer outro.
    python manage.py criar_tenant --publico --nome "Plataforma" --email contato@plataforma.com --dominio localhost

    # Uma loja cliente
    python manage.py criar_tenant --nome "Loja X" --email contato@lojax.com --dominio lojax.localhost

    # Loja + usuário dono (master), que pode acessar o painel do lojista
    python manage.py criar_tenant --nome "Loja X" --email contato@lojax.com --dominio lojax.localhost \
        --admin-email dono@lojax.com --admin-senha "uma-senha-forte" --admin-cpf 00000000000
"""

import re

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from apps.shared.tenants.models import DomainTenant, Plan, Tenant
from apps.shared.users.models import UserMaster

SCHEMA_VALIDO = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


class Command(BaseCommand):
    help = "Cria um tenant, o schema dele no PostgreSQL e o domínio de acesso, tudo de uma vez."

    def add_arguments(self, parser):
        parser.add_argument("--nome", required=True, help='Razão social. Ex.: "Loja X"')
        parser.add_argument("--email", required=True, help="E-mail da empresa (único).")
        parser.add_argument("--dominio", required=True, help="Domínio de acesso. Ex.: lojax.localhost")
        parser.add_argument(
            "--schema",
            help="Nome do schema no PostgreSQL. Se omitido, é gerado a partir do nome (ex.: loja_x).",
        )
        parser.add_argument("--plano", help="Nome de um plano já cadastrado (opcional).")
        parser.add_argument(
            "--publico",
            action="store_true",
            help="Cria o tenant público (schema 'public'), usado pela própria plataforma.",
        )
        parser.add_argument("--admin-email", help="E-mail do dono da loja (cria o usuário, se não existir).")
        parser.add_argument("--admin-senha", help="Senha do dono da loja (obrigatória se o usuário for novo).")
        parser.add_argument("--admin-cpf", help="CPF do dono da loja (obrigatório se o usuário for novo).")
        parser.add_argument("--admin-nome", default="Dono", help="Nome do dono da loja.")

    def handle(self, *args, **opts):
        schema = "public" if opts["publico"] else (opts["schema"] or slugify(opts["nome"]).replace("-", "_"))
        dominio = opts["dominio"].strip().lower()

        # Validamos tudo ANTES de salvar: ao salvar o Tenant, o django-tenants já cria
        # o schema e roda as migrações, e isso não é desfeito automaticamente.
        if not SCHEMA_VALIDO.match(schema) or schema.startswith("pg_"):
            raise CommandError(
                f"Schema inválido: '{schema}'. Use letras minúsculas, números e '_', começando por letra."
            )
        if Tenant.objects.filter(schema_name=schema).exists():
            raise CommandError(f"Já existe um tenant com o schema '{schema}'.")
        if Tenant.objects.filter(email=opts["email"]).exists():
            raise CommandError(f"Já existe um tenant com o e-mail '{opts['email']}'.")
        if DomainTenant.objects.filter(domain=dominio).exists():
            raise CommandError(f"O domínio '{dominio}' já está em uso.")
        if not opts["publico"] and not Tenant.objects.filter(schema_name="public").exists():
            raise CommandError(
                "Crie primeiro o tenant público, por exemplo:\n"
                '  python manage.py criar_tenant --publico --nome "Plataforma" '
                "--email contato@plataforma.com --dominio localhost"
            )

        User = get_user_model()
        admin_user = None
        if opts["admin_email"]:
            if opts["publico"]:
                raise CommandError("O tenant público não tem dono de loja; remova --admin-email.")
            admin_user = User.objects.filter(email=opts["admin_email"]).first()
            if admin_user is None and not (opts["admin_senha"] and opts["admin_cpf"]):
                raise CommandError("Para criar o dono da loja, informe também --admin-senha e --admin-cpf.")
            if admin_user is not None and UserMaster.objects.filter(user=admin_user).exists():
                # UserMaster.user é OneToOne: cada usuário pode ser master de uma única loja.
                raise CommandError(f"O usuário '{admin_user.email}' já é dono de outra loja.")
            if admin_user is None and User.objects.filter(cpf=opts["admin_cpf"]).exists():
                raise CommandError(f"Já existe um usuário com o CPF '{opts['admin_cpf']}'.")

        plano = None
        if opts["plano"]:
            plano = Plan.objects.filter(name=opts["plano"]).first()
            if plano is None:
                raise CommandError(f"Plano '{opts['plano']}' não encontrado.")

        self.stdout.write(f"Criando o tenant '{opts['nome']}' (schema '{schema}')...")
        tenant = Tenant(
            schema_name=schema,
            corporate_name=opts["nome"],
            email=opts["email"],
            plan=plano,
        )
        tenant.save()  # cria o schema e aplica as migrações dos TENANT_APPS

        DomainTenant.objects.create(domain=dominio, tenant=tenant, is_main=True)

        if opts["admin_email"]:
            if admin_user is None:
                admin_user = User.objects.create_user(
                    email=opts["admin_email"],
                    password=opts["admin_senha"],
                    cpf=opts["admin_cpf"],
                    name=opts["admin_nome"],
                    surname=opts["nome"],
                )
            UserMaster.objects.create(
                user=admin_user,
                tenant=tenant,
                master_type="primary",
                is_primary=True,
                can_manage_billing=True,
                can_manage_users=True,
                can_manage_domains=True,
                can_manage_contracts=True,
            )
            self.stdout.write(f"Dono da loja: {admin_user.email}")

        self.stdout.write(self.style.SUCCESS(f"Pronto! Loja disponível no domínio: {dominio}"))
