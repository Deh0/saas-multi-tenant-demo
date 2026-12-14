import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react';

import { authApi, tokens } from '../services/api';
import { User } from '../types';

interface AuthContextValue {
  user: User | null;
  carregando: boolean;
  login: (email: string, senha: string, codigo?: string) => Promise<void>;
  logout: () => void;
  setUser: (user: User | null) => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [carregando, setCarregando] = useState(true);

  // Ao abrir o site, se já houver um token salvo, buscamos quem é o usuário.
  useEffect(() => {
    if (!tokens.access) {
      setCarregando(false);
      return;
    }
    authApi
      .me()
      .then(setUser)
      .catch(() => tokens.clear())
      .finally(() => setCarregando(false));
  }, []);

  const login = useCallback(async (email: string, senha: string, codigo?: string) => {
    await authApi.login(email, senha, codigo);
    setUser(await authApi.me());
  }, []);

  const logout = useCallback(() => {
    setUser(null);
    void authApi.logout();
  }, []);

  return <AuthContext.Provider value={{ user, carregando, login, logout, setUser }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const contexto = useContext(AuthContext);
  if (!contexto) throw new Error('useAuth precisa estar dentro de <AuthProvider>');
  return contexto;
}
