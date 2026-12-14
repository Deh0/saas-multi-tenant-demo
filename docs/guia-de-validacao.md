# Guia de validação do branch `claude/mvp-seguranca-lgpd`

Roteiro para testar as novidades antes de juntar ao `main` e subir para produção.
Cada item diz **o que testar** e **o resultado esperado**. Os testes automáticos já cobrem as
regras (`pytest` no backend e `npm test` no frontend); este roteiro é para ver funcionando de verdade.

## 0. Preparar o ambiente local

Dentro de `backend/`:

```bash
python manage.py migrate_schemas --shared
```

```bash
python manage.py migrate_schemas
```

As migrações novas são: auditoria, versão do consentimento e 2FA (`users`), cupom e lembrete de
carrinho (`orders`), `coupons`, `reviews` e a lista de tokens revogados (`token_blacklist`).
Em produção elas rodam sozinhas quando o backend reinicia.

Os e-mails aparecem **no terminal do `runserver`** (em desenvolvimento não são enviados).

## 1. Conta e segurança

| Teste | Esperado |
|---|---|
| Errar a senha 5 vezes no login | Mensagem "Muitas tentativas"; nem a senha certa entra por 15 min |
| E-mail inexistente vs. senha errada | Mesma mensagem nos dois casos |
| "Esqueci minha senha" | Link no terminal; abre a tela "Criar nova senha"; o link não funciona uma 2ª vez |
| Login no `/admin/` com senha errada 5 vezes | Também bloqueia |
| Minha conta → Ativar 2FA (Google Authenticator) | QR code; pede senha + código para ativar |
| Sair e entrar de novo | Depois da senha, aparece o campo do código |
| Sair | O refresh token deixa de valer (o "Sair" agora vale no servidor) |
| Painel → `GET /api/v1/auth/audit/` (ou admin → Registros de auditoria) | Logins, falhas, bloqueios, 2FA etc. |

## 2. LGPD

| Teste | Esperado |
|---|---|
| Cadastro sem marcar os termos | Botão desabilitado; a API também recusa |
| Cadastro completo | E-mail de confirmação no terminal; o link confirma |
| Minha conta → Baixar meus dados | Arquivo `meus-dados.json` com cadastro, pedidos, avaliações e consentimentos |
| Minha conta → desmarcar ofertas | Para de receber lembrete de carrinho |
| Minha conta → Excluir conta (com pedido em andamento) | Recusa com explicação |
| Excluir conta (sem pedidos em aberto) | Sai da conta; o e-mail fica livre para novo cadastro; pedidos antigos continuam no painel |
| Rodapé → Termos e Privacidade | Textos com nome, CNPJ e e-mail da loja (**revisar com advogado**) |

## 3. Loja e pedidos

| Teste | Esperado |
|---|---|
| Painel → Dados da loja: nome fantasia e logo | Aparecem no cabeçalho e no rodapé (recarregue a página) |
| Painel → Cupons: criar `TESTE10` (10%) | Aparece na lista |
| Checkout com `teste10` | Desconto mostrado e aplicado no total; "Meus pedidos" mostra o desconto |
| Cupom de frete grátis | Frete riscado e "grátis"; total sem frete |
| Painel → Pedidos: avançar um pedido pago até "Entregue" | Cliente recebe e-mail em cada etapa |
| Cliente → Meus pedidos → Avaliar (pedido entregue) | Avaliação fica "aguardando moderação" |
| Painel → Avaliações → Publicar com resposta | Aparece na vitrine com estrelas e a resposta |
| Painel → Resumo | Vendas, ticket médio, a enviar, mais vendidos, estoque baixo |
| Painel → Pedidos → Baixar planilha (CSV) | Abre no Excel com acentos e valores certos |
| Estoque mínimo: definir 3 e vender até chegar nele | Equipe recebe "Estoque baixo" por e-mail |

## 4. Mercado Pago (no sandbox, com o cartão de teste)

| Teste | Esperado |
|---|---|
| Pagar um pedido com cupom | O valor cobrado é o total com desconto |
| Painel → Pedidos → **Reembolsar e cancelar** | Duas confirmações; pedido cancelado; pagamento `refunded`; estoque volta (se escolhido) |

> O reembolso usa `POST /v1/orders/{id}/refund` e **ainda não foi testado no sandbox real**
> (só com respostas simuladas). Valide antes de usar com clientes.

## 5. Manutenção e operação

```bash
python manage.py manutencao_diaria
```

Esperado: um resumo por loja (pedidos expirados, lembretes, limpezas). Para ver a expiração,
crie um pedido sem pagar e rode com `PEDIDO_EXPIRA_HORAS=0`.

```bash
curl http://lojax.localhost:8000/api/v1/health/
```

Esperado: `{"status": "ok"}`.

## 6. Depois de subir para produção

1. Revisar os novos campos do `.env` em `producao.env.exemplo` (e-mail, `NUM_PROXIES`, prazos).
2. Configurar o provedor de e-mail (`docs/deploy.md`, seção 5.1).
3. Agendar backup e manutenção no cron (`scripts/crontab.exemplo`).
4. Cadastrar `https://bribatti.com.br/api/v1/health/` num monitor (UptimeRobot).
5. Ativar o 2FA na sua conta de dona da loja.
6. Testar o reembolso no sandbox (item 4).

Guias completos: `docs/seguranca-lgpd.md`, `docs/cupons.md`, `docs/avaliacoes.md`,
`docs/integracoes.md` e `docs/deploy.md`.
