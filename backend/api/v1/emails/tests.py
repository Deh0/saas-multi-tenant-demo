"""Modelos de e-mail (RF087): personalização, marcadores seguros e volta ao padrão."""

from django.core import mail

from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/emails/templates/"


class ModelosDeEmailTests(LojaTestCase):
    def test_modelo_personalizado_e_usado_no_envio(self):
        api = self.cliente_api(self.dono)
        resposta = api.put(
            f"{URL}payment_confirmed/", {"subject": "Oba, {cliente}!", "body": "Pagamento do {pedido} ok. {loja}"}
        )
        self.assertEqual(resposta.status_code, 200)
        order = Order.objects.create(user=self.cliente, subtotal_price=10, total_price=10)

        with self.captureOnCommitCallbacks(execute=True):
            pedidos.marcar_como_pago(order)

        email = next(m for m in mail.outbox if m.to == ["cliente@email.com"])
        self.assertEqual(email.subject, "Oba, Cli!")
        self.assertIn(f"Pagamento do #{order.id} ok.", email.body)

    def test_marcador_malicioso_nao_executa(self):
        previa = (
            self.cliente_api(self.dono)
            .post(
                f"{URL}delivered/preview/", {"subject": "{cliente.__class__.__init__.__globals__}", "body": "{total}"}
            )
            .data
        )
        self.assertEqual(previa["subject"], "{cliente.__class__.__init__.__globals__}")  # fica como texto
        self.assertEqual(previa["body"], "R$ 120.00")

    def test_voltar_ao_padrao_e_permissao(self):
        api = self.cliente_api(self.dono)
        api.put(f"{URL}shipped/", {"subject": "X", "body": "Y"})
        padrao = api.delete(f"{URL}shipped/").data
        self.assertFalse(padrao["personalizado"])
        self.assertIn("{cliente}", padrao["body"])
        self.assertEqual(self.cliente_api(self.cliente).get(URL).status_code, 403)
