"""Etapas do pedido após o pagamento e e-mails transacionais ao cliente."""

from django.core import mail

from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase


class StatusDoPedidoTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.pedido = Order.objects.create(
            user=self.cliente, subtotal_price=10, total_price=10, status="payment_confirmed"
        )
        self.url = f"/api/v1/orders/{self.pedido.id}/status/"

    def mudar(self, status, user=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.cliente_api(user or self.dono).post(self.url, {"status": status})

    def test_equipe_avanca_ate_a_entrega_e_cliente_recebe_emails(self):
        for status in ("in_production", "shipped", "delivered"):
            resposta = self.mudar(status)
            self.assertEqual(resposta.status_code, 200, resposta.data)

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status, "delivered")
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(mail.outbox[-1].to, ["cliente@email.com"])
        self.assertIn("entregue", mail.outbox[-1].subject)
        self.assertEqual(self.pedido.history.count(), 3)

    def test_transicao_invalida_e_recusada(self):
        self.assertEqual(self.mudar("delivered").status_code, 400)  # pulou o envio
        self.assertEqual(self.mudar("awaiting_payment").status_code, 400)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status, "payment_confirmed")

    def test_cliente_nao_muda_status(self):
        self.assertEqual(self.mudar("shipped", user=self.cliente).status_code, 403)
