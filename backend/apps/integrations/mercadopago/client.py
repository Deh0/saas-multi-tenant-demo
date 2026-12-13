"""Cliente da API de Pagamentos do Mercado Pago (Checkout Transparente).

Checkout transparente = o cliente paga SEM sair da loja:
1. No navegador, o SDK do Mercado Pago (Card Payment Brick) coleta os dados do cartão e
   gera um TOKEN. O número do cartão nunca passa pelo nosso servidor (isso nos livra
   de boa parte das exigências de segurança do padrão PCI).
2. O backend envia o token + o valor do pedido para POST /v1/payments.
3. Para Pix, o backend cria o pagamento e recebe o QR Code para mostrar na tela.
4. O Mercado Pago avisa mudanças de status pelo webhook (notification_url).

Documentação: https://www.mercadopago.com.br/developers/pt/docs/checkout-api/landing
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

    def criar_pagamento(self, dados, idempotency_key):
        return requisitar(
            "Mercado Pago", "POST", f"{BASE_URL}/v1/payments", json=dados, headers=self._headers(idempotency_key)
        )

    def consultar_pagamento(self, payment_id):
        return requisitar("Mercado Pago", "GET", f"{BASE_URL}/v1/payments/{payment_id}", headers=self._headers())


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
