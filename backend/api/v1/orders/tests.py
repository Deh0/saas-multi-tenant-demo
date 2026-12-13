from django.contrib.auth import get_user_model

from apps.modules.catalog.models import Product, ProductVariant
from apps.modules.inventory import services as estoque
from apps.modules.inventory.models import Stock
from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase

CART = "/api/v1/orders/cart/"
ORDERS = "/api/v1/orders/"


class CompraTestCase(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.caneca = Product.objects.create(name="Caneca", sku="CAN", slug="caneca", price="20.00")
        self.prato = Product.objects.create(name="Prato", sku="PRA", slug="prato", price="15.50")
        estoque.movimentar(estoque.variacao_padrao(self.caneca), "entry", 5)
        estoque.movimentar(estoque.variacao_padrao(self.prato), "entry", 2)
        self.api = self.cliente_api(self.cliente)

    def estoque_de(self, produto):
        return Stock.objects.get(product_variant=estoque.variacao_padrao(produto))

    def comprar(self, *itens):
        for produto, quantidade in itens:
            resposta = self.api.post(f"{CART}items/", {"product": produto.id, "quantity": quantidade})
            self.assertEqual(resposta.status_code, 201, resposta.data)
        return self.api.post(f"{CART}checkout/")


class CarrinhoTests(CompraTestCase):
    def test_adicionar_soma_quantidade_e_calcula_total(self):
        self.api.post(f"{CART}items/", {"product": self.caneca.id, "quantity": 1})
        resposta = self.api.post(f"{CART}items/", {"product": self.caneca.id, "quantity": 2})

        self.assertEqual(len(resposta.data["items"]), 1)
        self.assertEqual(resposta.data["items"][0]["quantity"], 3)
        self.assertEqual(resposta.data["total"], "60.00")

    def test_nao_adiciona_mais_que_o_estoque(self):
        resposta = self.api.post(f"{CART}items/", {"product": self.prato.id, "quantity": 3})
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("2 unidade", resposta.data["detail"])

    def test_alterar_e_remover_item(self):
        item_id = self.api.post(f"{CART}items/", {"product": self.caneca.id}).data["items"][0]["id"]

        self.assertEqual(self.api.patch(f"{CART}items/{item_id}/", {"quantity": 4}).data["total"], "80.00")
        self.assertEqual(self.api.delete(f"{CART}items/{item_id}/").data["items"], [])

    def test_nao_mexe_no_carrinho_de_outra_pessoa(self):
        item_id = self.api.post(f"{CART}items/", {"product": self.caneca.id}).data["items"][0]["id"]
        resposta = self.cliente_api(self.dono).delete(f"{CART}items/{item_id}/")
        self.assertEqual(resposta.status_code, 404)

    def test_visitante_precisa_estar_logado(self):
        self.assertIn(self.cliente_api().get(CART).status_code, (401, 403))

    def test_variacao_com_ajuste_de_preco(self):
        # Caneca azul G custa R$ 5 a mais; o carrinho usa o preço final da variação.
        azul = ProductVariant.objects.create(
            product=self.caneca, sku="CAN-AZUL-G", color="Azul", size="G", price_adjustment="5.00"
        )
        estoque.movimentar(azul, "entry", 3)

        resposta = self.api.post(f"{CART}items/", {"variant": azul.id, "quantity": 2})

        self.assertEqual(resposta.status_code, 201, resposta.data)
        item = resposta.data["items"][0]
        self.assertEqual((item["variant"], item["color"], item["size"]), (azul.id, "Azul", "G"))
        self.assertEqual(resposta.data["total"], "50.00")
        # O estoque é por variação: a variação padrão da caneca continua com 5
        self.assertEqual(self.estoque_de(self.caneca).quantity, 5)

        pedido = self.api.post(f"{CART}checkout/").data
        self.assertEqual(pedido["items"][0]["variant_snapshot"], "Azul / G")
        self.assertEqual(Stock.objects.get(product_variant=azul).reserved_quantity, 2)


class CheckoutTests(CompraTestCase):
    def test_checkout_cria_pedido_e_reserva_estoque(self):
        resposta = self.comprar((self.caneca, 2), (self.prato, 1))

        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["status"], "awaiting_payment")
        self.assertEqual(resposta.data["total_price"], "55.50")
        self.assertEqual(len(resposta.data["items"]), 2)
        self.assertEqual(self.estoque_de(self.caneca).reserved_quantity, 2)
        self.assertEqual(self.estoque_de(self.caneca).quantity, 5)  # ainda não saiu do estoque
        # o carrinho foi "convertido": um novo carrinho vazio é usado a seguir
        self.assertEqual(self.api.get(CART).data["items"], [])

    def test_checkout_de_carrinho_vazio(self):
        resposta = self.api.post(f"{CART}checkout/")
        self.assertEqual(resposta.status_code, 400)

    def test_sem_estoque_nada_e_gravado(self):
        self.api.post(f"{CART}items/", {"product": self.caneca.id, "quantity": 1})
        self.api.post(f"{CART}items/", {"product": self.prato.id, "quantity": 2})
        # outra venda levou um prato antes do checkout
        estoque.movimentar(estoque.variacao_padrao(self.prato), "exit", 1)

        resposta = self.api.post(f"{CART}checkout/")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.estoque_de(self.caneca).reserved_quantity, 0)  # a reserva da caneca foi desfeita
        self.assertEqual(len(self.api.get(CART).data["items"]), 2)  # o carrinho continua lá

    def test_preco_do_pedido_fica_congelado(self):
        pedido_id = self.comprar((self.caneca, 1)).data["id"]
        Product.objects.filter(pk=self.caneca.pk).update(price="99.00", name="Caneca Nova")

        pedido = self.api.get(f"{ORDERS}{pedido_id}/").data
        self.assertEqual(pedido["items"][0]["unit_price"], "20.00")
        self.assertEqual(pedido["items"][0]["product_name_snapshot"], "Caneca")


