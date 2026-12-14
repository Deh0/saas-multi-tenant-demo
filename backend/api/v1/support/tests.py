"""Suporte: protocolo, conversa, isolamento entre lojas e aviso da resposta da plataforma."""

from django.db import connection
from django_tenants.utils import get_public_schema_name, schema_context

from apps.modules.notifications.models import Notificacao
from apps.shared.core.testing import LojaTestCase
from apps.shared.support.models import Chamado, MensagemChamado
from apps.shared.support.services import avisar_loja_da_resposta

URL = "/api/v1/support/"


class SuporteTests(LojaTestCase):
    def abrir(self):
        resposta = self.cliente_api(self.dono).post(
            URL, {"subject": "Erro no frete", "category": "problema", "text": "A cotação não aparece."}
        )
        self.assertEqual(resposta.status_code, 201, resposta.data)
        return resposta.data

    def test_protocolo_e_conversa(self):
        chamado = self.abrir()
        self.assertRegex(chamado["protocol"], r"^BT-\d{4}-\d{6}$")
        api = self.cliente_api(self.dono)
        api.post(f"{URL}{chamado['id']}/reply/", {"text": "Mais um detalhe."})
        detalhe = api.get(f"{URL}{chamado['id']}/").data
        self.assertEqual([m["author_kind"] for m in detalhe["mensagens"]], ["store", "store"])
        self.assertEqual(len(api.get(URL, {"search": chamado["protocol"]}).data["results"]), 1)

    def test_outra_loja_nao_ve_o_chamado(self):
        chamado = self.abrir()
        outra = self.criar_outra_loja("outra.test.com")
        with schema_context(outra.schema_name):
            from django.contrib.auth import get_user_model

            from apps.shared.users.models import UserMaster

            dono_b = get_user_model().objects.create_user(
                email="b@b.com", password="x" * 12, cpf="39053344705", name="B", surname="B"
            )
            UserMaster.objects.create(user=dono_b, is_primary=True)
        api_b = self.cliente_api(dono_b, host="outra.test.com")
        self.assertEqual(api_b.get(URL).data["results"], [])
        self.assertEqual(api_b.get(f"{URL}{chamado['id']}/").status_code, 404)
        self.assertEqual(api_b.post(f"{URL}{chamado['id']}/reply/", {"text": "x"}).status_code, 404)
        connection.set_tenant(self.tenant)

    def test_resposta_da_plataforma_avisa_a_loja(self):
        chamado = Chamado.objects.get(pk=self.abrir()["id"])
        with schema_context(get_public_schema_name()):
            MensagemChamado.objects.create(
                chamado=chamado, author_kind="platform", author_name="Suporte", text="Resolvido!"
            )
            avisar_loja_da_resposta(chamado)
        connection.set_tenant(self.tenant)
        self.assertTrue(Notificacao.objects.filter(recipient=self.dono, title__contains=chamado.protocol).exists())

    def test_so_a_equipe(self):
        self.assertEqual(self.cliente_api(self.cliente).get(URL).status_code, 403)


class OrcamentoTests(LojaTestCase):
    def test_orcamento_aceito_vira_conta_a_pagar_na_loja(self):
        from decimal import Decimal

        from apps.modules.finance.models import Lancamento

        api = self.cliente_api(self.dono)
        chamado = api.post(
            URL, {"subject": "Integração com o iFood", "category": "orcamento", "text": "Quanto custa?"}
        ).data
        self.assertEqual(chamado["quote_status"], "requested")
        self.assertEqual(api.post(f"{URL}{chamado['id']}/quote/", {"accept": True}).status_code, 400)  # ainda sem valor

        with schema_context(get_public_schema_name()):  # a plataforma orça (no admin, schema público)
            Chamado.objects.filter(pk=chamado["id"]).update(
                quote_amount=Decimal("1500"), quote_days=20, quote_status="quoted"
            )
        connection.set_tenant(self.tenant)

        resposta = api.post(f"{URL}{chamado['id']}/quote/", {"accept": True})

        self.assertEqual(resposta.data["quote_status"], "accepted")
        conta = Lancamento.objects.get(source__startswith="orcamento:")
        self.assertEqual((conta.amount, conta.paid_at), (Decimal("1500.00"), None))

    def test_so_o_dono_aprova(self):
        from django.contrib.auth import get_user_model

        from apps.shared.users.models import Employee

        func = get_user_model().objects.create_user(
            email="f@l.com", password="x" * 12, cpf="39053344705", name="F", surname="L"
        )
        Employee.objects.create(user=func)
        chamado = self.cliente_api(self.dono).post(URL, {"subject": "X", "category": "orcamento", "text": "Y"}).data
        self.assertEqual(self.cliente_api(func).post(f"{URL}{chamado['id']}/quote/", {"accept": True}).status_code, 403)
