"""Pagamentos com o Mercado Pago (checkout transparente, API de Orders): cartão e Pix.

Regras de segurança:
- O VALOR cobrado é sempre o total do pedido, calculado no servidor. Nunca usamos um
  valor enviado pelo navegador.
- O status de um pagamento só muda com dados buscados na API do Mercado Pago, nunca
  com o conteúdo do webhook em si (o webhook só nos avisa que algo mudou).

Vocabulário: no Mercado Pago, cada cobrança é uma "order" (ID começando com ORD).
No nosso banco ela vira um Payment, com external_id = ID da order, e o status é
traduzido para o nosso padrão (approved, pending, in_process, rejected...).
"""

import logging
import uuid

from django.db import transaction

from apps.integrations.http import ErroIntegracao
from apps.integrations.mercadopago.client import MercadoPagoClient, assinatura_webhook_valida
from apps.modules.orders import services as pedidos
from apps.modules.orders.models import Order
from apps.modules.shipping.services import somente_digitos

from .models import Payment, PaymentSettings

logger = logging.getLogger(__name__)

APROVADO = "approved"
STATUS_FINAIS_SEM_SUCESSO = {"rejected", "cancelled", "refunded", "charged_back"}

# Status da order no Mercado Pago -> nosso status
STATUS_DA_ORDER = {
    "created": "pending",
    "action_required": "pending",  # ex.: Pix aguardando a transferência
    "processing": "in_process",
    "processed": "approved",
    "failed": "rejected",
    "canceled": "cancelled",
    "cancelled": "cancelled",
    "expired": "cancelled",
    "refunded": "refunded",
    "charged_back": "charged_back",
}

# Mensagens amigáveis para os motivos de recusa mais comuns
MOTIVOS_RECUSA = {
    "rejected_by_issuer": "Pagamento recusado pelo banco emissor do cartão. Tente outro cartão.",
    "insufficient_amount": "Saldo ou limite insuficiente.",
    "bad_filled_security_code": "Código de segurança (CVV) inválido.",
    "bad_filled_date": "Data de validade inválida.",
    "bad_filled_other": "Confira os dados do cartão.",
    "call_for_authorize": "Autorize o pagamento junto ao banco emissor do cartão.",
    "card_disabled": "Cartão desativado. Ligue para o banco para ativá-lo.",
    "duplicated_payment": "Pagamento duplicado: você já fez um pagamento com esse valor.",
    "high_risk": "Pagamento recusado por segurança. Tente outro meio de pagamento.",
    "max_attempts": "Limite de tentativas atingido. Tente outro cartão.",
}


class ErroPagamento(Exception):
    """Erro com mensagem para mostrar ao cliente."""


def motivo_recusa(status_detail):
    chave = (status_detail or "").removeprefix("cc_rejected_")
    return MOTIVOS_RECUSA.get(chave, "Pagamento recusado. Tente outro cartão ou outro meio de pagamento.")


def configuracao(tenant):
    config = PaymentSettings.objects.filter(tenant=tenant).first()
    return config if config and config.configurado else None


def _cliente(tenant):
    config = configuracao(tenant)
    if config is None:
        raise ErroPagamento("Esta loja ainda não configurou os pagamentos.")
    return MercadoPagoClient(config.mp_access_token)


def _validar_pedido(order):
    if order.status != pedidos.AGUARDANDO_PAGAMENTO:
        raise ErroPagamento("Este pedido não está aguardando pagamento.")
    if order.payments.filter(status=APROVADO).exists():
        raise ErroPagamento("Este pedido já foi pago.")


def _pagador(order, payer_brick=None):
    user = order.user
    payer = {"email": user.email, "first_name": user.name, "last_name": user.surname}
    identificacao = (payer_brick or {}).get("identification") or {}
    payer["identification"] = {
        "type": identificacao.get("type") or "CPF",
        "number": somente_digitos(identificacao.get("number") or user.cpf),
    }
    return payer


def _corpo_order(order, pagamento, payer):
    valor = f"{order.total_price:.2f}"
    return {
        "type": "online",
        "processing_mode": "automatic",
        "external_reference": str(order.id),
        "total_amount": valor,
        "payer": payer,
        "transactions": {"payments": [{"amount": valor, **pagamento}]},
    }


def _transacao(resposta):
    """Primeira transação de pagamento da order (é a que nós criamos)."""
    return (((resposta or {}).get("transactions") or {}).get("payments") or [{}])[0]


