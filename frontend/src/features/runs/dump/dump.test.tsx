import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import {
  ADMIN as FULL_ADMIN,
  callsTo,
  session,
  type StubResponse,
  stubApi,
  without,
} from '../../../test/api';
import { stubEventSource } from '../../../test/eventSource';
import { FINISHED, RUN } from '../../../test/fixtures_runs';
import { renderRoute } from '../../../test/render';
import type { DumpPreview, DumpResult } from './useDump';

const PREVIEW_ID = '01JPREVPREVPREVPREVPREVPRE';
const DUMP_ID = '01JDUMPDUMPDUMPDUMPDUMPDUM';
// El admin de estas pruebas no tiene «data.write» salvo en `ALLOWED` (ADR-014: el rol base lo tiene todo).
const ADMIN = without(FULL_ADMIN, 'data.write');
const ALLOWED = FULL_ADMIN;

const PREVIEW: DumpPreview = {
  source_engine: 'postgresql',
  target_engine: 'mysql',
  source_schema: 'public',
  target_schema: null,
  truncate_target: false,
  read_consistency: 'off',
  row_count: 'exact',
  constraints_managed: true,
  load_order: ['clientes', 'pedidos', 'a', 'b', 'sueltas'],
  cycles: [['a', 'b']],
  structure_hash: 'h'.repeat(64),
  tables: [
    { table: 'clientes', target_table: 'clientes', position: 0, in_cycle: false, source_rows: 2, target_rows: 3, source_rows_estimated: false, target_rows_estimated: false,
      skipped_columns: ['email'], missing_target_columns: [], outside_references: [] },
    { table: 'pedidos', target_table: 'pedidos', position: 1, in_cycle: false, source_rows: 5, target_rows: 0, source_rows_estimated: false, target_rows_estimated: false,
      skipped_columns: [], missing_target_columns: ['alta'], outside_references: ['facturas'] },
    { table: 'a', target_table: 'a', position: 2, in_cycle: true, source_rows: 1, target_rows: 0, source_rows_estimated: false, target_rows_estimated: false,
      skipped_columns: [], missing_target_columns: [], outside_references: [] },
    { table: 'b', target_table: 'b', position: 3, in_cycle: true, source_rows: 1, target_rows: 0, source_rows_estimated: false, target_rows_estimated: false,
      skipped_columns: [], missing_target_columns: [], outside_references: [] },
    { table: 'sueltas', target_table: null, position: 4, in_cycle: false, source_rows: 1, target_rows: null, source_rows_estimated: false, target_rows_estimated: false,
      skipped_columns: [], missing_target_columns: [], outside_references: [] },
  ],
}; // prettier-ignore

const CONNECTIONS = [
  { id: 1, alias: 'origen', connection_id: 1, connection_name: 'Origen', db_type: 'postgresql', read_only: true,
    created_at: '2026-10-20T08:00:00Z' },
  { id: 2, alias: 'destino', connection_id: 2, connection_name: 'Destino', db_type: 'mysql', read_only: false,
    created_at: '2026-10-20T08:00:00Z' },
]; // prettier-ignore

function previewRun(overrides: Record<string, unknown> = {}) {
  return {
    ...FINISHED,
    id: PREVIEW_ID,
    operation: 'dump_preview',
    finished_at: new Date().toISOString(),
    params: { source_connection: 'origen', target_connection: 'destino' },
    my_role: 'owner',
    artifacts: [],
    ...overrides,
  };
}

function stubPreview({
  me = ALLOWED as object,
  preview = PREVIEW,
  run = previewRun(),
  connections = CONNECTIONS,
  post = { status: 202, body: { ...RUN, id: DUMP_ID, status: 'queued' } } as StubResponse,
} = {}) {
  stubEventSource();
  return stubApi({
    ...session(me),
    [`GET /api/v1/runs/${PREVIEW_ID}`]: { body: run },
    [`GET /api/v1/runs/${PREVIEW_ID}/dump-preview`]: { body: preview },
    'GET /api/v1/projects/5/connections': { body: connections },
    'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
    'POST /api/v1/projects/5/runs': post,
    [`GET /api/v1/runs/${DUMP_ID}`]: {
      body: { ...RUN, id: DUMP_ID, operation: 'dump_apply', status: 'queued', my_role: 'owner', artifacts: [],
              params: { preview_run: PREVIEW_ID, confirm: 'destino' } },
    }, // prettier-ignore
  });
}

