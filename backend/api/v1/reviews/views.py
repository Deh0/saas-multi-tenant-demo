"""Avaliações de produtos.

GET  /api/v1/reviews/?product=<id>         -> avaliações PUBLICADAS do produto + média (público)
POST /api/v1/reviews/                       -> avaliar {product, rating, title, comment} (cliente que comprou)
GET  /api/v1/reviews/mine/                  -> minhas avaliações
GET  /api/v1/reviews/moderation/?status=    -> fila de moderação (equipe)
POST /api/v1/reviews/<id>/moderate/         -> {status: approved|rejected, store_reply} (equipe)
"""

from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.catalog.models import Product
from apps.modules.reviews import services
from apps.modules.reviews.models import Review
from apps.shared.core.permissions import IsTenantStaff
from apps.shared.core.throttling import LimiteDeTaxa


class PublicReviewSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ["id", "rating", "title", "comment", "store_reply", "author", "created_at"]

    def get_author(self, obj):
        return services.nome_publico(obj.user)


class StaffReviewSerializer(PublicReviewSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    order = serializers.IntegerField(source="order_id", read_only=True)

    class Meta(PublicReviewSerializer.Meta):
        fields = PublicReviewSerializer.Meta.fields + ["status", "product", "product_name", "order"]


class MyReviewSerializer(StaffReviewSerializer):
    class Meta(StaffReviewSerializer.Meta):
        pass


class NewReviewSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    rating = serializers.IntegerField(min_value=1, max_value=5)
    title = serializers.CharField(max_length=100, required=False, allow_blank=True)
    comment = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class ReviewsView(APIView):
    throttle_classes = [LimiteDeTaxa]
    throttle_scope = None

    def get_permissions(self):
        if self.request.method == "GET":
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated()]

    def get_throttles(self):
        # Limita só a criação (evita spam de avaliações); a leitura é livre
        self.throttle_scope = "avaliacao" if self.request.method == "POST" else None
        return super().get_throttles() if self.throttle_scope else []

    def get(self, request):
        produto = get_object_or_404(Product, pk=request.query_params.get("product") or 0, status="active")
        publicadas = Review.objects.filter(product=produto, status=Review.APROVADA).select_related("user")[:50]
        return Response(
            {"summary": services.resumo(produto), "results": PublicReviewSerializer(publicadas, many=True).data}
        )

    def post(self, request):
        entrada = NewReviewSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = entrada.validated_data
        try:
            review = services.avaliar(
                request.user, dados["product"], dados["rating"], dados.get("title", ""), dados.get("comment", "")
            )
        except services.AvaliacaoNaoPermitida as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(MyReviewSerializer(review).data, status=status.HTTP_201_CREATED)


class MyReviewsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        minhas = Review.objects.filter(user=request.user).select_related("product", "user")
        return Response(MyReviewSerializer(minhas, many=True).data)


class ModerationView(APIView):
    permission_classes = [IsTenantStaff]

    def get(self, request):
        fila = Review.objects.select_related("product", "user")
        filtro = request.query_params.get("status", Review.PENDENTE)
        if filtro:
            fila = fila.filter(status=filtro)
        return Response(StaffReviewSerializer(fila[:200], many=True).data)


class ModerateView(APIView):
    permission_classes = [IsTenantStaff]

    def post(self, request, review_id):
        review = get_object_or_404(Review, pk=review_id)
        novo = request.data.get("status")
        if novo not in (Review.APROVADA, Review.RECUSADA):
            return Response({"status": ["Use approved ou rejected."]}, status=status.HTTP_400_BAD_REQUEST)
        review.status = novo
        review.store_reply = (request.data.get("store_reply") or "")[:1000]
        review.save(update_fields=["status", "store_reply", "updated_at"])
        return Response(StaffReviewSerializer(review).data)
