from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _


class Stock(models.Model):
    product_variant = models.OneToOneField(
        "catalog.ProductVariant", on_delete=models.CASCADE,
        related_name="stock", verbose_name=_("Variação do Produto"),
    )
    quantity = models.PositiveIntegerField(_("Quantidade"), default=0)
    reserved_quantity = models.PositiveIntegerField(_("Quantidade Reservada"), default=0)
    minimum_quantity = models.PositiveIntegerField(_("Quantidade Mínima"), default=0)
    last_entry_at = models.DateTimeField(_("Última Entrada"), blank=True, null=True)
    last_exit_at = models.DateTimeField(_("Última Saída"), blank=True, null=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Estoque")
        verbose_name_plural = _("Estoques")
        constraints = [
            models.CheckConstraint(
                check=Q(reserved_quantity__lte=F("quantity")),
                name="reserved_lte_quantity",
            )
        ]

    @property
    def available_quantity(self):
        return self.quantity - self.reserved_quantity

    @property
    def is_below_minimum(self):
        return self.available_quantity <= self.minimum_quantity

    def __str__(self):
        return f"{self.product_variant} - {self.available_quantity} disponíveis"


class StockMovement(models.Model):
    MOVEMENT_TYPE_CHOICES = [
        ("entry", _("Entrada")),
        ("exit", _("Saída")),
        ("adjustment", _("Ajuste")),
        ("reservation", _("Reserva")),
        ("release", _("Liberação")),
    ]
    REFERENCE_TYPE_CHOICES = [
        ("order", _("Pedido")),
        ("purchase", _("Compra")),
        ("production", _("Produção")),
        ("manual_adjustment", _("Ajuste Manual")),
        ("return", _("Devolução")),
    ]

    stock = models.ForeignKey(
        Stock, on_delete=models.PROTECT, related_name="movements", verbose_name=_("Estoque")
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        related_name="stock_movements", verbose_name=_("Usuário"), null=True, blank=True,
    )
    movement_type = models.CharField(
        _("Tipo de Movimentação"), max_length=20, choices=MOVEMENT_TYPE_CHOICES
    )
    # Sempre positiva: o tipo da movimentação define se soma ou subtrai.
    quantity = models.PositiveIntegerField(_("Quantidade"))
    reason = models.CharField(_("Motivo"), max_length=255, null=True, blank=True)
    reference_type = models.CharField(
        _("Tipo de Referência"), max_length=50, choices=REFERENCE_TYPE_CHOICES,
        null=True, blank=True,
    )
    reference_id = models.CharField(_("ID da Referência"), max_length=50, null=True, blank=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)

    class Meta:
        verbose_name = _("Movimentação de Estoque")
        verbose_name_plural = _("Movimentações de Estoque")
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(check=Q(quantity__gt=0), name="movement_quantity_positive")
        ]

    def __str__(self):
        return f"{self.get_movement_type_display()} de {self.quantity} - {self.stock}"