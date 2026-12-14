import re

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import connection, models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.shared.core.fields import EncryptedTextField

STATUS_CHOICES = [
    ("active", _("Ativo")),
    ("inactive", _("Inativo")),
    ("suspended", _("Suspenso")),
]


def validate_cpf(value):
    """Valida o CPF pelo algoritmo dos dígitos verificadores (RF002.1)."""
    digits = re.sub(r"\D", "", value or "")
    if len(digits) != 11 or digits == digits[0] * 11:
        raise ValidationError(_("CPF inválido."))
    for i in (9, 10):
        total = sum(int(digits[n]) * (i + 1 - n) for n in range(i))
        check = (total * 10 % 11) % 10
        if check != int(digits[i]):
            raise ValidationError(_("CPF inválido."))


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError(_("O e-mail é obrigatório."))
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superusuário precisa ter is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superusuário precisa ter is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    # "password" e "last_login" vêm do AbstractBaseUser.
    # "is_superuser", "groups" e "user_permissions" vêm do PermissionsMixin.
    cpf = models.CharField(_("CPF"), max_length=14, unique=True, validators=[validate_cpf])
    name = models.CharField(_("Nome"), max_length=255)
    surname = models.CharField(_("Sobrenome"), max_length=255)
    email = models.EmailField(_("Email"), unique=True)
    phone_number = models.CharField(_("Número de Telefone"), max_length=20, blank=True, null=True)
    date_of_birth = models.DateField(_("Data de Nascimento"), blank=True, null=True)

    is_active = models.BooleanField(_("Ativo"), default=True)
    is_staff = models.BooleanField(_("Acesso ao admin"), default=False)

    # Confirmação de e-mail e bloqueio por tentativas de login
    email_verified_at = models.DateTimeField(_("E-mail verificado em"), null=True, blank=True)
    failed_login_attempts = models.PositiveSmallIntegerField(_("Tentativas de login falhas"), default=0)
    locked_until = models.DateTimeField(_("Bloqueado até"), null=True, blank=True)

    # Verificação em duas etapas (TOTP, apps/shared/users/totp.py). O segredo fica
    # criptografado no banco; o 2FA só vale depois de confirmado (totp_enabled_at).
    totp_secret = EncryptedTextField(_("Segredo do 2FA"), blank=True, default="")
    totp_enabled_at = models.DateTimeField(_("2FA ativado em"), null=True, blank=True)
    # Último intervalo de 30 s aceito: o mesmo código não pode ser usado duas vezes
    totp_last_step = models.BigIntegerField(_("Último código 2FA usado"), null=True, blank=True)

    # Senha provisória (funcionário recém-cadastrado ou senha redefinida pelo dono): até trocar,
    # a API só libera a troca de senha (RF033.1). Ver tenant_jwt.py.
    must_change_password = models.BooleanField(_("Precisa trocar a senha"), default=False)

    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["cpf", "name", "surname"]

    @property
    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def clean(self):
        # Roda antes de validate_unique no full_clean: normaliza para que
        # "123.456.789-09" e "12345678909" sejam o mesmo CPF.
        super().clean()
        self.cpf = re.sub(r"\D", "", self.cpf or "")
        self.email = (self.email or "").lower()

    def save(self, *args, **kwargs):
        self.cpf = re.sub(r"\D", "", self.cpf or "")
        self.email = (self.email or "").lower()
        super().save(*args, **kwargs)

    def get_full_name(self):
        return f"{self.name} {self.surname}".strip()

    def get_short_name(self):
        return self.name

    def __str__(self):
        return self.email


