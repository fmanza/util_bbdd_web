import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, stubApi } from '../../test/api';
import { NOOP, RUN_ID } from '../../test/fixtures_runs';
import { renderRoute } from '../../test/render';
import type { Notification } from './useNotifications';

const FAILED: Notification = {
  id: 7,
  kind: 'run_finished',
  run_id: RUN_ID,
  params: {
    operation: 'noop',
    project_id: 5,
    project_name: 'Migración 2026',
    status: 'failed',
    error_code: 'job_error',
    duration_seconds: 75,
  },
  created_at: '2026-12-22T08:00:00Z',
  read_at: null,
};

const ROUTES = {
  ...session(ADMIN),
  'GET /api/v1/auth/me/notifications/count': { body: { unread: 1 } },
  'GET /api/v1/auth/me/notifications': { body: { items: [FAILED], total: 1, unread: 1 } },
  'GET /api/v1/operations': { body: [NOOP] },
  'GET /api/v1/projects': { body: { items: [], total: 0 } },
};

describe('Campana de notificaciones', () => {
  it('muestra el recuento y la lista; abrir una la marca como leída', async () => {
    const fetchMock = stubApi({
      ...ROUTES,
      'POST /api/v1/auth/me/notifications/read': { body: { unread: 0 } },
    });
    const user = userEvent.setup();

    renderRoute('/projects');
    const bell = await screen.findByRole('button', { name: 'Notificaciones: 1 sin leer' });
    expect(bell).toHaveAttribute('aria-haspopup', 'dialog');
    await user.click(bell);
    // El estado del panel, solo en el botón: su contenedor no tiene rol.
    expect(document.querySelectorAll('header [aria-expanded="true"][aria-haspopup]')).toHaveLength(1);
    expect(bell).toHaveAttribute('aria-expanded', 'true');
    const panel = await screen.findByRole('dialog', { name: 'Notificaciones' });
    expect(within(panel).getByText('Fallida')).toBeInTheDocument();
    expect(within(panel).getByText(/Migración 2026/)).toBeInTheDocument();
    await user.click(await within(panel).findByRole('link', { name: 'Prueba del motor de ejecuciones' }));

    await waitFor(() =>
      expect(callsTo(fetchMock, 'POST', '/api/v1/auth/me/notifications/read')).toHaveLength(1),
    );
    expect(await callsTo(fetchMock, 'POST', '/api/v1/auth/me/notifications/read')[0]?.json()).toEqual({
      ids: [7],
      all: false,
    });
  });

  it('marca todas como leídas y cambia la preferencia', async () => {
    const fetchMock = stubApi({
      ...ROUTES,
      'POST /api/v1/auth/me/notifications/read': { body: { unread: 0 } },
      'PATCH /api/v1/auth/me/preferences': { body: { ...ADMIN, notify_runs: 'all' } },
    });
    const user = userEvent.setup();

    renderRoute('/projects');
    await user.click(await screen.findByRole('button', { name: /^Notificaciones/ }));
    const panel = await screen.findByRole('dialog', { name: 'Notificaciones' });
    await user.click(within(panel).getByRole('button', { name: 'Marcar todas como leídas' }));
    await user.selectOptions(
      within(panel).getByRole('combobox', { name: 'Avisarme de mis ejecuciones' }),
      'all',
    );

    await waitFor(() => expect(callsTo(fetchMock, 'PATCH', '/api/v1/auth/me/preferences')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/auth/me/notifications/read')[0]?.json()).toEqual({
      all: true,
    });
    expect(await callsTo(fetchMock, 'PATCH', '/api/v1/auth/me/preferences')[0]?.json()).toEqual({
      notify_runs: 'all',
    });
  });

  it('sin avisos, la campana no anuncia nada y el panel lo dice', async () => {
    stubApi({
      ...ROUTES,
      'GET /api/v1/auth/me/notifications/count': { body: { unread: 0 } },
      'GET /api/v1/auth/me/notifications': { body: { items: [], total: 0, unread: 0 } },
    });
    const user = userEvent.setup();

    renderRoute('/projects');
    await user.click(await screen.findByRole('button', { name: 'Notificaciones' }));

    expect(await screen.findByText(/No hay notificaciones/)).toBeInTheDocument();
  });
});
