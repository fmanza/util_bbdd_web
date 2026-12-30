import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ADMIN, session, stubApi } from '../../test/api';
import { renderRoute } from '../../test/render';
import type { ServerImage } from './useServerImage';

const URL = '/api/v1/admin/server-image';
const IMAGE: ServerImage = {
  variants: [
    {
      name: 'oracle_thick',
      build_arg: 'WITH_ORACLE_THICK',
      status: 'incomplete',
      checks: [
        { name: 'libaio', ok: false },
        { name: 'instant_client', ok: true },
      ],
    },
    {
      name: 'odbc',
      build_arg: 'WITH_ODBC',
      status: 'absent',
      checks: [
        { name: 'pyodbc', ok: false },
        { name: 'odbc_driver', ok: false },
      ],
    },
    {
      name: 'hsqldb',
      build_arg: 'WITH_HSQLDB',
      status: 'ready',
      checks: [
        { name: 'java', ok: true },
        { name: 'jaydebeapi', ok: true },
      ],
    },
  ],
};

describe('Administración → Imagen del servidor', () => {
  it('dice qué le falta a cada variante', async () => {
    stubApi({ ...session(ADMIN), [`GET ${URL}`]: { body: IMAGE } });

    renderRoute('/admin/server-image');

    const table = await screen.findByRole('table', { name: 'Imagen del servidor' });
    const oracle = within(table).getByRole('row', { name: /Oracle en modo thick/ });
    expect(within(oracle).getByText('Incompleta')).toBeInTheDocument();
    expect(within(oracle).getByText('Falta: libaio')).toBeInTheDocument();
    expect(within(oracle).getByText(/^Está: Oracle Instant Client/)).toBeInTheDocument();
    expect(within(oracle).getByText('WITH_ORACLE_THICK=true')).toBeInTheDocument();
    expect(
      within(within(table).getByRole('row', { name: /ODBC/ })).getByText('No incluida'),
    ).toBeInTheDocument();
    expect(
      within(within(table).getByRole('row', { name: /HSQLDB/ })).getByText('Disponible'),
    ).toBeInTheDocument();
  });

  it('muestra el error si no se puede leer', async () => {
    stubApi({
      ...session(ADMIN),
      [`GET ${URL}`]: { status: 500, body: { title: 'Error interno', status: 500 } },
    });

    renderRoute('/admin/server-image');

    expect(await screen.findByText('Error interno')).toBeInTheDocument();
  });
});
