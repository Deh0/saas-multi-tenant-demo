import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';

import { Estrelas } from '../components/Avaliacoes';
import BotaoImprimir from '../components/BotaoImprimir';
import GraficoVendas from '../components/GraficoVendas';
import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import Balcao from './gestao/Balcao';
import Campanhas from './gestao/Campanhas';
import Clientes from './gestao/Clientes';
import Devolucoes from './gestao/Devolucoes';
import Emails from './gestao/Emails';
import Compras from './gestao/Compras';
import Financeiro from './gestao/Financeiro';
import Fotos from './gestao/Fotos';
import Funcionarios from './gestao/Funcionarios';
import Pagamentos from './gestao/Pagamentos';
import Producao from './gestao/Producao';
import Suporte from './gestao/Suporte';
import {
  catalogApi,
  couponsApi,
  reviewsApi,
  formatarPreco,
  inventoryApi,
  nfeApi,
  ordersApi,
  paymentsApi,
  PROXIMOS_STATUS,
  settingsApi,
  shippingApi,
  storeApi,
  STATUS_NFE,
  STATUS_PEDIDO,
} from '../services/api';
import { Category, Coupon, Order, Product, SalesSummary, StaffReview, Stock, StoreSettings } from '../types';

type Aba = 'resumo' | 'balcao' | 'produtos' | 'estoque' | 'pedidos' | 'cupons' | 'avaliacoes' | 'financeiro' | 'compras' | 'clientes' | 'funcionarios' | 'producao' | 'campanhas' | 'pagamentos' | 'suporte' | 'emails' | 'configuracoes' | 'loja';

// Painel do lojista: só aparece para a equipe da loja (is_tenant_staff).
// A segurança de verdade está no backend (permissão IsTenantStaff); esconder o
// menu aqui é apenas uma questão de usabilidade.
export default function Painel() {
  const { user, carregando } = useAuth();
  const [aba, setAba] = useState<Aba>('resumo');

  if (carregando) return <p>Carregando...</p>;
  if (!user?.is_tenant_staff) return <Navigate to="/" />;

  // Abas do ERP aparecem só para quem tem o módulo liberado (dono: todos; funcionário: os do cargo)
  const modulos = user.erp_modules ?? [];
  const abasVisiveis = (
    ['resumo', 'balcao', 'produtos', 'estoque', 'pedidos', 'cupons', 'campanhas', 'avaliacoes', 'clientes', 'financeiro', 'pagamentos', 'compras', 'producao', 'funcionarios', 'loja', 'emails', 'configuracoes', 'suporte'] as Aba[]
  ).filter(
    (a) =>
      (a !== 'funcionarios' || user.is_owner) && // funcionários e cargos: só o dono
      (!MODULO_DA_ABA[a] || modulos.includes(MODULO_DA_ABA[a] as string)),
  );

  return (
    <section>
      <h1>Painel da loja</h1>
      {/* Abas agrupadas por área: com o ERP completo, uma faixa única ficaria confusa */}
      <nav className="grupos-abas" aria-label="Áreas do painel">
        {GRUPOS_DE_ABAS.map(([grupo, abasDoGrupo]) => {
          const visiveis = abasDoGrupo.filter((a) => abasVisiveis.includes(a));
          if (visiveis.length === 0) return null;
          return (
            <div key={grupo} className="grupo-abas">
              <span className="grupo-rotulo">{grupo}</span>
              <div className="abas" role="tablist" aria-label={grupo}>
                {visiveis.map((a) => (
                  <button key={a} type="button" role="tab" aria-selected={aba === a} className={aba === a ? 'ativa' : ''} onClick={() => setAba(a)}>
                    {ROTULO_ABA[a]}
                  </button>
                ))}
              </div>
            </div>
          );
        })}
      </nav>
      {aba === 'resumo' && <AbaResumo />}
      {aba === 'balcao' && <Balcao />}
      {aba === 'produtos' && <AbaProdutos />}
      {aba === 'estoque' && <AbaEstoque />}
      {aba === 'pedidos' && <AbaPedidos />}
      {aba === 'cupons' && <AbaCupons />}
      {aba === 'campanhas' && <Campanhas />}
      {aba === 'financeiro' && <Financeiro />}
      {aba === 'pagamentos' && <Pagamentos />}
      {aba === 'suporte' && <Suporte />}
      {aba === 'emails' && <Emails />}
      {aba === 'compras' && <Compras />}
      {aba === 'clientes' && <Clientes />}
      {aba === 'funcionarios' && <Funcionarios />}
      {aba === 'producao' && <Producao />}
      {aba === 'avaliacoes' && <AbaAvaliacoes />}
      {aba === 'loja' && <AbaLoja />}
      {aba === 'configuracoes' && <AbaConfiguracoes />}
    </section>
  );
}

