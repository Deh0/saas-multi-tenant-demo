"""Trocas, devoluções e reembolsos pedidos pelo cliente (RF052 e RF052.1).

O prazo conta a partir da ENTREGA (a data em que o pedido passou para "entregue").
Aceitar um arrependimento ou um defeito faz o reembolso pelo Mercado Pago, usando a mesma
regra do botão "Reembolsar e cancelar" do painel. Recusar exige uma justificativa, que vai
por e-mail ao cliente (CDC: a recusa precisa ser fundamentada).
"""

from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from apps.shared.core.emails import avisar_equipe, enviar_email, nome_da_loja, url_da_loja

from .models import OrderHistory, SolicitacaoDevolucao

PRAZO_DIAS = {SolicitacaoDevolucao.ARREPENDIMENTO: 7, SolicitacaoDevolucao.DEFEITO: 90, SolicitacaoDevolucao.TROCA: 30}


class ErroDevolucao(Exception):
    pass


def data_de_entrega(order):
    entrega = OrderHistory.objects.filter(order=order, status="delivered").order_by("created_at").first()
    return entrega.created_at if entrega else order.updated_at


def solicitar(user, order, tipo, motivo=""):
    if order.user_id != user.pk:
        raise ErroDevolucao("Pedido não encontrado.")
    if tipo not in PRAZO_DIAS:
        raise ErroDevolucao("Tipo de solicitação inválido.")
    if order.status != "delivered":
        raise ErroDevolucao("A solicitação pode ser feita depois que o pedido for entregue.")
    if order.devolucoes.filter(status__in=["pending", "accepted"]).exists():
        raise ErroDevolucao("Já existe uma solicitação em andamento para este pedido.")
    prazo = PRAZO_DIAS[tipo]
    if timezone.now() > data_de_entrega(order) + timedelta(days=prazo):
        raise ErroDevolucao(f"O prazo para este tipo de solicitação é de {prazo} dias após a entrega.")
    if tipo != SolicitacaoDevolucao.ARREPENDIMENTO and not motivo.strip():
        raise ErroDevolucao("Conte o que aconteceu, para a loja analisar.")
    solicitacao = SolicitacaoDevolucao.objects.create(order=order, kind=tipo, reason=motivo.strip())
    avisar_equipe(
        f"Pedido #{order.id}: {solicitacao.get_kind_display().lower()}",
        f"{user.get_full_name()} abriu uma solicitação.\n\n{motivo}\n\nAnalise na aba Pedidos do painel.",
        tipo="devolucao",
    )
    return solicitacao


@transaction.atomic
def decidir(solicitacao, responsavel, aceitar, resposta="", devolver_ao_estoque=True):
    """Aceita (com reembolso automático em arrependimento/defeito) ou recusa com justificativa."""
    from apps.modules.payments import services as pagamentos

    solicitacao = SolicitacaoDevolucao.objects.select_for_update().get(pk=solicitacao.pk)
    if solicitacao.status != "pending":
        raise ErroDevolucao("Esta solicitação já foi analisada.")
    if not aceitar and not resposta.strip():
        raise ErroDevolucao("Explique ao cliente o motivo da recusa.")

    if aceitar and solicitacao.kind in (SolicitacaoDevolucao.ARREPENDIMENTO, SolicitacaoDevolucao.DEFEITO):
        try:
            pagamentos.reembolsar(
                connection.tenant, solicitacao.order, user=responsavel, devolver_ao_estoque=devolver_ao_estoque
            )
        except pagamentos.ErroPagamento as erro:
            raise ErroDevolucao(str(erro)) from erro
        solicitacao.status = "done"  # reembolso feito: nada mais a fazer
    else:
        solicitacao.status = "accepted" if aceitar else "denied"
    solicitacao.response = resposta.strip()
    solicitacao.decided_by = responsavel
    solicitacao.decided_at = timezone.now()
    solicitacao.save()

    cliente = solicitacao.order.user
    if aceitar:
        texto = {
            "done": "Sua solicitação foi aceita e o reembolso foi feito pelo mesmo meio de pagamento.",
            "accepted": "Sua solicitação de troca foi aceita. A loja vai combinar os próximos passos com você.",
        }[solicitacao.status]
    else:
        texto = "Sua solicitação foi analisada e não pôde ser aceita."
    transaction.on_commit(
        lambda: enviar_email(
            cliente.email,
            f"{nome_da_loja()}: sua solicitação do pedido #{solicitacao.order_id}",
            f"Olá, {cliente.name}!\n\n{texto}\n"
            + (f"\nMensagem da loja: {solicitacao.response}\n" if solicitacao.response else "")
            + f"\nAcompanhe em: {url_da_loja('/pedidos')}\n",
        )
    )
    return solicitacao


def concluir(solicitacao, responsavel):
    """Troca aceita e resolvida."""
    if solicitacao.status != "accepted":
        raise ErroDevolucao("Só solicitações aceitas podem ser concluídas.")
    solicitacao.status = "done"
    solicitacao.save(update_fields=["status"])
    return solicitacao
