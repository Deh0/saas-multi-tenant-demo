"""Regras dos cupons de desconto.

- O desconto é SEMPRE calculado no servidor, a partir do subtotal do carrinho
  (o navegador só informa o código).
- Os limites de uso são conferidos com o cupom travado (select_for_update) dentro da
  transação do checkout: dois clientes usando a última unidade ao mesmo tempo não
  conseguem passar do limite.
- Pedido cancelado devolve o uso: o cliente pode usar o cupom de novo.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Coupon, CouponUsage

CENTAVO = Decimal("0.01")
# Menor total de pedido que o Mercado Pago aceita cobrar (cupom de 100% não zera o pedido)
TOTAL_MINIMO = Decimal("1.00")


class CupomInvalido(Exception):
    """Mensagem pronta para mostrar ao cliente."""


def normalizar(codigo):
    return (codigo or "").strip().upper()


def validar(codigo, user, subtotal, travar=False):
    """Devolve o cupom se ele puder ser usado por este cliente nesta compra."""
    qs = Coupon.objects.select_for_update() if travar else Coupon.objects
    cupom = qs.filter(code=normalizar(codigo)).first()
    agora = timezone.now()
    # Mesma mensagem para "não existe" e "desativado": não revela cupons internos
    if cupom is None or not cupom.is_active:
        raise CupomInvalido("Cupom inválido.")
    if cupom.customer_id and (user is None or cupom.customer_id != user.pk):
        raise CupomInvalido("Cupom inválido.")  # cupom exclusivo de outro cliente
    if cupom.start_date and agora < cupom.start_date:
        raise CupomInvalido("Este cupom ainda não está valendo.")
    if cupom.end_date and agora > cupom.end_date:
        raise CupomInvalido("Este cupom expirou.")
    if cupom.usage_limit is not None and cupom.usage_count >= cupom.usage_limit:
        raise CupomInvalido("Este cupom já atingiu o limite de usos.")
    if cupom.usage_limit_per_user is not None and user is not None:
        usados = CouponUsage.objects.filter(coupon=cupom, user=user).count()
        if usados >= cupom.usage_limit_per_user:
            raise CupomInvalido("Você já usou este cupom.")
    if cupom.minimum_purchase_value and subtotal < cupom.minimum_purchase_value:
        raise CupomInvalido(f"Este cupom vale para compras a partir de R$ {cupom.minimum_purchase_value}.")
    return cupom


def calcular(cupom, subtotal, frete):
    """Retorna (desconto_nos_produtos, frete_cobrado)."""
    subtotal = Decimal(subtotal)
    frete = Decimal(frete)
    if cupom.discount_type == Coupon.FRETE_GRATIS:
        return Decimal("0.00"), Decimal("0.00")
    if cupom.discount_type == Coupon.PORCENTAGEM:
        desconto = (subtotal * cupom.discount_value / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        if cupom.max_discount_value is not None:
            desconto = min(desconto, cupom.max_discount_value)
    else:
        desconto = cupom.discount_value
    # Nunca mais que o valor dos produtos (o pedido não pode ficar negativo)
    return min(desconto, subtotal).quantize(CENTAVO), frete


def registrar_uso(cupom, user, order, desconto):
    CouponUsage.objects.create(
        coupon=cupom,
        user=user,
        order=order,
        discount_value=desconto,
        free_shipping=cupom.discount_type == Coupon.FRETE_GRATIS,
    )
    Coupon.objects.filter(pk=cupom.pk).update(usage_count=F("usage_count") + 1)


@transaction.atomic
def liberar_uso(order):
    """Pedido cancelado: o uso do cupom deixa de contar."""
    uso = CouponUsage.objects.filter(order=order).first()
    if uso is None:
        return
    Coupon.objects.filter(pk=uso.coupon_id, usage_count__gt=0).update(usage_count=F("usage_count") - 1)
    uso.delete()
