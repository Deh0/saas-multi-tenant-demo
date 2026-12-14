"""Financeiro (RF066/RF067). Acesso: dono da loja ou cargo com o módulo "financeiro".

GET/POST        /api/v1/finance/categories/
GET/POST        /api/v1/finance/entries/?kind=&status=open|paid|overdue&start=&end=&category=
PATCH/DELETE    /api/v1/finance/entries/<id>/
POST            /api/v1/finance/entries/<id>/pay/        {paid_at?}
GET             /api/v1/finance/cashflow/?start=&end=    fluxo de caixa e lucro do período
GET             /api/v1/finance/upcoming/                contas vencidas ou a vencer em 7 dias
GET             /api/v1/finance/export/?start=&end=      planilha CSV do período
"""

import calendar
from decimal import Decimal, InvalidOperation

from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.finance import services
from apps.modules.finance.models import CategoriaFinanceira, Lancamento, MetaDeVendas
from apps.shared.core.csv import celula_dinheiro, celula_texto, planilha_csv
from apps.shared.core.permissions import ModuloERP
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog

Financeiro = ModuloERP("financeiro")


def periodo(request):
    """?start=&end= (padrão: mês atual)."""
    hoje = timezone.localdate()
    inicio = parse_date(request.query_params.get("start") or "") or hoje.replace(day=1)
    fim = parse_date(request.query_params.get("end") or "") or hoje.replace(
        day=calendar.monthrange(hoje.year, hoje.month)[1]
    )
    return inicio, fim


class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoriaFinanceira
        fields = ["id", "name", "kind", "is_active", "system_key"]
        read_only_fields = ["system_key"]


