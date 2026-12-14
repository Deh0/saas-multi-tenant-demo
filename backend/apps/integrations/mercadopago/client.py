"""Cliente da API de Orders do Mercado Pago (Checkout Transparente).

Checkout transparente = o cliente paga SEM sair da loja:
1. No navegador, o SDK do Mercado Pago (Card Payment Brick) coleta os dados do cartão e
   gera um TOKEN. O número do cartão nunca passa pelo nosso servidor (isso nos livra
   de boa parte das exigências de segurança do padrão PCI).
2. O backend cria uma "order" (POST /v1/orders) com o token, ou com Pix, e o valor do pedido.
3. Para Pix, a resposta traz o QR Code para mostrar na tela.
4. O Mercado Pago avisa mudanças pelo webhook do tipo "order", cuja URL é configurada no
   painel do Mercado Pago (Suas integrações > Webhooks), e não em cada requisição.

Por que Orders, e não a API antiga de Payments (/v1/payments)? Aplicações de Checkout
Transparente criadas recentemente recebem credenciais que só são aceitas pela API de
Orders; na API antiga, elas respondem 401 "Unauthorized use of live credentials".
(Verificado no sandbox em 12/2026.)

Documentação: https://www.mercadopago.com.br/developers/pt/docs/checkout-api-orders/overview
"""

import hashlib
import hmac

from django.conf import settings

from apps.integrations.http import requisitar

# Pode ser trocada por um servidor falso em testes locais (MERCADOPAGO_API_URL)
BASE_URL = getattr(settings, "MERCADOPAGO_API_URL", None) or "https://api.mercadopago.com"


class MercadoPagoClient:
    def __init__(self, access_token):
        self.access_token = access_token

    def _headers(self, idempotency_key=None):
        headers = {"Authorization": f"Bearer {self.access_token}", "Content-Type": "application/json"}
        if idempotency_key:
            # Evita cobrar duas vezes se a mesma requisição for repetida (ex.: clique duplo, nova tentativa)
            headers["X-Idempotency-Key"] = idempotency_key
        return headers

    def criar_order(self, dados, idempotency_key):
        return requisitar(
            "Mercado Pago", "POST", f"{BASE_URL}/v1/orders", json=dados, headers=self._headers(idempotency_key)
        )

    def consultar_order(self, order_id):
        return requisitar("Mercado Pago", "GET", f"{BASE_URL}/v1/orders/{order_id}", headers=self._headers())

    def reembolsar_order(self, order_id, idempotency_key):
        """Reembolso TOTAL da order (corpo vazio). O dinheiro volta ao cartão ou à conta do Pix."""
        return requisitar(
            "Mercado Pago",
            "POST",
            f"{BASE_URL}/v1/orders/{order_id}/refund",
            headers=self._headers(idempotency_key),
        )


def assinatura_webhook_valida(secret, x_signature, x_request_id, data_id):
    """Confere se o webhook veio mesmo do Mercado Pago.

    O header x-signature tem o formato "ts=1704908010,v1=<hash>". O hash é um HMAC-SHA256,
    feito com a assinatura secreta da aplicação, sobre o texto:
        id:<data.id>;request-id:<x-request-id>;ts:<ts>;
    Sem essa conferência, qualquer pessoa poderia chamar a nossa URL fingindo um pagamento.
    """
    if not (secret and x_signature):
        return False
    partes = dict(p.strip().split("=", 1) for p in x_signature.split(",") if "=" in p)
    ts, recebido = partes.get("ts"), partes.get("v1")
    if not (ts and recebido):
        return False
    manifesto = ""
    if data_id:
        manifesto += f"id:{str(data_id).lower()};"
    if x_request_id:
        manifesto += f"request-id:{x_request_id};"
    manifesto += f"ts:{ts};"
    esperado = hmac.new(secret.encode(), manifesto.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, recebido)