class Address(models.Model):
    ADDRESS_TYPE = [
        ("residential", _("Residencial")),
        ("commercial", _("Comercial")),
        ("delivery", _("Entrega")),
        ("billing", _("Cobrança")),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="addresses", verbose_name=_("Usuário"))
    cep = models.CharField(_("CEP"), max_length=9)
    street = models.CharField(_("Logradouro"), max_length=255)
    number = models.CharField(_("Número"), max_length=20)
    complement = models.CharField(_("Complemento"), max_length=255, blank=True, null=True)
    district = models.CharField(_("Bairro"), max_length=255)
    city = models.CharField(_("Cidade"), max_length=100)
    state = models.CharField(_("Estado"), max_length=2)
    address_type = models.CharField(_("Tipo de Endereço"), max_length=20, choices=ADDRESS_TYPE, default="residential")
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    is_main = models.BooleanField(_("Endereço Principal"), default=False)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Endereço")
        verbose_name_plural = _("Endereços")
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_main=True),
                name="um_endereco_principal_por_usuario",
            )
        ]

    def __str__(self):
        return f"{self.street}, {self.number} - {self.city}/{self.state}"


class Role(models.Model):
    name = models.CharField(_("Nome"), max_length=255, unique=True)
    description = models.TextField(_("Descrição"), blank=True, null=True)
    permissions = models.JSONField(_("Permissões"), blank=True, null=True)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Cargo")
        verbose_name_plural = _("Cargos")

    def __str__(self):
        return self.name


class Employee(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="employee_profile", verbose_name=_("Usuário")
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.SET_NULL,
        related_name="employees",
        verbose_name=_("Cargo"),
        blank=True,
        null=True,
    )
    # Fica no schema público; a checagem de "pertence a esta loja" é feita no clean().
    corporate_email = models.ForeignKey(
        "tenants.CorporateEmail",
        on_delete=models.SET_NULL,
        related_name="employees",
        verbose_name=_("Email Corporativo"),
        blank=True,
        null=True,
    )
    # Permissões individuais (RF084.1): se preenchido, SUBSTITUI os módulos do cargo para esta pessoa
    permissions_override = models.JSONField(_("Permissões individuais"), null=True, blank=True)
    employee_function = models.CharField(_("Função"), max_length=255, blank=True, null=True)
    salary = models.DecimalField(_("Salário"), max_digits=10, decimal_places=2, blank=True, null=True)
    schedule = models.CharField(_("Horário de Trabalho"), max_length=255, blank=True, null=True)
    admission_date = models.DateField(_("Data de Admissão"), blank=True, null=True)
    termination_date = models.DateField(_("Data de Demissão"), blank=True, null=True)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Funcionário")
        verbose_name_plural = _("Funcionários")

    def clean(self):
        super().clean()
        tenant = getattr(connection, "tenant", None)

        if self.corporate_email_id and tenant is not None:
            if self.corporate_email.tenant.schema_name != tenant.schema_name:
                raise ValidationError({"corporate_email": _("O e-mail corporativo precisa pertencer a esta empresa.")})

        # Limite de usuários do plano (None = ilimitado)
        if not self.pk and tenant is not None and hasattr(tenant, "plan"):
            limit = tenant.plan.user_limit
            if limit is not None:
                active = Employee.objects.filter(status="active").count()
                if active >= limit:
                    raise ValidationError(_("Limite de usuários do plano atingido."))

    def __str__(self):
        return f"{self.user.name} {self.user.surname} - {self.role.name if self.role else 'Sem Cargo'}"


class UserMaster(models.Model):
    MASTER_TYPE_CHOICES = [
        ("primary", _("Master Principal")),
        ("financial", _("Master Financeiro")),
        ("operational", _("Master Operacional")),
        ("administrative", _("Master Administrativo")),
    ]

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="master_profile", verbose_name=_("Usuário")
    )
    master_type = models.CharField(_("Tipo de Master"), max_length=20, choices=MASTER_TYPE_CHOICES, default="primary")
    can_manage_billing = models.BooleanField(_("Pode Gerenciar Cobrança"), default=False)
    can_manage_users = models.BooleanField(_("Pode Gerenciar Usuários"), default=False)
    can_manage_domains = models.BooleanField(_("Pode Gerenciar Domínios"), default=False)
    can_manage_contracts = models.BooleanField(_("Pode Gerenciar Contratos"), default=False)

    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    is_primary = models.BooleanField(_("Usuário Primário"), default=False)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Usuário Master")
        verbose_name_plural = _("Usuários Master")
        constraints = [
            models.UniqueConstraint(
                fields=["is_primary"],
                condition=Q(is_primary=True),
                name="um_master_primario_por_loja",
            )
        ]

    def __str__(self):
        return f"{self.user.name} {self.user.surname} - {self.get_master_type_display()}"


