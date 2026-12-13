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
