from .base import *
from decouple import config

DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='*').split(',')

DATABASES = {
    'default': {
        'ENGINE': 'django_tenants.postgresql_backend', # Configuração do django-tenants para usar o backend correto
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

# para que o host errado dê erro em vez de cair no publico 
SHOW_PUBLIC_IF_NO_TENANT_FOUND = False
# E-mails: o backend de console já é o padrão (veja base.py). O React roda na porta 3000.
LINKS_PORTA = config('LINKS_PORTA', default='3000')

# Em desenvolvimento, as APIs externas podem apontar para servidores falsos (simuladores).
# Deixe vazio para usar os ambientes de teste (sandbox) oficiais.
MERCADOPAGO_API_URL = config('MERCADOPAGO_API_URL', default=None)
FOCUS_API_URL = config('FOCUS_API_URL', default=None)
MELHORENVIO_API_URL = config('MELHORENVIO_API_URL', default=None)

# Libera o frontend React rodando em http://localhost:3000 ou http://<loja>.localhost:3000
CORS_ALLOWED_ORIGIN_REGEXES = [r"^http://([a-z0-9-]+\.)?localhost:3000$"]
