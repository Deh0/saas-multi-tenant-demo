import { FormEvent, useEffect, useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import { Navigate, useNavigate } from 'react-router-dom';

import Mensagem from '../components/Mensagem';
import { useAuth } from '../contexts/AuthContext';
import { authApi, tokens } from '../services/api';

// "Minha conta": dados pessoais, senha e os direitos do titular previstos na LGPD
// (corrigir, baixar uma cópia, consentimento de marketing e excluir a conta).
export default function MinhaConta() {
  const { user, carregando } = useAuth();
  if (carregando) return <p>Carregando...</p>;
  if (!user) return <Navigate to="/login" state={{ voltarPara: '/minha-conta' }} replace />;

  return (
    <div className="minha-conta">
      <h1>Minha conta</h1>
      {!user.email_verified && <AvisoEmailNaoConfirmado />}
      <DadosPessoais />
      <TrocarSenha />
      <DoisFatores />
      <Privacidade />
      <ExcluirConta />
    </div>
  );
}

function AvisoEmailNaoConfirmado() {
  const [mensagem, setMensagem] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  const reenviar = async () => {
    setErro(null);
    try {
      setMensagem((await authApi.reenviarConfirmacao()).detail);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section>
      <h2>Confirme o seu e-mail</h2>
      <p>Assim você recebe os avisos dos pedidos e consegue recuperar a senha se precisar.</p>
      {mensagem ? (
        <Mensagem tipo="sucesso" texto={mensagem} />
      ) : (
        <button type="button" onClick={reenviar}>
          Reenviar link de confirmação
        </button>
      )}
      <Mensagem texto={erro} />
    </section>
  );
}

function DadosPessoais() {
  const { user, setUser } = useAuth();
  const [dados, setDados] = useState({
    name: user?.name ?? '',
    surname: user?.surname ?? '',
    phone_number: user?.phone_number ?? '',
  });
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setSucesso(null);
    try {
      setUser(await authApi.updateMe({ ...dados, phone_number: dados.phone_number || null }));
      setSucesso('Dados atualizados.');
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section>
      <h2>Dados pessoais</h2>
      <form onSubmit={salvar}>
        <label>
          E-mail
          <input value={user?.email ?? ''} disabled />
        </label>
        <label>
          CPF
          <input value={user?.cpf ?? ''} disabled />
        </label>
        <label>
          Nome
          <input required value={dados.name} onChange={(e) => setDados({ ...dados, name: e.target.value })} />
        </label>
        <label>
          Sobrenome
          <input required value={dados.surname} onChange={(e) => setDados({ ...dados, surname: e.target.value })} />
        </label>
        <label>
          Telefone
          <input
            type="tel"
            value={dados.phone_number}
            onChange={(e) => setDados({ ...dados, phone_number: e.target.value })}
          />
        </label>
        <Mensagem texto={erro} />
        <Mensagem tipo="sucesso" texto={sucesso} />
        <button type="submit">Salvar</button>
      </form>
      <p>
        <small>Para corrigir e-mail ou CPF, fale com a loja.</small>
      </p>
    </section>
  );
}

function TrocarSenha() {
  const [atual, setAtual] = useState('');
  const [nova, setNova] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setSucesso(null);
    try {
      const resposta = await authApi.trocarSenha(atual, nova);
      setSucesso(resposta.detail);
      setAtual('');
      setNova('');
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section>
      <h2>Senha</h2>
      <form onSubmit={salvar}>
        <label>
          Senha atual
          <input
            type="password"
            required
            autoComplete="current-password"
            value={atual}
            onChange={(e) => setAtual(e.target.value)}
          />
        </label>
        <label>
          Nova senha
          <input
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            value={nova}
            onChange={(e) => setNova(e.target.value)}
          />
        </label>
        <Mensagem texto={erro} />
        <Mensagem tipo="sucesso" texto={sucesso} />
        <button type="submit">Trocar senha</button>
      </form>
    </section>
  );
}

// Verificação em duas etapas: além da senha, um código de 6 dígitos do app autenticador.
function DoisFatores() {
  const { user, setUser } = useAuth();
  const [config, setConfig] = useState<{ secret: string; otpauth_url: string } | null>(null);
  const [codigo, setCodigo] = useState('');
  const [senha, setSenha] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);
  const ativo = Boolean(user?.two_factor_enabled);

  const acao = async (fn: () => Promise<{ detail: string }>, novoEstado: boolean) => {
    setErro(null);
    try {
      setSucesso((await fn()).detail);
      if (user) setUser({ ...user, two_factor_enabled: novoEstado });
      setConfig(null);
      setCodigo('');
      setSenha('');
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const iniciar = async () => {
    setErro(null);
    setSucesso(null);
    try {
      setConfig(await authApi.setup2fa());
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const campoSenha = (
    <label>
      Senha
      <input
        type="password"
        required
        autoComplete="current-password"
        value={senha}
        onChange={(e) => setSenha(e.target.value)}
      />
    </label>
  );

  const campoCodigo = (
    <label>
      Código de 6 dígitos do app
      <input
        required
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        value={codigo}
        onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ''))}
      />
    </label>
  );

  return (
    <section>
      <h2>Verificação em duas etapas</h2>
      <p>
        {ativo
          ? 'Ativa: para entrar, além da senha, é preciso o código do seu app autenticador.'
          : 'Proteja sua conta: além da senha, peça um código do app autenticador do celular (Google Authenticator, Microsoft Authenticator...). Recomendado para a equipe da loja.'}
      </p>
      {!ativo && !config && (
        <button type="button" onClick={iniciar}>
          Ativar
        </button>
      )}
      {!ativo && config && (
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            acao(() => authApi.enable2fa(senha, codigo), true);
          }}
        >
          <p>1. No app autenticador, leia o QR code (ou digite a chave):</p>
          <QRCodeSVG value={config.otpauth_url} size={176} marginSize={2} title="QR code da verificação em duas etapas" />
          <code className="chave-2fa">{config.secret}</code>
          <p>2. Confirme com a sua senha e o código que aparece no app:</p>
          {campoSenha}
          {campoCodigo}
          <button type="submit">Confirmar e ativar</button>
        </form>
      )}
      {ativo && (
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            acao(() => authApi.disable2fa(senha, codigo), false);
          }}
        >
          {campoSenha}
          {campoCodigo}
          <button type="submit" className="secundario">
            Desativar
          </button>
        </form>
      )}
      <Mensagem texto={erro} />
      <Mensagem tipo="sucesso" texto={sucesso} />
    </section>
  );
}

