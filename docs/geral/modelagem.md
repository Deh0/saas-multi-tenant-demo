# Modelagem de Dados


De acordo com a documentação oficial do [django-tenants](https://django-tenants.readthedocs.io/en/latest/). Ele permite armazenar múltiplos clientes ao mesmo tempo e no mesmo projeto. Utilizando o mesmo banco de dados, mas compartilhando esquemas diferentes (schema do PostgreSQL), além de também compartilharem os mesmos modelos de dados.  

> Possuem a mesma base de modelos, mas cada tenant terá seus próprios dados, sem o compartilhamento dos mesmos. 

Todos os tenants terão as mesmas tabelas no banco de dados, mas os dados dentro dessas tabelas será individual. Com isso, facilita tanto o desenvolvimento quanto a utilização do sistema, já que evita cópias de modelos desnecessárias e perda de tempo. 

Os esquenas são a representação lógica da estrutura que define como os dados são organizados. São divididos em dois tipos de esquemas, podemos chamar de global e isolado. 

O schema global, permite que qualquer usuário conectado àquele banco de dados tenha permissão para ler ou criar tabelas nele por padrão. 
Ou seja, ele é o banco que possui permissões de acesso padrão. Onde guarda os dados de controle do sistema, como: cadastro das empresas (nome fantasia, CNPJ, plano, etc), usuários globais, entre outros. 

> Esse esquema serve para que o sistema possa identificar qual é o tenant por trás de tal dado. 

O schema isolado, é onde armazena a estrutura especifica de cada empresa. Todos os tenants ganham um schemas isolado com os modelos/tabelas do banco de dados compartilhados. 

### Onde ficam os usuários

Neste projeto cada loja tem os **próprios usuários**. O app `users` aparece nas duas listas do `settings/base.py`:

- em `SHARED_APPS`: a tabela do schema público guarda só os administradores da plataforma (quem cadastra planos e lojas);
- em `TENANT_APPS`: cada schema de loja ganha a própria tabela de usuários, com os clientes e a equipe daquela loja.

Consequências importantes:

- O mesmo e-mail pode ser cadastrado em duas lojas, e são contas diferentes (senhas diferentes).
- Os IDs dos usuários se repetem entre schemas (o usuário 1 da loja A não é o usuário 1 da loja B). Por isso o token JWT guarda o schema em que foi emitido e só é aceito nele (`apps/shared/users/tenant_jwt.py`). Sem essa checagem, um token da loja A autenticaria "o usuário de mesmo ID" na loja B.
- Ser cliente da loja não dá acesso ao painel: só quem tem `UserMaster` ou `Employee` ativo naquele schema é equipe da loja (`apps/shared/core/permissions.py`).

### Produtos, variações e estoque

O estoque é controlado por **variação** (`ProductVariant`, ex.: caneca azul tamanho G), e não pelo produto: cada variação tem exatamente um `Stock`. Produtos sem cor/tamanho usam uma "variação padrão", criada automaticamente junto com o produto. O carrinho e os pedidos também apontam para a variação, que é onde está o preço final (preço do produto + ajuste da variação).

Como cada loja tem as próprias tabelas, os models da loja (produto, estoque, pedido...) **não** têm FK para `Tenant`: o schema já separa os dados. A exceção são as configurações da loja (Mercado Pago, Focus NFe, Melhor Envio), ligadas ao tenant por `OneToOne`.

----------------------------------------

### Segurança e LGPD

Ficam no app `users`, então existem **no schema público e em cada loja** (cada loja guarda os registros dos próprios usuários):

- `User` ganhou campos de proteção: `failed_login_attempts` e `locked_until` (bloqueio por tentativas), `email_verified_at` (confirmação de e-mail) e `totp_secret` (criptografado), `totp_enabled_at` e `totp_last_step` (verificação em duas etapas).
- `AuditLog`: trilha de auditoria **imutável** (o model recusa alteração e exclusão). Guarda ação, usuário, e-mail, IP, navegador e detalhes em JSON. A FK para o usuário é `SET_NULL` e o e-mail é copiado em `user_email`, para o registro continuar legível mesmo que o usuário mude.
- `LGPDConsent`: cada aceite (termos, privacidade, marketing) com data, IP e `version` do documento aceito. Revogar o marketing cria um **novo** registro, em vez de apagar o anterior: o histórico prova o que o titular aceitou e quando.
- Excluir a conta **anonimiza** o `User` (não apaga a linha), porque `Order.user` é `PROTECT`: pedidos e notas fiscais precisam ser guardados pelo prazo legal.

Detalhes em `docs/seguranca-lgpd.md`.

### Cupons e avaliações

Os dois apps (`coupons`, `reviews`) ficam em `TENANT_APPS` e seguem a regra das lojas: **sem FK para `Tenant`**.

- `Coupon`: o `code` é único **dentro da loja** (cada schema tem a própria tabela). `CouponUsage` liga cupom, cliente e pedido (`OneToOne` com `Order`: um cupom por pedido) e guarda o desconto concedido. `Order.coupon` (`SET_NULL`) aponta para o cupom usado; o valor fica congelado em `Order.discount_value`.
- `Review`: nota de 1 a 5, com `UniqueConstraint(user, product)` (uma avaliação por cliente e produto) e `order` como prova da compra. `status` controla a moderação (pendente, publicada, recusada).

Detalhes em `docs/cupons.md` e `docs/avaliacoes.md`.

### ERP

Todos em `TENANT_APPS` (cada loja tem os seus), sem FK para `Tenant`:

- `finance.Lancamento`: entrada ou saída com categoria, valor, vencimento (`due_date`) e data de pagamento (`paid_at`). **Sem `paid_at` é uma conta em aberto**: assim "contas a pagar" e "fluxo de caixa" usam a mesma tabela. Os lançamentos automáticos guardam a origem em `source` ("venda", "estorno", "compra:<id>") e o pedido em `order`; a constraint `lancamento_automatico_unico` impede lançar a mesma venda duas vezes. `CategoriaFinanceira` tem as categorias padrão (`system_key`) e as criadas pela loja. `MetaDeVendas` guarda a meta de cada mês.
- `suppliers.Supplier` e `SupplierProduct` (produtos que cada fornecedor oferece, com custo e "principal").
- `purchases.PurchaseOrder` (uma data por etapa: confirmado, enviado, entregue, finalizado; é com elas que o prazo médio é calculado) e `PurchaseOrderItem` (aponta para a **variação**, onde fica o estoque, e guarda a quantidade pedida e a recebida).
- `crm.ConfiguracaoClientes`: regra de cliente recorrente da loja (registro único).
- `production.OrdemDeProducao` (peça = variação, prazo, responsável, quantidade produzida e quem concluiu), `EtapaDeProducao` (sequência, responsável e prazo por etapa), `MaterialDaOrdem` (matéria-prima por unidade) e `TempoDeProducao` (dias por produto). "Atrasado" e "Em etapa X" são calculados, não gravados.
- `orders.Order` ganhou `channel` (online/balcão) e `sold_by` (quem vendeu no balcão); `orders.SolicitacaoDevolucao` guarda os pedidos de troca e devolução dos clientes.
- `campaigns.Campanha`: período, tipo e valor do desconto, produtos e coleções (M2M). O preço com desconto é calculado em `ProductVariant.final_price` (o preço sem campanha fica em `base_price`); `OrderItem.campaign` registra qual campanha deu o preço, para medir o desempenho.
- `notifications.Notificacao`: uma linha por pessoa da equipe, com `read_at` (lida ou não).
- Em `users`: `Employee.permissions_override` (permissões individuais que substituem as do cargo) e `User.must_change_password` (senha provisória). `Role.permissions` guarda a lista de módulos do ERP do cargo.

Detalhes em `docs/erp.md`.
