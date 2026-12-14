import { FormEvent, useCallback, useEffect, useState } from 'react';

import Mensagem from '../../components/Mensagem';
import { catalogApi, formatarPreco, purchasesApi } from '../../services/api';
import { Compra, Fornecedor, FornecedorDetalhe, Product, StatusCompra, SugestaoCompra } from '../../types';

// Fornecedores e compras (RF068). A negociação acontece no WhatsApp; aqui fica o registro.
// Ao FINALIZAR uma compra, a quantidade recebida entra no estoque e vira conta a pagar.

const PROXIMA: Partial<Record<StatusCompra, { status: StatusCompra; rotulo: string }>> = {
  pending: { status: 'confirmed', rotulo: 'Fornecedor confirmou' },
  confirmed: { status: 'shipped', rotulo: 'Saiu para entrega' },
  shipped: { status: 'delivered', rotulo: 'Chegou' },
  delivered: { status: 'finished', rotulo: 'Conferir e finalizar' },
};

const FORNECEDOR_VAZIO = { name: '', whatsapp: '', email: '', document: '', address: '', declared_lead_time_days: '' };

export default function Compras() {
  const [fornecedores, setFornecedores] = useState<Fornecedor[]>([]);
  const [compras, setCompras] = useState<Compra[]>([]);
  const [alertas, setAlertas] = useState<Compra[]>([]);
  const [sugestoes, setSugestoes] = useState<SugestaoCompra[]>([]);
  const [produtos, setProdutos] = useState<Product[]>([]);
  const [detalhe, setDetalhe] = useState<FornecedorDetalhe | null>(null);
  const [novoFornecedor, setNovoFornecedor] = useState(FORNECEDOR_VAZIO);
  const [pedido, setPedido] = useState({ supplier: '', variant: '', quantity: '1', unit_cost: '', notes: '' });
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    Promise.all([
      purchasesApi.fornecedores(),
      purchasesApi.compras(),
      purchasesApi.alertas(),
      purchasesApi.sugestoes(),
      catalogApi.products(),
    ])
      .then(([f, c, a, s, p]) => {
        setFornecedores(f.results);
        setCompras(c.results);
        setAlertas(a);
        setSugestoes(s);
        setProdutos(p.results);
      })
      .catch((e) => setErro((e as Error).message));
  }, []);
  useEffect(carregar, [carregar]);

  const executar = async (acao: () => Promise<unknown>, sucesso: string) => {
    setErro(null);
    setAviso(null);
    try {
      await acao();
      setAviso(sucesso);
      carregar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const cadastrarFornecedor = (e: FormEvent) => {
    e.preventDefault();
    executar(async () => {
      await purchasesApi.criarFornecedor({
        ...novoFornecedor,
        declared_lead_time_days: novoFornecedor.declared_lead_time_days ? Number(novoFornecedor.declared_lead_time_days) : null,
      });
      setNovoFornecedor(FORNECEDOR_VAZIO);
    }, 'Fornecedor cadastrado.');
  };

  const solicitar = (e: FormEvent) => {
    e.preventDefault();
    executar(async () => {
      const compra = await purchasesApi.solicitar({
        supplier: Number(pedido.supplier),
        items: [{ variant: Number(pedido.variant), quantity: Number(pedido.quantity), unit_cost: pedido.unit_cost || undefined }],
        notes: pedido.notes,
      });
      // Abre o WhatsApp com a mensagem pronta (o envio é feito pela própria loja)
      if (compra.whatsapp_url) window.open(compra.whatsapp_url, '_blank', 'noopener');
      setPedido({ supplier: '', variant: '', quantity: '1', unit_cost: '', notes: '' });
    }, 'Solicitação registrada como "Aguardando confirmação".');
  };

  const avancar = (compra: Compra) => {
    const proxima = PROXIMA[compra.status];
    if (!proxima) return;
    let recebidos: Record<string, number> | undefined;
    if (proxima.status === 'finished') {
      // RF068.3.1: confirmar a quantidade que realmente chegou, item a item
      recebidos = {};
      for (const item of compra.items) {
        const resposta = window.prompt(`Quantas unidades de "${item.product_name}" chegaram? (pedido: ${item.quantity})`, String(item.quantity));
        if (resposta === null) return;
        recebidos[String(item.id)] = Math.max(0, Number(resposta) || 0);
      }
    }
    executar(() => purchasesApi.avancar(compra.id, proxima.status, recebidos), `Compra #${compra.id}: ${proxima.rotulo.toLowerCase()}.`);
  };

  const variantes = produtos.flatMap((p) =>
    p.variants.map((v) => ({ id: v.id, nome: [p.name, v.color, v.size].filter(Boolean).join(' / ') })),
  );

  return (
    <div className="gestao">
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />

      {alertas.length > 0 && (
        <section className="alerta-contas" role="status">
          <h2>Solicitações sem resposta há mais de 24 h</h2>
          <ul>
            {alertas.map((c) => (
              <li key={c.id}>
                Compra #{c.id} · {c.supplier_name} · atualize o status quando o fornecedor responder
              </li>
            ))}
          </ul>
        </section>
      )}

      {sugestoes.length > 0 && (
        <section className="caixa-gestao">
          <h2>Sugestões de compra (estoque mínimo)</h2>
          <ul>
            {sugestoes.map((s) => (
              <li key={s.variant}>
                <strong>{s.produto}</strong>: {s.disponivel} disponível(is), mínimo {s.minimo}
                {s.fornecedores[0] ? (
                  <>
                    {' '}
                    · {s.fornecedores[0].nome}{' '}
                    <button
                      type="button"
                      className="link"
                      onClick={() =>
                        setPedido({
                          supplier: String(s.fornecedores[0].id),
                          variant: String(s.variant),
                          quantity: String(Math.max(s.minimo * 2 - s.disponivel, 1)),
                          unit_cost: s.fornecedores[0].custo ?? '',
                          notes: '',
                        })
                      }
                    >
                      Preparar pedido
                    </button>
                  </>
                ) : (
                  ' · nenhum fornecedor vinculado'
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      <form className="formulario-linha" onSubmit={solicitar}>
        <h2>Nova solicitação de compra</h2>
        <label>
          Fornecedor
          <select required value={pedido.supplier} onChange={(e) => setPedido({ ...pedido, supplier: e.target.value })}>
            <option value="">Escolha...</option>
            {fornecedores.filter((f) => f.is_active).map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </label>
        <label className="largo">
          Produto
          <select required value={pedido.variant} onChange={(e) => setPedido({ ...pedido, variant: e.target.value })}>
            <option value="">Escolha...</option>
            {variantes.map((v) => (
              <option key={v.id} value={v.id}>
                {v.nome}
              </option>
            ))}
          </select>
        </label>
        <label>
          Quantidade
          <input required type="number" min="1" value={pedido.quantity} onChange={(e) => setPedido({ ...pedido, quantity: e.target.value })} />
        </label>
        <label>
          Custo unitário (R$)
          <input type="number" min="0" step="0.01" value={pedido.unit_cost} onChange={(e) => setPedido({ ...pedido, unit_cost: e.target.value })} />
        </label>
        <label className="largo">
          Observações
          <input value={pedido.notes} onChange={(e) => setPedido({ ...pedido, notes: e.target.value })} />
        </label>
        <button type="submit">Registrar e abrir WhatsApp</button>
      </form>

      <h2>Solicitações</h2>
      <table className="tabela">
        <thead>
          <tr>
            <th>#</th>
            <th>Fornecedor</th>
            <th>Itens</th>
            <th>Status</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {compras.map((c) => (
            <tr key={c.id}>
              <td>{c.id}</td>
              <td>
                {c.supplier_name}
                <div className="detalhe">{new Date(c.requested_at).toLocaleDateString('pt-BR')} · {c.requested_by_name}</div>
              </td>
              <td>
                {c.items.map((i) => (
                  <div key={i.id}>
                    {i.quantity}x {i.product_name}
                    {i.variant_name && ` (${i.variant_name})`}
                    {i.received_quantity !== null && <span className="detalhe"> · recebido: {i.received_quantity}</span>}
                    {i.unit_cost && <span className="detalhe"> · {formatarPreco(i.unit_cost)} cada</span>}
                  </div>
                ))}
              </td>
              <td>{c.status_display}</td>
              <td>
                {PROXIMA[c.status] && (
                  <button type="button" className="secundario" onClick={() => avancar(c)}>
                    {PROXIMA[c.status]?.rotulo}
                  </button>
                )}
                {c.whatsapp_url && (
                  <a href={c.whatsapp_url} target="_blank" rel="noopener noreferrer" className="link-whats">
                    Reenviar no WhatsApp
                  </a>
                )}
                {!['finished', 'canceled'].includes(c.status) && (
                  <button
                    type="button"
                    className="link"
                    onClick={() => window.confirm(`Cancelar a compra #${c.id}?`) && executar(() => purchasesApi.avancar(c.id, 'canceled'), 'Compra cancelada.')}
                  >
                    Cancelar
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {compras.length === 0 && <p>Nenhuma solicitação ainda.</p>}

      <div className="duas-colunas">
        <form className="formulario-linha" onSubmit={cadastrarFornecedor}>
          <h2>Novo fornecedor</h2>
          <label className="largo">
            Nome
            <input required value={novoFornecedor.name} onChange={(e) => setNovoFornecedor({ ...novoFornecedor, name: e.target.value })} />
          </label>
          <label>
            WhatsApp
            <input type="tel" placeholder="(41) 99999-0000" value={novoFornecedor.whatsapp} onChange={(e) => setNovoFornecedor({ ...novoFornecedor, whatsapp: e.target.value })} />
          </label>
          <label>
            E-mail
            <input type="email" value={novoFornecedor.email} onChange={(e) => setNovoFornecedor({ ...novoFornecedor, email: e.target.value })} />
          </label>
          <label>
            CNPJ/CPF
            <input value={novoFornecedor.document} onChange={(e) => setNovoFornecedor({ ...novoFornecedor, document: e.target.value })} />
          </label>
          <label>
            Prazo informado (dias)
            <input type="number" min="0" value={novoFornecedor.declared_lead_time_days} onChange={(e) => setNovoFornecedor({ ...novoFornecedor, declared_lead_time_days: e.target.value })} />
          </label>
          <label className="largo">
            Endereço
            <input value={novoFornecedor.address} onChange={(e) => setNovoFornecedor({ ...novoFornecedor, address: e.target.value })} />
          </label>
          <button type="submit">Cadastrar</button>
        </form>

        <section className="caixa-gestao">
          <h2>Fornecedores</h2>
          <ul className="lista-simples">
            {fornecedores.map((f) => (
              <li key={f.id}>
                <button type="button" className="link" onClick={() => purchasesApi.fornecedor(f.id).then(setDetalhe).catch((e) => setErro(e.message))}>
                  {f.name}
                </button>
                {!f.is_active && <span className="detalhe"> (inativo)</span>}
              </li>
            ))}
          </ul>
          {detalhe && <DetalheFornecedor fornecedor={detalhe} produtos={produtos} aoMudar={(f) => setDetalhe(f)} />}
        </section>
      </div>
    </div>
  );
}

function DetalheFornecedor({
  fornecedor,
  produtos,
  aoMudar,
}: {
  fornecedor: FornecedorDetalhe;
  produtos: Product[];
  aoMudar: (f: FornecedorDetalhe) => void;
}) {
  const [produto, setProduto] = useState('');
  const [custo, setCusto] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const dias = (v: number | null) => (v === null ? '—' : `${v.toLocaleString('pt-BR')} dias`);

  const vincular = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await purchasesApi.vincularProduto(fornecedor.id, { product: Number(produto), unit_cost: custo || undefined, is_primary: true });
      aoMudar(await purchasesApi.fornecedor(fornecedor.id));
      setProduto('');
      setCusto('');
    } catch (err) {
      setErro((err as Error).message);
    }
  };

  return (
    <div className="detalhe-fornecedor">
      <h3>{fornecedor.name}</h3>
      <p>
        Prazo médio real: <strong>{dias(fornecedor.prazo_medio_solicitacao_dias)}</strong> da solicitação à finalização ·{' '}
        <strong>{dias(fornecedor.prazo_medio_entrega_dias)}</strong> de entrega ({fornecedor.compras_finalizadas} compra(s)
        finalizada(s)). Informado pelo fornecedor: {fornecedor.declared_lead_time_days ?? '—'} dias.
      </p>
      <p>
        Produtos:{' '}
        {fornecedor.products.length
          ? fornecedor.products.map((p) => `${p.product_name}${p.unit_cost ? ` (${formatarPreco(p.unit_cost)})` : ''}`).join(', ')
          : 'nenhum vinculado'}
      </p>
      <form className="formulario-linha" onSubmit={vincular}>
        <label className="largo">
          Vincular produto (fornecedor principal)
          <select required value={produto} onChange={(e) => setProduto(e.target.value)}>
            <option value="">Escolha...</option>
            {produtos.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Custo (R$)
          <input type="number" min="0" step="0.01" value={custo} onChange={(e) => setCusto(e.target.value)} />
        </label>
        <button type="submit" className="secundario">
          Vincular
        </button>
      </form>
      <Mensagem texto={erro} />
      <p className="detalhe">Últimas compras: {fornecedor.historico.length}</p>
    </div>
  );
}
