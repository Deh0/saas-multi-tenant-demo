import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';
import { cartApi, formatarPreco } from '../services/api';

export default function Carrinho() {
  const { user } = useAuth();
  const { cart, setCart } = useCart();
  const navigate = useNavigate();
  const [erro, setErro] = useState<string | null>(null);

  if (!user) {
    return (
      <section>
        <h1>Carrinho</h1>
        <p>
          <Link to="/login" state={{ voltarPara: '/carrinho' }}>
            Entre na sua conta
          </Link>{' '}
          para ver o carrinho.
        </p>
      </section>
    );
  }

  const executar = async (acao: () => Promise<void>) => {
    setErro(null);
    try {
      await acao();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const finalizar = () => navigate('/checkout');

  const itens = cart?.items ?? [];

  return (
    <section>
      <h1>Carrinho</h1>
      <Mensagem texto={erro} />
      {itens.length === 0 ? (
        <p>
          Seu carrinho está vazio. <Link to="/">Ver produtos</Link>
        </p>
      ) : (
        <>
          <table className="tabela">
            <thead>
              <tr>
                <th>Produto</th>
                <th>Preço</th>
                <th>Quantidade</th>
                <th>Subtotal</th>
                <th aria-label="Ações" />
              </tr>
            </thead>
            <tbody>
              {itens.map((item) => (
                <tr key={item.id}>
                  <td>
                    {item.product_name}
                    {(item.color || item.size) && <small> ({[item.color, item.size].filter(Boolean).join(' / ')})</small>}
                  </td>
                  <td>{formatarPreco(item.unit_price)}</td>
                  <td>
                    <input
                      type="number"
                      min={1}
                      className="quantidade"
                      aria-label={`Quantidade de ${item.product_name}`}
                      value={item.quantity}
                      onChange={(e) =>
                        executar(async () => setCart(await cartApi.update(item.id, Number(e.target.value) || 1)))
                      }
                    />
                  </td>
                  <td>{formatarPreco(item.subtotal)}</td>
                  <td>
                    <button
                      type="button"
                      className="link"
                      onClick={() => executar(async () => setCart(await cartApi.remove(item.id)))}
                    >
                      Remover
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="resumo">
            <span>
              Total: <strong>{formatarPreco(cart?.total ?? 0)}</strong>
            </span>
            <button type="button" onClick={finalizar}>
              Finalizar compra
            </button>
          </div>
        </>
      )}
    </section>
  );
}
