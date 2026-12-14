from rest_framework import serializers, viewsets

from apps.modules.coupons.models import Coupon
from apps.shared.core.permissions import IsTenantStaff


class CouponSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coupon
        fields = [
            "id",
            "code",
            "description",
            "discount_type",
            "discount_value",
            "max_discount_value",
            "minimum_purchase_value",
            "usage_limit",
            "usage_limit_per_user",
            "usage_count",
            "start_date",
            "end_date",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["usage_count", "created_at"]

    def validate_code(self, value):
        codigo = value.strip().upper()
        if not codigo.replace("-", "").replace("_", "").isalnum():
            raise serializers.ValidationError("Use só letras, números, hífen ou sublinhado.")
        existe = Coupon.objects.filter(code=codigo).exclude(pk=getattr(self.instance, "pk", None))
        if existe.exists():
            raise serializers.ValidationError("Já existe um cupom com este código.")
        return codigo

    def validate(self, dados):
        tipo = dados.get("discount_type", getattr(self.instance, "discount_type", Coupon.PORCENTAGEM))
        valor = dados.get("discount_value", getattr(self.instance, "discount_value", 0))
        if tipo == Coupon.PORCENTAGEM and not (0 < valor <= 100):
            raise serializers.ValidationError({"discount_value": "A porcentagem deve estar entre 0 e 100."})
        if tipo == Coupon.VALOR_FIXO and valor <= 0:
            raise serializers.ValidationError({"discount_value": "Informe o valor do desconto."})
        inicio = dados.get("start_date", getattr(self.instance, "start_date", None))
        fim = dados.get("end_date", getattr(self.instance, "end_date", None))
        if inicio and fim and fim <= inicio:
            raise serializers.ValidationError({"end_date": "O fim precisa ser depois do início."})
        return dados


class CouponViewSet(viewsets.ModelViewSet):
    """Cupons da loja: só a equipe vê e gerencia.

    Cupom já usado não é apagado (os pedidos guardam a referência): desative-o (is_active=false).
    """

    serializer_class = CouponSerializer
    permission_classes = [IsTenantStaff]
    queryset = Coupon.objects.all()

    def destroy(self, request, *args, **kwargs):
        cupom = self.get_object()
        if cupom.usages.exists():
            from rest_framework.response import Response

            return Response({"detail": "Este cupom já foi usado em pedidos. Desative-o em vez de excluir."}, status=400)
        return super().destroy(request, *args, **kwargs)
