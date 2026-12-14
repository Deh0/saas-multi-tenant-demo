import { FormEvent, useCallback, useEffect, useState } from 'react';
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
  // Pedido com o formulário de troca/devolução aberto (RF052)
  const [devolvendo, setDevolvendo] = useState<number | null>(null);

  const recarregar = useCallback(() => {
    ordersApi
      .list()
      .then((dados) => setPedidos(dados.results))
      .catch((e) => setErro(e.message));
  }, []);

  useEffect(() => {
    if (user) recarregar();
  }, [user, recarregar]);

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
            {(pedido.returns ?? []).map((d) => (
              <p key={d.id} className="observacao-esquerda">
                {d.kind}: <strong>{d.status_display}</strong>
                {d.response && <> — "{d.response}"</>}
              </p>
            ))}
            {pedido.status === 'delivered' && !(pedido.returns ?? []).some((d) => ['pending', 'accepted'].includes(d.status)) && (
              devolvendo === pedido.id ? (
                <FormDevolucao
                  pedidoId={pedido.id}
                  aoTerminar={() => {
                    setDevolvendo(null);
                    recarregar();
                  }}
                />
              ) : (
                <button type="button" className="link" onClick={() => setDevolvendo(pedido.id)}>
                  Solicitar troca ou devolução
                </button>
              )
            )}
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

function FormDevolucao({ pedidoId, aoTerminar }: { pedidoId: number; aoTerminar: () => void }) {
  const [tipo, setTipo] = useState('regret');
  const [motivo, setMotivo] = useState('');
  const [erro, setErro] = useState<string | null>(null);

  const enviar = async (e: FormEvent) => {
    e.preventDefault();
    setErro(null);
    try {
      await ordersApi.pedirDevolucao(pedidoId, tipo, motivo);
      aoTerminar();
    } catch (err) {
      setErro((err as Error).message);
    }
  };

  return (
    <form className="form-avaliacao" onSubmit={enviar}>
      <label>
        O que você precisa?
        <select value={tipo} onChange={(e) => setTipo(e.target.value)}>
          <option value="regret">Desisti da compra (até 7 dias após receber)</option>
          <option value="defect">O produto veio com defeito</option>
          <option value="exchange">Quero trocar</option>
        </select>
      </label>
      <label>
        Conte o que aconteceu {tipo === 'regret' && '(opcional)'}
        <textarea rows={3} maxLength={2000} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
      </label>
      <Mensagem texto={erro} />
      <div className="acoes">
        <button type="submit">Enviar solicitação</button>
        <button type="button" className="link" onClick={aoTerminar}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
