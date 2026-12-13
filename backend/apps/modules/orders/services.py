"""Regras de negócio do carrinho e dos pedidos.

Fluxo do MVP (sem pagamento real):

    carrinho -> checkout -> pedido "aguardando pagamento" (estoque RESERVADO)
                                 |-> "pago"      (a reserva vira saída de estoque)
                                 |-> "cancelado" (a reserva é liberada)

Cada mudança de status é registrada em OrderHistory.
O carrinho e os pedidos ficam no schema da loja, então cada loja tem os seus.
"""

from decimal import Decimal

from django.db import transaction

from apps.modules.inventory import services as estoque
from apps.modules.shipping import services as frete
from apps.modules.shipping.models import Shipping
from apps.shared.users.models import Address

from .models import Cart, CartItem, Order, OrderHistory, OrderItem

AGUARDANDO_PAGAMENTO = "awaiting_payment"
PAGO = "paid"
CANCELADO = "cancelled"


class RegraDeNegocio(Exception):
    """Erro de regra de negócio, com mensagem para mostrar ao usuário."""


# ---------------------------------------------------------------- carrinho


def obter_carrinho(user):
    """Retorna o carrinho ativo do usuário, criando um se ainda não existir."""
    cart = Cart.objects.filter(user=user, status="active").order_by("-id").first()
    return cart or Cart.objects.create(user=user, status="active")


def _validar_produto(product, quantidade):
    if product.status != "active":
        raise RegraDeNegocio(f"O produto '{product.name}' não está disponível.")
    if quantidade < 1:
        raise RegraDeNegocio("A quantidade deve ser pelo menos 1.")
    disponivel = estoque.disponivel(estoque.obter_estoque(product))
    if quantidade > disponivel:
        raise RegraDeNegocio(f"Só há {disponivel} unidade(s) de '{product.name}' disponível(is).")


def adicionar_item(user, product, quantidade=1):
    """Adiciona um produto ao carrinho (se já estiver lá, soma a quantidade)."""
    cart = obter_carrinho(user)
    item = cart.items.filter(product=product, product_variant__isnull=True).first()
    nova_quantidade = (item.quantity if item else 0) + quantidade
    _validar_produto(product, nova_quantidade)
    if item is None:
        item = CartItem(cart=cart, product=product)
    item.quantity = nova_quantidade
    item.unit_price = product.price  # preço atual; é congelado no pedido, no checkout
    item.subtotal = item.unit_price * item.quantity
    item.save()
    return item


def alterar_quantidade(item, quantidade):
    _validar_produto(item.product, quantidade)
    item.quantity = quantidade
    item.unit_price = item.product.price
    item.subtotal = item.unit_price * quantidade
    item.save()
    return item


def total_do_carrinho(cart):
    return sum((item.subtotal for item in cart.items.all()), Decimal("0.00"))


# ---------------------------------------------------------------- pedidos


def _registrar_historico(order, status):
    OrderHistory.objects.create(order=order, status=status)


def cotar_frete(tenant, user, cep):
    """Cota o frete dos itens do carrinho para o CEP informado."""
    itens = [(i.product, i.quantity) for i in obter_carrinho(user).items.select_related("product")]
    if not itens:
        raise RegraDeNegocio("O carrinho está vazio.")
    try:
        return frete.cotar(tenant, cep, itens)
    except frete.ErroFrete as erro:
        raise RegraDeNegocio(str(erro)) from erro


