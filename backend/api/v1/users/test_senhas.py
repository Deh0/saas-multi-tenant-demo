"""Recuperação de senha por e-mail e troca de senha (RF004 / RF005)."""

import re

from django.core import mail

from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import AuditLog

LOGIN = "/api/v1/auth/token/"
REFRESH = "/api/v1/auth/token/refresh/"
PEDIR = "/api/v1/auth/password-reset/"
CONFIRMAR = "/api/v1/auth/password-reset/confirm/"
TROCAR = "/api/v1/auth/password-change/"
NOVA = "Outra-senha-forte-456"


class RecuperacaoDeSenhaTests(LojaTestCase):
    def pedir(self, email="cliente@email.com", **extra):
        return self.cliente_api().post(PEDIR, {"email": email}, **extra)

    def link_do_email(self):
        self.assertEqual(len(mail.outbox), 1)
        uid, token = re.search(r"uid=([\w-]+)&token=([\w-]+)", mail.outbox[0].body).groups()
        return uid, token

    def test_resposta_e_igual_para_email_existente_e_inexistente(self):
        existe = self.pedir()
        nao_existe = self.pedir("ninguem@email.com")
        self.assertEqual(existe.status_code, 200)
        self.assertEqual(existe.data, nao_existe.data)
        self.assertEqual(len(mail.outbox), 1)  # só a conta real recebe e-mail

    def test_link_usa_o_dominio_da_loja_e_nao_o_host_da_requisicao(self):
        # Ataque clássico: forjar o Host para o link apontar para o site do atacante
        self.pedir(HTTP_X_FORWARDED_HOST="atacante.com")
        corpo = mail.outbox[0].body
        self.assertIn(self.get_test_tenant_domain(), corpo)
        self.assertNotIn("atacante", corpo)

    def test_fluxo_completo_troca_a_senha_e_o_link_nao_pode_ser_reusado(self):
        antigo = self.cliente_api().post(LOGIN, {"email": "cliente@email.com", "password": "senha-forte-123"}).data
        self.pedir()
        uid, token = self.link_do_email()
        api = self.cliente_api()

        resposta = api.post(CONFIRMAR, {"uid": uid, "token": token, "new_password": NOVA})

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(api.post(LOGIN, {"email": "cliente@email.com", "password": NOVA}).status_code, 200)
        # Link de uso único e sessões antigas encerradas
        self.assertEqual(api.post(CONFIRMAR, {"uid": uid, "token": token, "new_password": NOVA}).status_code, 400)
        self.assertEqual(api.post(REFRESH, {"refresh": antigo["refresh"]}).status_code, 401)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.SENHA_REDEFINIDA, user=self.cliente).exists())

    def test_senha_fraca_e_token_invalido_sao_recusados(self):
        self.pedir()
        uid, token = self.link_do_email()
        api = self.cliente_api()
        self.assertEqual(api.post(CONFIRMAR, {"uid": uid, "token": token, "new_password": "123"}).status_code, 400)
        self.assertEqual(api.post(CONFIRMAR, {"uid": uid, "token": "x-y", "new_password": NOVA}).status_code, 400)
        self.assertEqual(api.post(CONFIRMAR, {"uid": "lixo", "token": token, "new_password": NOVA}).status_code, 400)

    def test_redefinir_desbloqueia_a_conta(self):
        from datetime import timedelta

        from django.utils import timezone

        self.cliente.locked_until = timezone.now() + timedelta(minutes=10)
        self.cliente.save()
        self.pedir()
        uid, token = self.link_do_email()
        self.cliente_api().post(CONFIRMAR, {"uid": uid, "token": token, "new_password": NOVA})
        self.cliente.refresh_from_db()
        self.assertFalse(self.cliente.is_locked)


class TrocaDeSenhaTests(LojaTestCase):
    def test_exige_senha_atual(self):
        api = self.cliente_api(self.cliente)
        errada = api.post(TROCAR, {"current_password": "errada", "new_password": NOVA})
        self.assertEqual(errada.status_code, 400)

        certa = api.post(TROCAR, {"current_password": "senha-forte-123", "new_password": NOVA})

        self.assertEqual(certa.status_code, 200)
        self.cliente.refresh_from_db()
        self.assertTrue(self.cliente.check_password(NOVA))
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.SENHA_ALTERADA).exists())
        self.assertEqual(len(mail.outbox), 1)  # aviso de "sua senha foi alterada"

    def test_precisa_estar_logado(self):
        resposta = self.cliente_api().post(TROCAR, {"current_password": "x", "new_password": NOVA})
        self.assertEqual(resposta.status_code, 401)
