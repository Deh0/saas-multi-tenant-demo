from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from apps.shared.tenants.services import create_store


class Command(BaseCommand):
    help = "Cria uma loja (tenant + schema + domínio + administrador)."

    def add_arguments(self, parser):
        parser.add_argument("--schema", required=True)
        parser.add_argument("--name", required=True, help="Razão social / nome")
        parser.add_argument("--email", required=True, help="E-mail de contato da loja")
        parser.add_argument("--plan", default="basic")
        parser.add_argument("--domain", required=True)
        parser.add_argument("--owner-email")
        parser.add_argument("--owner-cpf")
        parser.add_argument("--owner-name")
        parser.add_argument("--owner-surname")

    def handle(self, *args, **o):
        owner = None
        if o["owner_email"]:
            missing = [k for k in ("owner_cpf", "owner_name", "owner_surname") if not o[k]]
            if missing:
                raise CommandError(
                    "Com --owner-email, informe também --owner-cpf, --owner-name e --owner-surname."
                )
            owner = {
                "email": o["owner_email"],
                "cpf": o["owner_cpf"],
                "name": o["owner_name"],
                "surname": o["owner_surname"],
                "password": getpass("Senha do administrador: "),
            }

        try:
            tenant = create_store(
                schema_name=o["schema"],
                corporate_name=o["name"],
                email=o["email"],
                plan_code=o["plan"],
                domain=o["domain"],
                owner=owner,
            )
        except Exception as exc:
            raise CommandError(str(exc))

        self.stdout.write(
            self.style.SUCCESS(f"Loja '{tenant.schema_name}' criada em {o['domain']}")
        )
