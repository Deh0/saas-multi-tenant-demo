"""Chamados de suporte entre as lojas e a plataforma (RF080).

App em SHARED_APPS: as tabelas ficam SÓ no schema público, porque a Bribatti Tech precisa ver
os chamados de todas as lojas num lugar só. Por isso, aqui SIM existe FK para Tenant, e toda
consulta feita a partir de uma loja filtra por ela (ver api/v1/support/views.py).

Os usuários são por loja (IDs se repetem entre schemas), então guardamos nome e e-mail de
quem escreveu, e não uma FK para o usuário.
"""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Chamado(models.Model):
    STATUS = [
        ("open", _("Aberto")),
        ("in_progress", _("Em atendimento")),
        ("waiting_store", _("Aguardando a loja")),
        ("closed", _("Encerrado")),
    ]
    CATEGORIAS = [
        ("duvida", _("Dúvida")),
        ("problema", _("Problema / erro")),
        ("financeiro", _("Financeiro / plano")),
        ("sugestao", _("Sugestão")),
        ("orcamento", _("Orçamento de funcionalidade")),
    ]
    SITUACAO_ORCAMENTO = [
        ("requested", _("Aguardando orçamento")),
        ("quoted", _("Orçado")),
        ("accepted", _("Aceito")),
        ("declined", _("Recusado")),
    ]

    tenant = models.ForeignKey(
        "tenants.Tenant", on_delete=models.CASCADE, related_name="chamados", verbose_name=_("Loja")
    )
    protocol = models.CharField(_("Protocolo"), max_length=20, unique=True, editable=False)
    subject = models.CharField(_("Assunto"), max_length=150)
    category = models.CharField(_("Categoria"), max_length=20, choices=CATEGORIAS, default="duvida")
    status = models.CharField(_("Status"), max_length=20, choices=STATUS, default="open", db_index=True)
    # RF081: orçamento de funcionalidade nova (preenchido pela plataforma no admin)
    quote_amount = models.DecimalField(_("Valor orçado (R$)"), max_digits=10, decimal_places=2, null=True, blank=True)
    quote_days = models.PositiveIntegerField(_("Prazo estimado (dias)"), null=True, blank=True)
    quote_status = models.CharField(_("Situação do orçamento"), max_length=20, choices=SITUACAO_ORCAMENTO, blank=True)
    opened_by_name = models.CharField(_("Aberto por"), max_length=255)
    opened_by_email = models.EmailField(_("E-mail de quem abriu"))
    created_at = models.DateTimeField(_("Aberto em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Chamado")
        verbose_name_plural = _("Chamados")
        ordering = ["-updated_at"]

    def save(self, *args, **kwargs):
        if not self.protocol:
            # RF080.1: protocolo automático, ex.: BT-2026-000123 (o número vem do id, então é único)
            super().save(*args, **kwargs)
            self.protocol = f"BT-{timezone.now():%Y}-{self.pk:06d}"
            kwargs = {"update_fields": ["protocol"]}
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.protocol} - {self.subject}"


class MensagemChamado(models.Model):
    LOJA = "store"
    PLATAFORMA = "platform"

    chamado = models.ForeignKey(Chamado, on_delete=models.CASCADE, related_name="mensagens", verbose_name=_("Chamado"))
    author_kind = models.CharField(
        _("Quem escreveu"),
        max_length=10,
        choices=[(LOJA, _("Loja")), (PLATAFORMA, _("Plataforma"))],
        default=PLATAFORMA,
    )
    author_name = models.CharField(_("Nome"), max_length=255, blank=True)
    text = models.TextField(_("Mensagem"), max_length=5000)
    created_at = models.DateTimeField(_("Enviada em"), auto_now_add=True)

    class Meta:
        verbose_name = _("Mensagem")
        verbose_name_plural = _("Mensagens")
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.get_author_kind_display()}: {self.text[:40]}"
