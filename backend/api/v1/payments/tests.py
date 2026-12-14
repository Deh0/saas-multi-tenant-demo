import hashlib
import hmac

import responses

from apps.modules.inventory.models import Stock
from apps.modules.orders.models import Order
from apps.modules.payments.models import Payment
from apps.shared.core.testing_integracoes import FOCUS, MP, IntegracoesTestCase

BRICK = {
    "token": "card-token-abc",
    "installments": 3,
    "payment_method_id": "visa",
    "issuer_id": "24",
    "payer": {"email": "cliente@email.com", "identification": {"type": "CPF", "number": "100.000.000-02"}},
}


class PagamentoTestCase(IntegracoesTestCase):
    def setUp(self):
        super().setUp()
        self.pedido = self.comprar(quantidade=2, servico=1)  # 60,00 + 22,50 de frete
        self.base = f"/api/v1/payments/orders/{self.pedido['id']}"

    def estoque(self):
        return Stock.objects.get(product_variant=self.caneca_padrao)


class CartaoTests(PagamentoTestCase):
    def test_config_publica_para_o_formulario(self):
        dados = self.cliente_api().get("/api/v1/payments/config/").data
        self.assertEqual(dados, {"enabled": True, "public_key": "TEST-public", "shipping_enabled": True})

    def test_cartao_aprovado_confirma_pedido_baixa_estoque_e_emite_nfe(self):
        self.mock.add(responses.POST, f"{MP}/v1/orders", json=self.mp_order(installments=3))
        self.mock.add(responses.POST, f"{FOCUS}/v2/nfe", json={"status": "processando_autorizacao"}, status=202)

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.api.post(f"{self.base}/card/", BRICK, format="json")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["order"]["status"], "payment_confirmed")
        enviado = self.corpo(self.chamadas(f"{MP}/v1/orders")[0])
        self.assertEqual(enviado["total_amount"], "82.50")  # total do pedido, calculado no servidor
        pagamento = enviado["transactions"]["payments"][0]
        self.assertEqual(pagamento["amount"], "82.50")
        self.assertEqual(pagamento["payment_method"]["token"], "card-token-abc")
        self.assertEqual(pagamento["payment_method"]["id"], "visa")
        self.assertEqual(pagamento["payment_method"]["installments"], 3)
        self.assertEqual(enviado["external_reference"], str(self.pedido["id"]))
        self.assertEqual(enviado["payer"]["identification"]["number"], "10000000002")
        self.assertIn("X-Idempotency-Key", self.chamadas(f"{MP}/v1/orders")[0].request.headers)
        self.assertEqual(Payment.objects.get().installments, 3)
        self.assertEqual((self.estoque().quantity, self.estoque().reserved_quantity), (8, 0))
        self.assertEqual(len(self.chamadas(f"{FOCUS}/v2/nfe")), 1)  # NF-e emitida automaticamente

    def test_valor_enviado_pelo_navegador_e_ignorado(self):
        self.mock.add(responses.POST, f"{MP}/v1/orders", json=self.mp_order())
        self.api.post(f"{self.base}/card/", {**BRICK, "transaction_amount": 1, "total_amount": "1.00"}, format="json")
        self.assertEqual(self.corpo(self.chamadas(f"{MP}/v1/orders")[0])["total_amount"], "82.50")

    def test_cartao_recusado_mostra_motivo_e_pedido_continua_aguardando(self):
        # Na API de Orders, a recusa do cartão chega como erro HTTP com o motivo em "details"
        self.mock.add(responses.POST, f"{MP}/v1/orders", json=self.mp_recusa("rejected_by_issuer"), status=400)

        resposta = self.api.post(f"{self.base}/card/", BRICK, format="json")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.data["detail"], "Pagamento recusado pelo banco emissor do cartão. Tente outro cartão."
        )
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "awaiting_payment")
        tentativa = Payment.objects.get()  # a tentativa fica registrada
        self.assertEqual((tentativa.status, tentativa.status_detail), ("rejected", "rejected_by_issuer"))

    def test_erro_da_api_do_mercado_pago(self):
        self.mock.add(responses.POST, f"{MP}/v1/orders", json={"message": "invalid token"}, status=400)
        resposta = self.api.post(f"{self.base}/card/", BRICK, format="json")
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("invalid token", resposta.data["detail"])

    def test_nao_paga_pedido_de_outra_pessoa(self):
        resposta = self.cliente_api(self.dono_sem_equipe()).post(f"{self.base}/card/", BRICK, format="json")
        self.assertEqual(resposta.status_code, 404)

    def test_nao_paga_duas_vezes(self):
        self.mock.add(responses.POST, f"{MP}/v1/orders", json=self.mp_order())
        self.api.post(f"{self.base}/card/", BRICK, format="json")
        resposta = self.api.post(f"{self.base}/card/", BRICK, format="json")
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(len(self.chamadas(f"{MP}/v1/orders")), 1)

    def dono_sem_equipe(self):
        from django.contrib.auth import get_user_model

        return get_user_model().objects.create_user(
            email="outro@email.com", password="senha-forte-123", cpf="86288366757", name="O", surname="U"
        )


