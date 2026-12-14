"""Verificação em duas etapas (TOTP) na API e no /admin/."""

import time

from django.test import Client, override_settings

from apps.shared.core.testing import LojaTestCase
from apps.shared.users import totp
from apps.shared.users.models import AuditLog

LOGIN = "/api/v1/auth/token/"


class DoisFatoresTests(LojaTestCase):
    def ativar(self, user):
        api = self.cliente_api(user)
        dados = api.post("/api/v1/auth/2fa/setup/").data
        self.assertIn("otpauth://totp/", dados["otpauth_url"])
        resposta = api.post(
            "/api/v1/auth/2fa/enable/", {"password": "senha-forte-123", "code": totp.codigo_atual(dados["secret"])}
        )
        self.assertEqual(resposta.status_code, 200, resposta.data)
        user.refresh_from_db()
        return dados["secret"]

    def codigo_seguinte(self, segredo):
        # O mesmo código não vale duas vezes: usamos o do próximo intervalo (tolerância de relógio)
        return totp.codigo_atual(segredo, time.time() + totp.INTERVALO)

    def entrar(self, **extra):
        return self.cliente_api().post(LOGIN, {"email": "dono@lojateste.com", "password": "senha-forte-123", **extra})

    def test_ativar_exige_codigo_valido_e_fica_auditado(self):
        api = self.cliente_api(self.dono)
        api.post("/api/v1/auth/2fa/setup/")
        segredo = api.post("/api/v1/auth/2fa/setup/").data["secret"]
        self.assertEqual(api.post("/api/v1/auth/2fa/enable/", {"code": "000000"}).status_code, 400)
        # Código certo, mas sem a senha (ex.: sessão roubada): recusado
        sem_senha = api.post("/api/v1/auth/2fa/enable/", {"code": totp.codigo_atual(segredo)})
        self.assertEqual(sem_senha.status_code, 400)
        self.assertIn("password", sem_senha.data)
        self.ativar(self.dono)
        self.assertTrue(api.get("/api/v1/auth/me/").data["two_factor_enabled"])
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.DOIS_FATORES_ATIVADO).exists())

    def test_login_pede_o_codigo_depois_da_senha(self):
        segredo = self.ativar(self.dono)

        sem_codigo = self.entrar()
        self.assertEqual(sem_codigo.status_code, 401)
        self.assertEqual(sem_codigo.data["code"], "otp_required")
        self.assertNotIn("access", sem_codigo.data)

        com_codigo = self.entrar(otp=self.codigo_seguinte(segredo))
        self.assertEqual(com_codigo.status_code, 200)
        self.assertIn("access", com_codigo.data)

    def test_codigo_nao_pode_ser_reusado(self):
        segredo = self.ativar(self.dono)
        codigo = self.codigo_seguinte(segredo)
        self.assertEqual(self.entrar(otp=codigo).status_code, 200)
        self.assertEqual(self.entrar(otp=codigo).status_code, 401)

    @override_settings(LOGIN_MAX_TENTATIVAS=3)
    def test_codigo_errado_conta_para_o_bloqueio(self):
        self.ativar(self.dono)
        for _ in range(3):
            self.entrar(otp="123456")
        self.dono.refresh_from_db()
        self.assertTrue(self.dono.is_locked)

    def test_desativar_exige_senha_e_codigo(self):
        segredo = self.ativar(self.dono)
        api = self.cliente_api(self.dono)
        codigo = self.codigo_seguinte(segredo)
        self.assertEqual(api.post("/api/v1/auth/2fa/disable/", {"password": "errada", "code": codigo}).status_code, 400)
        resposta = api.post("/api/v1/auth/2fa/disable/", {"password": "senha-forte-123", "code": codigo})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.entrar().status_code, 200)  # volta a entrar só com a senha

    def test_admin_tambem_exige_o_codigo(self):
        self.dono.is_staff = True
        self.dono.save()
        segredo = self.ativar(self.dono)
        navegador = Client(HTTP_HOST=self.get_test_tenant_domain())
        dados = {"username": "dono@lojateste.com", "password": "senha-forte-123"}

        sem_codigo = navegador.post("/admin/login/?next=/admin/", dados)
        self.assertContains(sem_codigo, "app autenticador")

        com_codigo = navegador.post("/admin/login/?next=/admin/", {**dados, "otp": self.codigo_seguinte(segredo)})
        self.assertEqual(com_codigo.status_code, 302)

    def test_comando_de_suporte_desativa(self):
        from io import StringIO

        from django.core.management import call_command

        self.ativar(self.dono)
        call_command("desativar_2fa", loja=self.tenant.schema_name, email="DONO@lojateste.com", stdout=StringIO())

        self.dono.refresh_from_db()
        self.assertFalse(totp.ativo(self.dono))
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.DOIS_FATORES_DESATIVADO, user=self.dono).exists())
