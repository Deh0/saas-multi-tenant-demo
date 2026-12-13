"""Cria uma empresa (tenant), o schema dela no PostgreSQL e o domínio de acesso.

Exemplos:

    # Tenant público (a "plataforma"). Precisa existir antes de qualquer outro.
    python manage.py criar_tenant --publico --nome "Plataforma" --email contato@plataforma.com --dominio localhost

    # Uma loja cliente
    python manage.py criar_tenant --nome "Loja X" --email contato@lojax.com --dominio lojax.localhost

    # Loja + usuário dono (master), que pode acessar o painel do lojista
    python manage.py criar_tenant --nome "Loja X" --email contato@lojax.com --dominio lojax.localhost \
        --admin-email dono@lojax.com --admin-senha "uma-senha-forte" --admin-cpf 52998224725

Cada loja tem a PRÓPRIA tabela de usuários: o dono é criado dentro do schema da loja
e só consegue entrar nela. A lógica de criação fica em apps/shared/tenants/services.py
(a mesma usada pelo comando create_store).
"""

from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from apps.shared.tenants.models import DomainTenant, Plan, Tenant
from apps.shared.tenants.services import create_store

PLANO_PADRAO = "basic"


class Command(BaseCommand):
    help = "Cria um tenant, o schema dele no PostgreSQL e o domínio de acesso, tudo de uma vez."

    def add_arguments(self, parser):
        parser.add_argument("--nome", required=True, help='Razão social. Ex.: "Loja X"')
        parser.add_argument("--email", required=True, help="E-mail de contato da empresa.")
        parser.add_argument("--dominio", required=True, help="Domínio de acesso. Ex.: lojax.localhost")
        parser.add_argument(
            "--schema",
            help="Nome do schema no PostgreSQL. Se omitido, é gerado a partir do nome (ex.: loja_x).",
        )
        parser.add_argument(
            "--plano",
            help=f"Código de um plano já cadastrado. Se omitido, usa (e cria, se preciso) o plano '{PLANO_PADRAO}'.",
        )
        parser.add_argument(
            "--publico",
            action="store_true",
            help="Cria o tenant público (schema 'public'), usado pela própria plataforma.",
        )
        parser.add_argument("--admin-email", help="E-mail do dono da loja.")
        parser.add_argument("--admin-senha", help="Senha do dono da loja.")
        parser.add_argument("--admin-cpf", help="CPF do dono da loja.")
        parser.add_argument("--admin-nome", default="Dono", help="Nome do dono da loja.")

    def _plano(self, codigo):
        if codigo:
            plano = Plan.objects.filter(code=codigo, is_active=True).first()
            if plano is None:
                raise CommandError(f"Plano '{codigo}' não encontrado ou inativo.")
            return plano
        plano, criado = Plan.objects.get_or_create(code=PLANO_PADRAO, defaults={"name": "Básico"})
        if criado:
            self.stdout.write(f"Plano '{PLANO_PADRAO}' criado (ajuste preço e limites no admin).")
        return plano

    def handle(self, *args, **opts):
        dominio = opts["dominio"].strip().lower()
        plano = self._plano(opts["plano"])

        if opts["publico"]:
            if opts["admin_email"]:
                raise CommandError("O tenant público não tem dono de loja; remova --admin-email.")
            if Tenant.objects.filter(schema_name="public").exists():
                raise CommandError("O tenant público já existe.")
            if DomainTenant.objects.filter(domain=dominio).exists():
                raise CommandError(f"O domínio '{dominio}' já está em uso.")
            # O schema "public" já existe no PostgreSQL; só registramos o tenant e o domínio.
            tenant = Tenant.objects.create(
                schema_name="public", corporate_name=opts["nome"], email=opts["email"], plan=plano
            )
            DomainTenant.objects.create(domain=dominio, tenant=tenant, is_primary=True)
            self.stdout.write(self.style.SUCCESS(f"Tenant público criado no domínio: {dominio}"))
            return

        if not Tenant.objects.filter(schema_name="public").exists():
            raise CommandError(
                "Crie primeiro o tenant público, por exemplo:\n"
                '  python manage.py criar_tenant --publico --nome "Plataforma" '
                "--email contato@plataforma.com --dominio localhost"
            )

        owner = None
        if opts["admin_email"]:
            if not (opts["admin_senha"] and opts["admin_cpf"]):
                raise CommandError("Para criar o dono da loja, informe também --admin-senha e --admin-cpf.")
            owner = {
                "email": opts["admin_email"],
                "password": opts["admin_senha"],
                "cpf": opts["admin_cpf"],
                "name": opts["admin_nome"],
                "surname": opts["nome"],
            }

        schema = opts["schema"] or slugify(opts["nome"]).replace("-", "_")
        self.stdout.write(f"Criando o tenant '{opts['nome']}' (schema '{schema}')...")
        try:
            create_store(
                schema_name=schema,
                corporate_name=opts["nome"],
                email=opts["email"],
                plan_code=plano.code,
                domain=dominio,
                owner=owner,
            )
        except (ValueError, Plan.DoesNotExist) as erro:
            raise CommandError(str(erro)) from erro

        if owner:
            self.stdout.write(f"Dono da loja: {owner['email']}")
        self.stdout.write(self.style.SUCCESS(f"Pronto! Loja disponível no domínio: {dominio}"))
