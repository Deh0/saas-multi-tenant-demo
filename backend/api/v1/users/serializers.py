import re

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.shared.core.permissions import is_tenant_staff
from apps.shared.users.models import AuditLog


class UserSerializer(serializers.ModelSerializer):
    # Indica se o usuário faz parte da equipe da loja acessada (usado pelo
    # frontend para mostrar ou esconder o painel do lojista).
    is_tenant_staff = serializers.SerializerMethodField()

    class Meta:
        model = get_user_model()
        fields = ["id", "email", "name", "surname", "cpf", "phone_number", "is_staff", "is_tenant_staff"]
        read_only_fields = ["id", "is_staff", "is_tenant_staff"]

    def get_is_tenant_staff(self, obj):
        request = self.context.get("request")
        return is_tenant_staff(obj, getattr(request, "tenant", None))


class RegisterSerializer(serializers.ModelSerializer):
    """Cadastro de cliente pela vitrine."""

    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = get_user_model()
        fields = ["email", "password", "name", "surname", "cpf", "phone_number"]

    def validate_email(self, value):
        email = value.lower()
        if get_user_model().objects.filter(email=email).exists():
            raise serializers.ValidationError("Já existe uma conta com este e-mail nesta loja.")
        return email

    def validate_cpf(self, value):
        # O model guarda só os dígitos; comparamos do mesmo jeito para "123.456.789-09"
        # e "12345678909" serem tratados como o mesmo CPF.
        cpf = re.sub(r"\D", "", value)
        if get_user_model().objects.filter(cpf=cpf).exists():
            raise serializers.ValidationError("Já existe uma conta com este CPF nesta loja.")
        return cpf

    def validate_password(self, value):
        # Aplica as regras de senha do settings (tamanho mínimo, senhas comuns etc.)
        from django.contrib.auth.password_validation import validate_password

        validate_password(value)
        return value

    def create(self, validated_data):
        return get_user_model().objects.create_user(**validated_data)


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "action", "user_email", "ip_address", "user_agent", "details"]


class PasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(style={"input_type": "password"})


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(style={"input_type": "password"})
    new_password = serializers.CharField(style={"input_type": "password"})
