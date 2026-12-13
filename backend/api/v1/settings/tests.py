from django.db import connection

from apps.modules.payments.models import PaymentSettings
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/settings/"


class ConfiguracoesTests(LojaTestCase):
    def test_equipe_salva_e_credenciais_nao_sao_devolvidas(self):
        api = self.cliente_api(self.dono)
        resposta = api.patch(
            URL,
            {
                "payment": {"mp_public_key": "TEST-pub", "mp_access_token": "TEST-segredo"},
                "fiscal": {"cnpj": "12345678000190", "state": "SP", "focus_token": "tok"},
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["payment"]["mp_public_key"], "TEST-pub")
        self.assertNotIn("mp_access_token", resposta.data["payment"])
        self.assertTrue(resposta.data["payment"]["mp_access_token_set"])
        self.assertFalse(resposta.data["payment"]["mp_webhook_secret_set"])
        self.assertTrue(resposta.data["fiscal"]["focus_token_set"])
        self.assertEqual(resposta.data["fiscal"]["cfop_internal"], "5102")  # padrão

    def test_token_fica_criptografado_no_banco(self):
        self.cliente_api(self.dono).patch(URL, {"payment": {"mp_access_token": "TEST-segredo"}}, format="json")

        with connection.cursor() as cursor:
            cursor.execute("SELECT mp_access_token FROM payments_paymentsettings")
            no_banco = cursor.fetchone()[0]
        self.assertTrue(no_banco.startswith("enc::"))
        self.assertNotIn("TEST-segredo", no_banco)
        self.assertEqual(PaymentSettings.objects.get().mp_access_token, "TEST-segredo")

    def test_campo_secreto_vazio_mantem_o_valor_atual(self):
        api = self.cliente_api(self.dono)
        api.patch(URL, {"payment": {"mp_access_token": "TEST-segredo"}}, format="json")
        api.patch(URL, {"payment": {"mp_public_key": "nova", "mp_access_token": ""}}, format="json")
        self.assertEqual(PaymentSettings.objects.get().mp_access_token, "TEST-segredo")

    def test_cliente_nao_acessa(self):
        self.assertEqual(self.cliente_api(self.cliente).get(URL).status_code, 403)
