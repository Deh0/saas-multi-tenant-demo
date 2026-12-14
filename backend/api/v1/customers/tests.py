"""Clientes no ERP: dados mascarados, revelação auditada, recorrentes e cupom exclusivo."""

from datetime import timedelta

from django.core import mail
from django.utils import timezone

from apps.modules.coupons import services as cupons
from apps.modules.crm.models import ConfiguracaoClientes
from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import Address, AuditLog

URL = "/api/v1/customers/"


class ClientesTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.api_dono = self.cliente_api(self.dono)
        self.cliente.phone_number = "41999998888"
        self.cliente.save()
        Address.objects.create(
            user=self.cliente,
            cep="80000000",
            street="Rua XV",
            number="10",
            district="Centro",
            city="Curitiba",
            state="PR",
        )

    def pedido(self, status="delivered", dias_atras=1):
        o = Order.objects.create(user=self.cliente, subtotal_price=50, total_price=50, status=status)
        Order.objects.filter(pk=o.pk).update(created_at=timezone.now() - timedelta(days=dias_atras))
        return o

    def test_lista_mascara_dados_e_nao_inclui_a_equipe(self):
        dados = self.api_dono.get(URL).data["results"]
        self.assertEqual([c["nome"] for c in dados], ["Cli Ente"])  # a dona não aparece
        self.assertEqual(dados[0]["cpf"], "***.444.777-**")
        self.assertEqual(dados[0]["email"], "cl***@email.com")

    def test_busca_por_nome_email_e_cpf(self):
        for termo in ("Cli", "cliente@", "444777"):
            self.assertEqual(len(self.api_dono.get(URL, {"search": termo}).data["results"]), 1, termo)
        self.assertEqual(len(self.api_dono.get(URL, {"search": "ninguem"}).data["results"]), 0)

    def test_contato_e_endereco_so_com_pedido_em_andamento(self):
        sem = self.api_dono.get(f"{URL}{self.cliente.id}/").data
        self.assertEqual((sem["contato"]["email"], sem["contato"]["enderecos"]), ("cl***@email.com", []))
        self.assertEqual(self.api_dono.post(f"{URL}{self.cliente.id}/reveal-cpf/").status_code, 403)

        self.pedido(status="ready_to_ship")
        com = self.api_dono.get(f"{URL}{self.cliente.id}/").data
        self.assertEqual(com["contato"]["email"], "cliente@email.com")
        self.assertIn("Curitiba", com["contato"]["enderecos"][0])
        self.assertEqual(com["contato"]["cpf"], "***.444.777-**")  # CPF continua mascarado

        revelado = self.api_dono.post(f"{URL}{self.cliente.id}/reveal-cpf/")
        self.assertEqual(revelado.data["cpf"], "11144477735")
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.DADOS_PESSOAIS_ACESSADOS, user=self.dono).exists())

    def test_recorrente_pela_regra_da_loja(self):
        for _ in range(2):
            self.pedido()
        self.pedido(dias_atras=200)  # fora da janela
        self.assertEqual(self.api_dono.get(f"{URL}indicators/").data["recorrentes"], 0)
        ConfiguracaoClientes.objects.update_or_create(
            pk=ConfiguracaoClientes.atual().pk, defaults={"pedidos_minimos": 2}
        )
        self.assertEqual(self.api_dono.get(f"{URL}indicators/").data["recorrentes"], 1)
        self.assertTrue(self.api_dono.get(f"{URL}{self.cliente.id}/").data["recorrente"])

    def test_cupom_exclusivo_so_vale_para_o_cliente(self):
        resposta = self.api_dono.post(
            f"{URL}{self.cliente.id}/coupon/", {"discount_type": "percentage", "discount_value": "15"}
        )
        self.assertEqual(resposta.status_code, 201, resposta.data)
        codigo = resposta.data["code"]
        self.assertIn(codigo, mail.outbox[0].body)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.CUPOM_EXCLUSIVO).exists())
        self.assertEqual(cupons.validar(codigo, self.cliente, 100).code, codigo)
        with self.assertRaises(cupons.CupomInvalido):
            cupons.validar(codigo, self.dono, 100)

    def test_so_com_o_modulo_clientes(self):
        self.assertEqual(self.cliente_api(self.cliente).get(URL).status_code, 403)
