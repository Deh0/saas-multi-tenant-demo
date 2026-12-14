"""Fornecedores da loja (RF068). Ficam em TENANT_APPS: sem FK para Tenant (o schema isola).

Os fornecedores são cadastros internos: eles NÃO acessam o sistema.
"""

from django.db import models
from django.utils.translation import gettext_lazy as _


class Supplier(models.Model):
    name = models.CharField(_("Nome"), max_length=255)
    document = models.CharField(_("CNPJ/CPF"), max_length=18, blank=True)
    whatsapp = models.CharField(_("Telefone/WhatsApp"), max_length=20, blank=True)
    email = models.EmailField(_("E-mail"), blank=True)
    address = models.CharField(_("Endereço"), max_length=255, blank=True)
    # Prazo informado pelo fornecedor; o prazo REAL é calculado pelo histórico (purchases.services)
    declared_lead_time_days = models.PositiveIntegerField(_("Prazo de entrega informado (dias)"), null=True, blank=True)
    notes = models.TextField(_("Observações"), blank=True)
    is_active = models.BooleanField(_("Ativo"), default=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Fornecedor")
        verbose_name_plural = _("Fornecedores")
        ordering = ["name"]

    def __str__(self):
        return self.name


class SupplierProduct(models.Model):
    """Produto que o fornecedor oferece (RF068.2), com o custo combinado."""

    supplier = models.ForeignKey(
        Supplier, on_delete=models.CASCADE, related_name="products", verbose_name=_("Fornecedor")
    )
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.CASCADE, related_name="supplier_links", verbose_name=_("Produto")
    )
    unit_cost = models.DecimalField(_("Custo unitário"), max_digits=10, decimal_places=2, null=True, blank=True)
    is_primary = models.BooleanField(_("Fornecedor principal"), default=False)

    class Meta:
        verbose_name = _("Produto do fornecedor")
        verbose_name_plural = _("Produtos dos fornecedores")
        constraints = [models.UniqueConstraint(fields=["supplier", "product"], name="produto_unico_por_fornecedor")]

    def __str__(self):
        return f"{self.supplier} - {self.product}"
