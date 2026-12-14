import { BrowserRouter, Route, Routes } from 'react-router-dom';

import './App.css';
import Layout from './components/Layout';
import { AuthProvider } from './contexts/AuthContext';
import { CartProvider } from './contexts/CartContext';
import { LojaProvider } from './contexts/LojaContext';
import Cadastro from './pages/Cadastro';
import Carrinho from './pages/Carrinho';
import Checkout from './pages/Checkout';
import ConfirmarEmail from './pages/ConfirmarEmail';
import EsqueciSenha from './pages/EsqueciSenha';
import Login from './pages/Login';
import MinhaConta from './pages/MinhaConta';
import MeusPedidos from './pages/MeusPedidos';
import Notificacoes from './pages/Notificacoes';
import Pagamento from './pages/Pagamento';
import PrimeiroAcesso from './pages/PrimeiroAcesso';
import Privacidade from './pages/Privacidade';
import Painel from './pages/Painel';
import RedefinirSenha from './pages/RedefinirSenha';
import Termos from './pages/Termos';
import Vitrine from './pages/Vitrine';

export default function App() {
  return (
    <LojaProvider>
      <AuthProvider>
        <CartProvider>
          {/* future: já adota o comportamento da v7 do React Router, facilitando a atualização */}
          <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
            <Routes>
              <Route element={<Layout />}>
                <Route index element={<Vitrine />} />
                <Route path="login" element={<Login />} />
                <Route path="cadastro" element={<Cadastro />} />
                <Route path="esqueci-senha" element={<EsqueciSenha />} />
                <Route path="redefinir-senha" element={<RedefinirSenha />} />
                <Route path="confirmar-email" element={<ConfirmarEmail />} />
                <Route path="carrinho" element={<Carrinho />} />
                <Route path="checkout" element={<Checkout />} />
                <Route path="pedidos" element={<MeusPedidos />} />
                <Route path="pedidos/:id/pagamento" element={<Pagamento />} />
                <Route path="painel" element={<Painel />} />
                <Route path="minha-conta" element={<MinhaConta />} />
                <Route path="primeiro-acesso" element={<PrimeiroAcesso />} />
                <Route path="notificacoes" element={<Notificacoes />} />
                <Route path="termos" element={<Termos />} />
                <Route path="privacidade" element={<Privacidade />} />
                <Route path="*" element={<p>Página não encontrada.</p>} />
              </Route>
            </Routes>
          </BrowserRouter>
        </CartProvider>
      </AuthProvider>
    </LojaProvider>
  );
}
