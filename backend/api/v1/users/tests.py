from django.contrib.auth import get_user_model

from apps.shared.core.testing import LojaTestCase


class AutenticacaoTests(LojaTestCase):
    def test_cadastro_login_e_me(self):
        api = self.cliente_api()
        cadastro = api.post(
            "/api/v1/auth/register/",
            {
                "email": "nova@email.com",
                "password": "uma-senha-boa-123",
                "name": "Nova",
                "surname": "Cliente",
                "cpf": "123.456.789-09",  # com máscara: o model guarda só os dígitos
                "accept_terms": True,
            },
        )
        self.assertEqual(cadastro.status_code, 201, cadastro.data)
        self.assertNotIn("password", cadastro.data)

        token = api.post("/api/v1/auth/token/", {"email": "nova@email.com", "password": "uma-senha-boa-123"})
        self.assertEqual(token.status_code, 200)

        api.credentials(HTTP_X_ACCESS_TOKEN=f"Bearer {token.data['access']}")
        me = api.get("/api/v1/auth/me/")
        self.assertEqual(me.data["email"], "nova@email.com")
        self.assertFalse(me.data["is_tenant_staff"])

    def test_cadastro_fechado_bloqueia_novas_contas(self):
        with self.settings(CADASTRO_ABERTO=False):
            resposta = self.cliente_api().post(
                "/api/v1/auth/register/",
                {"email": "x@email.com", "password": "uma-senha-boa-123", "name": "X", "surname": "Y", "cpf": "777"},
            )
        self.assertEqual(resposta.status_code, 403)
        self.assertFalse(get_user_model().objects.filter(email="x@email.com").exists())

    def test_senha_fraca_e_recusada(self):
        resposta = self.cliente_api().post(
            "/api/v1/auth/register/",
            {"email": "x@email.com", "password": "123", "name": "X", "surname": "Y", "cpf": "999"},
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("password", resposta.data)

    def test_cpf_invalido_e_recusado(self):
        resposta = self.cliente_api().post(
            "/api/v1/auth/register/",
            {
                "email": "x@email.com",
                "password": "uma-senha-boa-123",
                "name": "X",
                "surname": "Y",
                "cpf": "111.111.111-11",
            },
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("cpf", resposta.data)

    def test_cpf_repetido_com_mascara_e_recusado(self):
        # O dono da loja de teste tem o CPF 52998224725 (gravado sem máscara).
        resposta = self.cliente_api().post(
            "/api/v1/auth/register/",
            {
                "email": "x@email.com",
                "password": "uma-senha-boa-123",
                "name": "X",
                "surname": "Y",
                "cpf": "529.982.247-25",
            },
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("cpf", resposta.data)

    def test_me_indica_equipe_da_loja(self):
        self.assertTrue(self.cliente_api(self.dono).get("/api/v1/auth/me/").data["is_tenant_staff"])

    def test_listagem_de_usuarios_so_para_admin(self):
        self.assertEqual(self.cliente_api(self.dono).get("/api/v1/users/").status_code, 403)
