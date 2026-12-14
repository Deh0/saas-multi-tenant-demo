"""Avaliações de produtos (por loja: o app fica em TENANT_APPS).

- Só quem COMPROU avalia (há um pedido enviado/entregue com o produto): evita avaliação falsa.
- Uma avaliação por cliente e produto (pode editar, e volta para moderação).
- A loja modera ANTES de publicar. Moderação é para conteúdo ofensivo, dados pessoais ou
  spam, nunca para esconder críticas: ocultar só as avaliações negativas engana o consumidor
  (CDC art. 37) e pode render processo.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class Review(models.Model):
    PENDENTE = "pending"
    APROVADA = "approved"
    RECUSADA = "rejected"
    STATUS_CHOICES = [(PENDENTE, _("Aguardando moderação")), (APROVADA, _("Publicada")), (RECUSADA, _("Recusada"))]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews", verbose_name=_("Cliente")
    )
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.CASCADE, related_name="reviews", verbose_name=_("Produto")
    )
    # Pedido que comprova a compra
    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews",
        verbose_name=_("Pedido"),
    )
    rating = models.PositiveSmallIntegerField(_("Nota"), validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(_("Título"), max_length=100, blank=True)
    comment = models.TextField(_("Comentário"), max_length=2000, blank=True)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default=PENDENTE, db_index=True)
    # Resposta pública da loja (ex.: "Sentimos muito, entramos em contato")
    store_reply = models.TextField(_("Resposta da loja"), max_length=1000, blank=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Avaliação")
        verbose_name_plural = _("Avaliações")
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "product"], name="uma_avaliacao_por_cliente_e_produto")]

    def __str__(self):
        return f"{self.product} - {self.rating} estrela(s)"
