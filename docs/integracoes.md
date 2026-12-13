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
1. Crie uma aplicação em **Mercado Pago Developers → Suas integrações**
   (tipo: pagamentos online, checkout transparente).
2. Em **Credenciais de teste**, copie a *Public key* e o *Access token* (começam com `TEST-`).
3. Para testar o cartão, use os **cartões de teste** da documentação do Mercado Pago. O nome
   do titular define o resultado: `APRO` aprova; `OTHE` recusa.
4. **Webhooks** (opcional em desenvolvimento): configure a URL
   `https://<domínio da loja>/api/v1/payments/webhooks/mercadopago/` e copie a
   **assinatura secreta** para o campo "Assinatura secreta (webhooks)". Em `localhost` o
   Mercado Pago não consegue chamar o seu computador; por isso a tela do Pix também
   consulta o status sozinha a cada 5 segundos.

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

Esta integração foi escrita e testada com as APIs **simuladas** (68 testes automáticos e um
teste completo no navegador com o simulador). O ambiente onde ela foi desenvolvida não tinha
acesso às APIs nem à documentação oficial, então **os nomes de campos não puderam ser
conferidos com a documentação atual**. Antes de ir para produção, faça uma compra de teste em
cada sandbox e confira:

- **Focus NFe:** se a nota é autorizada em homologação. Se a SEFAZ rejeitar por algum campo,
  o motivo aparece no painel (passe o mouse sobre o status). Todos os campos estão em um só
  lugar, a função `montar_nota()` em `apps/modules/nfe/services.py`. Fique atento ao
  indicador de intermediador (vendas pela internet), que talvez precise ser enviado.
- **Melhor Envio:** se a etiqueta é gerada; os campos estão em `gerar_etiqueta()`, em
  `apps/modules/shipping/services.py`.
- **Mercado Pago:** se o webhook é aceito com a assinatura secreta; a validação está em
  `assinatura_webhook_valida()`, em `apps/integrations/mercadopago/client.py`.

## Limitações conhecidas (próximos passos)

- As chamadas às APIs são feitas durante a requisição (sem fila). Com volume maior, mova a
  emissão de NF-e e a geração de etiquetas para tarefas em segundo plano (ex.: Celery).
- O frete é enviado como um único volume.
- Estorno (reembolso) de pagamentos ainda é feito pelo painel do Mercado Pago.
- Boleto e parcelamento com juros não foram implementados.