class PixTests(PagamentoTestCase):
    def pix(self, status="action_required", detalhe="waiting_transfer"):
        return self.mp_order(
            status=status,
            detalhe=detalhe,
            order_id="ORD555",
            metodo="pix",
            qr_code="00020126...",
            qr_code_base64="iVBORw0KGgo=",
        )

    def test_gera_pix_com_qr_code_e_reaproveita_o_mesmo(self):
        self.mock.add(responses.POST, f"{MP}/v1/orders", json=self.pix())

        resposta = self.api.post(f"{self.base}/pix/")
        de_novo = self.api.post(f"{self.base}/pix/")

        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["pix_qr_code"], "00020126...")
        self.assertEqual(resposta.data["pix_qr_code_base64"], "iVBORw0KGgo=")
        self.assertEqual(de_novo.data["id"], resposta.data["id"])
        self.assertEqual(len(self.chamadas(f"{MP}/v1/orders")), 1)
        enviado = self.corpo(self.chamadas(f"{MP}/v1/orders")[0])["transactions"]["payments"][0]
        self.assertEqual(enviado["payment_method"], {"id": "pix", "type": "bank_transfer"})
        self.assertEqual(enviado["expiration_time"], "PT30M")

    def test_status_consulta_o_mercado_pago_e_confirma_o_pix(self):
        self.mock.add(responses.POST, f"{MP}/v1/orders", json=self.pix())
        self.api.post(f"{self.base}/pix/")
        self.mock.add(responses.GET, f"{MP}/v1/orders/ORD555", json=self.pix(status="processed", detalhe="accredited"))

        resposta = self.api.get(f"{self.base}/status/")

        self.assertEqual(resposta.data["status"], "payment_confirmed")


class WebhookTests(PagamentoTestCase):
    URL = "/api/v1/payments/webhooks/mercadopago/"

    def assinar(self, payment_id, request_id="req-1", ts="1704908010", segredo="segredo"):
        manifesto = f"id:{payment_id};request-id:{request_id};ts:{ts};"
        hash_ = hmac.new(segredo.encode(), manifesto.encode(), hashlib.sha256).hexdigest()
        return {"HTTP_X_SIGNATURE": f"ts={ts},v1={hash_}", "HTTP_X_REQUEST_ID": request_id}

    def setUp(self):
        super().setUp()
        self.mock.add(
            responses.POST,
            f"{MP}/v1/orders",
            json=self.mp_order(
                status="action_required", detalhe="waiting_transfer", order_id="ORD777", metodo="pix", qr_code="x"
            ),
        )
        self.api.post(f"{self.base}/pix/")

    def test_webhook_assinado_confirma_o_pagamento_consultando_a_api(self):
        self.mock.add(responses.GET, f"{MP}/v1/orders/ORD777", json=self.mp_order(order_id="ORD777", metodo="pix"))

        resposta = self.cliente_api().post(
            f"{self.URL}?data.id=ORD777&type=order",
            {"type": "order", "action": "order.processed", "data": {"id": "ORD777"}},
            format="json",
            **self.assinar("ord777"),  # o Mercado Pago assina o ID em minúsculas
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "payment_confirmed")

    def test_webhook_com_assinatura_falsa_e_recusado(self):
        resposta = self.cliente_api().post(
            f"{self.URL}?data.id=ORD777&type=order",
            {"type": "order", "data": {"id": "ORD777"}},
            format="json",
            **self.assinar("ord777", segredo="segredo-errado"),
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "awaiting_payment")
        self.assertEqual(len(self.chamadas(f"{MP}/v1/orders/ORD777")), 0)

    def test_aviso_que_nao_e_de_pagamento_e_ignorado(self):
        resposta = self.cliente_api().post(f"{self.URL}?type=payment&data.id=1", {}, format="json")
        self.assertEqual(resposta.status_code, 200)


