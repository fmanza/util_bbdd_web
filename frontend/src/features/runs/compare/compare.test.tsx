import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, stubApi } from '../../../test/api';
import { stubEventSource } from '../../../test/eventSource';
import {
  COMPARE_RUN,
  EVOLUTION,
  FINISHED,
  OLD_COMPARE_ID,
  RUN_ID,
  SCHEMA_DIFF,
} from '../../../test/fixtures_runs';
import { renderRoute } from '../../../test/render';
import { toRows } from './diffRows';

function stubCompare(extra: Record<string, Parameters<typeof stubApi>[0][string]> = {}) {
  stubEventSource();
  return stubApi({
    ...session(ADMIN),
    [`GET /api/v1/runs/${RUN_ID}`]: { body: COMPARE_RUN },
    [`GET /api/v1/runs/${RUN_ID}/diff`]: { body: SCHEMA_DIFF },
    [`GET /api/v1/runs/${RUN_ID}/artifacts/43/preview`]: { text: 'CREATE TABLE facturas (id INT);' },
    'GET /api/v1/projects/5/runs': {
      body: {
        items: [
          { ...COMPARE_RUN, id: RUN_ID },
          { ...FINISHED, operation: 'compare', id: OLD_COMPARE_ID, created_at: '2026-10-01T08:00:00Z' },
        ],
        total: 2,
      },
    },
    ...extra,
  });
}

