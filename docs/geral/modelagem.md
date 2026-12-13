# Modelagem de Dados


De acordo com a documentação oficial do [django-tenants](https://django-tenants.readthedocs.io/en/latest/). Ele permite armazenar múltiplos clientes ao mesmo tempo e no mesmo projeto. Utilizando o mesmo banco de dados, mas compartilhando esquemas diferentes (schema do PostgreSQL), além de também compartilharem os mesmos modelos de dados.  

> Possuem a mesma base de modelos, mas cada tenant terá seus próprios dados, sem o compartilhamento dos mesmos. 

Todos os tenants terão as mesmas tabelas no banco de dados, mas os dados dentro dessas tabelas será individual. Com isso, facilita tanto o desenvolvimento quanto a utilização do sistema, já que evita cópias de modelos desnecessárias e perda de tempo. 

Os esquenas são a representação lógica da estrutura que define como os dados são organizados. São divididos em dois tipos de esquemas, podemos chamar de global e isolado. 

O schema global, permite que qualquer usuário conectado àquele banco de dados tenha permissão para ler ou criar tabelas nele por padrão. 
Ou seja, ele é o banco que possui permissões de acesso padrão. Onde guarda os dados de controle do sistema, como: cadastro das empresas (nome fantasia, CNPJ, plano, etc), usuários globais, entre outros. 

> Esse esquema serve para que o sistema possa identificar qual é o tenant por trás de tal dado. 

O schema isolado, é onde armazena a estrutura especifica de cada empresa. Todos os tenants ganham um schemas isolado com os modelos/tabelas do banco de dados compartilhados. 

----------------------------------------
