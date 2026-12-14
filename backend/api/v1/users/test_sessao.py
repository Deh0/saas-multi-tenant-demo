"""Sessão segura com JWT: renovação com rotação, logout no servidor e isolamento por loja."""

from datetime import timedelta

from django.utils import timezone

from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import AuditLog
from apps.shared.users.tenant_jwt_views import revogar_sessoes

LOGIN = "/api/v1/auth/token/"
REFRESH = "/api/v1/auth/token/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"


class SessaoTests(LojaTestCase):
    def entrar(self):
        resposta = self.cliente_api().post(LOGIN, {"email": "cliente@email.com", "password": "senha-forte-123"})
        self.assertEqual(resposta.status_code, 200)
        return resposta.data

    def test_renovacao_gera_refresh_novo_e_revoga_o_antigo(self):
        tokens = self.entrar()
        api = self.cliente_api()

        primeira = api.post(REFRESH, {"refresh": tokens["refresh"]})
        self.assertEqual(primeira.status_code, 200)
        self.assertIn("refresh", primeira.data)
        self.assertNotEqual(primeira.data["refresh"], tokens["refresh"])

        # Reusar o refresh antigo (ex.: roubado) não funciona mais
        self.assertEqual(api.post(REFRESH, {"refresh": tokens["refresh"]}).status_code, 401)
        # O novo continua valendo
        self.assertEqual(api.post(REFRESH, {"refresh": primeira.data["refresh"]}).status_code, 200)

    def test_logout_revoga_o_refresh_e_fica_auditado(self):
        tokens = self.entrar()
        api = self.cliente_api()

        self.assertEqual(api.post(LOGOUT, {"refresh": tokens["refresh"]}).status_code, 204)

        self.assertEqual(api.post(REFRESH, {"refresh": tokens["refresh"]}).status_code, 401)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.LOGOUT, user=self.cliente).exists())

    def test_logout_sem_token_ou_com_token_invalido(self):
        api = self.cliente_api()
        self.assertEqual(api.post(LOGOUT, {}).status_code, 400)
        self.assertEqual(api.post(LOGOUT, {"refresh": "lixo"}).status_code, 401)

    def test_usuario_bloqueado_ou_inativo_nao_renova(self):
        tokens = self.entrar()
        self.cliente.locked_until = timezone.now() + timedelta(minutes=10)
        self.cliente.save()
        self.assertEqual(self.cliente_api().post(REFRESH, {"refresh": tokens["refresh"]}).status_code, 401)

        self.cliente.locked_until = None
        self.cliente.is_active = False
        self.cliente.save()
        self.assertEqual(self.cliente_api().post(REFRESH, {"refresh": tokens["refresh"]}).status_code, 401)

    def test_refresh_de_uma_loja_nao_vale_em_outra(self):
        tokens = self.entrar()
        self.criar_outra_loja("outra.test.com")

        resposta = self.cliente_api(host="outra.test.com").post(REFRESH, {"refresh": tokens["refresh"]})

        self.assertEqual(resposta.status_code, 401)

    def test_revogar_sessoes_derruba_todos_os_refresh(self):
        a, b = self.entrar(), self.entrar()
        revogar_sessoes(self.cliente)
        api = self.cliente_api()
        self.assertEqual(api.post(REFRESH, {"refresh": a["refresh"]}).status_code, 401)
        self.assertEqual(api.post(REFRESH, {"refresh": b["refresh"]}).status_code, 401)
