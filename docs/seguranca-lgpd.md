# Segurança e LGPD

Este guia explica **o que** a plataforma faz para proteger as contas e os dados pessoais dos
clientes das lojas, e **por que** cada decisão foi tomada. Os requisitos citados (RF/RNF) são os
do documento de requisitos.

## 1. Login

| Proteção | Como funciona | Onde |
|---|---|---|
| Mensagem genérica | E-mail inexistente e senha errada recebem a mesma resposta: ninguém descobre quais e-mails têm conta. | `tenant_jwt_views.py` |
| Bloqueio por tentativas | Após `LOGIN_MAX_TENTATIVAS` (5) erros, a conta fica bloqueada por `LOGIN_BLOQUEIO_MINUTOS` (15). Nem a senha certa entra nesse período. | `tenant_jwt_views.py` |
| Limite por IP | 10 tentativas de login por minuto, 10 cadastros e 5 pedidos de senha por hora por IP. Acima disso: HTTP 429. | `core/throttling.py`, `LIMITES_DE_TAXA` |
| Login do /admin/ | O formulário de login do admin usa a mesma regra de bloqueio, o mesmo limite por IP e a mesma auditoria (`details.origem = "admin"`). | `users/bloqueio.py`, `users/admin.py` |
| IP real | Atrás de Cloudflare + nginx, o IP do visitante vem do `X-Forwarded-For`, contando `NUM_PROXIES` a partir da direita (os valores à esquerda podem ser forjados). | `users/auditoria.py` |

## 2. Sessão (JWT)

- **Access token de 15 minutos**: se vazar, vale pouco tempo.
- **Refresh com rotação**: cada renovação devolve um refresh novo e coloca o antigo na lista de
  revogados (`token_blacklist`). Um refresh roubado para de funcionar quando o dono renova o dele.
- **Logout de verdade**: `POST /api/v1/auth/logout/` revoga o refresh no servidor.
- **Isolamento por loja**: o token guarda o schema da loja; um token da loja A é recusado na loja B
  (inclusive na renovação). Usuário bloqueado ou inativo também não renova.
- Trocar ou redefinir a senha **encerra todas as sessões** (`revogar_sessoes`).
- No React, várias requisições que descobrem ao mesmo tempo que o access venceu esperam uma
  **única** renovação (senão a segunda usaria um refresh já revogado e deslogaria o cliente).

## 3. Senha

- "Esqueci minha senha" (`POST /auth/password-reset/`): resposta sempre igual; o link vale 1 hora
  (`PASSWORD_RESET_TIMEOUT`), é de uso único e é montado com o **domínio da loja salvo no banco**.
  Se usássemos o cabeçalho `Host`, um atacante poderia pedir a redefinição da vítima com um Host
  falso e receber o token no próprio site (*host header poisoning*).
- Redefinir também desbloqueia a conta. O cliente recebe um aviso de "sua senha foi alterada".
- Trocar a senha logado (`POST /auth/password-change/`) exige a senha atual.

## 2.1 Verificação em duas etapas (2FA)

Opcional por conta e recomendada para a equipe da loja. Usa TOTP (RFC 6238), o padrão do Google
Authenticator e similares, implementado em `apps/shared/users/totp.py` com a biblioteca padrão do Python
e conferido contra os vetores oficiais da RFC.

- **Ativar** (Minha conta): `POST /auth/2fa/setup/` gera o segredo (guardado **criptografado**) e o QR
  code; o 2FA só passa a valer depois de `POST /auth/2fa/enable/` com um código válido.
- **Login**: senha certa sem código → `401 {"code": "otp_required"}` e o app mostra o campo. Código errado
  conta como tentativa falha (o bloqueio por tentativas impede chutar os 6 dígitos). Cada código vale
  uma única vez. O `/admin/` também pede o código.
- **Desativar** exige senha **e** código (quem roubou uma sessão aberta não consegue).
- **Perdeu o celular?** Depois de confirmar a identidade por outro canal, o suporte da plataforma roda:
  `python manage.py desativar_2fa --loja <schema> --email <email>` (fica na auditoria).

## 3.1 Confirmação de e-mail

No cadastro o cliente recebe um link (`/confirmar-email?token=...`) com um token **assinado** pelo
Django (`django.core.signing`): sem tabela extra, impossível de falsificar sem a `SECRET_KEY`,
válido por 3 dias e invalidado se o e-mail da conta mudar. A compra **não** é bloqueada; "Minha conta"
mostra um lembrete com o botão de reenvio. A equipe vê se o e-mail foi confirmado em `email_verified`.

## 4. Trilha de auditoria

