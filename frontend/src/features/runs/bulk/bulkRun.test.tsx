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
import type { BulkPreview, BulkResult } from '../../bulk/useBulk';

const PREVIEW_ID = '01JPREVPREVPREVPREVPREVPRE';
const APPLY_ID = '01JBULKBULKBULKBULKBULKBUL';
// El admin de estas pruebas no tiene «data.write» salvo en `ALLOWED` (ADR-014: el rol base lo tiene todo).
const ADMIN = without(FULL_ADMIN, 'data.write');
const ALLOWED = FULL_ADMIN;

const PREVIEW: BulkPreview = {
  table: 'clientes',
  schema: 'public',
  operation: 'insert',
  rows: 3,
  columns: ['id', 'nombre'],
  mapping: { ID: 'id', nombre: 'nombre' },
  ignored_columns: ['notas'],
  primary_key: ['id'],
  errors: [],
  matches: 0,
  target_rows: 10,
  parallel: { workers: 1, reasons: [] },
  sample: [['1', 'Ana'], ['2', null]],
  sql_file: 'sql/carga_insert.sql',
  structure_hash: 'h'.repeat(64),
  target_engine: 'postgresql',
  upload_filename: 'clientes.csv',
  identity_always: [],
  autoincrement_pk: [],
  memory_warning: false,
  performance_hints: [],
  disable_indexes: false,
  verify_counts: true,
  unconvertible: [],
  timezone_dropped: [],
}; // prettier-ignore

const SQL_ARTIFACT = {
  id: 3, path: 'outputs/sql/carga_insert.sql', kind: 'sql', mime: 'text/plain', size_bytes: 80,
  sha256: 'b'.repeat(64), created_at: '2026-10-23T08:00:00Z', previewable: true,
}; // prettier-ignore

const CONNECTIONS = [
  { id: 2, alias: 'destino', connection_id: 2, connection_name: 'Destino', db_type: 'postgresql', read_only: false,
    created_at: '2026-10-20T08:00:00Z' },
]; // prettier-ignore

function previewRun(overrides: Record<string, unknown> = {}) {
  return {
    ...FINISHED,
    id: PREVIEW_ID,
    operation: 'bulk_preview',
    finished_at: new Date().toISOString(),
    params: { target_connection: 'destino', table: 'clientes' },
    my_role: 'owner',
    artifacts: [SQL_ARTIFACT],
    ...overrides,
  };
}

function stubPreview({
  me = ALLOWED as object,
  preview = PREVIEW,
  post = { status: 202, body: { ...RUN, id: APPLY_ID, status: 'queued' } } as StubResponse,
  params = {} as Record<string, unknown>,
} = {}) {
  stubEventSource();
  return stubApi({
    ...session(me),
    [`GET /api/v1/runs/${PREVIEW_ID}`]: {
      body: previewRun({ params: { target_connection: 'destino', table: 'clientes', ...params } }),
    },
    [`GET /api/v1/runs/${PREVIEW_ID}/bulk-preview`]: { body: preview },
    [`GET /api/v1/runs/${PREVIEW_ID}/artifacts/3/preview`]: {
      text: "INSERT INTO public.clientes (id, nombre) VALUES (1, 'Ana');\n",
    },
    'GET /api/v1/projects/5/connections': { body: CONNECTIONS },
    'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
    'POST /api/v1/projects/5/runs': post,
    [`GET /api/v1/runs/${APPLY_ID}`]: {
      body: { ...RUN, id: APPLY_ID, operation: 'bulk_apply', status: 'queued', my_role: 'owner', artifacts: [],
              params: { preview_run: PREVIEW_ID, confirm: 'destino' } },
    }, // prettier-ignore
  });
}

async function confirmBase(user: ReturnType<typeof userEvent.setup>, label: RegExp) {
  await user.click(await screen.findByRole('button', { name: label }));
  const dialog = await screen.findByRole('dialog');
  await user.click(within(dialog).getByRole('checkbox', { name: /He revisado la vista previa/ }));
  await user.type(
    within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
    'destino',
  );
  return dialog;
}

