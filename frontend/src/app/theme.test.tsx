import { Alert } from '@mantine/core';
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';

import { Providers } from './Providers';

it('un aviso parte los nombres largos en lugar de recortarlos', () => {
  const name = 'esquema.tabla_de_movimientos_contables_pendientes_de_conciliar';
  render(
    <Providers env="test">
      <Alert title="Avisos">{name}</Alert>
    </Providers>,
  );

  // Estilo en línea del tema: jsdom no maqueta, así que se comprueba la regla y no el ancho.
  expect(screen.getByText(name)).toHaveStyle({ overflowWrap: 'anywhere' });
});
