# tests/test_api_catalog.py
import json

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client
from django_tenants.test.cases import FastTenantTestCase
from django_tenants.utils import tenant_context

from apps.modules.catalog.models import Category, Product
from apps.shared.tenants.models import Plan
from tests.test_admin_smoke import build_required_defaults

TOKEN_URL = "/api/v1/auth/token/"
BASE = "/api/v1/catalog/"  
PASSWORD = "senha-forte-123"
STAFF_EMAIL = "staff@test.com"
USER_EMAIL = "cliente@test.com"


class CatalogApiTest(FastTenantTestCase):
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
        cls.host = cls.get_test_tenant_domain()
        cls.tenant.create_schema(check_if_exists=True, verbosity=0)
        User = get_user_model()
        with tenant_context(cls.tenant):
            User.objects.create_superuser(email=STAFF_EMAIL, password=PASSWORD, cpf="39053344705")
            customer = User.objects.create_superuser(email=USER_EMAIL, password=PASSWORD, cpf="71428793860")
            customer.is_staff = False
            customer.is_superuser = False
            customer.save()
        connection.set_tenant(cls.tenant)

    def setUp(self):
        connection.set_tenant(self.tenant)
        category = Category.objects.create(name="Camisas", slug="camisas")
        self.active = Product.objects.create(
            name="Camisa Azul", sku="CAM-001", slug="camisa-azul",
            price="99.90", base_cost="40.00", category=category,
        )
        self.inactive = Product.objects.create(
            name="Camisa Antiga", sku="CAM-002", slug="camisa-antiga",
            price="50.00", status="inactive",
        )

    # --- helpers -----------------------------------------------------------
    def _token(self, email):
        resp = Client().post(
            TOKEN_URL,
            data=json.dumps({"email": email, "password": PASSWORD}),
            content_type="application/json",
            HTTP_HOST=self.host,
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()["access"]

    def _request(self, method, path, token=None, data=None):
        extra = {"HTTP_HOST": self.host}
        if token:
            extra["HTTP_X_ACCESS_TOKEN"] = f"Bearer {token}"  # o JWT vai em X-Access-Token (veja SIMPLE_JWT)
        client = Client()
        fn = getattr(client, method)
        if data is not None:
            return fn(path, data=json.dumps(data), content_type="application/json", **extra)
        return fn(path, **extra)

    # --- leitura pública ---------------------------------------------------
    def test_anonymous_lists_only_active_products(self):
        resp = self._request("get", BASE + "products/")
        self.assertEqual(resp.status_code, 200, resp.content)
        results = resp.json()["results"]
        slugs = [p["slug"] for p in results]
        self.assertIn("camisa-azul", slugs)
        self.assertNotIn("camisa-antiga", slugs)

    def test_public_response_hides_base_cost(self):
        results = self._request("get", BASE + "products/").json()["results"]
        self.assertTrue(results)
        for item in results:
            self.assertNotIn("base_cost", item)

    def test_retrieve_by_slug_and_inactive_is_404(self):
        self.assertEqual(self._request("get", BASE + "products/camisa-azul/").status_code, 200)
        self.assertEqual(self._request("get", BASE + "products/camisa-antiga/").status_code, 404)

    # --- escrita -----------------------------------------------------------
    def test_anonymous_cannot_create_product(self):
        payload = {"name": "X", "sku": "X-1", "slug": "x-1", "price": "10.00"}
        resp = self._request("post", BASE + "products/", data=payload)
        self.assertIn(resp.status_code, (401, 403))

    def test_regular_user_cannot_create_product(self):
        token = self._token(USER_EMAIL)
        payload = {"name": "X", "sku": "X-1", "slug": "x-1", "price": "10.00"}
        resp = self._request("post", BASE + "products/", token=token, data=payload)
        self.assertEqual(resp.status_code, 403)

    def test_staff_can_create_product(self):
        token = self._token(STAFF_EMAIL)
        payload = {"name": "Nova", "sku": "NOVA-1", "slug": "nova-1", "price": "10.00"}
        resp = self._request("post", BASE + "products/", token=token, data=payload)
        self.assertEqual(resp.status_code, 201, resp.content)

    # --- favoritos ---------------------------------------------------------
    def test_favorites_require_login(self):
        self.assertEqual(self._request("get", BASE + "favorites/").status_code, 401)

    def test_favorite_create_and_duplicate(self):
        token = self._token(USER_EMAIL)
        payload = {"product": self.active.pk}
        first = self._request("post", BASE + "favorites/", token=token, data=payload)
        self.assertEqual(first.status_code, 201, first.content)
        second = self._request("post", BASE + "favorites/", token=token, data=payload)
        self.assertEqual(second.status_code, 400, second.content)

    def test_user_only_sees_own_favorites(self):
        token_customer = self._token(USER_EMAIL)
        token_staff = self._token(STAFF_EMAIL)
        self._request("post", BASE + "favorites/", token=token_customer, data={"product": self.active.pk})
        mine = self._request("get", BASE + "favorites/", token=token_customer).json()["results"]
        other = self._request("get", BASE + "favorites/", token=token_staff).json()["results"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(len(other), 0)