"""Financeiro: permissões por módulo, lançamentos, contas a pagar, vendas automáticas e fluxo de caixa."""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.modules.finance import services
from apps.modules.finance.models import Lancamento
from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import Employee, Role

URL = "/api/v1/finance/"


class FinanceiroTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        services.garantir_categorias_padrao()
        self.aluguel = services.categoria("aluguel")
        self.api_dono = self.cliente_api(self.dono)

    def funcionario(self, modulos):
        user = get_user_model().objects.create_user(
            email=f"func{len(modulos)}@loja.com",
            password="x" * 12,
            cpf="39053344705" if modulos else "16899535009",
            name="Func",
            surname="Ionário",
        )
        cargo = Role.objects.create(name=f"Cargo {modulos}", permissions=modulos)
        Employee.objects.create(user=user, role=cargo)
        return user

    def test_permissao_por_modulo(self):
        contador = self.funcionario(["financeiro"])
        vendedor = self.funcionario([])
        self.assertEqual(self.cliente_api(contador).get(f"{URL}entries/").status_code, 200)
        self.assertEqual(self.cliente_api(vendedor).get(f"{URL}entries/").status_code, 403)
        self.assertEqual(self.cliente_api(self.cliente).get(f"{URL}entries/").status_code, 403)

    def test_conta_a_pagar_e_pagamento(self):
        vence = timezone.localdate() + timedelta(days=3)
        resposta = self.api_dono.post(
            f"{URL}entries/",
            {
                "kind": "expense",
                "category": self.aluguel.id,
                "description": "Aluguel",
                "amount": "1500.00",
                "due_date": vence.isoformat(),
            },
        )
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["status"], "open")
        self.assertEqual(resposta.data["created_by_name"], "Dona Loja")
        self.assertEqual([c["id"] for c in self.api_dono.get(f"{URL}upcoming/").data], [resposta.data["id"]])

        pago = self.api_dono.post(f"{URL}entries/{resposta.data['id']}/pay/")

        self.assertEqual(pago.data["status"], "paid")
        self.assertEqual(self.api_dono.get(f"{URL}upcoming/").data, [])

    def test_categoria_do_tipo_errado_e_recusada(self):
        vendas = services.categoria("vendas")
        resposta = self.api_dono.post(
            f"{URL}entries/", {"kind": "expense", "category": vendas.id, "description": "x", "amount": "10"}
        )
        self.assertEqual(resposta.status_code, 400)

    def test_venda_paga_entra_no_caixa_e_reembolso_sai(self):
        order = Order.objects.create(user=self.cliente, subtotal_price=100, total_price=100)
        pedidos.marcar_como_pago(order)
        services.registrar_venda(order)  # chamar de novo não duplica
        self.assertEqual(Lancamento.objects.filter(order=order, source="venda").count(), 1)

        pedidos.cancelar_pedido_pago(order, devolver_ao_estoque=False)

        estorno = Lancamento.objects.get(order=order, source="estorno")
        self.assertEqual((estorno.kind, estorno.amount), ("expense", Decimal("100.00")))
        # Automáticos não podem ser editados nem apagados
        self.assertEqual(self.api_dono.delete(f"{URL}entries/{estorno.id}/").status_code, 400)

    def test_fluxo_de_caixa_do_periodo(self):
        def lancar(tipo, chave, valor, pago_em):
            Lancamento.objects.create(
                kind=tipo,
                category=services.categoria(chave),
                description="x",
                amount=Decimal(valor),
                due_date=pago_em,
                paid_at=pago_em,
            )

        lancar("income", "vendas", "1000", date(2026, 11, 20))  # antes do período: saldo inicial
        lancar("income", "vendas", "500", date(2026, 12, 5))
        lancar("expense", "aluguel", "200", date(2026, 12, 10))
        Lancamento.objects.create(  # em aberto: não entra no caixa, só na previsão
            kind="expense", category=self.aluguel, description="x", amount=Decimal("300"), due_date=date(2026, 12, 20)
        )

        dados = self.api_dono.get(f"{URL}cashflow/?start=2026-12-01&end=2026-12-31").data

        self.assertEqual(
            (dados["saldo_inicial"], dados["entradas"], dados["saidas"], dados["saldo_final"], dados["lucro_liquido"]),
            ("1000.00", "500.00", "200.00", "1300.00", "300.00"),
        )
        self.assertEqual(dados["a_pagar_em_aberto"], "300.00")

    def test_exportar_csv(self):
        Lancamento.objects.create(
            kind="expense",
            category=self.aluguel,
            description="=cmd",
            amount=Decimal("10"),
            due_date=timezone.localdate(),
        )
        resposta = self.api_dono.get(f"{URL}export/")
        texto = resposta.content.decode()
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("'=cmd", texto)  # proteção contra fórmula
        self.assertIn("-10,00", texto)
        self.assertIn("Lucro líquido", texto)
