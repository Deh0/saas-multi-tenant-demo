"""Campanhas: desconto automático na vitrine, no carrinho e no balcão; período; desempenho."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.modules.campaigns.models import Campanha
from apps.modules.catalog.models import Collection, Product
from apps.modules.inventory import services as estoque
from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/campaigns/"


class CampanhasTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.verao = Collection.objects.create(name="Verão")
        self.caneca = Product.objects.create(name="Caneca", sku="C", slug="caneca", price=100, collection=self.verao)
        self.prato = Product.objects.create(name="Prato", sku="P", slug="prato", price=50)
        for p in (self.caneca, self.prato):
            estoque.movimentar(estoque.variacao_padrao(p), "entry", 10)
        self.api_dono = self.cliente_api(self.dono)

    def campanha(self, **extra):
        dados = {
            "name": "Black Friday",
            "discount_type": "percentage",
            "discount_value": "20",
            "start_at": (timezone.now() - timedelta(hours=1)).isoformat(),
            "end_at": (timezone.now() + timedelta(days=3)).isoformat(),
            "collections": [self.verao.id],
            **extra,
        }
        resposta = self.api_dono.post(URL, dados, format="json")
        self.assertEqual(resposta.status_code, 201, resposta.data)
        return resposta.data

    def variante(self, produto):
        return self.cliente_api().get(f"/api/v1/catalog/products/{produto.slug}/").data["variants"][0]

    def test_desconto_na_vitrine_so_para_a_colecao(self):
        self.campanha()
        caneca = self.variante(self.caneca)
        self.assertEqual(
            (caneca["final_price"], caneca["base_price"], caneca["campaign_name"]), ("80.00", "100.00", "Black Friday")
        )
        self.assertEqual(self.variante(self.prato)["final_price"], "50.00")

    def test_maior_desconto_vence_e_fora_do_periodo_nao_vale(self):
        self.campanha(products=[self.caneca.id], collections=[], discount_type="fixed", discount_value="30")
        self.campanha(discount_value="10")
        self.assertEqual(self.variante(self.caneca)["final_price"], "70.00")  # R$ 30 > 10%
        Campanha.objects.all().update(end_at=timezone.now() - timedelta(minutes=1))
        from apps.modules.campaigns.services import limpar_cache

        limpar_cache()
        self.assertEqual(self.variante(self.caneca)["final_price"], "100.00")

    def test_checkout_usa_o_preco_da_campanha_e_registra_o_desempenho(self):
        dados = self.campanha()
        cliente = self.cliente_api(self.cliente)
        cliente.post("/api/v1/orders/cart/items/", {"product": self.caneca.id, "quantity": 2})
        pedido = cliente.post("/api/v1/orders/cart/checkout/", {}, format="json").data
        self.assertEqual(pedido["total_price"], "160.00")
        pedidos.marcar_como_pago(Order.objects.get(pk=pedido["id"]))

        desempenho = self.api_dono.get(f"{URL}{dados['id']}/").data["desempenho"]

        self.assertEqual((desempenho["pedidos"], desempenho["receita"], desempenho["unidades"]), (1, "160.00", 2))

    def test_balcao_tambem_usa_a_campanha(self):
        self.campanha()
        variante = estoque.variacao_padrao(self.caneca)
        resposta = self.api_dono.post(
            "/api/v1/orders/pos/",
            {"items": [{"variant": variante.id, "quantity": 1}], "payment_method": "pix"},
            format="json",
        )
        self.assertEqual(resposta.data["total_price"], "80.00")

    def test_validacoes_e_permissao(self):
        resposta = self.api_dono.post(
            URL, {"name": "X", "discount_value": "100", "end_at": timezone.now().isoformat()}, format="json"
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(self.cliente_api(self.cliente).post(URL, {"name": "X"}).status_code, 403)
        self.assertEqual(Decimal(self.variante(self.prato)["final_price"]), Decimal("50.00"))