class PedidoTests(CompraTestCase):
    def test_cliente_cancela_e_estoque_e_liberado(self):
        pedido_id = self.comprar((self.caneca, 2)).data["id"]

        resposta = self.api.post(f"{ORDERS}{pedido_id}/cancel/")

        self.assertEqual(resposta.data["status"], "canceled")
        self.assertEqual(self.estoque_de(self.caneca).reserved_quantity, 0)
        self.assertEqual([h["status"] for h in resposta.data["history"]], ["awaiting_payment", "canceled"])
        self.assertEqual(self.api.post(f"{ORDERS}{pedido_id}/cancel/").status_code, 400)  # não cancela duas vezes

    def test_equipe_confirma_pagamento_e_estoque_baixa(self):
        pedido_id = self.comprar((self.caneca, 2)).data["id"]

        resposta = self.cliente_api(self.dono).post(f"{ORDERS}{pedido_id}/mark-paid/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["status"], "payment_confirmed")
        stock = self.estoque_de(self.caneca)
        self.assertEqual((stock.quantity, stock.reserved_quantity), (3, 0))
        self.assertEqual(self.api.post(f"{ORDERS}{pedido_id}/cancel/").status_code, 400)  # pago não cancela

    def test_cliente_nao_pode_confirmar_pagamento(self):
        pedido_id = self.comprar((self.caneca, 1)).data["id"]
        self.assertEqual(self.api.post(f"{ORDERS}{pedido_id}/mark-paid/").status_code, 403)

    def test_cliente_ve_so_os_proprios_pedidos_e_equipe_ve_todos(self):
        self.comprar((self.caneca, 1))
        outro = get_user_model().objects.create_user(
            email="outro@email.com", password="senha-forte-123", cpf="39053344705", name="O", surname="C"
        )
        outro_api = self.cliente_api(outro)
        outro_api.post(f"{CART}items/", {"product": self.prato.id, "quantity": 1})
        outro_api.post(f"{CART}checkout/")

        self.assertEqual(self.api.get(ORDERS).data["count"], 1)
        self.assertEqual(self.cliente_api(self.dono).get(ORDERS).data["count"], 2)
        pedido_do_outro = Order.objects.get(user=outro).id
        self.assertEqual(self.api.get(f"{ORDERS}{pedido_do_outro}/").status_code, 404)
