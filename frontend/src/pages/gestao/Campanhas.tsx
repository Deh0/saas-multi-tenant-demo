import { FormEvent, useCallback, useEffect, useState } from 'react';

import Mensagem from '../../components/Mensagem';
import { campaignsApi, catalogApi, formatarPreco } from '../../services/api';
import { Campanha, Product } from '../../types';

// Campanhas (RF072): desconto automático, sem código, nos produtos ou coleções vinculados,
// durante o período. Se duas campanhas valem para o mesmo produto, vale o maior desconto.

const agoraLocal = (diasAFrente = 0) => {
  const d = new Date(Date.now() + diasAFrente * 86400000);
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
};
const NOVA = { name: '', description: '', discount_type: 'percentage', discount_value: '10', start_at: agoraLocal(), end_at: agoraLocal(7) };

export default function Campanhas() {
  const [campanhas, setCampanhas] = useState<Campanha[]>([]);
  const [produtos, setProdutos] = useState<Product[]>([]);
  const [colecoes, setColecoes] = useState<{ id: number; name: string }[]>([]);
  const [nova, setNova] = useState(NOVA);
  const [selecionados, setSelecionados] = useState<number[]>([]);
  const [colecoesSel, setColecoesSel] = useState<number[]>([]);
  const [detalhe, setDetalhe] = useState<Campanha | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    Promise.all([campaignsApi.listar(), catalogApi.products(), campaignsApi.colecoes()])
      .then(([c, p, col]) => {
        setCampanhas(c.results);
        setProdutos(p.results);
        setColecoes(col.results);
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

  const criar = (e: FormEvent) => {
    e.preventDefault();
    if (selecionados.length === 0 && colecoesSel.length === 0) {
      setErro('Escolha ao menos um produto ou coleção.');
      return;
    }
    executar(async () => {
      await campaignsApi.criar({
        ...nova,
        discount_type: nova.discount_type as Campanha['discount_type'],
        start_at: new Date(nova.start_at).toISOString(),
        end_at: new Date(nova.end_at).toISOString(),
        products: selecionados,
        collections: colecoesSel,
      });
      setNova(NOVA);
      setSelecionados([]);
      setColecoesSel([]);
    }, 'Campanha criada: o desconto aparece na vitrine durante o período.');
  };

  const alternar = (lista: number[], id: number, marcar: (v: number[]) => void) =>
    marcar(lista.includes(id) ? lista.filter((x) => x !== id) : [...lista, id]);

  return (
    <div className="gestao">
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      <table className="tabela">
        <thead>
          <tr>
            <th>Campanha</th>
            <th>Desconto</th>
            <th>Período</th>
            <th>Situação</th>
          </tr>
        </thead>
        <tbody>
          {campanhas.map((c) => (
            <tr key={c.id}>
              <td>
                <button type="button" className="link" onClick={() => campaignsApi.detalhe(c.id).then(setDetalhe)}>
                  {c.name}
                </button>
                <div className="detalhe">
                  {c.products.length} produto(s), {c.collections.length} coleção(ões)
                </div>
              </td>
              <td>{c.discount_type === 'percentage' ? `${Number(c.discount_value)}%` : `${formatarPreco(c.discount_value)} por unidade`}</td>
              <td>
                {new Date(c.start_at).toLocaleString('pt-BR')} até {new Date(c.end_at).toLocaleString('pt-BR')}
              </td>
              <td>
                {c.vigente ? <span className="selo">No ar</span> : c.is_active ? 'Agendada/encerrada' : 'Desativada'}{' '}
                <button
                  type="button"
                  className="link"
                  onClick={() => executar(() => campaignsApi.alterar(c.id, { is_active: !c.is_active }), c.is_active ? 'Campanha desativada.' : 'Campanha ativada.')}
                >
                  {c.is_active ? 'Desativar' : 'Ativar'}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {campanhas.length === 0 && <p>Nenhuma campanha ainda.</p>}

      {detalhe?.desempenho && (
        <section className="caixa-gestao">
          <h2>Desempenho: {detalhe.name}</h2>
          <p>
            {detalhe.desempenho.pedidos} pedido(s) · {detalhe.desempenho.unidades} unidade(s) · receita{' '}
            <strong>{formatarPreco(detalhe.desempenho.receita)}</strong>
          </p>
          <ul className="lista-simples">
            {detalhe.desempenho.mais_vendidos.map((m) => (
              <li key={m.produto}>
                {m.produto}: {m.quantidade}
              </li>
            ))}
          </ul>
        </section>
      )}

      <form className="formulario-linha" onSubmit={criar}>
        <h2>Nova campanha</h2>
        <label className="largo">
          Nome
          <input required value={nova.name} onChange={(e) => setNova({ ...nova, name: e.target.value })} placeholder="Black Friday" />
        </label>
        <label>
          Tipo
          <select value={nova.discount_type} onChange={(e) => setNova({ ...nova, discount_type: e.target.value })}>
            <option value="percentage">Porcentagem</option>
            <option value="fixed">Valor fixo por unidade</option>
          </select>
        </label>
        <label>
          Desconto
          <input required type="number" min="0.01" step="0.01" value={nova.discount_value} onChange={(e) => setNova({ ...nova, discount_value: e.target.value })} />
        </label>
        <label>
          Início
          <input required type="datetime-local" value={nova.start_at} onChange={(e) => setNova({ ...nova, start_at: e.target.value })} />
        </label>
        <label>
          Fim
          <input required type="datetime-local" value={nova.end_at} onChange={(e) => setNova({ ...nova, end_at: e.target.value })} />
        </label>
        <fieldset className="escolhas">
          <legend>Coleções</legend>
          {colecoes.map((c) => (
            <label key={c.id} className="opcao">
              <input type="checkbox" checked={colecoesSel.includes(c.id)} onChange={() => alternar(colecoesSel, c.id, setColecoesSel)} /> {c.name}
            </label>
          ))}
          {colecoes.length === 0 && <span className="detalhe">Nenhuma coleção cadastrada.</span>}
        </fieldset>
        <fieldset className="escolhas">
          <legend>Produtos</legend>
          {produtos.map((p) => (
            <label key={p.id} className="opcao">
              <input type="checkbox" checked={selecionados.includes(p.id)} onChange={() => alternar(selecionados, p.id, setSelecionados)} /> {p.name}
            </label>
          ))}
        </fieldset>
        <button type="submit">Criar campanha</button>
      </form>
    </div>
  );
}
