# CLAUDE.md

## Idioma

Sempre responda em **português do Brasil**, mesmo quando o código, os erros ou os logs estiverem em inglês.
Comentários no código, mensagens de commit e documentação também devem ser escritos em português.

## Sobre o projeto

Plataforma SaaS **multi-tenant** didática: vende planos de **e-commerce + ERP** para várias empresas, com cada empresa (tenant) isolada em seu próprio schema do PostgreSQL.
É a versão demo pública de um projeto real, criada para ensinar Django multi-tenant, engenharia de requisitos, UML e modelagem de dados.
Por isso, explique as decisões técnicas de forma clara e didática.

## Stack

- **Backend:** Python 3.11+, Django 5.2, Django REST Framework, django-tenants, python-decouple
- **Banco:** PostgreSQL (engine `django_tenants.postgresql_backend`), um schema por tenant
- **Frontend:** React 19 + TypeScript (Create React App / `react-scripts`), separado do Django e consumindo a API REST
- **Infra:** Docker + Docker Compose, Digital Ocean
- **Integrações externas:** Mercado Pago, Focus NF-e, Correios (entre outras em `backend/apps/integrations/`)

## Estrutura

```
backend/
  config/settings/      base.py, development.py, production.py, test.py
  apps/shared/          apps do schema público (core, tenants, users)
  apps/modules/         apps de cada tenant (catalog, orders, inventory, nfe, payments...)
  apps/integrations/    integrações com serviços externos
  apps/management/      ERP
  api/v1/               rotas e views da API REST versionada
  requirements/         base.txt, development.txt, production.txt
frontend/
  src/                  App React (src/services/api.ts faz as chamadas à API)
docs/
  geral/, ecommerce/, erp/   requisitos, casos de uso, diagramas e modelagem
```

## Regras do multi-tenant (importante)

- `SHARED_APPS` (em `backend/config/settings/base.py`) vão para o schema **public**. `TENANT_APPS` são criados em **cada** schema de tenant.
- Ao criar um app novo, decida conscientemente se ele é compartilhado ou por tenant e registre-o na lista certa.
- `TENANT_MODEL = "tenants.Tenant"` e `TENANT_DOMAIN_MODEL = "tenants.DomainTenant"`.
- `TenantMainMiddleware` deve continuar sendo o **primeiro** middleware.
- Migrações: use `python manage.py migrate_schemas` (`--shared` para o schema público), e não o `migrate` comum.
- Nunca escreva código que permita um tenant acessar dados de outro.
- Rotas: `config/urls.py` são as das lojas; `config/urls_public.py`, as do domínio público (`PUBLIC_SCHEMA_URLCONF`). APIs de loja não podem ir para as rotas públicas.
- Usuários são **por loja**: o app `users` está em `SHARED_APPS` (admins da plataforma, no schema público) e também em `TENANT_APPS` (clientes e equipe de cada loja, no schema dela). O mesmo e-mail pode existir em duas lojas como contas diferentes e os IDs se repetem entre schemas; por isso o login usa `TenantTokenObtainPairView` e a API usa `TenantJWTAuthentication` (`apps/shared/users/tenant_jwt*.py`), que gravam e conferem o schema dentro do token.
- Para alterar dados de uma loja, use as permissões de `apps/shared/core/permissions.py` (`IsTenantStaff`, `IsTenantStaffOrReadOnly`), que exigem `UserMaster`/`Employee` ativo no schema da loja. Estar logado não basta (clientes também são usuários da loja).
- Models dos `TENANT_APPS` não têm FK para `Tenant`: o isolamento vem do schema. A exceção são as configurações da loja (`PaymentSettings`, `FiscalInformation`, `ShippingSettings`), ligadas ao tenant por `OneToOne`.
- Estoque, carrinho e pedidos trabalham com **variações** (`ProductVariant`): cada variação tem um `Stock`. Produto sem cor/tamanho usa a variação padrão (`inventory.services.variacao_padrao`), criada junto com o produto.
- `Tenant.auto_create_schema = False`: o schema é criado explicitamente (`tenants/services.py`, admin e testes chamam `create_schema`).
- Integrações externas (Mercado Pago, Focus NFe, Melhor Envio): clientes HTTP em `apps/integrations/<serviço>/client.py`, regras nos `services.py` dos módulos. Cada loja tem as próprias credenciais (configuradas no painel), guardadas com `EncryptedTextField` e nunca devolvidas pela API. Preços e totais são sempre recalculados no servidor. Guia em `docs/integracoes.md`; testes simulam as APIs com `responses` (`IntegracoesTestCase`); `backend/scripts/simulador_apis.py` simula as APIs para testes manuais.
- Regras de negócio ficam em `services.py` (ex.: `apps/modules/inventory/services.py`, `apps/modules/orders/services.py`), não nas views.

## Comandos úteis (rodar dentro de `backend/`)

