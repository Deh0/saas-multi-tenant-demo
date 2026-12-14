# configuração base utilizada por todos os ambientes, dev e prod
import sys
from datetime import timedelta
from pathlib import Path

from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR / 'apps'))

# Nunca deve ser commitada no repositório
# deve ser utilizada uma senha para dev e outra para prod
SECRET_KEY = config('SECRET_KEY', default=None)  # o Django recusa iniciar se ficar vazia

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
    'corsheaders',  # libera chamadas do frontend React em outra origem

    # Os apps que vão para o schema publico, compartilhados entre todos os tenants
    'apps.shared.core',
    'apps.shared.tenants',
    # No schema público, "users" guarda só os usuários da PLATAFORMA (admins do SaaS).
    'apps.shared.users',
    # Chamados de suporte das lojas para a plataforma: SÓ no schema público (RF080)
    'apps.shared.support',
    # Lista de tokens JWT revogados (logout, troca de senha). Fica em todo schema que tem usuários.
    'rest_framework_simplejwt.token_blacklist',
]

TENANT_APPS = [
    # Cada loja tem os próprios usuários, grupos, permissões, sessões e log do admin.
    # Por isso "users" aparece também aqui: cada schema de loja ganha a própria tabela
    # de usuários (clientes e equipe daquela loja), isolada das outras lojas.
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.admin',
    'apps.shared.users',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'drf_spectacular',
    'django_filters',

    # Módulos da loja (MVP)
    'apps.modules.catalog',
    'apps.modules.inventory',
    'apps.modules.nfe',
    'apps.modules.orders',
    'apps.modules.payments',
    'apps.modules.shipping',  # frete (Melhor Envio) e etiquetas
    'apps.modules.coupons',  # cupons de desconto
    'apps.modules.reviews',  # avaliações de produtos (com moderação)
    'apps.modules.finance',  # ERP: financeiro (lançamentos, contas a pagar, fluxo de caixa)
    'apps.modules.suppliers',  # ERP: fornecedores
    'apps.modules.purchases',  # ERP: solicitações de compra (entram no estoque e no financeiro)
    'apps.modules.crm',  # ERP: clientes (recorrentes, histórico, CPF mascarado)
    'apps.modules.notifications',  # ERP: notificações internas da equipe
    'apps.modules.production',  # ERP: ordens de produção (entrada da peça, saída da matéria-prima)
    'apps.modules.campaigns',  # ERP: campanhas de desconto automático

    # Fora do MVP
    # 'apps.modules.fidelity',
]
INSTALLED_APPS = list(SHARED_APPS) + [
    app for app in TENANT_APPS if app not in SHARED_APPS
]

# Configurações do Tenant
TENANT_MODEL = "tenants.Tenant"
TENANT_DOMAIN_MODEL = "tenants.DomainTenant"

# Usuário personalizado (login por e-mail), definido em apps/shared/users/models.py
AUTH_USER_MODEL = "users.User"

# Publico schema
PUBLIC_SCHEMA_NAME = 'public'

#  MIDDLEWARE E OUTRAS CONFIGURAÇÕES
MIDDLEWARE = [
    # Sempre em primeiro lugar: descobre o tenant pelo domínio e troca o schema da conexão.
    'django_tenants.middleware.main.TenantMainMiddleware',
    'corsheaders.middleware.CorsMiddleware',  # deve vir antes do CommonMiddleware
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

#  Serve para que os aplicativos corretos possam ser sincronizados, dependendo do que está sendo...
# ... sincronizado (compartilhado ou de locatário)
DATABASE_ROUTERS = [
    'django_tenants.routers.TenantSyncRouter',
]

ROOT_URLCONF = 'config.urls'  # rotas das lojas
PUBLIC_SCHEMA_URLCONF = 'config.urls_public'  # rotas do domínio público (plataforma)

# páginas web
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',  # necessário para o django-tenants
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
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Internacionalização
LANGUAGE_CODE = 'pt-br'
TIME_ZONE = 'America/Sao_Paulo'
USE_I18N = True
USE_TZ = True

# Arquivos estáticos e mídia
STATIC_URL = '/django-static/'  # não usa /static/, que é do React compilado (em produção, mesmo domínio)
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Onde os arquivos são guardados (formato STORAGES, do Django 4.2+).
# - default: uploads (mídia), separados em uma pasta por tenant pelo django-tenants
# - staticfiles: CSS/JS do admin e do DRF (em produção, o whitenoise; veja production.py)
STORAGES = {
    'default': {'BACKEND': 'django_tenants.files.storage.TenantFileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

# Cada tenant ganha uma pasta dentro de MEDIA_ROOT
MULTITENANT_RELATIVE_MEDIA_ROOT = "%s"

# Primary Key
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


SHOW_PUBLIC_IF_NO_TENANT_FOUND = True
TENANT_SUBFOLDER_PREFIX = None
SITE_ID = 1


# Django REST Framework
REST_FRAMEWORK = {
    # JWT "ciente de tenant": o token guarda o schema da loja em que foi emitido e só
    # vale nela (veja apps/shared/users/tenant_jwt.py). A sessão continua para o admin
    # e para a API navegável do DRF.
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'apps.shared.users.tenant_jwt.TenantJWTAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    # Por padrão exige login. Rotas públicas (vitrine, cadastro, webhooks) liberam
    # o acesso explicitamente na própria view.
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    # Listagens paginadas: a resposta vem como {"count", "next", "previous", "results"}
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
}

# JWT (djangorestframework-simplejwt)
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),  # token curto, usado em cada requisição (RNF048)
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),  # usado só para gerar um novo access token
    # Rotação: cada renovação gera um refresh NOVO e revoga o antigo. Um refresh roubado
    # para de funcionar assim que o dono legítimo renova o dele.
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
    # O token vai no cabeçalho "X-Access-Token: Bearer <token>", e não em "Authorization".
    # Motivo: no modo privado, o nginx usa o "Authorization" para a senha do site
    # (HTTP Basic). Com cabeçalhos separados, os dois funcionam juntos.
    'AUTH_HEADER_NAME': 'HTTP_X_ACCESS_TOKEN',
}

