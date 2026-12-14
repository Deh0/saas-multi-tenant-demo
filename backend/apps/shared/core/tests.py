from apps.shared.core.testing import LojaTestCase


class SaudeTests(LojaTestCase):
    def test_health_responde_ok_sem_login(self):
        resposta = self.cliente_api().get("/api/v1/health/")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"status": "ok"})


class EmailEmSegundoPlanoTests(LojaTestCase):
    def test_envia_numa_thread_sem_travar(self):
        import threading

        from django.core import mail
        from django.test import override_settings

        from apps.shared.core.emails import enviar_email

        antes = set(threading.enumerate())
        with override_settings(EMAIL_EM_SEGUNDO_PLANO=True):
            self.assertTrue(enviar_email("a@b.com", "Assunto", "Texto"))
        for thread in set(threading.enumerate()) - antes:
            thread.join(timeout=5)
        self.assertEqual(mail.outbox[0].subject, "Assunto")
        self.assertIn("<", mail.outbox[0].from_email)  # "Nome da loja <remetente>"

