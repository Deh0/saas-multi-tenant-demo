from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

STATUS_CHOICES = [
    ("active", _("Ativo")),
    ("inactive", _("Inativo")),
]


class Category(models.Model):
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, related_name="children",
        verbose_name=_("Categoria mãe"), blank=True, null=True,
    )
    name = models.CharField(_("Nome"), max_length=255)
    slug = models.SlugField(_("Slug"), max_length=255, unique=True)
    description = models.TextField(_("Descrição"), blank=True, null=True)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Categoria")
        verbose_name_plural = _("Categorias")
        ordering = ["name"]

    def __str__(self):
        return self.name


class Collection(models.Model):
    name = models.CharField(_("Nome"), max_length=255)
    description = models.TextField(_("Descrição"), blank=True, null=True)
    start_date = models.DateField(_("Data de Início"), blank=True, null=True)
    end_date = models.DateField(_("Data de Término"), blank=True, null=True)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Coleção")
        verbose_name_plural = _("Coleções")

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, related_name="products",
        verbose_name=_("Categoria"), blank=True, null=True,
    )
    collection = models.ForeignKey(
        Collection, on_delete=models.SET_NULL, related_name="products",
        verbose_name=_("Coleção"), blank=True, null=True,
    )
    name = models.CharField(_("Nome"), max_length=255)
    sku = models.CharField(_("SKU"), max_length=50, unique=True)
    slug = models.SlugField(_("Slug"), max_length=255, unique=True)
    short_description = models.CharField(_("Descrição Curta"), max_length=255, blank=True, null=True)
    price = models.DecimalField(
        _("Preço"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    base_cost = models.DecimalField(_("Custo Base"), max_digits=10, decimal_places=2, blank=True, null=True)
    is_featured = models.BooleanField(_("Destaque"), default=False)
    # NCM: código fiscal do produto (8 dígitos), obrigatório na NF-e. Ex.: 69120000 (louça de cerâmica)
    ncm = models.CharField(_("NCM"), max_length=8, blank=True, null=True)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Produto")
        verbose_name_plural = _("Produtos")
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class ProductVariant(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="variants", verbose_name=_("Produto")
    )
    sku = models.CharField(_("SKU"), max_length=50, unique=True)
    color = models.CharField(_("Cor"), max_length=50, blank=True, null=True)
    size = models.CharField(_("Tamanho"), max_length=50, blank=True, null=True)
    # Valor somado ao preço do produto (pode ser 0).
    price_adjustment = models.DecimalField(
        _("Ajuste de Preço"), max_digits=10, decimal_places=2, default=0
    )
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Variação")
        verbose_name_plural = _("Variações")
        constraints = [
            models.UniqueConstraint(
                fields=["product", "color", "size"], name="unique_variant_per_product"
            )
        ]

    @property
    def base_price(self):
        """Preço sem campanha: preço do produto + ajuste da variação."""
        return self.product.price + self.price_adjustment

    @property
    def campaign(self):
        """Campanha ativa que dá o maior desconto para este produto (ou None). RF072."""
        from apps.modules.campaigns.services import melhor_campanha

        return melhor_campanha(self.product, self.base_price)[0]

    @property
    def final_price(self):
        """Preço de venda: o base menos o desconto da melhor campanha ativa (se houver)."""
        from apps.modules.campaigns.services import melhor_campanha

        return self.base_price - melhor_campanha(self.product, self.base_price)[1]

    def __str__(self):
        return f"{self.product.name} - {self.color} - {self.size}"


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="images", verbose_name=_("Produto")
    )
    variant = models.ForeignKey(
        ProductVariant, on_delete=models.SET_NULL, related_name="images",
        verbose_name=_("Variação"), blank=True, null=True,
    )
    image_url = models.URLField(_("URL da Imagem"))
    alt_text = models.CharField(_("Texto Alternativo"), max_length=255, blank=True, null=True)
    is_primary = models.BooleanField(_("Imagem Principal"), default=False)
    position = models.PositiveSmallIntegerField(_("Ordem"), default=0)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Imagem do produto")
        verbose_name_plural = _("Imagens do produto")
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["product"], condition=Q(is_primary=True),
                name="one_primary_image_per_product",
            )
        ]

    def __str__(self):
        return f"Imagem de {self.product.name}"


class ProductDetail(models.Model):
    product = models.OneToOneField(
        Product, on_delete=models.CASCADE, related_name="details", verbose_name=_("Produto")
    )
    full_description = models.TextField(_("Descrição Completa"))
    material = models.CharField(_("Material"), max_length=255, blank=True, null=True)
    origin = models.CharField(_("Origem"), max_length=255, blank=True, null=True)
    weight = models.DecimalField(_("Peso (kg)"), max_digits=10, decimal_places=3, blank=True, null=True)
    height = models.DecimalField(_("Altura (cm)"), max_digits=10, decimal_places=2, blank=True, null=True)
    width = models.DecimalField(_("Largura (cm)"), max_digits=10, decimal_places=2, blank=True, null=True)
    length = models.DecimalField(_("Comprimento (cm)"), max_digits=10, decimal_places=2, blank=True, null=True)
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("Detalhes do produto")
        verbose_name_plural = _("Detalhes dos produtos")

    def __str__(self):
        return f"Detalhes de {self.product.name}"


class Favorite(models.Model):
    user = models.ForeignKey(
        "users.User", on_delete=models.CASCADE, related_name="favorites", verbose_name=_("Usuário")
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="favorites", verbose_name=_("Produto")
    )
    created_at = models.DateTimeField(_("Criado em"), auto_now_add=True)

    class Meta:
        verbose_name = _("Favorito")
        verbose_name_plural = _("Favoritos")
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="unique_favorite")
        ]

    def __str__(self):
        return f"{self.user.email} - {self.product.name}"