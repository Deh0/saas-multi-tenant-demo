from .base import *
from decouple import config

DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='*').split(',')

DATABASES = {
    'default': {
        'ENGINE': 'django_tenants.postgresql_backend',
        'NAME': config('DB_NAME'),
        'USER': config('DB_USER'),
        'PASSWORD': config('DB_PASSWORD'),
        'HOST': config('DB_HOST'), 
        'PORT': config('DB_PORT'),
    }
}
DATABASE_ROUTERS = [
    "django_tenants.routers.TenantSyncRouter",
]

# EMAIL_BACKEND = config(
#     'EMAIL_BACKEND',
#     default='django.core.mail.backends.console.EmailBackend'
# )

# Libera o frontend React rodando em http://localhost:3000 ou http://<loja>.localhost:3000
CORS_ALLOWED_ORIGIN_REGEXES = [r"^http://([a-z0-9-]+\.)?localhost:3000$"]