describe('visor del diff', () => {
  it('enseña restricciones, acciones de las claves foráneas y lo que no se ha comparado', async () => {
    const table = {
      table_name: 'pedidos',
      status: 'modified',
      index_diffs: [
        {
          index_name: 'ix_lower',
          table_name: 'pedidos',
          status: 'added',
          source_unique: true,
          source_text: 'CREATE UNIQUE INDEX ix_lower ON pedidos (lower(a))',
        },
      ],
      fk_diffs: [
        {
          fk_name: 'fk_cliente',
          table_name: 'pedidos',
          status: 'modified',
          source_columns: 'cliente_id',
          source_reference: 'clientes ON DELETE CASCADE',
          source_referred_columns: 'id',
        },
      ],
      constraint_diffs: [
        { constraint_name: 'ck_a', constraint_type: 'CHECK', status: 'added', source_definition: '(a > 1)' },
        {
          constraint_name: '',
          constraint_type: 'PRIMARY KEY',
          status: 'modified',
          source_definition: 'a, b',
        },
      ],
    };
    const not_compared = [
      { code: 'NAME_CASE_COLLISION', object_name: 'T, t', detail: '' },
      { code: 'NUEVO', object_name: 'x', detail: 'y' },
      { code: 'OBJECTS_NOT_VISIBLE', object_name: 'nominas', detail: 'TABLES' },
      { code: 'OBJECTS_NOT_VISIBLE', object_name: '', detail: 'ROUTINES' },
    ];
    stubCompare({
      [`GET /api/v1/runs/${RUN_ID}/diff`]: { body: { ...SCHEMA_DIFF, table_diffs: [table], not_compared } },
    });

    renderRoute(`/runs/${RUN_ID}`);

    expect(await screen.findByText('4 elementos sin comparar')).toBeInTheDocument();
    expect(screen.getByText(/solo difieren en mayúsculas.*: T, t\./)).toBeInTheDocument();
    expect(screen.getByText('NUEVO x y')).toBeInTheDocument();
    expect(screen.getByText(/^Tablas que el usuario .* si faltan: nominas\.$/)).toBeInTheDocument();
    expect(screen.getByText(/^Rutinas: el usuario .*no tiene permiso para ver todo/)).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: /pedidos/ }));
    expect(await screen.findByRole('cell', { name: '(a > 1)' })).toBeInTheDocument();
    expect(screen.getByRole('cell', { name: 'PRIMARY KEY' })).toBeInTheDocument();
    expect(
      screen.getByRole('cell', { name: 'cliente_id → clientes ON DELETE CASCADE (id)' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('cell', { name: 'CREATE UNIQUE INDEX ix_lower ON pedidos (lower(a))' }),
    ).toBeInTheDocument();
  });

  it('resume, filtra y despliega las diferencias de tablas', async () => {
    stubCompare();
    const user = userEvent.setup();

    renderRoute(`/runs/${RUN_ID}`);

    expect(await screen.findByRole('heading', { name: 'Diferencias de esquema' })).toBeInTheDocument();
    expect((await screen.findByText('Tablas solo en origen')).nextSibling).toHaveTextContent('1');
    expect(screen.getByRole('tab', { name: 'Tablas (3)' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Vistas (1)' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /clientes/ }));
    expect(await screen.findByRole('cell', { name: 'Nulos' })).toBeInTheDocument();
    expect(screen.getByRole('cell', { name: 'ix_clientes_nombre' })).toBeInTheDocument();

    await user.selectOptions(screen.getByRole('combobox', { name: 'Estado' }), 'removed');
    expect(screen.getByRole('button', { name: /auditoria/ })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /facturas/ })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByRole('combobox', { name: 'Estado' }), 'all');
    await user.type(screen.getByRole('textbox', { name: 'Filtrar por nombre' }), 'fact');
    expect(screen.getByRole('button', { name: /facturas/ })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /auditoria/ })).not.toBeInTheDocument();
  });

  it('muestra la definición de una vista lado a lado y avisa del script SQL', async () => {
    stubCompare();
    const user = userEvent.setup();

    renderRoute(`/runs/${RUN_ID}`);
    await user.click(await screen.findByRole('tab', { name: 'Vistas (1)' }));
    await user.click(screen.getByRole('button', { name: /v_clientes/ }));

    const table = await screen.findByRole('table', { name: 'Definición: 2 líneas distintas' });
    expect(within(table).getByRole('columnheader', { name: 'Origen' })).toBeInTheDocument();
    expect(within(table).getByText('nombre', { exact: false })).toBeInTheDocument();
    expect(screen.getByText('El script SQL no se ha ejecutado')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Informes de la comparación' })).toBeInTheDocument();
    expect(screen.getByTitle('Informe HTML de la comparación')).toHaveAttribute(
      'sandbox',
      'allow-scripts allow-popups allow-downloads',
    );
  });

  it('compara con otra ejecución y avisa si origen o destino difieren', async () => {
    const fetchMock = stubCompare({
      [`GET /api/v1/runs/${RUN_ID}/diff/evolution`]: { body: EVOLUTION },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${RUN_ID}`);
    const select = await screen.findByRole('combobox', { name: 'Comparación anterior' });
    expect(
      within(select).queryByRole('option', { name: new RegExp(RUN_ID.slice(-8)) }),
    ).not.toBeInTheDocument();
    await user.selectOptions(select, OLD_COMPARE_ID);

    expect(await screen.findByText('Origen o destino distintos')).toBeInTheDocument();
    const table = screen.getByRole('table', { name: 'Evolución de las diferencias' });
    expect(within(table).getByRole('row', { name: /^Nueva/ })).toHaveTextContent('clientes.nombre (Nulos)');
    expect(within(table).getByRole('row', { name: /^Resuelta/ })).toHaveTextContent('pedidos');
    // Los contadores filtran la tabla y el CSV (ADR-016, regla 2).
    await user.click(screen.getByRole('button', { name: /^Resueltas/ }));
    expect(within(table).queryByRole('row', { name: /^Nueva/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'CSV de lo filtrado (1)' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'CSV de todo (2)' })).toBeInTheDocument();
    await waitFor(() => {
      const call = callsTo(fetchMock, 'GET', `/api/v1/runs/${RUN_ID}/diff/evolution`)[0];
      expect(call && new URL(call.url).searchParams.get('baseline')).toBe(OLD_COMPARE_ID);
    });
  });

  it('sin diferencias lo dice', async () => {
    stubCompare({
      [`GET /api/v1/runs/${RUN_ID}/diff`]: {
        body: {
          ...SCHEMA_DIFF,
          has_differences: false,
          table_diffs: [],
          view_diffs: [],
          summary: 'Sin diferencias',
        },
      },
    });

    renderRoute(`/runs/${RUN_ID}`);

    expect(await screen.findByText('Los dos esquemas son iguales en lo comparado.')).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: /Tablas/ })).not.toBeInTheDocument();
  });
});

describe('toRows', () => {
  it('empareja bloques eliminados y añadidos y rellena el lado corto', () => {
    const rows = toRows([
      { value: 'a\n' },
      { value: 'b\nc\n', removed: true },
      { value: 'B\n', added: true },
      { value: 'd\n', added: true },
    ]);

    expect(rows).toEqual([
      { source: { text: 'a', changed: false }, target: { text: 'a', changed: false } },
      { source: { text: 'b', changed: true }, target: { text: 'B', changed: true } },
      { source: { text: 'c', changed: true }, target: null },
      { source: null, target: { text: 'd', changed: true } },
    ]);
  });
});
