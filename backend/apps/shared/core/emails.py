"""Envio de e-mails da plataforma e montagem de links para a loja.

Regras importantes (segurança):
- O link enviado ao cliente usa o domínio PRINCIPAL cadastrado para a loja no banco,
  nunca o cabeçalho Host da requisição. Se usássemos o Host, um atacante poderia pedir
  a redefinição de senha da vítima com "Host: site-do-atacante.com" e receber o token.
- Uma falha no SMTP é registrada no log, mas não derruba a operação do cliente
  (um pedido pago não pode "dar erro" só porque o e-mail de confirmação falhou).
"""

import logging
import threading

from django.conf import settings
from django.core.mail import send_mail
from django.db import connection

logger = logging.getLogger(__name__)


def loja_atual():
    """O tenant da conexão atual (a loja da requisição)."""
    return getattr(connection, "tenant", None)


def nome_da_loja(tenant=None):
    tenant = tenant or loja_atual()
    if tenant is None:
        return "Loja"
    return tenant.trade_name or tenant.corporate_name


def url_da_loja(caminho="/", tenant=None):
    """URL absoluta do frontend da loja, a partir do domínio principal salvo no banco."""
    tenant = tenant or loja_atual()
    dominio = tenant.domains.filter(is_primary=True).values_list("domain", flat=True).first()
    if dominio is None:
        dominio = tenant.domains.values_list("domain", flat=True).first()
    porta = f":{settings.LINKS_PORTA}" if settings.LINKS_PORTA else ""
    return f"{settings.LINKS_ESQUEMA}://{dominio}{porta}/{caminho.lstrip('/')}"


def enviar_email(para, assunto, texto, tenant=None):
    """Envia um e-mail de texto simples em nome da loja. Retorna True se enviou."""
    if not para or para.endswith(".invalid"):
        # Contas sem e-mail (consumidor final do balcão) ou anonimizadas: não há para quem enviar
        return False
    remetente = settings.DEFAULT_FROM_EMAIL
    if "<" not in remetente:
        # Mostra o nome da loja como remetente: "Loja X <nao-responda@plataforma.com>"
        remetente = f"{nome_da_loja(tenant)} <{remetente}>"
    if getattr(settings, "EMAIL_EM_SEGUNDO_PLANO", False):
        # Em produção o SMTP pode demorar: enviamos numa thread para não travar a resposta
        # (ex.: o webhook do Mercado Pago ou o botão do painel). A thread não usa o banco:
        # tudo o que ela precisa já foi montado aqui.
        threading.Thread(target=_enviar, args=(para, assunto, texto, remetente), daemon=True).start()
        return True
    return _enviar(para, assunto, texto, remetente)


def _enviar(para, assunto, texto, remetente):
    try:
        send_mail(assunto, texto, remetente, [para], fail_silently=False)
        return True
    except Exception:  # noqa: BLE001 - qualquer falha de SMTP só vai para o log
        logger.exception("Falha ao enviar e-mail '%s'", assunto)
        return False


def emails_da_equipe(tenant=None):
    """E-mails de quem deve receber os avisos operacionais da loja.

    Donos (UserMaster) e funcionários ativos do schema atual, mais o e-mail de contato da loja.
    """
    from apps.shared.users.models import Employee, UserMaster  # evita import circular

    tenant = tenant or loja_atual()
    emails = set(UserMaster.objects.filter(status="active", user__is_active=True).values_list("user__email", flat=True))
    emails |= set(Employee.objects.filter(status="active", user__is_active=True).values_list("user__email", flat=True))
    if tenant is not None and getattr(tenant, "email", None):
        emails.add(tenant.email)
    return sorted(emails)


def avisar_equipe(assunto, texto, tenant=None, tipo="geral", link="/painel"):
    """Avisa a equipe da loja: notificação no painel (RF078) + e-mail (depois do commit)."""
    from django.db import transaction

    from apps.modules.notifications.services import notificar_equipe

    tenant = tenant or loja_atual()
    # A notificação é gravada na mesma transação: se a operação for desfeita, ela também é
    notificar_equipe(tipo, assunto, texto, link)

    def enviar():
        for email in emails_da_equipe(tenant):
            enviar_email(email, f"[{nome_da_loja(tenant)}] {assunto}", texto, tenant=tenant)

    transaction.on_commit(enviar)
