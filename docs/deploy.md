# Deploy na Digital Ocean

Este guia coloca a plataforma no ar em **um único servidor** (Droplet), usando o
`docker-compose.prod.yml` da raiz do projeto.

## Como funciona

```
navegador ──► Cloudflare (HTTPS) ──► Droplet: nginx (porta 80)
                                        ├── /            → React compilado
                                        └── /api, /admin → Django (gunicorn) ──► PostgreSQL
```

- Cada loja usa um **subdomínio**: `lojax.minhaplataforma.com.br`, `lojay.minhaplataforma.com.br`...
- O nginx repassa o domínio acessado para o Django, e o **django-tenants** escolhe o schema
  da loja correspondente.
- O domínio principal (`minhaplataforma.com.br`) é o **tenant público**: serve o admin da
  plataforma, mas não as APIs das lojas.

> Os passos abaixo foram montados a partir da configuração testada localmente (a mesma
> stack de produção, com nginx, gunicorn e PostgreSQL). O deploy na Digital Ocean em si
> ainda não foi feito, então confira cada passo com calma.

## 1. Domínio e DNS (Cloudflare)

O HTTPS fica mais simples com o **Cloudflare** (plano gratuito), porque o certificado dele já
cobre o domínio e todos os subdomínios de primeiro nível (`*.minhaplataforma.com.br`).

1. Cadastre o domínio no Cloudflare e troque os *nameservers* no registro do domínio
   (ex.: Registro.br) pelos que o Cloudflare indicar.
2. Depois de criar o Droplet (passo 2), adicione dois registros DNS do tipo **A**, com o
   proxy ligado (nuvem laranja):
   - `@` → IP do Droplet
   - `*` → IP do Droplet
3. Em **SSL/TLS**, escolha o modo **Flexible** para começar.

> **Atenção:** no modo *Flexible*, o trecho entre o Cloudflare e o seu servidor não é
> criptografado. Serve para o MVP, mas depois o ideal é usar o modo **Full (strict)** com um
> *Origin Certificate* do Cloudflare instalado no nginx.

## 2. Criar o servidor (Droplet)

1. Na Digital Ocean: **Create → Droplets**.
2. Imagem: **Marketplace → Docker on Ubuntu** (já vem com Docker e Docker Compose).
3. Tamanho: **2 GB de RAM** é um bom começo (o build do React precisa de memória).
4. Autenticação: use **chave SSH** em vez de senha.

Acesse o servidor e libere só as portas necessárias:

```bash
ssh root@IP_DO_DROPLET
```

```bash
ufw allow OpenSSH && ufw allow 80/tcp && ufw --force enable
```

## 3. Baixar o projeto e configurar

```bash
git clone https://github.com/Deh0/saas-multi-tenant-demo.git && cd saas-multi-tenant-demo
```

```bash
cp producao.env.exemplo .env
```

Edite o `.env` (por exemplo com `nano .env`) e preencha:

- `SECRET_KEY`: gere uma chave com `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`
- `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`: troque pelo seu domínio
- `DB_PASSWORD`: uma senha forte

O `.env` contém senhas: ele está no `.gitignore` e **nunca** deve ir para o repositório.

## 4. Subir

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

O primeiro build leva alguns minutos. Para acompanhar:

```bash
docker compose -f docker-compose.prod.yml logs -f backend
```

## 5. Criar a plataforma e as lojas

O tenant público usa o domínio principal:

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py criar_tenant --publico --nome "Plataforma" --email contato@minhaplataforma.com.br --dominio minhaplataforma.com.br
```

Cada loja nova, já com o usuário dono (que acessa o painel):

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py criar_tenant --nome "Loja X" --email contato@lojax.com.br --dominio lojax.minhaplataforma.com.br --admin-email dono@lojax.com.br --admin-senha "UMA-SENHA-FORTE" --admin-cpf 52998224725
```

O dono da loja já é superusuário **daquela loja** (acessa `https://lojax.../admin/`). Cada loja tem a própria tabela de usuários, então ele não entra em outras lojas.

Um superusuário para o admin **da plataforma** (`https://minhaplataforma.com.br/admin/`: planos, lojas e domínios), criado no schema público:

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

Pronto: acesse `https://lojax.minhaplataforma.com.br`.

## 6. Atualizar o sistema

Depois de novos commits no GitHub:

```bash
git pull && docker compose -f docker-compose.prod.yml up -d --build
```

As migrações rodam sozinhas quando o backend reinicia.

## 7. Backup do banco

Gera um arquivo `.sql` com todas as lojas (todos os schemas):

```bash
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U saas saas > backup-$(date +%F).sql
```

Guarde os backups **fora** do servidor (ex.: Spaces da Digital Ocean). Os Droplets também
oferecem backups automáticos semanais, como camada extra.

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| `Bad Request (400)` | O domínio não está em `ALLOWED_HOSTS` no `.env` |
| Página da loja carrega, mas a API dá 404 | Não existe loja com esse domínio: rode o `criar_tenant` |
| "Too many redirects" | Cloudflare em *Off*, ou `SECURE_SSL_REDIRECT=True` sem HTTPS |
| Erro 403 (CSRF) ao entrar no `/admin/` | `CSRF_TRUSTED_ORIGINS` não tem o domínio com `https://` |
