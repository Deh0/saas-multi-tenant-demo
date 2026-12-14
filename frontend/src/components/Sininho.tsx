import { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';

import { notificationsApi } from '../services/api';

// Contador de notificações não lidas no cabeçalho (RF078.2). Atualiza a cada minuto
// e quando a página de notificações avisa que algo mudou.
export default function Sininho() {
  const [naoLidas, setNaoLidas] = useState(0);

  useEffect(() => {
    let ativo = true;
    const atualizar = () =>
      notificationsApi
        .contar()
        .then((d) => ativo && setNaoLidas(d.unread))
        .catch(() => undefined);
    atualizar();
    const intervalo = window.setInterval(atualizar, 60000);
    window.addEventListener('notificacoes-mudaram', atualizar);
    return () => {
      ativo = false;
      window.clearInterval(intervalo);
      window.removeEventListener('notificacoes-mudaram', atualizar);
    };
  }, []);

  return (
    <NavLink to="/notificacoes" aria-label={`Notificações: ${naoLidas} não lida(s)`}>
      Notificações{naoLidas > 0 && <span className="contador">{naoLidas}</span>}
    </NavLink>
  );
}
