# Avaliações de produtos

## Regras (`apps/modules/reviews`)

- **Só quem comprou avalia:** é preciso ter um pedido **enviado ou entregue** com o produto. Isso evita
  avaliações falsas (inclusive da concorrência).
- **Uma avaliação por cliente e produto.** O cliente pode editar; a edição volta para a moderação.
- **Moderação antes de publicar.** A equipe publica ou recusa na aba **Avaliações** do painel e pode
  escrever uma resposta pública.
- **Recuse só** conteúdo ofensivo, dados pessoais ou spam. Esconder apenas as críticas é publicidade
  enganosa (CDC art. 37). Uma crítica bem respondida passa mais confiança que só notas 5.
- **Privacidade:** o nome aparece abreviado ("Maria S."). As avaliações entram na exportação de dados do
  cliente e são **apagadas** quando ele exclui a conta.
- A vitrine mostra a média e a quantidade de avaliações publicadas (calculadas por subconsulta, sem
  duplicar linhas por variação do produto).

## API

| Método e rota | Quem | O quê |
|---|---|---|
| `GET /api/v1/reviews/?product=<id>` | público | publicadas + média |
| `POST /api/v1/reviews/` `{product, rating, title, comment}` | cliente que recebeu | criar/editar (20 por hora por IP) |
| `GET /api/v1/reviews/mine/` | cliente | minhas avaliações |
| `GET /api/v1/reviews/moderation/?status=pending` | equipe | fila de moderação |
| `POST /api/v1/reviews/<id>/moderate/` `{status, store_reply}` | equipe | publicar/recusar e responder |