def _registrar(order, metodo, resposta=None, status="pending", status_detail=None):
    return Payment.objects.create(
        order=order,
        payment_method=metodo,
        amount=order.total_price,
        external_id=str(resposta["id"]) if resposta and resposta.get("id") else None,
        status=status,
        status_detail=status_detail,
        raw_response=resposta,
    )


@transaction.atomic
def aplicar_status(tenant, payment, resposta):
    """Atualiza o pagamento com a order do Mercado Pago e, se aprovada, confirma o pedido."""
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    transacao = _transacao(resposta)
    status_anterior = payment.status
    payment.status = STATUS_DA_ORDER.get(resposta.get("status"), payment.status)
    payment.status_detail = transacao.get("status_detail") or resposta.get("status_detail")
    payment.installments = (transacao.get("payment_method") or {}).get("installments") or payment.installments
    payment.raw_response = resposta
    payment.save()

    order = payment.order
    if payment.status == APROVADO and order.status == pedidos.CANCELADO and status_anterior != APROVADO:
        # Ex.: o pedido expirou e o cliente pagou depois. O dinheiro entrou: a loja precisa decidir
        # (reembolsar no Mercado Pago ou combinar a entrega) e o cliente não pode ficar sem resposta.
        logger.warning("Pagamento %s aprovado para o pedido cancelado #%s", payment.external_id, order.id)
        from apps.shared.core.emails import avisar_equipe

        avisar_equipe(
            f"ATENÇÃO: pagamento recebido no pedido cancelado #{order.id}",
            f"O Mercado Pago aprovou o pagamento {payment.external_id} (R$ {payment.amount}) do pedido "
            f"#{order.id}, que já estava cancelado (o estoque reservado foi liberado).\n\n"
            "Verifique se ainda há estoque e combine com o cliente: entregar o pedido ou reembolsar "
            "o valor pelo painel do Mercado Pago.\n"
            f"Cliente: {order.user.get_full_name()} <{order.user.email}>\n",
            tipo="pagamento_cancelado",
        )
    if payment.status == APROVADO and order.status == pedidos.AGUARDANDO_PAGAMENTO:
        order = pedidos.marcar_como_pago(order)
        # Emite a NF-e depois que a transação confirmar o pagamento (falha na nota não desfaz o pagamento)
        from apps.modules.nfe import services as nfe

        transaction.on_commit(lambda: nfe.emitir_automaticamente(tenant, Order.objects.get(pk=order.pk)))
    return payment


def _detalhe_da_falha(erro):
    """Lê o motivo de uma recusa. Ex.: {"errors": [{"code": "failed", "details": ["PAY...: rejected_by_issuer"]}]}"""
    erros = (erro.dados or {}).get("errors") if isinstance(erro.dados, dict) else None
    if not erros or erros[0].get("code") != "failed":
        return None
    detalhes = erros[0].get("details") or []
    return detalhes[0].split(":", 1)[-1].strip() if detalhes else "rejected"


def pagar_com_cartao(tenant, order, dados):
    """dados: o que o Card Payment Brick devolve no onSubmit (token, parcelas, bandeira...)."""
    _validar_pedido(order)
    if not dados.get("token") or not dados.get("payment_method_id"):
        raise ErroPagamento("Dados do cartão incompletos.")
    metodo = {
        "id": dados["payment_method_id"],
        "type": dados.get("payment_type_id") or "credit_card",
        "token": dados["token"],
        "installments": int(dados.get("installments") or 1),
    }
    corpo = _corpo_order(order, {"payment_method": metodo}, _pagador(order, dados.get("payer")))
    try:
        resposta = _cliente(tenant).criar_order(corpo, idempotency_key=str(uuid.uuid4()))
    except ErroIntegracao as erro:
        detalhe = _detalhe_da_falha(erro)
        if detalhe is None:
            raise ErroPagamento(f"Não foi possível processar o pagamento. {erro}") from erro
        # Recusa do cartão: registramos a tentativa (histórico) e explicamos o motivo ao cliente
        _registrar(order, metodo["type"], erro.dados, status="rejected", status_detail=detalhe)
        raise ErroPagamento(motivo_recusa(detalhe)) from erro

    payment = aplicar_status(tenant, _registrar(order, metodo["type"], resposta), resposta)
    if payment.status in STATUS_FINAIS_SEM_SUCESSO:
        raise ErroPagamento(motivo_recusa(payment.status_detail))
    return payment


