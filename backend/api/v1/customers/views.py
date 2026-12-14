"""Clientes (RF064). Acesso: dono ou cargo com o módulo "clientes".

GET   /api/v1/customers/?search=&recurring=1       lista com dados mascarados
GET   /api/v1/customers/indicators/?days=30         total, novos e recorrentes
GET   /api/v1/customers/<id>/                       perfil em seções
POST  /api/v1/customers/<id>/reveal-cpf/            CPF completo (só com pedido em andamento; auditado)
POST  /api/v1/customers/<id>/coupon/                cupom exclusivo {discount_type, discount_value, days}
GET/PATCH /api/v1/customers/settings/               regra de cliente recorrente
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.crm import services
from apps.modules.crm.models import ConfiguracaoClientes
from apps.shared.core.permissions import ModuloERP
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog

Clientes = ModuloERP("clientes")


class ClientesView(ListAPIView):
    permission_classes = [Clientes]

    def get_queryset(self):
        qs = services.buscar(self.request.query_params.get("search"))
        if self.request.query_params.get("recurring"):
            qs = qs.filter(pk__in=services.ids_recorrentes())
        return qs

    def list(self, request, *args, **kwargs):
        pagina = self.paginate_queryset(self.get_queryset())
        recorrentes = services.ids_recorrentes()
        dados = [
            {
                "id": c.pk,
                "nome": c.get_full_name(),
                "email": services.mascarar_email(c.email),
                "cpf": services.mascarar_cpf(c.cpf),
                "pedidos": c.pedidos,
                "total_gasto": str(c.total_gasto or "0.00"),
                "ultimo_pedido": c.ultimo_pedido,
                "recorrente": c.pk in recorrentes,
            }
            for c in pagina
        ]
        return self.get_paginated_response(dados)


class IndicadoresView(APIView):
    permission_classes = [Clientes]

    def get(self, request):
        try:
            dias = int(request.query_params.get("days", 30))
        except ValueError:
            dias = 30
        return Response(services.indicadores(dias if dias in (7, 30, 90) else 30))


def _cliente(pk):
    return get_object_or_404(services.clientes(), pk=pk)


class PerfilView(APIView):
    permission_classes = [Clientes]

    def get(self, request, pk):
        return Response(services.perfil(_cliente(pk)))


class RevelarCpfView(APIView):
    permission_classes = [Clientes]

    def post(self, request, pk):
        cliente = _cliente(pk)
        try:
            cpf = services.revelar_cpf(cliente)
        except services.ErroClientes as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_403_FORBIDDEN)
        # Quem viu o CPF de quem, e quando (LGPD: rastreabilidade do acesso a dado pessoal)
        registrar(request, AuditLog.DADOS_PESSOAIS_ACESSADOS, cliente=cliente.pk, dado="cpf")
        return Response({"cpf": cpf})


class CupomExclusivoView(APIView):
    permission_classes = [Clientes]

    def post(self, request, pk):
        cliente = _cliente(pk)
        try:
            cupom = services.criar_cupom_exclusivo(
                cliente,
                request.data.get("discount_type"),
                request.data.get("discount_value"),
                int(request.data.get("days") or 30),
                request.data.get("description") or "",
            )
        except (services.ErroClientes, ValueError) as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        # RF064.4 + RF084: fica no histórico de quem aplicou, para qual cliente e quando
        registrar(
            request,
            AuditLog.CUPOM_EXCLUSIVO,
            cliente=cliente.pk,
            cliente_nome=cliente.get_full_name(),
            cupom=cupom.code,
        )
        return Response({"code": cupom.code, "end_date": cupom.end_date}, status=status.HTTP_201_CREATED)


class ConfiguracaoView(APIView):
    permission_classes = [Clientes]

    def get(self, request):
        c = ConfiguracaoClientes.atual()
        return Response({"pedidos_minimos": c.pedidos_minimos, "dias": c.dias})

    def patch(self, request):
        c = ConfiguracaoClientes.atual()
        try:
            c.pedidos_minimos = max(1, int(request.data.get("pedidos_minimos", c.pedidos_minimos)))
            c.dias = max(1, int(request.data.get("dias", c.dias)))
        except ValueError:
            return Response({"detail": "Use números inteiros."}, status=400)
        c.save()
        return Response({"pedidos_minimos": c.pedidos_minimos, "dias": c.dias})
