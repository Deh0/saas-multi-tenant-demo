# tests/test_tenant_isolation.py
from django.apps import apps
from django.db import connection
from django_tenants.test.cases import FastTenantTestCase
from django_tenants.utils import get_tenant_model, tenant_context

from apps.shared.tenants.models import Plan
from tests.test_admin_smoke import build_required_defaults

# Model usado para testar o isolamento. Troque por outro model de TENANT_APPS
# se este tiver FK obrigatória (ex.: ("catalog", "Product"), ("inventory", "Stock")).
ISOLATION_MODEL = ("catalog", "Category")


class TenantIsolationTest(FastTenantTestCase):
    @classmethod
    def setup_tenant(cls, tenant):
        plan_defaults = build_required_defaults(Plan)
        plan_defaults.pop("name", None)
        plan, _ = Plan.objects.get_or_create(name="Test Plan", defaults=plan_defaults)
        tenant.plan = plan
        if hasattr(tenant, "name"):
            tenant.name = "Tenant A"
        return tenant

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tenant.create_schema(check_if_exists=True, verbosity=0)

        # Só é possível criar um tenant a partir do schema public. Quando o tenant A
        # já existia (rodando junto com outros testes), a conexão ainda está nele.
        connection.set_schema_to_public()

        # Segundo tenant (B), com schema próprio
        Tenant = get_tenant_model()
        cls.tenant_b = Tenant(schema_name="tenant_b", plan=cls.tenant.plan)
        if hasattr(cls.tenant_b, "name"):
            cls.tenant_b.name = "Tenant B"
        cls.tenant_b.save()
        cls.tenant_b.create_schema(check_if_exists=True, verbosity=0)

        connection.set_tenant(cls.tenant)

    @classmethod
    def tearDownClass(cls):
        connection.set_schema_to_public()
        cls.tenant_b.delete(force_drop=True)
        super().tearDownClass()

    def test_data_is_isolated_between_tenants(self):
        Model = apps.get_model(*ISOLATION_MODEL)
        values = build_required_defaults(Model)

        with tenant_context(self.tenant):
            Model.objects.create(**values)
            self.assertEqual(Model.objects.count(), 1, "Tenant A deveria ter 1 registro")

        with tenant_context(self.tenant_b):
            self.assertEqual(
                Model.objects.count(), 0,
                "VAZAMENTO: tenant B enxerga dados do tenant A",
            )
            Model.objects.create(**values)
            self.assertEqual(Model.objects.count(), 1, "Tenant B deveria ter 1 registro")

        with tenant_context(self.tenant):
            self.assertEqual(
                Model.objects.count(), 1,
                "VAZAMENTO: dado do tenant B apareceu no tenant A",
            )