async function openConfirm(user: ReturnType<typeof userEvent.setup>, label = /Volcar en «destino»/) {
  await user.click(await screen.findByRole('button', { name: label }));
  return screen.findByRole('dialog');
}

describe('vista previa del volcado', () => {
  it('muestra el orden, las notas por tabla y los avisos', async () => {
    stubPreview();

    renderRoute(`/runs/${PREVIEW_ID}`);

    const order = await screen.findByRole('table', { name: 'Orden de carga' });
    expect(within(order).getAllByRole('row')).toHaveLength(6);
    expect(within(order).getByText('no se copian: email')).toBeInTheDocument();
    expect(within(order).getAllByText('en ciclo')).toHaveLength(2);
    expect(within(order).getByText('no existe')).toBeInTheDocument();
    expect(screen.getByText(/No existen en el destino y no se cargarán: sueltas/)).toBeInTheDocument();
    expect(screen.getByText(/columnas obligatorias .* su carga fallará: pedidos/)).toBeInTheDocument();
    expect(screen.getByText(/ya tiene filas en clientes: se añadirán/)).toBeInTheDocument();
    expect(screen.getByText(/Hay 1 ciclo de FK/)).toBeInTheDocument();
  });

  it('marca con «≈» las filas estimadas con las estadísticas del motor', async () => {
    stubPreview({
      preview: {
        ...PREVIEW,
        row_count: 'estimate',
        tables: PREVIEW.tables.map((x, i) =>
          i === 0 ? { ...x, source_rows: 1200, source_rows_estimated: true } : x,
        ),
      },
    });

    renderRoute(`/runs/${PREVIEW_ID}`);

    const order = await screen.findByRole('table', { name: 'Orden de carga' });
    expect(within(order).getByText('≈ 1200')).toHaveAttribute(
      'title',
      'Estimado con las estadísticas del motor',
    );
    expect(within(order).queryAllByText(/^≈/)).toHaveLength(1);
    expect(screen.getByText(/≈ 1208 filas en origen \(estimadas\)/)).toBeInTheDocument();
  });

  it('agrupa los avisos de tipos del plan y, con más de diez, los filtra por tipo y los descarga (W-B5)', async () => {
    const narrowing = {
      code: 'TYPE_NARROWING',
      table: 'clientes',
      message: 'nombre: VARCHAR(200) en VARCHAR(50)',
    };
    stubPreview({
      preview: {
        ...PREVIEW,
        warnings: [
          narrowing,
          ...Array.from({ length: 11 }, (_, i) => ({
            code: 'NUEVO_CODIGO',
            table: null,
            message: `aviso ${i}`,
          })),
        ],
      },
    });

    const user = userEvent.setup();
    renderRoute(`/runs/${PREVIEW_ID}`);

    const alert = (await screen.findByText('Tipos y datos')).closest('[role="alert"]') as HTMLElement;
    const table = within(alert).getByRole('table', { name: 'Tipos y datos' });
    expect(within(table).getByText('Puede no caber')).toBeInTheDocument();
    expect(within(table).getByText('nombre: VARCHAR(200) en VARCHAR(50)')).toBeInTheDocument();
    // Un código sin traducir se muestra tal cual, y se ven los once.
    expect(within(table).getAllByText('NUEVO_CODIGO')).toHaveLength(11);
    expect(within(table).getByText('aviso 10')).toBeInTheDocument();
    await user.selectOptions(within(alert).getByRole('combobox', { name: 'Aviso' }), 'TYPE_NARROWING');
    expect(within(table).queryByText('NUEVO_CODIGO')).not.toBeInTheDocument();
    expect(within(alert).getByRole('button', { name: 'CSV de lo filtrado (1)' })).toBeInTheDocument();
    expect(within(alert).getByRole('button', { name: 'CSV de todo (12)' })).toBeInTheDocument();
  });

  it('separa las tablas hijas que quedan fuera del vaciado de los avisos de tipos', async () => {
    stubPreview({
      preview: {
        ...PREVIEW,
        warnings: [
          { code: 'TYPE_NARROWING', table: 'pedidos', message: 'no cabe' },
          { code: 'TRUNCATE_OUTSIDE_CHILDREN', table: 'clientes', message: 'facturas; quedan huérfanas' },
        ],
      },
    });

    renderRoute(`/runs/${PREVIEW_ID}`);

    const title = await screen.findByText('El vaciado afecta a tablas que no se vuelcan');
    const alert = title.closest('[role="alert"]') as HTMLElement;
    expect(within(alert).getByText(/clientes: facturas; quedan huérfanas/)).toBeInTheDocument();
    expect(within(alert).queryByText(/no cabe/)).not.toBeInTheDocument();
  });

  it('avisa aparte de que el vaciado puede afectar a tablas que no se ven (util_bbdd 11.1.0)', async () => {
    stubPreview({
      preview: {
        ...PREVIEW,
        warnings: [
          { code: 'TYPE_NARROWING', table: 'pedidos', message: 'no cabe' },
          { code: 'TRUNCATE_CHILDREN_UNKNOWN', table: null, message: 'El usuario no ve todas las tablas' },
        ],
      },
    });

    renderRoute(`/runs/${PREVIEW_ID}`);

    const title = await screen.findByText('El vaciado puede afectar a tablas que no se ven');
    const alert = title.closest('[role="alert"]') as HTMLElement;
    expect(within(alert).getByText('Hijas no visibles')).toBeInTheDocument();
    expect(within(alert).getByText(/El usuario no ve todas las tablas/)).toBeInTheDocument();
    expect(within(alert).queryByText(/no cabe/)).not.toBeInTheDocument();
    expect(screen.queryByText('El vaciado afecta a tablas que no se vuelcan')).not.toBeInTheDocument();
  });

  it('con lectura consistente lo indica y agrupa sus avisos aparte de los de tipos', async () => {
    stubPreview({
      preview: {
        ...PREVIEW,
        read_consistency: 'snapshot',
        warnings: [
          { code: 'TYPE_NARROWING', table: 'pedidos', message: 'no cabe' },
          { code: 'CONSISTENT_READ_SERIALIZED', table: null, message: 'de una en una' },
          { code: 'CONSISTENT_READ_NON_TRANSACTIONAL', table: 'sueltas', message: 'es MyISAM' },
        ],
      },
    });

    renderRoute(`/runs/${PREVIEW_ID}`);

    const alert = (await screen.findByText(/sueltas: es MyISAM/)).closest('[role="alert"]') as HTMLElement;
    expect(within(alert).getByText('Lectura consistente')).toBeInTheDocument();
    expect(within(alert).getByText('Sin paralelo')).toBeInTheDocument();
    expect(within(alert).queryByText(/no cabe/)).not.toBeInTheDocument();
    // La marca junto a la ruta y el título del aviso.
    expect(screen.getAllByText('Lectura consistente')).toHaveLength(2);
  });

  it('explica por qué no se puede volcar', async () => {
    stubPreview({ me: ADMIN });
    renderRoute(`/runs/${PREVIEW_ID}`);
    expect(await screen.findByText(/necesitas el permiso «Escribir datos»/)).toBeInTheDocument();
  });

  it('no se vuelca sobre un destino de solo lectura ni con una vista previa antigua', async () => {
    stubPreview({
      connections: [CONNECTIONS[0], { ...CONNECTIONS[1], read_only: true }] as typeof CONNECTIONS,
    });
    renderRoute(`/runs/${PREVIEW_ID}`);
    expect(await screen.findByText('La conexión destino «destino» es de solo lectura.')).toBeInTheDocument();
  });

  it('una vista previa de hace más de una hora pide repetirla', async () => {
    stubPreview({ run: previewRun({ finished_at: new Date(Date.now() - 61 * 60 * 1000).toISOString() }) });
    renderRoute(`/runs/${PREVIEW_ID}`);
    expect(await screen.findByText(/más de 60 minutos/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Volcar en/ })).not.toBeInTheDocument();
  });
});

