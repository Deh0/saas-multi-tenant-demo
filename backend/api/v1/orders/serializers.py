from rest_framework import serializers

from apps.modules.catalog.models import Product, ProductVariant
from apps.modules.inventory.services import variacao_padrao
from apps.modules.nfe.models import Invoice
from apps.modules.orders import services
from apps.modules.orders.models import Cart, CartItem, Order, OrderHistory, OrderItem
from apps.modules.payments.models import Payment
from apps.modules.shipping.models import Shipping


class CartItemSerializer(serializers.ModelSerializer):
    variant = serializers.IntegerField(source="product_variant_id", read_only=True)
    product = serializers.IntegerField(source="product_variant.product_id", read_only=True)
    product_name = serializers.CharField(source="product_variant.product.name", read_only=True)
    product_slug = serializers.CharField(source="product_variant.product.slug", read_only=True)
    color = serializers.CharField(source="product_variant.color", read_only=True, default=None)
    size = serializers.CharField(source="product_variant.size", read_only=True, default=None)
    # Calculados com o preço ATUAL da variação (o pedido congela o preço no checkout)
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = CartItem
        fields = [
            "id",
            "variant",
            "product",
            "product_name",
            "product_slug",
            "color",
            "size",
            "quantity",
            "unit_price",
            "subtotal",
        ]
        read_only_fields = fields


class CartSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    total = serializers.SerializerMethodField()

    class Meta:
        model = Cart
        fields = ["id", "items", "total", "updated_at"]

    def get_items(self, obj):
        return CartItemSerializer(services.itens_do_carrinho(obj).order_by("id"), many=True).data

    def get_total(self, obj):
        return str(services.total_do_carrinho(obj))


class AddItemSerializer(serializers.Serializer):
    """Informe `variant` (a variação escolhida) OU `product` (usa a variação padrão)."""

    variant = serializers.PrimaryKeyRelatedField(queryset=ProductVariant.objects.all(), required=False)
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all(), required=False)
    quantity = serializers.IntegerField(min_value=1, default=1)

    def validate(self, attrs):
        if not attrs.get("variant"):
            if not attrs.get("product"):
                raise serializers.ValidationError("Informe a variação (variant) ou o produto (product).")
            attrs["variant"] = variacao_padrao(attrs["product"])
        return attrs


class ChangeQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)


class OrderItemSerializer(serializers.ModelSerializer):
    product = serializers.IntegerField(source="product_variant.product_id", read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product",
            "product_variant",
            "product_name_snapshot",
            "variant_snapshot",
            "quantity",
            "unit_price",
            "subtotal",
        ]


class OrderHistorySerializer(serializers.ModelSerializer):
    changed_at = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = OrderHistory
        fields = ["status", "changed_at"]


class AddressInputSerializer(serializers.Serializer):
    cep = serializers.CharField(max_length=9)
    street = serializers.CharField(max_length=255)
    number = serializers.CharField(max_length=20)
    complement = serializers.CharField(max_length=255, required=False, allow_blank=True)
    district = serializers.CharField(max_length=255)
    city = serializers.CharField(max_length=30)
    state = serializers.CharField(min_length=2, max_length=2)

    def validate_state(self, value):
        return value.upper()


class CheckoutSerializer(serializers.Serializer):
    address = AddressInputSerializer(required=False)
    shipping_service = serializers.IntegerField(required=False)
    coupon = serializers.CharField(max_length=50, required=False, allow_blank=True)


class CouponPreviewSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=50)


class ShippingQuoteSerializer(serializers.Serializer):
    cep = serializers.CharField(max_length=9)


class ShippingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shipping
        fields = [
            "shipping_method",
            "carrier",
            "price",
            "delivery_days",
            "tracking_number",
            "delivery_status",
            "label_url",
        ]


class InvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = ["id", "status", "invoice_number", "series", "access_key", "danfe_url", "xml_url", "rejection_reason"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "payment_method",
            "status",
            "status_detail",
            "amount",
            "installments",
            "pix_qr_code",
            "pix_qr_code_base64",
            "pix_expires_at",
            "created_at",
        ]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    history = OrderHistorySerializer(many=True, read_only=True)
    customer_email = serializers.EmailField(source="user.email", read_only=True)
    # Endereço copiado no checkout (não muda se o cliente editar os endereços dele depois)
    delivery_address = serializers.JSONField(source="delivery_address_snapshot", read_only=True)
    shipping = serializers.SerializerMethodField()
    payments = PaymentSerializer(many=True, read_only=True)
    invoice = serializers.SerializerMethodField()
    coupon_code = serializers.CharField(source="coupon.code", read_only=True, default=None)
    sold_by_name = serializers.SerializerMethodField()
    returns = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "status",
            "customer_email",
            "subtotal_price",
            "freight_value",
            "discount_value",
            "coupon_code",
            "total_price",
            "channel",
            "sold_by_name",
            "returns",
            "items",
            "history",
            "delivery_address",
            "shipping",
            "payments",
            "invoice",
            "created_at",
        ]
        read_only_fields = fields

    def get_returns(self, obj):
        return [
            {
                "id": d.id,
                "kind": d.get_kind_display(),
                "status": d.status,
                "status_display": d.get_status_display(),
                "response": d.response,
            }
            for d in obj.devolucoes.all()
        ]

    def get_sold_by_name(self, obj):
        return obj.sold_by.get_full_name() if obj.sold_by_id else None

    def get_shipping(self, obj):
        envio = obj.shippings.first()
        return ShippingSerializer(envio).data if envio else None

    def get_invoice(self, obj):
        nota = obj.invoices.order_by("-id").first()  # a tentativa mais recente
        return InvoiceSerializer(nota).data if nota else None


class PosItemSerializer(serializers.Serializer):
    variant = serializers.PrimaryKeyRelatedField(queryset=ProductVariant.objects.select_related("product"))
    quantity = serializers.IntegerField(min_value=1)


class PosCustomerSerializer(serializers.Serializer):
    cpf = serializers.CharField(max_length=14)
    name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    surname = serializers.CharField(max_length=255, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)


class PosSaleSerializer(serializers.Serializer):
    items = PosItemSerializer(many=True)
    payment_method = serializers.CharField()
    customer = PosCustomerSerializer(required=False, allow_null=True)
    discount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=0)