# Documentação automática da API (Swagger em /api/v1/docs/)
SPECTACULAR_SETTINGS = {
    'TITLE': 'API da Loja',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

# CORS: quais origens (sites) podem chamar a API pelo navegador.
# Em produção o frontend e a API ficam no mesmo domínio (via nginx), então nada é liberado.
# Em desenvolvimento, o development.py libera o React em http://<loja>.localhost:3000.
CORS_ALLOWED_ORIGIN_REGEXES = []
# O frontend envia o token de login no cabeçalho X-Access-Token (veja SIMPLE_JWT)
from corsheaders.defaults import default_headers  # noqa: E402

CORS_ALLOW_HEADERS = (*default_headers, 'x-access-token')

# Chave para criptografar credenciais das lojas no banco (apps/shared/core/fields.py).
# Gere com: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
FIELD_ENCRYPTION_KEY = config('FIELD_ENCRYPTION_KEY', default=None)

# Permite que clientes criem conta pela vitrine. Em produção começa DESLIGADO (production.py):
# ligue só no lançamento oficial, com CADASTRO_ABERTO=True no .env.
CADASTRO_ABERTO = config('CADASTRO_ABERTO', default=True, cast=bool)

# ------------------------------------------------------------------ proteção contra abuso
# Bloqueio TEMPORÁRIO da conta após senhas erradas seguidas (apps/shared/users/tenant_jwt_views.py)
LOGIN_MAX_TENTATIVAS = config('LOGIN_MAX_TENTATIVAS', default=5, cast=int)
LOGIN_BLOQUEIO_MINUTOS = config('LOGIN_BLOQUEIO_MINUTOS', default=15, cast=int)

# Limite de requisições por IP nas rotas sensíveis (apps/shared/core/throttling.py)
LIMITES_DE_TAXA = {
    'login': '10/min',
    'cadastro': '10/hour',
    'senha': '5/hour',
    'cupom': '30/hour',
    'avaliacao': '20/hour',
}

# Quantos proxies confiáveis ficam na frente do Django (usado para descobrir o IP real
# do cliente no X-Forwarded-For). Desenvolvimento: 0. Produção (Cloudflare + nginx): 2.
NUM_PROXIES = config('NUM_PROXIES', default=0, cast=int)

# ------------------------------------------------------------------ E-MAIL
# Em desenvolvimento os e-mails aparecem no terminal (console). Em produção configure um
# provedor SMTP (ex.: Amazon SES, Brevo, Zoho) no .env. Nunca commite a senha do SMTP.
EMAIL_BACKEND = config('EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = config('EMAIL_HOST', default='')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_HOST_USER = config('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=True, cast=bool)
EMAIL_TIMEOUT = 10  # segundos: um SMTP lento não pode travar a requisição do cliente
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='nao-responda@localhost')

# Como montar os links enviados por e-mail (ex.: redefinição de senha). O domínio vem SEMPRE
# do cadastro da loja no banco, nunca do cabeçalho Host da requisição (que pode ser forjado).
LINKS_ESQUEMA = config('LINKS_ESQUEMA', default='http')  # "https" em produção
LINKS_PORTA = config('LINKS_PORTA', default='')  # ex.: "3000" para o React em desenvolvimento
# Validade do link de redefinição de senha (o padrão do Django é 3 dias; usamos 1 hora)
PASSWORD_RESET_TIMEOUT = config('PASSWORD_RESET_TIMEOUT', default=3600, cast=int)

# ------------------------------------------------------------------ LGPD
# Versão atual dos Termos de Uso e da Política de Privacidade (gravada em cada aceite).
# Ao mudar o texto das páginas /termos e /privacidade, atualize esta versão.
TERMOS_VERSAO = config('TERMOS_VERSAO', default='2026-12')

# ------------------------------------------------------------------ MANUTENÇÃO (manutencao_diaria)
# Pedido sem pagamento é cancelado depois deste prazo e o estoque reservado volta para a venda.
PEDIDO_EXPIRA_HORAS = config('PEDIDO_EXPIRA_HORAS', default=48, cast=int)
# Retenção de dados (minimização, LGPD art. 16). O Marco Civil exige guardar registros de
# acesso por no mínimo 6 meses; por isso a auditoria nunca é apagada antes de 183 dias.
AUDITORIA_RETENCAO_DIAS = max(config('AUDITORIA_RETENCAO_DIAS', default=730, cast=int), 183)
CARRINHO_RETENCAO_DIAS = config('CARRINHO_RETENCAO_DIAS', default=90, cast=int)
