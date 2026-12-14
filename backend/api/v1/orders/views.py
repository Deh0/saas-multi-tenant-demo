from django.shortcuts import get_object_or_404
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.coupons import services as cupons
from apps.modules.orders import devolucoes, services
from apps.modules.orders.models import Order, SolicitacaoDevolucao
from apps.shared.core.permissions import IsTenantStaff, is_tenant_staff
from apps.shared.core.throttling import LimiteDeTaxa
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog

from .serializers import (
    AddItemSerializer,
    CartSerializer,
    ChangeQuantitySerializer,
    CheckoutSerializer,
    CouponPreviewSerializer,
    OrderSerializer,
    PosSaleSerializer,
    ShippingQuoteSerializer,
)


def erro(mensagem):
    return Response({"detail": mensagem}, status=status.HTTP_400_BAD_REQUEST)


class CartViewSet(viewsets.ViewSet):
    """Carrinho do usuário logado, na loja acessada.

    GET    /api/v1/orders/cart/                  -> ver o carrinho
    POST   /api/v1/orders/cart/items/            -> adicionar {variant, quantity} (ou {product, quantity})
    PATCH  /api/v1/orders/cart/items/{id}/       -> alterar {quantity}
    DELETE /api/v1/orders/cart/items/{id}/       -> remover
    POST   /api/v1/orders/cart/coupon/           -> conferir um cupom {code} (prévia do desconto)
    POST   /api/v1/orders/cart/checkout/         -> finalizar a compra (gera o pedido)
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = None  # definido por ação (ex.: "cupom"); o DRF exige o atributo na classe

    def carrinho(self, request):
        return CartSerializer(services.obter_carrinho(request.user)).data

    def list(self, request):
        return Response(self.carrinho(request))

    @action(detail=False, methods=["post"], url_path="items")
    def add_item(self, request):
        entrada = AddItemSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            services.adicionar_item(request.user, entrada.validated_data["variant"], entrada.validated_data["quantity"])
        except services.RegraDeNegocio as e:
            return erro(str(e))
        return Response(self.carrinho(request), status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["patch", "delete"], url_path=r"items/(?P<item_id>\d+)")
    def item(self, request, item_id=None):
        # Busca o item só dentro do carrinho do próprio usuário (ninguém mexe no carrinho alheio).
        item = services.obter_carrinho(request.user).items.filter(pk=item_id).first()
        if item is None:
            return Response({"detail": "Item não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if request.method == "DELETE":
            item.delete()
            return Response(self.carrinho(request))
        entrada = ChangeQuantitySerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            services.alterar_quantidade(item, entrada.validated_data["quantity"])
        except services.RegraDeNegocio as e:
            return erro(str(e))
        return Response(self.carrinho(request))

    @action(detail=False, methods=["post"], url_path="shipping-quote")
    def shipping_quote(self, request):
        """Opções de frete para o carrinho: POST {"cep": "01310100"}."""
        entrada = ShippingQuoteSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            opcoes = services.cotar_frete(request.tenant, request.user, entrada.validated_data["cep"])
        except services.RegraDeNegocio as e:
            return erro(str(e))
        return Response(opcoes)

    # Limite por IP: impede um robô de "chutar" códigos de cupom até achar um válido
    @action(detail=False, methods=["post"], url_path="coupon", throttle_classes=[LimiteDeTaxa], throttle_scope="cupom")
    def coupon(self, request):
        """Confere um cupom no carrinho atual: POST {"code": "BEMVINDO"}.

        Só mostra a prévia; o desconto é calculado de novo (e o uso registrado) no checkout.
        """
        entrada = CouponPreviewSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        cart = services.obter_carrinho(request.user)
        subtotal = services.total_do_carrinho(cart)
        try:
            cupom = cupons.validar(entrada.validated_data["code"], request.user, subtotal)
        except cupons.CupomInvalido as e:
            return erro(str(e))
        desconto, _ = cupons.calcular(cupom, subtotal, 0)
        return Response(
            {
                "code": cupom.code,
                "description": cupom.description,
                "discount_type": cupom.discount_type,
                "discount": str(desconto),
                "free_shipping": cupom.discount_type == cupom.FRETE_GRATIS,
            }
        )

    @action(detail=False, methods=["post"])
    def checkout(self, request):
        """Finaliza a compra: POST {"address": {...}, "shipping_service": <id da cotação>}."""
        entrada = CheckoutSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            order = services.finalizar_compra(
                request.user,
                tenant=request.tenant,
                endereco=entrada.validated_data.get("address"),
                servico_frete=entrada.validated_data.get("shipping_service"),
                cupom=entrada.validated_data.get("coupon") or None,
            )
        except services.RegraDeNegocio as e:
            return erro(str(e))
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Pedidos.

    - Cliente: vê apenas os próprios pedidos e pode cancelar enquanto aguardam pagamento.
    - Equipe da loja: vê todos os pedidos da loja e confirma pagamentos.
    Filtro: ?status=awaiting_payment|payment_confirmed|canceled|...
    """

    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = (
            Order.objects.select_related("user", "sold_by", "coupon")
            .prefetch_related("items", "history", "payments", "shippings", "invoices", "devolucoes")
            .order_by("-created_at")
        )
        if not is_tenant_staff(self.request.user, self.request.tenant):
            qs = qs.filter(user=self.request.user)
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        return qs

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        try:
            order = services.cancelar_pedido(self.get_object(), user=request.user)
        except services.RegraDeNegocio as e:
            return erro(str(e))
        return Response(OrderSerializer(order).data)

    @action(detail=True, methods=["post"], url_path="return-request")
    def return_request(self, request, pk=None):
        """Cliente pede troca/devolução: POST {kind: regret|defect|exchange, reason}."""
        try:
            solicitacao = devolucoes.solicitar(
                request.user, self.get_object(), request.data.get("kind"), request.data.get("reason") or ""
            )
        except devolucoes.ErroDevolucao as e:
            return erro(str(e))
        return Response(DevolucaoSerializer(solicitacao).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="pos", permission_classes=[IsTenantStaff])
    def pos(self, request):
        """Venda no balcão (RF051): POST {items:[{variant, quantity}], payment_method, customer?, discount?}."""
        from apps.modules.orders import balcao

        entrada = PosSaleSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        try:
            cliente = None
            if dados.get("customer"):
                c = dados["customer"]
                cliente = balcao.cliente_por_cpf(c["cpf"], c.get("name", ""), c.get("surname", ""), c.get("email", ""))
            order = balcao.vender(
                request.user,
                [(i["variant"], i["quantity"]) for i in dados["items"]],
                dados["payment_method"],
                cliente=cliente,
                desconto=dados.get("discount") or 0,
            )
        except services.RegraDeNegocio as e:
            return erro(str(e))
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="export", permission_classes=[IsTenantStaff])
    def export(self, request):
        """Planilha CSV dos pedidos: GET ?start=2026-12-01&end=2026-12-31 (datas opcionais)."""
        from django.http import HttpResponse
        from django.utils.dateparse import parse_date

        from apps.modules.orders.exportacao import pedidos_em_csv
        from apps.shared.users.auditoria import registrar
        from apps.shared.users.models import AuditLog

        inicio = parse_date(request.query_params.get("start") or "") if request.query_params.get("start") else None
        fim = parse_date(request.query_params.get("end") or "") if request.query_params.get("end") else None
        # A planilha tem CPF e e-mail dos clientes: fica registrado quem baixou (LGPD)
        registrar(request, AuditLog.DADOS_EXPORTADOS, tipo="pedidos_csv", inicio=str(inicio), fim=str(fim))
        resposta = HttpResponse(pedidos_em_csv(inicio, fim), content_type="text/csv; charset=utf-8")
        resposta["Content-Disposition"] = 'attachment; filename="pedidos.csv"'
        return resposta

    @action(detail=False, methods=["get"], url_path="summary", permission_classes=[IsTenantStaff])
    def summary(self, request):
        """Resumo de vendas para o painel: GET ?days=30 (7 a 365)."""
        try:
            dias = min(max(int(request.query_params.get("days", 30)), 7), 365)
        except ValueError:
            dias = 30
        return Response(services.resumo_de_vendas(dias))

    @action(detail=True, methods=["post"], url_path="status", permission_classes=[IsTenantStaff])
    def change_status(self, request, pk=None):
        """POST {"status": "in_production|ready_to_ship|shipped|delivered"} (só a equipe)."""
        try:
            order = services.avancar_status(self.get_object(), request.data.get("status"), user=request.user)
        except services.RegraDeNegocio as e:
            return erro(str(e))
        return Response(OrderSerializer(order).data)

    @action(detail=True, methods=["post"], url_path="mark-paid", permission_classes=[IsTenantStaff])
    def mark_paid(self, request, pk=None):
        try:
            order = services.marcar_como_pago(self.get_object(), user=request.user)
        except services.RegraDeNegocio as e:
            return erro(str(e))
        return Response(OrderSerializer(order).data)