const GRUPOS_DE_ABAS: [string, Aba[]][] = [
  ['Vendas', ['resumo', 'balcao', 'pedidos', 'pagamentos']],
  ['Catálogo', ['produtos', 'estoque', 'campanhas', 'cupons', 'avaliacoes']],
  ['Gestão', ['clientes', 'financeiro', 'compras', 'producao', 'funcionarios']],
  ['Loja', ['loja', 'emails', 'configuracoes', 'suporte']],
];

// Abas que pertencem a um módulo do ERP (as demais são da equipe em geral)
const MODULO_DA_ABA: Partial<Record<Aba, string>> = { financeiro: 'financeiro', pagamentos: 'financeiro', compras: 'compras', clientes: 'clientes', producao: 'producao' };

const ROTULO_ABA: Record<Aba, string> = {
  resumo: 'Resumo',
  balcao: 'Vender (balcão)',
  produtos: 'Produtos',
  estoque: 'Estoque',
  pedidos: 'Pedidos',
  cupons: 'Cupons',
  campanhas: 'Campanhas',
  financeiro: 'Financeiro',
  pagamentos: 'Pagamentos e notas',
  suporte: 'Suporte',
  emails: 'E-mails',
  compras: 'Compras',
  clientes: 'Clientes',
  funcionarios: 'Funcionários',
  producao: 'Produção',
  avaliacoes: 'Avaliações',
  loja: 'Dados da loja',
  configuracoes: 'Configurações',
};

// Gera um slug a partir do nome: "Caneca Azul" -> "caneca-azul"
const gerarSlug = (texto: string) =>
  texto
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/(^-|-$)/g, '');

const PRODUTO_VAZIO = {
  name: '',
  sku: '',
  price: '',
  short_description: '',
  category: '',
  ncm: '',
  weight: '',
  height: '',
  width: '',
  length: '',
};

