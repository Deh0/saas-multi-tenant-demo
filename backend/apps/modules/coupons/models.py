"""Cupons de desconto da loja.

O app fica em TENANT_APPS: cada loja tem a própria tabela de cupons, no schema dela.
Por isso NÃO há FK para Tenant (o isolamento vem do schema) e o código do cupom é único
dentro da loja: duas lojas podem ter, cada uma, o seu cupom "BEMVINDO".
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class Coupon(models.Model):
    PORCENTAGEM = "percentage"
    VALOR_FIXO = "fixed"
    FRETE_GRATIS = "free_shipping"
    DISCOUNT_TYPES = [
        (PORCENTAGEM, _("Porcentagem")),
        (VALOR_FIXO, _("Valor fixo")),
        (FRETE_GRATIS, _("Frete grátis")),
    ]

    # Guardado sempre em MAIÚSCULAS: "bemvindo" e "BEMVINDO" são o mesmo cupom
    code = models.CharField(_("Código"), max_length=50, unique=True)
    description = models.CharField(_("Descrição"), max_length=255, blank=True)
    discount_type = models.CharField(_("Tipo de desconto"), max_length=20, choices=DISCOUNT_TYPES, default=PORCENTAGEM)
    # Porcentagem (ex.: 10 = 10%) ou valor em R$. Ignorado no frete grátis.
    discount_value = models.DecimalField(
        _("Valor do desconto"), max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    # Teto do desconto em R$ para cupons de porcentagem (ex.: 20% limitado a R$ 50)
    max_discount_value = models.DecimalField(
        _("Desconto máximo"), max_digits=10, decimal_places=2, null=True, blank=True
    )
    minimum_purchase_value = models.DecimalField(
        _("Valor mínimo da compra"), max_digits=10, decimal_places=2, null=True, blank=True
    )
    usage_limit = models.PositiveIntegerField(_("Limite total de usos"), null=True, blank=True)
    usage_limit_per_user = models.PositiveIntegerField(
        _("Limite de usos por cliente"), null=True, blank=True, default=1
    )
    usage_count = models.PositiveIntegerField(_("Usos"), default=0)
    start_date = models.DateTimeField(_("Início"), null=True, blank=True)
    end_date = models.DateTimeField(_("Fim"), null=True, blank=True)
    is_active = models.BooleanField(_("Ativo"), default=True)
    # Cupom exclusivo de um cliente (aplicado manualmente pela equipe, RF064.4): só ele consegue usar
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="cupons_exclusivos",
        verbose_name=_("Exclusivo do cliente"),
    )
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Cupom")
        verbose_name_plural = _("Cupons")
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class CouponUsage(models.Model):
    """Cada pedido que usou um cupom. Se o pedido for cancelado, o uso é desfeito."""

    coupon = models.ForeignKey(Coupon, on_delete=models.PROTECT, related_name="usages", verbose_name=_("Cupom"))
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="coupon_usages", verbose_name=_("Cliente")
    )
    order = models.OneToOneField(
        "orders.Order", on_delete=models.CASCADE, related_name="coupon_usage", verbose_name=_("Pedido")
    )
    discount_value = models.DecimalField(_("Desconto concedido"), max_digits=10, decimal_places=2)
    free_shipping = models.BooleanField(_("Frete grátis"), default=False)
    created_at = models.DateTimeField(_("Usado em"), auto_now_add=True)

    class Meta:
        verbose_name = _("Uso de cupom")
        verbose_name_plural = _("Usos de cupons")

    def __str__(self):
        return f"{self.coupon.code} - pedido #{self.order_id}"
