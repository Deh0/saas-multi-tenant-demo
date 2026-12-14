# Deploy na Digital Ocean

Este guia coloca a plataforma no ar em **um único servidor** (Droplet), usando o
`docker-compose.prod.yml` da raiz do projeto.

## Como funciona

```
navegador ──► Cloudflare (HTTPS) ──► Droplet: nginx (porta 80)
                                        ├── /            → React compilado
                                        └── /api, /admin → Django (gunicorn) ──► PostgreSQL
```

- Cada loja usa um **subdomínio**: `lojax.bribatti.com.br`, `lojay.bribatti.com.br`...
- O nginx repassa o domínio acessado para o Django, e o **django-tenants** escolhe o schema
  da loja correspondente.
- O domínio principal (`bribatti.com.br`) é o **tenant público**: serve o admin da
  plataforma, mas não as APIs das lojas.

> Os passos abaixo foram montados a partir da configuração testada localmente (a mesma
> stack de produção, com nginx, gunicorn e PostgreSQL). O deploy na Digital Ocean em si
> ainda não foi feito, então confira cada passo com calma.

## 1. Domínio e DNS (Cloudflare)

O HTTPS fica mais simples com o **Cloudflare** (plano gratuito), porque o certificado dele já
cobre o domínio e todos os subdomínios de primeiro nível (`*.bribatti.com.br`).

Hoje o DNS do `bribatti.com.br` está na GoDaddy (nameservers `ns29/ns30.domaincontrol.com`).

1. Crie uma conta no Cloudflare e adicione o site `bribatti.com.br` (plano Free).
2. O Cloudflare importa os registros DNS atuais. **Antes de continuar, confira se vieram os
   registros de e-mail**: os `MX`, os `TXT` (SPF), o CNAME `email` e os dois CNAME
   `secureserver..._domainkey` (DKIM). Se algum faltar, adicione à mão, copiando da GoDaddy;
   sem eles, o seu e-mail @bribatti.com.br para de funcionar. Nesses registros de e-mail,
   deixe o proxy **desligado** (nuvem cinza).
3. Na GoDaddy, troque os *nameservers* do domínio pelos dois que o Cloudflare mostrar.
   A troca pode levar algumas horas.
4. Depois de criar o Droplet (passo 2), no Cloudflare, crie ou edite dois registros do tipo
   **A**, com o proxy **ligado** (nuvem laranja):
   - `@` → IP do Droplet (substitui o registro "Parked" atual)
   - `*` → IP do Droplet (todas as lojas: `loja1.bribatti.com.br`, `loja2...`)
5. Em **SSL/TLS**, escolha o modo **Flexible** para começar.

> **Atenção:** no modo *Flexible*, o trecho entre o Cloudflare e o seu servidor não é
> criptografado. Serve para a fase de testes, mas antes do lançamento o ideal é usar o
> modo **Full (strict)** com um *Origin Certificate* do Cloudflare instalado no nginx.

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
- `FIELD_ENCRYPTION_KEY`: gere com o comando indicado no arquivo
- `SITE_USUARIO` e `SITE_SENHA`: o usuário e a senha do **modo privado** (veja abaixo)

Se algum valor tiver o caractere `$`, coloque-o **entre aspas simples** (`SITE_SENHA='a$b'`).

O `.env` contém senhas: ele está no `.gitignore` e **nunca** deve ir para o repositório.

### Modo privado (antes do lançamento)

Enquanto a plataforma não é lançada, ninguém além de você deve ver o site:

- **Senha do site:** com `SITE_USUARIO` e `SITE_SENHA` preenchidos, o navegador pede usuário e
  senha antes de mostrar **qualquer** página (lojas, painel, API e `/admin`). Se você esquecer
  de preencher, o site fica **totalmente bloqueado**: ele nunca abre por engano.
- **Cadastro fechado:** com `CADASTRO_ABERTO=False`, ninguém cria conta de cliente, mesmo
  passando pela senha do site.
- **Buscadores:** o site responde com `X-Robots-Tag: noindex`, para não aparecer no Google.
- **Exceção:** o endereço do webhook do Mercado Pago fica liberado (o Mercado Pago não sabe a
  senha do site); ele é protegido pela assinatura secreta.

No lançamento oficial, troque para `SITE_PUBLICO=true` e `CADASTRO_ABERTO=True` e reinicie:
`docker compose -f docker-compose.prod.yml up -d`.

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
docker compose -f docker-compose.prod.yml exec backend python manage.py criar_tenant --publico --nome "Plataforma" --email contato@bribatti.com.br --dominio bribatti.com.br
```

Uma loja de teste, já com você como dona (para acessar o painel):

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py criar_tenant --nome "Loja Teste" --email loja@bribatti.com.br --dominio teste.bribatti.com.br --admin-email SEU-EMAIL --admin-senha "UMA-SENHA-FORTE" --admin-cpf SEU-CPF
```

A dona da loja já é superusuária **daquela loja** (acessa `https://teste.bribatti.com.br/admin/`). Cada loja tem a própria tabela de usuários, então ela não entra em outras lojas.

Um superusuário para o admin **da plataforma** (`https://bribatti.com.br/admin/`: planos, lojas e domínios), criado no schema público:

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

Pronto: acesse `https://teste.bribatti.com.br`. O navegador vai pedir o usuário e a senha do
modo privado; depois, entre na loja com o e-mail e a senha de dona.

## 5.1 E-mail (recuperação de senha e avisos de pedido)

