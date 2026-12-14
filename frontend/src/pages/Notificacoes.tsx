import { useCallback, useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { notificationsApi } from '../services/api';
import { Notificacao } from '../types';

// Notificações internas da equipe (RF078): cada pessoa vê e marca só as próprias.
export default function Notificacoes() {
  const { user, carregando } = useAuth();
  const [lista, setLista] = useState<Notificacao[]>([]);
  const [soNaoLidas, setSoNaoLidas] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(() => {
    notificationsApi
      .listar(soNaoLidas)
      .then((d) => setLista(d.results))
      .catch((e) => setErro((e as Error).message));
  }, [soNaoLidas]);
  useEffect(() => {
    if (user?.is_tenant_staff) carregar();
  }, [carregar, user]);

  if (carregando) return <p>Carregando...</p>;
  if (!user?.is_tenant_staff) return <Navigate to="/" replace />;

  const acao = (fn: () => Promise<unknown>) =>
    fn()
      .then(() => {
        carregar();
        window.dispatchEvent(new Event('notificacoes-mudaram')); // atualiza o sininho
      })
      .catch((e) => setErro((e as Error).message));

  return (
    <section className="gestao">
      <h1>Notificações</h1>
      <div className="barra-gestao">
        <label className="opcao">
          <input type="checkbox" checked={soNaoLidas} onChange={(e) => setSoNaoLidas(e.target.checked)} /> Só não lidas
        </label>
        <button type="button" className="secundario" onClick={() => acao(notificationsApi.lerTodas)}>
          Marcar todas como lidas
        </button>
      </div>
      <Mensagem texto={erro} />
      <ul className="notificacoes">
        {lista.map((n) => (
          <li key={n.id} className={n.lida ? 'lida' : 'nao-lida'}>
            <div>
              <strong>{n.title}</strong>
              {n.message && <p>{n.message}</p>}
              <small>
                {new Date(n.created_at).toLocaleString('pt-BR')}
                {n.link && (
                  <>
                    {' · '}
                    <Link to={n.link} onClick={() => !n.lida && acao(() => notificationsApi.ler(n.id))}>
                      Abrir
                    </Link>
                  </>
                )}
              </small>
            </div>
            <div className="acoes">
              <button type="button" className="link" onClick={() => acao(() => (n.lida ? notificationsApi.naoLida(n.id) : notificationsApi.ler(n.id)))}>
                {n.lida ? 'Marcar como não lida' : 'Marcar como lida'}
              </button>
              <button type="button" className="link" onClick={() => acao(() => notificationsApi.excluir(n.id))}>
                Excluir
              </button>
            </div>
          </li>
        ))}
      </ul>
      {lista.length === 0 && <p>Nenhuma notificação.</p>}
    </section>
  );
}
