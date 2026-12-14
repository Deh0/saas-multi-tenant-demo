# Configurações de PRODUÇÃO.
# Todos os valores sensíveis vêm de variáveis de ambiente (veja docs/deploy.md).
from decouple import Csv, config

from .base import *  # noqa: F401,F403
from .base import EMAIL_HOST, MIDDLEWARE, SPECTACULAR_SETTINGS, STORAGES

DEBUG = False

SECRET_KEY = config("SECRET_KEY")  # obrigatório: o Django não sobe sem ela

# Ex.: ALLOWED_HOSTS=.minhaplataforma.com.br  (o ponto inicial libera todos os subdomínios = lojas)
ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=Csv())

# Necessário para o admin aceitar formulários via HTTPS. Ex.: https://*.minhaplataforma.com.br
CSRF_TRUSTED_ORIGINS = config("CSRF_TRUSTED_ORIGINS", default="", cast=Csv())

DATABASES = {
    "default": {
        "ENGINE": "django_tenants.postgresql_backend",
        "NAME": config("DB_NAME"),
        "USER": config("DB_USER"),
        "PASSWORD": config("DB_PASSWORD"),
        "HOST": config("DB_HOST"),
        "PORT": config("DB_PORT", default="5432"),
    }
}

# Arquivos estáticos servidos pelo próprio Django com o whitenoise (comprimidos e com cache).
# O middleware precisa vir logo depois do SecurityMiddleware.
MIDDLEWARE = list(MIDDLEWARE)
MIDDLEWARE.insert(
    MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1, "whitenoise.middleware.WhiteNoiseMiddleware"
)
STORAGES = {
    **STORAGES,
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# HTTPS: o nginx recebe a conexão segura e repassa ao Django. Este cabeçalho informa ao
# Django que a requisição original era HTTPS (sem isso, o redirecionamento entra em loop).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
SESSION_COOKIE_SECURE = SECURE_SSL_REDIRECT
CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Erros aparecem nos logs do container (docker compose logs backend)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

# Cloudflare + nginx na frente do Django: o IP real do cliente é o penúltimo do X-Forwarded-For
NUM_PROXIES = config("NUM_PROXIES", default=2, cast=int)

# Cadastro de clientes fechado até o lançamento oficial (ligue com CADASTRO_ABERTO=True no .env)
CADASTRO_ABERTO = config("CADASTRO_ABERTO", default=False, cast=bool)

# HSTS: faz o navegador usar sempre HTTPS. Ative (ex.: 31536000 = 1 ano) só depois de
# confirmar que o HTTPS funciona em todos os subdomínios, pois é difícil desfazer.
SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", default=0, cast=int)

# Links nos e-mails sempre em HTTPS
LINKS_ESQUEMA = config("LINKS_ESQUEMA", default="https")

# Cache compartilhado entre os workers do gunicorn. O cache padrão do Django fica na memória de
# CADA processo: com 3 workers, o limite de tentativas por IP valeria 3 vezes mais. O cache em
# arquivo fica no container e é visto por todos os workers (suficiente para um servidor só;
# com vários servidores, troque por Redis).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": config("CACHE_DIR", default="/tmp/django-cache"),
        "TIMEOUT": 3600,
    }
}

# E-mail: com EMAIL_HOST preenchido, envia por SMTP. Sem ele, os e-mails NÃO saem: ficam só no
# log do container (com o aviso abaixo no início), para ninguém achar que estão sendo enviados.
EMAIL_BACKEND = config(
    "EMAIL_BACKEND",
    default=(
        "django.core.mail.backends.smtp.EmailBackend"
        if EMAIL_HOST
        else "django.core.mail.backends.console.EmailBackend"
    ),
)
if EMAIL_BACKEND.endswith("console.EmailBackend"):
    import sys

    print(
        "[email] ATENÇÃO: EMAIL_HOST não configurado. Recuperação de senha e avisos de pedido "
        "NÃO serão enviados aos clientes (veja docs/deploy.md, seção 5.1).",
        file=sys.stderr,
    )

# Envia e-mails em segundo plano (não trava a requisição se o SMTP estiver lento)
EMAIL_EM_SEGUNDO_PLANO = True

# Documentação interativa da API (/api/v1/docs/): em produção, só para quem está logado no
# /admin/ como equipe (is_staff). O mapa completo da API não precisa ficar público.
SPECTACULAR_SETTINGS = {
    **SPECTACULAR_SETTINGS,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAdminUser"],
    "SERVE_AUTHENTICATION": ["rest_framework.authentication.SessionAuthentication"],
}

# Fotos de produto: por padrão ficam no disco do servidor (volume media_data, servido pelo nginx).
# Para guardar no Spaces da Digital Ocean (recomendado com muitas lojas), preencha no .env:
#   MEDIA_BUCKET, MEDIA_ENDPOINT (ex.: https://nyc3.digitaloceanspaces.com),
#   MEDIA_ACCESS_KEY e MEDIA_SECRET_KEY.
if config("MEDIA_BUCKET", default=""):
    STORAGES = {
        **STORAGES,
        "default": {
            "BACKEND": "apps.shared.core.storage.TenantS3Storage",
            "OPTIONS": {
                "bucket_name": config("MEDIA_BUCKET"),
                "endpoint_url": config("MEDIA_ENDPOINT"),
                "access_key": config("MEDIA_ACCESS_KEY"),
                "secret_key": config("MEDIA_SECRET_KEY"),
                "querystring_auth": False,
            },
        },
    }
