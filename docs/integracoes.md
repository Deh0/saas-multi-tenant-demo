# Integrações: pagamento, nota fiscal e frete

| Serviço | Para quê | Onde fica no código |
|---|---|---|
| **Mercado Pago** (checkout transparente) | Cartão de crédito e Pix, sem sair da loja | `apps/integrations/mercadopago/`, `apps/modules/payments/services.py` |
| **Focus NFe** | Emissão de NF-e (modelo 55) | `apps/integrations/focus/`, `apps/modules/nfe/services.py` |
| **Melhor Envio** | Cotação de frete e etiquetas (Correios, Jadlog, Loggi...) | `apps/integrations/melhorenvio/`, `apps/modules/shipping/services.py` |

## Decisões importantes

- **Cada loja usa as próprias credenciais.** O dinheiro cai na conta da loja, a nota sai no
  CNPJ dela e as etiquetas são debitadas do saldo dela. Tudo é configurado em
  **Painel da loja → Configurações**.
- **Credenciais criptografadas.** Tokens ficam no banco criptografados (`EncryptedTextField`,
  em `apps/shared/core/fields.py`) e a API nunca os devolve. Em produção, defina
  `FIELD_ENCRYPTION_KEY` (veja `producao.env.exemplo`).
- **O navegador nunca define preços.** O total cobrado no cartão/Pix e o valor do frete
  são sempre recalculados no servidor.
- **O número do cartão nunca passa pelo nosso servidor.** O formulário (Card Payment Brick)
  é do Mercado Pago e entrega só um *token* de uso único.

## Fluxo de compra

```
carrinho → checkout (endereço + cotação do frete) → pedido "aguardando pagamento" (estoque reservado)
        → pagamento (cartão ou Pix) → aprovado: pedido "pago", estoque baixado, NF-e emitida
        → painel: atualizar NF-e (DANFE/XML) → gerar etiqueta → rastreio
```

## Testar sem credenciais (simulador)

Para ver o fluxo inteiro funcionando no seu computador, sem conta em nenhum serviço:

1. Em um terminal, dentro de `backend/`:
   ```bash
   python scripts/simulador_apis.py
   ```
2. No arquivo `backend/.env`, acrescente:
   ```
   MERCADOPAGO_API_URL=http://localhost:9999
   FOCUS_API_URL=http://localhost:9999
   MELHORENVIO_API_URL=http://localhost:9999
   ```
3. Suba o Django e o React normalmente. No painel, em Configurações, preencha qualquer
   valor nos tokens (o simulador aceita tudo).

Com o simulador, use o **Pix**: o formulário de cartão depende do Mercado Pago de verdade.

## Testar com os ambientes de teste oficiais (sandbox)

Remova as três variáveis `*_API_URL` do `.env` e configure, no painel da loja:

### Mercado Pago
O projeto usa a **API de Orders** (`/v1/orders`). Aplicações de Checkout Transparente criadas
recentemente recebem credenciais de teste no formato `APP_USR-...` que **só funcionam nessa
API**: na API antiga (`/v1/payments`) elas respondem 401 "Unauthorized use of live credentials".

1. Crie uma aplicação em **Mercado Pago Developers → Suas integrações**, do tipo
   **Checkout Transparente**.
2. Em **Credenciais de teste**, copie a *Public key* e o *Access token*.
3. Em **Contas de teste**, crie uma conta **Compradora** e, de preferência, use o e-mail dela
   (`test_user_...@testuser.com`) ao comprar na loja.
4. Para testar o cartão, use os **cartões de teste** do Mercado Pago. O nome do titular define
   o resultado: `APRO` aprova; `OTHE` recusa. Use o **Visa 4235 6477 2802 5682** (CVV 123,
   validade futura): o Mastercard de teste da documentação responde 422 na API de Orders.
5. **Webhooks:** na API de Orders, a URL **não** vai em cada pagamento; ela é configurada no
   painel, em **Suas integrações → sua aplicação → Webhooks**, com o evento **Order**:
   `https://<domínio da loja>/api/v1/payments/webhooks/mercadopago/`. Copie a
   **assinatura secreta** para o campo "Assinatura secreta (webhooks)" no painel da loja.
   Em `localhost` o Mercado Pago não consegue chamar o seu computador; por isso a tela do
   Pix também consulta o status sozinha a cada 5 segundos.

