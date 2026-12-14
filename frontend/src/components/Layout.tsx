import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';

import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';
import { nomeDaLoja, useLoja } from '../contexts/LojaContext';
import BarreiraDeErro from './BarreiraDeErro';
import Sininho from './Sininho';

export default function Layout() {
  const { user, logout } = useAuth();
  const { quantidadeTotal } = useCart();
  const loja = useLoja();
  const navigate = useNavigate();
  const location = useLocation();

  const sair = () => {
    logout();
    navigate('/');
  };

  // Senha provisória: enquanto não criar a própria, só a tela de primeiro acesso funciona
  if (user?.must_change_password && location.pathname !== '/primeiro-acesso') {
    return <Navigate to="/primeiro-acesso" replace />;
  }

  return (
    <>
      <header className="topo">
        <Link to="/" className="marca">
          {loja?.logo_url && <img src={loja.logo_url} alt="" className="logo" />}
          {nomeDaLoja(loja)}
        </Link>
        <nav>
          <NavLink to="/" end>
            Produtos
          </NavLink>
          {user && <NavLink to="/pedidos">Meus pedidos</NavLink>}
          {user && <NavLink to="/minha-conta">Minha conta</NavLink>}
          {user?.is_tenant_staff && <NavLink to="/painel">Painel da loja</NavLink>}
          {user?.is_tenant_staff && <Sininho />}
          <NavLink to="/carrinho">Carrinho{quantidadeTotal > 0 && <span className="contador">{quantidadeTotal}</span>}</NavLink>
          {user ? (
            <button type="button" className="link" onClick={sair}>
              Sair ({user.name}
              {user.role_name && <span className="cargo-topo"> · {user.role_name}</span>})
            </button>
          ) : (
            <NavLink to="/login">Entrar</NavLink>
          )}
        </nav>
      </header>
      <main className="conteudo">
        {/* key: ao trocar de página, a barreira "zera" e a nova página tenta de novo */}
        <BarreiraDeErro key={location.pathname}>
          <Outlet />
        </BarreiraDeErro>
      </main>
      {/* Decreto 7.962/2013: identificação da empresa e contato visíveis no site */}
      <footer className="rodape">
        <nav>
          <Link to="/termos">Termos de Uso</Link>
          <Link to="/privacidade">Política de Privacidade</Link>
        </nav>
        {loja && (
          <p>
            {loja.corporate_name}
            {loja.cnpj && ` · CNPJ ${loja.cnpj}`}
            {` · ${loja.email}`}
            {loja.phone_number && ` · ${loja.phone_number}`}
          </p>
        )}
      </footer>
    </>
  );
}
