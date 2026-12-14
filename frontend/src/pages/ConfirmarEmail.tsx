import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { authApi } from '../services/api';

// Página aberta pelo link do e-mail: /confirmar-email?token=...
export default function ConfirmarEmail() {
  const [params] = useSearchParams();
  const { user, setUser } = useAuth();
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);
  const enviado = useRef(false); // o StrictMode roda o efeito duas vezes em desenvolvimento

  useEffect(() => {
    if (enviado.current) return;
    enviado.current = true;
    const token = params.get('token');
    if (!token) {
      setErro('Link incompleto. Abra o link exatamente como chegou no seu e-mail.');
      return;
    }
    authApi
      .confirmarEmail(token)
      .then((resposta) => setSucesso(resposta.detail))
      .catch((e) => setErro((e as Error).message));
  }, [params]);

  useEffect(() => {
    if (sucesso && user && !user.email_verified) setUser({ ...user, email_verified: true });
  }, [sucesso, user, setUser]);

  return (
    <section className="formulario">
      <h1>Confirmação de e-mail</h1>
      {!erro && !sucesso && <p>Confirmando...</p>}
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={sucesso} />
      <Link to="/">Ir para a loja</Link>
    </section>
  );
}
