from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class CartQuerySet(models.QuerySet):
    def com_ultima_atividade(self):
        """Anota `ultima_atividade`: adicionar ou alterar um item NÃO muda Cart.updated_at,
        então a atividade real é o mais recente entre o carrinho e os itens dele."""
        from django.db.models import Max
        from django.db.models.functions import Coalesce, Greatest

        return self.annotate(
            ultima_atividade=Greatest("updated_at", Coalesce(Max("items__updated_at"), "updated_at"))
        )


class Cart(models.Model):
    STATUS_CHOICES = [
        ("active", _("Ativo")),
        ("abandoned", _("Abandonado")),
        ("converted", _("Convertido em pedido")),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="carts", verbose_name=_("Usuário"),
    )
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    expires_at = models.DateTimeField(_("Expira em"), blank=True, null=True)
    # Lembrete de carrinho abandonado (só para quem aceitou marketing): no máximo um por carrinho
    reminder_sent_at = models.DateTimeField(_("Lembrete enviado em"), blank=True, null=True)

    objects = CartQuerySet.as_manager()
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Carrinho")
        verbose_name_plural = _("Carrinhos")
        constraints = [
            models.UniqueConstraint(
                fields=["user"], condition=Q(status="active"),
                name="one_active_cart_per_user",
            )
        ]

    def __str__(self):
        return f"Carrinho #{self.id}"


class CartItem(models.Model):
    cart = models.ForeignKey(
        Cart, on_delete=models.CASCADE, related_name="items", verbose_name=_("Carrinho")
    )
    product_variant = models.ForeignKey(
        "catalog.ProductVariant", on_delete=models.PROTECT,
        related_name="cart_items", verbose_name=_("Variação do Produto"),
    )
    quantity = models.PositiveIntegerField(
        _("Quantidade"), default=1, validators=[MinValueValidator(1)]
    )
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Item do carrinho")
        verbose_name_plural = _("Itens do carrinho")
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "product_variant"], name="one_item_per_variant_in_cart"
            )
        ]

    @property
    def unit_price(self):
        return self.product_variant.final_price

    @property
    def subtotal(self):
        return self.unit_price * self.quantity

    def __str__(self):
        return f"{self.product_variant.product.name} x{self.quantity}"


