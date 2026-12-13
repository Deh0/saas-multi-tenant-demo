from django.core.exceptions import ValidationError
from django.db import connection, models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from django_tenants.models import DomainMixin, TenantMixin
from django_tenants.utils import get_public_schema_name, schema_context


# ==========================================================
# PLANOS
# ==========================================================

class Plan(models.Model):

    code = models.SlugField(_("Código"), max_length=50, unique=True)
    name = models.CharField(_("Nome"), max_length=100)
    description = models.TextField(_("Descrição"), blank=True, null=True)

    monthly_price = models.DecimalField(
        _("Preço Mensal"),
        max_digits=10,
        decimal_places=2,
        default=0,
    )

    # None = ilimitado | 0 = nenhum recurso disponível
    user_limit = models.PositiveIntegerField(
        _("Limite de Usuários"), default=1, null=True, blank=True
    )
    product_limit = models.PositiveIntegerField(
        _("Limite de Produtos"), default=10, null=True, blank=True
    )
    monthly_request_limit = models.PositiveIntegerField(
        _("Limite de Requisições Mensais"), default=10000, null=True, blank=True
    )

    is_active = models.BooleanField(_("Ativo"), default=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Plano")
        verbose_name_plural = _("Planos")
        ordering = ["monthly_price"]


# ==========================================================
# EMPRESAS / TENANTS
# ==========================================================

class Tenant(TenantMixin):

    auto_create_schema = False  # O schema é criado manualmente no save() do admin.

    plan = models.ForeignKey(
        Plan,
        on_delete=models.PROTECT,
        related_name="tenants",
    )

    corporate_name = models.CharField(_("Razão Social / Nome"), max_length=255)
    trade_name = models.CharField(_("Nome Fantasia"), max_length=255, blank=True, null=True)

    # Documentos brasileiros opcionais (CPF ou CNPJ, nunca os dois).
    cnpj = models.CharField(_("CNPJ"), max_length=18, blank=True, null=True)
    cpf = models.CharField(_("CPF"), max_length=14, blank=True, null=True)

    email = models.EmailField(_("Email de Contato"))
    phone_number = models.CharField(_("Número de Telefone"), max_length=20, blank=True, null=True)
    logo_url = models.URLField(_("URL do Logo"), blank=True, null=True)
    description = models.TextField(_("Descrição"), blank=True, null=True)

    STATUS_CHOICES = [
        ("lead", _("Interessado")),
        ("in_touch", _("Em Contato")),
        ("active", _("Ativo")),
        ("inactive", _("Inativo")),
        ("suspended", _("Suspenso")),
    ]
    status = models.CharField(
        _("Status"), max_length=20, choices=STATUS_CHOICES, default="active"
    )

    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    def clean(self):
        super().clean()
        if self.cpf and self.cnpj:
            raise ValidationError(
                _("Informe CPF ou CNPJ, não os dois simultaneamente.")
            )

    def __str__(self):
        return self.corporate_name

    def delete(self, force_drop=False, *args, **kwargs):
        """Apaga a empresa, os dados ligados a ela e (opcionalmente) o schema.

        Alguns models dos TENANT_APPS (PaymentSettings, FiscalInformation,
        ShippingSettings) têm FK para Tenant, mas as tabelas deles só existem no
        schema da própria loja. O delete() padrão do django-tenants roda no schema
        público, então o Django não encontra essas tabelas e dá erro.

        Aqui apagamos os registros DENTRO do schema da loja (onde as tabelas da
        loja e as do schema público estão visíveis) e só depois apagamos o schema.
        """
        if self.schema_name == get_public_schema_name():
            raise ValueError("O tenant público não pode ser apagado.")
        schema = self.schema_name
        with schema_context(schema):
            models.Model.delete(self, *args, **kwargs)
        if force_drop or self.auto_drop_schema:
            with connection.cursor() as cursor:
                cursor.execute(f"DROP SCHEMA IF EXISTS {connection.ops.quote_name(schema)} CASCADE")

    class Meta:
        verbose_name = _("Empresa")
        verbose_name_plural = _("Empresas")

        constraints = [
            models.UniqueConstraint(
                fields=["cpf"],
                condition=Q(cpf__isnull=False) & ~Q(cpf=""),
                name="unique_tenant_cpf",
            ),
            models.UniqueConstraint(
                fields=["cnpj"],
                condition=Q(cnpj__isnull=False) & ~Q(cnpj=""),
                name="unique_tenant_cnpj",
            ),
            # Django 5.0: argumento "check". No 5.1+ o nome passa a ser "condition".
            models.CheckConstraint(
                check=(
                    Q(cpf__isnull=True) | Q(cpf="")
                    | Q(cnpj__isnull=True) | Q(cnpj="")
                ),
                name="tenant_cpf_ou_cnpj",
            ),
        ]


# ==========================================================
# DOMÍNIOS (próprios e subdomínios da plataforma)
# ==========================================================

class DomainTenant(DomainMixin):

    STATUS_CHOICES = [
        ("active", _("Ativo")),
        ("inactive", _("Inativo")),
        ("suspended", _("Suspenso")),
    ]
    DOMAIN_TYPE_CHOICES = [
        ("custom", _("Domínio Próprio")),
        ("platform_subdomain", _("Subdomínio da Bribatti")),
    ]

    domain_type = models.CharField(
        _("Tipo de Domínio"),
        max_length=30,
        choices=DOMAIN_TYPE_CHOICES,
        default="custom",
    )
    status = models.CharField(
        _("Status"), max_length=20, choices=STATUS_CHOICES, default="active"
    )

    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    @property
    def full_url(self):
        return f"https://{self.domain}"

    def __str__(self):
        return self.domain

    class Meta:
        verbose_name = _("Domínio")
        verbose_name_plural = _("Domínios")


# ==========================================================
# E-MAIL CORPORATIVO (exige domínio próprio)
# ==========================================================

class CorporateEmail(models.Model):

    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.CASCADE,
        related_name="corporate_emails",
        verbose_name=_("Empresa"),
    )
    domain = models.ForeignKey(
        DomainTenant,
        on_delete=models.PROTECT,
        related_name="corporate_emails",
        verbose_name=_("Domínio"),
    )
    email = models.EmailField(_("Email Corporativo"))

    STATUS_CHOICES = [
        ("active", _("Ativo")),
        ("inactive", _("Inativo")),
        ("suspended", _("Suspenso")),
    ]
    status = models.CharField(
        _("Status"), max_length=20, choices=STATUS_CHOICES, default="active"
    )

    # True quando o domínio foi autenticado (SPF/DKIM) no serviço de envio.
    is_verified = models.BooleanField(_("Domínio Verificado"), default=False)

    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    def clean(self):
        super().clean()

        if self.tenant_id and self.domain_id:
            if self.domain.tenant_id != self.tenant_id:
                raise ValidationError(
                    {"domain": _("O domínio precisa pertencer à mesma empresa.")}
                )

        if self.domain_id and self.domain.domain_type != "custom":
            raise ValidationError(
                {"domain": _("O email corporativo exige um domínio próprio.")}
            )

    def save(self, *args, **kwargs):
        # Garante as regras do clean() também fora do admin (shell, API, scripts).
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email

    class Meta:
        verbose_name = _("Email Corporativo")
        verbose_name_plural = _("Emails Corporativos")

        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "email"],
                name="unique_corporate_email_per_tenant",
            )
        ]