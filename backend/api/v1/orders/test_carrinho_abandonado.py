from datetime import timedelta

from django.core import mail
from django.utils import timezone

from apps.modules.catalog.models import Product
from apps.modules.inventory import services as estoque
from apps.modules.orders import notificacoes
from apps.modules.orders.models import Cart, CartItem
from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import LGPDConsent


class CarrinhoAbandonadoTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        caneca = Product.objects.create(name="Caneca", sku="C", slug="caneca", price=30)
        self.variante = estoque.variacao_padrao(caneca)

    def carrinho(self, user, horas_parado):
        cart = Cart.objects.create(user=user)
        item = CartItem.objects.create(cart=cart, product_variant=self.variante, quantity=1)
        antes = timezone.now() - timedelta(hours=horas_parado)
        Cart.objects.filter(pk=cart.pk).update(updated_at=antes)
        CartItem.objects.filter(pk=item.pk).update(updated_at=antes)
        return cart

    def aceitar_marketing(self, user):
        LGPDConsent.objects.create(user=user, consent_type="marketing", accepted=True)

    def test_so_quem_aceitou_marketing_recebe_e_so_uma_vez(self):
        self.aceitar_marketing(self.cliente)
        self.carrinho(self.cliente, horas_parado=30)
        self.carrinho(self.dono, horas_parado=30)  # sem consentimento

        self.assertEqual(notificacoes.lembrar_carrinhos_abandonados(), 1)
        self.assertEqual(mail.outbox[0].to, ["cliente@email.com"])
        self.assertIn("Minha conta", mail.outbox[0].body)  # como deixar de receber
        self.assertEqual(notificacoes.lembrar_carrinhos_abandonados(), 0)  # não repete

    def test_item_recente_conta_como_atividade(self):
        self.aceitar_marketing(self.cliente)
        cart = self.carrinho(self.cliente, horas_parado=30)
        CartItem.objects.filter(cart=cart).update(updated_at=timezone.now())  # mexeu agora há pouco

        self.assertEqual(notificacoes.lembrar_carrinhos_abandonados(), 0)

    def test_carrinho_muito_antigo_nao_recebe(self):
        self.aceitar_marketing(self.cliente)
        self.carrinho(self.cliente, horas_parado=24 * 10)
        self.assertEqual(notificacoes.lembrar_carrinhos_abandonados(), 0)
