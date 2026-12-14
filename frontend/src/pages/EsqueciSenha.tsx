import { FormEvent, useState } from 'react';
import { Link } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { authApi } from '../services/api';

// Pede o link de redefinição. A mensagem de sucesso é sempre a mesma (não revela se o e-mail existe).
export default function EsqueciSenha() {
  const [email, setEmail] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setEnviando(true);
    try {
      const resposta = await authApi.pedirRedefinicao(email);
      setSucesso(resposta.detail);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <section className="formulario">
      <h1>Esqueci minha senha</h1>
      {sucesso ? (
        <Mensagem tipo="sucesso" texto={sucesso} />
      ) : (
        <form onSubmit={enviar}>
          <p>Informe o e-mail da sua conta. Vamos enviar um link para você criar uma nova senha.</p>
          <label>
            E-mail
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <Mensagem texto={erro} />
          <button type="submit" disabled={enviando}>
            {enviando ? 'Enviando...' : 'Enviar link'}
          </button>
        </form>
      )}
      <p>
        <Link to="/login">Voltar para o login</Link>
      </p>
    </section>
  );
}
