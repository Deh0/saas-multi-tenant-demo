import { useEffect, useState } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';

import { FormAvaliacao } from '../components/Avaliacoes';
import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { formatarPreco, ordersApi, STATUS_PEDIDO } from '../services/api';
import { Order } from '../types';

export default function MeusPedidos() {
  const { user, carregando } = useAuth();
  const location = useLocation();
  const pedidoCriado = (location.state as { pedidoCriado?: number } | null)?.pedidoCriado;
  const [pedidos, setPedidos] = useState<Order[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  // Item (pedido + produto) com o formulário de avaliação aberto
  const [avaliando, setAvaliando] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    ordersApi
      .list()
      .then((dados) => setPedidos(dados.results))
      .catch((e) => setErro(e.message));
  }, [user]);

  if (carregando) return <p>Carregando...</p>;
  if (!user) return <Navigate to="/login" state={{ voltarPara: '/pedidos' }} />;

  const cancelar = async (pedido: Order) => {
    setErro(null);
    try {
      const atualizado = await ordersApi.cancel(pedido.id);
      setPedidos((lista) => lista.map((p) => (p.id === atualizado.id ? atualizado : p)));
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section>
      <h1>Meus pedidos</h1>
      {pedidoCriado && <Mensagem tipo="sucesso" texto={`Pedido #${pedidoCriado} criado! Aguardando pagamento.`} />}
      <Mensagem texto={erro} />
      {pedidos.length === 0 ? (
        <p>Você ainda não fez nenhum pedido.</p>
      ) : (
        pedidos.map((pedido) => (
          <article key={pedido.id} className="pedido">
            <header>
              <strong>Pedido #{pedido.id}</strong>
              <span className={`status ${pedido.status}`}>{STATUS_PEDIDO[pedido.status]}</span>
              <span>{new Date(pedido.created_at).toLocaleString('pt-BR')}</span>
            </header>
            <ul>
              {pedido.items.map((item) => (
                <li key={item.id}>
                  {item.quantity}x {item.product_name_snapshot}
                  {item.variant_snapshot ? ` (${item.variant_snapshot})` : ''} — {formatarPreco(item.subtotal)}
                  {['shipped', 'delivered'].includes(pedido.status) && avaliando !== `${pedido.id}-${item.id}` && (
                    <>
                      {' '}
                      <button type="button" className="link" onClick={() => setAvaliando(`${pedido.id}-${item.id}`)}>
                        Avaliar
                      </button>
                    </>
                  )}
                  {avaliando === `${pedido.id}-${item.id}` && (
                    <FormAvaliacao produtoId={item.product} aoTerminar={() => setAvaliando(null)} />
                  )}
                </li>
              ))}
            </ul>
            {pedido.shipping && (
              <p className="observacao-esquerda">
                Entrega: {pedido.shipping.shipping_method}
                {pedido.shipping.tracking_number && <> — rastreio: <strong>{pedido.shipping.tracking_number}</strong></>}
              </p>
            )}
            <footer>
              <span>
                {Number(pedido.discount_value) > 0 && (
                  <>
                    Desconto{pedido.coupon_code && ` (${pedido.coupon_code})`}: − {formatarPreco(pedido.discount_value)}
                    {' · '}
                  </>
                )}
                Total: <strong>{formatarPreco(pedido.total_price)}</strong>
              </span>
              <span className="acoes">
                {pedido.invoice?.status === 'autorizado' && pedido.invoice.danfe_url && (
                  <a href={pedido.invoice.danfe_url} target="_blank" rel="noreferrer">
                    Nota fiscal (PDF)
                  </a>
                )}
                {pedido.status === 'awaiting_payment' && (
                  <>
                    <Link to={`/pedidos/${pedido.id}/pagamento`} className="botao">
                      Pagar
                    </Link>
                    <button type="button" className="secundario" onClick={() => cancelar(pedido)}>
                      Cancelar pedido
                    </button>
                  </>
                )}
              </span>
            </footer>
          </article>
        ))
      )}
    </section>
  );
}