@transaction.atomic
def finalizar_compra(user, tenant=None, endereco=None, servico_frete=None):
    """Transforma o carrinho em pedido e reserva o estoque.

    endereco: dict com cep, street, number, complement, district, city, state.
    servico_frete: ID do serviço escolhido na cotação (obrigatório se a loja usa o Melhor Envio).

    Tudo acontece em uma transação: se algum produto não tiver estoque, nada é
    gravado (nem o pedido, nem as reservas dos outros itens).
    """
    cart = obter_carrinho(user)
    itens = list(cart.items.select_related("product").order_by("id"))
    if not itens:
        raise RegraDeNegocio("O carrinho está vazio.")

    subtotal = Decimal("0.00")
    for item in itens:
        if item.product.status != "active":
            raise RegraDeNegocio(f"O produto '{item.product.name}' não está mais disponível.")
        subtotal += item.product.price * item.quantity

    # Frete: se a loja usa o Melhor Envio, o endereço e o serviço são obrigatórios e o
    # preço é cotado de novo aqui (nunca confiamos no preço enviado pelo navegador).
    opcao_frete = None
    if tenant is not None and frete.configuracao(tenant) is not None:
        if not endereco or not servico_frete:
            raise RegraDeNegocio("Informe o endereço de entrega e escolha uma opção de frete.")
        try:
            opcao_frete = frete.cotacao_do_servico(
                tenant, endereco["cep"], [(i.product, i.quantity) for i in itens], servico_frete
            )
        except frete.ErroFrete as erro:
            raise RegraDeNegocio(str(erro)) from erro

    endereco_entrega = None
    if endereco:
        endereco_entrega = Address.objects.create(user=user, address_type="delivery", **endereco)

    valor_frete = Decimal(opcao_frete["price"]) if opcao_frete else Decimal("0.00")
    desconto = Decimal("0.00")  # cupons ficam para depois
    order = Order.objects.create(
        user=user,
        delivery_address=endereco_entrega,
        status=AGUARDANDO_PAGAMENTO,
        subtotal_price=subtotal,
        freight_value=valor_frete,
        discount_value=desconto,
        total_price=subtotal + valor_frete - desconto,
    )
    if opcao_frete:
        Shipping.objects.create(
            order=order,
            shipping_method=f"{opcao_frete['company']} {opcao_frete['name']}".strip(),
            carrier=opcao_frete["company"],
            service_id=opcao_frete["id"],
            price=valor_frete,
            delivery_days=opcao_frete["delivery_days"],
        )

    for item in itens:
        try:
            estoque.movimentar(
                item.product,
                "reservation",
                item.quantity,
                user=user,
                motivo="Reserva para pedido",
                referencia_tipo="order",
                referencia_id=order.id,
            )
        except estoque.EstoqueInsuficiente as erro:
            raise RegraDeNegocio(str(erro)) from erro
        OrderItem.objects.create(
            order=order,
            product=item.product,
            quantity=item.quantity,
            unit_price=item.product.price,
            discount_value=Decimal("0.00"),
            # "snapshot": guarda o nome como estava na compra, mesmo que o produto mude depois
            product_name_snapshot=item.product.name,
            subtotal=item.product.price * item.quantity,
        )

    cart.status = "converted"
    cart.save(update_fields=["status", "updated_at"])
    _registrar_historico(order, AGUARDANDO_PAGAMENTO)
    return order


@transaction.atomic
def cancelar_pedido(order, user=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != AGUARDANDO_PAGAMENTO:
        raise RegraDeNegocio("Só é possível cancelar pedidos que aguardam pagamento.")
    for item in order.items.select_related("product"):
        estoque.movimentar(
            item.product,
            "release",
            item.quantity,
            user=user,
            motivo="Pedido cancelado",
            referencia_tipo="order",
            referencia_id=order.id,
        )
    order.status = CANCELADO
    order.save(update_fields=["status", "updated_at"])
    _registrar_historico(order, CANCELADO)
    return order


@transaction.atomic
def marcar_como_pago(order, user=None):
    """Confirma o pagamento (no MVP, feito manualmente pela equipe da loja)."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != AGUARDANDO_PAGAMENTO:
        raise RegraDeNegocio("Só é possível confirmar pagamento de pedidos que aguardam pagamento.")
    for item in order.items.select_related("product"):
        estoque.baixar_reserva(item.product, item.quantity, user=user, referencia_id=order.id)
    order.status = PAGO
    order.save(update_fields=["status", "updated_at"])
    _registrar_historico(order, PAGO)
    return order
