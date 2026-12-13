import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import App from './App';

// Simula a API do Django: cada teste define o que cada rota responde.
function mockApi(rotas: Record<string, unknown>) {
  global.fetch = jest.fn(async (url: RequestInfo | URL) => {
    const caminho = String(url).replace(/^https?:\/\/[^/]+/, '');
    const chave = Object.keys(rotas).find((rota) => caminho.startsWith(rota));
    const corpo = chave ? rotas[chave] : { detail: 'Não encontrado' };
    return new Response(JSON.stringify(corpo), { status: chave ? 200 : 404 });
  }) as jest.Mock;
}

const pagina = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results });

const caneca = {
  id: 1,
  name: 'Caneca',
  sku: 'CAN',
  slug: 'caneca',
  short_description: 'Caneca de cerâmica',
  price: '29.90',
  status: 'active',
  category: null,
  category_name: null,
  primary_image: null,
  available_stock: 3,
  variants: [{ id: 10, sku: 'CAN', color: null, size: null, final_price: '29.90', available_stock: 3 }],
};

beforeEach(() => {
  localStorage.clear();
  window.history.pushState({}, '', '/');
});

test('vitrine lista os produtos com preço em reais', async () => {
  mockApi({ '/api/v1/catalog/products/': pagina([caneca]), '/api/v1/catalog/categories/': pagina([]) });

  render(<App />);

  expect(await screen.findByText('Caneca')).toBeInTheDocument();
  expect(screen.getByText(/R\$\s?29,90/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Adicionar ao carrinho' })).toBeEnabled();
});

test('produto sem estoque aparece como esgotado', async () => {
  mockApi({
    '/api/v1/catalog/products/': pagina([{ ...caneca, available_stock: 0 }]),
    '/api/v1/catalog/categories/': pagina([]),
  });

  render(<App />);

  expect(await screen.findByRole('button', { name: 'Esgotado' })).toBeDisabled();
});

test('visitante que tenta comprar é levado para o login', async () => {
  mockApi({ '/api/v1/catalog/products/': pagina([caneca]), '/api/v1/catalog/categories/': pagina([]) });
  render(<App />);

  await userEvent.click(await screen.findByRole('button', { name: 'Adicionar ao carrinho' }));

  expect(await screen.findByRole('heading', { name: 'Entrar' })).toBeInTheDocument();
});

test('painel da loja só aparece para a equipe', async () => {
  localStorage.setItem('access_token', 'token-de-teste');
  mockApi({
    '/api/v1/auth/me/': { id: 1, email: 'dono@loja.com', name: 'Dona', is_tenant_staff: true },
    '/api/v1/orders/cart/': { id: 1, items: [], total: '0.00' },
    '/api/v1/catalog/products/': pagina([]),
    '/api/v1/catalog/categories/': pagina([]),
  });

  render(<App />);

  await waitFor(() => expect(screen.getByRole('link', { name: 'Painel da loja' })).toBeInTheDocument());
  expect(screen.getByRole('button', { name: /Sair \(Dona\)/ })).toBeInTheDocument();
});
