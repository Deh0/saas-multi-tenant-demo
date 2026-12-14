"""Notificações internas da equipe (RF078). Ficam em TENANT_APPS: cada loja tem as suas.

Uma linha por pessoa: cada um marca como lida as próprias notificações.
"""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Notificacao(models.Model):
    TIPOS = [
        ("novo_pedido", _("Novo pedido pago")),
        ("estoque_baixo", _("Estoque baixo")),
        ("pagamento_cancelado", _("Pagamento em pedido cancelado")),
        ("avaliacao_negativa", _("Avaliação negativa")),
        ("conta_vencendo", _("Conta a pagar vencendo")),
        ("compra_pendente", _("Compra sem resposta")),
        ("devolucao", _("Troca ou devolução")),
        ("producao_atrasada", _("Produção atrasada")),
        ("geral", _("Geral")),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificacoes", verbose_name=_("Para")
    )
    kind = models.CharField(_("Tipo"), max_length=30, choices=TIPOS, default="geral")
    title = models.CharField(_("Título"), max_length=200)
    message = models.TextField(_("Mensagem"), blank=True)
    link = models.CharField(_("Link"), max_length=200, blank=True)  # caminho no painel, ex.: "/painel"
    read_at = models.DateTimeField(_("Lida em"), null=True, blank=True)
    created_at = models.DateTimeField(_("Criada em"), auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("Notificação")
        verbose_name_plural = _("Notificações")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "read_at"])]

    def __str__(self):
        return self.title