class LGPDConsent(models.Model):
    CONSENT_TYPE = [
        ("marketing", _("Marketing")),
        ("privacy_policy", _("Política de Privacidade")),
        ("terms_of_use", _("Termos de Uso")),
        ("cookies", _("Cookies")),
        ("data_processing", _("Processamento de Dados")),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="lgpd_consents", verbose_name=_("Usuário"))
    consent_type = models.CharField(
        _("Tipo de Consentimento"), max_length=50, choices=CONSENT_TYPE, default="marketing"
    )
    accepted = models.BooleanField(_("Aceito"), default=False)
    ip_address = models.GenericIPAddressField(_("Endereço IP"), null=True, blank=True)
    accepted_at = models.DateTimeField(_("Aceito em"), null=True, blank=True)
    # Versão do documento aceito (ex.: "2026-12"): prova QUAL texto o titular aceitou (LGPD art. 8º)
    version = models.CharField(_("Versão do documento"), max_length=20, blank=True, default="")
    expires_at = models.DateTimeField(_("Expira em"), null=True, blank=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Consentimento LGPD")
        verbose_name_plural = _("Consentimentos LGPD")

    def __str__(self):
        return f'{self.user.email} - {self.consent_type} - {"Aceito" if self.accepted else "Não Aceito"}'


class AuditLog(models.Model):
    """Trilha de auditoria das ações sensíveis (LGPD e segurança, RNF020/RNF103.2).

    Fica no schema de cada loja (as ações daquela loja) e no público (as da plataforma).
    É IMUTÁVEL: depois de gravado, um registro não pode ser alterado nem apagado pelo
    sistema, nem mesmo por um administrador. Assim ele serve de prova em investigações.
    """

    # Ações registradas (o texto livre de "details" complementa cada uma)
    LOGIN = "login"
    LOGIN_FALHOU = "login_falhou"
    CONTA_BLOQUEADA = "conta_bloqueada"
    LOGOUT = "logout"
    CADASTRO = "cadastro"
    SENHA_REDEFINICAO_PEDIDA = "senha_redefinicao_pedida"
    SENHA_REDEFINIDA = "senha_redefinida"
    SENHA_ALTERADA = "senha_alterada"
    DADOS_EXPORTADOS = "dados_exportados"
    CONTA_EXCLUIDA = "conta_excluida"
    CONFIGURACOES_ALTERADAS = "configuracoes_alteradas"
    PEDIDO_STATUS = "pedido_status"
    NFE = "nfe"
    EMAIL_CONFIRMADO = "email_confirmado"
    DOIS_FATORES_ATIVADO = "2fa_ativado"
    DOIS_FATORES_DESATIVADO = "2fa_desativado"
    FINANCEIRO = "financeiro"
    FUNCIONARIOS = "funcionarios"
    COMPRAS = "compras"
    DADOS_PESSOAIS_ACESSADOS = "dados_pessoais_acessados"
    CUPOM_EXCLUSIVO = "cupom_exclusivo"

    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", verbose_name=_("Usuário")
    )
    # Cópia do e-mail no momento da ação: o registro continua legível mesmo se o usuário mudar
    user_email = models.CharField(_("E-mail do usuário"), max_length=254, blank=True)
    action = models.CharField(_("Ação"), max_length=50, db_index=True)
    ip_address = models.GenericIPAddressField(_("Endereço IP"), null=True, blank=True)
    user_agent = models.CharField(_("Navegador/dispositivo"), max_length=255, blank=True)
    details = models.JSONField(_("Detalhes"), default=dict, blank=True)
    created_at = models.DateTimeField(_("Data e hora"), auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("Registro de auditoria")
        verbose_name_plural = _("Registros de auditoria")
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Registros de auditoria não podem ser alterados.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Registros de auditoria não podem ser apagados.")

    def __str__(self):
        return f"{self.created_at:%d/%m/%Y %H:%M} - {self.action} - {self.user_email or 'anônimo'}"