Sem um servidor SMTP configurado, "Esqueci minha senha" e os avisos de pedido **não chegam**
ao cliente (o texto só aparece no log do backend). Antes de abrir para clientes reais:

1. Crie uma conta em um provedor de e-mail transacional (ex.: Brevo, Amazon SES, Zoho).
2. No painel do provedor, **autentique o domínio** `bribatti.com.br`: ele mostra registros
   SPF, DKIM (e às vezes DMARC) para criar no Cloudflare (tipo TXT/CNAME, **nuvem cinza**).
   Sem isso, os e-mails caem no spam.
3. Preencha no `.env` as variáveis `EMAIL_*` e `DEFAULT_FROM_EMAIL` (veja `producao.env.exemplo`)
   e reinicie: `docker compose -f docker-compose.prod.yml up -d`.
4. Teste com "Esqueci minha senha" na loja de teste.

## 5.2 IP real dos visitantes e Cloudflare

O bloqueio de tentativas de login e a auditoria usam o IP do visitante. Com o Cloudflare
(nuvem laranja) + nginx, deixe `NUM_PROXIES=2` no `.env`; sem o Cloudflare na frente, use `1`.

Recomendado: no firewall do Droplet, aceite a porta 80 **somente dos IPs do Cloudflare**
(lista em https://www.cloudflare.com/ips/). Assim ninguém acessa o servidor direto pelo IP,
pulando o Cloudflare e forjando o próprio endereço.

## 5.3 Fotos dos produtos

As fotos enviadas pelo painel ficam no volume `media_data` (não somem quando o sistema é
atualizado) e são entregues direto pelo nginx, que só serve imagens de produto. O
`scripts/backup.sh` copia as fotos junto com o banco (`fotos-AAAA-MM-DD.tar.gz`).

Com muitas lojas, prefira o **Spaces** da Digital Ocean (armazenamento de arquivos com backup
próprio): crie um Space, gere uma chave de acesso e preencha `MEDIA_BUCKET`, `MEDIA_ENDPOINT`,
`MEDIA_ACCESS_KEY` e `MEDIA_SECRET_KEY` no `.env`. Cada loja continua com a própria pasta.

## 6. Atualizar o sistema

Depois de novos commits no GitHub:

```bash
git pull && docker compose -f docker-compose.prod.yml up -d --build
```

As migrações rodam sozinhas quando o backend reinicia.

## 7. Backup do banco

### Backup automático (todo dia)

O script `scripts/backup.sh` salva **todas as lojas** num arquivo compactado em `/root/backups`,
confere se o arquivo pode ser lido e apaga os backups locais com mais de 14 dias. Teste uma vez à mão:

```bash
./scripts/backup.sh
```

Depois agende no cron, junto com a manutenção diária (próxima seção). As linhas prontas estão em
`scripts/crontab.exemplo`:

```bash
crontab -e
```

### Cópia fora do servidor (obrigatório para clientes reais)

Se o Droplet for perdido, um backup guardado só nele some junto. Use também:

1. **Backups do Droplet** (painel da Digital Ocean → Droplet → Backups): cópia semanal da máquina inteira.
2. **Cópia diária para o Spaces** (armazenamento da Digital Ocean): crie um *Space* privado e uma chave
   de acesso, instale o `rclone` (`apt install rclone`), configure com `rclone config` (tipo "s3",
   provedor "DigitalOcean") e acrescente ao cron, depois do backup:

```bash
47 3 * * * rclone copy /root/backups spaces:NOME-DO-SPACE/backups >> /var/log/saas-backup.log 2>&1
```

### Restaurar um backup

Faça um teste de restauração de vez em quando: backup que nunca foi restaurado não é garantia.

```bash
docker compose -f docker-compose.prod.yml stop backend web
```

```bash
docker compose -f docker-compose.prod.yml exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < /root/backups/ARQUIVO.dump
```

```bash
docker compose -f docker-compose.prod.yml start backend web
```

## 8. Manutenção diária e monitoramento

O comando `manutencao_diaria` (agendado no cron, veja `scripts/crontab.exemplo`) roda em todas as lojas:

- envia **um** lembrete de carrinho abandonado (parado há mais de 24 h) a quem aceitou receber ofertas;
- cancela pedidos **não pagos há mais de 48 horas** (`PEDIDO_EXPIRA_HORAS`) e devolve o estoque
  reservado. Pedidos com pagamento em análise ou Pix ainda válido não são tocados;
- apaga sessões vencidas, carrinhos parados há 90 dias e auditoria com mais de 2 anos.

Se algum pagamento for aprovado depois que o pedido já foi cancelado, a equipe da loja recebe um
e-mail para decidir entre entregar ou reembolsar. A equipe também recebe e-mail quando um produto
chega ao **estoque mínimo** (definido no estoque de cada produto).

**Monitoramento:** cadastre `https://bribatti.com.br/api/v1/health/` num serviço gratuito como o
UptimeRobot (verificação a cada 5 minutos). Ele responde `{"status": "ok"}` e funciona mesmo no modo
privado. Se o site ou o banco caírem, você recebe um e-mail.

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| `Bad Request (400)` | O domínio não está em `ALLOWED_HOSTS` no `.env` |
| Página da loja carrega, mas a API dá 404 | Não existe loja com esse domínio: rode o `criar_tenant` |
| "Too many redirects" | Cloudflare em *Off*, ou `SECURE_SSL_REDIRECT=True` sem HTTPS |
| Erro 403 (CSRF) ao entrar no `/admin/` | `CSRF_TRUSTED_ORIGINS` não tem o domínio com `https://` |
