import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { authApi } from '../services/api';

const VAZIO = { name: '', surname: '', cpf: '', email: '', password: '' };

export default function Cadastro() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [dados, setDados] = useState(VAZIO);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const campo = (nome: keyof typeof VAZIO) => ({
    value: dados[nome],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setDados({ ...dados, [nome]: e.target.value }),
  });

  const cadastrar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setEnviando(true);
    try {
      await authApi.register(dados);
      await login(dados.email, dados.password); // já entra direto após o cadastro
      navigate('/');
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <section className="formulario">
      <h1>Criar conta</h1>
      <form onSubmit={cadastrar}>
        <label>
          Nome
          <input required {...campo('name')} />
        </label>
        <label>
          Sobrenome
          <input required {...campo('surname')} />
        </label>
        <label>
          CPF
          <input required {...campo('cpf')} />
        </label>
        <label>
          E-mail
          <input type="email" required {...campo('email')} />
        </label>
        <label>
          Senha
          <input type="password" required minLength={8} {...campo('password')} />
        </label>
        <Mensagem texto={erro} />
        <button type="submit" disabled={enviando}>
          {enviando ? 'Criando...' : 'Criar conta'}
        </button>
      </form>
    </section>
  );
}