function Privacidade() {
  const [marketing, setMarketing] = useState<boolean | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    authApi
      .privacy()
      .then((dados) => setMarketing(dados.marketing))
      .catch((e) => setErro((e as Error).message));
  }, []);

  const alternar = async (valor: boolean) => {
    setErro(null);
    try {
      setMarketing((await authApi.setMarketing(valor)).marketing);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const baixar = async () => {
    setErro(null);
    try {
      const dados = await authApi.exportMyData();
      const arquivo = new Blob([JSON.stringify(dados, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(arquivo);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'meus-dados.json';
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section>
      <h2>Privacidade</h2>
      <label className="opcao">
        <input
          type="checkbox"
          checked={marketing ?? false}
          disabled={marketing === null}
          onChange={(e) => alternar(e.target.checked)}
        />
        <span>Quero receber ofertas e novidades por e-mail</span>
      </label>
      <p>Baixe uma cópia de todos os seus dados nesta loja (cadastro, endereços, pedidos e consentimentos).</p>
      <button type="button" onClick={baixar}>
        Baixar meus dados
      </button>
      <Mensagem texto={erro} />
    </section>
  );
}

function ExcluirConta() {
  const { setUser } = useAuth();
  const navigate = useNavigate();
  const [aberto, setAberto] = useState(false);
  const [senha, setSenha] = useState('');
  const [erro, setErro] = useState<string | null>(null);

  const excluir = async (evento: FormEvent) => {
    evento.preventDefault();
    setErro(null);
    try {
      await authApi.deleteAccount(senha);
      tokens.clear(); // as sessões já foram revogadas no servidor
      setUser(null);
      navigate('/', { replace: true });
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <section className="perigo">
      <h2>Excluir conta</h2>
      <p>
        Seus dados pessoais serão apagados e você não poderá mais entrar com esta conta. Pedidos e notas fiscais são
        mantidos pelo prazo exigido por lei, sem o seu nome, e-mail ou telefone no cadastro.
      </p>
      {aberto ? (
        <form onSubmit={excluir}>
          <label>
            Digite sua senha para confirmar
            <input
              type="password"
              required
              autoComplete="current-password"
              value={senha}
              onChange={(e) => setSenha(e.target.value)}
            />
          </label>
          <Mensagem texto={erro} />
          <button type="submit" className="perigo">
            Excluir minha conta definitivamente
          </button>
          <button type="button" className="link" onClick={() => setAberto(false)}>
            Cancelar
          </button>
        </form>
      ) : (
        <button type="button" className="perigo" onClick={() => setAberto(true)}>
          Quero excluir minha conta
        </button>
      )}
    </section>
  );
}
