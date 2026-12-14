import { FormEvent, useCallback, useEffect, useState } from 'react';

import BotaoImprimir from '../../components/BotaoImprimir';
import Indicador from '../../components/Indicador';
import Mensagem from '../../components/Mensagem';
import { financeApi, formatarPreco } from '../../services/api';
import { CategoriaFinanceira, FluxoDeCaixa, Lancamento } from '../../types';

// Financeiro (RF066/RF067): fluxo de caixa do mês, contas a pagar e lançamentos.
// As vendas pagas entram sozinhas (e os reembolsos saem): aqui a loja lança o resto
// (aluguel, salários, fornecedores...).

const hoje = () => new Date().toISOString().slice(0, 10);
const mesAtual = () => hoje().slice(0, 7);

function limitesDoMes(mes: string) {
  const [ano, m] = mes.split('-').map(Number);
  const ultimo = new Date(ano, m, 0).getDate();
  return { inicio: `${mes}-01`, fim: `${mes}-${String(ultimo).padStart(2, '0')}` };
}

const SITUACAO: Record<Lancamento['status'], string> = { paid: 'Pago', open: 'Em aberto', overdue: 'Vencido' };
const dataBR = (iso: string) => iso.split('-').reverse().join('/');

const NOVO = { kind: 'expense' as 'income' | 'expense', category: '', description: '', amount: '', due_date: hoje(), pago: false };

