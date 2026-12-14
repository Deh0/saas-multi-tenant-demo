"""Cupons de desconto: cadastro pela equipe, regras de uso, checkout e NF-e."""

from datetime import timedelta
from decimal import Decimal

import responses
from django.utils import timezone

from apps.modules.coupons.models import Coupon
from apps.modules.nfe.models import FiscalInformation
from apps.modules.nfe.services import montar_nota
from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.modules.shipping.models import Shipping, ShippingSettings
from apps.shared.core.testing_integracoes import COTACAO, ENDERECO, ME, IntegracoesTestCase

URL = "/api/v1/coupons/"
PREVIA = "/api/v1/orders/cart/coupon/"


class CuponsTestCase(IntegracoesTestCase):
    def cupom(self, **campos):
        dados = {"code": "bemvindo", "discount_type": "percentage", "discount_value": Decimal("10")}
        dados.update(campos)
        return Coupon.objects.create(**dados)

    def comprar_com(self, codigo, quantidade=2):
        """Caneca de R$ 30 (x2 = R$ 60) + PAC de R$ 22,50."""
        self.mock.add(responses.POST, f"{ME}/shipment/calculate", json=COTACAO)
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id, "quantity": quantidade})
        return self.api.post(
            "/api/v1/orders/cart/checkout/",
            {"address": ENDERECO, "shipping_service": 1, "coupon": codigo},
            format="json",
        )


class CadastroDeCuponsTests(CuponsTestCase):
    def test_equipe_cria_e_codigo_fica_em_maiusculas(self):
        equipe = self.cliente_api(self.dono)
        resposta = equipe.post(URL, {"code": "natal-10", "discount_type": "percentage", "discount_value": "10"})
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["code"], "NATAL-10")
        repetido = equipe.post(URL, {"code": "Natal-10", "discount_type": "fixed", "discount_value": "5"})
        self.assertEqual(repetido.status_code, 400)

    def test_porcentagem_invalida_e_recusada(self):
        resposta = self.cliente_api(self.dono).post(URL, {"code": "X", "discount_value": "150"})
        self.assertEqual(resposta.status_code, 400)

    def test_cliente_nao_ve_nem_cria_cupons(self):
        self.cupom()
        self.assertEqual(self.api.get(URL).status_code, 403)
        self.assertEqual(self.api.post(URL, {"code": "HACK", "discount_value": "100"}).status_code, 403)

    def test_cupom_usado_nao_e_apagado(self):
        cupom = self.cupom()
        self.comprar_com("BEMVINDO")
        self.assertEqual(self.cliente_api(self.dono).delete(f"{URL}{cupom.id}/").status_code, 400)


class UsoDeCuponsTests(CuponsTestCase):
    def test_porcentagem_no_checkout_e_desconto_calculado_no_servidor(self):
        self.cupom(discount_value=Decimal("10"))

        resposta = self.comprar_com("bemvindo")  # minúsculas: mesmo cupom

        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["discount_value"], "6.00")  # 10% de 60
        self.assertEqual(resposta.data["total_price"], "76.50")  # 60 + 22,50 - 6
        self.assertEqual(resposta.data["coupon_code"], "BEMVINDO")
        self.assertEqual(Coupon.objects.get().usage_count, 1)

    def test_porcentagem_com_teto_e_valor_fixo_nao_passa_do_subtotal(self):
        self.cupom(code="TETO", discount_value=Decimal("50"), max_discount_value=Decimal("20"))
        self.assertEqual(self.comprar_com("TETO").data["discount_value"], "20.00")

        self.cupom(code="GRANDE", discount_type="fixed", discount_value=Decimal("500"), usage_limit_per_user=None)
        self.assertEqual(self.comprar_com("GRANDE", quantidade=1).data["discount_value"], "30.00")

    def test_total_nunca_fica_abaixo_do_minimo_cobravel(self):
        self.cupom(code="TUDO", discount_type="fixed", discount_value=Decimal("500"))
        ShippingSettings.objects.all().delete()  # loja sem frete: o desconto zeraria o pedido
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id, "quantity": 1})

        dados = self.api.post("/api/v1/orders/cart/checkout/", {"coupon": "TUDO"}, format="json").data

        self.assertEqual((dados["discount_value"], dados["total_price"]), ("29.00", "1.00"))

    def test_frete_gratis_zera_o_frete_do_cliente_mas_guarda_o_custo_real(self):
        self.cupom(code="FRETEGRATIS", discount_type="free_shipping", discount_value=0)

        dados = self.comprar_com("FRETEGRATIS").data

        self.assertEqual(
            (dados["freight_value"], dados["discount_value"], dados["total_price"]), ("0.00", "0.00", "60.00")
        )
        self.assertEqual(Shipping.objects.get(order_id=dados["id"]).price, Decimal("22.50"))

    def test_regras_de_validade(self):
        agora = timezone.now()
        self.cupom(code="VENCIDO", end_date=agora - timedelta(days=1))
        self.cupom(code="FUTURO", start_date=agora + timedelta(days=1))
        self.cupom(code="DESATIVADO", is_active=False)
        self.cupom(code="MINIMO", minimum_purchase_value=Decimal("100"))
        self.cupom(code="ESGOTADO", usage_limit=1, usage_count=1)
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id, "quantity": 2})

        mensagens = {
            c: self.api.post(PREVIA, {"code": c}).data["detail"]
            for c in ["VENCIDO", "FUTURO", "DESATIVADO", "MINIMO", "ESGOTADO", "NAOEXISTE"]
        }

        self.assertIn("expirou", mensagens["VENCIDO"])
        self.assertIn("ainda não", mensagens["FUTURO"])
        self.assertEqual(mensagens["DESATIVADO"], mensagens["NAOEXISTE"])  # não revela cupom interno
        self.assertIn("100", mensagens["MINIMO"])
        self.assertIn("limite", mensagens["ESGOTADO"])

    def test_previa_e_cupom_invalido_nao_cria_pedido(self):
        self.cupom()
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id, "quantity": 2})
        previa = self.api.post(PREVIA, {"code": "BEMVINDO"})
        self.assertEqual((previa.status_code, previa.data["discount"]), (200, "6.00"))

        resposta = self.comprar_com("ERRADO")

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(Order.objects.exists())  # nada gravado, nem a reserva de estoque

    def test_limite_por_cliente_e_cancelamento_devolve_o_uso(self):
        cupom = self.cupom(usage_limit_per_user=1)
        primeiro = self.comprar_com("BEMVINDO")
        self.assertEqual(self.comprar_com("BEMVINDO").status_code, 400)  # "Você já usou"

        pedidos.cancelar_pedido(Order.objects.get(pk=primeiro.data["id"]))

        cupom.refresh_from_db()
        self.assertEqual(cupom.usage_count, 0)
        self.assertEqual(self.comprar_com("BEMVINDO").status_code, 201)

    def test_nfe_rateia_o_desconto_entre_os_itens(self):
        self.cupom(discount_type="fixed", discount_value=Decimal("10"))
        order = Order.objects.get(pk=self.comprar_com("BEMVINDO").data["id"])

        nota = montar_nota(FiscalInformation.objects.get(), order)

        self.assertEqual(nota["valor_desconto"], "10.00")
        soma = sum(Decimal(i["valor_desconto"] or "0") for i in nota["items"])
        self.assertEqual(soma, Decimal("10.00"))
