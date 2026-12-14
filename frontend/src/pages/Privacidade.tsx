import { nomeDaLoja, useLoja } from '../contexts/LojaContext';

// Política de Privacidade (LGPD - Lei 13.709/2018).
// IMPORTANTE: é um texto-base, escrito a partir do que a plataforma realmente faz.
// Revise com um advogado antes do lançamento e, ao mudar o texto, atualize TERMOS_VERSAO no backend.
export const VERSAO_PRIVACIDADE = '2026-12';

export default function Privacidade() {
  const loja = useLoja();
  const nome = nomeDaLoja(loja);
  const contato = loja?.email ?? 'o e-mail de contato da loja';

  return (
    <article className="texto-legal">
      <h1>Política de Privacidade</h1>
      <p>
        <small>Versão {VERSAO_PRIVACIDADE}</small>
      </p>
      <p>
        Esta política explica como a <strong>{nome}</strong>
        {loja?.corporate_name && loja.corporate_name !== nome && ` (${loja.corporate_name})`}
        {loja?.cnpj && `, CNPJ ${loja.cnpj},`} trata os seus dados pessoais, de acordo com a Lei Geral de Proteção
        de Dados (Lei 13.709/2018 - LGPD).
      </p>

      <h2>1. Quem é responsável pelos seus dados</h2>
      <p>
        A {nome} é a <strong>controladora</strong> dos seus dados: é ela quem decide como eles são usados. A loja
        funciona em uma plataforma de comércio eletrônico contratada, que atua como <strong>operadora</strong>,
        tratando os dados apenas para manter o site funcionando, conforme as instruções da loja. Os dados de cada loja
        ficam separados dos dados das demais lojas da plataforma.
      </p>

      <h2>2. Quais dados coletamos e para quê</h2>
      <ul>
        <li>
          <strong>Cadastro</strong> (nome, sobrenome, CPF, e-mail, telefone, senha): para criar e proteger a sua conta
          e identificar você nas compras. Base legal: execução de contrato (art. 7º, V). A senha é guardada de forma
          criptografada (hash) e ninguém da loja consegue vê-la.
        </li>
        <li>
          <strong>Endereço de entrega</strong>: para calcular o frete e entregar o pedido. Base legal: execução de
          contrato.
        </li>
        <li>
          <strong>Pedidos e notas fiscais</strong>: para processar a compra e cumprir a legislação fiscal. Base legal:
          execução de contrato e cumprimento de obrigação legal (art. 7º, II).
        </li>
        <li>
          <strong>Registros de acesso e segurança</strong> (IP, data e hora, navegador, tentativas de login): para
          proteger a sua conta contra fraudes e cumprir o Marco Civil da Internet. Base legal: obrigação legal e
          legítimo interesse (art. 7º, IX).
        </li>
        <li>
          <strong>Ofertas por e-mail</strong>: somente se você autorizar, e você pode cancelar a qualquer momento em
          &quot;Minha conta&quot;. Base legal: consentimento (art. 7º, I).
        </li>
      </ul>
      <p>
        <strong>Dados do cartão de crédito não passam pelos nossos servidores:</strong> eles são digitados em um
        formulário seguro do Mercado Pago, que devolve apenas um código (token) para concluir o pagamento.
      </p>

      <h2>3. Com quem compartilhamos</h2>
      <p>Somente com quem é necessário para concluir a sua compra:</p>
      <ul>
        <li>Mercado Pago: processamento do pagamento;</li>
        <li>Transportadoras e Melhor Envio: cálculo do frete e entrega;</li>
        <li>Focus NFe e Secretaria da Fazenda: emissão da nota fiscal;</li>
        <li>Provedores de hospedagem e de envio de e-mails, que podem estar fora do Brasil (art. 33 da LGPD);</li>
        <li>Autoridades públicas, quando houver ordem judicial ou obrigação legal.</li>
      </ul>
      <p>Não vendemos nem alugamos os seus dados.</p>

      <h2>4. Por quanto tempo guardamos</h2>
      <ul>
        <li>Dados da conta: enquanto ela estiver ativa;</li>
        <li>Pedidos e notas fiscais: pelo prazo exigido pela legislação fiscal (em geral, 5 anos);</li>
        <li>Registros de acesso: no mínimo 6 meses (Marco Civil da Internet, art. 15).</li>
      </ul>

      <h2>5. Seus direitos</h2>
      <p>Você pode, a qualquer momento, em &quot;Minha conta&quot;:</p>
      <ul>
        <li>ver e corrigir os seus dados;</li>
        <li>baixar uma cópia de todos os seus dados (portabilidade);</li>
        <li>dar ou retirar o consentimento para ofertas;</li>
        <li>
          excluir a sua conta. Os dados que identificam você são apagados; apenas os registros que a lei nos obriga a
          manter (como pedidos e notas fiscais) são guardados pelo prazo legal.
        </li>
      </ul>
      <p>
        Para outros pedidos (confirmação de tratamento, informações sobre compartilhamento, revisão de decisões
        automatizadas), ou para falar com o encarregado de dados, escreva para <strong>{contato}</strong>. Você também
        pode reclamar à Autoridade Nacional de Proteção de Dados (ANPD).
      </p>

      <h2>6. Segurança</h2>
      <p>
        Usamos conexão criptografada (HTTPS), senhas com hash, bloqueio após tentativas de login, sessões que expiram,
        credenciais de integração criptografadas e registros de auditoria. Se ocorrer um incidente de segurança que
        possa trazer risco a você, avisaremos você e a ANPD.
      </p>

      <h2>7. Cookies e armazenamento local</h2>
      <p>
        Usamos apenas o armazenamento do navegador necessário para manter você conectado e guardar o carrinho. Não
        usamos cookies de publicidade.
      </p>

      <h2>8. Alterações</h2>
      <p>
        Se esta política mudar, a nova versão será publicada nesta página. Mudanças importantes serão avisadas por
        e-mail ou no próprio site.
      </p>
    </article>
  );
}