class PagamentoEmPedidoCanceladoTests(PagamentoTestCase):
    def test_avisa_a_equipe_e_nao_reativa_o_pedido(self):
        from django.core import mail

        from apps.modules.orders import services as pedidos
        from apps.modules.payments import services as pagamentos

        order = Order.objects.get(pk=self.pedido["id"])
        payment = Payment.objects.create(
            order=order, payment_method="pix", amount=order.total_price, external_id="ORD5"
        )
        pedidos.cancelar_pedido(order)  # ex.: expirou antes de o Pix cair
        mail.outbox.clear()

        with self.captureOnCommitCallbacks(execute=True):
            pagamentos.aplicar_status(self.tenant, payment, self.mp_order(order_id="ORD5", metodo="pix"))

        order.refresh_from_db()
        self.assertEqual(order.status, "canceled")
        self.assertTrue(any("pedido cancelado" in m.subject for m in mail.outbox))
        self.assertIn("dono@lojateste.com", {m.to[0] for m in mail.outbox})


class ReembolsoTests(PagamentoTestCase):
    def pagar_com_cartao(self):
        self.mock.add(responses.POST, f"{MP}/v1/orders", json=self.mp_order(order_id="ORD1"))
        self.mock.add(responses.POST, f"{FOCUS}/v2/nfe", json={"status": "processando_autorizacao"}, status=202)
        with self.captureOnCommitCallbacks(execute=True):
            self.api.post(f"{self.base}/card/", BRICK, format="json")
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "payment_confirmed")

    def test_reembolsa_no_mercado_pago_cancela_e_devolve_ao_estoque(self):
        self.pagar_com_cartao()
        estoque_pago = self.estoque().quantity
        self.mock.add(responses.POST, f"{MP}/v1/orders/ORD1/refund", json={"id": "ORD1", "status": "refunded"})

        resposta = self.cliente_api(self.dono).post(f"{self.base}/refund/", {"return_to_stock": True}, format="json")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["order"]["status"], "canceled")
        self.assertEqual(Payment.objects.get(external_id="ORD1").status, "refunded")
        self.assertEqual(self.estoque().quantity, estoque_pago + 2)
        chamada = self.chamadas(f"{MP}/v1/orders/ORD1/refund")[0]
        self.assertTrue(chamada.request.headers.get("X-Idempotency-Key"))

    def test_recusa_do_mercado_pago_nao_cancela_nada(self):
        self.pagar_com_cartao()
        self.mock.add(
            responses.POST, f"{MP}/v1/orders/ORD1/refund", json={"message": "insufficient balance"}, status=400
        )

        resposta = self.cliente_api(self.dono).post(f"{self.base}/refund/")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "payment_confirmed")
        self.assertEqual(Payment.objects.get(external_id="ORD1").status, "approved")

    def test_so_a_equipe_e_so_pedido_pago(self):
        self.assertEqual(self.api.post(f"{self.base}/refund/").status_code, 403)
        resposta = self.cliente_api(self.dono).post(f"{self.base}/refund/")
        self.assertEqual(resposta.status_code, 400)  # ainda aguardando pagamento
