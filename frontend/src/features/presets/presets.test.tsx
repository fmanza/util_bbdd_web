import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, stubApi } from '../../test/api';
import { FINISHED, NOOP, PROJECT, RUN_ID } from '../../test/fixtures_runs';
import { renderRoute } from '../../test/render';
import type { Preset } from './usePresets';

const PRESET: Preset = {
  id: 3,
  name: 'Diaria',
  operation: 'noop',
  params: { steps: 2 },
  valid: true,
  invalid_reason: null,
  created_by: 'ana',
  created_at: '2026-12-22T08:00:00Z',
  updated_at: '2026-12-22T08:00:00Z',
};

const BROKEN: Preset = {
  ...PRESET,
  id: 4,
  name: 'Sin conexión',
  valid: false,
  invalid_reason: 'El proyecto no tiene ninguna conexión con el alias «origen».',
};

const ROUTES = {
  'GET /api/v1/projects/5': { body: PROJECT },
  'GET /api/v1/projects/5/presets': { body: [PRESET, BROKEN] },
  'GET /api/v1/projects/5/schedules': { body: [] },
  'GET /api/v1/operations': { body: [NOOP] },
};

describe('Ejecuciones guardadas', () => {
  it('lista, lanza la válida y abre su detalle; la no válida no se lanza', async () => {
    const fetchMock = stubApi({
      ...session(ADMIN),
      ...ROUTES,
      'POST /api/v1/projects/5/presets/3/runs': { status: 202, body: FINISHED },
      [`GET /api/v1/runs/${RUN_ID}`]: { body: FINISHED },
    });
    const user = userEvent.setup();

    renderRoute('/projects/5?tab=presets');

    expect(await screen.findAllByText('Prueba del motor de ejecuciones')).toHaveLength(2);
    expect(screen.getByText(/alias «origen»/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Lanzar Sin conexión' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Lanzar Diaria' }));

    await waitFor(() =>
      expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/presets/3/runs')).toHaveLength(1),
    );
    expect(await screen.findByRole('heading', { level: 2, name: /Prueba del motor/ })).toBeInTheDocument();
  });

  it('un lector las ve sin acciones', async () => {
    stubApi({
      ...session(ADMIN),
      ...ROUTES,
      'GET /api/v1/projects/5': { body: { ...PROJECT, my_role: 'viewer' } },
    });

    renderRoute('/projects/5?tab=presets');

    expect(await screen.findByText('Diaria')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Lanzar/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Borrar/ })).not.toBeInTheDocument();
  });

  it('borra tras confirmar', async () => {
    const fetchMock = stubApi({
      ...session(ADMIN),
      ...ROUTES,
      'DELETE /api/v1/projects/5/presets/3': { status: 204 },
    });
    const user = userEvent.setup();

    renderRoute('/projects/5?tab=presets');
    await user.click(await screen.findByRole('button', { name: 'Borrar Diaria' }));
    const dialog = await screen.findByRole('dialog', { name: 'Borrar la ejecución guardada' });
    await user.click(within(dialog).getByRole('button', { name: 'Borrar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'DELETE', '/api/v1/projects/5/presets/3')).toHaveLength(1));
  });

  it('«Guardar ejecución» en el detalle copia la ejecución con un nombre', async () => {
    const fetchMock = stubApi({
      ...session(ADMIN),
      'GET /api/v1/operations': { body: [NOOP] },
      [`GET /api/v1/runs/${RUN_ID}`]: { body: FINISHED },
      'POST /api/v1/projects/5/presets': { status: 201, body: PRESET },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${RUN_ID}`);
    await user.click(await screen.findByRole('button', { name: 'Guardar ejecución' }));
    const dialog = await screen.findByRole('dialog', { name: 'Guardar esta ejecución' });
    await user.type(within(dialog).getByRole('textbox', { name: 'Nombre' }), ' Diaria ');
    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/presets')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/presets')[0]?.json()).toEqual({
      name: 'Diaria',
      from_run: RUN_ID,
    });
    expect(await screen.findByRole('status')).toHaveTextContent('Guardada como «Diaria».');
  });

  it('no ofrece guardar operaciones sin formulario', async () => {
    stubApi({
      ...session(ADMIN),
      'GET /api/v1/operations': { body: [NOOP, { ...NOOP, name: 'migrate_apply', form: false }] },
      [`GET /api/v1/runs/${RUN_ID}`]: { body: { ...FINISHED, operation: 'migrate_apply' } },
    });

    renderRoute(`/runs/${RUN_ID}`);

    expect(await screen.findByRole('button', { name: 'Purgar' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Guardar ejecución' })).not.toBeInTheDocument();
  });
});
