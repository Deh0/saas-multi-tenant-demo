import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import App from '../App';

test('login com verificação em duas etapas pede o código depois da senha', async () => {
  localStorage.clear();
  window.history.pushState({}, '', '/login');
  const tentativas: Record<string, unknown>[] = [];
  global.fetch = jest.fn(async (url: RequestInfo | URL, opcoes?: RequestInit) => {
    const caminho = String(url).replace(/^https?:\/\/[^/]+/, '');
    if (caminho === '/api/v1/auth/token/') {
      const corpo = JSON.parse(String(opcoes?.body));
      tentativas.push(corpo);
      if (!corpo.otp) {
        return new Response(JSON.stringify({ detail: 'Digite o código de 6 dígitos.', code: 'otp_required' }), {
          status: 401,
        });
      }
      return new Response(JSON.stringify({ access: 'a', refresh: 'r' }));
    }
    if (caminho === '/api/v1/auth/me/') {
      return new Response(JSON.stringify({ id: 1, email: 'dona@loja.com', name: 'Dona', is_tenant_staff: true }));
    }
    return new Response(JSON.stringify({ id: 1, items: [], total: '0.00', name: 'Loja' }));
  }) as jest.Mock;

  render(<App />);

  await userEvent.type(await screen.findByLabelText('E-mail'), 'dona@loja.com');
  await userEvent.type(screen.getByLabelText('Senha'), 'senha-forte-123');
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }));

  // A senha estava certa: aparece o campo do código, sem mensagem de erro
  const campo = await screen.findByLabelText('Código do app autenticador');
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  await userEvent.type(campo, '123 456');
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }));

  expect(await screen.findByText(/Sair \(Dona\)/)).toBeInTheDocument();
  expect(tentativas[1]).toMatchObject({ email: 'dona@loja.com', otp: '123456' });
  expect(localStorage.getItem('refresh_token')).toBe('r');
});
