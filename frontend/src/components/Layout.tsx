import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';

import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';

export default function Layout() {
  const { user, logout } = useAuth();
  const { quantidadeTotal } = useCart();
  const navigate = useNavigate();

  const sair = () => {
    logout();
    navigate('/');
  };

  return (
    <>
      <header className="topo">
        <Link to="/" className="marca">
          Minha Loja
        </Link>
        <nav>
          <NavLink to="/" end>
            Produtos
          </NavLink>
          {user && <NavLink to="/pedidos">Meus pedidos</NavLink>}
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
    </>
  );
}
