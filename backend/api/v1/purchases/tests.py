"""Fornecedores e compras: WhatsApp, etapas, entrada no estoque, conta a pagar e prazos."""

from datetime import timedelta
from decimal import Decimal
from urllib.parse import unquote

from django.utils import timezone

from apps.modules.catalog.models import Product
from apps.modules.finance.models import Lancamento
from apps.modules.inventory import services as estoque
from apps.modules.purchases.models import PurchaseOrder
from apps.modules.suppliers.models import Supplier
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/purchases/"


class ComprasTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.api_dono = self.cliente_api(self.dono)
        self.caneca = Product.objects.create(name="Caneca", sku="C", slug="caneca", price=30)
        self.variante = estoque.variacao_padrao(self.caneca)
        self.fornecedor = Supplier.objects.create(name="Cerâmica Sul", whatsapp="(41) 99999-0000")

    def solicitar(self, quantidade=10, custo="12.50"):
        resposta = self.api_dono.post(
            f"{URL}orders/",
            {
                "supplier": self.fornecedor.id,
                "items": [{"variant": self.variante.id, "quantity": quantidade, "unit_cost": custo}],
            },
            format="json",
        )
        self.assertEqual(resposta.status_code, 201, resposta.data)
        return resposta.data

    def avancar(self, compra_id, status, **extra):
        return self.api_dono.post(f"{URL}orders/{compra_id}/advance/", {"status": status, **extra}, format="json")

    def test_solicitacao_gera_link_do_whatsapp_com_a_mensagem(self):
        compra = self.solicitar()
        self.assertEqual(compra["status_display"], "Aguardando confirmação")
        url = compra["whatsapp_url"]
        self.assertTrue(url.startswith("https://wa.me/5541999990000?text="))
        self.assertIn("10x Caneca", unquote(url))

    def test_fluxo_completo_entra_no_estoque_e_vira_conta_a_pagar(self):
        compra = self.solicitar(quantidade=10)
        for etapa in ("confirmed", "shipped", "delivered"):
            self.assertEqual(self.avancar(compra["id"], etapa).status_code, 200)
        item_id = compra["items"][0]["id"]

        final = self.avancar(compra["id"], "finished", received={str(item_id): 8})  # chegaram 8 de 10

        self.assertEqual(final.status_code, 200, final.data)
        self.assertEqual(estoque.obter_estoque(self.variante).quantity, 8)
        conta = Lancamento.objects.get(source=f"compra:{compra['id']}")
        self.assertEqual((conta.kind, conta.amount, conta.paid_at), ("expense", Decimal("100.00"), None))

    def test_nao_pula_etapas_e_finalizada_nao_cancela(self):
        compra = self.solicitar()
        self.assertEqual(self.avancar(compra["id"], "delivered").status_code, 400)
        for etapa in ("confirmed", "shipped", "delivered", "finished"):
            self.avancar(compra["id"], etapa)
        self.assertEqual(self.avancar(compra["id"], "canceled").status_code, 400)

    def test_prazo_medio_e_historico_do_fornecedor(self):
        compra = PurchaseOrder.objects.create(supplier=self.fornecedor, status="finished")
        agora = timezone.now()
        PurchaseOrder.objects.filter(pk=compra.pk).update(
            requested_at=agora - timedelta(days=6),
            shipped_at=agora - timedelta(days=4),
            delivered_at=agora - timedelta(days=1),
            finished_at=agora,
        )
        dados = self.api_dono.get(f"{URL}suppliers/{self.fornecedor.id}/").data
        self.assertEqual((dados["prazo_medio_solicitacao_dias"], dados["prazo_medio_entrega_dias"]), (6.0, 3.0))
        self.assertEqual(len(dados["historico"]), 1)

    def test_alerta_de_pendente_e_sugestao_de_compra(self):
        compra = self.solicitar()
        PurchaseOrder.objects.filter(pk=compra["id"]).update(requested_at=timezone.now() - timedelta(hours=30))
        self.assertEqual([c["id"] for c in self.api_dono.get(f"{URL}alerts/").data], [compra["id"]])

        self.api_dono.post(
            f"{URL}suppliers/{self.fornecedor.id}/products/",
            {"product": self.caneca.id, "unit_cost": "12.50", "is_primary": True},
        )
        estoque.obter_estoque(self.variante).__class__.objects.filter(product_variant=self.variante).update(
            minimum_quantity=5
        )
        sugestao = self.api_dono.get(f"{URL}suggestions/").data[0]
        self.assertEqual(sugestao["fornecedores"][0]["nome"], "Cerâmica Sul")

    def test_so_com_o_modulo_compras(self):
        self.assertEqual(self.cliente_api(self.cliente).get(f"{URL}suppliers/").status_code, 403)
