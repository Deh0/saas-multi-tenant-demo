"""Regras dos chamados (RF080). Chamadas da loja recebem SEMPRE o tenant da requisição."""

from django_tenants.utils import schema_context

from .models import Chamado, MensagemChamado


class ErroSuporte(Exception):
    pass


def abrir(tenant, user, assunto, categoria, texto):
    if not texto.strip():
        raise ErroSuporte("Descreva o que aconteceu.")
    chamado = Chamado.objects.create(
        tenant=tenant,
        subject=assunto,
        category=categoria,
        opened_by_name=user.get_full_name(),
        opened_by_email=user.email,
        quote_status="requested" if categoria == "orcamento" else "",
    )
    MensagemChamado.objects.create(
        chamado=chamado, author_kind=MensagemChamado.LOJA, author_name=user.get_full_name(), text=texto
    )
    return chamado


def responder_pela_loja(chamado, user, texto):
    if chamado.status == "closed":
        raise ErroSuporte("Este chamado está encerrado. Abra um novo, se precisar.")
    MensagemChamado.objects.create(
        chamado=chamado, author_kind=MensagemChamado.LOJA, author_name=user.get_full_name(), text=texto
    )
    chamado.status = "open" if chamado.status == "waiting_store" else chamado.status
    chamado.save(update_fields=["status", "updated_at"])
    return chamado


def avisar_loja_da_resposta(chamado):
    """RF080.6: a plataforma respondeu no admin (schema público): avisa a equipe da loja,
    trocando temporariamente para o schema DELA (as notificações ficam lá)."""
    from apps.modules.notifications.services import notificar_equipe

    with schema_context(chamado.tenant.schema_name):
        notificar_equipe(
            "geral",
            f"Suporte respondeu o chamado {chamado.protocol}",
            chamado.subject,
            link="/painel",
        )


def decidir_orcamento(chamado, user, aceitar):
    """RF081: a loja aceita (vira conta a pagar no financeiro DELA) ou recusa o orçamento.

    Chamado a partir da requisição da loja: a conexão já está no schema da loja, então o
    lançamento financeiro é criado lá (o chamado em si fica no schema público).
    """
    from django.utils import timezone

    from apps.modules.finance import services as financeiro
    from apps.modules.finance.models import DESPESA, Lancamento

    if chamado.quote_status != "quoted":
        raise ErroSuporte("Este chamado não tem um orçamento aguardando a sua decisão.")
    chamado.quote_status = "accepted" if aceitar else "declined"
    chamado.save(update_fields=["quote_status", "updated_at"])
    texto = "Orçamento ACEITO. Podem seguir com o desenvolvimento." if aceitar else "Orçamento recusado."
    MensagemChamado.objects.create(
        chamado=chamado, author_kind=MensagemChamado.LOJA, author_name=user.get_full_name(), text=texto
    )
    if aceitar:
        Lancamento.objects.get_or_create(
            source=f"orcamento:{chamado.protocol}",
            defaults={
                "kind": DESPESA,
                "category": financeiro.categoria("operacionais"),
                "description": f"Bribatti Tech - {chamado.subject} ({chamado.protocol})",
                "amount": chamado.quote_amount,
                "due_date": timezone.localdate(),
                "created_by": user,
            },
        )
    return chamado
