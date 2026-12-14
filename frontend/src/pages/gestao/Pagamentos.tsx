import { FormEvent, useCallback, useEffect, useState } from 'react';

import BotaoImprimir from '../../components/BotaoImprimir';
import Indicador from '../../components/Indicador';
import Mensagem from '../../components/Mensagem';
import { formatarPreco, nfeApi, paymentsManageApi, STATUS_NFE } from '../../services/api';
import { NotaFiscalGestao, PagamentoGestao } from '../../types';

// Pagamentos e notas fiscais (RF074 e RF076). Cada tentativa de pagamento aparece separada:
// várias recusas seguidas no mesmo pedido podem ser alguém testando cartões roubados.

const STATUS_PAGAMENTO: Record<string, string> = {
  approved: 'Aprovado',
  pending: 'Pendente',
  in_process: 'Em análise',
  rejected: 'Recusado',
  cancelled: 'Cancelado',
  refunded: 'Estornado',
  charged_back: 'Contestado',
};

export default function Pagamentos() {
  const [indicadores, setIndicadores] = useState<Awaited<ReturnType<typeof paymentsManageApi.indicadores>> | null>(null);
  const [pagamentos, setPagamentos] = useState<PagamentoGestao[]>([]);
  const [notas, setNotas] = useState<NotaFiscalGestao[]>([]);
  const [filtros, setFiltros] = useState({ search: '', status: '', suspicious: false });
  const [buscaNota, setBuscaNota] = useState({ search: '', status: '' });
  const [tentativas, setTentativas] = useState<{ pedido: number; lista: PagamentoGestao[] } | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    Promise.all([
      paymentsManageApi.indicadores(),
      paymentsManageApi.listar({
        search: filtros.search || undefined,
        status: filtros.status || undefined,
        suspicious: filtros.suspicious ? '1' : undefined,
      }),
      paymentsManageApi.notas({ search: buscaNota.search || undefined, status: buscaNota.status || undefined }),
    ])
      .then(([i, p, n]) => {
        setIndicadores(i);
        setPagamentos(p.results);
        setNotas(n.results);
      })
      .catch((e) => setErro((e as Error).message));
    // os filtros de texto são aplicados ao enviar o formulário
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filtros.status, filtros.suspicious, buscaNota.status]);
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

  const conciliar = () =>
    executar(async () => {
      const r = await paymentsManageApi.conciliar();
      setAviso(`Conciliação feita: ${r.atualizados} pagamento(s) atualizado(s) com o Mercado Pago.`);
    }, 'Conciliação feita.');

  const cancelarNota = (n: NotaFiscalGestao) => {
    const justificativa = window.prompt('Motivo do cancelamento da NF-e (mínimo de 15 caracteres):');
    if (justificativa) executar(() => nfeApi.cancel(n.id, justificativa), 'Pedido de cancelamento enviado.');
  };

  return (
    <div className="gestao">
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      <BotaoImprimir titulo="Pagamentos e notas fiscais" />
      {indicadores && (
        <div className="indicadores">
          <Indicador rotulo="Aprovado em 30 dias" valor={formatarPreco(indicadores.aprovado)}>
            <span className="variacao">{indicadores.aprovados} pagamento(s)</span>
          </Indicador>
          <Indicador rotulo="Taxa de aprovação" valor={indicadores.taxa_aprovacao === null ? '—' : `${indicadores.taxa_aprovacao.toLocaleString('pt-BR')}%`}>
            <span className="variacao">{indicadores.recusados} recusa(s)</span>
          </Indicador>
          <Indicador rotulo="Estornado" valor={formatarPreco(indicadores.estornado)} />
          <Indicador rotulo="Pendentes" valor={String(indicadores.pendentes)}>
            <button type="button" className="link" onClick={conciliar}>
              Conciliar com o Mercado Pago
            </button>
          </Indicador>
          <Indicador rotulo="Pedidos suspeitos (24 h)" valor={String(indicadores.suspeitos)} />
        </div>
      )}

      <form
        className="filtros"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          carregar();
        }}
      >
        <input placeholder="Cliente, e-mail ou nº do pedido" value={filtros.search} onChange={(e) => setFiltros({ ...filtros, search: e.target.value })} />
        <select aria-label="Status do pagamento" value={filtros.status} onChange={(e) => setFiltros({ ...filtros, status: e.target.value })}>
          <option value="">Todos os status</option>
          {Object.entries(STATUS_PAGAMENTO).map(([v, r]) => (
            <option key={v} value={v}>
              {r}
            </option>
          ))}
        </select>
        <label className="opcao">
          <input type="checkbox" checked={filtros.suspicious} onChange={(e) => setFiltros({ ...filtros, suspicious: e.target.checked })} /> Só suspeitos
        </label>
        <button type="submit">Buscar</button>
      </form>

      <table className="tabela">
        <thead>
          <tr>
            <th>Data</th>
            <th>Pedido</th>
            <th>Cliente</th>
            <th>Forma</th>
            <th className="numero">Valor</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {pagamentos.map((p) => (
            <tr key={p.id} className={p.suspeita ? 'alerta' : ''}>
              <td>{new Date(p.data).toLocaleString('pt-BR')}</td>
              <td>
                <button type="button" className="link" onClick={() => paymentsManageApi.tentativas(p.pedido).then((lista) => setTentativas({ pedido: p.pedido, lista }))}>
                  #{p.pedido}
                </button>
              </td>
              <td>{p.cliente}</td>
              <td>
                {p.forma}
                {p.parcelas && p.parcelas > 1 && ` (${p.parcelas}x)`}
                {p.canal === 'balcao' && <div className="detalhe">balcão</div>}
              </td>
              <td className="numero">{formatarPreco(p.valor)}</td>
              <td>
                {STATUS_PAGAMENTO[p.status] ?? p.status}
                {p.detalhe && <div className="detalhe">{p.detalhe}</div>}
                {p.suspeita && <div className="detalhe">⚠ {p.suspeita}</div>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {pagamentos.length === 0 && <p>Nenhum pagamento encontrado.</p>}

      {tentativas && (
        <section className="caixa-gestao">
          <h2>Tentativas do pedido #{tentativas.pedido}</h2>
          <ol>
            {tentativas.lista.map((t) => (
              <li key={t.id}>
                {new Date(t.data).toLocaleString('pt-BR')} · {t.forma} · {formatarPreco(t.valor)} ·{' '}
                <strong>{STATUS_PAGAMENTO[t.status] ?? t.status}</strong>
                {t.detalhe && ` (${t.detalhe})`}
              </li>
            ))}
          </ol>
          <button type="button" className="link" onClick={() => setTentativas(null)}>
            Fechar
          </button>
        </section>
      )}

      <h2>Notas fiscais</h2>
      <form
        className="filtros"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          carregar();
        }}
      >
        <input placeholder="Cliente, nº da nota ou do pedido" value={buscaNota.search} onChange={(e) => setBuscaNota({ ...buscaNota, search: e.target.value })} />
        <select aria-label="Status da nota" value={buscaNota.status} onChange={(e) => setBuscaNota({ ...buscaNota, status: e.target.value })}>
          <option value="">Todos os status</option>
          {Object.entries(STATUS_NFE).map(([v, r]) => (
            <option key={v} value={v}>
              {r}
            </option>
          ))}
        </select>
        <button type="submit">Buscar</button>
      </form>
      <table className="tabela">
        <thead>
          <tr>
            <th>Data</th>
            <th>Pedido</th>
            <th>Cliente</th>
            <th>Nota</th>
            <th className="numero">Valor</th>
            <th>Status</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {notas.map((n) => (
            <tr key={n.id} className={n.status.startsWith('erro') ? 'alerta' : ''}>
              <td>{new Date(n.data).toLocaleDateString('pt-BR')}</td>
              <td>#{n.pedido}</td>
              <td>{n.cliente}</td>
              <td>{n.numero ? `${n.numero}${n.serie ? `/${n.serie}` : ''}` : '—'}</td>
              <td className="numero">{formatarPreco(n.valor)}</td>
              <td>
                {STATUS_NFE[n.status] ?? n.status}
                {n.motivo_rejeicao && <div className="detalhe">{n.motivo_rejeicao}</div>}
              </td>
              <td>
                {n.danfe_url && (
                  <a href={n.danfe_url} target="_blank" rel="noreferrer" className="link-whats">
                    DANFE
                  </a>
                )}
                {n.xml_url && (
                  <a href={n.xml_url} target="_blank" rel="noreferrer" className="link-whats">
                    XML
                  </a>
                )}
                {n.status === 'processando_autorizacao' && (
                  <button type="button" className="link" onClick={() => executar(() => nfeApi.refresh(n.id), 'Status da nota atualizado.')}>
                    Atualizar
                  </button>
                )}
                {n.status === 'autorizado' && (
                  <button type="button" className="link" onClick={() => cancelarNota(n)}>
                    Cancelar
                  </button>
                )}
                {n.status.startsWith('erro') && n.pedido_status === 'payment_confirmed' && (
                  <button type="button" className="link" onClick={() => executar(() => nfeApi.emit(n.pedido), 'Nota reenviada para a SEFAZ.')}>
                    Reemitir
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {notas.length === 0 && <p>Nenhuma nota encontrada.</p>}
    </div>
  );
}
