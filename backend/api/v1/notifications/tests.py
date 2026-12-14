"""Notificações internas: eventos geram avisos para a equipe certa; cada um vê só as suas."""

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.utils import timezone

from apps.modules.catalog.models import Product
from apps.modules.finance import services as financeiro
from apps.modules.finance.models import Lancamento
from apps.modules.inventory import services as estoque
from apps.modules.notifications.models import Notificacao
from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.modules.reviews import services as avaliacoes
from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import Employee, Role

URL = "/api/v1/notifications/"


class NotificacoesTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.vendedor = get_user_model().objects.create_user(
            email="vend@loja.com", password="x" * 12, cpf="39053344705", name="Vend", surname="Edor"
        )
        Employee.objects.create(user=self.vendedor, role=Role.objects.create(name="Vendedor", permissions=["clientes"]))

    def test_pedido_pago_avisa_toda_a_equipe_e_nao_o_cliente(self):
        pedidos.marcar_como_pago(Order.objects.create(user=self.cliente, subtotal_price=50, total_price=50))
        destinatarios = set(Notificacao.objects.values_list("recipient__email", flat=True))
        self.assertEqual(destinatarios, {"dono@lojateste.com", "vend@loja.com"})

    def test_conta_vencendo_so_para_quem_tem_o_financeiro_e_sem_repetir(self):
        Lancamento.objects.create(
            kind="expense",
            category=financeiro.categoria("aluguel"),
            description="Aluguel",
            amount=100,
            due_date=timezone.localdate(),
        )
        for _ in range(2):  # a manutenção roda todo dia: o aviso não se repete no mesmo dia
            call_command("manutencao_diaria", stdout=StringIO(), stderr=StringIO())
            connection.set_tenant(self.tenant)
        avisos = Notificacao.objects.filter(kind="conta_vencendo")
        self.assertEqual(list(avisos.values_list("recipient__email", flat=True)), ["dono@lojateste.com"])

    def test_avaliacao_negativa_e_estoque_baixo(self):
        caneca = Product.objects.create(name="Caneca", sku="C", slug="caneca", price=30)
        variante = estoque.variacao_padrao(caneca)
        order = Order.objects.create(user=self.cliente, subtotal_price=30, total_price=30, status="delivered")
        order.items.create(
            product_variant=variante, quantity=1, unit_price=30, subtotal=30, product_name_snapshot="Caneca"
        )
        avaliacoes.avaliar(self.cliente, caneca, 1, "Quebrou", "Chegou quebrada")
        self.assertTrue(Notificacao.objects.filter(kind="avaliacao_negativa", recipient=self.dono).exists())

        estoque.movimentar(variante, "entry", 5)
        estoque.obter_estoque(variante).__class__.objects.filter(product_variant=variante).update(minimum_quantity=3)
        estoque.movimentar(variante, "exit", 2)
        self.assertTrue(Notificacao.objects.filter(kind="estoque_baixo").exists())

    def test_cada_um_ve_e_marca_so_as_proprias(self):
        pedidos.marcar_como_pago(Order.objects.create(user=self.cliente, subtotal_price=50, total_price=50))
        api = self.cliente_api(self.vendedor)
        self.assertEqual(api.get(f"{URL}count/").data["unread"], 1)
        minha = api.get(URL).data["results"][0]["id"]
        da_dona = Notificacao.objects.get(recipient=self.dono).id
        self.assertEqual(api.post(f"{URL}{da_dona}/read/").status_code, 404)
        api.post(f"{URL}{minha}/read/")
        self.assertEqual(api.get(f"{URL}count/").data["unread"], 0)
        self.assertEqual(self.cliente_api(self.dono).get(f"{URL}count/").data["unread"], 1)
        self.assertEqual(self.cliente_api(self.cliente).get(URL).status_code, 403)
