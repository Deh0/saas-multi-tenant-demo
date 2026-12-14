"""Bloqueio de conta por tentativas de login (RNF: proteção contra força bruta).

Regra única usada nas DUAS portas de entrada com senha: o login da API (JWT) e o
login do /admin/ do Django. Assim não existe um caminho "esquecido" sem proteção.
"""

from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.throttling import SimpleRateThrottle

from .auditoria import ip_do_cliente, registrar
from .models import AuditLog


def registrar_falha(request, user, email, origem="api"):
    """Conta uma senha errada; ao atingir o limite, bloqueia a conta por alguns minutos."""
    if user is None:
        registrar(request, AuditLog.LOGIN_FALHOU, email=email, motivo="email_inexistente", origem=origem)
        return
    user.failed_login_attempts += 1
    if user.failed_login_attempts >= settings.LOGIN_MAX_TENTATIVAS:
        user.locked_until = timezone.now() + timedelta(minutes=settings.LOGIN_BLOQUEIO_MINUTOS)
        user.failed_login_attempts = 0
        registrar(request, AuditLog.CONTA_BLOQUEADA, user=user, minutos=settings.LOGIN_BLOQUEIO_MINUTOS, origem=origem)
    else:
        registrar(request, AuditLog.LOGIN_FALHOU, user=user, motivo="senha_incorreta", origem=origem)
    user.save(update_fields=["failed_login_attempts", "locked_until"])


def registrar_sucesso(request, user, origem="api"):
    if user.failed_login_attempts or user.locked_until:
        user.failed_login_attempts = 0
        user.locked_until = None
        user.save(update_fields=["failed_login_attempts", "locked_until"])
    registrar(request, AuditLog.LOGIN, user=user, origem=origem)


def excedeu_limite_por_ip(request, escopo="login"):
    """Limite de tentativas por IP fora do DRF (ex.: /admin/), com a mesma taxa da API."""
    taxa = settings.LIMITES_DE_TAXA.get(escopo)
    if not taxa:
        return False
    maximo, janela = SimpleRateThrottle.parse_rate(None, taxa)
    chave = f"limite:{escopo}:admin:{ip_do_cliente(request)}"
    cache.add(chave, 0, janela)
    try:
        tentativas = cache.incr(chave)
    except ValueError:  # a chave expirou entre o add e o incr
        cache.set(chave, 1, janela)
        tentativas = 1
    return tentativas > maximo
