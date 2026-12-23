import { fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { ADMIN, session, stubApi } from '../../test/api';
import { expectReachable, MAX_PAINTED, names, painted, SIZES } from '../../test/bigLists';
import { stubEventSource } from '../../test/eventSource';
import {
  COMPARE_RUN,
  EVOLUTION,
  FINISHED,
  MIGRATION_PLAN,
  MIGRATION_REPORT,
  OLD_COMPARE_ID,
  PLAN_RUN,
  RUN_ID,
  SCHEMA_DIFF,
} from '../../test/fixtures_runs';
import { renderRoute, renderWithProviders } from '../../test/render';
import type { MigrationReport, UndoReport } from './migrate/useMigrate';
import { PatternPreview } from './PatternPreview';

// Pantallas de resultados con muchos elementos (ADR-016, regla 2): ninguna pinta más de 100 ni esconde el resto.

type Body = Record<string, unknown>;

async function openRun(run: Body, routes: Record<string, unknown>) {
  stubEventSource();
  stubApi({
    ...session(ADMIN),
    [`GET /api/v1/runs/${RUN_ID}`]: { body: { ...FINISHED, artifacts: [], ...run, id: RUN_ID } },
    'GET /api/v1/projects/5/connections': { body: [] },
    'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
    ...Object.fromEntries(Object.entries(routes).map(([path, body]) => [`GET ${path}`, { body }])),
  });
  renderRoute(`/runs/${RUN_ID}`);
  return screen.findByRole('main');
}

const api = (path: string) => `/api/v1/runs/${RUN_ID}/${path}`;

const PREVIEW = {
  source_engine: 'postgresql',
  target_engine: 'mysql',
  source_schema: 'public',
  target_schema: null,
  truncate_target: false,
  read_consistency: 'off',
  row_count: 'exact',
  constraints_managed: true,
  load_order: [],
  cycles: [],
  structure_hash: 'h'.repeat(64),
  tables: [],
};
const RESULT = {
  load_order: [],
  cycles: [],
  report: true,
  tables: [],
  constraints: [],
  pk_sync: [],
  cancelled: false,
  completed_tables: [],
};
const DUMP_PARAMS = { preview_run: '01JPREVPREVPREVPREVPREVPRE', confirm: 'destino' };

const reference = (table: string) => ({
  table,
  constraint: 'fk',
  columns: ['id'],
  ref_schema: null,
  ref_table: 'fuera',
  ref_columns: ['id'],
  reason: 'table' as const,
  detail: '',
});
const UNDO: UndoReport = {
  dry_run: true,
  complete: false,
  cancelled: false,
  error: null,
  undone: [],
  kept: [],
};

/** Informe de una migración con esa lista; `mode` decide si es el modo seco o la aplicación. */
const reportScreen = (
  search: string,
  report: (items: string[]) => Partial<MigrationReport>,
  mode: 'dry_run' | 'apply' = 'dry_run',
): Screen => ({
  open: async (items) => {
    const main = await openRun(
      { operation: 'migrate_apply', params: { plan_run: 'p', target_connection: 'destino', mode } },
      { [api('migration-report')]: { ...MIGRATION_REPORT, mode, partial: true, ...report(items) } },
    );
    await screen.findByText('Comprobación parcial');
    return main;
  },
  search,
});

/** Lo que `migrate_undo` borraría o deja. */
const undoScreen = (key: 'undone' | 'kept'): Screen => ({
  open: async (items) => {
    const objects = items.map((name) => ({ kind: 'table', name, reason: 'has_rows', detail: '' }));
    const main = await openRun(
      { operation: 'migrate_undo', params: { apply_run: 'a', mode: 'dry_run' } },
      { [api('undo-report')]: { ...UNDO, [key]: objects } },
    );
    await screen.findByText(/^Se borrarían/);
    return main;
  },
  search: 'Buscar objeto o motivo',
});

interface Screen {
  /** Abre la pantalla con esos nombres y devuelve su raíz cuando ya se ve. */
  open: (items: string[]) => Promise<HTMLElement>;
  search: string;
  button?: RegExp;
}

const SCREENS: Record<string, Screen> = {
  'avisos de la vista previa del volcado (V3)': {
    open: async (items) => {
      const main = await openRun(
        { operation: 'dump_preview', params: { source_connection: 'a', target_connection: 'b' } },
        {
          [api('dump-preview')]: {
            ...PREVIEW,
            warnings: items.map((table) => ({ code: 'TYPE_NARROWING', table, message: 'no cabe' })),
          },
        },
      );
      await screen.findByText(/postgresql/);
      return main;
    },
    search: 'Buscar aviso',
  },
  'evolución de la comparación (V5)': {
    open: async (items) => {
      const main = await openRun(COMPARE_RUN, {
        [api('diff')]: { ...SCHEMA_DIFF, has_differences: false, table_diffs: [], view_diffs: [] },
        '/api/v1/projects/5/runs': {
          items: [{ ...FINISHED, operation: 'compare', id: OLD_COMPARE_ID }],
          total: 1,
        },
        [api('diff/evolution')]: {
          ...EVOLUTION,
          new: [],
          resolved: [],
          persisting: items.map((name) => ({
            kind: 'table',
            table: null,
            name,
            attribute: null,
            status: 'added',
            source: '',
            target: '',
          })),
        },
      });
      fireEvent.change(await screen.findByRole('combobox', { name: 'Comparación anterior' }), {
        target: { value: OLD_COMPARE_ID },
      });
      await screen.findByText('Origen o destino distintos');
      return main;
    },
    search: 'Buscar objeto',
  },
  '«No comparado» (V6)': {
    open: async (items) => {
      const main = await openRun(COMPARE_RUN, {
        [api('diff')]: {
          ...SCHEMA_DIFF,
          has_differences: false,
          table_diffs: [],
          view_diffs: [],
          not_compared: items.map((name) => ({
            code: 'DEFINITION_UNAVAILABLE',
            object_name: name,
            detail: '',
          })),
        },
      });
      await screen.findByText('Los dos esquemas son iguales en lo comparado.');
      return main;
    },
    search: 'Buscar elemento',
  },
  'tipos por columna del plan (V7)': {
    open: async (items) => {
      const main = await openRun(PLAN_RUN, {
        [api('plan')]: {
          ...MIGRATION_PLAN,
          warnings: items.map((table) => ({
            table,
            column: 'alta',
            category: 'TYPE',
            target_type: 'DATETIME(6)',
            message: '',
            severity: 'INFO',
            source_type: 'TIMESTAMPTZ',
            proposals: ['DATETIME(6)', 'VARCHAR(40)'],
            code: 'TYPE_CHOICE_AVAILABLE',
          })),
        },
      });
      await screen.findByRole('tab', { name: 'Resumen' });
      if (items.length) fireEvent.click(screen.getByRole('tab', { name: /^Tipos elegibles/ }));
      return main;
    },
    search: 'Buscar columna o tipo',
  },
  'FK que no encajan (V8)': {
    open: async (items) => {
      const main = await openRun(PLAN_RUN, {
        [api('plan')]: {
          ...MIGRATION_PLAN,
          warnings: [],
          fk_mismatches: items.map((table) => ({
            table,
            foreign_key: `fk_${table}`,
            column: 'cliente_id',
            column_type: 'DOUBLE',
            ref_table: 'clientes',
            ref_column: 'id',
            ref_type: 'INT(11)',
          })),
        },
      });
      await screen.findByRole('tab', { name: 'Resumen' });
      return main;
    },
    search: 'Buscar clave foránea',
  },
  'constraints del resultado del volcado (V8)': {
    open: async (items) => {
      const main = await openRun(
        { operation: 'dump_apply', params: DUMP_PARAMS },
        {
          [api('dump-result')]: {
            ...RESULT,
            report: false,
            constraints: items.map((table) => ({ table, constraint: 'fk', status: 'failed', error: 'x' })),
          },
        },
      );
      await screen.findByText(/No se pudo generar el informe Excel/);
      return main;
    },
    search: 'Buscar constraint',
  },
  'constraints sin restaurar (V8)': {
    open: async (items) => {
      const main = await openRun(
        { operation: 'dump_apply', params: DUMP_PARAMS },
        {
          [api('dump-constraints')]: {
            pending: true,
            engine: 'mysql',
            target_connection: 'destino',
            tables: [],
            constraints: items.map((table) => ({ table, constraint: 'fk' })),
            created_at: '2026-10-27T08:00:00+00:00',
            restore_run: null,
          },
        },
      );
      await screen.findByText('Constraints sin restaurar');
      return main;
    },
    search: 'Buscar constraint',
  },
  'tablas cargadas de un volcado cancelado (V8)': {
    open: async (items) => {
      const main = await openRun(
        { operation: 'dump_apply', status: 'cancelled', params: DUMP_PARAMS },
        { [api('dump-result')]: { ...RESULT, cancelled: true, completed_tables: items } },
      );
      await screen.findByText('Cancelado entre lotes');
      return main;
    },
    search: 'Buscar nombre',
    button: /^Ver los/,
  },
  'tablas de frontera (V9)': {
    open: async (items) => {
      const main = await openRun(PLAN_RUN, {
        [api('plan')]: {
          ...MIGRATION_PLAN,
          warnings: [],
          filter: { include: ['X*'], exclude: [] },
          frontier: items,
        },
      });
      await screen.findByText('Filtro de tablas');
      return main;
    },
    search: 'Buscar nombre',
    button: /^Ver los/,
  },
  'probar patrones (V9)': {
    open: async (items) => {
      stubApi({
        ...session(ADMIN),
        'GET /api/v1/connections/7/metadata/schemas/main': {
          body: {
            engine: 'sqlite',
            schema_name: 'main',
            database: null,
            fetched_at: '2026-10-22T08:00:00Z',
            size_bytes: 1,
            tables: items.map((name) => ({ name, comment: null, columns: 1 })),
            views: [],
            routines: [],
          },
        },
      });
      const { container } = renderWithProviders(
        <PatternPreview
          operation="dump_preview"
          views={false}
          connections={[
            {
              id: 1,
              alias: 'origen',
              connection_id: 7,
              connection_name: 'Origen',
              db_type: 'sqlite',
              read_only: true,
              created_at: '2026-10-20T08:00:00Z',
            },
          ]}
          connectionAlias="origen"
          schema="main"
          include={undefined}
          exclude={undefined}
        />,
      );
      fireEvent.click(screen.getByRole('button', { name: 'Probar patrones' }));
      await screen.findByText('Resultado en el schema main');
      return container;
    },
    search: 'Buscar nombre',
    button: /^Ver los/,
  },
  'objetos que ya existen en el destino (V4)': reportScreen('Buscar objeto', (items) => ({
    conflicts: items,
  })),
  'objetos que el destino rechaza (V4)': reportScreen('Buscar sentencia o error', (items) => ({
    objects: items.map((name) => ({ statement: `CREATE TABLE ${name}`, error: 'no se puede' })),
  })),
  'validación de vistas (V4)': reportScreen('Buscar vista', (items) => ({
    views: items.map((view) => ({ view, valid: false, error: 'no se puede', method: 'explain' })),
  })),
  'claves a tablas que faltan (V4)': reportScreen('Buscar clave', (items) => ({
    missing_references: items.map(reference),
  })),
  'claves sin crear (V4)': reportScreen(
    'Buscar clave',
    (items) => ({
      skipped: items.map((name, position) => ({ position, statement: 'x', reference: reference(name) })),
    }),
    'apply',
  ),
  'claves demasiado largas (V4)': reportScreen('Buscar clave', (items) => ({
    long_keys: items.map((table) => ({
      table,
      key: 'uk',
      columns: ['nombre'],
      size: 4000,
      limit: 3072,
      effect: 'rejected',
    })),
  })),
  'sentencias que fallaron (3.15.0)': reportScreen(
    'Buscar en la sentencia o el error',
    (items) => ({
      failures: items.map((name, i) => ({
        position: i + 1,
        statement: `CREATE TABLE ${name}`,
        error: 'ya existe',
        detail: null,
        caused_by: null,
      })),
    }),
    'apply',
  ),
  'objetos que se borrarían (3.15.0)': undoScreen('undone'),
  'objetos que se quedan (3.15.0)': undoScreen('kept'),
  'artefactos (V10)': {
    open: async (items) => {
      const main = await openRun(
        {
          operation: 'documentation',
          artifacts: items.map((name, id) => ({
            id,
            path: `outputs/otros/${name}.bin`,
            kind: 'other',
            mime: 'application/octet-stream',
            size_bytes: 10,
            sha256: 'a'.repeat(64),
            created_at: '2026-10-20T08:00:04Z',
            previewable: false,
          })),
        },
        {},
      );
      await screen.findByRole('heading', { name: 'Artefactos' });
      return main;
    },
    search: 'Buscar artefacto',
  },
};

describe.each(Object.entries(SCREENS))('%s', (_, { open, search, button }) => {
  it.each(SIZES)('con %i elementos pinta como mucho 100 y se llega al último', async (n) => {
    const root = await open(names(n));

    expect(painted(root)).toBeLessThanOrEqual(MAX_PAINTED);
    const last = names(n).at(-1);
    if (last) await expectReachable(root, last, { search, ...(button ? { open: button } : {}) });
  });
});

describe('CSV del informe de migración (V4)', () => {
  it('los fallos llevan la sentencia entera, la causa y de cuál son consecuencia', async () => {
    const blobs: Blob[] = [];
    vi.stubGlobal(
      'URL',
      Object.assign(URL, {
        createObjectURL: (blob: Blob) => {
          blobs.push(blob);
          return 'blob:x';
        },
        revokeObjectURL: () => undefined,
      }),
    );
    const statement = `CREATE TABLE a (${names(40).join(' INT, ')} INT)`;
    const main = await openRun(
      { operation: 'migrate_apply', params: { plan_run: 'p', target_connection: 'destino', mode: 'apply' } },
      {
        [api('migration-report')]: {
          ...MIGRATION_REPORT,
          mode: 'apply',
          failures: [{ position: 3, statement, error: '1005', detail: 'errno 150', caused_by: 2 }],
        },
      },
    );
    fireEvent.click(await within(main).findByRole('button', { name: 'CSV de todo (1)' }));
    const text = await blobs[0]?.text();
    expect(text).toContain('N.º;Sentencia;Error;Causa;Consecuencia de');
    expect(text).toContain(`${statement};1005;errno 150;2`);
  });
});

describe('letras en las listas de nombres de tabla (L4)', () => {
  it('las diferencias con más de 40 tablas se filtran por letra, y «Todas» lo quita', async () => {
    const main = await openRun(COMPARE_RUN, {
      [api('diff')]: {
        ...SCHEMA_DIFF,
        view_diffs: [],
        table_diffs: [...names(600), 'Ánodo'].map((table_name) => ({ table_name, status: 'added' })),
      },
    });
    const letters = await within(main).findByRole('group', { name: 'Letra inicial' });
    expect(within(letters).getByRole('button', { name: 'Todas' })).toHaveAttribute('aria-pressed', 'true');

    const list = within(main).getByRole('list', { name: 'Tablas' });
    fireEvent.click(within(letters).getByRole('button', { name: 'A' }));
    expect(within(list).getAllByRole('listitem')).toHaveLength(1);
    expect(within(main).getByRole('button', { name: /Ánodo/ })).toBeInTheDocument();
    fireEvent.click(within(letters).getByRole('button', { name: 'Todas' }));
    expect(within(list).getAllByRole('listitem')).toHaveLength(20);
  });
});
