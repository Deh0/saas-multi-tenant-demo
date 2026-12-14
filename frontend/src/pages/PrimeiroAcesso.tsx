import { FormEvent, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { authApi } from '../services/api';

// RF033.1: quem entrou com a senha provisória (criada pelo dono) precisa criar a própria
// senha antes de usar o sistema. O servidor também bloqueia as outras rotas até isso.
export default function PrimeiroAcesso() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [atual, setAtual] = useState('');
  const [nova, setNova] = useState('');
  const [confirmacao, setConfirmacao] = useState('');
  const [erro, setErro] = useState<string | null>(null);

  if (!user) return <Navigate to="/login" replace />;
  if (!user.must_change_password) return <Navigate to="/" replace />;

  const salvar = async (e: FormEvent) => {
    e.preventDefault();
    setErro(null);
    if (nova !== confirmacao) {
      setErro('As senhas não conferem.');
      return;
    }
    try {
      await authApi.trocarSenha(atual, nova);
      // A troca encerra as sessões antigas: entra de novo já com a senha definitiva
      logout();
      navigate('/login', { replace: true, state: { aviso: 'Senha criada! Entre com a nova senha.' } });
    } catch (err) {
      setErro((err as Error).message);
    }
  };

  return (
    <section className="formulario">
      <h1>Crie a sua senha</h1>
      <p>Olá, {user.name}! Você entrou com uma senha provisória. Para continuar, crie a sua senha pessoal.</p>
      <form onSubmit={salvar}>
        <label>
          Senha provisória
          <input type="password" required autoComplete="current-password" value={atual} onChange={(e) => setAtual(e.target.value)} />
        </label>
        <label>
          Nova senha
          <input type="password" required minLength={8} autoComplete="new-password" value={nova} onChange={(e) => setNova(e.target.value)} />
        </label>
        <label>
          Repita a nova senha
          <input type="password" required autoComplete="new-password" value={confirmacao} onChange={(e) => setConfirmacao(e.target.value)} />
        </label>
        <Mensagem texto={erro} />
        <button type="submit">Salvar senha</button>
      </form>
    </section>
  );
}
