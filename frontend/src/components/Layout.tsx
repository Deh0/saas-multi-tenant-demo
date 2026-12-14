import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';

import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';
import { nomeDaLoja, useLoja } from '../contexts/LojaContext';

export default function Layout() {
  const { user, logout } = useAuth();
  const { quantidadeTotal } = useCart();
  const loja = useLoja();
  const navigate = useNavigate();

  const sair = () => {
    logout();
    navigate('/');
  };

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
          <NavLink to="/carrinho">Carrinho{quantidadeTotal > 0 && <span className="contador">{quantidadeTotal}</span>}</NavLink>
          {user ? (
            <button type="button" className="link" onClick={sair}>
              Sair ({user.name})
            </button>
          ) : (
            <NavLink to="/login">Entrar</NavLink>
          )}
        </nav>
      </header>
      <main className="conteudo">
        <Outlet />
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
