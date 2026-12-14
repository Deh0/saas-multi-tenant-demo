import { Link } from 'react-router-dom';

import { nomeDaLoja, useLoja } from '../contexts/LojaContext';

// Termos de Uso da loja. Texto-base: revise com um advogado antes do lançamento e,
// ao mudar o texto, atualize TERMOS_VERSAO no backend.
export const VERSAO_TERMOS = '2026-12';

export default function Termos() {
  const loja = useLoja();
  const nome = nomeDaLoja(loja);
  const contato = loja?.email ?? 'o e-mail de contato da loja';

  return (
    <article className="texto-legal">
      <h1>Termos de Uso</h1>
      <p>
        <small>Versão {VERSAO_TERMOS}</small>
      </p>
      <p>
        Estes termos regulam o uso do site da <strong>{nome}</strong>
        {loja?.corporate_name && loja.corporate_name !== nome && ` (${loja.corporate_name}`}
        {loja?.cnpj && `, CNPJ ${loja.cnpj}`}
        {loja?.corporate_name && loja.corporate_name !== nome && ')'}. Ao criar uma conta ou fazer um pedido, você
        concorda com eles. Esta relação é protegida pelo Código de Defesa do Consumidor (Lei 8.078/1990).
      </p>

      <h2>1. Conta</h2>
      <p>
        Para comprar é preciso ter uma conta com dados verdadeiros. Você é responsável por manter a sua senha em
        sigilo. Se suspeitar de uso indevido, troque a senha em &quot;Minha conta&quot; ou use &quot;Esqueci minha
        senha&quot;.
      </p>

      <h2>2. Preços, estoque e pagamento</h2>
      <p>
        Preços e disponibilidade podem mudar sem aviso, mas o valor confirmado no fechamento do pedido é o que vale. O
        estoque é reservado quando o pedido é criado e liberado se o pagamento não for concluído. O pagamento é
        processado pelo Mercado Pago, e o pedido só segue para separação após a confirmação do pagamento.
      </p>

      <h2>3. Entrega</h2>
      <p>
        O prazo e o valor do frete são informados antes do pagamento. O prazo começa a contar a partir da confirmação
        do pagamento. Você recebe o código de rastreio por e-mail e pode acompanhá-lo em &quot;Meus pedidos&quot;.
      </p>

      <h2>4. Direito de arrependimento, trocas e devoluções</h2>
      <p>
        Você pode desistir da compra em até <strong>7 dias</strong> a contar do recebimento do produto, sem precisar
        justificar (art. 49 do CDC), com devolução integral do valor pago, inclusive o frete. Produtos com defeito
        seguem as garantias legais (art. 26 do CDC). Para solicitar, escreva para <strong>{contato}</strong> informando
        o número do pedido.
      </p>

      <h2>5. Nota fiscal</h2>
      <p>A nota fiscal é emitida em nome e com o CPF do titular da conta que fez o pedido.</p>

      <h2>6. Privacidade</h2>
      <p>
        O tratamento dos seus dados pessoais está descrito na <Link to="/privacidade">Política de Privacidade</Link>.
      </p>

      <h2>7. Atendimento</h2>
      <p>
        Dúvidas, reclamações ou cancelamentos: <strong>{contato}</strong>
        {loja?.phone_number && ` ou ${loja.phone_number}`}.
      </p>
    </article>
  );
}
