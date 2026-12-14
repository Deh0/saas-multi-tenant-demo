from datetime import timedelta

from django.utils import timezone

from apps.modules.catalog.models import Product
from apps.modules.inventory import services as estoque
from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase

URL = "/api/v1/orders/summary/"


class ResumoDeVendasTests(LojaTestCase):
    def pedido(self, total, status="payment_confirmed", dias_atras=1, produto="Caneca", quantidade=1):
        order = Order.objects.create(user=self.cliente, subtotal_price=total, total_price=total, status=status)
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(days=dias_atras))
        caneca = Product.objects.get_or_create(
            name=produto, defaults={"sku": produto, "slug": produto.lower(), "price": 1}
        )[0]
        order.items.create(
            product_variant=estoque.variacao_padrao(caneca),
            quantity=quantidade,
            unit_price=total,
            subtotal=total,
            product_name_snapshot=produto,
        )
        return order

    def test_numeros_do_periodo_e_comparacao(self):
        self.pedido(100, quantidade=3)
        self.pedido(50, status="delivered", produto="Prato")
        self.pedido(999, status="awaiting_payment")  # não é venda
        self.pedido(999, status="canceled")  # não é venda
        self.pedido(80, dias_atras=40)  # período anterior

        dados = self.cliente_api(self.dono).get(URL).data

        self.assertEqual((dados["receita"], dados["pedidos"], dados["ticket_medio"]), ("150.00", 2, "75.00"))
        self.assertEqual((dados["receita_anterior"], dados["pedidos_anterior"]), ("80.00", 1))
        # "A enviar" não depende do período: o pedido antigo também está pago e parado
        self.assertEqual((dados["a_enviar"], dados["aguardando_pagamento"]), (2, 1))
        self.assertEqual(dados["mais_vendidos"][0], {"produto": "Caneca", "quantidade": 3, "receita": "100.00"})

    def test_estoque_baixo(self):
        prato = Product.objects.create(name="Prato", sku="P", slug="prato", price=10)
        variante = estoque.variacao_padrao(prato)
        estoque.movimentar(variante, "entry", 2)
        estoque.obter_estoque(variante).__class__.objects.filter(product_variant=variante).update(minimum_quantity=3)

        dados = self.cliente_api(self.dono).get(URL).data

        self.assertEqual([(e["disponivel"], e["minimo"]) for e in dados["estoque_baixo"]], [(2, 3)])

    def test_so_a_equipe(self):
        self.assertEqual(self.cliente_api(self.cliente).get(URL).status_code, 403)


class MetaEParadosTests(LojaTestCase):
    def test_meta_do_mes_e_produto_parado(self):
        from datetime import timedelta

        from django.utils import timezone

        from apps.modules.catalog.models import Product
        from apps.modules.inventory import services as estoque

        api = self.cliente_api(self.dono)
        self.assertIsNone(api.get(URL).data["meta_do_mes"])
        self.assertEqual(api.put("/api/v1/finance/goal/", {"amount": "1000"}).status_code, 200)
        Order.objects.create(user=self.cliente, subtotal_price=250, total_price=250, status="payment_confirmed")

        meta = api.get(URL).data["meta_do_mes"]
        self.assertEqual((meta["vendido"], meta["percentual"]), ("250.00", 25.0))

        parado = Product.objects.create(name="Vaso antigo", sku="V", slug="vaso", price=80)
        estoque.movimentar(estoque.variacao_padrao(parado), "entry", 4)
        Product.objects.filter(pk=parado.pk).update(created_at=timezone.now() - timedelta(days=120))
        self.assertEqual(api.get(URL).data["parados"]["produtos"], [{"produto": "Vaso antigo", "disponivel": 4}])


class SerieDeVendasTests(LojaTestCase):
    def test_serie_diaria_com_zeros_e_mensal_em_12_meses(self):
        Order.objects.create(user=self.cliente, subtotal_price=40, total_price=40, status="delivered")
        api = self.cliente_api(self.dono)
        serie = api.get(URL, {"days": 7}).data["serie"]
        self.assertEqual(serie["granularidade"], "dia")
        self.assertEqual(len(serie["pontos"]), 8)  # 7 dias atrás até hoje, inclusive
        self.assertEqual(serie["pontos"][-1]["receita"], "40.00")
        self.assertEqual(serie["pontos"][0]["receita"], "0.00")
        mensal = api.get(URL, {"days": 365}).data["serie"]
        self.assertEqual(mensal["granularidade"], "mes")
        self.assertIn(len(mensal["pontos"]), (12, 13))
        self.assertEqual(mensal["pontos"][-1]["receita"], "40.00")
