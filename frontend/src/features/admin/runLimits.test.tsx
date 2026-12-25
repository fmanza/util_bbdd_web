import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, stubApi, USER } from '../../test/api';
import { DOCUMENTATION } from '../../test/fixtures_runs';
import { renderRoute } from '../../test/render';
import type { RunLimits } from './useRunLimits';

const URL = '/api/v1/admin/run-limits';

const LIMITS: RunLimits = {
  timeout: { value: 3600, default: 3600, overridden: false },
  idle_timeout: { value: 1800, default: 1800, overridden: false },
  operations: [
    {
      name: 'documentation',
      value: 21600,
      default: 21600,
      default_source: 'catalog',
      overridden: false,
      idle_timeout: false,
    },
    {
      name: 'relationship_graph',
      value: 43200,
      default: 21600,
      default_source: 'catalog',
      overridden: true,
      idle_timeout: true,
    },
    {
      name: 'noop',
      value: 3600,
      default: 3600,
      default_source: 'global',
      overridden: false,
      idle_timeout: false,
    },
  ],
  capacity: {
    worker_concurrency: { value: 2, default: 2, overridden: false },
    max_queued_per_user: { value: 5, default: 5, overridden: false },
    graph_workers: { value: 2, default: 2, overridden: false },
    job_memory_limit_mb: { value: 4096, default: 0, overridden: true },
  },
  explorer: {
    query_timeout_seconds: { value: 30, default: 30, overridden: false },
    query_max_rows: { value: 1000, default: 1000, overridden: false },
    metadata_timeout_seconds: { value: 120, default: 120, overridden: false },
    connection_test_timeout: { value: 15, default: 15, overridden: false },
  },
  memory_supported: true,
};

function stubLimits(limits: RunLimits = LIMITS) {
  return stubApi({
    ...session(ADMIN),
    [`GET ${URL}`]: { body: limits },
    [`PATCH ${URL}`]: { body: LIMITS },
    'GET /api/v1/operations': {
      body: [DOCUMENTATION, { ...DOCUMENTATION, name: 'relationship_graph', title: 'Grafo de relaciones' }],
    },
  });
}

