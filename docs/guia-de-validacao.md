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

## 3.1 ERP (sistema de gestão)

| Teste | Esperado |
|---|---|
| Painel → Funcionários: criar o cargo "Contador" só com Financeiro | Cargo listado |
| Cadastrar um funcionário com esse cargo | A senha provisória aparece uma vez; ele recebe e-mail sem a senha |
| Entrar como o funcionário | Vai direto para "Crie a sua senha"; depois só vê a aba Financeiro além das da operação |
| Desativar o funcionário | A sessão dele cai e o login passa a falhar; aparece em "Ver desativados" |
| Financeiro: lançar o aluguel com vencimento amanhã | Aparece em "Contas vencidas ou a vencer"; "Marcar como paga" muda o saldo |
| Pagar um pedido na loja | A venda aparece sozinha como entrada no Financeiro |
| Financeiro: definir a meta do mês | Barra de progresso no Resumo |
| Compras: cadastrar fornecedor com WhatsApp e solicitar | Abre o WhatsApp com a mensagem pronta |
| Avançar a compra até "Conferir e finalizar" | Pergunta a quantidade recebida; entra no estoque e vira conta a pagar |
| Clientes: abrir um cliente sem pedido em andamento | CPF, e-mail e telefone mascarados; sem endereço |
| Com pedido pago e não entregue | Contato completo; "Revelar para conferência" mostra o CPF e registra na auditoria |
| Clientes → Dar um cupom exclusivo | O cliente recebe o código por e-mail; outra conta não consegue usar |
| Vender (balcão): 2 itens, Pix, consumidor final | Pedido já entregue; estoque baixa; entrada no Financeiro; seu nome como vendedor |
| Campanhas: 10% numa coleção por 1 dia | Vitrine mostra "de/por"; carrinho e balcão cobram o preço com desconto |
| Produção: ordem com etapas e matéria-prima | Etapas em ordem; ao concluir, a peça entra e a matéria-prima sai do estoque |
| Cliente: "Solicitar troca ou devolução" num pedido entregue | Aparece em Pedidos → Trocas e devoluções; aceitar arrependimento faz o reembolso |
| Pagamentos e notas: "Conciliar com o Mercado Pago" | Pagamentos pendentes recebem o status real |
| Suporte: abrir um chamado de Orçamento | Responder no admin da plataforma (bribatti.com.br/admin) com valor e prazo; a loja é notificada e, ao aceitar, vira conta a pagar |
| Sininho (Notificações) | Novo pedido, estoque baixo, avaliação negativa etc.; marcar como lida |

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

Guias completos: `docs/erp.md`, `docs/seguranca-lgpd.md`, `docs/cupons.md`, `docs/avaliacoes.md`,
`docs/integracoes.md` e `docs/deploy.md`.
