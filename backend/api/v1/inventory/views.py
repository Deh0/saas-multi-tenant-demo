from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.modules.inventory import services
from apps.modules.inventory.models import Stock
from apps.shared.core.permissions import IsTenantStaff

from .serializers import MovementInputSerializer, StockMovementSerializer, StockSerializer


class StockViewSet(viewsets.ReadOnlyModelViewSet):
    """Consulta de estoque e movimentações. Somente para a equipe da loja.

    GET  /api/v1/inventory/stocks/                 -> posição de estoque (uma linha por variação)
    GET  /api/v1/inventory/stocks/{id}/movements/  -> histórico de um item
    POST /api/v1/inventory/stocks/move/            -> entrada, saída ou ajuste
    """

    serializer_class = StockSerializer
    permission_classes = [IsTenantStaff]

    def get_queryset(self):
        # Sem filtro por tenant: a tabela de estoque é do schema da loja acessada.
        return Stock.objects.select_related("product_variant__product").order_by(
            "product_variant__product__name", "product_variant__id"
        )

    @action(detail=True, methods=["get"])
    def movements(self, request, pk=None):
        movimentos = self.get_object().movements.select_related("user").order_by("-created_at")
        return Response(StockMovementSerializer(movimentos, many=True).data)

    @action(detail=False, methods=["post"])
    def move(self, request):
        entrada = MovementInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        variante = dados.get("variant") or services.variacao_padrao(dados["product"])
        try:
            stock = services.movimentar(
                variante,
                tipo=dados["movement_type"],
                quantidade=dados["quantity"],
                user=request.user,
                motivo=dados.get("reason") or None,
            )
        except (services.EstoqueInsuficiente, ValueError) as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(StockSerializer(stock).data, status=status.HTTP_200_OK)
