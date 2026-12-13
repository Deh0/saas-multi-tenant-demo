from apps.modules.catalog.models import Category, Product
from apps.modules.inventory import services as estoque
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/catalog/products/"


class ProdutoAPITests(LojaTestCase):
    def criar_produto(self, **kwargs):
        dados = {"tenant": self.tenant, "name": "Caneca", "sku": "CAN-1", "slug": "caneca", "price": "29.90"}
        dados.update(kwargs)
        return Product.objects.create(**dados)

    def test_visitante_ve_somente_produtos_ativos(self):
        self.criar_produto()
        self.criar_produto(name="Inativo", sku="INA-1", slug="inativo", status="inactive")

        resposta = self.cliente_api().get(URL)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual([p["name"] for p in resposta.data["results"]], ["Caneca"])

    def test_equipe_ve_tambem_produtos_inativos(self):
        self.criar_produto()
        self.criar_produto(name="Inativo", sku="INA-1", slug="inativo", status="inactive")

        resposta = self.cliente_api(self.dono).get(URL)

        self.assertEqual(resposta.data["count"], 2)

    def test_visitante_nao_pode_criar_produto(self):
        resposta = self.cliente_api().post(URL, {"name": "X", "sku": "X", "slug": "x", "price": "1"})
        self.assertIn(resposta.status_code, (401, 403))

    def test_cliente_logado_nao_pode_criar_produto(self):
        # Estar logado não basta: precisa ser da equipe da loja.
        resposta = self.cliente_api(self.cliente).post(URL, {"name": "X", "sku": "X", "slug": "x", "price": "1"})
        self.assertEqual(resposta.status_code, 403)

    def test_equipe_cria_produto_vinculado_a_loja(self):
        categoria = Category.objects.create(tenant=self.tenant, name="Cozinha")
        resposta = self.cliente_api(self.dono).post(
            URL, {"name": "Prato", "sku": "PRA-1", "slug": "prato", "price": "15.00", "category": categoria.id}
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)
        produto = Product.objects.get(sku="PRA-1")
        self.assertEqual(produto.tenant, self.tenant)
        self.assertEqual(resposta.data["category_name"], "Cozinha")

    def test_preco_negativo_e_recusado(self):
        resposta = self.cliente_api(self.dono).post(URL, {"name": "X", "sku": "X", "slug": "x", "price": "-1"})
        self.assertEqual(resposta.status_code, 400)

    def test_estoque_disponivel_aparece_no_produto(self):
        produto = self.criar_produto()
        estoque.movimentar(produto, "entry", 10)
        estoque.movimentar(produto, "reservation", 3)

        resposta = self.cliente_api().get(f"{URL}{produto.id}/")

        self.assertEqual(resposta.data["available_stock"], 7)

    def test_filtros_por_busca_e_categoria(self):
        cozinha = Category.objects.create(tenant=self.tenant, name="Cozinha")
        self.criar_produto(category=cozinha)
        self.criar_produto(name="Camiseta", sku="CAM-1", slug="camiseta")

        api = self.cliente_api()
        self.assertEqual(api.get(URL, {"search": "cami"}).data["count"], 1)
        self.assertEqual(api.get(URL, {"category": cozinha.id}).data["results"][0]["name"], "Caneca")


class IsolamentoEntreLojasTests(LojaTestCase):
    def test_produto_de_uma_loja_nao_aparece_em_outra(self):
        Product.objects.create(tenant=self.tenant, name="Só da Loja Teste", sku="A-1", slug="a-1", price="1")

        self.criar_outra_loja()  # cria o schema "outra_loja", com as próprias tabelas

        resposta = self.cliente_api(host="outra.test.com").get(URL)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["count"], 0)

    def test_dono_de_uma_loja_nao_e_equipe_de_outra(self):
        self.criar_outra_loja()

        resposta = self.cliente_api(self.dono, host="outra.test.com").post(
            URL, {"name": "X", "sku": "X", "slug": "x", "price": "1"}
        )

        self.assertEqual(resposta.status_code, 403)


class CategoriaAPITests(LojaTestCase):
    def test_equipe_cria_e_visitante_lista_categorias(self):
        criada = self.cliente_api(self.dono).post("/api/v1/catalog/categories/", {"name": "Decoração"})
        self.assertEqual(criada.status_code, 201)

        lista = self.cliente_api().get("/api/v1/catalog/categories/")
        self.assertEqual([c["name"] for c in lista.data["results"]], ["Decoração"])


class DominioSemLojaTests(LojaTestCase):
    def test_dominio_que_nao_e_de_loja_nao_expoe_api_de_loja(self):
        # Domínios desconhecidos caem nas rotas do domínio público (config/urls_public.py),
        # onde as APIs de loja não existem: deve dar 404, e não erro 500.
        resposta = self.cliente_api(host="naoexiste.test.com").get(URL)
        self.assertEqual(resposta.status_code, 404)
