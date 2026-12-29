import { ActionIcon, Button, TextInput } from '@mantine/core';
import { fireEvent, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it, vi } from 'vitest';

import { renderWithProviders } from '../test/render';

function Form({ onSubmit }: { onSubmit: () => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
        setBusy(true);
      }}
    >
      <TextInput label="Nombre" />
      <Button type="submit" loading={busy}>
        Enviar
      </Button>
      <button type="button" onClick={() => setBusy(false)}>
        Terminar
      </button>
    </form>
  );
}

it('un botón que se desactiva con el foco lo conserva, no se vuelve a pulsar y después queda desactivado', async () => {
  const user = userEvent.setup();
  const onSubmit = vi.fn();
  renderWithProviders(<Form onSubmit={onSubmit} />);
  const submit = screen.getByRole('button', { name: 'Enviar' });

  submit.focus();
  await user.keyboard('{Enter}');
  expect(submit).toHaveFocus();
  expect(submit).toHaveAttribute('aria-disabled', 'true');
  await user.keyboard('{Enter}');
  expect(onSubmit).toHaveBeenCalledTimes(1);

  // Al terminar, vuelve a funcionar sin haber perdido el foco.
  fireEvent.click(screen.getByRole('button', { name: 'Terminar' }));
  expect(submit).toHaveFocus();
  expect(submit).not.toHaveAttribute('aria-disabled');

  await user.keyboard('{Enter}');
  await user.tab();
  expect(submit).toBeDisabled();
});

it('desactivado desde el principio, es un botón desactivado normal', async () => {
  const onClick = vi.fn();
  renderWithProviders(
    <ActionIcon aria-label="Atrás" disabled onClick={onClick}>
      ‹
    </ActionIcon>,
  );
  const button = screen.getByRole('button', { name: 'Atrás' });
  expect(button).toBeDisabled();
  await userEvent.click(button);
  expect(onClick).not.toHaveBeenCalled();
});
