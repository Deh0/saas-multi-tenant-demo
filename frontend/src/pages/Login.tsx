import { FormEvent, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { ApiError } from '../services/api';

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const estado = location.state as { voltarPara?: string; aviso?: string } | null;
  const voltarPara = estado?.voltarPara ?? '/';
  const [email, setEmail] = useState('');
  const [senha, setSenha] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  // Conta com verificação em duas etapas: depois da senha, o servidor pede o código do app
  const [pedeCodigo, setPedeCodigo] = useState(false);
  const [codigo, setCodigo] = useState('');
  const [enviando, setEnviando] = useState(false);

  const entrar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setEnviando(true);
    try {
      await login(email, senha, pedeCodigo ? codigo : undefined);
      navigate(voltarPara);
    } catch (e) {
      const dados = (e as ApiError).data as { code?: string } | undefined;
      if (dados?.code === 'otp_required') {
        // Na primeira vez é só o aviso para mostrar o campo; depois, é código errado
        if (pedeCodigo) setErro((e as Error).message);
        setPedeCodigo(true);
        setCodigo('');
        return;
      }
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <section className="formulario">
      <h1>Entrar</h1>
      <Mensagem tipo="sucesso" texto={estado?.aviso ?? null} />
      <form onSubmit={entrar}>
        <label>
          E-mail
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>
          Senha
          <input type="password" required value={senha} onChange={(e) => setSenha(e.target.value)} />
        </label>
        {pedeCodigo && (
          <label>
            Código do app autenticador
            <input
              required
              autoFocus
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={codigo}
              onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ''))}
            />
          </label>
        )}
        <Mensagem texto={erro} />
        <button type="submit" disabled={enviando}>
          {enviando ? 'Entrando...' : 'Entrar'}
        </button>
      </form>
      <p>
        <Link to="/esqueci-senha">Esqueci minha senha</Link>
      </p>
      <p>
        Ainda não tem conta? <Link to="/cadastro">Cadastre-se</Link>
      </p>
    </section>
  );
}
