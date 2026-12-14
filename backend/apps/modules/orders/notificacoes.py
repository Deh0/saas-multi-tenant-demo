"""E-mails transacionais do pedido (o cliente acompanha a compra sem precisar entrar no site).

Os e-mails são agendados com transaction.on_commit: só saem depois que a mudança foi
gravada de verdade no banco. Se a transação for desfeita (erro no meio do caminho),
o cliente não recebe um aviso de algo que não aconteceu.
"""

from django.db import transaction

from apps.shared.core.emails import enviar_email, nome_da_loja, url_da_loja

ASSUNTOS = {
    "awaiting_payment": "Recebemos o seu pedido #{id}",
    "payment_confirmed": "Pagamento confirmado: pedido #{id}",
    "in_production": "Seu pedido #{id} está sendo preparado",
    "ready_to_ship": "Seu pedido #{id} está pronto para envio/retirada",
    "shipped": "Seu pedido #{id} foi enviado",
    "delivered": "Pedido #{id} entregue",
    "canceled": "Pedido #{id} cancelado",
}

TEXTOS = {
    "awaiting_payment": "Recebemos o seu pedido. Os produtos ficam reservados enquanto aguardamos o pagamento.",
    "payment_confirmed": "O pagamento foi confirmado e o seu pedido já vai para separação.",
    "in_production": "O seu pedido está sendo preparado.",
    "ready_to_ship": "O seu pedido está pronto e será enviado (ou já pode ser retirado) em breve.",
    "shipped": "O seu pedido foi enviado.",
    "delivered": "O seu pedido foi entregue. Obrigado pela compra!",
    "canceled": "O seu pedido foi cancelado e os produtos reservados foram liberados.",
}


def _corpo(order, texto, extra=""):
    linhas = "\n".join(f"  - {i.quantity}x {i.product_name_snapshot}" for i in order.items.all())
    return (
        f"Olá, {order.user.name}!\n\n{texto}\n\n"
        f"Pedido #{order.id}\n{linhas}\nTotal: R$ {order.total_price}\n"
        f"{extra}\n"
        f"Acompanhe em: {url_da_loja('/pedidos')}\n\n"
        f"{nome_da_loja()}\n"
    )


def status_alterado(order, status):
    """Avisa o cliente sobre a nova situação do pedido (depois do commit)."""
    if status not in ASSUNTOS or not order.user.is_active:
        return

    def enviar():
        enviar_email(order.user.email, ASSUNTOS[status].format(id=order.id), _corpo(order, TEXTOS[status]))

    transaction.on_commit(enviar)


def codigo_de_rastreio(order, codigo):
    if not order.user.is_active:
        return

    def enviar():
        enviar_email(
            order.user.email,
            f"Código de rastreio do pedido #{order.id}",
            _corpo(order, "O seu pedido já tem código de rastreio.", f"\nCódigo de rastreio: {codigo}\n"),
        )

    transaction.on_commit(enviar)
