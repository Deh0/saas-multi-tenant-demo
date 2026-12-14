import { useCallback, useEffect, useState } from 'react';

import Mensagem from '../../components/Mensagem';
import { formatarPreco, ordersApi } from '../../services/api';
import { Devolucao } from '../../types';

// Trocas e devoluções pedidas pelos clientes (RF052). Aceitar arrependimento ou defeito
// faz o reembolso automático; recusar exige explicar o motivo ao cliente.
export default function Devolucoes({ aoMudar }: { aoMudar?: () => void }) {
  const [pendentes, setPendentes] = useState<Devolucao[]>([]);
  const [aceitas, setAceitas] = useState<Devolucao[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const carregar = useCallback(() => {
    Promise.all([ordersApi.devolucoes('pending'), ordersApi.devolucoes('accepted')])
      .then(([p, a]) => {
        setPendentes(p.results);
        setAceitas(a.results);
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
      aoMudar?.();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const aceitar = (d: Devolucao) => {
    const reembolsa = d.kind !== 'exchange';
    if (reembolsa && !window.confirm(`Aceitar e devolver ${formatarPreco(d.order_total)} ao cliente? Não dá para desfazer.`)) return;
    const estoque = reembolsa ? window.confirm('Os produtos voltam para o estoque? (OK = sim)') : true;
    const resposta = window.prompt('Mensagem para o cliente (opcional):') ?? '';
    executar(
      () => ordersApi.decidirDevolucao(d.id, true, resposta, estoque),
      reembolsa ? 'Aceita: reembolso feito e cliente avisado.' : 'Troca aceita: combine os próximos passos com o cliente.',
    );
  };

  const recusar = (d: Devolucao) => {
    const motivo = window.prompt('Explique ao cliente por que a solicitação não foi aceita:');
    if (motivo) executar(() => ordersApi.decidirDevolucao(d.id, false, motivo), 'Recusada: o cliente recebeu a explicação.');
  };

  if (pendentes.length === 0 && aceitas.length === 0 && !erro && !aviso) return null;

  return (
    <section className="caixa-gestao">
      <h2>Trocas e devoluções</h2>
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={aviso} />
      <ul className="lista-simples">
        {pendentes.map((d) => (
          <li key={d.id}>
            <strong>Pedido #{d.order}</strong> · {d.customer} · {d.kind_display} · {formatarPreco(d.order_total)}
            {d.reason && <div className="detalhe">"{d.reason}"</div>}
            <div className="acoes">
              <button type="button" className="secundario" onClick={() => aceitar(d)}>
                Aceitar
              </button>
              <button type="button" className="link" onClick={() => recusar(d)}>
                Recusar
              </button>
            </div>
          </li>
        ))}
        {aceitas.map((d) => (
          <li key={d.id}>
            <strong>Pedido #{d.order}</strong> · {d.customer} · troca aceita{' '}
            <button type="button" className="link" onClick={() => executar(() => ordersApi.concluirDevolucao(d.id), 'Troca concluída.')}>
              Marcar como concluída
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
