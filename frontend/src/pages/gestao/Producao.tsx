import { FormEvent, useCallback, useEffect, useState } from 'react';

import Indicador from '../../components/Indicador';
import Mensagem from '../../components/Mensagem';
import { catalogApi, productionApi } from '../../services/api';
import { OrdemProducao, Product } from '../../types';

// Produção própria (RF069 a RF071). Ao concluir, a peça pronta entra no estoque e a
// matéria-prima usada sai. "Atrasado" é calculado sozinho a partir do prazo.

const NOVA = { variant: '', quantity: '1', due_date: '', responsible: '', etapas: '', material: '', porUnidade: '1', notes: '' };

export default function Producao() {
  const [dias, setDias] = useState(30);
  const [indicadores, setIndicadores] = useState<{ em_andamento: number; atrasadas: number; concluidas: number; pecas_produzidas: number } | null>(null);
  const [ordens, setOrdens] = useState<OrdemProducao[]>([]);
  const [filtro, setFiltro] = useState('open');
  const [produtos, setProdutos] = useState<Product[]>([]);
  const [equipe, setEquipe] = useState<{ id: number; nome: string }[]>([]);
  const [tempos, setTempos] = useState<{ product: number; product_name: string; days: number }[]>([]);
  const [nova, setNova] = useState(NOVA);
  const [tempo, setTempo] = useState({ product: '', days: '' });
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    Promise.all([productionApi.indicadores(dias), productionApi.ordens(filtro), catalogApi.products(), productionApi.equipe(), productionApi.tempos()])
      .then(([i, o, p, e, t]) => {
        setIndicadores(i);
        setOrdens(o.results);
        setProdutos(p.results);
        setEquipe(e);
        setTempos(t);
      })
      .catch((e) => setErro((e as Error).message));
  }, [dias, filtro]);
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
    executar(async () => {
      await productionApi.criar({
        variant: Number(nova.variant),
        quantity: Number(nova.quantity),
        due_date: nova.due_date || null,
        responsible: nova.responsible ? Number(nova.responsible) : null,
        // "Corte, Costura, Acabamento" vira três etapas, nessa ordem
        stages: nova.etapas
          .split(',')
          .map((n) => n.trim())
          .filter(Boolean)
          .map((name) => ({ name })),
        materials: nova.material ? [{ variant: Number(nova.material), quantity_per_unit: Number(nova.porUnidade) }] : [],
        notes: nova.notes,
      });
      setNova(NOVA);
    }, 'Ordem de produção criada.');
  };

  const concluir = (o: OrdemProducao) => {
    const resposta = window.prompt(`Quantas peças de "${o.product_name}" ficaram prontas? (planejado: ${o.quantity})`, String(o.quantity));
    if (resposta === null) return;
    executar(() => productionApi.concluir(o.id, Math.max(0, Number(resposta) || 0)), 'Produção concluída: estoque atualizado.');
  };

  const variantes = produtos.flatMap((p) => p.variants.map((v) => ({ id: v.id, nome: [p.name, v.color, v.size].filter(Boolean).join(' / ') })));
  const dataBR = (iso: string) => iso.split('-').reverse().join('/');
  const atrasadas = ordens.filter((o) => o.atrasada);

  return (
    <div className="gestao">
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      {indicadores && (
        <>
          <label className="periodo">
            Período{' '}
            <select value={dias} onChange={(e) => setDias(Number(e.target.value))}>
              <option value={1}>Hoje</option>
              <option value={30}>30 dias</option>
              <option value={90}>90 dias</option>
            </select>
          </label>
          <div className="indicadores">
            <Indicador rotulo="Em andamento" valor={String(indicadores.em_andamento)} />
            <Indicador rotulo="Atrasadas" valor={String(indicadores.atrasadas)} />
            <Indicador rotulo="Concluídas no período" valor={String(indicadores.concluidas)} />
            <Indicador rotulo="Peças produzidas" valor={String(indicadores.pecas_produzidas)} />
          </div>
        </>
      )}

      {atrasadas.length > 0 && (
        <section className="alerta-contas" role="status">
          <h2>Produção atrasada</h2>
          <ul>
            {atrasadas.map((o) => (
              <li key={o.id}>
                ⚠ #{o.id} · {o.product_name} · {o.quantity} peça(s) · {o.dias_de_atraso} dia(s) de atraso
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="barra-gestao">
        <h2>Ordens de produção</h2>
        <select value={filtro} onChange={(e) => setFiltro(e.target.value)} aria-label="Filtrar ordens">
          <option value="open">Abertas</option>
          <option value="done">Concluídas</option>
          <option value="canceled">Canceladas</option>
        </select>
      </div>
      <table className="tabela">
        <thead>
          <tr>
            <th>#</th>
            <th>Peça</th>
            <th>Prazo</th>
            <th>Etapas</th>
            <th>Status</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {ordens.map((o) => (
            <tr key={o.id} className={o.atrasada ? 'alerta' : ''}>
              <td>{o.id}</td>
              <td>
                {o.quantity}x {o.product_name}
                <div className="detalhe">
                  {o.responsible_name ? `Responsável: ${o.responsible_name}` : 'Sem responsável'}
                  {o.materiais.length > 0 && ` · usa ${o.materiais.map((m) => `${m.por_unidade} ${m.produto}`).join(', ')} por peça`}
                  {o.produced_quantity !== null && ` · produzidas: ${o.produced_quantity} por ${o.finished_by_name}`}
                </div>
              </td>
              <td>{dataBR(o.due_date)}</td>
              <td>
                {o.etapas.map((e) => (
                  <div key={e.id}>
                    {e.done_at ? '✔' : '○'} {e.name}
                    {e.done_by_name && <span className="detalhe"> ({e.done_by_name})</span>}
                    {!e.done_at && o.status === 'in_progress' && (
                      <>
                        {' '}
                        <button type="button" className="link" onClick={() => executar(() => productionApi.concluirEtapa(e.id), `Etapa "${e.name}" concluída.`)}>
                          concluir
                        </button>
                      </>
                    )}
                  </div>
                ))}
              </td>
              <td>{o.status_display}</td>
              <td>
                {o.status === 'waiting' && (
                  <button type="button" className="secundario" onClick={() => executar(() => productionApi.iniciar(o.id), 'Produção iniciada.')}>
                    Iniciar
                  </button>
                )}
                {['waiting', 'in_progress'].includes(o.status) && (
                  <>
                    <button type="button" className="link" onClick={() => concluir(o)}>
                      Concluir
                    </button>
                    <button
                      type="button"
                      className="link"
                      onClick={() => window.confirm(`Cancelar a ordem #${o.id}?`) && executar(() => productionApi.cancelar(o.id), 'Ordem cancelada.')}
                    >
                      Cancelar
                    </button>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {ordens.length === 0 && <p>Nenhuma ordem nesta lista.</p>}

      <div className="duas-colunas">
        <form className="formulario-linha" onSubmit={criar}>
          <h2>Nova ordem de produção</h2>
          <label className="largo">
            Peça
            <select required value={nova.variant} onChange={(e) => setNova({ ...nova, variant: e.target.value })}>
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
            <input required type="number" min="1" value={nova.quantity} onChange={(e) => setNova({ ...nova, quantity: e.target.value })} />
          </label>
          <label>
            Prazo (vazio = tempo médio)
            <input type="date" value={nova.due_date} onChange={(e) => setNova({ ...nova, due_date: e.target.value })} />
          </label>
          <label>
            Responsável
            <select value={nova.responsible} onChange={(e) => setNova({ ...nova, responsible: e.target.value })}>
              <option value="">—</option>
              {equipe.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nome}
                </option>
              ))}
            </select>
          </label>
          <label className="largo">
            Etapas (separadas por vírgula, opcional)
            <input placeholder="Corte, Costura, Acabamento" value={nova.etapas} onChange={(e) => setNova({ ...nova, etapas: e.target.value })} />
          </label>
          <label className="largo">
            Matéria-prima (opcional)
            <select value={nova.material} onChange={(e) => setNova({ ...nova, material: e.target.value })}>
              <option value="">Nenhuma</option>
              {variantes.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.nome}
                </option>
              ))}
            </select>
          </label>
          {nova.material && (
            <label>
              Quantidade por peça
              <input type="number" min="1" value={nova.porUnidade} onChange={(e) => setNova({ ...nova, porUnidade: e.target.value })} />
            </label>
          )}
          <button type="submit">Criar ordem</button>
        </form>

        <section className="caixa-gestao">
          <h2>Tempo médio de produção</h2>
          <ul className="lista-simples">
            {tempos.map((t) => (
              <li key={t.product}>
                {t.product_name}: {t.days} dia(s)
              </li>
            ))}
            {tempos.length === 0 && <li className="detalhe">Nenhum tempo cadastrado (o prazo padrão é 7 dias).</li>}
          </ul>
          <form
            className="formulario-linha"
            onSubmit={(e) => {
              e.preventDefault();
              executar(() => productionApi.definirTempo(Number(tempo.product), Number(tempo.days)), 'Tempo de produção salvo.');
            }}
          >
            <label className="largo">
              Produto
              <select required value={tempo.product} onChange={(e) => setTempo({ ...tempo, product: e.target.value })}>
                <option value="">Escolha...</option>
                {produtos.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Dias
              <input required type="number" min="1" value={tempo.days} onChange={(e) => setTempo({ ...tempo, days: e.target.value })} />
            </label>
            <button type="submit" className="secundario">
              Salvar
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
