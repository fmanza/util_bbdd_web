import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';

import { renderWithProviders } from '../test/render';
import { CopyIcon } from './CopyIcon';
import { Loading } from './Loading';

it('la carga se expone como estado, con su texto', () => {
  renderWithProviders(
    <>
      <Loading />
      <Loading size="xs" label="Comprobando…" />
    </>,
  );
  expect(screen.getAllByRole('status').map((el) => el.textContent)).toEqual(['Cargando…', 'Comprobando…']);
});

it('copiar anuncia el resultado en una región que ya estaba montada', async () => {
  const user = userEvent.setup();
  renderWithProviders(<CopyIcon value="SELECT 1" label="Copiar SQL" copiedLabel="Copiado" />);
  const status = screen.getByRole('status');
  expect(status).toBeEmptyDOMElement();

  await user.click(screen.getByRole('button', { name: 'Copiar SQL' }));
  expect(status).toHaveTextContent('Copiado');
  expect(await navigator.clipboard.readText()).toBe('SELECT 1');
});
