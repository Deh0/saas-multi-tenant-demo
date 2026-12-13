# configuração base utilizada por todos os ambientes, dev e prod
from pathlib import Path
from decouple import config
from datetime import timedelta
import sys

import django

BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR / 'apps'))

# Nunca deve ser commitada no repositório
# deve ser utilizada uma senha para dev e outra para prod
SECRET_KEY = config('SECRET_KEY')

#  Multi-tenant configurações
SHARED_APPS = [ 
    'django_tenants',

    'django.contrib.contenttypes',
    'django.contrib.auth',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.admin',
    'django.contrib.staticfiles',
    'django.contrib.sites',  # gerencia sites para múltiplos domínios
    'corsheaders',  # para permitir requisições de outros domínios


# Os apps que vão para o schema publico, compartilhados entre todos os tenants
    'apps.shared.core',
    'apps.shared.tenants',
    'apps.shared.users',
]

TENANT_APPS = [
    # Cada loja tem os próprios usuários, grupos, permissões, sessões e log do admin
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.admin',
    'apps.shared.users',
    'rest_framework',
    'rest_framework_simplejwt',
    'drf_spectacular',
    'django_filters',

    # Módulos da loja (MVP)
    'apps.modules.catalog',
    'apps.modules.inventory',
    'apps.modules.nfe',
    'apps.modules.orders',
    'apps.modules.payments',

    # Fora do MVP
    # 'apps.modules.coupons',
    # 'apps.modules.crm',
    # 'apps.modules.fidelity',
    # 'apps.modules.production',
    # 'apps.modules.purchases',
    # 'apps.modules.reviews',
    # 'apps.modules.shipping',
    # 'apps.modules.suppliers',
]
INSTALLED_APPS = list(SHARED_APPS) + [
    app for app in TENANT_APPS if app not in SHARED_APPS
]

# Configurações do Tenant
TENANT_MODEL = "tenants.Tenant"
TENANT_DOMAIN_MODEL = "tenants.DomainTenant"

# Usuario customizado
AUTH_USER_MODEL = "users.User"


# Publico schema
PUBLIC_SCHEMA_NAME = 'public'

#  MIDDLEWARE E OUTRAS CONFIGURAÇÕES
MIDDLEWARE = [
    'django_tenants.middleware.main.TenantMainMiddleware', # Adicionar sempre no topo do middleware
    # Serve para que cada requisição possa ser configurada para usar o esquema correto
    # Configurações padrões do Django.
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

#  Serve para que os aplicativos corretos possam ser sincronizados, dependendo do que está sendo...
# ... sincronizado (compartilhado ou de locátorio)
DATABASE_ROUTERS = [
    'django_tenants.routers.TenantSyncRouter',
]
# Caminho das configurações, já que não está no mesmo diretório do manage.py
ROOT_URLCONF = 'config.urls'
PUBLIC_SCHEMA_URLCONF = 'config.urls_public'

# páginas web
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request', # necessário para o django-tenants funcionar corretamente
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

# Para wsgi
WSGI_APPLICATION = 'config.wsgi.application'

# Password
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',},
]

# Internacionalização
LANGUAGE_CODE = 'pt-br'
TIME_ZONE = 'America/Sao_Paulo' 
USE_I18N = True
USE_TZ = True

# Arquivos estáticos e mídia
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']

# para produção
# STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Storage para arquivos de mídia por tenant
STORAGES = {
    "default": {
        "BACKEND": "django_tenants.files.storage.TenantFileSystemStorage",
    }, 
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

# Cada tenant ganha uma pasta dentro de MEDIA_ROOT
MULTITENANT_RELATIVE_MEDIA_ROOT = "%s"  

# Primary Key
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


SHOW_PUBLIC_IF_NO_TENANT_FOUND = True
TENANT_SUBFOLDER_PREFIX = None
SITE_ID = 1


# REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.shared.users.tenant_jwt.TenantJWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "API da Loja",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Frontend React (Vite usa 5173; ajuste/adicione o domínio de produção depois)
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:3000",
]
CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^https?://[\w-]+\.localhost(:\d+)?$",  # subdomínios de tenant em dev
]

