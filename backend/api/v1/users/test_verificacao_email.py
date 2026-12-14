"""Confirmação de e-mail por link assinado."""

import re

from django.core import mail

from apps.shared.core.testing import LojaTestCase
from apps.shared.users.verificacao_email import gerar_token

CONFIRMAR = "/api/v1/auth/verify-email/"


class ConfirmacaoDeEmailTests(LojaTestCase):
    def test_cadastro_envia_link_e_link_confirma(self):
        self.cliente_api().post(
            "/api/v1/auth/register/",
            {
                "email": "nova@email.com",
                "password": "uma-senha-boa-123",
                "name": "N",
                "surname": "C",
                "cpf": "39053344705",
                "accept_terms": True,
            },
        )
        self.assertEqual(len(mail.outbox), 1)
        token = re.search(r"token=(\S+)", mail.outbox[0].body).group(1)

        resposta = self.cliente_api().post(CONFIRMAR, {"token": token})

        self.assertEqual(resposta.status_code, 200)
        from django.contrib.auth import get_user_model

        self.assertIsNotNone(get_user_model().objects.get(email="nova@email.com").email_verified_at)

    def test_token_falso_ou_de_email_antigo_e_recusado(self):
        token = gerar_token(self.cliente)
        self.assertEqual(self.cliente_api().post(CONFIRMAR, {"token": token + "x"}).status_code, 400)

        self.cliente.email = "trocado@email.com"
        self.cliente.save()
        self.assertEqual(self.cliente_api().post(CONFIRMAR, {"token": token}).status_code, 400)

    def test_me_informa_e_reenvio_funciona(self):
        api = self.cliente_api(self.cliente)
        self.assertFalse(api.get("/api/v1/auth/me/").data["email_verified"])
        self.assertEqual(api.post("/api/v1/auth/verify-email/resend/").status_code, 200)
        self.assertEqual(mail.outbox[0].to, ["cliente@email.com"])
