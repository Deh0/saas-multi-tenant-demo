import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { catalogApi, formatarPreco, inventoryApi, ordersApi, STATUS_PEDIDO } from '../services/api';
import { Category, Order, Product, Stock } from '../types';

type Aba = 'produtos' | 'estoque' | 'pedidos';

// Painel do lojista: só aparece para a equipe da loja (is_tenant_staff).
// A segurança de verdade está no backend (permissão IsTenantStaff); esconder o
// menu aqui é apenas uma questão de usabilidade.
export default function Painel() {
  const { user, carregando } = useAuth();
  const [aba, setAba] = useState<Aba>('produtos');

  if (carregando) return <p>Carregando...</p>;
  if (!user?.is_tenant_staff) return <Navigate to="/" />;

  return (
    <section>
      <h1>Painel da loja</h1>
      <div className="abas" role="tablist">
        {(['produtos', 'estoque', 'pedidos'] as Aba[]).map((a) => (
          <button key={a} type="button" role="tab" aria-selected={aba === a} className={aba === a ? 'ativa' : ''} onClick={() => setAba(a)}>
            {a[0].toUpperCase() + a.slice(1)}
          </button>
        ))}
      </div>
      {aba === 'produtos' && <AbaProdutos />}
      {aba === 'estoque' && <AbaEstoque />}
      {aba === 'pedidos' && <AbaPedidos />}
    </section>
  );
}

// Gera um slug a partir do nome: "Caneca Azul" -> "caneca-azul"
const gerarSlug = (texto: string) =>
  texto
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/(^-|-$)/g, '');

const PRODUTO_VAZIO = { name: '', sku: '', price: '', short_description: '', category: '' };

