import re

from django_tenants.utils import tenant_context

from .models import DomainTenant, Plan, Tenant

RESERVED = {"www", "admin", "api", "public", "app", "mail", "static", "media"}
SCHEMA_RE = re.compile(r"^[a-z][a-z0-9_]{1,62}$")


def create_store(*, schema_name, corporate_name, email, plan_code, domain,
                 owner=None):
    """
    Cria a loja: tenant + schema + domínio (+ administrador, se `owner` vier).

    owner = {"email": ..., "cpf": ..., "name": ..., "surname": ..., "password": ...}

    Não use transaction.atomic ao chamar: criar o schema roda ALTER TABLE.
    """
    if schema_name in RESERVED or not SCHEMA_RE.match(schema_name):
        raise ValueError(
            "schema_name inválido: use minúsculas, números e _, começando por letra."
        )
    if Tenant.objects.filter(schema_name=schema_name).exists():
        raise ValueError(f"Já existe uma loja com o schema '{schema_name}'.")
    if DomainTenant.objects.filter(domain=domain).exists():
        raise ValueError(f"O domínio '{domain}' já está em uso.")

    plan = Plan.objects.get(code=plan_code, is_active=True)

    tenant = Tenant(
        schema_name=schema_name,
        corporate_name=corporate_name,
        email=email,
        plan=plan,
    )
    tenant.save()

    try:
        tenant.create_schema(check_if_exists=True, verbosity=0)

        DomainTenant.objects.create(
            domain=domain,
            tenant=tenant,
            is_primary=True,
            domain_type="platform_subdomain",
        )

        if owner:
            # Imports aqui dentro para não carregar os models de loja antes da hora.
            from apps.shared.users.models import User, UserMaster

            with tenant_context(tenant):
                user = User.objects.create_superuser(
                    email=owner["email"],
                    password=owner["password"],
                    cpf=owner["cpf"],
                    name=owner["name"],
                    surname=owner["surname"],
                )
                UserMaster.objects.create(
                    user=user,
                    master_type="primary",
                    is_primary=True,
                    can_manage_billing=True,
                    can_manage_users=True,
                    can_manage_domains=True,
                    can_manage_contracts=True,
                )
    except Exception:
        # Falhou no meio: remove o tenant e o schema parcial para poder tentar de novo.
        tenant.delete(force_drop=True)
        raise

    return tenant