`AuditLog` registra login, falhas, bloqueios, logout, cadastro, senha, exportação e exclusão de
dados e alterações de configuração, com IP, navegador e data. É **imutável**: o model recusa
alteração e exclusão, e o admin é somente leitura. A equipe da loja consulta em
`GET /api/v1/auth/audit/?action=login_falhou`.

## 5. LGPD: direitos do titular

| Direito (art. 18) | Implementação |
|---|---|
| Consentimento (art. 8º) | No cadastro, aceite **obrigatório e não pré-marcado** dos Termos e da Política, gravado em `LGPDConsent` com data, IP e versão (`TERMOS_VERSAO`). Marketing é separado, opcional e revogável em "Minha conta". |
| Acesso e portabilidade | `GET /auth/me/export/` baixa um JSON com cadastro, endereços, pedidos e consentimentos. |
| Correção | `PATCH /auth/me/` (nome, sobrenome, telefone). E-mail e CPF identificam a conta e são corrigidos pela loja. |
| Eliminação | `POST /auth/me/delete/` com a senha. A conta é **anonimizada**: nome, e-mail, CPF, telefone, endereços e carrinhos são apagados e o login é desativado. Pedidos e notas fiscais ficam (obrigação legal, art. 16, I), com o endereço da entrega congelado no pedido. |

A exclusão é recusada enquanto houver pedido em andamento (inclusive aguardando pagamento: um PIX
pode cair depois, e a NF-e ainda precisa do CPF verdadeiro). Contas da equipe da loja também não se
excluem por ali.

As páginas `/termos` e `/privacidade` são **textos-base** escritos a partir do que a plataforma
realmente faz. **Revise com um advogado antes do lançamento.** Ao mudar o texto, aumente a versão.

## 6. Identidade da loja (Decreto 7.962/2013)

O comércio eletrônico deve mostrar nome empresarial, CNPJ e contato. `GET /api/v1/store/` (público)
alimenta o cabeçalho (nome e logo) e o rodapé (razão social, CNPJ, e-mail, telefone). A equipe edita
nome fantasia, contatos e logo na aba "Dados da loja" do painel; razão social e CNPJ não mudam por ali.

## 7. Cabeçalhos HTTP (nginx)

`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
strict-origin-when-cross-origin`, `Permissions-Policy` sem câmera, microfone ou localização, e
`server_tokens off`. Não há Content-Security-Policy rígida por enquanto, para não quebrar o formulário
de cartão do Mercado Pago (que carrega scripts e iframes do domínio dele).

## 7.1 Upload de imagens

As fotos de produto passam por `apps/shared/core/uploads.py`:

- o arquivo é **aberto com o Pillow**: se não for imagem de verdade (um executável ou HTML
  renomeado para .jpg, um SVG com script), é recusado;
- limite de 8 MB e de 40 milhões de pixels (contra "bombas de descompressão");
- a imagem é **regravada em WebP**, o que descarta os metadados EXIF (fotos de celular podem
  trazer a **localização GPS** de quem fotografou) e elimina arquivos "poliglotas";
- nome aleatório (UUID) dentro da pasta da loja;
- em produção, o nginx serve **só** `/media/<loja>/produtos/<uuid>.webp`; qualquer outro caminho
  em `/media/` responde 404.

O **logo da loja** (Painel → Loja) usa o mesmo caminho: `POST /api/v1/store/logo/` passa por `salvar_imagem(pasta="loja")`, apaga o logo anterior enviado por ali e registra `CONFIGURACOES_ALTERADAS` na auditoria. O nginx só serve arquivos `.webp` com nome aleatório nas pastas `produtos/` e `loja/`.

## 8. Dependências com falhas conhecidas

Bibliotecas também têm falhas de segurança descobertas com o tempo. Uma vez por mês (e antes de cada
lançamento), dentro de `backend/`:

```bash
pip install pip-audit
```

```bash
pip-audit -r requirements/base.txt -r requirements/production.txt
```

Atualize o que aparecer (prefira versões de correção, como 5.2.19 → 5.2.20) e rode o `pytest`.
No frontend, `npm audit` aponta principalmente o `react-scripts` (ferramentas de build): isso não vai
para o navegador do cliente, porque o nginx serve só os arquivos já compilados.

## 9. Pendências conhecidas (próximos passos)

- Tornar a verificação em duas etapas **obrigatória** para a equipe da loja (hoje é opcional).
- Códigos de recuperação do 2FA (hoje a recuperação é pelo suporte, com `desativar_2fa`).
- Envio de e-mails em fila com novas tentativas (ex.: Celery). Hoje, em produção, o envio é feito numa thread: se o container reiniciar no meio, o e-mail se perde.
- Mover os tokens do `localStorage` para cookies `HttpOnly`.
- Política de retenção automática (apagar registros de auditoria e carrinhos antigos).