describe('lanzar el volcado', () => {
  it('añadiendo: casilla y alias antes de enviar', async () => {
    const fetchMock = stubPreview();
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await openConfirm(user);
    const submit = within(dialog).getByRole('button', { name: 'Volcar ahora' });
    expect(within(dialog).queryByText('Se vaciará el destino')).not.toBeInTheDocument();
    expect(submit).toBeDisabled();
    await user.click(within(dialog).getByRole('checkbox', { name: /He revisado la vista previa/ }));
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
      'destino',
    );
    await user.click(submit);

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toEqual({
      operation: 'dump_apply',
      params: { preview_run: PREVIEW_ID, confirm: 'destino' },
    });
  });

  it('vaciando: muestra las filas que se borran y exige «VACIAR»', async () => {
    const fetchMock = stubPreview({ preview: { ...PREVIEW, truncate_target: true } });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await openConfirm(user, /Vaciar y volcar en «destino»/);
    expect(
      within(dialog).getByText('Se borrarán 3 filas que ya existen en las tablas destino.'),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole('checkbox', { name: /He revisado la vista previa/ }));
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
      'destino',
    );
    const submit = within(dialog).getByRole('button', { name: 'Volcar ahora' });
    expect(submit).toBeDisabled();
    await user.type(within(dialog).getByRole('textbox', { name: /Escribe «VACIAR»/ }), 'VACIAR');
    await user.click(submit);

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toMatchObject({
      params: { preview_run: PREVIEW_ID, confirm: 'destino', confirm_truncate: 'VACIAR' },
    });
  });

  it('vaciando con filas estimadas: dice que el recuento es aproximado', async () => {
    const tables = PREVIEW.tables.map((x) => ({ ...x, target_rows_estimated: x.target_rows !== null }));
    stubPreview({ preview: { ...PREVIEW, truncate_target: true, row_count: 'estimate', tables } });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await openConfirm(user, /Vaciar y volcar en «destino»/);
    expect(within(dialog).getByText(/alrededor de 3, según las estadísticas del motor/)).toBeInTheDocument();
    expect(within(dialog).queryByText(/Se borrarán 3 filas/)).not.toBeInTheDocument();
  });

  it('al cerrar y reabrir hay que volver a escribir la confirmación', async () => {
    stubPreview({ preview: { ...PREVIEW, truncate_target: true } });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await openConfirm(user, /Vaciar y volcar en «destino»/);
    await user.click(within(dialog).getByRole('checkbox', { name: /He revisado la vista previa/ }));
    await user.type(within(dialog).getByRole('textbox', { name: /Escribe «VACIAR»/ }), 'VACIAR');
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    const again = await openConfirm(user, /Vaciar y volcar en «destino»/);
    expect(within(again).getByRole('checkbox', { name: /He revisado la vista previa/ })).not.toBeChecked();
    expect(within(again).getByRole('textbox', { name: /Escribe «VACIAR»/ })).toHaveValue('');
  });

  it('el error de la API se ve dentro del modal', async () => {
    stubPreview({
      post: { status: 409, body: { title: 'Conflicto', status: 409, detail: 'Ya hay un volcado en curso.' } },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await openConfirm(user);
    await user.click(within(dialog).getByRole('checkbox', { name: /He revisado la vista previa/ }));
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
      'destino',
    );
    await user.click(within(dialog).getByRole('button', { name: 'Volcar ahora' }));

    expect(await within(dialog).findByText('Ya hay un volcado en curso.')).toBeInTheDocument();
  });
});

