"""LGPD: consentimento no cadastro, correção, exportação e exclusão (anonimização) de dados."""

from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import Address, AuditLog, LGPDConsent

REGISTRO = "/api/v1/auth/register/"
LOGIN = "/api/v1/auth/token/"
REFRESH = "/api/v1/auth/token/refresh/"
DADOS = {"email": "nova@email.com", "password": "uma-senha-boa-123", "name": "N", "surname": "C", "cpf": "39053344705"}


class ConsentimentoTests(LojaTestCase):
    def test_cadastro_sem_aceitar_os_termos_e_recusado(self):
        for valor in (None, False):
            dados = dict(DADOS) if valor is None else {**DADOS, "accept_terms": valor}
            resposta = self.cliente_api().post(REGISTRO, dados)
            self.assertEqual(resposta.status_code, 400)
            self.assertIn("accept_terms", resposta.data)

    def test_cadastro_grava_os_aceites_com_ip_e_versao(self):
        resposta = self.cliente_api().post(REGISTRO, {**DADOS, "accept_terms": True}, REMOTE_ADDR="203.0.113.9")
        self.assertEqual(resposta.status_code, 201, resposta.data)

        consentimentos = {c.consent_type: c for c in LGPDConsent.objects.filter(user__email="nova@email.com")}
        self.assertTrue(consentimentos["terms_of_use"].accepted)
        self.assertTrue(consentimentos["privacy_policy"].accepted)
        self.assertFalse(consentimentos["marketing"].accepted)  # opcional e desmarcado por padrão
        self.assertEqual(consentimentos["terms_of_use"].ip_address, "203.0.113.9")
        self.assertTrue(consentimentos["terms_of_use"].version)

    def test_marketing_pode_ser_dado_e_revogado(self):
        api = self.cliente_api(self.cliente)
        self.assertFalse(api.get("/api/v1/auth/me/privacy/").data["marketing"])
        self.assertTrue(api.patch("/api/v1/auth/me/privacy/", {"marketing": True}).data["marketing"])
        self.assertFalse(api.patch("/api/v1/auth/me/privacy/", {"marketing": False}).data["marketing"])


class MeusDadosTests(LojaTestCase):
    def test_corrigir_dados_mas_nao_email_nem_cpf(self):
        api = self.cliente_api(self.cliente)
        resposta = api.patch("/api/v1/auth/me/", {"name": "Novo", "email": "outro@email.com", "cpf": "39053344705"})
        self.assertEqual(resposta.status_code, 200)
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.name, "Novo")
        self.assertEqual(self.cliente.email, "cliente@email.com")
        self.assertEqual(self.cliente.cpf, "11144477735")

    def test_exportar_traz_so_os_dados_do_proprio_usuario(self):
        Order.objects.create(user=self.cliente, subtotal_price=10, total_price=10, status="delivered")
        Order.objects.create(user=self.dono, subtotal_price=99, total_price=99)

        resposta = self.cliente_api(self.cliente).get("/api/v1/auth/me/export/")

        self.assertEqual(resposta.status_code, 200)
        self.assertIn("attachment", resposta["Content-Disposition"])
        self.assertEqual(resposta.data["conta"]["cpf"], "11144477735")
        self.assertEqual([p["total"] for p in resposta.data["pedidos"]], ["10.00"])
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.DADOS_EXPORTADOS, user=self.cliente).exists())

    def test_exportar_exige_login(self):
        self.assertEqual(self.cliente_api().get("/api/v1/auth/me/export/").status_code, 401)


class ExclusaoDeContaTests(LojaTestCase):
    URL = "/api/v1/auth/me/delete/"

    def test_exige_a_senha(self):
        resposta = self.cliente_api(self.cliente).post(self.URL, {"password": "errada"})
        self.assertEqual(resposta.status_code, 400)
        self.cliente.refresh_from_db()
        self.assertTrue(self.cliente.is_active)

    def test_anonimiza_mantendo_os_pedidos(self):
        tokens = self.cliente_api().post(LOGIN, {"email": "cliente@email.com", "password": "senha-forte-123"}).data
        Address.objects.create(
            user=self.cliente, cep="01001000", street="Rua A", number="1", district="Centro", city="SP", state="SP"
        )
        pedido = Order.objects.create(
            user=self.cliente,
            subtotal_price=10,
            total_price=10,
            status="delivered",
            delivery_address_snapshot={"street": "Rua A"},
        )

        resposta = self.cliente_api(self.cliente).post(self.URL, {"password": "senha-forte-123"})

        self.assertEqual(resposta.status_code, 204)
        self.cliente.refresh_from_db()
        self.assertFalse(self.cliente.is_active)
        self.assertNotIn("cliente@email.com", self.cliente.email)
        self.assertEqual((self.cliente.name, self.cliente.phone_number), ("Cliente", None))
        self.assertNotEqual(self.cliente.cpf, "11144477735")
        self.assertFalse(self.cliente.has_usable_password())
        self.assertEqual((self.cliente.totp_secret, self.cliente.totp_enabled_at), ("", None))
        self.assertFalse(Address.objects.filter(user=self.cliente).exists())
        # O pedido (registro fiscal) continua existindo, com o endereço congelado
        pedido.refresh_from_db()
        self.assertEqual(pedido.delivery_address_snapshot, {"street": "Rua A"})
        # Sessões encerradas e o e-mail fica livre para uma nova conta
        self.assertEqual(self.cliente_api().post(REFRESH, {"refresh": tokens["refresh"]}).status_code, 401)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.CONTA_EXCLUIDA).exists())
        novo = self.cliente_api().post(REGISTRO, {**DADOS, "email": "cliente@email.com", "accept_terms": True})
        self.assertEqual(novo.status_code, 201, novo.data)

    def test_recusa_com_pedido_em_andamento(self):
        Order.objects.create(user=self.cliente, subtotal_price=10, total_price=10, status="awaiting_payment")
        resposta = self.cliente_api(self.cliente).post(self.URL, {"password": "senha-forte-123"})
        self.assertEqual(resposta.status_code, 409)
        self.cliente.refresh_from_db()
        self.assertTrue(self.cliente.is_active)

    def test_equipe_da_loja_nao_se_exclui_por_aqui(self):
        resposta = self.cliente_api(self.dono).post(self.URL, {"password": "senha-forte-123"})
        self.assertEqual(resposta.status_code, 409)
