"""Campanhas (RF072). Equipe da loja (o desconto é aplicado automaticamente na vitrine).

GET/POST         /api/v1/campaigns/              {name, description, discount_type, discount_value,
                                                   start_at, end_at, is_active, products:[ids], collections:[ids]}
GET/PATCH/DELETE /api/v1/campaigns/<id>/         o detalhe traz o desempenho (RF072.2)
"""

from rest_framework import serializers, viewsets
from rest_framework.response import Response

from apps.modules.campaigns import services
from apps.modules.campaigns.models import Campanha
from apps.shared.core.permissions import IsTenantStaff


class CampanhaSerializer(serializers.ModelSerializer):
    vigente = serializers.SerializerMethodField()

    class Meta:
        model = Campanha
        fields = [
            "id",
            "name",
            "description",
            "discount_type",
            "discount_value",
            "start_at",
            "end_at",
            "is_active",
            "products",
            "collections",
            "vigente",
        ]

    def get_vigente(self, obj):
        from django.utils import timezone

        return obj.is_active and obj.start_at <= timezone.now() < obj.end_at

    def validate(self, dados):
        tipo = dados.get("discount_type", getattr(self.instance, "discount_type", Campanha.PORCENTAGEM))
        valor = dados.get("discount_value", getattr(self.instance, "discount_value", 0))
        if tipo == Campanha.PORCENTAGEM and valor >= 100:
            raise serializers.ValidationError({"discount_value": "A porcentagem deve ser menor que 100."})
        inicio = dados.get("start_at", getattr(self.instance, "start_at", None))
        fim = dados.get("end_at", getattr(self.instance, "end_at", None))
        if inicio and fim and fim <= inicio:
            raise serializers.ValidationError({"end_at": "O fim precisa ser depois do início."})
        return dados


class CampanhaViewSet(viewsets.ModelViewSet):
    serializer_class = CampanhaSerializer
    permission_classes = [IsTenantStaff]
    queryset = Campanha.objects.prefetch_related("products", "collections")

    def retrieve(self, request, *args, **kwargs):
        campanha = self.get_object()
        return Response({**CampanhaSerializer(campanha).data, "desempenho": services.desempenho(campanha)})
