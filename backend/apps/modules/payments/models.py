from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.shared.core.fields import EncryptedTextField


class PaymentSettings(models.Model):
    """Credenciais do Mercado Pago DA LOJA (cada loja recebe na própria conta).

    Ficam no schema da loja. O access token é secreto e fica criptografado no banco;
    a public key é pública (vai para o navegador, para o formulário do cartão).
    """

    tenant = models.OneToOneField(
        "tenants.Tenant", on_delete=models.CASCADE, related_name="payment_settings", verbose_name=_("Empresa")
    )
    mp_public_key = models.CharField(_("Public key do Mercado Pago"), max_length=255, blank=True)
    mp_access_token = EncryptedTextField(_("Access token do Mercado Pago"), blank=True)
    mp_webhook_secret = EncryptedTextField(_("Assinatura secreta dos webhooks"), blank=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Configuração de pagamento")

    @property
    def configurado(self):
        return bool(self.mp_public_key and self.mp_access_token)


class Payment(models.Model):
    order = models.ForeignKey(
        "orders.Order", 
        on_delete=models.CASCADE,
        related_name="payments",
        verbose_name=_("Pedido")
    )
    payment_method = models.CharField(_("Método de Pagamento"), max_length=50)
    amount = models.DecimalField(_("Valor"), max_digits=10, decimal_places=2)
    # Status no padrão do Mercado Pago: pending, in_process, approved, rejected, cancelled, refunded...
    status = models.CharField(_("Status"), max_length=20, default="pending")
    gateway = models.CharField(_("Gateway"), max_length=30, default="mercadopago")
    external_id = models.CharField(_("ID no gateway"), max_length=64, blank=True, null=True, db_index=True)
    status_detail = models.CharField(_("Detalhe do status"), max_length=100, blank=True, null=True)
    installments = models.PositiveIntegerField(_("Parcelas"), blank=True, null=True)
    pix_qr_code = models.TextField(_("Pix copia e cola"), blank=True, null=True)
    pix_qr_code_base64 = models.TextField(_("Imagem do QR Code Pix (base64)"), blank=True, null=True)
    pix_expires_at = models.DateTimeField(_("Pix expira em"), blank=True, null=True)
    raw_response = models.JSONField(_("Resposta do gateway"), blank=True, null=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    def __str__(self):
        return f"Pagamento #{self.id} - {self.payment_method} - {self.amount}"
    
class PaymentAttempt(models.Model):
    payment = models.ForeignKey(
        Payment, 
        on_delete=models.CASCADE,
        related_name="attempts",
        verbose_name=_("Pagamento")
    )
    attempt_number = models.PositiveIntegerField(_("Número da Tentativa"), default=1)
    status = models.CharField(_("Status"), max_length=20, default="pending")
    error_message = models.TextField(_("Mensagem de Erro"), blank=True, null=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    def __str__(self):
        return f"Tentativa #{self.attempt_number} - {self.status}"
    