class Order(models.Model):
    STATUS_CHOICES = [
        ("awaiting_payment", _("Aguardando pagamento")),
        ("payment_confirmed", _("Pagamento confirmado")),
        ("in_production", _("Em produção")),
        ("ready_to_ship", _("Pronto para envio/retirada")),
        ("shipped", _("Enviado")),
        ("delivered", _("Entregue")),
        ("canceled", _("Cancelado")),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="orders", verbose_name=_("Usuário"),
    )
    delivery_address = models.ForeignKey(
        "users.Address", on_delete=models.SET_NULL, related_name="orders",
        verbose_name=_("Endereço de Entrega"), blank=True, null=True,
    )
    # Cópia do endereço no momento da compra: é o registro válido da entrega.
    delivery_address_snapshot = models.JSONField(_("Endereço (snapshot)"), default=dict)

    # Canal da venda: loja online ou balcão (PDV, RF051) e quem vendeu (RF051.1)
    CANAIS = [("online", _("Loja online")), ("balcao", _("Balcão"))]
    channel = models.CharField(_("Canal"), max_length=10, choices=CANAIS, default="online")
    sold_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="vendas_realizadas", verbose_name=_("Vendido por"),
    )

    # Cupom usado no pedido (o desconto concedido fica em discount_value e em CouponUsage)
    coupon = models.ForeignKey(
        "coupons.Coupon", on_delete=models.SET_NULL, related_name="orders",
        verbose_name=_("Cupom"), blank=True, null=True,
    )

    status = models.CharField(
        _("Status"), max_length=20, choices=STATUS_CHOICES, default="awaiting_payment"
    )
    subtotal_price = models.DecimalField(_("Preço Subtotal"), max_digits=10, decimal_places=2)
    freight_value = models.DecimalField(_("Valor do Frete"), max_digits=10, decimal_places=2, default=0)
    discount_value = models.DecimalField(_("Valor do Desconto"), max_digits=10, decimal_places=2, default=0)
    total_price = models.DecimalField(_("Preço Total"), max_digits=10, decimal_places=2)
    notes = models.TextField(_("Observações"), blank=True, null=True)
    delivery_deadline = models.DateField(_("Prazo de Entrega"), blank=True, null=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Pedido")
        verbose_name_plural = _("Pedidos")
        ordering = ["-created_at"]

    def __str__(self):
        return f"Pedido #{self.id} - {self.user.name} {self.user.surname}"


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="items", verbose_name=_("Pedido")
    )
    product_variant = models.ForeignKey(
        "catalog.ProductVariant", on_delete=models.PROTECT,
        related_name="order_items", verbose_name=_("Variação do Produto"),
    )
    quantity = models.PositiveIntegerField(
        _("Quantidade"), default=1, validators=[MinValueValidator(1)]
    )
    # Snapshots: não mudam se o produto for editado depois.
    unit_price = models.DecimalField(_("Preço Unitário"), max_digits=10, decimal_places=2)
    # Campanha que deu o preço deste item (para o desempenho da campanha, RF072.2)
    campaign = models.ForeignKey(
        "campaigns.Campanha", on_delete=models.SET_NULL, null=True, blank=True, related_name="itens_vendidos",
        verbose_name=_("Campanha"),
    )
    discount_value = models.DecimalField(_("Valor do Desconto"), max_digits=10, decimal_places=2, default=0)
    product_name_snapshot = models.CharField(_("Nome do Produto (Snapshot)"), max_length=255)
    variant_snapshot = models.CharField(
        _("Variação do Produto (Snapshot)"), max_length=255, blank=True, null=True
    )
    subtotal = models.DecimalField(_("Subtotal"), max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Item do pedido")
        verbose_name_plural = _("Itens do pedido")

    def __str__(self):
        return f"{self.product_name_snapshot} x{self.quantity}"


class OrderHistory(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="history", verbose_name=_("Pedido")
    )
    status = models.CharField(_("Status"), max_length=20, choices=Order.STATUS_CHOICES)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        related_name="order_changes", verbose_name=_("Alterado por"), blank=True, null=True,
    )
    created_at = models.DateTimeField(_("Alterado em"), auto_now_add=True)

    class Meta:
        verbose_name = _("Histórico do pedido")
        verbose_name_plural = _("Histórico dos pedidos")
        ordering = ["created_at"]

    def __str__(self):
        return f"Pedido #{self.order_id} - {self.status} em {self.created_at}"

class SolicitacaoDevolucao(models.Model):
    """Pedido de devolução, troca ou reembolso feito pelo CLIENTE (RF052).

    Prazos do Código de Defesa do Consumidor:
    - arrependimento: até 7 dias após o recebimento, sem justificativa (art. 49);
    - defeito: até 90 dias para produtos duráveis (art. 26, II).
    """

    ARREPENDIMENTO = "regret"
    DEFEITO = "defect"
    TROCA = "exchange"
    TIPOS = [(ARREPENDIMENTO, _("Arrependimento (7 dias)")), (DEFEITO, _("Produto com defeito")), (TROCA, _("Troca"))]
    STATUS = [
        ("pending", _("Em análise")),
        ("accepted", _("Aceita")),
        ("denied", _("Recusada")),
        ("done", _("Concluída")),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="devolucoes", verbose_name=_("Pedido"))
    kind = models.CharField(_("Tipo"), max_length=20, choices=TIPOS)
    reason = models.TextField(_("Motivo informado pelo cliente"), max_length=2000, blank=True)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS, default="pending", db_index=True)
    response = models.TextField(_("Resposta da loja"), max_length=2000, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        verbose_name=_("Analisado por"),
    )
    decided_at = models.DateTimeField(_("Analisado em"), null=True, blank=True)
    created_at = models.DateTimeField(_("Solicitado em"), auto_now_add=True)

    class Meta:
        verbose_name = _("Solicitação de devolução/troca")
        verbose_name_plural = _("Solicitações de devolução/troca")
        ordering = ["-created_at"]

    def __str__(self):
        return f"Pedido #{self.order_id} - {self.get_kind_display()}"
