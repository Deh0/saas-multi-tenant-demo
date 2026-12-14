"""Avaliações: só quem comprou, moderação, média na vitrine e LGPD."""

from apps.modules.catalog.models import Product
from apps.modules.inventory import services as estoque
from apps.modules.orders.models import Order
from apps.modules.reviews.models import Review
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/reviews/"


class AvaliacoesTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.caneca = Product.objects.create(name="Caneca", sku="C", slug="caneca", price=30)

    def comprar(self, user, status="delivered"):
        order = Order.objects.create(user=user, subtotal_price=30, total_price=30, status=status)
        order.items.create(
            product_variant=estoque.variacao_padrao(self.caneca),
            quantity=1,
            unit_price=30,
            subtotal=30,
            product_name_snapshot="Caneca",
        )
        return order

    def avaliar(self, user, **dados):
        return self.cliente_api(user).post(URL, {"product": self.caneca.id, "rating": 5, "comment": "Linda!", **dados})

    def test_so_quem_recebeu_o_produto_avalia(self):
        self.assertEqual(self.avaliar(self.cliente).status_code, 400)  # nunca comprou
        self.comprar(self.cliente, status="payment_confirmed")
        self.assertEqual(self.avaliar(self.cliente).status_code, 400)  # ainda não foi enviado
        self.comprar(self.cliente, status="delivered")
        resposta = self.avaliar(self.cliente)
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["status"], "pending")

    def test_so_aparece_depois_de_aprovada_e_com_nome_abreviado(self):
        self.comprar(self.cliente)
        review_id = self.avaliar(self.cliente).data["id"]
        publico = self.cliente_api()
        self.assertEqual(publico.get(URL, {"product": self.caneca.id}).data["results"], [])

        moderar = self.cliente_api(self.dono).post(
            f"{URL}{review_id}/moderate/", {"status": "approved", "store_reply": "Obrigada!"}
        )
        self.assertEqual(moderar.status_code, 200)

        dados = publico.get(URL, {"product": self.caneca.id}).data
        self.assertEqual(dados["summary"], {"average": 5.0, "count": 1})
        self.assertEqual(dados["results"][0]["author"], "Cli E.")  # sem sobrenome completo
        self.assertEqual(dados["results"][0]["store_reply"], "Obrigada!")
        self.assertNotIn("user", dados["results"][0])

    def test_media_na_vitrine_sem_duplicar_por_variacao(self):
        self.comprar(self.cliente)
        self.comprar(self.dono)
        for user, nota in ((self.cliente, 5), (self.dono, 2)):
            self.avaliar(user, rating=nota)
        Review.objects.update(status="approved")

        produto = self.cliente_api().get(f"/api/v1/catalog/products/{self.caneca.slug}/").data

        self.assertEqual((produto["rating_average"], produto["rating_count"]), (3.5, 2))

    def test_editar_volta_para_moderacao_e_so_uma_por_produto(self):
        self.comprar(self.cliente)
        self.avaliar(self.cliente)
        Review.objects.update(status="approved")
        self.avaliar(self.cliente, rating=1, comment="Quebrou")
        review = Review.objects.get()
        self.assertEqual((review.rating, review.status), (1, "pending"))

    def test_moderacao_so_para_a_equipe(self):
        self.comprar(self.cliente)
        review_id = self.avaliar(self.cliente).data["id"]
        cliente = self.cliente_api(self.cliente)
        self.assertEqual(cliente.get(f"{URL}moderation/").status_code, 403)
        self.assertEqual(cliente.post(f"{URL}{review_id}/moderate/", {"status": "approved"}).status_code, 403)

    def test_excluir_conta_apaga_as_avaliacoes(self):
        self.comprar(self.cliente)
        self.avaliar(self.cliente)
        Order.objects.filter(user=self.cliente).update(status="delivered")
        resposta = self.cliente_api(self.cliente).post("/api/v1/auth/me/delete/", {"password": "senha-forte-123"})
        self.assertEqual(resposta.status_code, 204)
        self.assertFalse(Review.objects.exists())
