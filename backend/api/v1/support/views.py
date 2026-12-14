"""Suporte da loja com a plataforma (RF080). Equipe da loja.

GET/POST /api/v1/support/?search=&status=      chamados DESTA loja / abrir {subject, category, text}
GET      /api/v1/support/<id>/                  conversa
POST     /api/v1/support/<id>/reply/            {text}
POST     /api/v1/support/<id>/close/

Segurança multi-tenant: a tabela é compartilhada (schema público), então TODA consulta filtra
por request.tenant. O id na URL nunca basta: chamado de outra loja responde 404.
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.generics import ListCreateAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.shared.core.permissions import IsTenantStaff
from apps.shared.support import services
from apps.shared.support.models import Chamado


class MensagemSerializer(serializers.Serializer):
    author_kind = serializers.CharField()
    author_name = serializers.CharField()
    text = serializers.CharField()
    created_at = serializers.DateTimeField()


class ChamadoSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    category_display = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Chamado
        fields = [
            "id",
            "protocol",
            "subject",
            "category",
            "category_display",
            "status",
            "status_display",
            "opened_by_name",
            "created_at",
            "updated_at",
            "quote_amount",
            "quote_days",
            "quote_status",
        ]


class NovoChamadoSerializer(serializers.Serializer):
    subject = serializers.CharField(max_length=150)
    category = serializers.ChoiceField(choices=[c for c, _ in Chamado.CATEGORIAS])
    text = serializers.CharField(max_length=5000)


def chamados_da_loja(request):
    return Chamado.objects.filter(tenant=request.tenant)


class ChamadosView(ListCreateAPIView):
    serializer_class = ChamadoSerializer
    permission_classes = [IsTenantStaff]

    def get_queryset(self):
        qs = chamados_da_loja(self.request)
        termo = (self.request.query_params.get("search") or "").strip()
        if termo:  # RF080.4
            qs = qs.filter(Q(protocol__icontains=termo) | Q(subject__icontains=termo))
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        return qs

    def create(self, request, *args, **kwargs):
        entrada = NovoChamadoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        try:
            chamado = services.abrir(request.tenant, request.user, d["subject"], d["category"], d["text"])
        except services.ErroSuporte as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ChamadoSerializer(chamado).data, status=status.HTTP_201_CREATED)


class ChamadoView(APIView):
    permission_classes = [IsTenantStaff]

    def get(self, request, pk):
        chamado = get_object_or_404(chamados_da_loja(request), pk=pk)
        return Response(
            {
                **ChamadoSerializer(chamado).data,
                "mensagens": MensagemSerializer(chamado.mensagens.all(), many=True).data,
            }
        )


class ResponderView(APIView):
    permission_classes = [IsTenantStaff]

    def post(self, request, pk):
        chamado = get_object_or_404(chamados_da_loja(request), pk=pk)
        texto = (request.data.get("text") or "").strip()
        if not texto:
            return Response({"text": ["Escreva a mensagem."]}, status=400)
        try:
            services.responder_pela_loja(chamado, request.user, texto)
        except services.ErroSuporte as erro:
            return Response({"detail": str(erro)}, status=400)
        return Response(ChamadoSerializer(chamado).data)


class EncerrarView(APIView):
    permission_classes = [IsTenantStaff]

    def post(self, request, pk):
        chamado = get_object_or_404(chamados_da_loja(request), pk=pk)
        chamado.status = "closed"
        chamado.save(update_fields=["status", "updated_at"])
        return Response(ChamadoSerializer(chamado).data)


class OrcamentoView(APIView):
    """POST {accept: bool}: a loja aceita (vira conta a pagar) ou recusa o orçamento (RF081)."""

    permission_classes = [IsTenantStaff]

    def post(self, request, pk):
        from apps.shared.core.permissions import eh_dono

        if not eh_dono(request.user):
            return Response({"detail": "Só o dono da loja aprova orçamentos."}, status=403)
        chamado = get_object_or_404(chamados_da_loja(request), pk=pk)
        aceitar = str(request.data.get("accept")).lower() in ("true", "1")
        try:
            services.decidir_orcamento(chamado, request.user, aceitar)
        except services.ErroSuporte as erro:
            return Response({"detail": str(erro)}, status=400)
        return Response(ChamadoSerializer(chamado).data)
