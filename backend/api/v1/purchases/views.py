"""Fornecedores e compras (RF068). Acesso: dono ou cargo com o módulo "compras".

/api/v1/purchases/suppliers/                 CRUD de fornecedores (detalhe traz prazos e histórico)
/api/v1/purchases/suppliers/<id>/products/   POST {product, unit_cost, is_primary} / DELETE ?product=
/api/v1/purchases/orders/                    listar / criar {supplier, items:[{variant, quantity, unit_cost}], notes}
/api/v1/purchases/orders/<id>/advance/       POST {status, received: {item_id: quantidade}}
/api/v1/purchases/alerts/                    solicitações aguardando confirmação há mais de 24 h
/api/v1/purchases/suggestions/               produtos no estoque mínimo com os fornecedores vinculados
"""

from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.catalog.models import Product, ProductVariant
from apps.modules.purchases import services
from apps.modules.purchases.models import PurchaseOrder, PurchaseOrderItem
from apps.modules.suppliers.models import Supplier, SupplierProduct
from apps.shared.core.permissions import ModuloERP
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog

Compras = ModuloERP("compras")


class SupplierProductSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = SupplierProduct
        fields = ["id", "product", "product_name", "unit_cost", "is_primary"]


class SupplierSerializer(serializers.ModelSerializer):
    products = SupplierProductSerializer(many=True, read_only=True)

    class Meta:
        model = Supplier
        fields = [
            "id",
            "name",
            "document",
            "whatsapp",
            "email",
            "address",
            "declared_lead_time_days",
            "notes",
            "is_active",
            "products",
            "created_at",
        ]


class ItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product_variant.product.name", read_only=True)
    variant_name = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrderItem
        fields = ["id", "product_variant", "product_name", "variant_name", "quantity", "unit_cost", "received_quantity"]

    def get_variant_name(self, obj):
        v = obj.product_variant
        return " / ".join(x for x in [v.color, v.size] if x) or ""


class PurchaseOrderSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    items = ItemSerializer(many=True, read_only=True)
    requested_by_name = serializers.SerializerMethodField()
    whatsapp_url = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrder
        fields = [
            "id",
            "supplier",
            "supplier_name",
            "status",
            "status_display",
            "notes",
            "items",
            "requested_by_name",
            "requested_at",
            "confirmed_at",
            "shipped_at",
            "delivered_at",
            "finished_at",
            "whatsapp_url",
        ]

    def get_requested_by_name(self, obj):
        return obj.requested_by.get_full_name() if obj.requested_by else ""

    def get_whatsapp_url(self, obj):
        return services.link_whatsapp(obj) if obj.status == PurchaseOrder.AGUARDANDO else None


class NovoItemSerializer(serializers.Serializer):
    variant = serializers.PrimaryKeyRelatedField(queryset=ProductVariant.objects.all())
    quantity = serializers.IntegerField(min_value=1)
    unit_cost = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)


class NovaCompraSerializer(serializers.Serializer):
    supplier = serializers.PrimaryKeyRelatedField(queryset=Supplier.objects.all())
    items = NovoItemSerializer(many=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class SupplierViewSet(viewsets.ModelViewSet):
    serializer_class = SupplierSerializer
    permission_classes = [Compras]
    queryset = Supplier.objects.prefetch_related("products__product")

    def retrieve(self, request, *args, **kwargs):
        fornecedor = self.get_object()
        historico = fornecedor.purchase_orders.prefetch_related("items__product_variant__product")[:50]
        return Response(
            {
                **SupplierSerializer(fornecedor).data,
                **services.prazos_do_fornecedor(fornecedor),
                "historico": PurchaseOrderSerializer(historico, many=True).data,
            }
        )

    def destroy(self, request, *args, **kwargs):
        if self.get_object().purchase_orders.exists():
            return Response({"detail": "Fornecedor com histórico de compras: desative em vez de excluir."}, status=400)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post", "delete"])
    def products(self, request, pk=None):
        fornecedor = self.get_object()
        if request.method == "DELETE":
            SupplierProduct.objects.filter(supplier=fornecedor, product_id=request.query_params.get("product")).delete()
            return Response(SupplierSerializer(fornecedor).data)
        produto = get_object_or_404(Product, pk=request.data.get("product"))
        vinculo, _ = SupplierProduct.objects.update_or_create(
            supplier=fornecedor,
            product=produto,
            defaults={
                "unit_cost": request.data.get("unit_cost") or None,
                "is_primary": bool(request.data.get("is_primary")),
            },
        )
        if vinculo.is_primary:  # um único fornecedor principal por produto
            SupplierProduct.objects.filter(product=produto).exclude(pk=vinculo.pk).update(is_primary=False)
        return Response(SupplierSerializer(fornecedor).data)


class PurchaseOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PurchaseOrderSerializer
    permission_classes = [Compras]

    def get_queryset(self):
        qs = PurchaseOrder.objects.select_related("supplier", "requested_by").prefetch_related(
            "items__product_variant__product"
        )
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        if self.request.query_params.get("supplier"):
            qs = qs.filter(supplier_id=self.request.query_params["supplier"])
        return qs

    def create(self, request):
        entrada = NovaCompraSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        try:
            compra = services.criar_solicitacao(
                dados["supplier"],
                [(i["variant"], i["quantity"], i.get("unit_cost")) for i in dados["items"]],
                user=request.user,
                observacoes=dados.get("notes", ""),
            )
        except services.ErroCompra as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        registrar(request, AuditLog.COMPRAS, operacao="solicitar", compra=compra.id)
        return Response(PurchaseOrderSerializer(compra).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def advance(self, request, pk=None):
        try:
            compra = services.avancar(
                self.get_object(), request.data.get("status"), user=request.user, recebidos=request.data.get("received")
            )
        except services.ErroCompra as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        registrar(request, AuditLog.COMPRAS, operacao="status", compra=compra.id, status=compra.status)
        return Response(PurchaseOrderSerializer(compra).data)


class AlertasView(APIView):
    permission_classes = [Compras]

    def get(self, request):
        return Response(PurchaseOrderSerializer(services.pendentes_ha_mais_de(24), many=True).data)


class SugestoesView(APIView):
    permission_classes = [Compras]

    def get(self, request):
        return Response(services.sugestoes_de_compra())