export default function Financeiro() {
  const [mes, setMes] = useState(mesAtual());
  const [fluxo, setFluxo] = useState<FluxoDeCaixa | null>(null);
  const [lancamentos, setLancamentos] = useState<Lancamento[]>([]);
  const [proximas, setProximas] = useState<Lancamento[]>([]);
  const [categorias, setCategorias] = useState<CategoriaFinanceira[]>([]);
  const [novo, setNovo] = useState(NOVO);
  const [meta, setMeta] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const { inicio, fim } = limitesDoMes(mes);

  const carregar = useCallback(() => {
    Promise.all([
      financeApi.fluxo(inicio, fim),
      financeApi.lancamentos({ start: inicio, end: fim }),
      financeApi.proximas(),
      financeApi.categorias(),
      financeApi.meta(mes),
    ])
      .then(([f, l, p, c, m]) => {
        setMeta(m.amount ?? '');
        setFluxo(f);
        setLancamentos(l.results);
        setProximas(p);
        setCategorias(c);
      })
      .catch((e) => setErro((e as Error).message));
  }, [inicio, fim, mes]);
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

  const lancar = (evento: FormEvent) => {
    evento.preventDefault();
    executar(async () => {
      await financeApi.criar({
        kind: novo.kind,
        category: Number(novo.category),
        description: novo.description,
        amount: novo.amount,
        due_date: novo.due_date,
        paid_at: novo.pago ? novo.due_date : null,
      });
      setNovo({ ...NOVO, kind: novo.kind });
    }, 'Lançamento registrado.');
  };

  const categoriasDoTipo = categorias.filter((c) => c.kind === novo.kind && c.is_active);

  return (
    <div className="gestao">
      <div className="barra-gestao">
        <label className="periodo">
          Mês
          <input type="month" value={mes} onChange={(e) => e.target.value && setMes(e.target.value)} />
        </label>
        <form
          className="meta-form"
          onSubmit={(e) => {
            e.preventDefault();
            executar(() => financeApi.definirMeta(mes, meta), 'Meta de vendas salva (aparece no Resumo).');
          }}
        >
          <label className="periodo">
            Meta de vendas do mês (R$)
            <input type="number" min="0.01" step="0.01" value={meta} onChange={(e) => setMeta(e.target.value)} />
          </label>
          <button type="submit" className="secundario" disabled={!meta}>
            Salvar meta
          </button>
        </form>
        <BotaoImprimir titulo={`Financeiro ${mes}`} />
        <button type="button" className="secundario" onClick={() => financeApi.exportar(inicio, fim).catch((e) => setErro(e.message))}>
          Baixar relatório (CSV)
        </button>
      </div>
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />

      {fluxo && (
        <div className="indicadores">
          <Indicador rotulo="Saldo inicial" valor={formatarPreco(fluxo.saldo_inicial)} />
          <Indicador rotulo="Entradas" valor={formatarPreco(fluxo.entradas)} />
          <Indicador rotulo="Saídas" valor={formatarPreco(fluxo.saidas)} />
          <Indicador rotulo="Lucro líquido do mês" valor={formatarPreco(fluxo.lucro_liquido)}>
            <span className="variacao">entradas menos saídas pagas</span>
          </Indicador>
          <Indicador rotulo="Saldo final" valor={formatarPreco(fluxo.saldo_final)}>
            {Number(fluxo.a_pagar_em_aberto) > 0 && (
              <span className="variacao">{formatarPreco(fluxo.a_pagar_em_aberto)} a pagar em aberto</span>
            )}
          </Indicador>
        </div>
      )}

      {proximas.length > 0 && (
        <section className="alerta-contas" role="status">
          <h2>Contas vencidas ou a vencer em 7 dias</h2>
          <ul>
            {proximas.map((c) => (
              <li key={c.id}>
                <strong>{c.status === 'overdue' ? '⚠ Vencida' : 'Vence'} em {dataBR(c.due_date)}</strong> · {c.description} ·{' '}
                {formatarPreco(c.amount)}{' '}
                <button type="button" className="link" onClick={() => executar(() => financeApi.pagar(c.id), 'Conta marcada como paga.')}>
                  Marcar como paga
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <form className="formulario-linha" onSubmit={lancar}>
        <h2>Novo lançamento</h2>
        <label>
          Tipo
          <select value={novo.kind} onChange={(e) => setNovo({ ...novo, kind: e.target.value as 'income' | 'expense', category: '' })}>
            <option value="expense">Saída (despesa)</option>
            <option value="income">Entrada (receita)</option>
          </select>
        </label>
        <label>
          Categoria
          <select required value={novo.category} onChange={(e) => setNovo({ ...novo, category: e.target.value })}>
            <option value="">Escolha...</option>
            {categoriasDoTipo.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label className="largo">
          Descrição
          <input required maxLength={255} value={novo.description} onChange={(e) => setNovo({ ...novo, description: e.target.value })} />
        </label>
        <label>
          Valor (R$)
          <input required type="number" min="0.01" step="0.01" value={novo.amount} onChange={(e) => setNovo({ ...novo, amount: e.target.value })} />
        </label>
        <label>
          Vencimento
          <input required type="date" value={novo.due_date} onChange={(e) => setNovo({ ...novo, due_date: e.target.value })} />
        </label>
        <label className="opcao">
          <input type="checkbox" checked={novo.pago} onChange={(e) => setNovo({ ...novo, pago: e.target.checked })} />
          Já foi pago
        </label>
        <button type="submit">Lançar</button>
      </form>

      <table className="tabela">
        <thead>
          <tr>
            <th>Vencimento</th>
            <th>Descrição</th>
            <th>Categoria</th>
            <th className="numero">Valor</th>
            <th>Situação</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {lancamentos.map((l) => (
            <tr key={l.id} className={l.status === 'overdue' ? 'alerta' : ''}>
              <td>{dataBR(l.due_date)}</td>
              <td>
                {l.description}
                <div className="detalhe">por {l.created_by_name}</div>
              </td>
              <td>{l.category_name}</td>
              <td className="numero">
                {l.kind === 'expense' ? '− ' : '+ '}
                {formatarPreco(l.amount)}
              </td>
              <td>
                {SITUACAO[l.status]}
                {l.paid_at && <div className="detalhe">em {dataBR(l.paid_at)}</div>}
              </td>
              <td>
                {!l.paid_at && (
                  <button type="button" className="link" onClick={() => executar(() => financeApi.pagar(l.id), 'Marcado como pago.')}>
                    Pagar
                  </button>
                )}
                {!l.source && (
                  <button
                    type="button"
                    className="link"
                    onClick={() => window.confirm('Excluir este lançamento?') && executar(() => financeApi.excluir(l.id), 'Lançamento excluído.')}
                  >
                    Excluir
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {lancamentos.length === 0 && <p>Nenhum lançamento neste mês.</p>}
    </div>
  );
}
