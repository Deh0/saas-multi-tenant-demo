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
    "payment_method_id": "master",
    "issuer_id": "24",
    "payer": {"email": "cliente@email.com", "identification": {"type": "CPF", "number": "100.000.000-02"}},
}


class PagamentoTestCase(IntegracoesTestCase):
    def setUp(self):
        super().setUp()
        self.pedido = self.comprar(quantidade=2, servico=1)  # 60,00 + 22,50 de frete
        self.base = f"/api/v1/payments/orders/{self.pedido['id']}"

    def estoque(self):
        return Stock.objects.get(product=self.caneca, product_variant__isnull=True)


class CartaoTests(PagamentoTestCase):
    def test_config_publica_para_o_formulario(self):
        dados = self.cliente_api().get("/api/v1/payments/config/").data
        self.assertEqual(dados, {"enabled": True, "public_key": "TEST-public", "shipping_enabled": True})

    def test_cartao_aprovado_confirma_pedido_baixa_estoque_e_emite_nfe(self):
        self.mock.add(responses.POST, f"{MP}/v1/payments", json=self.mp_pagamento(installments=3))
        self.mock.add(responses.POST, f"{FOCUS}/v2/nfe", json={"status": "processando_autorizacao"}, status=202)

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.api.post(f"{self.base}/card/", BRICK, format="json")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["order"]["status"], "paid")
        enviado = self.corpo(self.chamadas(f"{MP}/v1/payments")[0])
        self.assertEqual(enviado["transaction_amount"], 82.5)  # total do pedido, calculado no servidor
        self.assertEqual(enviado["token"], "card-token-abc")
        self.assertEqual(enviado["installments"], 3)
        self.assertEqual(enviado["external_reference"], str(self.pedido["id"]))
        self.assertEqual(enviado["payer"]["identification"]["number"], "10000000002")
        self.assertIn("X-Idempotency-Key", self.chamadas(f"{MP}/v1/payments")[0].request.headers)
        self.assertEqual((self.estoque().quantity, self.estoque().reserved_quantity), (8, 0))
        self.assertEqual(len(self.chamadas(f"{FOCUS}/v2/nfe")), 1)  # NF-e emitida automaticamente

    def test_valor_enviado_pelo_navegador_e_ignorado(self):
        self.mock.add(responses.POST, f"{MP}/v1/payments", json=self.mp_pagamento())
        self.api.post(f"{self.base}/card/", {**BRICK, "transaction_amount": 1}, format="json")
        self.assertEqual(self.corpo(self.chamadas(f"{MP}/v1/payments")[0])["transaction_amount"], 82.5)

    def test_cartao_recusado_mostra_motivo_e_pedido_continua_aguardando(self):
        self.mock.add(
            responses.POST,
            f"{MP}/v1/payments",
            json=self.mp_pagamento(status="rejected", detalhe="cc_rejected_insufficient_amount"),
        )

        resposta = self.api.post(f"{self.base}/card/", BRICK, format="json")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.data["detail"], "Saldo ou limite insuficiente.")
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "awaiting_payment")
        self.assertEqual(Payment.objects.get().status, "rejected")  # a tentativa fica registrada

    def test_erro_da_api_do_mercado_pago(self):
        self.mock.add(responses.POST, f"{MP}/v1/payments", json={"message": "invalid token"}, status=400)
        resposta = self.api.post(f"{self.base}/card/", BRICK, format="json")
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("invalid token", resposta.data["detail"])

    def test_nao_paga_pedido_de_outra_pessoa(self):
        resposta = self.cliente_api(self.dono_sem_equipe()).post(f"{self.base}/card/", BRICK, format="json")
        self.assertEqual(resposta.status_code, 404)

    def test_nao_paga_duas_vezes(self):
        self.mock.add(responses.POST, f"{MP}/v1/payments", json=self.mp_pagamento())
        self.api.post(f"{self.base}/card/", BRICK, format="json")
        resposta = self.api.post(f"{self.base}/card/", BRICK, format="json")
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(len(self.chamadas(f"{MP}/v1/payments")), 1)

    def dono_sem_equipe(self):
        from django.contrib.auth import get_user_model

        return get_user_model().objects.create_user(
            email="outro@email.com", password="senha-forte-123", cpf="10000000099", name="O", surname="U"
        )


class PixTests(PagamentoTestCase):
    def pix(self, status="pending"):
        return self.mp_pagamento(
            status=status,
            detalhe="pending_waiting_transfer",
            pagamento_id=555,
            metodo="pix",
            point_of_interaction={"transaction_data": {"qr_code": "00020126...", "qr_code_base64": "iVBORw0KGgo="}},
        )

    def test_gera_pix_com_qr_code_e_reaproveita_o_mesmo(self):
        self.mock.add(responses.POST, f"{MP}/v1/payments", json=self.pix())

        resposta = self.api.post(f"{self.base}/pix/")
        de_novo = self.api.post(f"{self.base}/pix/")

        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["pix_qr_code"], "00020126...")
        self.assertEqual(resposta.data["pix_qr_code_base64"], "iVBORw0KGgo=")
        self.assertEqual(de_novo.data["id"], resposta.data["id"])
        self.assertEqual(len(self.chamadas(f"{MP}/v1/payments")), 1)
        enviado = self.corpo(self.chamadas(f"{MP}/v1/payments")[0])
        self.assertEqual(enviado["payment_method_id"], "pix")
        self.assertIn("date_of_expiration", enviado)

    def test_status_consulta_o_mercado_pago_e_confirma_o_pix(self):
        self.mock.add(responses.POST, f"{MP}/v1/payments", json=self.pix())
        self.api.post(f"{self.base}/pix/")
        self.mock.add(responses.GET, f"{MP}/v1/payments/555", json=self.pix(status="approved"))

        resposta = self.api.get(f"{self.base}/status/")

        self.assertEqual(resposta.data["status"], "paid")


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
            f"{MP}/v1/payments",
            json=self.mp_pagamento(
                status="pending", detalhe="pending_waiting_transfer", pagamento_id=777, metodo="pix"
            ),
        )
        self.api.post(f"{self.base}/pix/")

    def test_webhook_assinado_confirma_o_pagamento_consultando_a_api(self):
        self.mock.add(responses.GET, f"{MP}/v1/payments/777", json=self.mp_pagamento(pagamento_id=777, metodo="pix"))

        resposta = self.cliente_api().post(
            f"{self.URL}?data.id=777&type=payment",
            {"type": "payment", "data": {"id": "777"}},
            format="json",
            **self.assinar("777"),
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "paid")

    def test_webhook_com_assinatura_falsa_e_recusado(self):
        resposta = self.cliente_api().post(
            f"{self.URL}?data.id=777&type=payment",
            {"type": "payment", "data": {"id": "777"}},
            format="json",
            **self.assinar("777", segredo="segredo-errado"),
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "awaiting_payment")
        self.assertEqual(len(self.chamadas(f"{MP}/v1/payments/777")), 0)

    def test_aviso_que_nao_e_de_pagamento_e_ignorado(self):
        resposta = self.cliente_api().post(f"{self.URL}?type=merchant_order&data.id=1", {}, format="json")
        self.assertEqual(resposta.status_code, 200)