describe('vista previa de la carga', () => {
  it('muestra cifras, muestra de filas, columnas ignoradas y el SQL generado', async () => {
    stubPreview();
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(
      await screen.findByText('Insertar «clientes.csv» en public.clientes (destino)'),
    ).toBeInTheDocument();
    const sample = screen.getByRole('table', { name: 'Primeras filas' });
    expect(within(sample).getAllByRole('row')).toHaveLength(3);
    // En móvil la tabla se desplaza dentro de una región enfocable (jsdom no maqueta: el ancho lo mide el e2e).
    const region = screen.getByRole('region', { name: 'Primeras filas' });
    expect(region).toContainElement(sample);
    expect(region).toHaveAttribute('tabindex', '0');
    expect(screen.getByText('Columnas del fichero que no se cargan: notas.')).toBeInTheDocument();
    // SQL resaltado: el texto queda repartido en <span class="hljs-…">.
    await waitFor(() => expect(document.querySelector('.ubw-sql .hljs-keyword')).not.toBeNull());
    expect(document.querySelector('.ubw-sql')?.textContent).toContain('INSERT INTO public.clientes');
  });

  it.each([
    [{}, ['id'], 'Se insertarán los ids del fichero'],
    [{ exclude_autoincrement_pk: true }, ['id'], 'La BD asignará los ids'],
    [{ exclude_autoincrement_pk: true }, [], 'No hay clave primaria autoincremental que excluir'],
  ])('avisa de los ids del insert (%o, PK autoincremental %o)', async (params, autoPk, title) => {
    stubPreview({ preview: { ...PREVIEW, autoincrement_pk: autoPk }, params });
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(await screen.findByText(title)).toBeInTheDocument();
  });

  it('un fichero grande: SQL de muestra y aviso de memoria con plan paralelo', async () => {
    stubPreview({ preview: { ...PREVIEW, rows: 2_000_000, sql_sample_rows: 1000, memory_warning: true } });
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(await screen.findByText(/SQL de muestra: las primeras 1000 de 2000000 filas/)).toBeInTheDocument();
    expect(screen.getByText('El plan paralelo lee el fichero entero en memoria')).toBeInTheDocument();
  });

  it('avisos de rendimiento: driver lento y plan paralelo disponible; los desconocidos se ignoran', async () => {
    const hints = [
      { code: 'sqlserver_pymssql', params: {} },
      { code: 'parallel_available', params: { workers: 4 } },
      { code: 'futuro', params: {} },
    ];
    stubPreview({ preview: { ...PREVIEW, performance_hints: hints } });
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(await screen.findByText('SQL Server con pymssql: la carga será lenta')).toBeInTheDocument();
    expect(screen.getByText('Con plan paralelo, 4 hilos')).toBeInTheDocument();
    expect(screen.getByText(/repartiría esta carga en 4 hilos/)).toBeInTheDocument();
    expect(screen.queryByText(/futuro/)).not.toBeInTheDocument();
  });

  it('sin «Comprobar el recuento del destino»: filas de la tabla «sin contar»; con él, aviso si fue lento', async () => {
    stubPreview({ preview: { ...PREVIEW, target_rows: null, verify_counts: false } });
    const { unmount } = renderRoute(`/runs/${PREVIEW_ID}`);

    expect(await screen.findByText('Filas en la tabla')).toBeInTheDocument();
    expect(screen.getByText('Filas en la tabla').nextElementSibling).toHaveTextContent('sin contar');
    unmount();

    const hints = [{ code: 'target_count_slow', params: { seconds: 31 } }];
    stubPreview({ preview: { ...PREVIEW, target_rows: 23161133, performance_hints: hints } });
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(await screen.findByText('Contar la tabla destino tardó 31 s')).toBeInTheDocument();
    expect(
      screen.getByText(/repite la vista previa sin «Comprobar el recuento del destino»/),
    ).toBeInTheDocument();
  });

  it('avisa de los textos que no son del tipo de su columna y de las fechas que pierden la zona, sin impedir cargar', async () => {
    const unconvertible = [
      { column: 'alta', rows: 2 },
      { column: 'saldo', rows: 1 },
    ];
    stubPreview({ preview: { ...PREVIEW, unconvertible, timezone_dropped: ['alta'] } });
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(await screen.findByText('Hay valores que no son del tipo de su columna')).toBeInTheDocument();
    expect(screen.getByText('alta: 2 filas')).toBeInTheDocument();
    expect(screen.getByText('saldo: 1 fila')).toBeInTheDocument();
    expect(screen.getByText(/Las columnas alta no guardan la zona horaria/)).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Insertar en «destino»…' })).toBeInTheDocument();
  });

  it('avisos de la estrategia del UPDATE: fila a fila, privilegio sin comprobar y sin OPENJSON', async () => {
    const hints = [
      { code: 'update_row_by_row', params: { privilege: 'TEMP' } },
      { code: 'update_privilege_unverified', params: { privilege: 'CREATE TEMPORARY TABLES' } },
      { code: 'update_openjson_unavailable', params: {} },
    ];
    stubPreview({ preview: { ...PREVIEW, operation: 'update', performance_hints: hints } });
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(
      await screen.findByText('El UPDATE irá fila a fila: falta el privilegio TEMP'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('No se pudo comprobar el privilegio CREATE TEMPORARY TABLES'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('El UPDATE irá fila a fila: la base de datos no admite OPENJSON'),
    ).toBeInTheDocument();
  });

  it('sin PK autoincremental en el fichero no avisa de los ids', async () => {
    stubPreview();
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(await screen.findByText(/Insertar «clientes.csv» en public.clientes/)).toBeInTheDocument();
    expect(screen.queryByText('Se insertarán los ids del fichero')).not.toBeInTheDocument();
  });

  it('con errores de validación no deja cargar', async () => {
    stubPreview({ preview: { ...PREVIEW, errors: ['Faltan columnas obligatorias: alta'] } });
    renderRoute(`/runs/${PREVIEW_ID}`);

    expect(await screen.findByText('Faltan columnas obligatorias: alta')).toBeInTheDocument();
    expect(screen.getByText(/La vista previa tiene errores/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Insertar en/ })).not.toBeInTheDocument();
  });

  it('explica por qué no se puede cargar sin el permiso', async () => {
    stubPreview({ me: ADMIN });
    renderRoute(`/runs/${PREVIEW_ID}`);
    expect(await screen.findByText(/necesitas el permiso «Escribir datos»/)).toBeInTheDocument();
  });
});

describe('lanzar la carga', () => {
  it('insertar: casilla y alias', async () => {
    const fetchMock = stubPreview();
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await confirmBase(user, /Insertar en «destino»/);
    expect(within(dialog).queryByRole('textbox', { name: /número de filas/ })).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Cargar ahora' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toEqual({
      operation: 'bulk_apply',
      params: { preview_run: PREVIEW_ID, confirm: 'destino' },
    });
  });

  it('borrar: exige escribir el número exacto de filas afectadas', async () => {
    const fetchMock = stubPreview({ preview: { ...PREVIEW, operation: 'delete', matches: 2 } });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    expect(await screen.findByText('Filas que se borrarán')).toBeInTheDocument();
    const dialog = await confirmBase(user, /Borrar en «destino»/);
    expect(within(dialog).getByText('Se borrarán 2 filas')).toBeInTheDocument();
    const submit = within(dialog).getByRole('button', { name: 'Cargar ahora' });
    const rows = within(dialog).getByRole('textbox', { name: 'Escribe el número de filas afectadas' });
    await user.type(rows, '3');
    expect(submit).toBeDisabled();
    await user.clear(rows);
    await user.type(rows, '2');
    await user.click(submit);

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toEqual({
      operation: 'bulk_apply',
      params: { preview_run: PREVIEW_ID, confirm: 'destino', confirm_rows: 2 },
    });
  });

  it('con 0 filas afectadas hay que escribir el 0: el campo vacío no vale', async () => {
    stubPreview({ preview: { ...PREVIEW, operation: 'delete', matches: 0 } });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await confirmBase(user, /Borrar en «destino»/);
    const submit = within(dialog).getByRole('button', { name: 'Cargar ahora' });
    expect(submit).toBeDisabled();
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe el número de filas afectadas' }),
      '0',
    );
    expect(submit).toBeEnabled();
  });

  it('al cerrar y reabrir hay que volver a confirmar', async () => {
    stubPreview();
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await confirmBase(user, /Insertar en «destino»/);
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /Insertar en «destino»/ }));
    const again = await screen.findByRole('dialog');
    expect(within(again).getByRole('checkbox', { name: /He revisado la vista previa/ })).not.toBeChecked();
    expect(within(again).getByRole('textbox', { name: 'Escribe «destino» para confirmar' })).toHaveValue('');
  });

  it('una vista previa de carga no se relanza (la API la rechaza): se repite en la pestaña Carga', async () => {
    stubPreview();
    renderRoute(`/runs/${PREVIEW_ID}`);
    expect(await screen.findByRole('button', { name: 'Purgar' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Relanzar' })).not.toBeInTheDocument();
  });

  it('con índices desactivados: aviso del motor y casilla del DDL', async () => {
    const hints = [{ code: 'indexes_oracle', params: { indexes: 2 } }];
    const fetchMock = stubPreview({
      preview: { ...PREVIEW, target_engine: 'oracle', disable_indexes: true, performance_hints: hints },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    expect(await screen.findByText('Se desactivarán 2 índices secundarios')).toBeInTheDocument();
    expect(screen.getByText(/sql\/reconstruir_indices.sql/)).toBeInTheDocument();
    const dialog = await confirmBase(user, /Insertar en «destino»/);
    const submit = within(dialog).getByRole('button', { name: 'Cargar ahora' });
    expect(submit).toBeDisabled();
    await user.click(within(dialog).getByRole('checkbox', { name: /desactiva y reconstruye índices/ }));
    await user.click(submit);

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toEqual({
      operation: 'bulk_apply',
      params: { preview_run: PREVIEW_ID, confirm: 'destino', accept_index_ddl: true },
    });
  });

  it.each([
    ['ParallelPlan.atomic', { workers: 4, reasons: ['Más de 100 000 filas'], atomic: false }],
    ['vista previa anterior a la 1.5.0', { workers: 4, reasons: ['Más de 100 000 filas'] }],
  ])('en paralelo (%s): exige aceptar que no es atómica', async (_case, parallel) => {
    const fetchMock = stubPreview({ preview: { ...PREVIEW, parallel } });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    expect(await screen.findByText('Plan paralelo de 4 hilos: no es atómico')).toBeInTheDocument();
    const dialog = await confirmBase(user, /Insertar en «destino»/);
    const submit = within(dialog).getByRole('button', { name: 'Cargar ahora' });
    expect(submit).toBeDisabled();
    await user.click(within(dialog).getByRole('checkbox', { name: /con 4 hilos no es atómica/ }));
    await user.click(submit);

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toMatchObject({
      params: { accept_non_atomic: true },
    });
  });

  it('el error de la API se ve dentro del modal', async () => {
    stubPreview({
      post: {
        status: 409,
        body: { title: 'Conflicto', status: 409, detail: 'Ya hay una escritura en curso.' },
      },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${PREVIEW_ID}`);
    const dialog = await confirmBase(user, /Insertar en «destino»/);
    await user.click(within(dialog).getByRole('button', { name: 'Cargar ahora' }));
    expect(await within(dialog).findByText('Ya hay una escritura en curso.')).toBeInTheDocument();
  });
});

describe('resultado de la carga', () => {
  const RESULT: BulkResult = {
    operation: 'insert',
    table: 'clientes',
    rows: 3,
    committed: 3,
    matches: 0,
    target_rows_before: 10,
    target_rows_after: 12,
    verified: null,
    rejected: 1,
    cancelled: false,
    error: null,
    parallel: { workers: 2, reasons: [] },
    partitions: [
      { index: 0, rows: 2, error: null },
      { index: 1, rows: 1, error: 'duplicate key' },
    ],
    pk_sync: [],
    index_results: [],
    verify_counts: true,
  };

  it('muestra filas antes y después, apartadas y particiones, sin relanzar', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'failed', my_role: 'owner',
          error_code: 'bulk_partial', error_message: 'Carga incompleta',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: { body: RESULT },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    expect(await screen.findByText('Filas después')).toBeInTheDocument();
    expect(screen.getByText('12')).toBeInTheDocument();
    // Filas insertadas: lo que creció la tabla (12 − 10), no las 3 que util_bbdd cuenta como confirmadas (G37).
    expect(screen.getByText('Filas insertadas').nextElementSibling).toHaveTextContent('2');
    expect(screen.queryByText('Filas confirmadas')).not.toBeInTheDocument();
    expect(screen.queryByText('El recuento del destino no cuadra')).not.toBeInTheDocument();
    expect(screen.queryByText('No se cargó ninguna fila')).not.toBeInTheDocument();
    expect(screen.getByText('Hay filas apartadas')).toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Particiones' })).toHaveTextContent('duplicate key');
    expect(screen.getByRole('link', { name: 'Ver la vista previa' })).toHaveAttribute(
      'href',
      `/runs/${PREVIEW_ID}`,
    );
    expect(screen.queryByRole('button', { name: 'Relanzar' })).not.toBeInTheDocument();
  });

  it('avisa si el recuento del destino no cuadra con las filas confirmadas', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'succeeded', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: {
        body: { ...RESULT, rejected: 0, partitions: [], parallel: { workers: 1, reasons: [] }, target_rows_after: 11,
                verified: false },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    expect(await screen.findByText('El recuento del destino no cuadra')).toBeInTheDocument();
    expect(screen.getByText(/confirmó 3 filas, pero la tabla creció en 1/)).toBeInTheDocument();
  });

  it('sin recuento posterior muestra «—» y avisa de que la carga quedó sin verificar', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'succeeded', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      // Caso real: 7,4 M filas en MariaDB; el COUNT(*) posterior superó el read_timeout de 30 s.
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: {
        body: { ...RESULT, rejected: 0, partitions: [], target_rows_after: null, verified: null },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    expect(await screen.findByText('Carga confirmada sin verificar')).toBeInTheDocument();
    expect(screen.getByText('Filas después').nextElementSibling).toHaveTextContent('—');
    expect(screen.getByText('Filas insertadas').nextElementSibling).toHaveTextContent('3');
  });

  it('sin «Comprobar el recuento del destino»: antes y después «sin contar», sin aviso de fallo', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'succeeded', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: {
        body: { ...RESULT, rejected: 0, partitions: [], target_rows_before: null, target_rows_after: null,
                verified: null, verify_counts: false },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    expect(await screen.findByText('Sin comprobar el recuento del destino')).toBeInTheDocument();
    expect(screen.getByText('Filas antes').nextElementSibling).toHaveTextContent('sin contar');
    expect(screen.getByText('Filas después').nextElementSibling).toHaveTextContent('sin contar');
    expect(screen.getByText('Filas insertadas').nextElementSibling).toHaveTextContent('3');
    expect(screen.queryByText('Carga confirmada sin verificar')).not.toBeInTheDocument();
  });

  it('sin recuento, un borrado no cuenta las claves que no existían en el destino', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'succeeded', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: {
        body: { ...RESULT, operation: 'delete', rows: 2, committed: 2, matches: 1, rejected: 0, partitions: [],
                target_rows_before: null, target_rows_after: null, verified: null, verify_counts: false },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    expect(await screen.findByText('Sin comprobar el recuento del destino')).toBeInTheDocument();
    expect(screen.getByText('Filas borradas').nextElementSibling).toHaveTextContent('1');
  });

  it('avisa si no se cargó ninguna fila porque todas se apartaron', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'succeeded', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      // Caso real: 400 filas con la PK ya existente; util_bbdd las da por confirmadas y las aparta todas.
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: {
        body: { ...RESULT, rows: 400, committed: 400, matches: 400, rejected: 400, partitions: [],
                target_rows_before: 7386111, target_rows_after: 7386111 },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    expect(await screen.findByText('No se cargó ninguna fila')).toBeInTheDocument();
    expect(screen.getByText(/Las 400 filas del fichero se apartaron en rechazos.csv/)).toBeInTheDocument();
    expect(screen.getByText('Filas insertadas').nextElementSibling).toHaveTextContent('0');
    expect(screen.queryByText('Hay filas apartadas')).not.toBeInTheDocument();
  });

  it('muestra el ajuste del contador de la clave primaria', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'succeeded', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: {
        body: { ...RESULT, rejected: 0, partitions: [], pk_sync: [
          { column: 'id', status: 'synced', max_value: 1000400, error: null },
          { column: 'codigo', status: 'error', max_value: null, error: 'permission denied for sequence' },
        ] },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    const table = await screen.findByRole('table', { name: 'Contador de la clave primaria' });
    expect(table).toHaveTextContent('1000400');
    expect(table).toHaveTextContent('Ajustado');
    expect(table).toHaveTextContent('No se pudo ajustar: permission denied for sequence');
  });

  it('muestra los índices desactivados y avisa de los que no se restauraron', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'succeeded', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: {
        body: { ...RESULT, rejected: 0, partitions: [], index_results: [
          { index: 'ix_nombre', action: 'recreated', error: null },
          { index: 'ix_alta', action: 'failed', error: 'ORA-01652: unable to extend temp segment' },
        ] },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    const table = await screen.findByRole('table', { name: 'Índices desactivados durante la carga' });
    expect(table).toHaveTextContent('Vuelto a crear');
    expect(table).toHaveTextContent('No se pudo restaurar: ORA-01652');
    expect(screen.getByText('Hay índices sin restaurar')).toBeInTheDocument();
  });

  it('una carga cancelada dice si se deshizo entera o qué particiones quedan', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: {
        body: {
          ...FINISHED, id: APPLY_ID, operation: 'bulk_apply', status: 'cancelled', my_role: 'owner',
          params: { preview_run: PREVIEW_ID, confirm: 'destino' }, artifacts: [],
        },
      },
      [`GET /api/v1/runs/${APPLY_ID}/bulk-result`]: {
        body: { ...RESULT, rejected: 0, partitions: [], committed: 0, target_rows_after: 10, cancelled: true },
      },
    }); // prettier-ignore

    renderRoute(`/runs/${APPLY_ID}`);

    expect(await screen.findByText('Cancelada entre lotes')).toBeInTheDocument();
    expect(screen.getByText(/se deshizo entera/)).toBeInTheDocument();
  });

  it('una carga en curso se cancela entre lotes tras confirmarlo', async () => {
    stubEventSource();
    const running = {
      ...RUN, id: APPLY_ID, operation: 'bulk_apply', status: 'running', my_role: 'owner', artifacts: [],
      params: { preview_run: PREVIEW_ID, confirm: 'destino' },
    }; // prettier-ignore
    const fetchMock = stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${APPLY_ID}`]: { body: running },
      [`POST /api/v1/runs/${APPLY_ID}/cancel`]: { status: 202, body: { ...running, cancel_requested: true } },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${APPLY_ID}`);

    await user.click(await screen.findByRole('button', { name: 'Cancelar' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cancelar la carga' });
    expect(within(dialog).getByText(/se deshace entera/)).toBeInTheDocument();
    expect(callsTo(fetchMock, 'POST', `/api/v1/runs/${APPLY_ID}/cancel`)).toHaveLength(0);
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar entre lotes' }));
    await waitFor(() =>
      expect(callsTo(fetchMock, 'POST', `/api/v1/runs/${APPLY_ID}/cancel`)).toHaveLength(1),
    );
  });
});
