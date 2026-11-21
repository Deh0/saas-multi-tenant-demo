from django.db import transaction
from .models import Tenant, DomainTenant

def create_tenant(schema_name, corporate_name, email, domain, plan=None, **extra):
    with transaction.atomic():
        tenant = Tenant.objects.create(
            schema_name=schema_name,
            corporate_name=corporate_name,
            email=email,
            plan=plan,
            **extra,
        )
        DomainTenant.objects.create(
            domain=domain,
            tenant=tenant,
            is_primary=True,
            is_main=True,
        )
    return tenant