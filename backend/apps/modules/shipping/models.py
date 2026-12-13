from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.shared.core.fields import EncryptedTextField


class ShippingSettings(models.Model):
    """Configuração de envio DA LOJA: token do Melhor Envio e endereço de origem (remetente)."""

    tenant = models.OneToOneField(
        "tenants.Tenant", on_delete=models.CASCADE, related_name="shipping_settings", verbose_name=_("Empresa")
    )
    me_token = EncryptedTextField(_("Token do Melhor Envio"), blank=True)
    me_sandbox = models.BooleanField(_("Usar sandbox (ambiente de testes)"), default=True)
    # E-mail técnico exigido pelo Melhor Envio no cabeçalho User-Agent das requisições
    contact_email = models.EmailField(_("E-mail de contato técnico"), blank=True)

    sender_name = models.CharField(_("Nome do remetente"), max_length=255, blank=True)
    sender_phone = models.CharField(_("Telefone"), max_length=20, blank=True)
    sender_document = models.CharField(_("CNPJ ou CPF do remetente"), max_length=18, blank=True)
    sender_state_registration = models.CharField(_("Inscrição estadual"), max_length=20, blank=True)
    postal_code = models.CharField(_("CEP de origem"), max_length=9, blank=True)
    street = models.CharField(_("Logradouro"), max_length=255, blank=True)
    number = models.CharField(_("Número"), max_length=20, blank=True)
    complement = models.CharField(_("Complemento"), max_length=255, blank=True)
    district = models.CharField(_("Bairro"), max_length=255, blank=True)
    city = models.CharField(_("Cidade"), max_length=100, blank=True)
    state = models.CharField(_("UF"), max_length=2, blank=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Configuração de envio")

    @property
    def configurado(self):
        return bool(self.me_token and self.postal_code)


class Shipping(models.Model):
    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.CASCADE,
        related_name="shippings",
        verbose_name=_("Pedido")
    )
    shipping_method = models.CharField(_("Método de Envio"), max_length=50)
    tracking_number = models.CharField(_("Número de Rastreamento"), max_length=100, blank=True, null=True)
    price = models.DecimalField(_("Preço do Frete"), max_digits=10, decimal_places=2)
    delivery_date = models.DateField(_("Data de Entrega"), blank=True, null=True)
    delivery_status = models.CharField(_("Status da Entrega"), max_length=20, default="pending")
    # Dados do serviço escolhido na cotação do Melhor Envio
    service_id = models.PositiveIntegerField(_("ID do serviço de frete"), blank=True, null=True)
    carrier = models.CharField(_("Transportadora"), max_length=100, blank=True, null=True)
    delivery_days = models.PositiveIntegerField(_("Prazo (dias úteis)"), blank=True, null=True)
    external_id = models.CharField(_("ID da etiqueta no Melhor Envio"), max_length=64, blank=True, null=True)
    label_url = models.URLField(_("URL da etiqueta"), max_length=500, blank=True, null=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)
    
    def __str__(self):
        return f"Envio #{self.id} - {self.shipping_method} - {self.delivery_status}"
