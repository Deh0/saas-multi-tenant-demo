import re

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.shared.core.permissions import eh_dono, is_tenant_staff, modulos_do_usuario
from apps.shared.users.lgpd import registrar_consentimentos
from apps.shared.users.models import AuditLog


class UserSerializer(serializers.ModelSerializer):
    # Indica se o usuário faz parte da equipe da loja acessada (usado pelo
    # frontend para mostrar ou esconder o painel do lojista).
    is_tenant_staff = serializers.SerializerMethodField()
    email_verified = serializers.SerializerMethodField()
    two_factor_enabled = serializers.SerializerMethodField()
    # Módulos do ERP liberados (dono: todos; funcionário: os do cargo). O frontend usa para as abas.
    erp_modules = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()
    role_name = serializers.SerializerMethodField()  # RF038: cargo no cabeçalho
    must_change_password = serializers.BooleanField(read_only=True)

    class Meta:
        model = get_user_model()
        fields = [
            "id",
            "email",
            "name",
            "surname",
            "cpf",
            "phone_number",
            "is_staff",
            "is_tenant_staff",
            "email_verified",
            "two_factor_enabled",
            "erp_modules",
            "is_owner",
            "role_name",
            "must_change_password",
        ]
        read_only_fields = [
            "id",
            "is_staff",
            "is_tenant_staff",
            "email_verified",
            "two_factor_enabled",
            "erp_modules",
            "is_owner",
        ]

    def get_erp_modules(self, obj):
        return modulos_do_usuario(obj)

    def get_role_name(self, obj):
        from apps.shared.users.funcionarios import cargo_do_usuario

        return cargo_do_usuario(obj)

    def get_is_owner(self, obj):
        return eh_dono(obj)

    def get_two_factor_enabled(self, obj):
        return obj.totp_enabled_at is not None

    def get_email_verified(self, obj):
        return obj.email_verified_at is not None

    def get_is_tenant_staff(self, obj):
        request = self.context.get("request")
        return is_tenant_staff(obj, getattr(request, "tenant", None))


class MeSerializer(UserSerializer):
    """Dados do próprio usuário. E-mail e CPF não mudam por aqui (são a identidade da conta)."""

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["date_of_birth"]
        read_only_fields = UserSerializer.Meta.read_only_fields + ["email", "cpf"]


class RegisterSerializer(serializers.ModelSerializer):
    """Cadastro de cliente pela vitrine."""

    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    # LGPD: o aceite dos termos é obrigatório e explícito (o checkbox não vem marcado).
    # O de marketing é opcional e separado (consentimento por finalidade).
    accept_terms = serializers.BooleanField(write_only=True)
    accept_marketing = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = get_user_model()
        fields = ["email", "password", "name", "surname", "cpf", "phone_number", "accept_terms", "accept_marketing"]

    def validate_accept_terms(self, value):
        if value is not True:
            raise serializers.ValidationError(
                "Para criar a conta, aceite os Termos de Uso e a Política de Privacidade."
            )
        return value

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
        validated_data.pop("accept_terms")
        marketing = validated_data.pop("accept_marketing", False)
        user = get_user_model().objects.create_user(**validated_data)
        registrar_consentimentos(self.context.get("request"), user, True, marketing)
        return user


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


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(style={"input_type": "password"})


class PrivacySerializer(serializers.Serializer):
    marketing = serializers.BooleanField()
