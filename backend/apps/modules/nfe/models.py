from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.shared.core.fields import EncryptedTextField

class Invoice(models.Model):
    order = models.ForeignKey(
        "orders.Order", 
        on_delete=models.CASCADE,
        related_name="invoices",
        verbose_name=_("Pedido")
    )
    # Referência única da nota na Focus NFe (usada para consultar e cancelar)
    focus_ref = models.CharField(_("Referência na Focus NFe"), max_length=64, unique=True, blank=True, null=True)
    invoice_number = models.CharField(_("Número da NF-e"), max_length=100, blank=True)
    series = models.CharField(_("Série"), max_length=10, blank=True, null=True)
    amount = models.DecimalField(_("Valor"), max_digits=10, decimal_places=2)
    issued_date = models.DateField(_("Data de Emissão"), blank=True, null=True)
    due_date = models.DateField(_("Data de Vencimento"), blank=True, null=True)
    # Status no padrão da Focus NFe: processando_autorizacao, autorizado, erro_autorizacao, cancelado...
    status = models.CharField(_("Status"), max_length=30, default="pending")

    access_key = models.CharField(_("Chave de Acesso"), max_length=255, blank=True, null=True)
    danfe_url = models.URLField(_("URL da DANFE"), max_length=500, blank=True, null=True)
    xml_url = models.URLField(_("URL do XML"), max_length=500, blank=True, null=True)
    sefaz_protocol = models.CharField(_("Protocolo SEFAZ"), max_length=255, blank=True, null=True)
    rejection_reason = models.TextField(_("Motivo de Rejeição"), blank=True, null=True)

    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    def __str__(self):
        return f"Fatura #{self.invoice_number} - {self.amount} - {self.status}"

class DigitalCertificate(models.Model):
    tenant = models.OneToOneField(
        'tenants.Tenant',
        on_delete=models.CASCADE,
        related_name='digital_certificate',
        verbose_name=_('Tenant')
    )
    certificate_name = models.CharField(_("Nome do Certificado"), max_length=255)
    certificate_file = models.FileField(_("Arquivo do Certificado"), upload_to='certificates/')
    certificate_password = models.CharField(_("Senha do Certificado"), max_length=255)
    expiration_date = models.DateField(_("Data de Expiração"))

    STATUS_CHOICES = [
        ('active', _("Ativo")),
        ('expired', _("Expirado")),
        ('revoked', _("Revogado")),
        ('inactive', _("Inativo")),
    ]
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default='active')
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    def __str__(self):
        return self.certificate_name
    
class FiscalInformation(models.Model):
    tenant = models.OneToOneField(
        'tenants.Tenant',
        on_delete=models.CASCADE,
        related_name='fiscal_information',
        verbose_name=_('Tenant')
    )
    cnpj = models.CharField(_("CNPJ"), max_length=18)
    state_registration = models.CharField(_("Inscrição Estadual"), max_length=20)
    municipal_registration = models.CharField(_("Inscrição Municipal"), max_length=20, blank=True)

    TAX_REGIME_CHOICES = [
        ('simples_nacional', _("Simples Nacional")),
        ('lucro_presumido', _("Lucro Presumido")),
        ('lucro_real', _("Lucro Real")),
        ('microempreendedor_individual', _("Microempreendedor Individual (MEI)")),
    ]
    tax_regime = models.CharField(_("Regime Tributário"), max_length=50, choices=TAX_REGIME_CHOICES, default='simples_nacional')
    cnae = models.CharField(_("CNAE"), max_length=20, blank=True)
    legal_name = models.CharField(_("Razão Social"), max_length=255)
    trade_name = models.CharField(_("Nome Fantasia"), max_length=255)
    status = models.BooleanField(_("Status"), default=True)

    # UF do emitente: define se a venda é dentro do estado (CFOP 5xxx) ou para fora (6xxx)
    state = models.CharField(_("UF do emitente"), max_length=2, blank=True)
    # Integração com a Focus NFe. Os demais dados do emitente (endereço, certificado
    # digital A1) são cadastrados no painel da própria Focus NFe.
    focus_token = EncryptedTextField(_("Token da Focus NFe"), blank=True)
    focus_sandbox = models.BooleanField(_("Usar homologação (ambiente de testes)"), default=True)
    auto_issue = models.BooleanField(_("Emitir NF-e automaticamente quando o pedido for pago"), default=True)
    # Padrões fiscais para vendas de mercadoria pelo Simples Nacional. CONFIRME COM O SEU CONTADOR.
    nature_of_operation = models.CharField(_("Natureza da operação"), max_length=60, default="Venda de mercadoria")
    cfop_internal = models.CharField(_("CFOP (dentro do estado)"), max_length=4, default="5102")
    cfop_interstate = models.CharField(_("CFOP (outro estado)"), max_length=4, default="6102")
    icms_csosn = models.CharField(_("CSOSN do ICMS"), max_length=3, default="102")
    pis_cofins_cst = models.CharField(_("CST do PIS/COFINS"), max_length=2, default="07")

    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    def __str__(self):
        return self.cnpj