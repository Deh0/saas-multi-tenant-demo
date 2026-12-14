"""Venda no balcão (PDV): estoque, financeiro, vendedor e cliente."""

from decimal import Decimal

from django.core import mail

from apps.modules.catalog.models import Product
from apps.modules.finance.models import Lancamento
from apps.modules.inventory import services as estoque
from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/orders/pos/"


class VendaNoBalcaoTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.caneca = Product.objects.create(name="Caneca", sku="C", slug="caneca", price=30)
        self.variante = estoque.variacao_padrao(self.caneca)
        estoque.movimentar(self.variante, "entry", 5)
        self.api_dono = self.cliente_api(self.dono)

    def vender(self, **extra):
        dados = {"items": [{"variant": self.variante.id, "quantity": 2}], "payment_method": "pix", **extra}
        return self.api_dono.post(URL, dados, format="json")

    def test_consumidor_final_baixa_estoque_e_entra_no_caixa(self):
        resposta = self.vender(discount="5.00")

        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual((resposta.data["status"], resposta.data["channel"]), ("delivered", "balcao"))
        self.assertEqual(resposta.data["total_price"], "55.00")  # 2 x 30 - 5
        self.assertEqual(resposta.data["sold_by_name"], "Dona Loja")
        stock = estoque.obter_estoque(self.variante)
        self.assertEqual((stock.quantity, stock.reserved_quantity), (3, 0))
        venda = Lancamento.objects.get(source="venda")
        self.assertEqual(venda.amount, Decimal("55.00"))
        # consumidor final não tem e-mail: nada é enviado para ele
        self.assertFalse(any("balcao.invalid" in m.to[0] for m in mail.outbox))
        # e não aparece na lista de clientes
        nomes = [c["nome"] for c in self.api_dono.get("/api/v1/customers/").data["results"]]
        self.assertNotIn("Consumidor final", nomes)

    def test_cliente_por_cpf_reaproveita_a_conta(self):
        self.vender(customer={"cpf": "111.444.777-35"})  # CPF do cliente de teste
        self.assertEqual(Order.objects.get().user, self.cliente)

    def test_cliente_novo_sem_email(self):
        resposta = self.vender(customer={"cpf": "39053344705", "name": "Rita", "surname": "Alves"})
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(Order.objects.get().user.name, "Rita")

    def test_sem_estoque_nao_grava_nada(self):
        resposta = self.api_dono.post(
            URL, {"items": [{"variant": self.variante.id, "quantity": 99}], "payment_method": "dinheiro"}, format="json"
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(Order.objects.exists())

    def test_forma_de_pagamento_invalida_e_so_equipe(self):
        self.assertEqual(self.vender(payment_method="fiado").status_code, 400)
        resposta = self.cliente_api(self.cliente).post(
            URL, {"items": [{"variant": self.variante.id, "quantity": 1}], "payment_method": "pix"}, format="json"
        )
        self.assertEqual(resposta.status_code, 403)
