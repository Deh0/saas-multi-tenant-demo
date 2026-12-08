"""Regras de negócio do estoque.

Toda alteração de quantidade passa por aqui e gera um StockMovement, para que
exista um histórico (auditoria) de quem mexeu, quanto e por quê.

Conceitos:
- quantity: unidades fisicamente no estoque.
- reserved_quantity: unidades reservadas por pedidos ainda não pagos.
- disponível = quantity - reserved_quantity (o que ainda pode ser vendido).

As funções usam `select_for_update()` dentro de uma transação: isso trava a linha
do estoque até o fim da operação, evitando que duas compras simultâneas vendam a
mesma última unidade.
"""

from django.db import transaction

from .models import Stock, StockMovement


class EstoqueInsuficiente(Exception):
    """Lançada quando não há unidades disponíveis suficientes."""


def obter_estoque(product, travar=False):
    """Retorna (criando se preciso) o estoque do produto, sem variação."""
    qs = Stock.objects.filter(product=product, product_variant__isnull=True)
    if travar:
        qs = qs.select_for_update()
    stock = qs.first()
    if stock is None:
        # Obs.: em PostgreSQL, unique_together com campo NULL (product_variant) não
        # impede duplicatas; por isso buscamos antes de criar.
        stock = Stock.objects.create(tenant=product.tenant, product=product, quantity=0)
    return stock


def disponivel(stock):
    return stock.quantity - stock.reserved_quantity


@transaction.atomic
def movimentar(product, tipo, quantidade, user=None, motivo=None, referencia_tipo=None, referencia_id=None):
    """Aplica uma movimentação ao estoque do produto e registra o histórico.

    tipo:
      - "entry": entrada de mercadoria (soma à quantidade)
      - "exit": saída manual (subtrai da quantidade disponível)
      - "adjustment": ajuste de inventário (define a quantidade exata contada)
      - "reservation": reserva para um pedido (não sai do estoque ainda)
      - "release": libera uma reserva (ex.: pedido cancelado)
    """
    if quantidade < 0 or (quantidade == 0 and tipo != "adjustment"):
        raise ValueError("A quantidade deve ser maior que zero.")

    stock = obter_estoque(product, travar=True)
    quantidade_registrada = quantidade

    if tipo == "entry":
        stock.quantity += quantidade
    elif tipo == "exit":
        if quantidade > disponivel(stock):
            raise EstoqueInsuficiente(f"Estoque insuficiente para '{product.name}'.")
        stock.quantity -= quantidade
    elif tipo == "adjustment":
        if quantidade < stock.reserved_quantity:
            raise EstoqueInsuficiente("A quantidade não pode ser menor que as unidades já reservadas.")
        quantidade_registrada = quantidade - stock.quantity  # registra a diferença
        stock.quantity = quantidade
    elif tipo == "reservation":
        if quantidade > disponivel(stock):
            raise EstoqueInsuficiente(f"Estoque insuficiente para '{product.name}'.")
        stock.reserved_quantity += quantidade
    elif tipo == "release":
        stock.reserved_quantity = max(stock.reserved_quantity - quantidade, 0)
    else:
        raise ValueError(f"Tipo de movimentação inválido: {tipo}")

    stock.save(update_fields=["quantity", "reserved_quantity", "updated_at"])
    StockMovement.objects.create(
        tenant=stock.tenant,
        stock=stock,
        user=user,
        movement_type=tipo,
        quantity=quantidade_registrada,
        reason=motivo,
        reference_type=referencia_tipo or "manual_adjustment",
        reference_id=str(referencia_id) if referencia_id is not None else None,
    )
    return stock


@transaction.atomic
def baixar_reserva(product, quantidade, user=None, referencia_id=None):
    """Confirma a venda de unidades reservadas: saem do estoque e da reserva.

    Usado quando o pedido é pago.
    """
    stock = obter_estoque(product, travar=True)
    stock.quantity -= quantidade
    stock.reserved_quantity = max(stock.reserved_quantity - quantidade, 0)
    stock.save(update_fields=["quantity", "reserved_quantity", "updated_at"])
    StockMovement.objects.create(
        tenant=stock.tenant,
        stock=stock,
        user=user,
        movement_type="exit",
        quantity=quantidade,
        reason="Venda confirmada (pedido pago)",
        reference_type="order",
        reference_id=str(referencia_id) if referencia_id is not None else None,
    )
    return stock