describe('resultado del volcado', () => {
  const RESULT: DumpResult = {
    load_order: ['clientes', 'pedidos'],
    cycles: [],
    report: true,
    tables: [
      { table: 'clientes', status: 'success', source_rows: 2, target_rows_before: 0, target_rows_after: 1,
        rows_rejected: 1, skipped_columns: [], position: 0, in_cycle: false, error: null },
      { table: 'pedidos', status: 'error', source_rows: 5, target_rows_before: 0, target_rows_after: 0,
        rows_rejected: 0, skipped_columns: [], position: 1, in_cycle: false,
        error: 'NOT NULL constraint failed: pedidos.alta' },
    ],
    constraints: [{ table: 'pedidos', constraint: 'fk_cli', status: 'failed', error: 'orphan rows' }],
    pk_sync: [],
    index_results: [],
    cancelled: false,
    completed_tables: [],
  }; // prettier-ignore

  it('avisa si el recuento no cuadra y dice por qué no se copió en el servidor', async () => {
    stubEventSource();
    const [first, second] = RESULT.tables;
    if (!first || !second) throw new Error('faltan tablas');
    const tables = [
      { ...first, row_difference: -3, server_copy: 'different_server' as const },
      {
        ...second,
        status: 'success' as const,
        error: null,
        row_difference: 0,
        server_copy: 'applied' as const,
      },
    ];
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DUMP_ID}`]: {
        body: {
          ...FINISHED, id: DUMP_ID, operation: 'dump_apply', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' },
        },
      },
      [`GET /api/v1/runs/${DUMP_ID}/dump-result`]: { body: { ...RESULT, tables, constraints: [] } },
    }); // prettier-ignore

    renderRoute(`/runs/${DUMP_ID}`);

    const alert = (await screen.findByText('El recuento de filas no cuadra')).closest('[role="alert"]');
    expect(alert).toHaveTextContent('esperadas en: clientes.');
    const table = screen.getByRole('table', { name: 'Tablas volcadas' });
    expect(within(table).getByText('−3')).toBeInTheDocument();
    expect(within(table).getByText('No: otro servidor')).toBeInTheDocument();
    expect(within(table).getByText('Aplicada')).toBeInTheDocument();
  });

  it('dice que el origen se leyó en un mismo momento y por qué no copió en el servidor', async () => {
    stubEventSource();
    const tables = RESULT.tables.map((x) => ({ ...x, server_copy: 'consistent_read' as const }));
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DUMP_ID}`]: {
        body: {
          ...FINISHED, id: DUMP_ID, operation: 'dump_apply', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' },
        },
      },
      [`GET /api/v1/runs/${DUMP_ID}/dump-result`]: { body: { ...RESULT, tables, consistent_read: 'shared' } },
    }); // prettier-ignore

    renderRoute(`/runs/${DUMP_ID}`);

    const alert = (await screen.findByText('Lectura consistente aplicada')).closest('[role="alert"]');
    expect(alert).toHaveTextContent('tal como estaban en un mismo momento');
    expect(screen.getAllByText('No: lectura consistente')).toHaveLength(2);
  });

  it('avisa de los índices que no se pudieron reconstruir', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DUMP_ID}`]: {
        body: {
          ...FINISHED, id: DUMP_ID, operation: 'dump_apply', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' },
        },
      },
      [`GET /api/v1/runs/${DUMP_ID}/dump-result`]: {
        body: {
          ...RESULT, constraints: [],
          index_results: [
            { table: 'pedidos', index: 'ix_alta', action: 'recreated', error: null },
            { table: 'pedidos', index: 'ix_cliente', action: 'failed', error: 'permission denied' },
          ],
        },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${DUMP_ID}`);

    const title = await screen.findByText('Hay índices sin reconstruir', { selector: 'span' });
    const alert = title.closest('[role="alert"]');
    expect(alert).toHaveTextContent('pedidos.ix_cliente');
    expect(alert).toHaveTextContent('permission denied');
    expect(alert).not.toHaveTextContent('ix_alta');
  });

  it('muestra filas, rechazos y constraints sin reactivar, sin relanzar ni cancelar', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DUMP_ID}`]: {
        body: {
          ...FINISHED, id: DUMP_ID, operation: 'dump_apply', status: 'failed', my_role: 'owner',
          error_code: 'dump_partial', error_message: 'Volcado incompleto',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' },
          artifacts: [{ id: 9, path: 'outputs/rejects/rechazos.csv', kind: 'rejects', mime: 'text/csv',
                        size_bytes: 10, sha256: 'a'.repeat(64), created_at: '2026-10-20T08:00:04Z', previewable: false }],
        },
      },
      [`GET /api/v1/runs/${DUMP_ID}/dump-result`]: { body: RESULT },
    }); // prettier-ignore

    renderRoute(`/runs/${DUMP_ID}`);

    const tables = await screen.findByRole('table', { name: 'Tablas volcadas' });
    expect(within(tables).getByText('NOT NULL constraint failed: pedidos.alta')).toBeInTheDocument();
    const constraints = screen.getByRole('table', { name: 'Constraints que no se reactivaron' });
    expect(constraints).toHaveTextContent('pedidos.fk_cli');
    // El estado no se recorta aunque el error sea largo (ADR-016, regla 6; ejecución 01MA8FB2… de 3.3.1).
    // jsdom no carga el CSS de Mantine: se mira el estilo en línea que pone NO_CLIP_BADGE en la raíz del Badge.
    const badge = within(constraints).getByText('Fallida').closest('.mantine-Badge-root');
    expect(badge?.getAttribute('style') ?? '').toMatch(/max-width:\s*none/);
    expect(screen.getByText('Hay filas apartadas')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver la vista previa' })).toHaveAttribute(
      'href',
      `/runs/${PREVIEW_ID}`,
    );
    expect(screen.queryByRole('button', { name: 'Relanzar' })).not.toBeInTheDocument();
  });

  it('un volcado cancelado lista las tablas que quedaron cargadas', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DUMP_ID}`]: {
        body: {
          ...FINISHED, id: DUMP_ID, operation: 'dump_apply', status: 'cancelled', my_role: 'owner',
          error_code: 'cancelled', params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${DUMP_ID}/dump-result`]: {
        body: { ...RESULT, report: false, tables: [], constraints: [], cancelled: true, completed_tables: ['clientes'] },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${DUMP_ID}`);

    expect(await screen.findByText('Cancelado entre lotes')).toBeInTheDocument();
    expect(screen.getByText(/Se cargó 1 tabla antes de cancelar/)).toBeInTheDocument();
    expect(screen.getByText('clientes')).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: 'Tablas volcadas' })).not.toBeInTheDocument();
    expect(screen.queryByText(/No se pudo generar el informe Excel/)).not.toBeInTheDocument();
  });

  it('un volcado en curso se cancela entre lotes tras confirmarlo', async () => {
    stubEventSource();
    const running = {
      ...RUN, id: DUMP_ID, operation: 'dump_apply', status: 'running', my_role: 'owner', artifacts: [],
      params: { preview_run: PREVIEW_ID, confirm: 'destino' },
    }; // prettier-ignore
    const fetchMock = stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DUMP_ID}`]: { body: running },
      [`POST /api/v1/runs/${DUMP_ID}/cancel`]: { status: 202, body: { ...running, cancel_requested: true } },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${DUMP_ID}`);

    await user.click(await screen.findByRole('button', { name: 'Cancelar' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cancelar el volcado' });
    expect(within(dialog).getByText(/las tablas ya terminadas quedan cargadas/)).toBeInTheDocument();
    expect(callsTo(fetchMock, 'POST', `/api/v1/runs/${DUMP_ID}/cancel`)).toHaveLength(0);
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar entre lotes' }));
    await waitFor(() => expect(callsTo(fetchMock, 'POST', `/api/v1/runs/${DUMP_ID}/cancel`)).toHaveLength(1));
    expect(screen.queryByText(/no se puede cancelar/)).not.toBeInTheDocument();
  });
});

