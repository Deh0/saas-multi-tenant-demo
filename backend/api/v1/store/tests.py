from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/store/"


class IdentidadeDaLojaTests(LojaTestCase):
    def test_qualquer_visitante_ve_nome_e_contatos(self):
        resposta = self.cliente_api().get(URL)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["name"], self.tenant.trade_name or self.tenant.corporate_name)
        self.assertIn("cnpj", resposta.data)

    def test_so_a_equipe_altera_e_cnpj_nao_muda(self):
        self.assertEqual(self.cliente_api(self.cliente).patch(URL, {"trade_name": "Hack"}).status_code, 403)

        resposta = self.cliente_api(self.dono).patch(URL, {"trade_name": "Ateliê Bela", "cnpj": "00000000000000"})

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["name"], "Ateliê Bela")
        self.tenant.refresh_from_db()
        self.assertNotEqual(self.tenant.cnpj, "00000000000000")

    def test_cada_loja_ve_os_proprios_dados(self):
        self.criar_outra_loja("outra.test.com")
        resposta = self.cliente_api(host="outra.test.com").get(URL)
        self.assertEqual(resposta.data["corporate_name"], "Outra Loja")
