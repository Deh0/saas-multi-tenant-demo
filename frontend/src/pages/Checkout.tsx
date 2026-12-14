import { FormEvent, useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';
import { buscarCep, cartApi, formatarPreco, paymentsApi } from '../services/api';
import { Address, CheckoutConfig, CouponPreview, ShippingOption } from '../types';

const ENDERECO_VAZIO: Address = { cep: '', street: '', number: '', complement: '', district: '', city: '', state: '' };

// Etapa 1 do checkout: endereço de entrega e frete. Ao confirmar, o pedido é criado
// (estoque reservado) e o cliente segue para a tela de pagamento.
export default function Checkout() {
  const { user, carregando } = useAuth();
  const { cart, recarregar } = useCart();
  const [config, setConfig] = useState<CheckoutConfig | null>(null);
  const [endereco, setEndereco] = useState<Address>(ENDERECO_VAZIO);
  const [opcoes, setOpcoes] = useState<ShippingOption[]>([]);
  const [escolhida, setEscolhida] = useState<number | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  // Cupom: o servidor confere e calcula o desconto; aqui é só a prévia para o cliente
  const [codigoCupom, setCodigoCupom] = useState('');
  const [cupom, setCupom] = useState<CouponPreview | null>(null);
  const [erroCupom, setErroCupom] = useState<string | null>(null);
  // Depois de criar o pedido, o carrinho fica vazio. Guardamos o ID para ir ao pagamento
  // em vez de cair na regra "carrinho vazio -> volta para o carrinho".
  const [pedidoCriado, setPedidoCriado] = useState<number | null>(null);

  useEffect(() => {
    paymentsApi
      .config()
      .then(setConfig)
      .catch((e) => setErro(e.message));
  }, []);

  if (carregando) return <p>Carregando...</p>;
  if (!user) return <Navigate to="/login" state={{ voltarPara: '/checkout' }} />;
  if (pedidoCriado) return <Navigate to={`/pedidos/${pedidoCriado}/pagamento`} />;
  if (cart && cart.items.length === 0) return <Navigate to="/carrinho" />;

  const campo = (nome: keyof Address) => ({
    value: endereco[nome] ?? '',
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setEndereco({ ...endereco, [nome]: e.target.value }),
  });

  // Ao sair do campo CEP: preenche o endereço e já calcula o frete
  const aoSairDoCep = async () => {
    const encontrado = await buscarCep(endereco.cep);
    if (encontrado) setEndereco((atual) => ({ ...atual, ...encontrado }));
    if (config?.shipping_enabled) await calcularFrete();
  };

  const calcularFrete = async () => {
    setErro(null);
    setOpcoes([]);
    setEscolhida(null);
    try {
      const lista = await cartApi.quote(endereco.cep);
      setOpcoes(lista);
      setEscolhida(lista[0]?.id ?? null);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const opcao = opcoes.find((o) => o.id === escolhida);
  const subtotal = Number(cart?.total ?? 0);
  const desconto = Number(cupom?.discount ?? 0);
  const frete = cupom?.free_shipping ? 0 : Number(opcao?.price ?? 0);
  const total = subtotal + frete - desconto;

  const aplicarCupom = async () => {
    setErroCupom(null);
    try {
      setCupom(await cartApi.previewCoupon(codigoCupom));
    } catch (e) {
      setCupom(null);
      setErroCupom((e as Error).message);
    }
  };

  const continuar = async (evento: FormEvent) => {
    evento.preventDefault();
    if (config?.shipping_enabled && !escolhida) {
      setErro('Calcule e escolha uma opção de frete.');
      return;
    }
    setErro(null);
    setOcupado(true);
    try {
      const pedido = await cartApi.checkout({
        address: endereco,
        shipping_service: escolhida ?? undefined,
        coupon: cupom?.code,
      });
      setPedidoCriado(pedido.id);
      recarregar().catch(() => undefined); // o servidor já criou um carrinho novo e vazio
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  return (
    <section>
      <h1>Finalizar compra</h1>
      <form className="checkout" onSubmit={continuar}>
        <div className="caixa">
          <h2>Endereço de entrega</h2>
          <div className="linha-campos">
            <label>
              CEP
              <input required {...campo('cep')} onBlur={aoSairDoCep} placeholder="00000-000" />
            </label>
            <label className="largo">
              Rua
              <input required {...campo('street')} />
            </label>
          </div>
          <div className="linha-campos">
            <label>
              Número
              <input required {...campo('number')} />
            </label>
            <label className="largo">
              Complemento
              <input {...campo('complement')} />
            </label>
          </div>
          <div className="linha-campos">
            <label className="largo">
              Bairro
              <input required {...campo('district')} />
            </label>
            <label className="largo">
              Cidade
              <input required {...campo('city')} />
            </label>
            <label>
              UF
              <input required maxLength={2} {...campo('state')} />
            </label>
          </div>
        </div>

        {config?.shipping_enabled && (
          <div className="caixa">
            <h2>Frete</h2>
            {opcoes.length === 0 ? (
              <button type="button" className="secundario" onClick={calcularFrete} disabled={!endereco.cep}>
                Calcular frete
              </button>
            ) : (
              opcoes.map((o) => (
                <label key={o.id} className="opcao-frete">
                  <input type="radio" name="frete" checked={escolhida === o.id} onChange={() => setEscolhida(o.id)} />
                  <span>
                    <strong>
                      {o.company} {o.name}
                    </strong>{' '}
                    — {o.delivery_days ? `até ${o.delivery_days} dias úteis` : 'prazo a confirmar'}
                  </span>
                  <strong>{formatarPreco(o.price)}</strong>
                </label>
              ))
            )}
          </div>
        )}

        <div className="caixa">
          <h2>Cupom de desconto</h2>
          {cupom ? (
            <p>
              <strong>{cupom.code}</strong> aplicado{cupom.description && ` — ${cupom.description}`}.{' '}
              <button
                type="button"
                className="link"
                onClick={() => {
                  setCupom(null);
                  setCodigoCupom('');
                }}
              >
                Remover
              </button>
            </p>
          ) : (
            <div className="linha-campos">
              <label className="largo">
                Código
                <input value={codigoCupom} onChange={(e) => setCodigoCupom(e.target.value.toUpperCase())} />
              </label>
              <button type="button" className="secundario" onClick={aplicarCupom} disabled={!codigoCupom.trim()}>
                Aplicar
              </button>
            </div>
          )}
          <Mensagem texto={erroCupom} />
        </div>

        <Mensagem texto={erro} />

        <div className="caixa resumo-pedido">
          <span>Produtos: {formatarPreco(subtotal)}</span>
          {opcao && (
            <span>
              Frete: {cupom?.free_shipping ? <>
                <s>{formatarPreco(opcao.price)}</s> grátis
              </> : formatarPreco(opcao.price)}
            </span>
          )}
          {desconto > 0 && <span>Desconto: − {formatarPreco(desconto)}</span>}
          <strong>Total: {formatarPreco(total)}</strong>
          <button type="submit" disabled={ocupado}>
            {ocupado ? 'Criando pedido...' : 'Continuar para o pagamento'}
          </button>
          <Link to="/carrinho">Voltar ao carrinho</Link>
        </div>
      </form>
    </section>
  );
}
