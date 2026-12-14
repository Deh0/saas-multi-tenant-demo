"""Regras da produção (RF069 a RF071)."""

from datetime import timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.modules.inventory import services as estoque

from .models import EtapaDeProducao, MaterialDaOrdem, OrdemDeProducao, TempoDeProducao


class ErroProducao(Exception):
    pass


def prazo_sugerido(variacao, inicio=None):
    """RF069: início + tempo médio cadastrado para o produto (padrão: 7 dias)."""
    inicio = inicio or timezone.localdate()
    tempo = TempoDeProducao.objects.filter(product=variacao.product).first()
    return inicio + timedelta(days=tempo.days if tempo else 7)


@transaction.atomic
def criar(
    variacao,
    quantidade,
    user=None,
    inicio=None,
    prazo=None,
    responsavel=None,
    etapas=None,
    materiais=None,
    observacoes="",
):
    """etapas: [{"name", "responsible", "due_date"}]; materiais: [(variacao, quantidade_por_unidade)]."""
    inicio = inicio or timezone.localdate()
    prazo = prazo or prazo_sugerido(variacao, inicio)
    if prazo < inicio:
        raise ErroProducao("O prazo não pode ser antes do início.")
    ordem = OrdemDeProducao.objects.create(
        product_variant=variacao,
        quantity=quantidade,
        start_date=inicio,
        due_date=prazo,
        responsible=responsavel,
        created_by=user,
        notes=observacoes,
    )
    for numero, etapa in enumerate(etapas or [], start=1):
        EtapaDeProducao.objects.create(
            ordem=ordem,
            name=etapa["name"],
            sequence=numero,
            responsible=etapa.get("responsible"),
            due_date=etapa.get("due_date"),
        )
    for material, por_unidade in materiais or []:
        if material.pk == variacao.pk:
            raise ErroProducao("A peça não pode ser matéria-prima dela mesma.")
        MaterialDaOrdem.objects.create(ordem=ordem, product_variant=material, quantity_per_unit=por_unidade)
    return ordem


def iniciar(ordem):
    if ordem.status != OrdemDeProducao.AGUARDANDO:
        raise ErroProducao("Esta ordem já foi iniciada.")
    ordem.status = OrdemDeProducao.EM_PRODUCAO
    ordem.save(update_fields=["status"])
    return ordem


def concluir_etapa(etapa, user):
    if etapa.ordem.status != OrdemDeProducao.EM_PRODUCAO:
        raise ErroProducao("Inicie a ordem antes de concluir etapas.")
    if etapa.done_at:
        raise ErroProducao("Esta etapa já foi concluída.")
    anterior = etapa.ordem.etapas.filter(sequence__lt=etapa.sequence, done_at__isnull=True).first()
    if anterior:
        raise ErroProducao(f'Conclua antes a etapa "{anterior.name}".')
    etapa.done_at = timezone.now()
    etapa.done_by = user
    etapa.save(update_fields=["done_at", "done_by"])
    return etapa


@transaction.atomic
def concluir(ordem, quantidade_produzida, user=None):
    """RF070.2: a peça pronta entra no estoque e a matéria-prima usada sai (tudo ou nada)."""
    ordem = OrdemDeProducao.objects.select_for_update().get(pk=ordem.pk)
    if ordem.status not in (OrdemDeProducao.AGUARDANDO, OrdemDeProducao.EM_PRODUCAO):
        raise ErroProducao("Esta ordem já foi encerrada.")
    if ordem.etapas.filter(done_at__isnull=True).exists():
        raise ErroProducao("Ainda há etapas pendentes nesta ordem.")
    if quantidade_produzida < 0:
        raise ErroProducao("Quantidade inválida.")
    for material in ordem.materiais.select_related("product_variant__product"):
        consumo = material.quantity_per_unit * quantidade_produzida
        if consumo:
            try:
                estoque.movimentar(
                    material.product_variant,
                    "exit",
                    consumo,
                    user=user,
                    motivo=f"Matéria-prima da produção #{ordem.id}",
                    referencia_tipo="production",
                    referencia_id=ordem.id,
                )
            except estoque.EstoqueInsuficiente as erro:
                raise ErroProducao(f"Matéria-prima insuficiente: {erro}") from erro
    if quantidade_produzida:
        estoque.movimentar(
            ordem.product_variant,
            "entry",
            quantidade_produzida,
            user=user,
            motivo=f"Produção #{ordem.id}",
            referencia_tipo="production",
            referencia_id=ordem.id,
        )
    ordem.status = OrdemDeProducao.CONCLUIDA
    ordem.produced_quantity = quantidade_produzida
    ordem.finished_by = user  # RF070.3: quem produziu
    ordem.finished_at = timezone.now()
    ordem.save()
    return ordem


def cancelar(ordem):
    if ordem.status == OrdemDeProducao.CONCLUIDA:
        raise ErroProducao("Ordem concluída não pode ser cancelada.")
    ordem.status = OrdemDeProducao.CANCELADA
    ordem.save(update_fields=["status"])
    return ordem


def atrasadas():
    """RF070.1.1: ordens abertas com o prazo vencido."""
    return OrdemDeProducao.objects.filter(
        status__in=[OrdemDeProducao.AGUARDANDO, OrdemDeProducao.EM_PRODUCAO], due_date__lt=timezone.localdate()
    ).select_related("product_variant__product")


def indicadores(dias=30):
    """RF071: em andamento, atrasadas, concluídas e peças produzidas no período."""
    desde = timezone.now() - timedelta(days=dias)
    concluidas = OrdemDeProducao.objects.filter(status=OrdemDeProducao.CONCLUIDA, finished_at__gte=desde)
    return {
        "dias": dias,
        "em_andamento": OrdemDeProducao.objects.filter(
            status__in=[OrdemDeProducao.AGUARDANDO, OrdemDeProducao.EM_PRODUCAO]
        ).count(),
        "atrasadas": atrasadas().count(),
        "concluidas": concluidas.count(),
        "pecas_produzidas": concluidas.aggregate(t=Sum("produced_quantity"))["t"] or 0,
    }
