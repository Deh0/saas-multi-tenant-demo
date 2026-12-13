"""Base para testes das integrações (Mercado Pago, Focus NFe, Melhor Envio).

As APIs externas são SIMULADAS com a biblioteca `responses`: nenhuma requisição real
sai do teste. Assim os testes são rápidos, não dependem de internet nem de credenciais,
e conseguimos simular recusas, erros e respostas assíncronas.
"""

import json

import responses

from apps.modules.catalog.models import Product, ProductDetail
from apps.modules.inventory import services as estoque
from apps.modules.nfe.models import FiscalInformation
from apps.modules.payments.models import PaymentSettings
from apps.modules.shipping.models import ShippingSettings

from .testing import LojaTestCase

MP = "https://api.mercadopago.com"
FOCUS = "https://homologacao.focusnfe.com.br"
ME = "https://sandbox.melhorenvio.com.br/api/v2/me"

ENDERECO = {
    "cep": "20040-020",
    "street": "Avenida Rio Branco",
    "number": "100",
    "complement": "Sala 1",
    "district": "Centro",
    "city": "Rio de Janeiro",
    "state": "RJ",
}

COTACAO = [
    {"id": 1, "name": "PAC", "price": "22.50", "delivery_time": 7, "company": {"name": "Correios"}},
    {"id": 2, "name": "SEDEX", "price": "41.90", "delivery_time": 2, "company": {"name": "Correios"}},
    {"id": 3, "name": ".Package", "error": "Serviço indisponível para o trecho", "company": {"name": "Jadlog"}},
]


class IntegracoesTestCase(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.mock = responses.RequestsMock(assert_all_requests_are_fired=False)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.addCleanup(self.mock.reset)

        self.cliente.phone_number = "21999998888"
        self.cliente.save()
        PaymentSettings.objects.create(
            tenant=self.tenant, mp_public_key="TEST-public", mp_access_token="TEST-token", mp_webhook_secret="segredo"
        )
        ShippingSettings.objects.create(
            tenant=self.tenant,
            me_token="token-me",
            contact_email="tec@lojateste.com",
            sender_name="Loja Teste",
            sender_phone="1133334444",
            sender_document="12.345.678/0001-90",
            postal_code="01310-100",
            street="Avenida Paulista",
            number="1000",
            district="Bela Vista",
            city="São Paulo",
            state="SP",
        )
        FiscalInformation.objects.create(
            tenant=self.tenant,
            cnpj="12.345.678/0001-90",
            state_registration="123456789",
            legal_name="Loja Teste LTDA",
            trade_name="Loja Teste",
            state="SP",
            focus_token="token-focus",
        )
        self.caneca = Product.objects.create(name="Caneca", sku="CAN", slug="caneca", price="30.00", ncm="69120000")
        # Peso e medidas ficam no ProductDetail (usados na cotação de frete)
        ProductDetail.objects.create(product=self.caneca, full_description="Caneca de cerâmica", weight="0.4")
        self.caneca_padrao = estoque.variacao_padrao(self.caneca)
        estoque.movimentar(self.caneca_padrao, "entry", 10)
        self.api = self.cliente_api(self.cliente)

    # ----------------------------------------------------------------- utilitários

    def corpo(self, chamada):
        return json.loads(chamada.request.body)

    def chamadas(self, url_inicio, metodo=None):
        return [
            c
            for c in self.mock.calls
            if c.request.url.startswith(url_inicio) and (metodo is None or c.request.method == metodo)
        ]

    def comprar(self, quantidade=2, servico=1):
        """Coloca a caneca no carrinho e finaliza a compra com frete (cotação simulada)."""
        self.mock.add(responses.POST, f"{ME}/shipment/calculate", json=COTACAO)
        self.api.post("/api/v1/orders/cart/items/", {"product": self.caneca.id, "quantity": quantidade})
        resposta = self.api.post(
            "/api/v1/orders/cart/checkout/", {"address": ENDERECO, "shipping_service": servico}, format="json"
        )
        self.assertEqual(resposta.status_code, 201, resposta.data)
        return resposta.data

    def mp_order(self, status="processed", detalhe="accredited", order_id="ORD999", metodo="visa", **pagamento):
        """Resposta da API de Orders do Mercado Pago (formato observado no sandbox)."""
        tipo = "bank_transfer" if metodo == "pix" else "credit_card"
        return {
            "id": order_id,
            "status": status,
            "status_detail": detalhe,
            "external_reference": "1",
            "transactions": {
                "payments": [
                    {
                        "id": f"PAY-{order_id}",
                        "status": status,
                        "status_detail": detalhe,
                        "payment_method": {"id": metodo, "type": tipo, "installments": 1, **pagamento},
                    }
                ]
            },
        }

    def mp_recusa(self, detalhe="rejected_by_issuer"):
        """Erro que a API de Orders devolve quando o cartão é recusado."""
        return {
            "errors": [
                {"code": "failed", "message": "The following transactions failed", "details": [f"PAY01: {detalhe}"]}
            ]
        }
