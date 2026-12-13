"""Pagamentos com o Mercado Pago (checkout transparente): cartão e Pix.

Regras de segurança:
- O VALOR cobrado é sempre o total do pedido, calculado no servidor. Nunca usamos um
  valor enviado pelo navegador.
- O status de um pagamento só muda com dados buscados na API do Mercado Pago, nunca
  com o conteúdo do webhook em si (o webhook só nos avisa que algo mudou).
"""

import logging
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.integrations.http import ErroIntegracao
from apps.integrations.mercadopago.client import MercadoPagoClient, assinatura_webhook_valida
from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.modules.shipping.services import somente_digitos

from .models import Payment, PaymentSettings

logger = logging.getLogger(__name__)

APROVADO = "approved"
STATUS_FINAIS_SEM_SUCESSO = {"rejected", "cancelled", "refunded", "charged_back"}


class ErroPagamento(Exception):
    """Erro com mensagem para mostrar ao cliente."""


# Mensagens amigáveis para os motivos de recusa mais comuns do Mercado Pago
MOTIVOS_RECUSA = {
    "cc_rejected_insufficient_amount": "Saldo ou limite insuficiente.",
    "cc_rejected_bad_filled_security_code": "Código de segurança (CVV) inválido.",
    "cc_rejected_bad_filled_date": "Data de validade inválida.",
    "cc_rejected_bad_filled_other": "Confira os dados do cartão.",
    "cc_rejected_call_for_authorize": "Autorize o pagamento junto ao banco emissor do cartão.",
    "cc_rejected_card_disabled": "Cartão desativado. Ligue para o banco para ativá-lo.",
    "cc_rejected_duplicated_payment": "Pagamento duplicado: você já fez um pagamento com esse valor.",
    "cc_rejected_high_risk": "Pagamento recusado por segurança. Tente outro meio de pagamento.",
    "cc_rejected_max_attempts": "Limite de tentativas atingido. Tente outro cartão.",
}


def configuracao(tenant):
    config = PaymentSettings.objects.filter(tenant=tenant).first()
    return config if config and config.configurado else None


def _cliente(tenant):
    config = configuracao(tenant)
    if config is None:
        raise ErroPagamento("Esta loja ainda não configurou os pagamentos.")
    return MercadoPagoClient(config.mp_access_token)


def url_webhook(tenant):
    """URL que o Mercado Pago chama para avisar mudanças. Precisa ser pública (não funciona em localhost)."""
    dominio = tenant.domains.filter(is_main=True).first() or tenant.domains.first()
    if dominio is None or dominio.domain.endswith("localhost"):
        return None
    return f"{settings.PUBLIC_URL_SCHEME}://{dominio.domain}/api/v1/payments/webhooks/mercadopago/"


def _validar_pedido(order):
    if order.status != pedidos.AGUARDANDO_PAGAMENTO:
        raise ErroPagamento("Este pedido não está aguardando pagamento.")
    if order.payments.filter(status=APROVADO).exists():
        raise ErroPagamento("Este pedido já foi pago.")


def _base(tenant, order):
    dados = {
        "transaction_amount": float(order.total_price),
        "description": f"Pedido {order.id} - {tenant.trade_name or tenant.corporate_name}"[:256],
        "external_reference": str(order.id),
    }
    notificacao = url_webhook(tenant)
    if notificacao:
        dados["notification_url"] = notificacao
    return dados


def _pagador(order, payer_brick=None):
    user = order.user
    payer = {"email": user.email, "first_name": user.name, "last_name": user.surname}
    identificacao = (payer_brick or {}).get("identification") or {}
    payer["identification"] = {
        "type": identificacao.get("type") or "CPF",
        "number": somente_digitos(identificacao.get("number") or user.cpf),
    }
    return payer


def _registrar(order, metodo, resposta):
    return Payment.objects.create(
        order=order,
        payment_method=metodo,
        amount=order.total_price,
        external_id=str(resposta.get("id")),
        raw_response=resposta,
    )


@transaction.atomic
def aplicar_status(tenant, payment, resposta):
    """Atualiza o pagamento com os dados do Mercado Pago e, se aprovado, confirma o pedido."""
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    payment.status = resposta.get("status") or payment.status
    payment.status_detail = resposta.get("status_detail")
    payment.installments = resposta.get("installments") or payment.installments
    payment.raw_response = resposta
    payment.save()

    order = payment.order
    if payment.status == APROVADO and order.status == pedidos.AGUARDANDO_PAGAMENTO:
        order = pedidos.marcar_como_pago(order)
        # Emite a NF-e depois que a transação confirmar o pagamento (falha na nota não desfaz o pagamento)
        from apps.modules.nfe import services as nfe

        transaction.on_commit(lambda: nfe.emitir_automaticamente(tenant, Order.objects.get(pk=order.pk)))
    return payment