class LancamentoSerializer(serializers.ModelSerializer):
    status = serializers.CharField(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Lancamento
        fields = [
            "id",
            "kind",
            "category",
            "category_name",
            "description",
            "amount",
            "due_date",
            "paid_at",
            "status",
            "source",
            "order",
            "notes",
            "created_by_name",
            "created_at",
        ]
        read_only_fields = ["source", "order", "created_by_name", "created_at"]

    def get_created_by_name(self, obj):
        return obj.created_by.get_full_name() if obj.created_by else "Sistema"

    def validate(self, dados):
        categoria = dados.get("category", getattr(self.instance, "category", None))
        tipo = dados.get("kind", getattr(self.instance, "kind", None))
        if categoria and tipo and categoria.kind != tipo:
            raise serializers.ValidationError({"category": "A categoria não é deste tipo (entrada/saída)."})
        if self.instance and self.instance.source:
            # Lançamentos automáticos (venda/estorno) refletem o pedido: não se editam à mão
            raise serializers.ValidationError("Lançamento automático de pedido: não pode ser alterado.")
        return dados


class CategoriaViewSet(viewsets.ModelViewSet):
    serializer_class = CategoriaSerializer
    permission_classes = [Financeiro]
    pagination_class = None

    def get_queryset(self):
        services.garantir_categorias_padrao()
        return CategoriaFinanceira.objects.all()

    def destroy(self, request, *args, **kwargs):
        categoria = self.get_object()
        if categoria.system_key or categoria.lancamentos.exists():
            return Response({"detail": "Categoria em uso ou do sistema: desative em vez de excluir."}, status=400)
        return super().destroy(request, *args, **kwargs)


class LancamentoViewSet(viewsets.ModelViewSet):
    serializer_class = LancamentoSerializer
    permission_classes = [Financeiro]

    def get_queryset(self):
        qs = Lancamento.objects.select_related("category", "created_by")
        p = self.request.query_params
        if p.get("kind"):
            qs = qs.filter(kind=p["kind"])
        if p.get("category"):
            qs = qs.filter(category_id=p["category"])
        hoje = timezone.localdate()
        if p.get("status") == "paid":
            qs = qs.filter(paid_at__isnull=False)
        elif p.get("status") == "open":
            qs = qs.filter(paid_at__isnull=True, due_date__gte=hoje)
        elif p.get("status") == "overdue":
            qs = qs.filter(paid_at__isnull=True, due_date__lt=hoje)
        if p.get("start"):
            qs = qs.filter(due_date__gte=parse_date(p["start"]))
        if p.get("end"):
            qs = qs.filter(due_date__lte=parse_date(p["end"]))
        return qs

    def perform_create(self, serializer):
        lancamento = serializer.save(created_by=self.request.user)
        registrar(self.request, AuditLog.FINANCEIRO, operacao="criar", lancamento=lancamento.id)

    def perform_update(self, serializer):
        lancamento = serializer.save()
        registrar(self.request, AuditLog.FINANCEIRO, operacao="alterar", lancamento=lancamento.id)

    def destroy(self, request, *args, **kwargs):
        lancamento = self.get_object()
        if lancamento.source:
            return Response({"detail": "Lançamento automático de pedido: não pode ser excluído."}, status=400)
        registrar(
            request,
            AuditLog.FINANCEIRO,
            operacao="excluir",
            lancamento=lancamento.id,
            valor=str(lancamento.amount),
            descricao=lancamento.description,
        )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        lancamento = self.get_object()
        try:
            services.pagar(lancamento, parse_date(request.data.get("paid_at") or ""))
        except services.ErroFinanceiro as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        registrar(request, AuditLog.FINANCEIRO, operacao="pagar", lancamento=lancamento.id)
        return Response(LancamentoSerializer(lancamento).data)


class FluxoDeCaixaView(APIView):
    permission_classes = [Financeiro]

    def get(self, request):
        inicio, fim = periodo(request)
        return Response(services.fluxo_de_caixa(inicio, fim))


class ContasProximasView(APIView):
    permission_classes = [Financeiro]

    def get(self, request):
        contas = services.contas_proximas().select_related("category", "created_by")
        return Response(LancamentoSerializer(contas, many=True).data)


class ExportarView(APIView):
    """RF067.2.4: relatório do período em CSV (abre no Excel) para mandar à contabilidade."""

    permission_classes = [Financeiro]

    def get(self, request):
        inicio, fim = periodo(request)
        resumo = services.fluxo_de_caixa(inicio, fim)
        linhas = [
            [
                lanc.due_date.strftime("%d/%m/%Y"),
                lanc.paid_at.strftime("%d/%m/%Y") if lanc.paid_at else "",
                lanc.get_kind_display(),
                celula_texto(lanc.category.name),
                celula_texto(lanc.description),
                celula_dinheiro(lanc.amount if lanc.kind == "income" else -lanc.amount),
                {"paid": "Pago", "open": "Em aberto", "overdue": "Vencido"}[lanc.status],
            ]
            for lanc in Lancamento.objects.filter(due_date__gte=inicio, due_date__lte=fim)
            .select_related("category")
            .order_by("due_date", "id")
        ]
        linhas += [[], ["Resumo do período (regime de caixa)"]]
        for rotulo, chave in [
            ("Saldo inicial", "saldo_inicial"),
            ("Entradas", "entradas"),
            ("Saídas", "saidas"),
            ("Saldo final", "saldo_final"),
            ("Lucro líquido", "lucro_liquido"),
        ]:
            linhas.append([rotulo, celula_dinheiro(resumo[chave])])
        conteudo = planilha_csv(
            ["Vencimento", "Pago em", "Tipo", "Categoria", "Descrição", "Valor (R$)", "Situação"], linhas
        )
        registrar(request, AuditLog.DADOS_EXPORTADOS, tipo="financeiro_csv", inicio=str(inicio), fim=str(fim))
        resposta = HttpResponse(conteudo, content_type="text/csv; charset=utf-8")
        resposta["Content-Disposition"] = f'attachment; filename="financeiro-{inicio}-a-{fim}.csv"'
        return resposta


class MetaView(APIView):
    """GET/PUT /api/v1/finance/goal/?month=2026-12 {amount}: meta de vendas do mês (RF045)."""

    permission_classes = [Financeiro]

    def _mes(self, request):
        texto = request.query_params.get("month") or request.data.get("month") or ""
        data = parse_date(f"{texto}-01") if len(texto) == 7 else None
        return (data or timezone.localdate()).replace(day=1)

    def get(self, request):
        meta = MetaDeVendas.objects.filter(month=self._mes(request)).first()
        return Response({"month": self._mes(request).isoformat()[:7], "amount": str(meta.amount) if meta else None})

    def put(self, request):
        try:
            valor = Decimal(str(request.data.get("amount")))
            if valor <= 0:
                raise ValueError
        except (ValueError, InvalidOperation):
            return Response({"amount": ["Informe um valor maior que zero."]}, status=400)
        mes = self._mes(request)
        MetaDeVendas.objects.update_or_create(month=mes, defaults={"amount": valor})
        registrar(request, AuditLog.FINANCEIRO, operacao="meta", mes=mes.isoformat()[:7], valor=str(valor))
        return Response({"month": mes.isoformat()[:7], "amount": str(valor)})
