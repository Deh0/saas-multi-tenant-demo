import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react';

import { cartApi } from '../services/api';
import { Cart } from '../types';
import { useAuth } from './AuthContext';

interface CartContextValue {
  cart: Cart | null;
  quantidadeTotal: number;
  recarregar: () => Promise<void>;
  setCart: (cart: Cart | null) => void;
}

const CartContext = createContext<CartContextValue | undefined>(undefined);

export function CartProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [cart, setCart] = useState<Cart | null>(null);

  const recarregar = useCallback(async () => {
    setCart(user ? await cartApi.get() : null);
  }, [user]);

  // O carrinho fica no servidor e é do usuário logado: recarrega quando ele entra ou sai.
  useEffect(() => {
    recarregar().catch(() => setCart(null));
  }, [recarregar]);

  const quantidadeTotal = cart?.items.reduce((soma, item) => soma + item.quantity, 0) ?? 0;

  return (
    <CartContext.Provider value={{ cart, quantidadeTotal, recarregar, setCart }}>{children}</CartContext.Provider>
  );
}

export function useCart() {
  const contexto = useContext(CartContext);
  if (!contexto) throw new Error('useCart precisa estar dentro de <CartProvider>');
  return contexto;
}
