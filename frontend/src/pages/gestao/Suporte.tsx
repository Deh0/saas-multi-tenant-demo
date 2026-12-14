import { FormEvent, useCallback, useEffect, useState } from 'react';

import Mensagem from '../../components/Mensagem';
import { formatarPreco, supportApi } from '../../services/api';
import { Chamado } from '../../types';

// Suporte com a plataforma (RF080): cada chamado ganha um protocolo e a conversa fica
// registrada. Quando a equipe da plataforma responde, a loja recebe uma notificação.
export default function Suporte() {
  const [chamados, setChamados] = useState<Chamado[]>([]);
  const [busca, setBusca] = useState('');
  const [aberto, setAberto] = useState<Chamado | null>(null);
  const [novo, setNovo] = useState({ subject: '', category: 'duvida', text: '' });
  const [resposta, setResposta] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(
    (termo = '') =>
      supportApi
        .listar(termo)
        .then((d) => setChamados(d.results))
        .catch((e) => setErro((e as Error).message)),
    [],
  );
  useEffect(() => {
    carregar();
  }, [carregar]);

  const abrirDetalhe = (id: number) =>
    supportApi
      .detalhe(id)
      .then(setAberto)
      .catch((e) => setErro((e as Error).message));

  const executar = async (acao: () => Promise<unknown>, sucesso: string) => {
    setErro(null);
    setAviso(null);
    try {
      await acao();
      setAviso(sucesso);
      carregar(busca);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const criar = (e: FormEvent) => {
    e.preventDefault();
    executar(async () => {
      const c = await supportApi.abrir(novo);
      setNovo({ subject: '', category: 'duvida', text: '' });
      setAviso(`Chamado aberto com o protocolo ${c.protocol}.`);
      abrirDetalhe(c.id);
    }, 'Chamado aberto.');
  };

  return (
    <div className="gestao">
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      <div className="duas-colunas">
        <section>
          <form
            className="filtros"
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              carregar(busca);
            }}
          >
            <input placeholder="Protocolo ou assunto" value={busca} onChange={(e) => setBusca(e.target.value)} />
            <button type="submit">Buscar</button>
          </form>
          <table className="tabela">
            <tbody>
              {chamados.map((c) => (
                <tr key={c.id}>
                  <td>
                    <button type="button" className="link" onClick={() => abrirDetalhe(c.id)}>
                      {c.protocol}
                    </button>
                    <div>{c.subject}</div>
                    <div className="detalhe">
                      {c.category_display} · {c.opened_by_name} · {new Date(c.updated_at).toLocaleString('pt-BR')}
                    </div>
                  </td>
                  <td>{c.status === 'waiting_store' ? <span className="selo">Respondido</span> : c.status_display}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {chamados.length === 0 && <p>Nenhum chamado.</p>}

          <form className="formulario-linha" onSubmit={criar}>
            <h2>Novo chamado</h2>
            <label className="largo">
              Assunto
              <input required maxLength={150} value={novo.subject} onChange={(e) => setNovo({ ...novo, subject: e.target.value })} />
            </label>
            <label>
              Categoria
              <select value={novo.category} onChange={(e) => setNovo({ ...novo, category: e.target.value })}>
                <option value="duvida">Dúvida</option>
                <option value="problema">Problema / erro</option>
                <option value="financeiro">Financeiro / plano</option>
                <option value="sugestao">Sugestão</option>
                <option value="orcamento">Orçamento de funcionalidade nova</option>
              </select>
            </label>
            <label className="largo">
              Descreva
              <textarea required rows={4} maxLength={5000} value={novo.text} onChange={(e) => setNovo({ ...novo, text: e.target.value })} />
            </label>
            <p className="detalhe">Não envie senhas nem dados de cartão no chamado.</p>
            <button type="submit">Abrir chamado</button>
          </form>
        </section>

        {aberto && (
          <section className="caixa-gestao">
            <h2>
              {aberto.protocol}: {aberto.subject}
            </h2>
            <p className="detalhe">{aberto.status_display}</p>
            {aberto.category === 'orcamento' && (
              <div className="caixa-orcamento">
                {aberto.quote_status === 'requested' && <p>Aguardando o orçamento da plataforma.</p>}
                {aberto.quote_amount && (
                  <p>
                    Orçamento: <strong>{formatarPreco(aberto.quote_amount)}</strong>
                    {aberto.quote_days && ` · prazo estimado de ${aberto.quote_days} dias`}
                  </p>
                )}
                {aberto.quote_status === 'quoted' && (
                  <div className="acoes">
                    <button
                      type="button"
                      onClick={() =>
                        window.confirm('Aceitar o orçamento? O valor entra como conta a pagar no Financeiro.') &&
                        executar(async () => {
                          await supportApi.decidirOrcamento(aberto.id, true);
                          await abrirDetalhe(aberto.id);
                        }, 'Orçamento aceito: a conta a pagar foi criada no Financeiro.')
                      }
                    >
                      Aceitar orçamento
                    </button>
                    <button
                      type="button"
                      className="link"
                      onClick={() =>
                        executar(async () => {
                          await supportApi.decidirOrcamento(aberto.id, false);
                          await abrirDetalhe(aberto.id);
                        }, 'Orçamento recusado.')
                      }
                    >
                      Recusar
                    </button>
                  </div>
                )}
                {aberto.quote_status === 'accepted' && <p className="detalhe">Aceito: está no Financeiro como conta a pagar.</p>}
                {aberto.quote_status === 'declined' && <p className="detalhe">Recusado.</p>}
              </div>
            )}
            <ul className="conversa">
              {(aberto.mensagens ?? []).map((m, i) => (
                <li key={i} className={m.author_kind === 'platform' ? 'plataforma' : 'loja'}>
                  <strong>{m.author_kind === 'platform' ? `Suporte (${m.author_name})` : m.author_name}</strong>
                  <p>{m.text}</p>
                  <small>{new Date(m.created_at).toLocaleString('pt-BR')}</small>
                </li>
              ))}
            </ul>
            {aberto.status !== 'closed' && (
              <form
                className="form-avaliacao"
                onSubmit={(e: FormEvent) => {
                  e.preventDefault();
                  executar(async () => {
                    await supportApi.responder(aberto.id, resposta);
                    setResposta('');
                    await abrirDetalhe(aberto.id);
                  }, 'Mensagem enviada.');
                }}
              >
                <label>
                  Responder
                  <textarea required rows={3} maxLength={5000} value={resposta} onChange={(e) => setResposta(e.target.value)} />
                </label>
                <div className="acoes">
                  <button type="submit">Enviar</button>
                  <button
                    type="button"
                    className="link"
                    onClick={() =>
                      executar(async () => {
                        await supportApi.encerrar(aberto.id);
                        await abrirDetalhe(aberto.id);
                      }, 'Chamado encerrado.')
                    }
                  >
                    Encerrar chamado
                  </button>
                </div>
              </form>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