def gerar_pix(tenant, order):
    _validar_pedido(order)
    # Reaproveita um Pix ainda pendente, em vez de gerar outro QR Code a cada clique
    existente = order.payments.filter(payment_method="pix", status="pending").exclude(pix_qr_code=None).first()
    if existente:
        return existente

    metodo = {"payment_method": {"id": "pix", "type": "bank_transfer"}, "expiration_time": "PT30M"}
    try:
        resposta = _cliente(tenant).criar_order(
            _corpo_order(order, metodo, _pagador(order)), idempotency_key=str(uuid.uuid4())
        )
    except ErroIntegracao as erro:
        raise ErroPagamento(f"Não foi possível gerar o Pix. {erro}") from erro

    payment = _registrar(order, "pix", resposta)
    transacao = _transacao(resposta)
    dados_pix = transacao.get("payment_method") or {}
    payment.pix_qr_code = dados_pix.get("qr_code")
    payment.pix_qr_code_base64 = dados_pix.get("qr_code_base64")
    payment.pix_expires_at = transacao.get("date_of_expiration")
    payment.save()
    return aplicar_status(tenant, payment, resposta)


def sincronizar(tenant, order):
    """Consulta no Mercado Pago os pagamentos pendentes do pedido.

    O webhook não chega em ambiente local (localhost), então a tela do Pix também
    pergunta de tempos em tempos se o pagamento foi confirmado.
    """
    for payment in order.payments.filter(status__in=["pending", "in_process"]).exclude(external_id=None):
        try:
            aplicar_status(tenant, payment, _cliente(tenant).consultar_order(payment.external_id))
        except (ErroIntegracao, ErroPagamento) as erro:
            logger.warning("Falha ao sincronizar pagamento %s: %s", payment.pk, erro)
    order.refresh_from_db()
    return order


def processar_webhook(tenant, dados, headers, params):
    """Recebe o aviso do Mercado Pago (tipo "order"). Retorna True se o aviso foi aceito."""
    config = configuracao(tenant)
    if config is None:
        return False
    order_id = params.get("data.id") or ((dados or {}).get("data") or {}).get("id")
    tipo = params.get("type") or (dados or {}).get("type")
    if tipo != "order" or not order_id:
        return True  # outros tipos de aviso: ignoramos, mas respondemos OK

    if config.mp_webhook_secret and not assinatura_webhook_valida(
        config.mp_webhook_secret, headers.get("x-signature"), headers.get("x-request-id"), order_id
    ):
        logger.warning("Webhook do Mercado Pago com assinatura inválida (order %s)", order_id)
        return False

    # Nunca confiamos no conteúdo do aviso: buscamos a order na API do Mercado Pago.
    resposta = MercadoPagoClient(config.mp_access_token).consultar_order(order_id)
    payment = Payment.objects.filter(external_id=str(order_id)).first()
    if payment is None:
        order = Order.objects.filter(pk=resposta.get("external_reference") or 0).first()
        if order is None:
            return True
        metodo = (_transacao(resposta).get("payment_method") or {}).get("type") or "desconhecido"
        payment = _registrar(order, metodo, resposta)
    aplicar_status(tenant, payment, resposta)
    return True


REEMBOLSADO = "refunded"


def reembolsar(tenant, order, user=None, devolver_ao_estoque=True):
    """Devolve o dinheiro ao cliente (Mercado Pago) e cancela o pedido pago.

    Ordem importa: primeiro o Mercado Pago confirma o reembolso; só então o pedido é
    cancelado no nosso banco. Se o Mercado Pago recusar, nada muda aqui.
    Pedido pago "por fora" (confirmado manualmente pela equipe) é só cancelado: a loja
    devolve o dinheiro pelo mesmo meio que recebeu.
    """
    if order.status not in pedidos.STATUS_VENDIDOS:
        raise ErroPagamento("Só pedidos pagos podem ser reembolsados.")
    pagamento = order.payments.filter(status=APROVADO, external_id__isnull=False).order_by("-id").first()
    if pagamento is not None:
        try:
            resposta = _cliente(tenant).reembolsar_order(
                pagamento.external_id, idempotency_key=f"refund-{pagamento.id}"
            )
        except ErroIntegracao as erro:
            logger.warning("Reembolso recusado para o pedido #%s: %s", order.id, erro)
            raise ErroPagamento(f"O Mercado Pago não aceitou o reembolso: {erro}") from erro
        Payment.objects.filter(pk=pagamento.pk).update(status=REEMBOLSADO, raw_response=resposta)
    try:
        pedidos.cancelar_pedido_pago(order, user=user, devolver_ao_estoque=devolver_ao_estoque)
    except pedidos.RegraDeNegocio as erro:
        raise ErroPagamento(str(erro)) from erro
    return pagamento is not None
