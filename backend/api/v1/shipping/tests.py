from decimal import Decimal

import responses

from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.modules.shipping.models import Shipping
from apps.shared.core.testing_integracoes import COTACAO, ENDERECO, ME, IntegracoesTestCase


class CotacaoECheckoutTests(IntegracoesTestCase):
    def test_cotacao_lista_opcoes_disponiveis_da_mais_barata(self):
        self.mock.add(responses.POST, f"{ME}/shipment/calculate", json=COTACAO)
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id, "quantity": 2})

        resposta = self.api.post("/api/v1/orders/cart/shipping-quote/", {"cep": "20040-020"})

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual([o["name"] for o in resposta.data], ["PAC", "SEDEX"])  # o serviço com erro some
        enviado = self.corpo(self.chamadas(f"{ME}/shipment/calculate")[0])
        self.assertEqual(enviado["from"]["postal_code"], "01310100")
        self.assertEqual(enviado["to"]["postal_code"], "20040020")
        self.assertEqual(enviado["products"][0]["quantity"], 2)
        self.assertEqual(enviado["products"][0]["weight"], 0.4)

    def test_checkout_usa_o_preco_cotado_no_servidor(self):
        pedido = self.comprar(quantidade=2, servico=2)  # SEDEX: 41,90

        self.assertEqual(pedido["freight_value"], "41.90")
        self.assertEqual(pedido["total_price"], "101.90")
        self.assertEqual(pedido["shipping"]["carrier"], "Correios")
        self.assertEqual(pedido["delivery_address"]["city"], "Rio de Janeiro")

    def test_preco_enviado_pelo_navegador_e_ignorado(self):
        self.mock.add(responses.POST, f"{ME}/shipment/calculate", json=COTACAO)
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id})
        resposta = self.api.post(
            "/api/v1/orders/cart/checkout/",
            {"address": ENDERECO, "shipping_service": 1, "freight_value": "0.01", "total_price": "1.00"},
            format="json",
        )
        self.assertEqual(resposta.data["freight_value"], "22.50")

    def test_checkout_exige_endereco_e_frete_quando_a_loja_usa_melhor_envio(self):
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id})
        resposta = self.api.post("/api/v1/orders/cart/checkout/", {}, format="json")
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("frete", resposta.data["detail"])

    def test_servico_que_nao_existe_mais_e_recusado(self):
        self.mock.add(responses.POST, f"{ME}/shipment/calculate", json=COTACAO)
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id})
        resposta = self.api.post(
            "/api/v1/orders/cart/checkout/", {"address": ENDERECO, "shipping_service": 3}, format="json"
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_falha_do_melhor_envio_vira_mensagem_amigavel(self):
        self.mock.add(responses.POST, f"{ME}/shipment/calculate", json={"message": "Unauthenticated."}, status=401)
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id})
        resposta = self.api.post("/api/v1/orders/cart/shipping-quote/", {"cep": "20040020"})
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("Não foi possível calcular o frete", resposta.data["detail"])


class EtiquetaTests(IntegracoesTestCase):
    def setUp(self):
        super().setUp()
        self.pedido = Order.objects.get(pk=self.comprar()["id"])
        self.equipe = self.cliente_api(self.dono)
        self.url = f"/api/v1/shipping/orders/{self.pedido.id}/label/"

    def simular_etiqueta(self):
        self.mock.add(responses.POST, f"{ME}/cart", json={"id": "etq-123", "protocol": "ORD-1"})
        self.mock.add(responses.POST, f"{ME}/shipment/checkout", json={"purchase": {"status": "paid"}})
        self.mock.add(responses.POST, f"{ME}/shipment/generate", json={"etq-123": {"status": True}})
        self.mock.add(responses.POST, f"{ME}/shipment/print", json={"url": "https://melhorenvio.com.br/imprimir/abc"})

    def test_etiqueta_so_depois_do_pagamento(self):
        resposta = self.equipe.post(self.url)
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("pago", resposta.data["detail"])

    def test_gera_etiqueta_com_dados_do_pedido(self):
        pedidos.marcar_como_pago(self.pedido)
        self.simular_etiqueta()

        resposta = self.equipe.post(self.url)

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["label_url"], "https://melhorenvio.com.br/imprimir/abc")
        carrinho = self.corpo(self.chamadas(f"{ME}/cart")[0])
        self.assertEqual(carrinho["service"], 1)
        self.assertEqual(carrinho["from"]["company_document"], "12345678000190")
        self.assertEqual(carrinho["to"]["postal_code"], "20040020")
        self.assertEqual(carrinho["to"]["document"], "11144477735")
        self.assertTrue(carrinho["options"]["non_commercial"])  # ainda sem NF-e autorizada
        self.assertEqual(Shipping.objects.get(order=self.pedido).external_id, "etq-123")

        # Não gera duas vezes (cada etiqueta é cobrada)
        self.assertEqual(self.equipe.post(self.url).status_code, 400)

    def test_com_nfe_autorizada_envia_a_chave_da_nota(self):
        pedidos.marcar_como_pago(self.pedido)
        self.pedido.invoices.create(amount=Decimal("1"), status="autorizado", access_key="3526" + "0" * 40)
        self.simular_etiqueta()

        self.equipe.post(self.url)

        opcoes = self.corpo(self.chamadas(f"{ME}/cart")[0])["options"]
        self.assertEqual(opcoes["invoice"]["key"], "3526" + "0" * 40)
        self.assertNotIn("non_commercial", opcoes)

    def test_cliente_nao_gera_etiqueta(self):
        self.assertEqual(self.api.post(self.url).status_code, 403)