function AbaProdutos() {
  const [produtos, setProdutos] = useState<Product[]>([]);
  const [categorias, setCategorias] = useState<Category[]>([]);
  const [novo, setNovo] = useState(PRODUTO_VAZIO);
  const [novaCategoria, setNovaCategoria] = useState('');
  const [fotosDe, setFotosDe] = useState<Product | null>(null);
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
        ncm: novo.ncm || null,
        weight: novo.weight || null,
        height: novo.height || null,
        width: novo.width || null,
        length: novo.length || null,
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
      () => catalogApi.updateProduct(produto.slug, { status: produto.status === 'active' ? 'inactive' : 'active' }),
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
          <input
            placeholder="NCM (8 dígitos, para a NF-e)"
            value={novo.ncm}
            maxLength={8}
            onChange={(e) => setNovo({ ...novo, ncm: e.target.value })}
          />
          <div className="linha-campos">
            {(
              [
                ['weight', 'Peso (kg)'],
                ['height', 'Altura (cm)'],
                ['width', 'Largura (cm)'],
                ['length', 'Compr. (cm)'],
              ] as const
            ).map(([campo, rotulo]) => (
              <input
                key={campo}
                type="number"
                step="0.01"
                min="0"
                placeholder={rotulo}
                aria-label={rotulo}
                value={novo[campo]}
                onChange={(e) => setNovo({ ...novo, [campo]: e.target.value })}
              />
            ))}
          </div>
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
            <th>NCM</th>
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
              <td>{p.ncm ?? <span title="Sem NCM a NF-e não pode ser emitida">⚠️ falta</span>}</td>
              <td>{p.available_stock}</td>
              <td>
                <button type="button" className="link" onClick={() => alternarStatus(p)}>
                  {p.status === 'active' ? 'Ativo (desativar)' : 'Inativo (ativar)'}
                </button>{' '}
                <button type="button" className="link" onClick={() => setFotosDe(p)}>
                  Fotos
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {fotosDe && (
        <Fotos
          produto={fotosDe}
          aoFechar={() => {
            setFotosDe(null);
            carregar();
          }}
        />
      )}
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
                {s.product_name}
                {(s.color || s.size) && ` — ${[s.color, s.size].filter(Boolean).join(' / ')}`}{' '}
                <small>({s.product_sku})</small>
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
  const [aviso, setAviso] = useState<string | null>(null);
  const [exportarDe, setExportarDe] = useState('');
  const [exportarAte, setExportarAte] = useState('');

  const carregar = useCallback(
    () =>
      ordersApi
        .list(filtro || undefined)
        .then((dados) => setPedidos(dados.results))
        .catch((e) => setErro(e.message)),
    [filtro],
  );

  useEffect(() => {
    carregar();
  }, [carregar]);

  // Executa uma ação (pagar, emitir nota, gerar etiqueta...) e recarrega a lista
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

  // Reembolso: ação irreversível com dinheiro, por isso duas confirmações explícitas
  const reembolsar = async (pedido: Order) => {
    const total = formatarPreco(pedido.total_price);
    if (!window.confirm(`Devolver ${total} ao cliente e cancelar o pedido #${pedido.id}? Não dá para desfazer.`)) return;
    const devolver = window.confirm(
      'Os produtos voltam para o estoque? (OK = sim, ainda não saíram ou voltaram em bom estado; Cancelar = não)',
    );
    setErro(null);
    setAviso(null);
    try {
      const resposta = await paymentsApi.refund(pedido.id, devolver);
      await carregar();
      setAviso(['Reembolso solicitado e pedido cancelado. O cliente foi avisado por e-mail.', ...resposta.warnings].join(' '));
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const cancelarNota = (invoiceId: number) => {
    const justificativa = window.prompt('Motivo do cancelamento da NF-e (mínimo de 15 caracteres):');
    if (justificativa) executar(() => nfeApi.cancel(invoiceId, justificativa), 'Pedido de cancelamento enviado.');
  };

  return (
    <div>
      <Devolucoes aoMudar={carregar} />
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      <div className="exportar">
        <label>
          De
          <input type="date" value={exportarDe} onChange={(e) => setExportarDe(e.target.value)} />
        </label>
        <label>
          Até
          <input type="date" value={exportarAte} onChange={(e) => setExportarAte(e.target.value)} />
        </label>
        <button
          type="button"
          className="secundario"
          onClick={() =>
            ordersApi.exportCsv(exportarDe || undefined, exportarAte || undefined).catch((e) => setErro((e as Error).message))
          }
        >
          Baixar planilha (CSV)
        </button>
      </div>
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
            <th>Nota fiscal</th>
            <th>Envio</th>
            <th aria-label="Ações" />
          </tr>
        </thead>
        <tbody>
          {pedidos.map((p) => {
            const nota = p.invoice;
            const pago = p.status === 'payment_confirmed';
            return (
              <tr key={p.id}>
                <td>{p.id}</td>
                <td>{p.customer_email}</td>
                <td>
                  {p.items
                    .map((i) => `${i.quantity}x ${i.product_name_snapshot}${i.variant_snapshot ? ` (${i.variant_snapshot})` : ''}`)
                    .join(', ')}
                </td>
                <td>{formatarPreco(p.total_price)}</td>
                <td>
                  <span className={`status ${p.status}`}>{STATUS_PEDIDO[p.status]}</span>
                </td>
                <td>
                  {nota ? (
                    <div className="acoes">
                      <span title={nota.rejection_reason ?? ''}>
                        {STATUS_NFE[nota.status] ?? nota.status}
                        {nota.invoice_number && ` nº ${nota.invoice_number}`}
                      </span>
                      {nota.danfe_url && (
                        <a href={nota.danfe_url} target="_blank" rel="noreferrer">
                          DANFE
                        </a>
                      )}
                      {nota.status === 'processando_autorizacao' && (
                        <button type="button" className="link" onClick={() => executar(() => nfeApi.refresh(nota.id), 'Status da nota atualizado.')}>
                          Atualizar
                        </button>
                      )}
                      {nota.status === 'autorizado' && (
                        <button type="button" className="link" onClick={() => cancelarNota(nota.id)}>
                          Cancelar NF-e
                        </button>
                      )}
                      {nota.rejection_reason && <small className="erro-texto">{nota.rejection_reason}</small>}
                    </div>
                  ) : (
                    '—'
                  )}
                  {pago && (!nota || ['erro_autorizacao', 'erro_envio', 'cancelado'].includes(nota.status)) && (
                    <button type="button" className="link" onClick={() => executar(() => nfeApi.emit(p.id), 'NF-e enviada para autorização.')}>
                      Emitir NF-e
                    </button>
                  )}
                </td>
                <td>
                  {p.shipping ? (
                    <div className="acoes">
                      <span>{p.shipping.shipping_method}</span>
                      {p.shipping.label_url ? (
                        <>
                          <a href={p.shipping.label_url} target="_blank" rel="noreferrer">
                            Etiqueta
                          </a>
                          <button type="button" className="link" onClick={() => executar(() => shippingApi.tracking(p.id), 'Rastreio atualizado.')}>
                            Rastreio
                          </button>
                          {p.shipping.tracking_number && <small>{p.shipping.tracking_number}</small>}
                        </>
                      ) : (
                        pago && (
                          <button type="button" className="link" onClick={() => executar(() => shippingApi.label(p.id), 'Etiqueta gerada.')}>
                            Gerar etiqueta
                          </button>
                        )
                      )}
                    </div>
                  ) : (
                    '—'
                  )}
                </td>
                <td>
                  {p.status === 'awaiting_payment' && (
                    <div className="acoes">
                      <button type="button" onClick={() => executar(() => ordersApi.markPaid(p.id), 'Pagamento confirmado.')}>
                        Confirmar pagamento
                      </button>
                      <button type="button" className="secundario" onClick={() => executar(() => ordersApi.cancel(p.id), 'Pedido cancelado.')}>
                        Cancelar
                      </button>
                    </div>
                  )}
                  {['payment_confirmed', 'in_production', 'ready_to_ship', 'shipped', 'delivered'].includes(p.status) && (
                    <div className="acoes">
                      <button type="button" className="link" onClick={() => reembolsar(p)}>
                        Reembolsar e cancelar
                      </button>
                    </div>
                  )}
                  {PROXIMOS_STATUS[p.status] && (
                    <div className="acoes">
                      {PROXIMOS_STATUS[p.status].map((proximo) => (
                        <button
                          key={proximo.status}
                          type="button"
                          className="secundario"
                          onClick={() =>
                            executar(
                              () => ordersApi.changeStatus(p.id, proximo.status),
                              `Pedido marcado como "${proximo.rotulo}". O cliente foi avisado por e-mail.`,
                            )
                          }
                        >
                          {proximo.rotulo}
                        </button>
                      ))}
                    </div>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {pedidos.length === 0 && <p>Nenhum pedido.</p>}
    </div>
  );
}

type Secao = 'payment' | 'shipping' | 'fiscal';
type Valores = Record<string, string | boolean>;

interface CampoConfig {
  nome: string;
  rotulo: string;
  tipo?: 'texto' | 'segredo' | 'check';
  ajuda?: string;
}

const CAMPOS: Record<Secao, { titulo: string; dica: string; campos: CampoConfig[] }> = {
  payment: {
    titulo: 'Pagamentos — Mercado Pago',
    dica: 'No painel do Mercado Pago: Suas integrações > sua aplicação > Credenciais. Use as credenciais de TESTE para começar.',
    campos: [
      { nome: 'mp_public_key', rotulo: 'Public key' },
      { nome: 'mp_access_token', rotulo: 'Access token', tipo: 'segredo' },
      { nome: 'mp_webhook_secret', rotulo: 'Assinatura secreta (webhooks)', tipo: 'segredo' },
    ],
  },
  shipping: {
    titulo: 'Frete — Melhor Envio',
    dica: 'Gere o token no Melhor Envio em Integrações > Permissões de acesso. O endereço abaixo é a origem dos envios.',
    campos: [
      { nome: 'me_token', rotulo: 'Token', tipo: 'segredo' },
      { nome: 'me_sandbox', rotulo: 'Usar sandbox (testes)', tipo: 'check' },
      { nome: 'contact_email', rotulo: 'E-mail técnico' },
      { nome: 'sender_name', rotulo: 'Nome do remetente' },
      { nome: 'sender_document', rotulo: 'CNPJ/CPF do remetente' },
      { nome: 'sender_state_registration', rotulo: 'Inscrição estadual' },
      { nome: 'sender_phone', rotulo: 'Telefone' },
      { nome: 'postal_code', rotulo: 'CEP de origem' },
      { nome: 'street', rotulo: 'Rua' },
      { nome: 'number', rotulo: 'Número' },
      { nome: 'complement', rotulo: 'Complemento' },
      { nome: 'district', rotulo: 'Bairro' },
      { nome: 'city', rotulo: 'Cidade' },
      { nome: 'state', rotulo: 'UF' },
    ],
  },
  fiscal: {
    titulo: 'Nota fiscal — Focus NFe',
    dica: 'Cadastre a empresa e o certificado digital A1 no painel da Focus NFe; aqui vão o token e os padrões fiscais. Confirme CFOP e CSOSN com o seu contador.',
    campos: [
      { nome: 'focus_token', rotulo: 'Token', tipo: 'segredo' },
      { nome: 'focus_sandbox', rotulo: 'Usar homologação (testes)', tipo: 'check' },
      { nome: 'auto_issue', rotulo: 'Emitir automaticamente quando o pedido for pago', tipo: 'check' },
      { nome: 'cnpj', rotulo: 'CNPJ' },
      { nome: 'state_registration', rotulo: 'Inscrição estadual' },
      { nome: 'legal_name', rotulo: 'Razão social' },
      { nome: 'trade_name', rotulo: 'Nome fantasia' },
      { nome: 'state', rotulo: 'UF do emitente' },
      { nome: 'nature_of_operation', rotulo: 'Natureza da operação' },
      { nome: 'cfop_internal', rotulo: 'CFOP dentro do estado' },
      { nome: 'cfop_interstate', rotulo: 'CFOP outro estado' },
      { nome: 'icms_csosn', rotulo: 'CSOSN do ICMS' },
      { nome: 'pis_cofins_cst', rotulo: 'CST do PIS/COFINS' },
    ],
  },
};

function AbaConfiguracoes() {
  const [dados, setDados] = useState<Record<Secao, Valores> | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const aplicar = (config: StoreSettings) =>
    setDados({
      payment: { ...config.payment },
      shipping: { ...config.shipping },
      fiscal: { ...config.fiscal },
    } as Record<Secao, Valores>);

  useEffect(() => {
    settingsApi
      .get()
      .then(aplicar)
      .catch((e) => setErro(e.message));
  }, []);

  if (!dados) return erro ? <Mensagem texto={erro} /> : <p>Carregando...</p>;

  const alterar = (secao: Secao, nome: string, valor: string | boolean) =>
    setDados({ ...dados, [secao]: { ...dados[secao], [nome]: valor } });

  const salvar = async (secao: Secao) => {
    setErro(null);
    setAviso(null);
    // Envia só os campos editáveis (os "<campo>_set" são apenas informativos)
    const valores: Record<string, unknown> = {};
    CAMPOS[secao].campos.forEach(({ nome }) => {
      valores[nome] = dados[secao][nome] ?? '';
    });
    try {
      aplicar(await settingsApi.save({ [secao]: valores }));
      setAviso(`${CAMPOS[secao].titulo}: configurações salvas.`);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <div>
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      {(Object.keys(CAMPOS) as Secao[]).map((secao) => (
        <form
          key={secao}
          className="caixa secao-config"
          onSubmit={(e) => {
            e.preventDefault();
            salvar(secao);
          }}
        >
          <h2>{CAMPOS[secao].titulo}</h2>
          <p className="dica">{CAMPOS[secao].dica}</p>
          <div className="grade-campos">
            {CAMPOS[secao].campos.map(({ nome, rotulo, tipo }) =>
              tipo === 'check' ? (
                <label key={nome} className="check">
                  <input type="checkbox" checked={Boolean(dados[secao][nome])} onChange={(e) => alterar(secao, nome, e.target.checked)} />
                  {rotulo}
                </label>
              ) : (
                <label key={nome}>
                  {rotulo}
                  <input
                    type={tipo === 'segredo' ? 'password' : 'text'}
                    autoComplete="off"
                    value={String(dados[secao][nome] ?? '')}
                    placeholder={tipo === 'segredo' && dados[secao][`${nome}_set`] ? '•••••• (salvo; deixe vazio para manter)' : ''}
                    onChange={(e) => alterar(secao, nome, e.target.value)}
                  />
                </label>
              ),
            )}
          </div>
          <button type="submit">Salvar</button>
        </form>
      ))}
    </div>
  );
}

// Nome, logo e contatos exibidos no site (cabeçalho, rodapé, termos e e-mails).
// Razão social e CNPJ vêm do contrato com a plataforma e não mudam por aqui.
function AbaLoja() {
  const [dados, setDados] = useState({ trade_name: '', email: '', phone_number: '', logo_url: '', description: '' });
  const [fixos, setFixos] = useState({ corporate_name: '', cnpj: '' });
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);

  useEffect(() => {
    storeApi
      .get()
      .then((loja) => {
        setFixos({ corporate_name: loja.corporate_name, cnpj: loja.cnpj ?? '' });
        setDados({
          trade_name: loja.trade_name ?? '',
          email: loja.email,
          phone_number: loja.phone_number ?? '',
          logo_url: loja.logo_url ?? '',
          description: loja.description ?? '',
        });
      })
      .catch((e) => setErro((e as Error).message));
  }, []);

  const campo = (nome: keyof typeof dados) => ({
    value: dados[nome],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setDados({ ...dados, [nome]: e.target.value }),
  });

  const enviarLogo = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const arquivo = e.target.files?.[0];
    e.target.value = '';
    if (!arquivo) return;
    setErro(null);
    setSucesso(null);
    try {
      const loja = await storeApi.enviarLogo(arquivo);
      setDados((atual) => ({ ...atual, logo_url: loja.logo_url ?? '' }));
      setSucesso('Logo enviado. Recarregue a página para vê-lo no cabeçalho.');
    } catch (erroEnvio) {
      setErro((erroEnvio as Error).message);
    }
  };

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setSucesso(null);
    try {
      await storeApi.update({
        ...dados,
        trade_name: dados.trade_name || null,
        phone_number: dados.phone_number || null,
        logo_url: dados.logo_url || null,
        description: dados.description || null,
      });
      setSucesso('Dados salvos. Recarregue a página para ver o novo nome e logo no cabeçalho.');
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <form className="formulario" onSubmit={salvar}>
      <p>
        <strong>{fixos.corporate_name}</strong>
        {fixos.cnpj && ` · CNPJ ${fixos.cnpj}`}
      </p>
      <label>
        Nome fantasia (aparece no site e nos e-mails)
        <input {...campo('trade_name')} />
      </label>
      <label>
        E-mail de atendimento
        <input type="email" required {...campo('email')} />
      </label>
      <label>
        Telefone / WhatsApp
        <input type="tel" {...campo('phone_number')} />
      </label>
      <label>
        Logo (JPG, PNG ou WebP, até 8 MB)
        {dados.logo_url && <img src={dados.logo_url} alt="Logo atual" style={{ maxHeight: 64, display: 'block' }} />}
        <input type="file" accept="image/jpeg,image/png,image/webp" onChange={enviarLogo} />
      </label>
      <label>
        Ou o endereço (URL) de um logo já publicado
        <input type="url" placeholder="https://..." {...campo('logo_url')} />
      </label>
      <label>
        Descrição da loja
        <textarea rows={3} {...campo('description')} />
      </label>
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={sucesso} />
      <button type="submit">Salvar</button>
    </form>
  );
}

const TIPO_CUPOM: Record<Coupon['discount_type'], string> = {
  percentage: 'Porcentagem',
  fixed: 'Valor fixo',
  free_shipping: 'Frete grátis',
};

const CUPOM_VAZIO = {
  code: '',
  description: '',
  discount_type: 'percentage' as Coupon['discount_type'],
  discount_value: '',
  max_discount_value: '',
  minimum_purchase_value: '',
  usage_limit: '',
  usage_limit_per_user: '1',
  end_date: '',
};

// Cupons de desconto. O desconto é sempre calculado no servidor, no checkout.
function AbaCupons() {
  const [cupons, setCupons] = useState<Coupon[]>([]);
  const [novo, setNovo] = useState(CUPOM_VAZIO);
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    couponsApi
      .list()
      .then((dados) => setCupons(dados.results))
      .catch((e) => setErro((e as Error).message));
  }, []);
  useEffect(carregar, [carregar]);

  const campo = (nome: keyof typeof CUPOM_VAZIO) => ({
    value: novo[nome],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setNovo({ ...novo, [nome]: e.target.value }),
  });

  const criar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setSucesso(null);
    const numeroOuNulo = (texto: string) => (texto.trim() === '' ? null : texto);
    try {
      await couponsApi.create({
        code: novo.code,
        description: novo.description,
        discount_type: novo.discount_type,
        discount_value: novo.discount_type === 'free_shipping' ? '0' : novo.discount_value,
        max_discount_value: numeroOuNulo(novo.max_discount_value),
        minimum_purchase_value: numeroOuNulo(novo.minimum_purchase_value),
        usage_limit: novo.usage_limit ? Number(novo.usage_limit) : null,
        usage_limit_per_user: novo.usage_limit_per_user ? Number(novo.usage_limit_per_user) : null,
        // Fim do dia escolhido, no fuso do navegador
        end_date: novo.end_date ? new Date(`${novo.end_date}T23:59:59`).toISOString() : null,
      });
      setNovo(CUPOM_VAZIO);
      setSucesso('Cupom criado.');
      carregar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const alternar = async (cupom: Coupon) => {
    setErro(null);
    try {
      await couponsApi.update(cupom.id, { is_active: !cupom.is_active });
      carregar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <div>
      <form className="formulario" onSubmit={criar}>
        <h2>Novo cupom</h2>
        <label>
          Código (o cliente digita no checkout)
          <input required {...campo('code')} placeholder="BEMVINDO10" />
        </label>
        <label>
          Descrição
          <input {...campo('description')} placeholder="10% na primeira compra" />
        </label>
        <label>
          Tipo
          <select {...campo('discount_type')}>
            {Object.entries(TIPO_CUPOM).map(([valor, rotulo]) => (
              <option key={valor} value={valor}>
                {rotulo}
              </option>
            ))}
          </select>
        </label>
        {novo.discount_type !== 'free_shipping' && (
          <label>
            {novo.discount_type === 'percentage' ? 'Desconto (%)' : 'Desconto (R$)'}
            <input required type="number" min="0.01" step="0.01" {...campo('discount_value')} />
          </label>
        )}
        {novo.discount_type === 'percentage' && (
          <label>
            Desconto máximo em R$ (opcional)
            <input type="number" min="0" step="0.01" {...campo('max_discount_value')} />
          </label>
        )}
        <label>
          Compra mínima em R$ (opcional)
          <input type="number" min="0" step="0.01" {...campo('minimum_purchase_value')} />
        </label>
        <label>
          Limite total de usos (vazio = sem limite)
          <input type="number" min="1" {...campo('usage_limit')} />
        </label>
        <label>
          Usos por cliente (vazio = sem limite)
          <input type="number" min="1" {...campo('usage_limit_per_user')} />
        </label>
        <label>
          Válido até (opcional)
          <input type="date" {...campo('end_date')} />
        </label>
        <Mensagem texto={erro} />
        <Mensagem tipo="sucesso" texto={sucesso} />
        <button type="submit">Criar cupom</button>
      </form>

      <table className="tabela">
        <thead>
          <tr>
            <th>Código</th>
            <th>Desconto</th>
            <th>Usos</th>
            <th>Validade</th>
            <th>Situação</th>
          </tr>
        </thead>
        <tbody>
          {cupons.map((c) => (
            <tr key={c.id}>
              <td>
                <strong>{c.code}</strong>
                {c.description && <div>{c.description}</div>}
              </td>
              <td>
                {c.discount_type === 'percentage' && `${Number(c.discount_value)}%`}
                {c.discount_type === 'fixed' && formatarPreco(c.discount_value)}
                {c.discount_type === 'free_shipping' && 'Frete grátis'}
                {c.minimum_purchase_value && ` (acima de ${formatarPreco(c.minimum_purchase_value)})`}
              </td>
              <td>
                {c.usage_count}
                {c.usage_limit !== null && ` de ${c.usage_limit}`}
              </td>
              <td>{c.end_date ? new Date(c.end_date).toLocaleDateString('pt-BR') : 'Sem prazo'}</td>
              <td>
                <button type="button" className="secundario" onClick={() => alternar(c)}>
                  {c.is_active ? 'Ativo (desativar)' : 'Inativo (ativar)'}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {cupons.length === 0 && <p>Nenhum cupom ainda.</p>}
    </div>
  );
}

// Variação em relação ao período anterior. Seta + texto: a direção nunca depende só da cor.
function Variacao({ atual, anterior }: { atual: number; anterior: number }) {
  if (anterior === 0) return <span className="variacao">sem dados do período anterior</span>;
  const pct = ((atual - anterior) / anterior) * 100;
  const sentido = pct > 0 ? 'sobe' : pct < 0 ? 'desce' : 'igual';
  const seta = pct > 0 ? '▲' : pct < 0 ? '▼' : '■';
  return (
    <span className={`variacao ${sentido}`}>
      {seta} {pct > 0 ? '+' : ''}
      {pct.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}% vs. anterior
    </span>
  );
}

function Indicador({ rotulo, valor, children }: { rotulo: string; valor: string; children?: React.ReactNode }) {
  return (
    <div className="indicador">
      <span className="rotulo">{rotulo}</span>
      <strong className="valor">{valor}</strong>
      {children}
    </div>
  );
}

function AbaResumo() {
  const [dias, setDias] = useState(30);
  const [resumo, setResumo] = useState<SalesSummary | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    setErro(null);
    ordersApi
      .summary(dias)
      .then(setResumo)
      .catch((e) => setErro((e as Error).message));
  }, [dias]);

  if (erro) return <Mensagem texto={erro} />;
  if (!resumo) return <p>Carregando...</p>;

  return (
    <div className="painel-resumo">
      <BotaoImprimir titulo={`Resumo da loja - últimos ${dias} dias`} />
      <p className="so-impressao">
        Resumo dos últimos {dias} dias · gerado em {new Date().toLocaleString('pt-BR')}
      </p>
      <label className="periodo">
        Período
        <select value={dias} onChange={(e) => setDias(Number(e.target.value))}>
          <option value={7}>Últimos 7 dias</option>
          <option value={30}>Últimos 30 dias</option>
          <option value={90}>Últimos 90 dias</option>
          <option value={365}>Últimos 12 meses</option>
        </select>
      </label>

      <div className="indicadores">
        <Indicador rotulo="Vendas" valor={formatarPreco(resumo.receita)}>
          <Variacao atual={Number(resumo.receita)} anterior={Number(resumo.receita_anterior)} />
        </Indicador>
        <Indicador rotulo="Pedidos pagos" valor={resumo.pedidos.toLocaleString('pt-BR')}>
          <Variacao atual={resumo.pedidos} anterior={resumo.pedidos_anterior} />
        </Indicador>
        <Indicador rotulo="Ticket médio" valor={formatarPreco(resumo.ticket_medio)} />
        <Indicador rotulo="A enviar" valor={resumo.a_enviar.toLocaleString('pt-BR')}>
          <span className="variacao">pagos e ainda não enviados</span>
        </Indicador>
        <Indicador rotulo="Aguardando pagamento" valor={resumo.aguardando_pagamento.toLocaleString('pt-BR')} />
      </div>

      {(resumo.producao_atrasada ?? []).length > 0 && (
        <section className="alerta-contas" role="status">
          <strong>Produção atrasada:</strong>{' '}
          {(resumo.producao_atrasada ?? []).map((o) => `#${o.id} ${o.peca} (${o.dias} dia(s))`).join(' · ')}
        </section>
      )}

      {resumo.serie && <GraficoVendas pontos={resumo.serie.pontos} mensal={resumo.serie.granularidade === 'mes'} />}

      {resumo.meta_do_mes && (
        <section className="meta-vendas" aria-label="Meta de vendas do mês">
          <div className="meta-texto">
            <strong>Meta do mês: {resumo.meta_do_mes.percentual.toLocaleString('pt-BR')}%</strong>
            <span>
              {formatarPreco(resumo.meta_do_mes.vendido)} de {formatarPreco(resumo.meta_do_mes.meta)}
            </span>
          </div>
          <div className="meta-trilho" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.min(resumo.meta_do_mes.percentual, 100)}>
            <div className="meta-preenchido" style={{ width: `${Math.min(resumo.meta_do_mes.percentual, 100)}%` }} />
          </div>
        </section>
      )}

      <div className="resumo-tabelas">
        <section>
          <h2>Mais vendidos</h2>
          {resumo.mais_vendidos.length === 0 ? (
            <p>Nenhuma venda no período.</p>
          ) : (
            <table className="tabela">
              <thead>
                <tr>
                  <th>Produto</th>
                  <th className="numero">Unidades</th>
                  <th className="numero">Receita</th>
                </tr>
              </thead>
              <tbody>
                {resumo.mais_vendidos.map((m) => (
                  <tr key={m.produto}>
                    <td>{m.produto}</td>
                    <td className="numero">{m.quantidade}</td>
                    <td className="numero">{formatarPreco(m.receita)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section>
          <h2>Estoque baixo</h2>
          {resumo.estoque_baixo.length === 0 ? (
            <p>Nenhum produto no estoque mínimo.</p>
          ) : (
            <table className="tabela">
              <thead>
                <tr>
                  <th>Produto</th>
                  <th className="numero">Disponível</th>
                  <th className="numero">Mínimo</th>
                </tr>
              </thead>
              <tbody>
                {resumo.estoque_baixo.map((e) => (
                  <tr key={e.produto}>
                    <td>{e.produto}</td>
                    <td className="numero">{e.disponivel}</td>
                    <td className="numero">{e.minimo}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section>
          <h2>Parados há {resumo.parados.dias} dias</h2>
          {resumo.parados.produtos.length === 0 ? (
            <p>Nenhum produto parado com estoque.</p>
          ) : (
            <table className="tabela">
              <thead>
                <tr>
                  <th>Produto (sem vendas no período)</th>
                  <th className="numero">Em estoque</th>
                </tr>
              </thead>
              <tbody>
                {resumo.parados.produtos.map((p) => (
                  <tr key={p.produto}>
                    <td>{p.produto}</td>
                    <td className="numero">{p.disponivel}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </div>
  );
}

// Moderação: publique ou recuse. Recuse só conteúdo ofensivo, dados pessoais ou spam;
// esconder críticas engana o consumidor (CDC art. 37). Responder publicamente é melhor.
function AbaAvaliacoes() {
  const [filtro, setFiltro] = useState<'pending' | 'approved' | 'rejected'>('pending');
  const [avaliacoes, setAvaliacoes] = useState<StaffReview[]>([]);
  const [respostas, setRespostas] = useState<Record<number, string>>({});
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(() => {
    reviewsApi
      .moderacao(filtro)
      .then(setAvaliacoes)
      .catch((e) => setErro((e as Error).message));
  }, [filtro]);
  useEffect(carregar, [carregar]);

  const moderar = async (a: StaffReview, status: 'approved' | 'rejected') => {
    setErro(null);
    try {
      await reviewsApi.moderar(a.id, status, respostas[a.id] ?? a.store_reply);
      carregar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <div>
      <p>
        Recuse apenas avaliações ofensivas, com dados pessoais ou spam. Críticas devem ser publicadas: responda
        publicamente mostrando como a loja resolveu.
      </p>
      <select value={filtro} onChange={(e) => setFiltro(e.target.value as typeof filtro)} aria-label="Filtrar">
        <option value="pending">Aguardando moderação</option>
        <option value="approved">Publicadas</option>
        <option value="rejected">Recusadas</option>
      </select>
      <Mensagem texto={erro} />
      {avaliacoes.length === 0 && <p>Nenhuma avaliação aqui.</p>}
      <ul className="avaliacoes">
        {avaliacoes.map((a) => (
          <li key={a.id}>
            <strong>{a.product_name}</strong> · <Estrelas nota={a.rating} /> {a.title && <strong>{a.title}</strong>}
            {a.comment && <p>{a.comment}</p>}
            <small>
              {a.author} · pedido #{a.order} · {new Date(a.created_at).toLocaleDateString('pt-BR')}
            </small>
            <label className="resposta">
              Resposta pública da loja (opcional)
              <textarea
                rows={2}
                maxLength={1000}
                value={respostas[a.id] ?? a.store_reply}
                onChange={(e) => setRespostas({ ...respostas, [a.id]: e.target.value })}
              />
            </label>
            <div className="acoes">
              <button type="button" onClick={() => moderar(a, 'approved')}>
                {a.status === 'approved' ? 'Salvar resposta' : 'Publicar'}
              </button>
              {a.status !== 'rejected' && (
                <button type="button" className="secundario" onClick={() => moderar(a, 'rejected')}>
                  Recusar
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
