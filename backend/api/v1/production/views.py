"""Produção (RF069 a RF071). Acesso: dono ou cargo com o módulo "producao".

GET/POST  /api/v1/production/orders/                 {variant, quantity, start_date?, due_date?, responsible?,
                                                       stages:[{name, responsible?, due_date?}],
                                                       materials:[{variant, quantity_per_unit}], notes?}
POST      /api/v1/production/orders/<id>/start/
POST      /api/v1/production/orders/<id>/finish/      {produced_quantity}
POST      /api/v1/production/orders/<id>/cancel/
POST      /api/v1/production/stages/<id>/done/
GET       /api/v1/production/indicators/?days=30
GET/PUT   /api/v1/production/times/                   [{product, days}] tempo médio de produção (RF069)
"""

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.catalog.models import Product, ProductVariant
from apps.modules.production import services
from apps.modules.production.models import EtapaDeProducao, OrdemDeProducao, TempoDeProducao
from apps.shared.core.permissions import ModuloERP, is_tenant_staff

Producao = ModuloERP("producao")


def nome(user):
    return user.get_full_name() if user else None


class EtapaSerializer(serializers.ModelSerializer):
    responsible_name = serializers.SerializerMethodField()
    done_by_name = serializers.SerializerMethodField()

    class Meta:
        model = EtapaDeProducao
        fields = ["id", "name", "sequence", "responsible", "responsible_name", "due_date", "done_at", "done_by_name"]

    def get_responsible_name(self, obj):
        return nome(obj.responsible)

    def get_done_by_name(self, obj):
        return nome(obj.done_by)


class OrdemSerializer(serializers.ModelSerializer):
    product_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="status_exibido", read_only=True)
    atrasada = serializers.BooleanField(read_only=True)
    dias_de_atraso = serializers.IntegerField(read_only=True)
    responsible_name = serializers.SerializerMethodField()
    finished_by_name = serializers.SerializerMethodField()
    etapas = EtapaSerializer(many=True, read_only=True)
    materiais = serializers.SerializerMethodField()

    class Meta:
        model = OrdemDeProducao
        fields = [
            "id",
            "product_variant",
            "product_name",
            "quantity",
            "start_date",
            "due_date",
            "status",
            "status_display",
            "atrasada",
            "dias_de_atraso",
            "responsible",
            "responsible_name",
            "produced_quantity",
            "finished_by_name",
            "finished_at",
            "notes",
            "etapas",
            "materiais",
        ]

    def get_product_name(self, obj):
        v = obj.product_variant
        return " / ".join(x for x in [v.product.name, v.color, v.size] if x)

    def get_responsible_name(self, obj):
        return nome(obj.responsible)

    def get_finished_by_name(self, obj):
        return nome(obj.finished_by)

    def get_materiais(self, obj):
        return [{"produto": str(m.product_variant), "por_unidade": m.quantity_per_unit} for m in obj.materiais.all()]


def _equipe():
    return get_user_model().objects.filter(is_active=True)


class NovaEtapaSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    responsible = serializers.PrimaryKeyRelatedField(queryset=_equipe(), required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)


class NovoMaterialSerializer(serializers.Serializer):
    variant = serializers.PrimaryKeyRelatedField(queryset=ProductVariant.objects.all())
    quantity_per_unit = serializers.IntegerField(min_value=1)


class NovaOrdemSerializer(serializers.Serializer):
    variant = serializers.PrimaryKeyRelatedField(queryset=ProductVariant.objects.select_related("product"))
    quantity = serializers.IntegerField(min_value=1)
    start_date = serializers.DateField(required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    responsible = serializers.PrimaryKeyRelatedField(queryset=_equipe(), required=False, allow_null=True)
    stages = NovaEtapaSerializer(many=True, required=False)
    materials = NovoMaterialSerializer(many=True, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, dados):
        # Responsáveis precisam ser da equipe desta loja (cliente não é responsável por produção)
        pessoas = [dados.get("responsible")] + [e.get("responsible") for e in dados.get("stages", [])]
        if any(p is not None and not is_tenant_staff(p) for p in pessoas):
            raise serializers.ValidationError("O responsável precisa ser da equipe da loja.")
        return dados


class OrdemViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = OrdemSerializer
    permission_classes = [Producao]

    def get_queryset(self):
        qs = OrdemDeProducao.objects.select_related(
            "product_variant__product", "responsible", "finished_by"
        ).prefetch_related("etapas__responsible", "etapas__done_by", "materiais__product_variant__product")
        filtro = self.request.query_params.get("status")
        if filtro == "open":
            qs = qs.filter(status__in=[OrdemDeProducao.AGUARDANDO, OrdemDeProducao.EM_PRODUCAO])
        elif filtro:
            qs = qs.filter(status=filtro)
        return qs

    def create(self, request):
        entrada = NovaOrdemSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        try:
            ordem = services.criar(
                d["variant"],
                d["quantity"],
                user=request.user,
                inicio=d.get("start_date"),
                prazo=d.get("due_date"),
                responsavel=d.get("responsible"),
                etapas=d.get("stages"),
                materiais=[(m["variant"], m["quantity_per_unit"]) for m in d.get("materials", [])],
                observacoes=d.get("notes", ""),
            )
        except services.ErroProducao as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrdemSerializer(ordem).data, status=status.HTTP_201_CREATED)

    def _acao(self, funcao, *args):
        try:
            ordem = funcao(self.get_object(), *args)
        except services.ErroProducao as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrdemSerializer(self.get_queryset().get(pk=ordem.pk)).data)

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        return self._acao(services.iniciar)

    @action(detail=True, methods=["post"])
    def finish(self, request, pk=None):
        try:
            quantidade = int(request.data.get("produced_quantity"))
        except (TypeError, ValueError):
            return Response({"produced_quantity": ["Informe a quantidade produzida."]}, status=400)
        return self._acao(lambda o: services.concluir(o, quantidade, request.user))

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._acao(services.cancelar)


class EtapaConcluirView(APIView):
    permission_classes = [Producao]

    def post(self, request, pk):
        try:
            etapa = services.concluir_etapa(get_object_or_404(EtapaDeProducao, pk=pk), request.user)
        except services.ErroProducao as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(EtapaSerializer(etapa).data)


class IndicadoresView(APIView):
    permission_classes = [Producao]

    def get(self, request):
        try:
            dias = int(request.query_params.get("days", 30))
        except ValueError:
            dias = 30
        return Response(services.indicadores(dias if dias in (1, 30, 90) else 30))


class TemposView(APIView):
    permission_classes = [Producao]

    def get(self, request):
        return Response(
            [
                {"product": t.product_id, "product_name": t.product.name, "days": t.days}
                for t in TempoDeProducao.objects.select_related("product")
            ]
        )

    def put(self, request):
        produto = get_object_or_404(Product, pk=request.data.get("product"))
        try:
            dias = int(request.data.get("days"))
            if dias < 1:
                raise ValueError
        except (TypeError, ValueError):
            return Response({"days": ["Informe um número de dias maior que zero."]}, status=400)
        TempoDeProducao.objects.update_or_create(product=produto, defaults={"days": dias})
        return Response({"product": produto.pk, "product_name": produto.name, "days": dias})


class EquipeView(APIView):
    """Nomes da equipe ativa, para escolher responsáveis (sem dados pessoais além do nome)."""

    permission_classes = [Producao]

    def get(self, request):
        from apps.modules.notifications.services import equipe

        return Response([{"id": p.pk, "nome": p.get_full_name()} for p in equipe()])