describe('cancelar una restauración de constraints', () => {
  it('pide confirmación y avisa de lo que queda desactivado', async () => {
    stubEventSource();
    const id = '01JRESTRESTRESTRESTRESTRES';
    const running = {
      ...RUN, id, operation: 'dump_restore', status: 'running', my_role: 'owner', artifacts: [],
      params: { dump_run: DUMP_ID, confirm: 'destino' },
    }; // prettier-ignore
    const fetchMock = stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${id}`]: { body: running },
      [`POST /api/v1/runs/${id}/cancel`]: { status: 202, body: { ...running, cancel_requested: true } },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${id}`);
    await user.click(await screen.findByRole('button', { name: 'Cancelar' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cancelar la restauración' });
    expect(within(dialog).getByText(/seguirán desactivadas en el destino/)).toBeInTheDocument();
    expect(callsTo(fetchMock, 'POST', `/api/v1/runs/${id}/cancel`)).toHaveLength(0);
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar la restauración' }));
    await waitFor(() => expect(callsTo(fetchMock, 'POST', `/api/v1/runs/${id}/cancel`)).toHaveLength(1));
  });
});

describe('constraints sin restaurar', () => {
  const RESTORE_ID = '01JRESTRESTRESTRESTRESTRES';
  const PENDING = {
    pending: true, engine: 'mysql', target_connection: 'destino', tables: ['clientes', 'pedidos'], constraints: [],
    created_at: '2026-10-27T08:00:00+00:00', restore_run: null,
  }; // prettier-ignore

  function stubInterrupted(me: object, pending: object = PENDING) {
    stubEventSource();
    return stubApi({
      ...session(me),
      [`GET /api/v1/runs/${DUMP_ID}`]: {
        body: {
          ...FINISHED, id: DUMP_ID, operation: 'dump_apply', status: 'failed', my_role: 'owner',
          error_code: 'job_timeout', params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${DUMP_ID}/dump-constraints`]: { body: pending },
      'GET /api/v1/projects/5/connections': { body: CONNECTIONS },
      'POST /api/v1/projects/5/runs': { status: 202, body: { ...RUN, id: RESTORE_ID, status: 'queued' } },
      [`GET /api/v1/runs/${RESTORE_ID}`]: {
        body: { ...RUN, id: RESTORE_ID, operation: 'dump_restore', status: 'queued', artifacts: [],
                params: { dump_run: DUMP_ID, confirm: 'destino' } },
      },
    }); // prettier-ignore
  }

  it('el owner con permiso las restaura escribiendo el alias', async () => {
    const fetchMock = stubInterrupted(ALLOWED);
    const user = userEvent.setup();

    renderRoute(`/runs/${DUMP_ID}`);

    expect(await screen.findByText('Constraints sin restaurar')).toBeInTheDocument();
    expect(
      screen.getByText(/dejó 2 objetos con las constraints desactivadas en «destino»/),
    ).toBeInTheDocument();
    expect(screen.getByText('pedidos')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Restaurar constraints…' }));
    const dialog = await screen.findByRole('dialog', { name: 'Restaurar constraints' });
    const submit = within(dialog).getByRole('button', { name: 'Restaurar ahora' });
    expect(submit).toBeDisabled();
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
      'destino',
    );
    await user.click(submit);

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toEqual({
      operation: 'dump_restore',
      params: { dump_run: DUMP_ID, confirm: 'destino' },
    });
  });

  it('sin permiso se explica el motivo; con una restauración en marcha, se enlaza', async () => {
    stubInterrupted(ADMIN);

    const view = renderRoute(`/runs/${DUMP_ID}`);

    expect(await screen.findByText(/necesitas el permiso «Escribir datos»/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Restaurar constraints…' })).not.toBeInTheDocument();
    view.unmount();

    stubInterrupted(ALLOWED, { ...PENDING, restore_run: RESTORE_ID });
    renderRoute(`/runs/${DUMP_ID}`);

    expect(
      await screen.findByRole('link', { name: 'Hay una restauración en marcha: ver la ejecución' }),
    ).toHaveAttribute('href', `/runs/${RESTORE_ID}`);
  });
});
