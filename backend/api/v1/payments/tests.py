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


class DevolucaoPeloClienteTests(PagamentoTestCase):
    """RF052: o cliente pede; a loja aceita (reembolso automático) ou recusa com justificativa."""

    def entregar(self):
        from apps.modules.orders import services as pedidos

        self.mock.add(responses.POST, f"{MP}/v1/orders", json=self.mp_order(order_id="ORD1"))
        self.mock.add(responses.POST, f"{FOCUS}/v2/nfe", json={"status": "processando_autorizacao"}, status=202)
        with self.captureOnCommitCallbacks(execute=True):
            self.api.post(f"{self.base}/card/", BRICK, format="json")
        order = Order.objects.get(pk=self.pedido["id"])
        for etapa in ("shipped", "delivered"):
            pedidos.avancar_status(order, etapa)
        return order

    def pedir(self, kind="regret", reason=""):
        return self.api.post(f"/api/v1/orders/{self.pedido['id']}/return-request/", {"kind": kind, "reason": reason})

    def test_arrependimento_aceito_reembolsa(self):
        self.entregar()
        resposta = self.pedir()
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(self.pedir().status_code, 400)  # não abre duas
        self.mock.add(responses.POST, f"{MP}/v1/orders/ORD1/refund", json={"id": "ORD1", "status": "refunded"})

        decisao = self.cliente_api(self.dono).post(
            f"/api/v1/orders/returns/{resposta.data['id']}/decide/", {"accept": True, "response": "Tudo certo!"}
        )

        self.assertEqual(decisao.status_code, 200, decisao.data)
        self.assertEqual(decisao.data["status"], "done")
        self.assertEqual(Order.objects.get(pk=self.pedido["id"]).status, "canceled")
        self.assertEqual(Payment.objects.get(external_id="ORD1").status, "refunded")

    def test_prazo_de_7_dias_e_pedido_nao_entregue(self):
        from datetime import timedelta

        from django.utils import timezone

        from apps.modules.orders.models import OrderHistory

        self.assertEqual(self.pedir().status_code, 400)  # ainda não entregue
        self.entregar()
        OrderHistory.objects.filter(status="delivered").update(created_at=timezone.now() - timedelta(days=10))
        self.assertIn("7 dias", self.pedir().data["detail"])
        self.assertEqual(self.pedir("defect", "Veio trincada").status_code, 201)  # defeito: 90 dias

    def test_recusa_exige_justificativa_e_so_a_equipe_decide(self):
        self.entregar()
        sid = self.pedir("exchange", "Quero outra cor").data["id"]
        url = f"/api/v1/orders/returns/{sid}/decide/"
        self.assertEqual(self.api.post(url, {"accept": False, "response": "x"}).status_code, 403)
        equipe = self.cliente_api(self.dono)
        self.assertEqual(equipe.post(url, {"accept": False}).status_code, 400)
        recusa = equipe.post(url, {"accept": False, "response": "Cor esgotada"})
        self.assertEqual(recusa.data["status"], "denied")
        pedido = self.api.get(f"/api/v1/orders/{self.pedido['id']}/").data
        self.assertEqual(pedido["returns"][0]["response"], "Cor esgotada")

    def test_outro_cliente_nao_pede_pelo_pedido_alheio(self):
        self.entregar()
        from django.contrib.auth import get_user_model

        outro = get_user_model().objects.create_user(
            email="outro@x.com", password="x" * 12, cpf="39053344705", name="O", surname="X"
        )
        resposta = self.cliente_api(outro).post(
            f"/api/v1/orders/{self.pedido['id']}/return-request/", {"kind": "regret"}
        )
        self.assertEqual(resposta.status_code, 404)


class GestaoDePagamentosTests(PagamentoTestCase):
    """RF074 e RF076.3: busca, suspeitas, indicadores, conciliação e lista de notas."""

    URL = "/api/v1/payments/manage/"

    def test_conciliacao_aplica_o_status_do_mercado_pago(self):
        order = Order.objects.get(pk=self.pedido["id"])
        Payment.objects.create(order=order, payment_method="pix", amount=order.total_price, external_id="ORD9")
        self.mock.add(responses.GET, f"{MP}/v1/orders/ORD9", json=self.mp_order(order_id="ORD9", metodo="pix"))
        self.mock.add(responses.POST, f"{FOCUS}/v2/nfe", json={"status": "processando_autorizacao"}, status=202)

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.cliente_api(self.dono).post(f"{self.URL}reconcile/")

        self.assertEqual(resposta.data["atualizados"], 1)
        self.assertEqual(Order.objects.get(pk=order.pk).status, "payment_confirmed")

    def test_recusas_repetidas_viram_suspeita_e_indicadores(self):
        order = Order.objects.get(pk=self.pedido["id"])
        for _ in range(3):
            Payment.objects.create(order=order, payment_method="visa", amount=10, status="rejected")
        Payment.objects.create(order=order, payment_method="visa", amount=order.total_price, status="approved")
        api = self.cliente_api(self.dono)

        lista = api.get(self.URL, {"suspicious": 1}).data["results"]
        self.assertTrue(lista and all(p["suspeita"] == "3 recusas em 24 h" for p in lista))
        indicadores = api.get(f"{self.URL}indicators/").data
        self.assertEqual(
            (indicadores["aprovados"], indicadores["recusados"], indicadores["taxa_aprovacao"]), (1, 3, 25.0)
        )
        self.assertEqual(len(api.get(f"{self.URL}order/{order.id}/").data), 4)
        self.assertEqual(len(api.get(self.URL, {"search": "Cli"}).data["results"]), 4)

    def test_lista_de_notas_e_permissao(self):
        order = Order.objects.get(pk=self.pedido["id"])
        order.invoices.create(amount=order.total_price, status="erro_autorizacao", rejection_reason="NCM inválido")
        dados = self.cliente_api(self.dono).get("/api/v1/nfe/invoices/", {"status": "erro_autorizacao"}).data["results"]
        self.assertEqual(dados[0]["motivo_rejeicao"], "NCM inválido")
        self.assertEqual(self.cliente_api(self.cliente).get(self.URL).status_code, 403)
        self.assertEqual(self.cliente_api(self.cliente).get("/api/v1/nfe/invoices/").status_code, 403)
