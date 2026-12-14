"""Controle financeiro da loja (RF066 e RF067). Fica em TENANT_APPS: cada loja tem o seu caixa.

Um único model de lançamento (`Lancamento`) cobre entradas, saídas e contas a pagar/receber:
- `paid_at` preenchido  -> o dinheiro já entrou/saiu (conta no fluxo de caixa);
- `paid_at` vazio       -> conta EM ABERTO, com vencimento em `due_date` (ex.: aluguel do mês que vem).
Assim "pagar uma conta" é só preencher a data de pagamento, e o histórico fica no mesmo lugar.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

RECEITA = "income"
DESPESA = "expense"
TIPOS = [(RECEITA, _("Entrada")), (DESPESA, _("Saída"))]


class CategoriaFinanceira(models.Model):
    name = models.CharField(_("Nome"), max_length=80)
    kind = models.CharField(_("Tipo"), max_length=10, choices=TIPOS)
    is_active = models.BooleanField(_("Ativa"), default=True)
    # Categorias usadas automaticamente pelo sistema (ex.: "Vendas"): não podem ser apagadas
    system_key = models.CharField(_("Chave do sistema"), max_length=30, blank=True, default="")

    class Meta:
        verbose_name = _("Categoria financeira")
        verbose_name_plural = _("Categorias financeiras")
        ordering = ["kind", "name"]
        constraints = [models.UniqueConstraint(fields=["name", "kind"], name="categoria_financeira_unica")]

    def __str__(self):
        return f"{self.name} ({self.get_kind_display()})"


class Lancamento(models.Model):
    kind = models.CharField(_("Tipo"), max_length=10, choices=TIPOS)
    category = models.ForeignKey(
        CategoriaFinanceira, on_delete=models.PROTECT, related_name="lancamentos", verbose_name=_("Categoria")
    )
    description = models.CharField(_("Descrição"), max_length=255)
    amount = models.DecimalField(
        _("Valor"), max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    due_date = models.DateField(_("Vencimento"), default=timezone.localdate)
    paid_at = models.DateField(_("Pago em"), null=True, blank=True)
    # Origem automática (venda, estorno, compra de fornecedor): evita lançar duas vezes
    source = models.CharField(_("Origem"), max_length=40, blank=True, default="")
    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lancamentos",
        verbose_name=_("Pedido"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Responsável"),
    )
    notes = models.TextField(_("Observações"), blank=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Lançamento financeiro")
        verbose_name_plural = _("Lançamentos financeiros")
        ordering = ["-due_date", "-id"]
        constraints = [
            # Uma venda gera no máximo uma entrada e um estorno (idempotência das integrações)
            models.UniqueConstraint(
                fields=["order", "source"], condition=~models.Q(source=""), name="lancamento_automatico_unico"
            )
        ]

    @property
    def status(self):
        if self.paid_at:
            return "paid"
        return "overdue" if self.due_date < timezone.localdate() else "open"

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount} - {self.description}"


class MetaDeVendas(models.Model):
    """Meta de faturamento do mês (RF045). `month` é sempre o dia 1º do mês."""

    month = models.DateField(_("Mês"), unique=True)
    amount = models.DecimalField(
        _("Meta (R$)"), max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )

    class Meta:
        verbose_name = _("Meta de vendas")
        verbose_name_plural = _("Metas de vendas")
        ordering = ["-month"]

    def __str__(self):
        return f"{self.month:%m/%Y}: R$ {self.amount}"
