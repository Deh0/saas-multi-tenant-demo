import { FormEvent, useState } from 'react';

import Mensagem from '../../components/Mensagem';
import { catalogApi, formatarPreco, ordersApi } from '../../services/api';
import { Product } from '../../types';

// Venda no balcão / PDV (RF051): vendas presenciais entram no mesmo estoque, financeiro e
// relatórios da loja online, com o nome de quem vendeu. O total exibido é só uma prévia:
// o servidor recalcula com os preços cadastrados.

const FORMAS = [
  ['pix', 'Pix'],
  ['dinheiro', 'Dinheiro'],
  ['cartao_credito', 'Crédito (maquininha)'],
  ['cartao_debito', 'Débito (maquininha)'],
];

interface Linha {
  variant: number;
  nome: string;
  preco: number;
  estoque: number;
  quantidade: number;
}

export default function Balcao() {
  const [busca, setBusca] = useState('');
  const [resultados, setResultados] = useState<Product[]>([]);
  const [linhas, setLinhas] = useState<Linha[]>([]);
  const [forma, setForma] = useState('pix');
  const [desconto, setDesconto] = useState('');
  const [identificar, setIdentificar] = useState(false);
  const [cliente, setCliente] = useState({ cpf: '', name: '', surname: '', email: '' });
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const buscar = async (e: FormEvent) => {
    e.preventDefault();
    setErro(null);
    try {
      setResultados((await catalogApi.products({ search: busca })).results);
    } catch (err) {
      setErro((err as Error).message);
    }
  };

  const adicionar = (produto: Product, variante: Product['variants'][number]) => {
    const nome = [produto.name, variante.color, variante.size].filter(Boolean).join(' / ');
    setLinhas((atuais) => {
      const existente = atuais.find((l) => l.variant === variante.id);
      if (existente) return atuais.map((l) => (l.variant === variante.id ? { ...l, quantidade: l.quantidade + 1 } : l));
      return [...atuais, { variant: variante.id, nome, preco: Number(variante.final_price), estoque: variante.available_stock, quantidade: 1 }];
    });
  };

  const subtotal = linhas.reduce((soma, l) => soma + l.preco * l.quantidade, 0);
  const total = Math.max(subtotal - Number(desconto || 0), 0);

  const finalizar = async () => {
    setErro(null);
    setAviso(null);
    try {
      const pedido = await ordersApi.venderNoBalcao({
        items: linhas.map((l) => ({ variant: l.variant, quantity: l.quantidade })),
        payment_method: forma,
        discount: desconto || '0',
        customer: identificar ? cliente : null,
      });
      setAviso(`Venda #${pedido.id} registrada: ${formatarPreco(pedido.total_price)}. Estoque e financeiro atualizados.`);
      setLinhas([]);
      setDesconto('');
      setCliente({ cpf: '', name: '', surname: '', email: '' });
      setIdentificar(false);
      setResultados([]);
      setBusca('');
    } catch (err) {
      setErro((err as Error).message);
    }
  };

  return (
    <div className="gestao balcao">
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      <div className="duas-colunas">
        <section className="caixa-gestao">
          <h2>Produtos</h2>
          <form className="filtros" onSubmit={buscar}>
            <input placeholder="Buscar por nome ou SKU" value={busca} onChange={(e) => setBusca(e.target.value)} />
            <button type="submit">Buscar</button>
          </form>
          <ul className="lista-simples">
            {resultados.flatMap((p) =>
              p.variants.map((v) => (
                <li key={v.id}>
                  <button type="button" className="link" disabled={v.available_stock <= 0} onClick={() => adicionar(p, v)}>
                    + {[p.name, v.color, v.size].filter(Boolean).join(' / ')}
                  </button>{' '}
                  <span className="detalhe">
                    {formatarPreco(v.final_price)} · {v.available_stock > 0 ? `${v.available_stock} em estoque` : 'sem estoque'}
                  </span>
                </li>
              )),
            )}
          </ul>
        </section>

        <section className="caixa-gestao">
          <h2>Venda</h2>
          {linhas.length === 0 ? (
            <p className="detalhe">Busque e adicione produtos.</p>
          ) : (
            <table className="tabela">
              <tbody>
                {linhas.map((l) => (
                  <tr key={l.variant}>
                    <td>{l.nome}</td>
                    <td>
                      <input
                        type="number"
                        min="1"
                        max={l.estoque}
                        aria-label={`Quantidade de ${l.nome}`}
                        value={l.quantidade}
                        onChange={(e) =>
                          setLinhas(linhas.map((x) => (x.variant === l.variant ? { ...x, quantidade: Math.max(1, Number(e.target.value)) } : x)))
                        }
                        className="quantidade"
                      />
                    </td>
                    <td className="numero">{formatarPreco(l.preco * l.quantidade)}</td>
                    <td>
                      <button type="button" className="link" onClick={() => setLinhas(linhas.filter((x) => x.variant !== l.variant))}>
                        Remover
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <div className="formulario-linha">
            <label>
              Pagamento
              <select value={forma} onChange={(e) => setForma(e.target.value)}>
                {FORMAS.map(([valor, rotulo]) => (
                  <option key={valor} value={valor}>
                    {rotulo}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Desconto (R$)
              <input type="number" min="0" step="0.01" value={desconto} onChange={(e) => setDesconto(e.target.value)} />
            </label>
            <label className="opcao">
              <input type="checkbox" checked={identificar} onChange={(e) => setIdentificar(e.target.checked)} />
              Identificar cliente (CPF)
            </label>
            {identificar && (
              <>
                <label>
                  CPF
                  <input required value={cliente.cpf} onChange={(e) => setCliente({ ...cliente, cpf: e.target.value })} />
                </label>
                <label>
                  Nome (se for novo)
                  <input value={cliente.name} onChange={(e) => setCliente({ ...cliente, name: e.target.value })} />
                </label>
                <label>
                  Sobrenome
                  <input value={cliente.surname} onChange={(e) => setCliente({ ...cliente, surname: e.target.value })} />
                </label>
                <label className="largo">
                  E-mail (opcional)
                  <input type="email" value={cliente.email} onChange={(e) => setCliente({ ...cliente, email: e.target.value })} />
                </label>
              </>
            )}
          </div>
          <p className="total-balcao">
            Total: <strong>{formatarPreco(total)}</strong>
          </p>
          <button type="button" disabled={linhas.length === 0} onClick={finalizar}>
            Finalizar venda
          </button>
        </section>
      </div>
    </div>
  );
}