function AbaProdutos() {
  const [produtos, setProdutos] = useState<Product[]>([]);
  const [categorias, setCategorias] = useState<Category[]>([]);
  const [novo, setNovo] = useState(PRODUTO_VAZIO);
  const [novaCategoria, setNovaCategoria] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    const [p, c] = await Promise.all([catalogApi.products(), catalogApi.categories()]);
    setProdutos(p.results);
    setCategorias(c.results);
  }, []);

  useEffect(() => {
    carregar().catch((e) => setErro(e.message));
  }, [carregar]);

  const executar = async (acao: () => Promise<unknown>, sucesso: string) => {
    setErro(null);
    setAviso(null);
    try {
      await acao();
      await carregar();
      setAviso(sucesso);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const criarProduto = (evento: FormEvent) => {
    evento.preventDefault();
    executar(async () => {
      await catalogApi.createProduct({
        name: novo.name,
        sku: novo.sku,
        slug: gerarSlug(novo.name),
        price: novo.price,
        short_description: novo.short_description || null,
        category: novo.category ? Number(novo.category) : null,
      });
      setNovo(PRODUTO_VAZIO);
    }, 'Produto criado. Lembre-se de dar entrada no estoque.');
  };

  const criarCategoria = (evento: FormEvent) => {
    evento.preventDefault();
    executar(async () => {
      await catalogApi.createCategory(novaCategoria);
      setNovaCategoria('');
    }, 'Categoria criada.');
  };

  const alternarStatus = (produto: Product) =>
    executar(
      () => catalogApi.updateProduct(produto.id, { status: produto.status === 'active' ? 'inactive' : 'active' }),
      'Status atualizado.',
    );

  return (
    <div>
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />

      <div className="paineis">
        <form className="caixa" onSubmit={criarProduto}>
          <h2>Novo produto</h2>
          <input placeholder="Nome" required value={novo.name} onChange={(e) => setNovo({ ...novo, name: e.target.value })} />
          <input placeholder="SKU (código)" required value={novo.sku} onChange={(e) => setNovo({ ...novo, sku: e.target.value })} />
          <input
            placeholder="Preço (ex.: 29.90)"
            required
            type="number"
            step="0.01"
            min="0"
            value={novo.price}
            onChange={(e) => setNovo({ ...novo, price: e.target.value })}
          />
          <input
            placeholder="Descrição curta"
            value={novo.short_description}
            onChange={(e) => setNovo({ ...novo, short_description: e.target.value })}
          />
          <select value={novo.category} onChange={(e) => setNovo({ ...novo, category: e.target.value })} aria-label="Categoria">
            <option value="">Sem categoria</option>
            {categorias.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <button type="submit">Criar produto</button>
        </form>

        <form className="caixa" onSubmit={criarCategoria}>
          <h2>Nova categoria</h2>
          <input placeholder="Nome da categoria" required value={novaCategoria} onChange={(e) => setNovaCategoria(e.target.value)} />
          <button type="submit">Criar categoria</button>
        </form>
      </div>

      <table className="tabela">
        <thead>
          <tr>
            <th>Produto</th>
            <th>SKU</th>
            <th>Categoria</th>
            <th>Preço</th>
            <th>Disponível</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {produtos.map((p) => (
            <tr key={p.id}>
              <td>{p.name}</td>
              <td>{p.sku}</td>
              <td>{p.category_name ?? '—'}</td>
              <td>{formatarPreco(p.price)}</td>
              <td>{p.available_stock}</td>
              <td>
                <button type="button" className="link" onClick={() => alternarStatus(p)}>
                  {p.status === 'active' ? 'Ativo (desativar)' : 'Inativo (ativar)'}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AbaEstoque() {
  const [produtos, setProdutos] = useState<Product[]>([]);
  const [estoques, setEstoques] = useState<Stock[]>([]);
  const [mov, setMov] = useState({ product: '', movement_type: 'entry', quantity: '', reason: '' });
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    const [p, s] = await Promise.all([catalogApi.products(), inventoryApi.stocks()]);
    setProdutos(p.results);
    setEstoques(s.results);
  }, []);

  useEffect(() => {
    carregar().catch((e) => setErro(e.message));
  }, [carregar]);

  const movimentar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setAviso(null);
    try {
      await inventoryApi.move({
        product: Number(mov.product),
        movement_type: mov.movement_type as 'entry' | 'exit' | 'adjustment',
        quantity: Number(mov.quantity),
        reason: mov.reason || undefined,
      });
      setMov({ ...mov, quantity: '', reason: '' });
      await carregar();
      setAviso('Estoque atualizado.');
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <div>
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      <form className="caixa linha" onSubmit={movimentar}>
        <select required value={mov.product} onChange={(e) => setMov({ ...mov, product: e.target.value })} aria-label="Produto">
          <option value="">Escolha o produto</option>
          {produtos.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <select value={mov.movement_type} onChange={(e) => setMov({ ...mov, movement_type: e.target.value })} aria-label="Tipo">
          <option value="entry">Entrada</option>
          <option value="exit">Saída</option>
          <option value="adjustment">Ajuste (quantidade contada)</option>
        </select>
        <input
          type="number"
          min="0"
          required
          placeholder="Quantidade"
          value={mov.quantity}
          onChange={(e) => setMov({ ...mov, quantity: e.target.value })}
        />
        <input placeholder="Motivo (opcional)" value={mov.reason} onChange={(e) => setMov({ ...mov, reason: e.target.value })} />
        <button type="submit">Registrar</button>
      </form>

      <table className="tabela">
        <thead>
          <tr>
            <th>Produto</th>
            <th>Em estoque</th>
            <th>Reservado</th>
            <th>Disponível</th>
          </tr>
        </thead>
        <tbody>
          {estoques.map((s) => (
            <tr key={s.id} className={s.low_stock ? 'alerta' : ''}>
              <td>
                {s.product_name} <small>({s.product_sku})</small>
              </td>
              <td>{s.quantity}</td>
              <td>{s.reserved_quantity}</td>
              <td>
                {s.available}
                {s.low_stock && ' ⚠️ baixo'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {estoques.length === 0 && <p>Nenhuma movimentação ainda. Registre uma entrada acima.</p>}
    </div>
  );
}

function AbaPedidos() {
  const [pedidos, setPedidos] = useState<Order[]>([]);
  const [filtro, setFiltro] = useState('');
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    ordersApi
      .list(filtro || undefined)
      .then((dados) => setPedidos(dados.results))
      .catch((e) => setErro(e.message));
  }, [filtro]);

  const atualizar = async (acao: () => Promise<Order>) => {
    setErro(null);
    try {
      const pedido = await acao();
      setPedidos((lista) => lista.map((p) => (p.id === pedido.id ? pedido : p)));
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <div>
      <Mensagem texto={erro} />
      <select value={filtro} onChange={(e) => setFiltro(e.target.value)} aria-label="Filtrar por status">
        <option value="">Todos os status</option>
        {Object.entries(STATUS_PEDIDO).map(([valor, rotulo]) => (
          <option key={valor} value={valor}>
            {rotulo}
          </option>
        ))}
      </select>
      <table className="tabela">
        <thead>
          <tr>
            <th>#</th>
            <th>Cliente</th>
            <th>Itens</th>
            <th>Total</th>
            <th>Status</th>
            <th aria-label="Ações" />
          </tr>
        </thead>
        <tbody>
          {pedidos.map((p) => (
            <tr key={p.id}>
              <td>{p.id}</td>
              <td>{p.customer_email}</td>
              <td>{p.items.map((i) => `${i.quantity}x ${i.product_name_snapshot}`).join(', ')}</td>
              <td>{formatarPreco(p.total_price)}</td>
              <td>
                <span className={`status ${p.status}`}>{STATUS_PEDIDO[p.status]}</span>
              </td>
              <td>
                {p.status === 'awaiting_payment' && (
                  <>
                    <button type="button" onClick={() => atualizar(() => ordersApi.markPaid(p.id))}>
                      Confirmar pagamento
                    </button>{' '}
                    <button type="button" className="secundario" onClick={() => atualizar(() => ordersApi.cancel(p.id))}>
                      Cancelar
                    </button>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {pedidos.length === 0 && <p>Nenhum pedido.</p>}
    </div>
  );
}
