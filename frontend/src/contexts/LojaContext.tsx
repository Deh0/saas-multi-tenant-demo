import { createContext, ReactNode, useContext, useEffect, useState } from 'react';

import { storeApi } from '../services/api';
import { StoreInfo } from '../types';

// Dados públicos da loja acessada (nome, logo, contatos). Cada subdomínio é uma loja,
// então o mesmo React mostra a identidade certa de acordo com o endereço.
const LojaContext = createContext<StoreInfo | null>(null);

export function LojaProvider({ children }: { children: ReactNode }) {
  const [loja, setLoja] = useState<StoreInfo | null>(null);

  useEffect(() => {
    storeApi
      .get()
      .then((dados) => {
        setLoja(dados);
        document.title = dados.name;
      })
      .catch(() => setLoja(null)); // sem a identidade, o site continua funcionando com o nome genérico
  }, []);

  return <LojaContext.Provider value={loja}>{children}</LojaContext.Provider>;
}

export function useLoja() {
  return useContext(LojaContext);
}

export function nomeDaLoja(loja: StoreInfo | null) {
  return loja?.name ?? 'Loja';
}