def pagar_com_cartao(tenant, order, dados):
    """dados: o que o Card Payment Brick devolve no onSubmit (token, parcelas, bandeira...)."""
    _validar_pedido(order)
    if not dados.get("token") or not dados.get("payment_method_id"):
        raise ErroPagamento("Dados do cartão incompletos.")
    corpo = {
        **_base(tenant, order),
        "token": dados["token"],
        "installments": int(dados.get("installments") or 1),
        "payment_method_id": dados["payment_method_id"],
        "payer": _pagador(order, dados.get("payer")),
    }
    if dados.get("issuer_id"):
        corpo["issuer_id"] = dados["issuer_id"]
    try:
        resposta = _cliente(tenant).criar_pagamento(corpo, idempotency_key=str(uuid.uuid4()))
    except ErroIntegracao as erro:
        raise ErroPagamento(f"Não foi possível processar o pagamento. {erro}") from erro

    payment = aplicar_status(tenant, _registrar(order, "credit_card", resposta), resposta)
    if payment.status in STATUS_FINAIS_SEM_SUCESSO:
        motivo = MOTIVOS_RECUSA.get(payment.status_detail, "Pagamento recusado. Tente outro cartão.")
        raise ErroPagamento(motivo)
    return payment


def gerar_pix(tenant, order):
    _validar_pedido(order)
    # Reaproveita um Pix ainda válido, em vez de gerar outro QR Code a cada clique
    existente = order.payments.filter(payment_method="pix", status="pending", pix_expires_at__gt=timezone.now()).first()
    if existente:
        return existente

    expira = timezone.localtime() + timedelta(minutes=30)
    corpo = {
        **_base(tenant, order),
        "payment_method_id": "pix",
        "payer": _pagador(order),
        "date_of_expiration": expira.isoformat(timespec="milliseconds"),
    }
    try:
        resposta = _cliente(tenant).criar_pagamento(corpo, idempotency_key=str(uuid.uuid4()))
    except ErroIntegracao as erro:
        raise ErroPagamento(f"Não foi possível gerar o Pix. {erro}") from erro

    payment = _registrar(order, "pix", resposta)
    dados_pix = (resposta.get("point_of_interaction") or {}).get("transaction_data") or {}
    payment.pix_qr_code = dados_pix.get("qr_code")
    payment.pix_qr_code_base64 = dados_pix.get("qr_code_base64")
    payment.pix_expires_at = expira
    payment.save()
    return aplicar_status(tenant, payment, resposta)


def sincronizar(tenant, order):
    """Consulta no Mercado Pago os pagamentos pendentes do pedido.

    O webhook não chega em ambiente local (localhost), então a tela do Pix também
    pergunta de tempos em tempos se o pagamento foi confirmado.
    """
    for payment in order.payments.filter(status__in=["pending", "in_process"]).exclude(external_id=None):
        try:
            aplicar_status(tenant, payment, _cliente(tenant).consultar_pagamento(payment.external_id))
        except (ErroIntegracao, ErroPagamento) as erro:
            logger.warning("Falha ao sincronizar pagamento %s: %s", payment.pk, erro)
    order.refresh_from_db()
    return order


def processar_webhook(tenant, dados, headers, params):
    """Recebe o aviso do Mercado Pago. Retorna True se o aviso foi aceito."""
    config = configuracao(tenant)
    if config is None:
        return False
    payment_id = params.get("data.id") or ((dados or {}).get("data") or {}).get("id")
    tipo = params.get("type") or (dados or {}).get("type")
    if tipo != "payment" or not payment_id:
        return True  # outros tipos de aviso: ignoramos, mas respondemos OK

    if config.mp_webhook_secret and not assinatura_webhook_valida(
        config.mp_webhook_secret, headers.get("x-signature"), headers.get("x-request-id"), payment_id
    ):
        logger.warning("Webhook do Mercado Pago com assinatura inválida (pagamento %s)", payment_id)
        return False

    # Nunca confiamos no conteúdo do aviso: buscamos o pagamento na API do Mercado Pago.
    resposta = MercadoPagoClient(config.mp_access_token).consultar_pagamento(payment_id)
    payment = Payment.objects.filter(external_id=str(payment_id)).first()
    if payment is None:
        order = Order.objects.filter(pk=resposta.get("external_reference") or 0).first()
        if order is None:
            return True
        payment = _registrar(order, resposta.get("payment_method_id") or "desconhecido", resposta)
    aplicar_status(tenant, payment, resposta)
    return True