### Focus NFe
1. Crie uma conta na Focus NFe e cadastre a empresa (CNPJ, endereço e certificado digital A1).
2. Copie o **token de homologação** e marque "Usar homologação" no painel.
3. Preencha CNPJ, inscrição estadual e **UF do emitente**.
4. Cadastre o **NCM** (8 dígitos) em todos os produtos: sem ele, a nota não é emitida.
5. Notas de homologação **não têm valor fiscal**.

> ⚠️ **Fale com o contador antes de emitir em produção.** Os padrões (CFOP 5102/6102,
> CSOSN 102, CST PIS/COFINS 07) servem para revenda de mercadoria no **Simples Nacional**.
> Outros regimes e produtos exigem outros códigos. Todos são editáveis no painel.

### Melhor Envio
1. Crie uma conta no **sandbox** do Melhor Envio (é separado da conta de produção).
2. Gere um token em **Integrações → Permissões de acesso** (marque as permissões de
   cotação, carrinho, compra, geração, impressão e rastreio de envios).
3. No painel da loja, preencha o token, marque "Usar sandbox" e cadastre o **endereço de
   origem** (de onde os pacotes saem).
4. Cadastre **peso e medidas** nos produtos. Sem eles, usamos 0,3 kg e 11×2×16 cm.
5. Para gerar etiquetas no sandbox, adicione saldo fictício à conta de testes.

## ⚠️ O que ainda precisa ser validado nos sandboxes

**Mercado Pago: validado no sandbox (12/2026).** Cartão aprovado (pedido vira "pago"), cartão
recusado (mensagem amigável e tentativa registrada) e Pix (QR Code e "copia e cola") funcionaram
passando pelo código do projeto. Falta só o webhook, que precisa de um domínio público.

Focus NFe e Melhor Envio foram testados apenas com as APIs **simuladas**; os nomes de campos
ainda não foram conferidos com a documentação atual. Antes de ir para produção, faça uma
compra de teste em cada sandbox e confira:

- **Focus NFe:** se a nota é autorizada em homologação. Se a SEFAZ rejeitar por algum campo,
  o motivo aparece no painel (passe o mouse sobre o status). Todos os campos estão em um só
  lugar, a função `montar_nota()` em `apps/modules/nfe/services.py`. Fique atento ao
  indicador de intermediador (vendas pela internet), que talvez precise ser enviado.
- **Melhor Envio:** se a etiqueta é gerada; os campos estão em `gerar_etiqueta()`, em
  `apps/modules/shipping/services.py`.
- **Mercado Pago:** se o webhook (evento Order) é aceito com a assinatura secreta, depois do
  deploy; a validação está em `assinatura_webhook_valida()`, em
  `apps/integrations/mercadopago/client.py`.

## Limitações conhecidas (próximos passos)

- As chamadas às APIs são feitas durante a requisição (sem fila). Com volume maior, mova a
  emissão de NF-e e a geração de etiquetas para tarefas em segundo plano (ex.: Celery).
- O frete é enviado como um único volume.
- Estorno (reembolso) de pagamentos ainda é feito pelo painel do Mercado Pago.
- Boleto e parcelamento com juros não foram implementados.


## Reembolso (Mercado Pago)

`POST /api/v1/payments/orders/<id>/refund/` `{"return_to_stock": true}` (só a equipe; botão
**Reembolsar e cancelar** na aba Pedidos do painel). Uso típico: direito de arrependimento
(CDC art. 49, 7 dias após o recebimento).

1. Chama `POST /v1/orders/{id}/refund` no Mercado Pago (reembolso **total**, com chave de idempotência).
2. Só se o Mercado Pago aceitar: o pagamento vira `refunded`, o pedido é cancelado, o uso do cupom é
   devolvido e, se escolhido, os produtos voltam ao estoque (entrada com motivo "Devolução").
3. O cliente recebe o e-mail de cancelamento. Se o pedido tinha NF-e autorizada, o painel avisa para
   cancelar a nota (até 24 h) ou emitir uma nota de devolução com o contador.

Pedido confirmado manualmente (pago "por fora") é só cancelado; a loja devolve o valor pelo mesmo meio.

> **Validar no sandbox antes de usar com clientes reais**, como foi feito com os pagamentos:
> pague um pedido de teste com o cartão de teste e clique em "Reembolsar e cancelar".
