"""Proteção do login (bloqueio temporário, limite por IP) e trilha de auditoria."""

from datetime import timedelta

from django.test import override_settings
from django.utils import timezone

from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import AuditLog

LOGIN = "/api/v1/auth/token/"


class BloqueioDeLoginTests(LojaTestCase):
    def entrar(self, senha, email="cliente@email.com"):
        return self.cliente_api().post(LOGIN, {"email": email, "password": senha})

    def test_mensagem_de_erro_e_generica(self):
        com_email_errado = self.entrar("qualquer", email="naoexiste@email.com")
        com_senha_errada = self.entrar("errada")
        self.assertEqual(com_email_errado.status_code, 401)
        # Mesma mensagem nos dois casos: não dá para descobrir quais e-mails existem
        self.assertEqual(com_email_errado.data["detail"], com_senha_errada.data["detail"])

    @override_settings(LOGIN_MAX_TENTATIVAS=3, LOGIN_BLOQUEIO_MINUTOS=15)
    def test_bloqueia_apos_tentativas_e_nem_a_senha_certa_entra(self):
        for _ in range(3):
            self.entrar("errada")

        resposta = self.entrar("senha-forte-123")

        self.assertEqual(resposta.status_code, 401)
        self.assertIn("Muitas tentativas", resposta.data["detail"])
        self.cliente.refresh_from_db()
        self.assertTrue(self.cliente.is_locked)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.CONTA_BLOQUEADA, user=self.cliente).exists())

    @override_settings(LOGIN_MAX_TENTATIVAS=3)
    def test_bloqueio_expira_e_login_certo_zera_o_contador(self):
        self.cliente.locked_until = timezone.now() - timedelta(minutes=1)  # bloqueio já vencido
        self.cliente.failed_login_attempts = 2
        self.cliente.save()

        resposta = self.entrar("senha-forte-123")

        self.assertEqual(resposta.status_code, 200)
        self.cliente.refresh_from_db()
        self.assertEqual((self.cliente.failed_login_attempts, self.cliente.locked_until), (0, None))

    @override_settings(LIMITES_DE_TAXA={"login": "3/min"})
    def test_limite_de_requisicoes_por_ip(self):
        for _ in range(3):
            self.entrar("errada", email="naoexiste@email.com")
        self.assertEqual(self.entrar("errada", email="naoexiste@email.com").status_code, 429)


class AuditoriaTests(LojaTestCase):
    def test_login_e_falha_ficam_registrados_com_ip(self):
        api = self.cliente_api()
        api.post(LOGIN, {"email": "cliente@email.com", "password": "errada"}, REMOTE_ADDR="203.0.113.7")
        api.post(LOGIN, {"email": "cliente@email.com", "password": "senha-forte-123"}, REMOTE_ADDR="203.0.113.7")

        acoes = list(AuditLog.objects.order_by("created_at").values_list("action", "user_email", "ip_address"))
        self.assertEqual(
            acoes,
            [
                (AuditLog.LOGIN_FALHOU, "cliente@email.com", "203.0.113.7"),
                (AuditLog.LOGIN, "cliente@email.com", "203.0.113.7"),
            ],
        )

    @override_settings(NUM_PROXIES=2)
    def test_ip_real_atras_do_cloudflare_e_nginx(self):
        # X-Forwarded-For chega como "cliente, cloudflare"; o nginx é o REMOTE_ADDR
        self.cliente_api().post(
            LOGIN,
            {"email": "cliente@email.com", "password": "senha-forte-123"},
            HTTP_X_FORWARDED_FOR="198.51.100.20, 172.70.1.1",
        )
        self.assertEqual(AuditLog.objects.get().ip_address, "198.51.100.20")

    def test_registro_nao_pode_ser_alterado_nem_apagado(self):
        registro = AuditLog.objects.create(action=AuditLog.LOGIN, user_email="x@x.com")
        registro.action = "outra"
        with self.assertRaises(ValueError):
            registro.save()
        with self.assertRaises(ValueError):
            registro.delete()

    def test_so_a_equipe_ve_a_auditoria(self):
        AuditLog.objects.create(action=AuditLog.LOGIN, user_email="x@x.com")
        self.assertEqual(self.cliente_api(self.cliente).get("/api/v1/auth/audit/").status_code, 403)
        resposta = self.cliente_api(self.dono).get("/api/v1/auth/audit/")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["results"][0]["action"], "login")

    def test_cadastro_fica_registrado(self):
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
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.CADASTRO, user_email="nova@email.com").exists())
