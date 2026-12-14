"""Identidade pública da loja: nome, logo e contatos exibidos no site.

O Decreto 7.962/2013 (comércio eletrônico) exige que a loja mostre, em local de destaque,
nome empresarial, CNPJ/CPF e formas de contato. Por isso este endpoint é público
(qualquer visitante lê), mas só a equipe da loja pode alterar.
"""

from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.shared.core.permissions import IsTenantStaff
from apps.shared.tenants.models import Tenant
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog


class StoreInfoSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = Tenant
        fields = ["name", "corporate_name", "trade_name", "cnpj", "email", "phone_number", "logo_url", "description"]
        # Razão social e CNPJ são dados cadastrais (contrato com a plataforma): não mudam por aqui
        read_only_fields = ["name", "corporate_name", "cnpj"]

    def get_name(self, obj):
        return obj.trade_name or obj.corporate_name


class StoreInfoView(APIView):
    """GET (público): dados da loja. PATCH (equipe): nome fantasia, logo, contatos e descrição."""

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.AllowAny()]
        return [IsTenantStaff()]

    def get(self, request):
        return Response(StoreInfoSerializer(request.tenant).data)

    def patch(self, request):
        serializer = StoreInfoSerializer(request.tenant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        registrar(
            request, AuditLog.CONFIGURACOES_ALTERADAS, secao="identidade", campos=sorted(serializer.validated_data)
        )
        return Response(serializer.data)