```bash
pip install -r requirements/development.txt -r requirements/base.txt
python manage.py migrate_schemas --shared
python manage.py migrate_schemas
python manage.py criar_tenant --publico --nome "Plataforma" --email contato@plataforma.com --dominio localhost
python manage.py criar_tenant --nome "Loja X" --email contato@lojax.com --dominio lojax.localhost
python manage.py runserver
pytest
black . && isort . && flake8
```

Testes: `pytest` usa `config/settings/test.py` e um PostgreSQL real. Testes de API herdam de `LojaTestCase` (`apps/shared/core/testing.py`), que cria uma loja de teste com schema próprio.

Com Docker (Django + PostgreSQL), também dentro de `backend/`:

```bash
docker compose -f docker/docker-compose-backend.yml up --build
```

Autenticação da API: `POST /api/v1/auth/token/` com e-mail e senha retorna o JWT; use o header `X-Access-Token: Bearer <access>` (não `Authorization`, que no modo privado de produção é usado pela senha do site no nginx).
O access dura 15 min; `POST /api/v1/auth/token/refresh/` devolve access **e refresh novos** (rotação: o antigo é revogado) e `POST /api/v1/auth/logout/` revoga o refresh. Para derrubar todas as sessões de alguém, use `revogar_sessoes(user)`.

## Segurança e LGPD (guia em `docs/seguranca-lgpd.md`)

- Ações sensíveis vão para a trilha de auditoria com `registrar(request, AuditLog.ACAO, ...)` (`apps/shared/users/auditoria.py`). O `AuditLog` é imutável.
- Verificação em duas etapas (TOTP) em `apps/shared/users/totp.py`; o login (API e `/admin/`) pede o código de quem ativou. Recuperação: `manage.py desativar_2fa`.
- Rotas públicas sensíveis usam `LimiteDeTaxa` + `throttle_scope` (taxas em `LIMITES_DE_TAXA`). O login bloqueia a conta após `LOGIN_MAX_TENTATIVAS` e responde sempre a mesma mensagem.
- E-mails: `apps/shared/core/emails.py` (`enviar_email`, `url_da_loja`). Links sempre com o domínio da loja salvo no banco, **nunca** com o Host da requisição. E-mails de pedido usam `transaction.on_commit` (`apps/modules/orders/notificacoes.py`).
- Direitos do titular em `apps/shared/users/lgpd.py`: consentimentos (com IP e versão), exportação e exclusão por **anonimização** (pedidos e dados fiscais são mantidos). Dado pessoal novo em um model precisa entrar em `exportar_dados` e `excluir_conta`.
- Cupons (`apps/modules/coupons`, guia em `docs/cupons.md`): o checkout recebe só o código; desconto e frete são calculados em `coupons/services.py`, com o cupom travado na transação.
- Avaliações (`apps/modules/reviews`, guia em `docs/avaliacoes.md`): só quem recebeu o produto avalia; moderação antes de publicar.
- ERP (guia em `docs/erp.md`): apps `finance`, `suppliers`, `purchases`, `crm`, `notifications`, `production`, `campaigns` em `TENANT_APPS`. O preço de venda é sempre `ProductVariant.final_price` (já com a campanha ativa). Acesso por módulo com `ModuloERP("financeiro" | "compras" | "clientes" | "producao")`; o dono acessa tudo e só ele gerencia funcionários e cargos. Venda paga vira entrada no financeiro e reembolso vira saída (automático). Avisos à equipe: `avisar_equipe` (notificação + e-mail) ou `notificar_equipe` (só notificação).
- Uploads de imagem: sempre por `apps/shared/core/uploads.py` (`salvar_imagem`): valida com Pillow, limita pixels, regrava em WebP sem EXIF e salva com nome aleatório na pasta da loja. Nunca grave o arquivo enviado do jeito que veio.
- Suporte (`apps/shared/support`, em `SHARED_APPS`): chamados das lojas no schema público, com FK para `Tenant`; do lado da loja, filtre SEMPRE por `request.tenant`.
- Mudanças de status do pedido passam por `orders/services.py` (`avancar_status`, `TRANSICOES_DA_EQUIPE`), que registra o histórico e avisa o cliente.
O usuário (`users.User`, login por e-mail) é o `AUTH_USER_MODEL`; use sempre `get_user_model()`.

Produção: `docker-compose.prod.yml` na raiz (PostgreSQL + gunicorn + nginx com o React compilado). Guia em `docs/deploy.md`.

Frontend (dentro de `frontend/`):

```bash
npm install
npm start
npm test
```

## Configuração

- Segredos e configs vêm de variáveis de ambiente via `python-decouple` (ex.: `SECRET_KEY`, `DJANGO_SETTINGS_MODULE`).
- O settings padrão é `config.settings.development`.
- **Nunca** commite `.env`, senhas ou chaves de API.

## Convenções

- Python formatado com **black** e **isort**, verificado com **flake8**.
- Endpoints novos ficam em `backend/api/v1/<modulo>/` (com `views.py` e `urls.py`).
- Ao alterar models, gere as migrações do app correspondente.
- Mantenha a documentação em `docs/` coerente com mudanças nos requisitos ou na modelagem.
