"""Manutenção diária: expiração de pedidos, alertas à equipe e retenção de dados."""

from datetime import timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.db import connection
from django.utils import timezone

from apps.modules.catalog.models import Product
from apps.modules.inventory import services as estoque
from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Cart, Order
from apps.modules.payments.models import Payment
from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import AuditLog


class ExpiracaoDePedidosTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.caneca = Product.objects.create(name="Caneca", sku="CAN", slug="caneca", price="30.00")
        self.variante = estoque.variacao_padrao(self.caneca)
        estoque.movimentar(self.variante, "entry", 10)

    def pedido(self, horas_atras):
        order = Order.objects.create(user=self.cliente, subtotal_price=30, total_price=30)
        order.items.create(
            product_variant=self.variante, quantity=2, unit_price=30, subtotal=60, product_name_snapshot="Caneca"
        )
        estoque.movimentar(self.variante, "reservation", 2)
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(hours=horas_atras))
        return order

    def test_pedido_abandonado_e_cancelado_e_estoque_volta(self):
        velho, novo = self.pedido(72), self.pedido(1)

        self.assertEqual(pedidos.expirar_pedidos_nao_pagos(horas=48), 1)

        velho.refresh_from_db()
        novo.refresh_from_db()
        self.assertEqual((velho.status, novo.status), ("canceled", "awaiting_payment"))
        self.assertEqual(estoque.obter_estoque(self.variante).reserved_quantity, 2)

    def test_nao_expira_com_pagamento_em_andamento(self):
        em_analise, pix_valido, pix_vencido = self.pedido(72), self.pedido(72), self.pedido(72)
        Payment.objects.create(order=em_analise, payment_method="visa", amount=30, status="in_process")
        Payment.objects.create(
            order=pix_valido,
            payment_method="pix",
            amount=30,
            status="pending",
            pix_expires_at=timezone.now() + timedelta(minutes=10),
        )
        Payment.objects.create(
            order=pix_vencido,
            payment_method="pix",
            amount=30,
            status="pending",
            pix_expires_at=timezone.now() - timedelta(hours=1),
        )

        self.assertEqual(list(pedidos.pedidos_para_expirar(48)), [pix_vencido])


class AlertasDaEquipeTests(LojaTestCase):
    def test_estoque_minimo_avisa_a_equipe_uma_vez(self):
        caneca = Product.objects.create(name="Caneca", sku="CAN", slug="caneca", price="30.00")
        variante = estoque.variacao_padrao(caneca)
        estoque.movimentar(variante, "entry", 10)
        estoque.obter_estoque(variante).__class__.objects.filter(product_variant=variante).update(minimum_quantity=3)

        with self.captureOnCommitCallbacks(execute=True):
            estoque.movimentar(variante, "exit", 6)  # 4 disponíveis: ainda acima do mínimo
        self.assertEqual(len(mail.outbox), 0)
        with self.captureOnCommitCallbacks(execute=True):
            estoque.movimentar(variante, "exit", 1)  # 3: chegou ao mínimo
            estoque.movimentar(variante, "exit", 1)  # 2: já estava abaixo, não repete
        self.assertIn("Estoque baixo", mail.outbox[0].subject)
        destinatarios = {m.to[0] for m in mail.outbox}
        self.assertIn("dono@lojateste.com", destinatarios)
        self.assertNotIn("cliente@email.com", destinatarios)
        self.assertTrue(all("Estoque baixo" in m.subject for m in mail.outbox))
        self.assertEqual(len(mail.outbox), len(destinatarios))  # um aviso por pessoa, uma única vez


class ComandoManutencaoTests(LojaTestCase):
    def test_roda_em_todas_as_lojas_e_aplica_retencao(self):
        antigo = AuditLog.objects.create(action=AuditLog.LOGIN, user_email="velho@email.com")
        AuditLog.objects.filter(pk=antigo.pk).update(created_at=timezone.now() - timedelta(days=800))
        recente = AuditLog.objects.create(action=AuditLog.LOGIN, user_email="novo@email.com")
        carrinho = Cart.objects.create(user=self.cliente)
        Cart.objects.filter(pk=carrinho.pk).update(updated_at=timezone.now() - timedelta(days=120))

        saida = StringIO()
        erros = StringIO()
        try:
            call_command("manutencao_diaria", stdout=saida, stderr=erros)
        except SystemExit:
            self.fail(erros.getvalue())
        connection.set_tenant(self.tenant)

        self.assertIn(self.tenant.schema_name, saida.getvalue())
        self.assertFalse(AuditLog.objects.filter(pk=antigo.pk).exists())
        self.assertTrue(AuditLog.objects.filter(pk=recente.pk).exists())
        self.assertFalse(Cart.objects.filter(pk=carrinho.pk).exists())
