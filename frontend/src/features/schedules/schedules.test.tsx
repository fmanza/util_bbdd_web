import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, stubApi } from '../../test/api';
import { FINISHED, NOOP, PROJECT, RUN_ID } from '../../test/fixtures_runs';
import { renderRoute } from '../../test/render';
import type { Preset } from '../presets/usePresets';
import type { Schedule } from './useSchedules';

const URL = '/api/v1/projects/5/schedules';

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

const SCHEDULE: Schedule = {
  id: 9,
  preset_id: 3,
  spec: { kind: 'weekly', time: '08:15', timezone: 'Europe/Madrid', weekday: 4, day: null },
  enabled: true,
  owner: 'ana',
  next_run_at: '2026-12-25T07:15:00Z',
  last_run_at: '2026-12-18T07:15:00Z',
  last_run_id: RUN_ID,
  last_error: 'No se lanzó porque la ejecución anterior seguía en marcha.',
  consecutive_failures: 0,
};

const routes = (schedules: Schedule[]) => ({
  ...session(ADMIN),
  'GET /api/v1/projects/5': { body: PROJECT },
  'GET /api/v1/projects/5/presets': { body: [PRESET] },
  'GET /api/v1/operations': { body: [NOOP] },
  [`GET ${URL}`]: { body: schedules },
});

describe('Ejecuciones programadas', () => {
  it('programa una ejecución guardada cada mes', async () => {
    const fetchMock = stubApi({ ...routes([]), [`POST ${URL}`]: { status: 201, body: SCHEDULE } });
    const user = userEvent.setup();

    renderRoute('/projects/5?tab=presets');
    expect(await screen.findByText('Sin programar')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Programar Diaria' }));
    const dialog = await screen.findByRole('dialog', { name: 'Programar «Diaria»' });
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Periodicidad' }), 'monthly');
    const day = within(dialog).getByRole('textbox', { name: 'Día del mes' });
    await user.clear(day);
    expect(within(dialog).getByRole('button', { name: 'Guardar' })).toBeDisabled();
    await user.type(day, '31');
    fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '22:30' } });
    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', URL)).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', URL)[0]?.json()).toEqual({
      preset_id: 3,
      spec: {
        kind: 'monthly',
        time: '22:30',
        day: 31,
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      },
      enabled: true,
    });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('muestra la programación, la desactiva y la quita', async () => {
    const fetchMock = stubApi({
      ...routes([SCHEDULE]),
      [`PATCH ${URL}/9`]: { body: { ...SCHEDULE, enabled: false, next_run_at: null } },
      [`DELETE ${URL}/9`]: { status: 204 },
    });
    const user = userEvent.setup();

    renderRoute('/projects/5?tab=presets');
    expect(await screen.findByText(/Cada viernes a las 08:15/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Última:/ })).toHaveAttribute('href', `/runs/${RUN_ID}`);
    expect(screen.getByText(/seguía en marcha/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Programar Diaria' }));
    let dialog = await screen.findByRole('dialog', { name: 'Programar «Diaria»' });
    await user.click(within(dialog).getByRole('switch', { name: 'Activada' }));
    await user.click(within(dialog).getByRole('button', { name: 'Guardar' }));
    await waitFor(() => expect(callsTo(fetchMock, 'PATCH', `${URL}/9`)).toHaveLength(1));
    expect(await callsTo(fetchMock, 'PATCH', `${URL}/9`)[0]?.json()).toEqual({
      spec: { kind: 'weekly', time: '08:15', timezone: 'Europe/Madrid', weekday: 4 },
      enabled: false,
    });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: 'Programar Diaria' }));
    dialog = await screen.findByRole('dialog', { name: 'Programar «Diaria»' });
    expect(within(dialog).getByText(/Se lanza en nombre de ana/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Quitar programación' }));
    dialog = await screen.findByRole('dialog', { name: 'Quitar programación' });
    expect(callsTo(fetchMock, 'DELETE', `${URL}/9`)).toHaveLength(0);
    await user.click(within(dialog).getByRole('button', { name: 'Quitar programación' }));
    await waitFor(() => expect(callsTo(fetchMock, 'DELETE', `${URL}/9`)).toHaveLength(1));
  });

  it('un lector ve la programación sin poder cambiarla', async () => {
    stubApi({
      ...routes([{ ...SCHEDULE, enabled: false, next_run_at: null }]),
      'GET /api/v1/projects/5': { body: { ...PROJECT, my_role: 'viewer' } },
    });

    renderRoute('/projects/5?tab=presets');

    expect(await screen.findByText('Desactivada')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Programar/ })).not.toBeInTheDocument();
  });

  it('un error al leerlas se muestra y no deja programar a ciegas', async () => {
    stubApi({
      ...routes([]),
      [`GET ${URL}`]: { status: 404, body: { title: 'Proyecto no encontrado', status: 404 } },
    });

    renderRoute('/projects/5?tab=presets');

    expect(await screen.findByText('Proyecto no encontrado')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Programar Diaria' })).toBeDisabled();
  });

  it('el detalle de una ejecución dice qué programación la lanzó', async () => {
    stubApi({
      ...session(ADMIN),
      'GET /api/v1/operations': { body: [NOOP] },
      [`GET /api/v1/runs/${RUN_ID}`]: { body: { ...FINISHED, schedule_name: 'Diaria' } },
    });

    renderRoute(`/runs/${RUN_ID}`);

    expect(await screen.findByText('Lanzada por la programación')).toBeInTheDocument();
    expect(screen.getByText('Diaria')).toBeInTheDocument();
  });

  it('la campana avisa de una programación desactivada y lleva al proyecto', async () => {
    stubApi({
      ...routes([]),
      'GET /api/v1/auth/me/notifications/count': { body: { unread: 1 } },
      'GET /api/v1/auth/me/notifications': {
        body: {
          items: [
            {
              id: 1,
              kind: 'schedule_disabled',
              run_id: null,
              params: { operation: 'noop', preset_name: 'Diaria', project_id: 5, project_name: 'Migración' },
              created_at: '2026-12-22T08:00:00Z',
              read_at: null,
            },
          ],
          total: 1,
          unread: 1,
        },
      },
    });
    const user = userEvent.setup();

    renderRoute('/projects/5?tab=presets');
    await user.click(await screen.findByRole('button', { name: 'Notificaciones: 1 sin leer' }));

    expect(await screen.findByRole('link', { name: 'Programación desactivada: Diaria' })).toHaveAttribute(
      'href',
      '/projects/5?tab=presets',
    );
  });
});
