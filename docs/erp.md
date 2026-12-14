# ERP (sistema de gestão da loja)

O ERP fica dentro do **Painel da loja** (`/painel`), em abas. Cada loja tem os próprios dados,
porque todos os apps do ERP estão em `TENANT_APPS` (um schema por loja, sem FK para `Tenant`).

## Quem vê o quê (RF035.1, RF084)

| Perfil | Acesso |
|---|---|
| **Dono** (`UserMaster` ativo) | Tudo, inclusive funcionários e cargos |
| **Funcionário** (`Employee` ativo) | Abas da operação (resumo, produtos, estoque, pedidos, cupons, avaliações, dados da loja) + os **módulos** liberados no cargo |
| **Cliente** | Nada do painel |

Os módulos liberáveis por cargo são `financeiro`, `compras`, `clientes` e `producao`
(`MODULOS_ERP` em `apps/shared/core/permissions.py`). Um funcionário pode ter
**permissões individuais** que substituem as do cargo (RF084.1).
Nas views, use `permission_classes = [ModuloERP("financeiro")]`.

**Funcionários e cargos ficam só com o dono.** Se um funcionário pudesse editar cargos, ele
poderia liberar para si mesmo qualquer módulo (escalada de privilégio).

## Módulos

| Aba | Requisitos | O que faz | Onde |
|---|---|---|---|
| Vender (balcão) | RF051, RF051.1 | Venda presencial (PDV): produtos com preço do servidor, Pix/dinheiro/maquininha, desconto, cliente por CPF ou "Consumidor final". Já nasce paga e entregue, baixa o estoque, entra no financeiro e registra quem vendeu (desempenho no perfil do funcionário) | `orders/balcao.py` |
| Pedidos → Trocas e devoluções | RF052, RF052.1 | O cliente pede em "Meus pedidos" (arrependimento em 7 dias, defeito em 90, troca em 30, contados da entrega); a equipe aceita (arrependimento/defeito: **reembolso automático**) ou recusa com justificativa enviada por e-mail | `orders/devolucoes.py` |
| Resumo | RF039–RF045, RF047, RF058 | **Gráfico de faturamento** (por dia; por mês em 12 meses, com tabela equivalente), vendas, pedidos, ticket médio, comparação com o período anterior, a enviar, aguardando pagamento, meta do mês, mais vendidos, estoque baixo e produtos parados | `orders/services.py` (`resumo_de_vendas`) |
| Financeiro | RF066–RF067 | Lançamentos de entrada e saída com categorias, contas a pagar, fluxo de caixa (saldo inicial, entradas, saídas, saldo final), lucro líquido, relatório CSV e meta de vendas. **Vendas pagas entram sozinhas e reembolsos saem sozinhos** | `apps/modules/finance` |
| Pagamentos e notas | RF074.1–RF074.6, RF076.3–RF076.5 | Cada tentativa de pagamento com busca e filtros; tentativas por pedido; **suspeitas** (3+ recusas no mesmo pedido em 24 h ou recusa por risco); indicadores (aprovado, taxa de aprovação, estornos, pendentes); **conciliação com o Mercado Pago** (botão e diariamente na manutenção) para pegar webhooks perdidos; notas fiscais com busca, status, DANFE/XML, atualizar, cancelar e reemitir | `payments/gestao.py` |
| Compras | RF068 | Fornecedores, produtos vinculados, solicitação pelo WhatsApp com mensagem pronta, etapas (aguardando → confirmado → em trânsito → entregue → finalizado), entrada no estoque e conta a pagar ao finalizar, prazo médio real, alertas e sugestões de compra | `apps/modules/suppliers`, `apps/modules/purchases` |
| Campanhas | RF072, RF072.1, RF072.2 | Desconto automático (sem código) em produtos ou coleções, por período, em % ou valor fixo por unidade; vale o maior desconto. O preço com campanha é o `final_price` da variação, então vitrine ("de/por"), carrinho, checkout e balcão usam o mesmo valor. Desempenho: pedidos, unidades, receita e mais vendidos | `apps/modules/campaigns` |
| Produção | RF069–RF071 | Tempo médio por produto (sugere o prazo), ordens com responsável, etapas em sequência (corte, costura...) e matéria-prima por peça. Concluir confirma a quantidade: **a peça entra e a matéria-prima sai do estoque** (tudo ou nada). "Atrasado" é calculado; atrasos aparecem no Resumo e viram notificação diária | `apps/modules/production` |
| Clientes | RF064 | Busca, indicadores (total, novos, recorrentes), perfil em seções, regra de recorrente configurável, cupom exclusivo para um cliente | `apps/modules/crm` |
| E-mails | RF087 | Modelos dos e-mails de cada etapa do pedido, com marcadores `{cliente}` `{pedido}` `{loja}` `{total}` `{itens}` `{link}`, pré-visualização e "restaurar padrão". Os marcadores são trocados um a um (sem `str.format`, que permitiria *template injection*) | `notifications.ModeloEmail`, `orders/notificacoes.py` |
| Suporte | RF080, RF080.1–RF080.4, RF080.6 | Chamados da loja para a plataforma com protocolo automático (`BT-2026-000123`), conversa, busca e encerramento. A Bribatti responde no admin do domínio público e a loja recebe uma notificação. **Orçamentos (RF081):** chamado da categoria "Orçamento" recebe valor e prazo da plataforma; o dono aceita e o valor vira conta a pagar no Financeiro da loja | `apps/shared/support` |
| Funcionários | RF033, RF082–RF086 | Cadastro com senha provisória, primeiro acesso obrigatório, cargos com módulos, desativar/reativar, nova senha, atividades (auditoria) | `apps/shared/users/funcionarios.py` |
| Notificações (cabeçalho) | RF078 | Avisos internos por pessoa: novo pedido, estoque baixo, avaliação negativa, conta vencendo, compra sem resposta, pagamento em pedido cancelado | `apps/modules/notifications` |
| Pedidos, Cupons, Avaliações, Dados da loja | RF029.2, RF050, RF053, RF054, RF073, RF074.4, RF077, RF079.1 | Já existiam (ver `docs/cupons.md`, `docs/avaliacoes.md`, `docs/integracoes.md`) | |

