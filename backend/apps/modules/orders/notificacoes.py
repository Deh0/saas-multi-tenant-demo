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
    "delivered": (
        "O seu pedido foi entregue. Obrigado pela compra!\n"
        "Gostou? Conte para outros clientes: avalie os produtos em Meus pedidos."
    ),
    "canceled": (
        "O seu pedido foi cancelado. Se o pagamento já tinha sido feito, o valor será devolvido "
        "pelo mesmo meio de pagamento (no cartão, o estorno pode levar até duas faturas)."
    ),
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


MARCADORES = ["cliente", "pedido", "loja", "total", "itens", "link"]


def preencher(texto, order):
    """Troca SÓ os marcadores conhecidos. Não usamos str.format: com ele, um texto escrito pela
    loja poderia acessar atributos internos do Python ({cliente.__class__...})."""
    valores = {
        "cliente": order.user.name,
        "pedido": f"#{order.id}",
        "loja": nome_da_loja(),
        "total": f"R$ {order.total_price}",
        "itens": "\n".join(f"  - {i.quantity}x {i.product_name_snapshot}" for i in order.items.all()),
        "link": url_da_loja("/pedidos"),
    }
    for chave, valor in valores.items():
        texto = texto.replace("{" + chave + "}", str(valor))
    return texto


def mensagem_do_status(order, status):
    """(assunto, corpo): o modelo personalizado da loja (RF087) ou o texto padrão."""
    from apps.modules.notifications.models import ModeloEmail

    modelo = ModeloEmail.objects.filter(event=status, is_active=True).first()
    if modelo is not None:
        return preencher(modelo.subject, order), preencher(modelo.body, order)
    return ASSUNTOS[status].format(id=order.id), _corpo(order, TEXTOS[status])


def status_alterado(order, status):
    """Avisa o cliente sobre a nova situação do pedido (depois do commit)."""
    if status not in ASSUNTOS or not order.user.is_active:
        return

    def enviar():
        assunto, corpo = mensagem_do_status(order, status)
        enviar_email(order.user.email, assunto, corpo)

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


def lembrar_carrinhos_abandonados(horas_parado=24, dias_maximo=7):
    """Um lembrete por carrinho esquecido, SÓ para quem aceitou receber marketing (LGPD art. 7º, I).

    Carrinho parado há mais de `horas_parado` (e há menos de `dias_maximo`, para não lembrar de
    carrinhos muito antigos), com itens e cliente ativo. Retorna quantos lembretes foram enviados.
    """
    from datetime import timedelta

    from django.utils import timezone

    from apps.shared.users.lgpd import aceita_marketing

    from .models import Cart

    agora = timezone.now()
    carrinhos = (
        Cart.objects.filter(status="active", reminder_sent_at__isnull=True, user__is_active=True, items__isnull=False)
        .com_ultima_atividade()
        .filter(
            ultima_atividade__lt=agora - timedelta(hours=horas_parado),
            ultima_atividade__gt=agora - timedelta(days=dias_maximo),
        )
        .select_related("user")
    )
    enviados = 0
    for cart in carrinhos:
        # .update(): marca o envio sem mexer em updated_at (que mede há quanto tempo está parado)
        Cart.objects.filter(pk=cart.pk).update(reminder_sent_at=agora)
        if not aceita_marketing(cart.user):
            continue  # sem consentimento, não enviamos (mas não verificamos de novo este carrinho)
        itens = "\n".join(
            f"  - {i.quantity}x {i.product_variant.product.name}"
            for i in cart.items.select_related("product_variant__product")
        )
        loja = nome_da_loja()
        enviar_email(
            cart.user.email,
            f"{loja}: você deixou itens no carrinho",
            f"Olá, {cart.user.name}!\n\nSeus produtos ainda estão no carrinho:\n{itens}\n\n"
            f"Para finalizar a compra: {url_da_loja('/carrinho')}\n\n"
            "Os preços e o estoque são confirmados no fechamento do pedido.\n\n"
            "Você recebe este e-mail porque aceitou receber ofertas. Para não receber mais, "
            f"desmarque a opção em Minha conta: {url_da_loja('/minha-conta')}\n",
        )
        enviados += 1
    return enviados
