"""Direitos do titular de dados (LGPD, art. 18): consentimento, portabilidade e eliminação.

Por que "excluir conta" ANONIMIZA em vez de apagar a linha do banco?
- Pedidos e notas fiscais precisam ser guardados por anos (obrigação legal/fiscal, art. 16, I),
  e cada pedido aponta para o usuário (Order.user usa PROTECT).
- Então apagamos tudo que identifica a pessoa (nome, e-mail, CPF, telefone, endereços,
  carrinhos), desativamos a conta e mantemos só o que a lei manda guardar. O pedido continua
  com o endereço da entrega congelado no snapshot, que faz parte do registro da venda.
"""

import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.shared.core.permissions import is_tenant_staff

from .auditoria import ip_do_cliente, registrar
from .models import AuditLog, LGPDConsent
from .tenant_jwt_views import revogar_sessoes

# Pedidos nestes status já terminaram; com qualquer outro a conta ainda não pode ser excluída.
STATUS_FINALIZADOS = {"delivered", "canceled"}


class ExclusaoNaoPermitida(Exception):
    pass


def registrar_consentimentos(request, user, aceitou_termos, aceitou_marketing=False):
    """Grava os aceites do cadastro com data, IP e versão do documento (prova do consentimento)."""
    agora = timezone.now()
    ip = ip_do_cliente(request)
    itens = [("terms_of_use", aceitou_termos), ("privacy_policy", aceitou_termos), ("marketing", aceitou_marketing)]
    LGPDConsent.objects.bulk_create(
        LGPDConsent(
            user=user,
            consent_type=tipo,
            accepted=aceito,
            accepted_at=agora if aceito else None,
            ip_address=ip,
            version=settings.TERMOS_VERSAO,
        )
        for tipo, aceito in itens
    )


def atualizar_marketing(request, user, aceito):
    """O titular pode dar ou revogar o consentimento de marketing a qualquer momento."""
    LGPDConsent.objects.create(
        user=user,
        consent_type="marketing",
        accepted=aceito,
        accepted_at=timezone.now() if aceito else None,
        ip_address=ip_do_cliente(request),
        version=settings.TERMOS_VERSAO,
    )
    registrar(request, AuditLog.CONFIGURACOES_ALTERADAS, user=user, marketing=aceito)


def aceita_marketing(user):
    ultimo = user.lgpd_consents.filter(consent_type="marketing").order_by("-created_at", "-id").first()
    return bool(ultimo and ultimo.accepted)


def exportar_dados(user):
    """Todos os dados pessoais do titular nesta loja, em formato legível por máquina (art. 18, V)."""

    def data(valor):
        return valor.isoformat() if valor else None

    pedidos = user.orders.prefetch_related("items").order_by("created_at")
    return {
        "gerado_em": timezone.now().isoformat(),
        "conta": {
            "email": user.email,
            "nome": user.name,
            "sobrenome": user.surname,
            "cpf": user.cpf,
            "telefone": user.phone_number,
            "data_de_nascimento": data(user.date_of_birth),
            "criada_em": data(user.created_at),
            "ultimo_login": data(user.last_login),
        },
        "enderecos": [
            {
                "cep": e.cep,
                "logradouro": e.street,
                "numero": e.number,
                "complemento": e.complement,
                "bairro": e.district,
                "cidade": e.city,
                "estado": e.state,
                "principal": e.is_main,
            }
            for e in user.addresses.all()
        ],
        "pedidos": [
            {
                "numero": p.id,
                "data": data(p.created_at),
                "status": p.get_status_display(),
                "total": str(p.total_price),
                "frete": str(p.freight_value),
                "endereco_de_entrega": p.delivery_address_snapshot,
                "itens": [
                    {"produto": i.product_name_snapshot, "quantidade": i.quantity, "preco_unitario": str(i.unit_price)}
                    for i in p.items.all()
                ],
            }
            for p in pedidos
        ],
        "avaliacoes": [
            {
                "produto": r.product.name,
                "nota": r.rating,
                "titulo": r.title,
                "comentario": r.comment,
                "data": data(r.created_at),
            }
            for r in user.reviews.select_related("product")
        ],
        "consentimentos": [
            {
                "tipo": c.get_consent_type_display(),
                "aceito": c.accepted,
                "data": data(c.accepted_at or c.created_at),
                "versao": c.version,
                "ip": c.ip_address,
            }
            for c in user.lgpd_consents.order_by("created_at")
        ],
    }


@transaction.atomic
def excluir_conta(request, user):
    """Anonimiza a conta do cliente (veja o comentário no topo do arquivo)."""
    tenant = getattr(request, "tenant", None)
    if is_tenant_staff(user, tenant):
        raise ExclusaoNaoPermitida(
            "Contas da equipe da loja não podem ser excluídas por aqui. Fale com o responsável pela loja."
        )
    if user.orders.exclude(status__in=STATUS_FINALIZADOS).exists():
        raise ExclusaoNaoPermitida(
            "Você tem pedidos em andamento. Aguarde a entrega (ou o cancelamento) para excluir a conta."
        )

    registrar(request, AuditLog.CONTA_EXCLUIDA, user=user)
    revogar_sessoes(user)
    user.addresses.all().delete()  # os pedidos guardam o endereço no snapshot
    user.carts.all().delete()
    user.reviews.all().delete()  # avaliações são texto do titular, publicado com o nome dele

    sufixo = secrets.token_hex(6)
    user.email = f"excluido-{user.pk}-{sufixo}@anonimo.invalid"
    # 14 dígitos: nunca colide com um CPF real (11 dígitos) e mantém o campo único
    user.cpf = f"9{user.pk:013d}"
    user.name = "Cliente"
    user.surname = "removido"
    user.phone_number = None
    user.date_of_birth = None
    user.is_active = False
    user.email_verified_at = None
    user.totp_secret = ""  # o segredo do 2FA também é apagado
    user.totp_enabled_at = None
    user.totp_last_step = None
    user.set_unusable_password()
    user.save()
