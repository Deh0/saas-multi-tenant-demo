import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import App from '../App';

// API simulada: responde de acordo com o caminho (e o método, quando informado)
function mockApi(rotas: Record<string, unknown>) {
  const chamadas: { url: string; metodo: string; corpo: unknown }[] = [];
  global.fetch = jest.fn(async (url: RequestInfo | URL, opcoes?: RequestInit) => {
    const metodo = opcoes?.method ?? 'GET';
    const caminho = String(url).replace(/^https?:\/\/[^/]+/, '');
    chamadas.push({ url: caminho, metodo, corpo: opcoes?.body ? JSON.parse(String(opcoes.body)) : null });
    // Como no servidor de verdade: depois do checkout, o carrinho fica vazio
    if (caminho === '/api/v1/orders/cart/' && chamadas.some((c) => c.url === '/api/v1/orders/cart/checkout/')) {
      return new Response(JSON.stringify({ id: 2, items: [], total: '0.00' }), { status: 200 });
    }
    const chave = Object.keys(rotas).find((rota) => {
      const [m, r] = rota.includes(' ') ? rota.split(' ') : ['GET', rota];
      return m === metodo && caminho.startsWith(r);
    });
    return new Response(JSON.stringify(chave ? rotas[chave] : { detail: 'Não encontrado' }), { status: chave ? 200 : 404 });
  }) as jest.Mock;
  return chamadas;
}

test('checkout calcula o frete e cria o pedido com o serviço escolhido', async () => {
  localStorage.setItem('access_token', 'token');
  window.history.pushState({}, '', '/checkout');
  const chamadas = mockApi({
    '/api/v1/auth/me/': { id: 1, email: 'cliente@email.com', name: 'Cli', is_tenant_staff: false },
    '/api/v1/orders/cart/': {
      id: 1,
      items: [
        {
          id: 1,
          variant: 1,
          product: 1,
          color: null,
          size: null,
          product_name: 'Caneca',
          quantity: 2,
          unit_price: '30.00',
          subtotal: '60.00',
        },
      ],
      total: '60.00',
    },
    '/api/v1/payments/config/': { enabled: true, public_key: 'TEST', shipping_enabled: true },
    'POST /api/v1/orders/cart/shipping-quote/': [
      { id: 1, name: 'PAC', company: 'Correios', price: '22.50', delivery_days: 7 },
      { id: 2, name: 'SEDEX', company: 'Correios', price: '41.90', delivery_days: 2 },
    ],
    'POST /api/v1/orders/cart/coupon/': {
      code: 'BEMVINDO',
      description: '10% de boas-vindas',
      discount_type: 'percentage',
      discount: '6.00',
      free_shipping: false,
    },
    'POST /api/v1/orders/cart/checkout/': { id: 42 },
    '/api/v1/payments/orders/42/status/': {
      id: 42,
      status: 'awaiting_payment',
      subtotal_price: '60.00',
      freight_value: '41.90',
      total_price: '101.90',
      items: [],
      payments: [],
    },
  });

  render(<App />);
  await screen.findByRole('button', { name: 'Calcular frete' }); // espera a configuração da loja carregar

  await userEvent.type(screen.getByLabelText('CEP'), '20040020');
  await userEvent.tab(); // sair do CEP dispara a busca do endereço e a cotação do frete
  await screen.findByRole('radio', { name: /PAC/ });
  await userEvent.type(screen.getByLabelText('Rua'), 'Avenida Rio Branco');
  await userEvent.type(screen.getByLabelText('Número'), '100');
  await userEvent.type(screen.getByLabelText('Bairro'), 'Centro');
  await userEvent.type(screen.getByLabelText('Cidade'), 'Rio de Janeiro');
  await userEvent.type(screen.getByLabelText('UF'), 'RJ');

  // A opção mais barata já vem selecionada
  expect(screen.getByText(/Total: R\$\s?82,50/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('radio', { name: /SEDEX/ }));
  expect(screen.getByText(/Total: R\$\s?101,90/)).toBeInTheDocument();

  // Cupom: a prévia vem do servidor e o total já mostra o desconto
  await userEvent.type(screen.getByLabelText('Código'), 'bemvindo');
  await userEvent.click(screen.getByRole('button', { name: 'Aplicar' }));
  expect(await screen.findByText(/Total: R\$\s?95,90/)).toBeInTheDocument();

  await userEvent.click(screen.getByRole('button', { name: 'Continuar para o pagamento' }));

  // Depois de criar o pedido, vai para a tela de pagamento
  expect(await screen.findByText('Pagamento do pedido #42')).toBeInTheDocument();
  const checkout = chamadas.find((c) => c.url === '/api/v1/orders/cart/checkout/');
  expect(checkout?.corpo).toMatchObject({
    shipping_service: 2,
    coupon: 'BEMVINDO',
    address: { cep: '20040020', state: 'RJ' },
  });
  // O valor do desconto também não é enviado: só o código do cupom
  expect(JSON.stringify(checkout?.corpo)).not.toContain('6.00');
  // O preço do frete NÃO é enviado: o servidor recalcula
  expect(JSON.stringify(checkout?.corpo)).not.toContain('41.90');
});
