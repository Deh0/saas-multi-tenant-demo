import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { authApi } from '../services/api';

const VAZIO = { name: '', surname: '', cpf: '', email: '', password: '' };

export default function Cadastro() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [dados, setDados] = useState(VAZIO);
  // LGPD: os dois checkboxes começam DESMARCADOS (consentimento precisa ser ativo)
  const [aceitaTermos, setAceitaTermos] = useState(false);
  const [aceitaMarketing, setAceitaMarketing] = useState(false);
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
      await authApi.register({ ...dados, accept_terms: aceitaTermos, accept_marketing: aceitaMarketing });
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
        <label className="opcao">
          <input type="checkbox" required checked={aceitaTermos} onChange={(e) => setAceitaTermos(e.target.checked)} />
          <span>
            Li e aceito os{' '}
            <Link to="/termos" target="_blank">
              Termos de Uso
            </Link>{' '}
            e a{' '}
            <Link to="/privacidade" target="_blank">
              Política de Privacidade
            </Link>
            .
          </span>
        </label>
        <label className="opcao">
          <input type="checkbox" checked={aceitaMarketing} onChange={(e) => setAceitaMarketing(e.target.checked)} />
          <span>Quero receber ofertas e novidades por e-mail (opcional).</span>
        </label>
        <Mensagem texto={erro} />
        <button type="submit" disabled={enviando || !aceitaTermos}>
          {enviando ? 'Criando...' : 'Criar conta'}
        </button>
      </form>
    </section>
  );
}
