"""Produção própria (RF069 a RF071), para lojas que fabricam ou montam os produtos.
Fica em TENANT_APPS: cada loja tem as suas ordens (sem FK para Tenant).

Ao concluir uma ordem, a peça pronta ENTRA no estoque e a matéria-prima usada SAI.
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class TempoDeProducao(models.Model):
    """RF069: tempo médio para produzir o produto (usado para sugerir o prazo das ordens)."""

    product = models.OneToOneField(
        "catalog.Product", on_delete=models.CASCADE, related_name="tempo_de_producao", verbose_name=_("Produto")
    )
    days = models.PositiveSmallIntegerField(_("Dias para produzir"), validators=[MinValueValidator(1)])

    class Meta:
        verbose_name = _("Tempo de produção")
        verbose_name_plural = _("Tempos de produção")

    def __str__(self):
        return f"{self.product}: {self.days} dia(s)"


class OrdemDeProducao(models.Model):
    AGUARDANDO = "waiting"
    EM_PRODUCAO = "in_progress"
    CONCLUIDA = "done"
    CANCELADA = "canceled"
    STATUS_CHOICES = [
        (AGUARDANDO, _("Aguardando início")),
        (EM_PRODUCAO, _("Em produção")),
        (CONCLUIDA, _("Concluído")),
        (CANCELADA, _("Cancelado")),
    ]

    product_variant = models.ForeignKey(
        "catalog.ProductVariant", on_delete=models.PROTECT, related_name="ordens_de_producao", verbose_name=_("Peça")
    )
    quantity = models.PositiveIntegerField(_("Quantidade"), validators=[MinValueValidator(1)])
    start_date = models.DateField(_("Início"), default=timezone.localdate)
    due_date = models.DateField(_("Prazo de conclusão"))
    responsible = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Responsável"),
    )
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default=AGUARDANDO, db_index=True)
    produced_quantity = models.PositiveIntegerField(_("Quantidade produzida"), null=True, blank=True)
    finished_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Concluída por"),
    )
    finished_at = models.DateTimeField(_("Concluída em"), null=True, blank=True)
    notes = models.TextField(_("Observações"), blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Criada por"),
    )
    created_at = models.DateTimeField(_("Criada em"), auto_now_add=True)

    class Meta:
        verbose_name = _("Ordem de produção")
        verbose_name_plural = _("Ordens de produção")
        ordering = ["due_date", "id"]

    @property
    def atrasada(self):
        return self.status in (self.AGUARDANDO, self.EM_PRODUCAO) and self.due_date < timezone.localdate()

    @property
    def dias_de_atraso(self):
        return (timezone.localdate() - self.due_date).days if self.atrasada else 0

    @property
    def etapa_atual(self):
        return next((e for e in self.etapas.all() if e.done_at is None), None)

    @property
    def status_exibido(self):
        """RF070.1: "Atrasado" e "Em etapa X" são calculados (não ficam gravados)."""
        if self.atrasada:
            return "Atrasado"
        if self.status == self.EM_PRODUCAO:
            etapa = self.etapa_atual
            if etapa is not None and self.etapas.count() > 1:
                return f"Em etapa: {etapa.name}"
        return self.get_status_display()

    def __str__(self):
        return f"OP #{self.id} - {self.quantity}x {self.product_variant}"


class EtapaDeProducao(models.Model):
    """Sub-etapas (corte, costura, acabamento...), cada uma com responsável e prazo próprios."""

    ordem = models.ForeignKey(OrdemDeProducao, on_delete=models.CASCADE, related_name="etapas", verbose_name=_("Ordem"))
    name = models.CharField(_("Etapa"), max_length=80)
    sequence = models.PositiveSmallIntegerField(_("Ordem"), default=1)
    responsible = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Responsável"),
    )
    due_date = models.DateField(_("Prazo"), null=True, blank=True)
    done_at = models.DateTimeField(_("Concluída em"), null=True, blank=True)
    done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Concluída por"),
    )

    class Meta:
        verbose_name = _("Etapa de produção")
        verbose_name_plural = _("Etapas de produção")
        ordering = ["sequence", "id"]

    def __str__(self):
        return self.name


class MaterialDaOrdem(models.Model):
    """Matéria-prima consumida POR UNIDADE produzida (ex.: 0,5 kg de argila por caneca)."""

    ordem = models.ForeignKey(
        OrdemDeProducao, on_delete=models.CASCADE, related_name="materiais", verbose_name=_("Ordem")
    )
    product_variant = models.ForeignKey(
        "catalog.ProductVariant", on_delete=models.PROTECT, related_name="+", verbose_name=_("Matéria-prima")
    )
    quantity_per_unit = models.PositiveIntegerField(_("Quantidade por unidade"), validators=[MinValueValidator(1)])

    class Meta:
        verbose_name = _("Matéria-prima da ordem")
        verbose_name_plural = _("Matérias-primas da ordem")