## Privacidade na página de clientes (LGPD)

- A lista mostra CPF, e-mail e telefone **mascarados** (`***.444.777-**`, `an***@x.com`).
- Contato e endereço completos aparecem **só enquanto o cliente tem pedido em andamento**:
  é quando a equipe precisa deles para nota fiscal e entrega (RF064.2).
- O CPF completo exige uma ação explícita ("Revelar para conferência"), só com pedido em andamento,
  e **cada revelação fica na auditoria** com quem viu e quando (RF064.2.1).

## Senhas da equipe

- A **senha provisória** aparece uma única vez para o dono, que a entrega ao funcionário. Ela **não
  vai por e-mail**: um e-mail interceptado entregaria o acesso. O e-mail de boas-vindas só traz o
  endereço de acesso.
- No primeiro login, a API só libera "me", troca de senha e logout até a pessoa criar a própria senha
  (`TenantJWTAuthentication`, `must_change_password`). Isso vale no servidor, não só na tela.
- Desativar um funcionário encerra as sessões **na hora** e bloqueia novos logins; o histórico fica.

### Por que não há expiração de senha a cada 90 dias (RF034.1)

A recomendação atual do NIST (SP 800-63B, seção 5.1.1.2) é **não** forçar troca periódica: as pessoas
passam a usar senhas previsíveis ("Loja@2026", "Loja@2027"). A troca só deve ser exigida quando há
suspeita de vazamento. No lugar disso, a plataforma oferece senha forte validada, bloqueio por
tentativas, verificação em duas etapas e "nova senha" pelo dono (que derruba as sessões).

### Venda no balcão e nota fiscal

A venda no balcão **não emite NF-e automaticamente**: venda presencial ao consumidor usa a NFC-e (nota
de consumidor), que tem outro fluxo na Focus NFe e na SEFAZ. Até ela ser integrada, emita a nota pelo
sistema que a loja já usa, ou converse com o contador. O cliente sem cadastro vai para a conta genérica
"Consumidor final" (não aparece na lista de clientes e não recebe e-mails).

## Exportar em PDF (RF031)

Resumo, Financeiro, Pagamentos e notas e Clientes têm o botão **"Imprimir / salvar PDF"**. Ele usa o
"Salvar como PDF" do próprio navegador, com uma folha de estilo de impressão (`@media print` em
`App.css`) que esconde menus, abas, formulários e botões. Por que assim, e não gerando o PDF no
servidor? Não precisa de biblioteca extra no backend (menos peso e menos superfície de ataque) e o
PDF sai igual à tela. Para planilhas, continuam valendo as exportações em CSV.

## Rotinas automáticas (`manutencao_diaria`)

Além do que já fazia (expirar pedidos não pagos, lembrete de carrinho, limpezas), cria as
notificações de **contas vencendo em 3 dias** e de **compras sem resposta há 24 h**, sem repetir o
mesmo aviso no mesmo dia, e apaga notificações lidas há mais de 90 dias.

## Requisitos ainda não implementados

Ficaram para próximas versões, em ordem sugerida de valor:

- **Campanhas dentro do estoque** (RF048), cupom exclusivo vinculado à campanha e **desempenho de cupons** (RF073.3).
- **Anexos nos chamados** (RF080.5), modelos para os demais e-mails (boas-vindas, alertas).
- **Mais gráficos de BI** e visualizações do site (RF040.1–RF040.3), **busca global e filtros reutilizáveis** (RF028), **status
  personalizados** (RF029), **painel personalizável** (RF049, RF065).
- **Visualizações do site** (RF040.1–RF040.3), que dependem do Google Analytics.

## Suporte: a única tabela que cruza lojas

Todo o ERP fica em `TENANT_APPS` (um schema por loja). O suporte é a exceção, e é um bom exemplo
de quando um app deve ir para `SHARED_APPS`:

- a **Bribatti Tech** precisa ver os chamados de **todas** as lojas num lugar só (admin da plataforma);
- por isso `apps.shared.support` fica **só no schema público** e o `Chamado` tem FK para `Tenant`;
- do lado da loja, a API **sempre** filtra por `request.tenant`: o id de um chamado de outra loja
  responde 404 (há teste para isso em `api/v1/support/tests.py`);
- como os usuários são por loja (os IDs se repetem entre schemas), o chamado guarda nome e e-mail de
  quem escreveu, e não uma FK para o usuário;
- quando a plataforma responde no admin, `avisar_loja_da_resposta` usa `schema_context` para criar a
  notificação **dentro do schema da loja**.
