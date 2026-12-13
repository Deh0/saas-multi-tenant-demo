from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class Payment(models.Model):
    METHOD_CHOICES = [
        ("credit_card", _("Cartão de crédito")),
        ("debit_card", _("Cartão de débito")),
        ("pix", _("PIX")),
        ("boleto", _("Boleto")),
    ]
    STATUS_CHOICES = [
        ("pending", _("Pendente")),
        ("approved", _("Aprovado")),
        ("rejected", _("Recusado")),
        ("canceled", _("Cancelado")),
        ("refunded", _("Estornado")),
    ]

    order = models.ForeignKey(
        "orders.Order", on_delete=models.PROTECT,
        related_name="payments", verbose_name=_("Pedido"),
    )
    gateway = models.CharField(_("Gateway"), max_length=30, default="mercadopago")
    external_id = models.CharField(_("ID no Gateway"), max_length=100, blank=True, default="")
    payment_method = models.CharField(_("Método de Pagamento"), max_length=20, choices=METHOD_CHOICES)
    amount = models.DecimalField(
        _("Valor"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    installments = models.PositiveSmallIntegerField(_("Parcelas"), default=1)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="pending")
    raw_response = models.JSONField(_("Última resposta do gateway"), default=dict, blank=True)
    paid_at = models.DateTimeField(_("Pago em"), blank=True, null=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Pagamento")
        verbose_name_plural = _("Pagamentos")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["gateway", "external_id"],
                condition=~Q(external_id=""),
                name="unique_payment_per_gateway",
            )
        ]

    def __str__(self):
        return f"Pagamento #{self.id} - {self.get_payment_method_display()} - {self.amount}"


class PaymentAttempt(models.Model):
    STATUS_CHOICES = [
        ("pending", _("Pendente")),
        ("success", _("Sucesso")),
        ("failed", _("Falhou")),
    ]

    payment = models.ForeignKey(
        Payment, on_delete=models.CASCADE, related_name="attempts", verbose_name=_("Pagamento")
    )
    attempt_number = models.PositiveIntegerField(_("Número da Tentativa"), default=1)
    external_id = models.CharField(_("ID no Gateway"), max_length=100, blank=True, default="")
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="pending")
    error_message = models.TextField(_("Mensagem de Erro"), blank=True, null=True)
    raw_response = models.JSONField(_("Resposta do gateway"), default=dict, blank=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Tentativa de pagamento")
        verbose_name_plural = _("Tentativas de pagamento")
        ordering = ["attempt_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["payment", "attempt_number"], name="unique_attempt_number_per_payment"
            )
        ]

    def __str__(self):
        return f"Tentativa #{self.attempt_number} - {self.get_status_display()}"