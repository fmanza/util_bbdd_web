import { Alert, Button, Drawer, FileInput } from '@mantine/core';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it } from 'vitest';

import { Providers } from '../app/Providers';
import i18n from '../i18n';
import { renderWithProviders } from '../test/render';
import { Modal } from './Modal';

/** Lista con un diálogo montado solo mientras está abierto, como los de la aplicación. */
function List() {
  const [rows, setRows] = useState(['uno', 'dos']);
  const [open, setOpen] = useState<string | null>(null);
  return (
    <main>
      <h2>Filas</h2>
      {rows.map((row) => (
        <Button key={row} onClick={() => setOpen(row)}>
          Borrar {row}
        </Button>
      ))}
      {open && (
        <Modal opened onClose={() => setOpen(null)} title="Confirmar">
          <Button
            onClick={() => {
              setOpen(null);
              // La lista se refresca después de cerrar.
              window.setTimeout(() => setRows(rows.filter((row) => row !== open)), 60);
            }}
          >
            Confirmar borrado
          </Button>
        </Modal>
      )}
    </main>
  );
}

it('con Esc, el foco vuelve al botón que abrió el diálogo aunque el diálogo se desmonte', async () => {
  const user = userEvent.setup();
  renderWithProviders(<List />);
  const opener = screen.getByRole('button', { name: 'Borrar dos' });
  opener.focus();
  await user.keyboard('{Enter}');
  const dialog = await screen.findByRole('dialog', { name: 'Confirmar' });
  await waitFor(() => expect(dialog).toContainElement(document.activeElement as HTMLElement));

  await user.keyboard('{Escape}');
  await waitFor(() => expect(opener).toHaveFocus());
});

it('si la fila que lo abrió desaparece, el foco va al encabezado', async () => {
  const user = userEvent.setup();
  renderWithProviders(<List />);
  screen.getByRole('button', { name: 'Borrar uno' }).focus();
  await user.keyboard('{Enter}');
  (await screen.findByRole('button', { name: 'Confirmar borrado' })).focus();
  await user.keyboard('{Enter}');

  await waitFor(() => expect(screen.queryByRole('button', { name: 'Borrar uno' })).not.toBeInTheDocument());
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Filas' })).toHaveFocus());
});

it.each([
  ['es', 'Cerrar', 'Cerrar el aviso', 'Quitar el fichero elegido'],
  ['en', 'Close', 'Close the notice', 'Remove the chosen file'],
])('%s: cerrar y quitar tienen nombre accesible', async (lang, close, notice, file) => {
  await i18n.changeLanguage(lang);
  render(
    <Providers env="test" withGlobalClasses={false}>
      <Modal opened onClose={() => undefined} title="Diálogo" />
      <Drawer opened onClose={() => undefined} title="Panel" />
      <Alert withCloseButton>Aviso</Alert>
      <FileInput label="Fichero" clearable value={new File(['x'], 'a.csv')} />
    </Providers>,
  );

  for (const name of ['Diálogo', 'Panel']) {
    const dialog = screen.getByRole('dialog', { name });
    expect(within(dialog).getByRole('button', { name: close })).toBeInTheDocument();
  }
  // Los diálogos ocultan el resto de la página a los lectores de pantalla.
  for (const name of [notice, file]) {
    expect(screen.getByRole('button', { name, hidden: true })).toBeInTheDocument();
  }
});
