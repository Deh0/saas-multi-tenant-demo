from apps.modules.catalog.models import Product
from apps.modules.inventory.models import StockMovement
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/inventory/stocks/"


class EstoqueAPITests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.produto = Product.objects.create(tenant=self.tenant, name="Caneca", sku="CAN-1", slug="caneca", price="10")
        self.equipe = self.cliente_api(self.dono)

    def mover(self, tipo, quantidade, **extra):
        dados = {"product": self.produto.id, "movement_type": tipo, "quantity": quantidade, **extra}
        return self.equipe.post(f"{URL}move/", dados)

    def test_entrada_saida_e_ajuste(self):
        self.assertEqual(self.mover("entry", 10).data["quantity"], 10)
        self.assertEqual(self.mover("exit", 4).data["quantity"], 6)
        self.assertEqual(self.mover("adjustment", 8).data["quantity"], 8)

        movimentos = StockMovement.objects.order_by("id")
        self.assertEqual([m.movement_type for m in movimentos], ["entry", "exit", "adjustment"])
        self.assertEqual(movimentos.last().quantity, 2)  # ajuste registra a diferença (6 -> 8)
        self.assertEqual(movimentos.first().user, self.dono)

    def test_saida_maior_que_o_disponivel_e_recusada(self):
        self.mover("entry", 2)
        resposta = self.mover("exit", 5)
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("insuficiente", resposta.data["detail"])

    def test_reserva_nao_pode_ser_feita_manualmente(self):
        self.assertEqual(self.mover("reservation", 1).status_code, 400)

    def test_lista_estoque_e_historico(self):
        self.mover("entry", 3, reason="Compra do fornecedor")
        lista = self.equipe.get(URL)
        self.assertEqual(lista.data["results"][0]["available"], 3)

        historico = self.equipe.get(f"{URL}{lista.data['results'][0]['id']}/movements/")
        self.assertEqual(historico.data[0]["reason"], "Compra do fornecedor")

    def test_cliente_nao_acessa_estoque(self):
        self.assertEqual(self.cliente_api(self.cliente).get(URL).status_code, 403)
        self.assertIn(self.cliente_api().get(URL).status_code, (401, 403))
