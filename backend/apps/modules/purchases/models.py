"""Solicitações de compra a fornecedores (RF068.3 a RF068.5). Ficam em TENANT_APPS.

A negociação e o pagamento acontecem FORA do sistema (WhatsApp); aqui a loja registra o
andamento. Ao finalizar, a quantidade recebida entra no estoque e vira conta a pagar.
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class PurchaseOrder(models.Model):
    AGUARDANDO = "pending"
    CONFIRMADO = "confirmed"
    EM_TRANSITO = "shipped"
    ENTREGUE = "delivered"
    FINALIZADO = "finished"
    CANCELADO = "canceled"
    STATUS_CHOICES = [
        (AGUARDANDO, _("Aguardando confirmação")),
        (CONFIRMADO, _("Confirmado")),
        (EM_TRANSITO, _("Em trânsito")),
        (ENTREGUE, _("Entregue")),
        (FINALIZADO, _("Finalizado")),
        (CANCELADO, _("Cancelado")),
    ]

    supplier = models.ForeignKey(
        "suppliers.Supplier", on_delete=models.PROTECT, related_name="purchase_orders", verbose_name=_("Fornecedor")
    )
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default=AGUARDANDO, db_index=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Solicitado por"),
    )
    notes = models.TextField(_("Observações"), blank=True)
    # Datas de cada etapa: usadas no cálculo do prazo médio do fornecedor (RF068.4)
    requested_at = models.DateTimeField(_("Solicitado em"), auto_now_add=True)
    confirmed_at = models.DateTimeField(_("Confirmado em"), null=True, blank=True)
    shipped_at = models.DateTimeField(_("Enviado em"), null=True, blank=True)
    delivered_at = models.DateTimeField(_("Entregue em"), null=True, blank=True)
    finished_at = models.DateTimeField(_("Finalizado em"), null=True, blank=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Solicitação de compra")
        verbose_name_plural = _("Solicitações de compra")
        ordering = ["-requested_at"]

    def __str__(self):
        return f"Compra #{self.id} - {self.supplier}"


class PurchaseOrderItem(models.Model):
    purchase_order = models.ForeignKey(
        PurchaseOrder, on_delete=models.CASCADE, related_name="items", verbose_name=_("Solicitação")
    )
    # Variação (cor/tamanho): é nela que fica o estoque
    product_variant = models.ForeignKey(
        "catalog.ProductVariant", on_delete=models.PROTECT, related_name="purchase_items", verbose_name=_("Variação")
    )
    quantity = models.PositiveIntegerField(_("Quantidade pedida"), validators=[MinValueValidator(1)])
    unit_cost = models.DecimalField(_("Custo unitário"), max_digits=10, decimal_places=2, null=True, blank=True)
    received_quantity = models.PositiveIntegerField(_("Quantidade recebida"), null=True, blank=True)

    class Meta:
        verbose_name = _("Item da solicitação")
        verbose_name_plural = _("Itens da solicitação")

    def __str__(self):
        return f"{self.quantity}x {self.product_variant}"