describe('Administración → Límites de las ejecuciones', () => {
  it('muestra los límites con su origen y guarda solo lo que cambia', async () => {
    const fetchMock = stubLimits();
    const user = userEvent.setup();

    renderRoute('/admin/run-limits');
    const general = await screen.findByRole('region', { name: 'Límites generales' });
    expect(within(general).getByText(/Por defecto: 1 h \(UBW_JOB_TIMEOUT_SECONDS\)/)).toBeInTheDocument();
    // Los nombres salen del catálogo de operaciones, que llega aparte.
    expect(
      await within(general).findByText(/Detiene Grafo de relaciones si pasa este tiempo sin avanzar/),
    ).toBeInTheDocument();

    const table = within(await screen.findByRole('region', { name: 'Por operación' })).getByRole('table');
    const graph = within(table).getByRole('row', { name: /Grafo de relaciones/ });
    expect(within(graph).getByText('también por inactividad')).toBeInTheDocument();
    expect(within(graph).getByText('12 h')).toBeInTheDocument();
    expect(within(graph).getByText('de la operación')).toBeInTheDocument();

    // Cambiar la documentación a 8 h y restablecer el grafo.
    const doc = within(table).getByRole('textbox', { name: 'Límite de Documentación de la base de datos' });
    await user.clear(doc);
    await user.type(doc, '480');
    await user.click(within(graph).getByRole('button', { name: 'Restablecer Grafo de relaciones' }));
    expect(within(graph).getByText('Volverá al valor por defecto al guardar')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Guardar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'PATCH', URL)).toHaveLength(1));
    expect(await callsTo(fetchMock, 'PATCH', URL)[0]?.json()).toEqual({
      operations: { documentation: 28800, relationship_graph: null },
    });
    expect(await screen.findByText('Guardado: se aplica sin reiniciar.')).toBeInTheDocument();
  });

  it('cambia el límite general y la inactividad en minutos', async () => {
    const fetchMock = stubLimits();
    const user = userEvent.setup();

    renderRoute('/admin/run-limits');
    const general = await screen.findByRole('region', { name: 'Límites generales' });
    const idle = within(general).getByRole('textbox', { name: 'Parada por inactividad' });
    await user.clear(idle);
    await user.type(idle, '0');
    expect(within(general).getByText('desactivada')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Guardar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'PATCH', URL)).toHaveLength(1));
    expect(await callsTo(fetchMock, 'PATCH', URL)[0]?.json()).toEqual({ idle_timeout: 0 });
  });

  it('cambia la capacidad y el explorador, y restablece el tope de memoria', async () => {
    const fetchMock = stubLimits();
    const user = userEvent.setup();

    renderRoute('/admin/run-limits');
    const capacity = await screen.findByRole('region', { name: 'Capacidad' });
    expect(within(capacity).getByText(/Por defecto: 0 \(UBW_JOB_MEMORY_LIMIT_MB\)/)).toBeInTheDocument();
    // 4096 MB × 2 ejecuciones: aviso del total frente al tope del contenedor.
    expect(within(capacity).getByText(/entre todas pueden llegar a 8192 MB/)).toBeInTheDocument();

    const concurrency = within(capacity).getByRole('textbox', { name: 'Ejecuciones simultáneas' });
    await user.clear(concurrency);
    await user.type(concurrency, '4');
    await user.click(
      within(capacity).getByRole('button', { name: 'Restablecer Memoria máxima por ejecución' }),
    );
    const explorer = screen.getByRole('region', { name: 'Explorador y conexiones' });
    const rows = within(explorer).getByRole('textbox', { name: 'Filas máximas de una consulta' });
    await user.clear(rows);
    await user.type(rows, '500');
    await user.click(screen.getByRole('button', { name: 'Guardar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'PATCH', URL)).toHaveLength(1));
    expect(await callsTo(fetchMock, 'PATCH', URL)[0]?.json()).toEqual({
      capacity: { worker_concurrency: 4, job_memory_limit_mb: null },
      explorer: { query_max_rows: 500 },
    });
  });

  it('con un campo vacío lo marca y no deja guardar', async () => {
    const fetchMock = stubLimits();
    const user = userEvent.setup();

    renderRoute('/admin/run-limits');
    const save = await screen.findByRole('button', { name: 'Guardar' });
    const cancel = screen.getByRole('button', { name: 'Cancelar' });
    for (const name of [
      'Tiempo máximo general',
      'Parada por inactividad',
      'Límite de Grafo de relaciones',
      'Ejecuciones simultáneas',
      'Filas máximas de una consulta',
    ]) {
      const field = await screen.findByRole('textbox', { name });
      await user.clear(field);
      await user.tab();
      expect(field).toHaveValue('');
      expect(field).toBeInvalid();
      expect(screen.getByText('Campo obligatorio')).toBeInTheDocument();
      expect(save).toBeDisabled();
      await user.click(cancel);
      expect(field).toBeValid();
      expect(field).not.toHaveValue('');
    }

    expect(callsTo(fetchMock, 'PATCH', URL)).toHaveLength(0);
  });

  it('avisa si el servidor no puede medir la memoria', async () => {
    stubLimits({ ...LIMITS, memory_supported: false });

    renderRoute('/admin/run-limits');

    expect(await screen.findByText(/no puede medir la memoria de las ejecuciones/)).toBeInTheDocument();
  });

  it('sin el permiso no se ve en el menú ni se abre', async () => {
    stubApi({ ...session(USER) });

    renderRoute('/admin/run-limits');

    expect(await screen.findByText('Sin permiso')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Límites de las ejecuciones' })).not.toBeInTheDocument();
  });
});
