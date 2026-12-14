# tests/test_admin_smoke.py
from decimal import Decimal

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import connection, models, transaction
from django.test import Client, RequestFactory
from django.urls import reverse
from django_tenants.test.cases import FastTenantTestCase

from apps.shared.tenants.models import Plan


def build_required_defaults(model):
    """
    Preenche automaticamente os campos obrigatórios (NOT NULL, sem default)
    de um model com valores genéricos. Assim o teste não quebra se o Plan
    tiver campos como price, max_users, etc.
    """
    values = {}
    for field in model._meta.concrete_fields:
        if field.primary_key or field.auto_created:
            continue
        if field.null or field.has_default() or field.blank:
            continue
        if isinstance(field, models.ForeignKey):
            continue
        if isinstance(field, models.DecimalField):
            values[field.name] = Decimal("0")
        elif isinstance(field, (models.IntegerField, models.FloatField)):
            values[field.name] = 0
        elif isinstance(field, models.BooleanField):
            values[field.name] = True
        elif isinstance(field, models.JSONField):
            values[field.name] = {}
        elif isinstance(field, (models.CharField, models.TextField)):
            values[field.name] = "test"
    return values


class AdminSmokeTest(FastTenantTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Seu Tenant tem auto_create_schema = False (schema criado manualmente, como em
        # services.py). Aqui fazemos o mesmo: cria o schema e aplica as migrações dos TENANT_APPS.
        cls.tenant.create_schema(check_if_exists=True, verbosity=1)
        # create_schema devolve a conexão ao schema public; voltamos ao tenant de teste.
        connection.set_tenant(cls.tenant)

    @classmethod
    def setup_tenant(cls, tenant):
        # Roda no schema public: Plan precisa estar em SHARED_APPS.
        plan_defaults = build_required_defaults(Plan)
        plan_defaults.pop("name", None)
        plan, _ = Plan.objects.get_or_create(name="Test Plan", defaults=plan_defaults)
        tenant.plan = plan
        if hasattr(tenant, "name"):
            tenant.name = "Test Tenant"
        return tenant

    def test_all_admin_pages_load(self):
        # Usuário e sessão precisam ser gravados no schema do tenant, não no public.
        connection.set_tenant(self.tenant)
        User = get_user_model()
        # Seu User usa e-mail como login (sem username).
        user = User.objects.create_superuser(
            email="admin@test.com",
            password="x",
            # tenant=self.tenant,  # descomente se o User tiver FK para tenant
        )
        # Garante as flags necessárias para acessar o admin
        user.is_active = True
        user.is_staff = True
        user.is_superuser = True
        user.save()
        # Client comum com o host do tenant de teste (evita consultar Domain a cada request)
        client = Client(HTTP_HOST=self.get_test_tenant_domain())
        client.force_login(user)

        requisicao = RequestFactory().get("/")
        requisicao.user = user
        for model, model_admin in admin.site._registry.items():
            opts = model._meta
            for view in ("changelist", "add"):
                # Admins somente leitura (ex.: a trilha de auditoria) não têm página de adicionar
                if view == "add" and not model_admin.has_add_permission(requisicao):
                    continue
                url_name = f"admin:{opts.app_label}_{opts.model_name}_{view}"
                with self.subTest(url=url_name):
                    # Savepoint: se uma página falhar, as próximas não são contaminadas
                    with transaction.atomic():
                        url = reverse(url_name)
                        resp = client.get(url)
                        self.assertEqual(
                            resp.status_code,
                            200,
                            msg=f"{url} -> {resp.status_code} redirect para: {resp.get('Location')}",
                        )
