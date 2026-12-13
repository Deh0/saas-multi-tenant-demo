import { useCallback, useEffect, useState } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { formatarPreco, paymentsApi } from '../services/api';
import { CheckoutConfig, Order, Payment } from '../types';

// SDK do Mercado Pago (MercadoPago.js v2), carregado direto do Mercado Pago.
// É ele que mostra o formulário do cartão e transforma os dados em um TOKEN:
// o número do cartão nunca passa pelo nosso servidor.
const SDK_URL = 'https://sdk.mercadopago.com/js/v2';

declare global {
  interface Window {
    MercadoPago?: new (publicKey: string, options?: { locale: string }) => {
      bricks: () => { create: (tipo: string, container: string, opcoes: unknown) => Promise<{ unmount: () => void }> };
    };
  }
}

function carregarSdk(): Promise<void> {
  if (window.MercadoPago) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = SDK_URL;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error('Não foi possível carregar o formulário de pagamento.'));
    document.body.appendChild(script);
  });
}

export default function Pagamento() {
  const { id } = useParams();
  const orderId = Number(id);
  const { user, carregando } = useAuth();
  const [config, setConfig] = useState<CheckoutConfig | null>(null);
  const [pedido, setPedido] = useState<Order | null>(null);
  const [metodo, setMetodo] = useState<'cartao' | 'pix'>('cartao');
  const [pix, setPix] = useState<Payment | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [copiado, setCopiado] = useState(false);

  const atualizar = useCallback(() => paymentsApi.status(orderId).then(setPedido), [orderId]);

  useEffect(() => {
    if (!user) return;
    Promise.all([paymentsApi.config().then(setConfig), atualizar()]).catch((e) => setErro(e.message));
  }, [user, atualizar]);

  const aguardando = pedido?.status === 'awaiting_payment';

  // Pix: enquanto o QR Code estiver na tela, pergunta a cada 5 segundos se o pagamento caiu
  useEffect(() => {
    if (!pix || !aguardando) return;
    const timer = setInterval(() => atualizar().catch(() => undefined), 5000);
    return () => clearInterval(timer);
  }, [pix, aguardando, atualizar]);

  if (carregando) return <p>Carregando...</p>;
  if (!user) return <Navigate to="/login" state={{ voltarPara: `/pedidos/${orderId}/pagamento` }} />;
  if (!pedido || !config) return erro ? <Mensagem texto={erro} /> : <p>Carregando...</p>;

  if (pedido.status === 'payment_confirmed') {
    return (
      <section className="formulario">
        <h1>Pagamento confirmado! 🎉</h1>
        <p>
          O pedido #{pedido.id} foi pago. Você receberá a nota fiscal e o código de rastreio assim que a loja enviar.
        </p>
        <Link to="/pedidos">Ver meus pedidos</Link>
      </section>
    );
  }
  if (pedido.status === 'canceled') {
    return <Mensagem texto="Este pedido foi cancelado." />;
  }
  if (!config.enabled) {
    return (
      <section>
        <h1>Pagamento</h1>
        <p>Esta loja ainda não habilitou o pagamento online. Ela entrará em contato para combinar o pagamento.</p>
        <Link to="/pedidos">Ver meus pedidos</Link>
      </section>
    );
  }

  const gerarPix = async () => {
    setErro(null);
    try {
      setPix(await paymentsApi.pix(orderId));
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const copiar = async () => {
    await navigator.clipboard.writeText(pix?.pix_qr_code ?? '');
    setCopiado(true);
  };

  return (
    <section>
      <h1>Pagamento do pedido #{pedido.id}</h1>
      <div className="caixa resumo-pedido">
        <span>Produtos: {formatarPreco(pedido.subtotal_price)}</span>
        {Number(pedido.freight_value) > 0 && <span>Frete: {formatarPreco(pedido.freight_value)}</span>}
        <strong>Total: {formatarPreco(pedido.total_price)}</strong>
      </div>

      <div className="abas" role="tablist">
        <button type="button" role="tab" aria-selected={metodo === 'cartao'} className={metodo === 'cartao' ? 'ativa' : ''} onClick={() => setMetodo('cartao')}>
          Cartão de crédito
        </button>
        <button type="button" role="tab" aria-selected={metodo === 'pix'} className={metodo === 'pix' ? 'ativa' : ''} onClick={() => setMetodo('pix')}>
          Pix
        </button>
      </div>

      <Mensagem texto={erro} />

      {metodo === 'cartao' && (
        <FormularioCartao
          publicKey={config.public_key ?? ''}
          pedido={pedido}
          email={user.email}
          onAprovado={setPedido}
          onErro={setErro}
        />
      )}

      {metodo === 'pix' &&
        (pix ? (
          <div className="caixa pix">
            <p>Abra o app do seu banco e pague com o QR Code ou com o código "copia e cola":</p>
            {pix.pix_qr_code_base64 && (
              <img src={`data:image/png;base64,${pix.pix_qr_code_base64}`} alt="QR Code do Pix" width={220} height={220} />
            )}
            <textarea readOnly value={pix.pix_qr_code ?? ''} rows={3} aria-label="Código Pix copia e cola" />
            <button type="button" onClick={copiar}>
              {copiado ? 'Código copiado!' : 'Copiar código Pix'}
            </button>
            <p className="observacao">Aguardando o pagamento... esta tela atualiza sozinha quando o Pix for confirmado.</p>
          </div>
        ) : (
          <div className="caixa">
            <p>O QR Code vale por 30 minutos e a confirmação é imediata.</p>
            <button type="button" onClick={gerarPix}>
              Gerar QR Code Pix
            </button>
          </div>
        ))}
    </section>
  );
}

interface FormularioCartaoProps {
  publicKey: string;
  pedido: Order;
  email: string;
  onAprovado: (pedido: Order) => void;
  onErro: (mensagem: string | null) => void;
}

// Monta o Card Payment Brick: o formulário oficial do Mercado Pago, dentro da NOSSA página.
function FormularioCartao({ publicKey, pedido, email, onAprovado, onErro }: FormularioCartaoProps) {
  useEffect(() => {
    // "cancelado" cobre o caso de a tela ser desmontada enquanto o SDK ainda carrega
    let controle: { unmount: () => void } | undefined;
    let cancelado = false;

    carregarSdk()
      .then(() => {
        if (cancelado || !window.MercadoPago) return;
        const mp = new window.MercadoPago(publicKey, { locale: 'pt-BR' });
        return mp.bricks().create('cardPayment', 'formulario-cartao', {
          initialization: { amount: Number(pedido.total_price), payer: { email } },
          customization: { paymentMethods: { maxInstallments: 12 } },
          callbacks: {
            onReady: () => undefined,
            // Recebe o TOKEN do cartão (não o número) e envia para o nosso backend cobrar
            onSubmit: async (dadosCartao: unknown) => {
              onErro(null);
              try {
                const { order } = await paymentsApi.card(pedido.id, dadosCartao);
                onAprovado(order);
              } catch (e) {
                onErro((e as Error).message);
                throw e; // avisa o Brick que não deu certo, para liberar o botão de novo
              }
            },
            onError: () => onErro('Erro no formulário de pagamento. Confira os dados e tente novamente.'),
          },
        });
      })
      .then((c) => {
        if (cancelado) c?.unmount();
        else controle = c ?? undefined;
      })
      .catch((e) => onErro((e as Error).message));

    return () => {
      cancelado = true;
      controle?.unmount();
    };
  }, [publicKey, pedido.id, pedido.total_price, email, onAprovado, onErro]);

  return <div id="formulario-cartao" />;
}
