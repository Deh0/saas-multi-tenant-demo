import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import App from '../App';

// LGPD: o aceite dos termos precisa ser um ato do cliente (checkbox desmarcado por padrão)
test('cadastro só envia depois de aceitar os termos, e envia o aceite para a API', async () => {
  localStorage.clear();
  window.history.pushState({}, '', '/cadastro');
  const corpos: Record<string, unknown>[] = [];
  global.fetch = jest.fn(async (url: RequestInfo | URL, opcoes?: RequestInit) => {
    const caminho = String(url).replace(/^https?:\/\/[^/]+/, '');
    if (opcoes?.body) corpos.push(JSON.parse(String(opcoes.body)));
    if (caminho === '/api/v1/store/') {
      return new Response(JSON.stringify({ name: 'Ateliê Bela', corporate_name: 'Bela LTDA', cnpj: '12.345.678/0001-90', email: 'contato@bela.com' }));
    }
    if (caminho === '/api/v1/auth/register/') return new Response(JSON.stringify({ id: 1 }), { status: 201 });
    return new Response(JSON.stringify({ detail: 'erro' }), { status: 400 });
  }) as jest.Mock;

  render(<App />);

  // A identidade da loja aparece no cabeçalho e no rodapé
  expect(await screen.findByText(/CNPJ 12.345.678\/0001-90/)).toBeInTheDocument();
  expect(screen.getAllByText('Ateliê Bela').length).toBeGreaterThan(0);

  const termos = screen.getByRole('checkbox', { name: /Termos de Uso/ });
  const marketing = screen.getByRole('checkbox', { name: /ofertas/ });
  const botao = screen.getByRole('button', { name: 'Criar conta' });
  expect(termos).not.toBeChecked();
  expect(marketing).not.toBeChecked();
  expect(botao).toBeDisabled();

  await userEvent.type(screen.getByLabelText('Nome'), 'Nova');
  await userEvent.type(screen.getByLabelText('Sobrenome'), 'Cliente');
  await userEvent.type(screen.getByLabelText('CPF'), '39053344705');
  await userEvent.type(screen.getByLabelText('E-mail'), 'nova@email.com');
  await userEvent.type(screen.getByLabelText('Senha'), 'uma-senha-boa-123');
  await userEvent.click(termos);
  await userEvent.click(botao);

  const cadastro = corpos.find((c) => 'cpf' in c);
  expect(cadastro).toMatchObject({ accept_terms: true, accept_marketing: false });
});
