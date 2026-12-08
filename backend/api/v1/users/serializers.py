from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.shared.core.permissions import is_tenant_staff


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

    def validate_password(self, value):
        # Aplica as regras de senha do settings (tamanho mínimo, senhas comuns etc.)
        from django.contrib.auth.password_validation import validate_password

        validate_password(value)
        return value

    def create(self, validated_data):
        return get_user_model().objects.create_user(**validated_data)
