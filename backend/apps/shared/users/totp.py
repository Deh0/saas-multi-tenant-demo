"""Verificação em duas etapas com TOTP (RFC 6238), o padrão dos apps autenticadores
(Google Authenticator, Microsoft Authenticator, Authy, 1Password...).

Como funciona: a loja e o celular compartilham um SEGREDO. A cada 30 segundos os dois
calculam HMAC-SHA1(segredo, número do intervalo) e extraem 6 dígitos. Se o código digitado
bate com o calculado aqui, a pessoa está com o celular. Uma senha vazada não basta.

Implementado com a biblioteca padrão do Python (sem dependência extra): são poucas linhas
e o algoritmo é público e estável.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from django.utils import timezone

INTERVALO = 30  # segundos
DIGITOS = 6
TOLERANCIA = 1  # aceita o intervalo anterior e o seguinte (relógio do celular adiantado/atrasado)


def novo_segredo():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _codigo(segredo, passo):
    chave = base64.b32decode(segredo + "=" * (-len(segredo) % 8))
    digest = hmac.new(chave, struct.pack(">Q", passo), hashlib.sha1).digest()
    inicio = digest[-1] & 0x0F
    numero = struct.unpack(">I", digest[inicio : inicio + 4])[0] & 0x7FFFFFFF
    return str(numero % 10**DIGITOS).zfill(DIGITOS)


def codigo_atual(segredo, agora=None):
    """Usado nos testes (e útil para depurar)."""
    return _codigo(segredo, int((agora or time.time()) // INTERVALO))


def uri_de_configuracao(segredo, email, emissor):
    """Endereço otpauth:// que o app autenticador lê pelo QR code."""
    rotulo = quote(f"{emissor}:{email}")
    return f"otpauth://totp/{rotulo}?secret={segredo}&issuer={quote(emissor)}&digits={DIGITOS}&period={INTERVALO}"


def verificar(user, codigo, salvar=True):
    """Confere o código do usuário. Cada código só pode ser usado uma vez (anti-replay)."""
    codigo = "".join(c for c in str(codigo or "") if c.isdigit())
    if not user.totp_secret or len(codigo) != DIGITOS:
        return False
    agora = int(time.time() // INTERVALO)
    for passo in range(agora - TOLERANCIA, agora + TOLERANCIA + 1):
        if hmac.compare_digest(_codigo(user.totp_secret, passo), codigo):
            if user.totp_last_step is not None and passo <= user.totp_last_step:
                return False  # código já usado (alguém viu por cima do ombro, por exemplo)
            user.totp_last_step = passo
            if salvar:
                user.save(update_fields=["totp_last_step"])
            return True
    return False


def ativo(user):
    return bool(user.totp_enabled_at and user.totp_secret)


def ativar(user):
    user.totp_enabled_at = timezone.now()
    user.save(update_fields=["totp_enabled_at", "totp_last_step"])


def desativar(user):
    user.totp_secret = ""
    user.totp_enabled_at = None
    user.totp_last_step = None
    user.save(update_fields=["totp_secret", "totp_enabled_at", "totp_last_step"])
