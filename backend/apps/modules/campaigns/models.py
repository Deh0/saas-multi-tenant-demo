"""Campanhas de desconto automático (RF072). Ficam em TENANT_APPS.

Diferente do cupom, o cliente não digita nada: durante o período da campanha, os produtos
vinculados (diretamente ou pela coleção) já aparecem e são vendidos com o desconto.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Campanha(models.Model):
    PORCENTAGEM = "percentage"
    VALOR_FIXO = "fixed"
    TIPOS = [(PORCENTAGEM, _("Porcentagem")), (VALOR_FIXO, _("Valor fixo por unidade"))]

    name = models.CharField(_("Nome"), max_length=120)
    description = models.CharField(_("Descrição"), max_length=255, blank=True)
    discount_type = models.CharField(_("Tipo de desconto"), max_length=20, choices=TIPOS, default=PORCENTAGEM)
    discount_value = models.DecimalField(
        _("Desconto"), max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    start_at = models.DateTimeField(_("Início"), default=timezone.now)
    end_at = models.DateTimeField(_("Fim"))
    is_active = models.BooleanField(_("Ativa"), default=True)
    products = models.ManyToManyField(
        "catalog.Product", blank=True, related_name="campanhas", verbose_name=_("Produtos")
    )
    collections = models.ManyToManyField(
        "catalog.Collection", blank=True, related_name="campanhas", verbose_name=_("Coleções")
    )
    created_at = models.DateTimeField(_("Criada em"), auto_now_add=True)

    class Meta:
        verbose_name = _("Campanha")
        verbose_name_plural = _("Campanhas")
        ordering = ["-start_at"]

    def __str__(self):
        return self.name
