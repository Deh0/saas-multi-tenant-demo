from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class Invoice(models.Model):
    STATUS_CHOICES = [
        ("processing", _("Processando")),
        ("authorized", _("Autorizada")),
        ("rejected", _("Rejeitada")),
        ("canceled", _("Cancelada")),
    ]
    DOCUMENT_TYPE_CHOICES = [
        ("nfe", _("NF-e")),
        ("nfce", _("NFC-e")),
    ]

    order = models.ForeignKey(
        "orders.Order", on_delete=models.PROTECT,
        related_name="invoices", verbose_name=_("Pedido"),
    )
    # Identificador que você envia ao Focus NFe em cada emissão.
    reference = models.CharField(_("Referência"), max_length=100, unique=True)
    document_type = models.CharField(
        _("Tipo de Documento"), max_length=10, choices=DOCUMENT_TYPE_CHOICES, default="nfe"
    )
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="processing")

    invoice_number = models.CharField(_("Número da Nota"), max_length=100, blank=True, default="")
    series = models.CharField(_("Série"), max_length=5, blank=True, default="")
    amount = models.DecimalField(
        _("Valor"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    issued_date = models.DateField(_("Data de Emissão"), blank=True, null=True)

    access_key = models.CharField(_("Chave de Acesso"), max_length=255, blank=True, default="")
    danfe_url = models.URLField(_("URL da DANFE"), blank=True, null=True)
    xml_url = models.URLField(_("URL do XML"), blank=True, null=True)
    sefaz_protocol = models.CharField(_("Protocolo SEFAZ"), max_length=255, blank=True, default="")
    rejection_reason = models.TextField(_("Motivo de Rejeição"), blank=True, null=True)

    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Nota Fiscal")
        verbose_name_plural = _("Notas Fiscais")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["access_key"], condition=~Q(access_key=""),
                name="unique_invoice_access_key",
            )
        ]

    def __str__(self):
        return f"Nota {self.invoice_number or self.reference} - {self.get_status_display()}"


class FiscalInformation(models.Model):
    """Dados fiscais do emitente. Uma linha por loja (schema)."""

    TAX_REGIME_CHOICES = [
        ("simples_nacional", _("Simples Nacional")),
        ("lucro_presumido", _("Lucro Presumido")),
        ("lucro_real", _("Lucro Real")),
        ("microempreendedor_individual", _("Microempreendedor Individual (MEI)")),
    ]
    ENVIRONMENT_CHOICES = [
        ("homologation", _("Homologação")),
        ("production", _("Produção")),
    ]

    cnpj = models.CharField(_("CNPJ"), max_length=18)
    legal_name = models.CharField(_("Razão Social"), max_length=255)
    trade_name = models.CharField(_("Nome Fantasia"), max_length=255, blank=True, default="")
    state_registration = models.CharField(_("Inscrição Estadual"), max_length=20, blank=True, default="")
    municipal_registration = models.CharField(_("Inscrição Municipal"), max_length=20, blank=True, default="")
    tax_regime = models.CharField(
        _("Regime Tributário"), max_length=50, choices=TAX_REGIME_CHOICES, default="simples_nacional"
    )
    cnae = models.CharField(_("CNAE"), max_length=20)

    # Endereço do emitente (obrigatório na nota)
    cep = models.CharField(_("CEP"), max_length=9)
    street = models.CharField(_("Logradouro"), max_length=255)
    number = models.CharField(_("Número"), max_length=20)
    complement = models.CharField(_("Complemento"), max_length=255, blank=True, default="")
    district = models.CharField(_("Bairro"), max_length=255)
    city = models.CharField(_("Cidade"), max_length=100)
    state = models.CharField(_("Estado"), max_length=2)

    environment = models.CharField(
        _("Ambiente"), max_length=20, choices=ENVIRONMENT_CHOICES, default="homologation"
    )
    is_active = models.BooleanField(_("Ativo"), default=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Informação Fiscal")
        verbose_name_plural = _("Informações Fiscais")

    def __str__(self):
        return f"{self.legal_name} ({self.cnpj})"


class DigitalCertificate(models.Model):
    """Só metadados. O arquivo e a senha ficam com o provedor de emissão."""

    STATUS_CHOICES = [
        ("active", _("Ativo")),
        ("expired", _("Expirado")),
        ("revoked", _("Revogado")),
        ("inactive", _("Inativo")),
    ]

    certificate_name = models.CharField(_("Nome do Certificado"), max_length=255)
    expiration_date = models.DateField(_("Data de Expiração"))
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Certificado Digital")
        verbose_name_plural = _("Certificados Digitais")

    def __str__(self):
        return f"{self.certificate_name} (vence em {self.expiration_date})"