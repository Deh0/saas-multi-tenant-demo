"""Campo de banco que guarda texto CRIPTOGRAFADO (ex.: tokens de APIs das lojas).

Por que criptografar? Se alguém conseguir uma cópia do banco (um backup vazado, por
exemplo), não consegue usar as credenciais de pagamento e de nota fiscal das lojas
sem ter também a chave, que fica fora do banco (variável de ambiente).

Usa Fernet (AES + HMAC), da biblioteca `cryptography`.
A chave vem de FIELD_ENCRYPTION_KEY. Se não for definida, é derivada da SECRET_KEY;
nesse caso, trocar a SECRET_KEY torna os valores salvos ilegíveis. Em produção,
defina FIELD_ENCRYPTION_KEY e guarde-a com segurança.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models

PREFIXO = "enc::"  # marca os valores criptografados no banco


def _fernet():
    chave = getattr(settings, "FIELD_ENCRYPTION_KEY", None)
    if not chave:
        chave = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest()).decode()
    return Fernet(chave.encode() if isinstance(chave, str) else chave)


def criptografar(texto):
    if texto in (None, ""):
        return texto
    return PREFIXO + _fernet().encrypt(texto.encode()).decode()


def descriptografar(valor):
    if not valor or not valor.startswith(PREFIXO):
        return valor
    try:
        return _fernet().decrypt(valor[len(PREFIXO) :].encode()).decode()
    except InvalidToken as erro:
        raise ValueError(
            "Não foi possível ler uma credencial criptografada. A FIELD_ENCRYPTION_KEY (ou a SECRET_KEY) mudou?"
        ) from erro


class EncryptedTextField(models.TextField):
    """TextField que criptografa ao salvar e descriptografa ao ler, de forma transparente."""

    def from_db_value(self, value, expression, connection):
        return descriptografar(value)

    def to_python(self, value):
        return descriptografar(value) if isinstance(value, str) else value

    def get_prep_value(self, value):
        return criptografar(super().get_prep_value(value))
