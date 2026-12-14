# Cupons de desconto

## Tipos

| Tipo | Efeito no pedido | Na NF-e |
|---|---|---|
| Porcentagem | `discount_value` = % do subtotal dos produtos (com teto opcional em R$) | desconto rateado entre os itens |
| Valor fixo | `discount_value` = valor do cupom, limitado ao subtotal | desconto rateado entre os itens |
| Frete grátis | `freight_value` = 0 para o cliente; `Shipping.price` guarda o custo real da etiqueta | nota sem frete |

Por que o frete grátis zera o frete em vez de virar "desconto"? Porque quem paga o envio é a loja:
para o cliente e para o fisco, a venda simplesmente não teve frete cobrado.

## Regras (`apps/modules/coupons/services.py`)

- O navegador envia só o **código**. Desconto, frete e total são calculados no servidor.
- Código sem diferença entre maiúsculas e minúsculas, único **dentro da loja** (cada loja tem a sua tabela).
- Validade (início e fim), ativo/inativo, compra mínima, limite total de usos e limite por cliente.
- Cupom inexistente e cupom desativado recebem a mesma mensagem ("Cupom inválido."), para não revelar
  cupons internos. A prévia (`POST /api/v1/orders/cart/coupon/`) tem limite de 30 consultas por hora
  por IP, contra robôs chutando códigos.
- No checkout o cupom é travado (`select_for_update`) até o fim da transação: dois clientes usando o
  último uso ao mesmo tempo não passam do limite.
- Pedido cancelado (inclusive por expiração) devolve o uso do cupom.
- Cupom já usado não pode ser excluído (os pedidos guardam a referência): desative-o.
- O total do pedido nunca fica abaixo de R$ 1,00 (`TOTAL_MINIMO`): o Mercado Pago não cobra R$ 0,00.

## API

| Método e rota | Quem | O quê |
|---|---|---|
| `GET/POST /api/v1/coupons/` | equipe | listar e criar |
| `PATCH/DELETE /api/v1/coupons/<id>/` | equipe | editar, ativar/desativar, excluir (se nunca usado) |
| `POST /api/v1/orders/cart/coupon/` `{code}` | cliente | prévia do desconto no carrinho atual |
| `POST /api/v1/orders/cart/checkout/` `{..., coupon}` | cliente | aplica o cupom no pedido |

No painel: aba **Cupons**. No checkout: caixa **Cupom de desconto**.
