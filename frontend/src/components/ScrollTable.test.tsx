import { Table } from '@mantine/core';
import { screen, within } from '@testing-library/react';
import { expect, it } from 'vitest';

import { renderWithProviders } from '../test/render';
import { ScrollTable } from './ScrollTable';

it('la tabla va en un área con nombre que se puede enfocar', () => {
  renderWithProviders(
    <ScrollTable label="Ficheros">
      <Table.Tbody>
        <Table.Tr>
          <Table.Td>clientes.csv</Table.Td>
        </Table.Tr>
      </Table.Tbody>
    </ScrollTable>,
  );
  const area = screen.getByRole('region', { name: 'Ficheros' });
  expect(area).toHaveAttribute('tabindex', '0');
  expect(within(area).getByRole('table', { name: 'Ficheros' })).toBeInTheDocument();
});
