"""Regras de negócio do estoque.

Toda alteração de quantidade passa por aqui e gera um StockMovement, para que
exista um histórico (auditoria) de quem mexeu, quanto e por quê.

Conceitos:
- O estoque é controlado por VARIAÇÃO do produto (cor/tamanho): cada
  ProductVariant tem exatamente um Stock (OneToOne).
- Produto sem cor/tamanho usa uma "variação padrão" (color e size vazios),
  criada automaticamente por `variacao_padrao()`.
- quantity: unidades fisicamente no estoque.
- reserved_quantity: unidades reservadas por pedidos ainda não pagos.
- disponível = quantity - reserved_quantity (o que ainda pode ser vendido).

As funções usam `select_for_update()` dentro de uma transação: isso trava a linha
do estoque até o fim da operação, evitando que duas compras simultâneas vendam a
mesma última unidade.
"""

from django.db import transaction
from django.utils import timezone

from apps.modules.catalog.models import ProductVariant

from .models import Stock, StockMovement


class EstoqueInsuficiente(Exception):
    """Lançada quando não há unidades disponíveis suficientes."""


def variacao_padrao(product):
    """Retorna (criando se preciso) a variação "sem cor e sem tamanho" do produto."""
    variante = product.variants.filter(color__isnull=True, size__isnull=True).order_by("id").first()
    if variante is None:
        # Obs.: no PostgreSQL, a UniqueConstraint (product, color, size) não impede
        # duas linhas com color/size NULL; por isso buscamos antes de criar.
        variante = ProductVariant.objects.create(product=product, sku=product.sku)
    return variante


def obter_estoque(variante, travar=False):
    """Retorna (criando se preciso) o estoque da variação."""
    if travar:
        stock = Stock.objects.select_for_update().filter(product_variant=variante).first()
        if stock is not None:
            return stock
    stock, _ = Stock.objects.get_or_create(product_variant=variante)
    return stock


def disponivel(stock):
    return stock.quantity - stock.reserved_quantity


def disponivel_da_variacao(variante):
    """Unidades que ainda podem ser vendidas (sem criar o estoque, se ele não existir)."""
    stock = Stock.objects.filter(product_variant=variante).first()
    return disponivel(stock) if stock else 0


def _nome(variante):
    return variante.product.name


@transaction.atomic
def movimentar(variante, tipo, quantidade, user=None, motivo=None, referencia_tipo=None, referencia_id=None):
    """Aplica uma movimentação ao estoque da variação e registra o histórico.

    tipo:
      - "entry": entrada de mercadoria (soma à quantidade)
      - "exit": saída manual (subtrai da quantidade disponível)
      - "adjustment": ajuste de inventário (define a quantidade exata contada)
      - "reservation": reserva para um pedido (não sai do estoque ainda)
      - "release": libera uma reserva (ex.: pedido cancelado)
    """
    if quantidade < 0 or (quantidade == 0 and tipo != "adjustment"):
        raise ValueError("A quantidade deve ser maior que zero.")

    stock = obter_estoque(variante, travar=True)
    disponivel_antes = disponivel(stock)
    quantidade_registrada = quantidade
    agora = timezone.now()

    if tipo == "entry":
        stock.quantity += quantidade
        stock.last_entry_at = agora
    elif tipo == "exit":
        if quantidade > disponivel(stock):
            raise EstoqueInsuficiente(f"Estoque insuficiente para '{_nome(variante)}'.")
        stock.quantity -= quantidade
        stock.last_exit_at = agora
    elif tipo == "adjustment":
        if quantidade < stock.reserved_quantity:
            raise EstoqueInsuficiente("A quantidade não pode ser menor que as unidades já reservadas.")
        # StockMovement.quantity é sempre positiva: registramos o tamanho da diferença.
        quantidade_registrada = abs(quantidade - stock.quantity)
        stock.quantity = quantidade
    elif tipo == "reservation":
        if quantidade > disponivel(stock):
            raise EstoqueInsuficiente(f"Estoque insuficiente para '{_nome(variante)}'.")
        stock.reserved_quantity += quantidade
    elif tipo == "release":
        stock.reserved_quantity = max(stock.reserved_quantity - quantidade, 0)
    else:
        raise ValueError(f"Tipo de movimentação inválido: {tipo}")

    stock.save()
    if quantidade_registrada > 0:  # ajuste sem diferença não gera histórico
        StockMovement.objects.create(
            stock=stock,
            user=user,
            movement_type=tipo,
            quantity=quantidade_registrada,
            reason=motivo,
            reference_type=referencia_tipo or "manual_adjustment",
            reference_id=str(referencia_id) if referencia_id is not None else None,
        )
    _avisar_se_atingiu_minimo(stock, disponivel_antes)
    return stock


def _avisar_se_atingiu_minimo(stock, disponivel_antes):
    """Avisa a equipe UMA vez, quando o disponível cruza o estoque mínimo (para repor a tempo)."""
    if stock.minimum_quantity <= 0:
        return  # a loja não definiu mínimo para este item
    agora = disponivel(stock)
    if disponivel_antes > stock.minimum_quantity >= agora:
        from apps.shared.core.emails import avisar_equipe

        nome = _nome(stock.product_variant)
        avisar_equipe(
            f"Estoque baixo: {nome}",
            f'O produto "{nome}" chegou ao estoque mínimo.\n\n'
            f"Disponível agora: {agora} (mínimo configurado: {stock.minimum_quantity}).\n"
            "Registre a entrada de mercadoria no painel da loja quando repor.\n",
            tipo="estoque_baixo",
        )


@transaction.atomic
def baixar_reserva(variante, quantidade, user=None, referencia_id=None):
    """Confirma a venda de unidades reservadas: saem do estoque e da reserva.

    Usado quando o pedido é pago.
    """
    stock = obter_estoque(variante, travar=True)
    disponivel_antes = disponivel(stock)
    stock.quantity -= quantidade
    stock.reserved_quantity = max(stock.reserved_quantity - quantidade, 0)
    stock.last_exit_at = timezone.now()
    stock.save()
    StockMovement.objects.create(
        stock=stock,
        user=user,
        movement_type="exit",
        quantity=quantidade,
        reason="Venda confirmada (pedido pago)",
        reference_type="order",
        reference_id=str(referencia_id) if referencia_id is not None else None,
    )
    _avisar_se_atingiu_minimo(stock, disponivel_antes)
    return stock