# ------------------------------------------------------------------ trocas e devoluções (RF052)


class DevolucaoSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    customer = serializers.CharField(source="order.user.get_full_name", read_only=True)
    order_total = serializers.DecimalField(source="order.total_price", max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = SolicitacaoDevolucao
        fields = [
            "id",
            "order",
            "order_total",
            "customer",
            "kind",
            "kind_display",
            "reason",
            "status",
            "status_display",
            "response",
            "created_at",
            "decided_at",
        ]


class DevolucoesDaEquipeView(ListAPIView):
    """GET /api/v1/orders/returns/?status=pending: solicitações para a equipe analisar."""

    serializer_class = DevolucaoSerializer
    permission_classes = [IsTenantStaff]

    def get_queryset(self):
        qs = SolicitacaoDevolucao.objects.select_related("order__user")
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        return qs


class DecidirDevolucaoView(APIView):
    """POST {accept: bool, response, return_to_stock}: aceitar (reembolso automático) ou recusar."""

    permission_classes = [IsTenantStaff]

    def post(self, request, pk):
        solicitacao = get_object_or_404(SolicitacaoDevolucao, pk=pk)
        aceitar = str(request.data.get("accept")).lower() in ("true", "1")
        devolver = str(request.data.get("return_to_stock", True)).lower() not in ("false", "0")
        try:
            solicitacao = devolucoes.decidir(
                solicitacao, request.user, aceitar, request.data.get("response") or "", devolver_ao_estoque=devolver
            )
        except devolucoes.ErroDevolucao as e:
            return erro(str(e))
        registrar(request, AuditLog.PEDIDO_STATUS, pedido=solicitacao.order_id, operacao="devolucao", aceita=aceitar)
        return Response(DevolucaoSerializer(solicitacao).data)


class ConcluirDevolucaoView(APIView):
    permission_classes = [IsTenantStaff]

    def post(self, request, pk):
        try:
            solicitacao = devolucoes.concluir(get_object_or_404(SolicitacaoDevolucao, pk=pk), request.user)
        except devolucoes.ErroDevolucao as e:
            return erro(str(e))
        return Response(DevolucaoSerializer(solicitacao).data)
