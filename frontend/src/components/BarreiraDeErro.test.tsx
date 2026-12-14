import { render, screen } from '@testing-library/react';
import { ReactElement } from 'react';

import BarreiraDeErro from './BarreiraDeErro';

function Quebrado(): ReactElement {
  throw new Error('falha de teste');
}

test('mostra mensagem amigável em vez de tela branca', () => {
  const console_error = jest.spyOn(console, 'error').mockImplementation(() => undefined);
  render(
    <BarreiraDeErro>
      <Quebrado />
    </BarreiraDeErro>,
  );
  expect(screen.getByRole('alert')).toHaveTextContent('Algo deu errado nesta página');
  expect(screen.getByRole('button', { name: 'Recarregar a página' })).toBeInTheDocument();
  console_error.mockRestore();
});
