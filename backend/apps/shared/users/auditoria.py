"""Registro de ações sensíveis na trilha de auditoria (AuditLog).

Uso: registrar(request, AuditLog.LOGIN, user=user, metodo="senha")

Uma falha ao gravar a auditoria nunca derruba a ação principal (o login, por exemplo):
o erro vai para o log do servidor.
"""

import logging

from django.conf import settings

from .models import AuditLog

logger = logging.getLogger(__name__)


def ip_do_cliente(request):
    """IP de quem fez a requisição.

    Atrás de proxies (Cloudflare e nginx), o IP real vem no cabeçalho X-Forwarded-For.
    NUM_PROXIES diz quantos proxies confiáveis existem na frente do Django; o IP do
    cliente é o que está "NUM_PROXIES posições" antes do fim da lista. Sem proxies
    (desenvolvimento), usa o IP da conexão.
    """
    if request is None:
        return None
    num_proxies = getattr(settings, "NUM_PROXIES", 0) or 0
    encaminhado = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if num_proxies and encaminhado:
        ips = [ip.strip() for ip in encaminhado.split(",") if ip.strip()]
        if ips:
            return ips[-min(num_proxies, len(ips))]
    return request.META.get("REMOTE_ADDR")


def registrar(request, acao, user=None, **detalhes):
    try:
        if user is None and request is not None and getattr(request, "user", None) is not None:
            user = request.user if request.user.is_authenticated else None
        AuditLog.objects.create(
            user=user,
            user_email=getattr(user, "email", "") or detalhes.pop("email", "") or "",
            action=acao,
            ip_address=ip_do_cliente(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "") if request is not None else "")[:255],
            details=detalhes,
        )
    except Exception:  # noqa: BLE001 - auditoria nunca pode derrubar a ação principal
        logger.exception("Falha ao gravar o registro de auditoria (%s)", acao)
