import responses

from apps.modules.nfe.models import FiscalInformation, Invoice
from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.shared.core.testing_integracoes import FOCUS, IntegracoesTestCase


class NotaFiscalTests(IntegracoesTestCase):
    def setUp(self):
        super().setUp()
        self.pedido = Order.objects.get(pk=self.comprar(quantidade=2, servico=1)["id"])  # RJ, loja em SP
        self.equipe = self.cliente_api(self.dono)

    def emitir(self):
        return self.equipe.post(f"/api/v1/nfe/orders/{self.pedido.id}/emit/")

    def test_so_emite_para_pedido_pago(self):
        resposta = self.emitir()
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("pagos", resposta.data["detail"])

    def test_monta_a_nota_com_dados_do_pedido(self):
        pedidos.marcar_como_pago(self.pedido)
        self.mock.add(responses.POST, f"{FOCUS}/v2/nfe", json={"status": "processando_autorizacao"}, status=202)

        resposta = self.emitir()

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["status"], "processando_autorizacao")
        chamada = self.chamadas(f"{FOCUS}/v2/nfe")[0]
        self.assertIn(f"ref=pedido-{self.pedido.id}-1", chamada.request.url)
        nota = self.corpo(chamada)
        self.assertEqual(nota["cnpj_emitente"], "12345678000190")
        self.assertEqual(nota["cpf_destinatario"], "10000000002")
        self.assertEqual(nota["uf_destinatario"], "RJ")
        self.assertEqual(nota["local_destino"], 2)  # SP -> RJ: interestadual
        self.assertEqual(nota["valor_total"], "82.50")
        self.assertEqual(nota["valor_frete"], "22.50")
        item = nota["items"][0]
        self.assertEqual(item["cfop"], "6102")
        self.assertEqual(item["codigo_ncm"], "69120000")
        self.assertEqual(item["quantidade_comercial"], 2)
        self.assertEqual(item["valor_bruto"], "60.00")
        self.assertEqual(item["valor_frete"], "22.50")  # o frete é rateado entre os itens
        self.assertEqual(item["icms_situacao_tributaria"], "102")

    def test_produto_sem_ncm_impede_a_emissao(self):
        pedidos.marcar_como_pago(self.pedido)
        self.caneca.ncm = None
        self.caneca.save()

        resposta = self.emitir()

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("Caneca", resposta.data["detail"])
        self.assertEqual(len(self.chamadas(f"{FOCUS}/v2/nfe")), 0)

    def test_consulta_traz_danfe_xml_e_chave(self):
        pedidos.marcar_como_pago(self.pedido)
        self.mock.add(responses.POST, f"{FOCUS}/v2/nfe", json={"status": "processando_autorizacao"}, status=202)
        nota_id = self.emitir().data["id"]
        self.mock.add(
            responses.GET,
            f"{FOCUS}/v2/nfe/pedido-{self.pedido.id}-1",
            json={
                "status": "autorizado",
                "numero": "123",
                "serie": "1",
                "chave_nfe": "NFe35261212345678000190550010000001231000001234",
                "caminho_danfe": "/arquivos/danfe.pdf",
                "caminho_xml_nota_fiscal": "/arquivos/nota.xml",
                "protocolo": "135260000000001",
            },
        )

        resposta = self.equipe.post(f"/api/v1/nfe/invoices/{nota_id}/refresh/")

        self.assertEqual(resposta.data["status"], "autorizado")
        self.assertEqual(resposta.data["invoice_number"], "123")
        self.assertEqual(resposta.data["danfe_url"], f"{FOCUS}/arquivos/danfe.pdf")

    def test_rejeicao_da_sefaz_guarda_o_motivo_e_permite_reemitir(self):
        pedidos.marcar_como_pago(self.pedido)
        self.mock.add(responses.POST, f"{FOCUS}/v2/nfe", json={"status": "processando_autorizacao"}, status=202)
        nota_id = self.emitir().data["id"]
        self.mock.add(
            responses.GET,
            f"{FOCUS}/v2/nfe/pedido-{self.pedido.id}-1",
            json={"status": "erro_autorizacao", "mensagem_sefaz": "Rejeicao: NCM inexistente"},
        )
        self.assertEqual(
            self.equipe.post(f"/api/v1/nfe/invoices/{nota_id}/refresh/").data["rejection_reason"],
            "Rejeicao: NCM inexistente",
        )

        self.emitir()  # após corrigir, emite de novo com outra referência
        self.assertIn(f"ref=pedido-{self.pedido.id}-2", self.chamadas(f"{FOCUS}/v2/nfe", "POST")[1].request.url)

    def test_cancelamento_exige_justificativa(self):
        nota = Invoice.objects.create(order=self.pedido, focus_ref="pedido-x", amount=1, status="autorizado")
        curta = self.equipe.post(f"/api/v1/nfe/invoices/{nota.id}/cancel/", {"justification": "erro"})
        self.assertEqual(curta.status_code, 400)

        self.mock.add(responses.DELETE, f"{FOCUS}/v2/nfe/pedido-x", json={"status": "cancelado"})
        ok = self.equipe.post(
            f"/api/v1/nfe/invoices/{nota.id}/cancel/", {"justification": "Pedido cancelado a pedido do cliente"}
        )
        self.assertEqual(ok.data["status"], "cancelado")

    def test_sem_configuracao_fiscal_mostra_orientacao(self):
        pedidos.marcar_como_pago(self.pedido)
        FiscalInformation.objects.all().delete()
        self.assertIn("Configure", self.emitir().data["detail"])

    def test_cliente_nao_emite_nota(self):
        self.assertEqual(self.api.post(f"/api/v1/nfe/orders/{self.pedido.id}/emit/").status_code, 403)
