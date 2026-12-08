# Configurações usadas pelos testes automáticos (pytest).
# Os valores padrão abaixo servem para rodar localmente ou no Docker de desenvolvimento.
from decouple import config

from .base import *  # noqa: F401,F403

SECRET_KEY = config("SECRET_KEY", default="chave-apenas-para-testes-com-32-caracteres-ou-mais")
DEBUG = False
ALLOWED_HOSTS = ["*"]

DATABASES = {
    "default": {
        "ENGINE": "django_tenants.postgresql_backend",
        "NAME": config("DB_NAME", default="saas"),
        "USER": config("DB_USER", default="saas"),
        "PASSWORD": config("DB_PASSWORD", default="saas"),
        "HOST": config("DB_HOST", default="localhost"),
        "PORT": config("DB_PORT", default="5432"),
    }
}

# Hash de senha rápido: deixa os testes bem mais rápidos (nunca use em produção).
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
