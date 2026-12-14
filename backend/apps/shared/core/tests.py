from apps.shared.core.testing import LojaTestCase


class SaudeTests(LojaTestCase):
    def test_health_responde_ok_sem_login(self):
        resposta = self.cliente_api().get("/api/v1/health/")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"status": "ok"})
