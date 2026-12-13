# tests/test_api_tenant_security.py
import json

from django.conf import settings
from django.db import connection
from django.test import Client
from django_tenants.test.cases import FastTenantTestCase
from django_tenants.utils import (
    get_tenant_domain_model,
    get_tenant_model,
    tenant_context,
)

from apps.shared.tenants.models import Plan
from tests.test_admin_smoke import build_required_defaults

TOKEN_URL = "/api/v1/auth/token/"
PROTECTED_URL = "/api/v1/catalog/favorites/"
PASSWORD = "senha-forte-123"
SAME_ID = 777  # mesmo ID de usuário nos dois tenants, de propósito
EMAIL_A = "user-a@test.com"
EMAIL_B = "user-b@test.com"


class TenantApiSecurityTest(FastTenantTestCase):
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
        cls.host_a = cls.get_test_tenant_domain()
        cls.host_b = "b.test.com"
        cls.tenant.create_schema(check_if_exists=True, verbosity=0)

        # Tenant B (só pode ser criado a partir do schema public)
        connection.set_schema_to_public()
        cls.tenant_b = get_tenant_model()(schema_name="tenant_b_api", plan=cls.tenant.plan)
        if hasattr(cls.tenant_b, "name"):
            cls.tenant_b.name = "Tenant B"
        cls.tenant_b.save()
        get_tenant_domain_model().objects.create(
            tenant=cls.tenant_b, domain=cls.host_b, is_primary=True
        )
        cls.tenant_b.create_schema(check_if_exists=True, verbosity=0)
        if cls.host_b not in settings.ALLOWED_HOSTS:
            settings.ALLOWED_HOSTS.append(cls.host_b)

        # Um usuário em cada tenant, com o MESMO id
        from django.contrib.auth import get_user_model

        User = get_user_model()
        with tenant_context(cls.tenant):
            User.objects.create_superuser(email=EMAIL_A, password=PASSWORD, id=SAME_ID, cpf="86288366757")
        with tenant_context(cls.tenant_b):
            User.objects.create_superuser(email=EMAIL_B, password=PASSWORD, id=SAME_ID, cpf="86288366757")

        connection.set_tenant(cls.tenant)

    @classmethod
    def tearDownClass(cls):
        connection.set_schema_to_public()
        cls.tenant_b.delete(force_drop=True)
        super().tearDownClass()

    def _login(self, host, email):
        return Client().post(
            TOKEN_URL,
            data=json.dumps({"email": email, "password": PASSWORD}),
            content_type="application/json",
            HTTP_HOST=host,
        )

    def _get(self, host, token=None):
        extra = {"HTTP_HOST": host}
        if token:
            extra["HTTP_X_ACCESS_TOKEN"] = f"Bearer {token}"  # o JWT vai em X-Access-Token (veja SIMPLE_JWT)
        return Client().get(PROTECTED_URL, **extra)

    def test_login_works_in_own_tenant(self):
        resp = self._login(self.host_a, EMAIL_A)
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertIn("access", resp.json())

    def test_token_works_in_own_tenant(self):
        token = self._login(self.host_a, EMAIL_A).json()["access"]
        self.assertEqual(self._get(self.host_a, token).status_code, 200)

    def test_no_token_is_rejected(self):
        self.assertEqual(self._get(self.host_a).status_code, 401)

    def test_user_of_a_cannot_login_in_b(self):
        resp = self._login(self.host_b, EMAIL_A)
        self.assertEqual(resp.status_code, 401)

    def test_token_from_a_is_rejected_in_b(self):
        token_a = self._login(self.host_a, EMAIL_A).json()["access"]
        resp = self._get(self.host_b, token_a)
        self.assertEqual(
            resp.status_code, 401,
            "VAZAMENTO: token do tenant A foi aceito no tenant B",
        )