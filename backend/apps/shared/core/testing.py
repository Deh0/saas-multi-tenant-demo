"""Utilitários para os testes da API.

O `TenantTestCase` do django-tenants cria um tenant de teste e um domínio para ele.
Aqui acrescentamos:
- os dados obrigatórios do nosso model Tenant (inclusive o plano);
- a criação explícita do schema (Tenant.auto_create_schema = False);
- um dono da loja (equipe) e um cliente comum, criados NO SCHEMA DA LOJA
  (cada loja tem a própria tabela de usuários);
- um APIClient do DRF que já envia o domínio da loja no cabeçalho Host,
  que é como o django-tenants descobre qual tenant está sendo acessado.
"""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection
from django_tenants.test.cases import TenantTestCase
from django_tenants.utils import get_public_schema_name, schema_context
from rest_framework.test import APIClient

from apps.shared.tenants.models import DomainTenant, Plan, Tenant
from apps.shared.users.models import UserMaster


def plano_de_teste():
    plano, _ = Plan.objects.get_or_create(
        code="teste", defaults={"name": "Plano de Teste", "user_limit": None, "product_limit": None}
    )
    return plano


class LojaTestCase(TenantTestCase):
    @classmethod
    def setup_tenant(cls, tenant):
        tenant.corporate_name = "Loja Teste"
        tenant.email = "contato@lojateste.com"
        tenant.plan = plano_de_teste()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Nosso Tenant não cria o schema sozinho no save(); criamos aqui.
        cls.tenant.create_schema(check_if_exists=True, verbosity=0)
        connection.set_tenant(cls.tenant)

    def setUp(self):
        super().setUp()
        cache.clear()  # zera os contadores de limite de requisições entre os testes
        # O middleware do django-tenants troca o schema da conexão a cada requisição
        # (ex.: ao acessar a "outra loja"). Voltamos para a loja de teste antes de cada teste.
        connection.set_tenant(self.tenant)
        User = get_user_model()
        # Usuários criados aqui ficam na tabela de usuários DO SCHEMA DA LOJA.
        self.dono = User.objects.create_user(
            email="dono@lojateste.com", password="senha-forte-123", cpf="52998224725", name="Dona", surname="Loja"
        )
        UserMaster.objects.create(user=self.dono, is_primary=True)
        self.cliente = User.objects.create_user(
            email="cliente@email.com", password="senha-forte-123", cpf="11144477735", name="Cli", surname="Ente"
        )
        self.api = self.cliente_api()

    def cliente_api(self, user=None, host=None):
        """Retorna um APIClient apontando para a loja (ou outro host), autenticado como `user`."""
        client = APIClient(HTTP_HOST=host or self.get_test_tenant_domain())
        if user is not None:
            client.force_authenticate(user=user)
        return client

    def criar_outra_loja(self, dominio="outra.test.com"):
        """Cria um segundo tenant (com schema próprio) para testar o isolamento entre lojas.

        O django-tenants só permite criar tenants a partir do schema público. Como o
        teste roda dentro de uma transação, o schema criado é desfeito ao final.
        """
        with schema_context(get_public_schema_name()):
            outra = Tenant(
                schema_name="outra_loja", corporate_name="Outra Loja", email="outra@loja.com", plan=self.tenant.plan
            )
            outra.save()
            DomainTenant.objects.create(domain=dominio, tenant=outra, is_primary=True)
            outra.create_schema(check_if_exists=True, verbosity=0)
        connection.set_tenant(self.tenant)
        return outra
