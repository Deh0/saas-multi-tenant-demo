import { FormEvent, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { authApi } from '../services/api';

// Página aberta pelo link do e-mail: /redefinir-senha?uid=...&token=...
export default function RedefinirSenha() {
  const [params] = useSearchParams();
  const uid = params.get('uid') ?? '';
  const token = params.get('token') ?? '';
  const [senha, setSenha] = useState('');
  const [confirmacao, setConfirmacao] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    if (senha !== confirmacao) {
      setErro('As senhas não conferem.');
      return;
    }
    setEnviando(true);
    try {
      const resposta = await authApi.redefinirSenha(uid, token, senha);
      setSucesso(resposta.detail);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };

  if (!uid || !token) {
    return (
      <section className="formulario">
        <h1>Redefinir senha</h1>
        <Mensagem texto="Link incompleto. Abra o link exatamente como chegou no seu e-mail." />
        <Link to="/esqueci-senha">Pedir um novo link</Link>
      </section>
    );
  }

  return (
    <section className="formulario">
      <h1>Criar nova senha</h1>
      {sucesso ? (
        <>
          <Mensagem tipo="sucesso" texto={sucesso} />
          <Link to="/login">Entrar</Link>
        </>
      ) : (
        <form onSubmit={salvar}>
          <label>
            Nova senha
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={senha}
              onChange={(e) => setSenha(e.target.value)}
            />
          </label>
          <label>
            Repita a nova senha
            <input
              type="password"
              required
              autoComplete="new-password"
              value={confirmacao}
              onChange={(e) => setConfirmacao(e.target.value)}
            />
          </label>
          <Mensagem texto={erro} />
          <button type="submit" disabled={enviando}>
            {enviando ? 'Salvando...' : 'Salvar nova senha'}
          </button>
        </form>
      )}
    </section>
  );
}
