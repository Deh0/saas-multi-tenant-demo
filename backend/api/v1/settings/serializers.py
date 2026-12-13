"""Configurações da loja (pagamento, envio, fiscal).

Credenciais secretas são SÓ DE ESCRITA: a API nunca as devolve. Ela informa apenas se
já foram preenchidas (ex.: "mp_access_token_set": true). Enviar o campo vazio mantém o
valor atual, para o lojista não precisar digitar tudo de novo a cada alteração.
"""

from rest_framework import serializers

from apps.modules.nfe.models import FiscalInformation
from apps.modules.payments.models import PaymentSettings
from apps.modules.shipping.models import ShippingSettings


class SecretsMixin(serializers.ModelSerializer):
    secret_fields: list = []

    def get_fields(self):
        fields = super().get_fields()
        for nome in self.secret_fields:
            fields[nome] = serializers.CharField(write_only=True, required=False, allow_blank=True)
        return fields

    def to_representation(self, instance):
        dados = super().to_representation(instance)
        for nome in self.secret_fields:
            dados[f"{nome}_set"] = bool(getattr(instance, nome, ""))
        return dados

    def update(self, instance, validated_data):
        for nome in self.secret_fields:
            if not validated_data.get(nome):
                validated_data.pop(nome, None)  # vazio = manter o valor atual
        return super().update(instance, validated_data)


class PaymentSettingsSerializer(SecretsMixin):
    secret_fields = ["mp_access_token", "mp_webhook_secret"]

    class Meta:
        model = PaymentSettings
        fields = ["mp_public_key", "mp_access_token", "mp_webhook_secret"]


class ShippingSettingsSerializer(SecretsMixin):
    secret_fields = ["me_token"]

    class Meta:
        model = ShippingSettings
        fields = [
            "me_token",
            "me_sandbox",
            "contact_email",
            "sender_name",
            "sender_phone",
            "sender_document",
            "sender_state_registration",
            "postal_code",
            "street",
            "number",
            "complement",
            "district",
            "city",
            "state",
        ]


class FiscalSettingsSerializer(SecretsMixin):
    secret_fields = ["focus_token"]

    class Meta:
        model = FiscalInformation
        fields = [
            "focus_token",
            "focus_sandbox",
            "auto_issue",
            "cnpj",
            "state_registration",
            "municipal_registration",
            "tax_regime",
            "cnae",
            "legal_name",
            "trade_name",
            "state",
            "nature_of_operation",
            "cfop_internal",
            "cfop_interstate",
            "icms_csosn",
            "pis_cofins_cst",
        ]
        extra_kwargs = {
            "state_registration": {"required": False, "allow_blank": True},
            "legal_name": {"required": False, "allow_blank": True},
            "trade_name": {"required": False, "allow_blank": True},
        }
