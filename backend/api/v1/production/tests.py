"""Produção: etapas, estoque (peça entra, matéria-prima sai), atrasos e permissões."""

from datetime import timedelta

from django.utils import timezone

from apps.modules.catalog.models import Product
from apps.modules.inventory import services as estoque
from apps.modules.production.models import OrdemDeProducao
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/production/"


class ProducaoTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.api_dono = self.cliente_api(self.dono)
        self.caneca = estoque.variacao_padrao(Product.objects.create(name="Caneca", sku="C", slug="caneca", price=30))
        self.argila = estoque.variacao_padrao(
            Product.objects.create(name="Argila (kg)", sku="A", slug="argila", price=5)
        )
        estoque.movimentar(self.argila, "entry", 10)

    def criar(self, **extra):
        dados = {
            "variant": self.caneca.id,
            "quantity": 4,
            "stages": [{"name": "Modelagem", "responsible": self.dono.id}, {"name": "Queima"}],
            "materials": [{"variant": self.argila.id, "quantity_per_unit": 2}],
            **extra,
        }
        resposta = self.api_dono.post(f"{URL}orders/", dados, format="json")
        self.assertEqual(resposta.status_code, 201, resposta.data)
        return resposta.data

    def test_prazo_sugerido_pelo_tempo_de_producao(self):
        self.api_dono.put(f"{URL}times/", {"product": self.caneca.product_id, "days": 3})
        ordem = self.criar()
        esperado = (timezone.localdate() + timedelta(days=3)).isoformat()
        self.assertEqual((ordem["due_date"], ordem["status_display"]), (esperado, "Aguardando início"))

    def test_etapas_em_ordem_e_conclusao_movimenta_o_estoque(self):
        ordem = self.criar()
        etapas = ordem["etapas"]
        self.assertEqual(self.api_dono.post(f"{URL}stages/{etapas[0]['id']}/done/").status_code, 400)  # não iniciada
        self.api_dono.post(f"{URL}orders/{ordem['id']}/start/")
        self.assertEqual(self.api_dono.get(f"{URL}orders/{ordem['id']}/").data["status_display"], "Em etapa: Modelagem")
        self.assertEqual(self.api_dono.post(f"{URL}stages/{etapas[1]['id']}/done/").status_code, 400)  # fora de ordem
        self.api_dono.post(f"{URL}stages/{etapas[0]['id']}/done/")
        self.assertEqual(
            self.api_dono.post(f"{URL}orders/{ordem['id']}/finish/", {"produced_quantity": 3}).status_code, 400
        )
        self.api_dono.post(f"{URL}stages/{etapas[1]['id']}/done/")

        final = self.api_dono.post(f"{URL}orders/{ordem['id']}/finish/", {"produced_quantity": 3})

        self.assertEqual(final.status_code, 200, final.data)
        self.assertEqual((final.data["status"], final.data["finished_by_name"]), ("done", "Dona Loja"))
        self.assertEqual(estoque.obter_estoque(self.caneca).quantity, 3)  # entrou o que foi produzido
        self.assertEqual(estoque.obter_estoque(self.argila).quantity, 4)  # saíram 3 x 2 kg

    def test_sem_materia_prima_nada_muda(self):
        ordem = self.criar(quantity=10, stages=[])
        resposta = self.api_dono.post(
            f"{URL}orders/{ordem['id']}/finish/", {"produced_quantity": 10}
        )  # precisa de 20 kg
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(estoque.obter_estoque(self.caneca).quantity, 0)
        self.assertEqual(OrdemDeProducao.objects.get().status, "waiting")

    def test_atrasada_aparece_nos_indicadores_e_no_resumo(self):
        ordem = self.criar(stages=[])
        OrdemDeProducao.objects.filter(pk=ordem["id"]).update(due_date=timezone.localdate() - timedelta(days=2))
        dados = self.api_dono.get(f"{URL}orders/{ordem['id']}/").data
        self.assertEqual((dados["status_display"], dados["dias_de_atraso"]), ("Atrasado", 2))
        self.assertEqual(self.api_dono.get(f"{URL}indicators/").data["atrasadas"], 1)
        self.assertEqual(self.api_dono.get("/api/v1/orders/summary/").data["producao_atrasada"][0]["dias"], 2)

    def test_responsavel_precisa_ser_da_equipe_e_modulo(self):
        resposta = self.api_dono.post(
            f"{URL}orders/", {"variant": self.caneca.id, "quantity": 1, "responsible": self.cliente.id}, format="json"
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(self.cliente_api(self.cliente).get(f"{URL}orders/").status_code, 403)
