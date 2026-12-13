from rest_framework import serializers

from apps.modules.catalog.models import Product
from apps.modules.nfe.models import Invoice
from apps.modules.orders import services
from apps.modules.orders.models import Cart, CartItem, Order, OrderHistory, OrderItem
from apps.modules.payments.models import Payment
from apps.modules.shipping.models import Shipping
from apps.shared.users.models import Address


class CartItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_slug = serializers.CharField(source="product.slug", read_only=True)

    class Meta:
        model = CartItem
        fields = ["id", "product", "product_name", "product_slug", "quantity", "unit_price", "subtotal"]
        read_only_fields = ["id", "unit_price", "subtotal"]


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total = serializers.SerializerMethodField()

    class Meta:
        model = Cart
        fields = ["id", "items", "total", "updated_at"]

    def get_total(self, obj):
        return str(services.total_do_carrinho(obj))


class AddItemSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    quantity = serializers.IntegerField(min_value=1, default=1)


class ChangeQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ["id", "product", "product_name_snapshot", "quantity", "unit_price", "subtotal"]


class OrderHistorySerializer(serializers.ModelSerializer):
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


class ShippingQuoteSerializer(serializers.Serializer):
    cep = serializers.CharField(max_length=9)


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = ["cep", "street", "number", "complement", "district", "city", "state"]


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
    delivery_address = AddressSerializer(read_only=True)
    shipping = serializers.SerializerMethodField()
    payments = PaymentSerializer(many=True, read_only=True)
    invoice = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "status",
            "customer_email",
            "subtotal_price",
            "freight_value",
            "discount_value",
            "total_price",
            "items",
            "history",
            "delivery_address",
            "shipping",
            "payments",
            "invoice",
            "created_at",
        ]
        read_only_fields = fields

    def get_shipping(self, obj):
        envio = obj.shippings.first()
        return ShippingSerializer(envio).data if envio else None

    def get_invoice(self, obj):
        nota = obj.invoices.order_by("-id").first()  # a tentativa mais recente
        return InvoiceSerializer(nota).data if nota else None
