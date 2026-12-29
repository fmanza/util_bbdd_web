import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { ADMIN, callsTo, session, stubApi } from '../../test/api';
import { PROJECT, RUN } from '../../test/fixtures_runs';
import { renderRoute } from '../../test/render';
import type { Upload, UploadInfo } from './useBulk';

const UPLOAD: Upload = {
  id: '01JUPLOADUPLOADUPLOADUPLOA',
  filename: 'clientes.csv',
  kind: 'csv',
  size_bytes: 2048,
  sha256: 'a'.repeat(64),
  created_at: '2026-10-23T08:00:00Z',
  username: 'admin',
};

const INFO: UploadInfo = {
  columns: ['ID', 'nombre', 'notas'],
  sample: [['1', 'Ana', null]],
  renamed_columns: [],
  delimiter: ';',
  encoding: 'utf-8',
  sheets: null,
};

const CONNECTIONS = [
  { id: 2, alias: 'destino', connection_id: 2, connection_name: 'Destino', db_type: 'postgresql', read_only: false,
    created_at: '2026-10-20T08:00:00Z' },
]; // prettier-ignore

const COLUMNS = ['id', 'nombre', 'alta'].map((name, ordinal) => ({
  name,
  ordinal,
  data_type: 'TEXT',
  nullable: true,
}));

const TREE = {
  engine: 'postgresql',
  schema_name: 'public',
  database: null,
  fetched_at: '2026-10-30T08:00:00Z',
  size_bytes: 1024,
  tables: [{ name: 'clientes', comment: null, columns: 3 }],
  views: [{ name: 'v_clientes', comment: null, materialized: false }],
  routines: [],
};

/** Rutas comunes de la pestaña, para combinarlas con las del catálogo de cada test. */
function stubRoutes() {
  return Object.entries({
    ...session(ADMIN),
    'GET /api/v1/projects/5': { body: PROJECT },
    'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
    'GET /api/v1/projects/5/connections': { body: CONNECTIONS },
    'GET /api/v1/projects/5/uploads': { body: [UPLOAD] },
    [`GET /api/v1/projects/5/uploads/${UPLOAD.id}/info`]: { body: INFO },
    'GET /api/v1/connections/2/metadata/schemas/public/tables/clientes': {
      body: { name: 'clientes', columns: COLUMNS },
    },
    'POST /api/v1/projects/5/runs': { status: 202, body: { ...RUN, id: '01JNEWNEWNEWNEWNEWNEWNEWNE' } },
  });
}

/** `XMLHttpRequest` de la subida (con progreso): el test decide cuándo avanza y qué responde. */
class FakeXhr {
  static last: FakeXhr | null = null;
  static onSuccess: () => void = () => undefined;
  upload: {
    onprogress: ((event: { loaded: number; total: number; lengthComputable: boolean }) => void) | null;
  } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  withCredentials = false;
  status = 0;
  statusText = '';
  responseText = '';
  method = '';
  url = '';
  headers: Record<string, string> = {};
  body: unknown = null;
  aborted = false;

  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  getResponseHeader() {
    return null;
  }
  send(body: unknown) {
    this.body = body;
    FakeXhr.last = this;
  }
  abort() {
    this.aborted = true;
    this.onabort?.();
  }
  progress(loaded: number, total: number) {
    act(() => this.upload.onprogress?.({ loaded, total, lengthComputable: true }));
  }
  respond(status: number, body: unknown) {
    this.status = status;
    this.responseText = JSON.stringify(body);
    if (status < 300) FakeXhr.onSuccess();
    act(() => this.onload?.());
  }
}

function stubXhr(onSuccess: () => void = () => undefined) {
  FakeXhr.last = null;
  FakeXhr.onSuccess = onSuccess;
  vi.stubGlobal('XMLHttpRequest', FakeXhr);
}

function stubTab(initial: Upload[] = [UPLOAD], extra: Record<string, unknown> = {}) {
  let uploads = initial;
  stubXhr(() => {
    uploads = [UPLOAD];
  });
  return stubApi({
    ...session(ADMIN),
    'GET /api/v1/projects/5': { body: PROJECT },
    'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
    'GET /api/v1/projects/5/connections': { body: CONNECTIONS },
    'GET /api/v1/projects/5/uploads': () => ({ body: uploads }),
    [`DELETE /api/v1/projects/5/uploads/${UPLOAD.id}`]: { status: 204 },
    [`GET /api/v1/projects/5/uploads/${UPLOAD.id}/info`]: { body: INFO },
    'GET /api/v1/connections/2/metadata/schemas/public/tables/clientes': {
      body: { name: 'clientes', columns: COLUMNS },
    },
    'POST /api/v1/projects/5/runs': { status: 202, body: { ...RUN, id: '01JNEWNEWNEWNEWNEWNEWNEWNE' } },
    ...extra,
  } as Parameters<typeof stubApi>[0]);
}

async function openTab(user: ReturnType<typeof userEvent.setup>) {
  renderRoute('/projects/5');
  await user.click(await screen.findByRole('tab', { name: 'Carga' }));
}

describe('pestaña Carga', () => {
  it('sube un fichero como multipart con su progreso y lo deja elegido', async () => {
    stubTab([], { 'GET /api/v1/auth/me/storage': { body: { upload_max_mb: 1024 } } });
    const user = userEvent.setup();

    await openTab(user);
    expect(await screen.findByText('Todavía no hay ficheros en este proyecto.')).toBeInTheDocument();
    expect(await screen.findByText(/Máximo 1024 MB/)).toBeInTheDocument();
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    await user.upload(input as HTMLInputElement, new File(['ID;nombre\n1;Ana\n'], 'clientes.csv'));
    await user.click(screen.getByRole('button', { name: 'Subir' }));

    await waitFor(() => expect(FakeXhr.last).not.toBeNull());
    const xhr = FakeXhr.last as FakeXhr;
    expect([xhr.method, xhr.url, xhr.body instanceof FormData]).toEqual([
      'POST',
      '/api/v1/projects/5/uploads',
      true,
    ]);
    expect((xhr.body as FormData).get('file')).toBeInstanceOf(File);
    xhr.progress(512 * 1024, 1024 * 1024);
    expect(await screen.findByText('Subiendo: 50 % (512 KB de 1 MB)')).toBeInTheDocument();
    xhr.respond(201, UPLOAD);
    expect(await screen.findByRole('combobox', { name: 'Fichero' })).toHaveValue(UPLOAD.id);
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
    // El final de la subida se anuncia: la barra de progreso solo desaparece.
    expect(screen.getAllByRole('status').some((region) => region.textContent?.includes('clientes.csv'))).toBe(
      true,
    );
  });

  it('un fichero recién subido no hereda el separador ni la codificación del anterior', async () => {
    const NEXT: Upload = { ...UPLOAD, id: '01JNEXTNEXTNEXTNEXTNEXTNEX', filename: 'pedidos.csv' };
    let uploads = [UPLOAD];
    const fetchMock = stubTab([UPLOAD], {
      'GET /api/v1/projects/5/uploads': () => ({ body: uploads }),
      [`GET /api/v1/projects/5/uploads/${NEXT.id}/info`]: { body: INFO },
    });
    stubXhr(() => {
      uploads = [UPLOAD, NEXT];
    });
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    await user.selectOptions(await screen.findByRole('combobox', { name: /^Separador/ }), '|');
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    await user.upload(input as HTMLInputElement, new File(['ID;nombre\n1;Ana\n'], 'pedidos.csv'));
    await user.click(screen.getByRole('button', { name: 'Subir' }));
    await waitFor(() => expect(FakeXhr.last).not.toBeNull());
    (FakeXhr.last as FakeXhr).respond(201, NEXT);

    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Fichero' })).toHaveValue(NEXT.id));
    expect(await screen.findByRole('combobox', { name: /^Separador/ })).toHaveValue('');
    const info = callsTo(fetchMock, 'GET', `/api/v1/projects/5/uploads/${NEXT.id}/info`);
    expect(info.map((request) => new URL(request.url).searchParams.get('delimiter'))).toEqual([null]);
  });

  it('cancela una subida sin mostrar un error', async () => {
    stubTab([]);
    const user = userEvent.setup();

    await openTab(user);
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    await user.upload(input as HTMLInputElement, new File(['x'], 'grande.csv'));
    await user.click(await screen.findByRole('button', { name: 'Subir' }));
    await user.click(await screen.findByRole('button', { name: 'Cancelar la subida' }));

    expect(FakeXhr.last?.aborted).toBe(true);
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Cancelar la subida' })).not.toBeInTheDocument(),
    );
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('avisa antes de subir un fichero mayor que el máximo y muestra el 413 del servidor', async () => {
    stubTab([], { 'GET /api/v1/auth/me/storage': { body: { upload_max_mb: 1 } } });
    const user = userEvent.setup();

    await openTab(user);
    await screen.findByText(/Máximo 1 MB/);
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    await user.upload(input as HTMLInputElement, new File(['x'.repeat(2 * 1024 * 1024)], 'grande.csv'));

    expect(await screen.findByText('El fichero ocupa 2 MB y el máximo es 1 MB.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Subir' })).toBeDisabled();

    await user.upload(input as HTMLInputElement, new File(['x'], 'poco.csv'));
    await user.click(screen.getByRole('button', { name: 'Subir' }));
    await waitFor(() => expect(FakeXhr.last).not.toBeNull());
    (FakeXhr.last as FakeXhr).respond(413, {
      title: 'El fichero es demasiado grande',
      status: 413,
      detail: 'El máximo es 1 MB.',
    });
    expect(await screen.findByText('El máximo es 1 MB.')).toBeInTheDocument();
  });

  it('borra un fichero', async () => {
    const fetchMock = stubTab();
    const user = userEvent.setup();

    await openTab(user);
    await user.click(await screen.findByRole('button', { name: 'Borrar clientes.csv' }));
    await waitFor(() =>
      expect(callsTo(fetchMock, 'DELETE', `/api/v1/projects/5/uploads/${UPLOAD.id}`)).toHaveLength(1),
    );
  });

  it('propone el mapeo por nombre y lanza la vista previa', async () => {
    const fetchMock = stubTab();
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Operación' }), 'update');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Conexión destino' }), 'destino');
    await user.type(screen.getByRole('combobox', { name: /Schema destino/ }), 'public');
    await user.type(screen.getByRole('combobox', { name: 'Tabla destino' }), 'clientes');

    // Con las columnas de la tabla, el mapeo se ofrece como desplegables con la propuesta por nombre.
    const idTarget = await screen.findByRole('combobox', { name: 'Columna de la tabla para «ID»' });
    expect(idTarget).toHaveValue('id');
    expect(screen.getByRole('combobox', { name: 'Columna de la tabla para «notas»' })).toHaveValue('');
    expect(screen.getByText('Separador')).toBeInTheDocument();
    await user.selectOptions(screen.getByRole('combobox', { name: 'Columna de la tabla para «nombre»' }), '');
    await user.click(screen.getByRole('button', { name: 'Vista previa' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toEqual({
      operation: 'bulk_preview',
      params: {
        upload: UPLOAD.id,
        target_connection: 'destino',
        target_schema: 'public',
        table: 'clientes',
        operation: 'update',
        mapping: { ID: 'id' },
        on_error: 'raise',
        parallel: false,
        verify_counts: true,
        timezone_policy: 'naive',
      },
    });
  });

  it('avisa de las columnas repetidas de la cabecera y deja asignar cada una', async () => {
    stubTab([UPLOAD], {
      [`GET /api/v1/projects/5/uploads/${UPLOAD.id}/info`]: {
        body: {
          ...INFO,
          columns: ['ID', 'nombre', 'nombre.1'],
          sample: [['1', 'Ana', 'Lugo']],
          renamed_columns: ['nombre.1'],
        },
      },
    });
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    const title = await screen.findByText('La cabecera repite nombres de columna');
    expect(title.closest('[role="alert"]')).toHaveTextContent('llevan un número al final: nombre.1.');

    const first = screen.getByRole('textbox', { name: 'Columna de la tabla para «nombre»' });
    const second = screen.getByRole('textbox', { name: 'Columna de la tabla para «nombre.1»' });
    await user.clear(second);
    await user.type(second, 'ciudad');
    expect(first).toHaveValue('nombre');
    expect(second).toHaveValue('ciudad');
  });

  it('mientras lee el fichero lo indica y explica por qué no se puede lanzar la vista previa', async () => {
    let release: () => void = () => undefined;
    const slowInfo = new Promise<void>((resolve) => {
      release = resolve;
    });
    stubTab([UPLOAD], {
      [`GET /api/v1/projects/5/uploads/${UPLOAD.id}/info`]: async () => {
        await slowInfo;
        return { body: INFO };
      },
    });
    const user = userEvent.setup();

    await openTab(user);
    expect(await screen.findByText('Elige o sube un fichero.')).toBeInTheDocument();
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);

    expect(await screen.findByText('Leyendo el fichero…')).toBeInTheDocument();
    expect(screen.getByText('Esperando a leer las columnas del fichero…')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Vista previa' })).toBeDisabled();

    release();
    expect(await screen.findByText('Elige la conexión destino.')).toBeInTheDocument();
    expect(screen.queryByText('Leyendo el fichero…')).not.toBeInTheDocument();
    await user.selectOptions(screen.getByRole('combobox', { name: 'Conexión destino' }), 'destino');
    expect(await screen.findByText('Escribe o elige la tabla.')).toBeInTheDocument();
    await user.type(screen.getByRole('combobox', { name: 'Tabla destino' }), 'clientes');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Vista previa' })).toBeEnabled());
    expect(screen.queryByText('Escribe o elige la tabla.')).not.toBeInTheDocument();
  });

  it('ofrece los schemas y las tablas de la conexión destino', async () => {
    const fetchMock = stubApi({
      ...Object.fromEntries(stubRoutes()),
      'GET /api/v1/connections/2/metadata/schemas': {
        body: {
          default: 'public',
          schemas: [
            { name: 'public', system: false, cached: true },
            { name: 'ventas', system: false, cached: false },
            { name: 'pg_catalog', system: true, cached: false },
          ],
        },
      },
      'GET /api/v1/connections/2/metadata/schemas/public': { body: TREE },
    });
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Conexión destino' }), 'destino');

    const schema = screen.getByRole('combobox', { name: /Schema destino/ });
    await waitFor(() => expect(schema).toHaveAttribute('placeholder', 'public'));
    // jsdom no posiciona el desplegable de Mantine (queda con display: none): opciones con `hidden`, elección
    // con el teclado.
    await user.click(schema);
    expect(await screen.findByRole('option', { name: 'ventas', hidden: true })).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: 'pg_catalog', hidden: true })).not.toBeInTheDocument();
    await user.keyboard('{Escape}');

    // Sin schema elegido, las tablas son las del schema de la conexión; las vistas no se ofrecen.
    const table = screen.getByRole('combobox', { name: 'Tabla destino' });
    await user.click(table);
    expect(await screen.findByRole('option', { name: 'clientes', hidden: true })).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: 'v_clientes', hidden: true })).not.toBeInTheDocument();
    await user.keyboard('{ArrowDown}{Enter}');
    expect(table).toHaveValue('clientes');
    expect(await screen.findByRole('combobox', { name: 'Columna de la tabla para «ID»' })).toHaveValue('id');

    await user.click(screen.getByRole('button', { name: 'Vista previa' }));
    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as {
      params: Record<string, unknown>;
    };
    expect(body.params).toMatchObject({ target_connection: 'destino', table: 'clientes' });
    expect(body.params).not.toHaveProperty('target_schema');
  });

  it('marca la PK autoincremental del mapeo y ofrece que la asigne la BD', async () => {
    const fetchMock = stubApi({
      ...Object.fromEntries(stubRoutes()),
      'GET /api/v1/connections/2/metadata/schemas': {
        body: { default: 'public', schemas: [{ name: 'public', system: false, cached: true }] },
      },
      'GET /api/v1/connections/2/metadata/schemas/public': { body: TREE },
      'GET /api/v1/connections/2/metadata/schemas/public/tables/clientes': {
        body: {
          name: 'clientes',
          columns: COLUMNS.map((c) => (c.name === 'id' ? { ...c, identity: 'by default' } : c)),
          primary_key: { name: 'pk_clientes', columns: ['id'] },
        },
      },
    });
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Conexión destino' }), 'destino');
    await user.type(screen.getByRole('combobox', { name: 'Tabla destino' }), 'clientes');

    // «ID» del fichero va a «id», PK que asigna la BD: marca en el mapeo y aviso.
    expect(await screen.findByText('clave primaria · la asigna la BD')).toBeInTheDocument();
    expect(screen.getByText('El fichero trae la clave primaria autoincremental')).toBeInTheDocument();

    // Excluyentes: activar «que la BD asigne los ids» apaga «conservar los valores».
    const identity = screen.getByRole('switch', { name: /^Conservar los valores de columnas identity/ });
    await user.click(identity);
    await user.click(screen.getByRole('switch', { name: /^Que la BD asigne los ids/ }));
    expect(identity).not.toBeChecked();
    expect(screen.queryByText('El fichero trae la clave primaria autoincremental')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Vista previa' }));
    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as {
      params: Record<string, unknown>;
    };
    expect(body.params).toMatchObject({ exclude_autoincrement_pk: true, override_identity: false });
  });

  it('si el catálogo no se puede leer, el schema y la tabla se escriben a mano', async () => {
    stubApi({
      ...Object.fromEntries(stubRoutes()),
      'GET /api/v1/connections/2/metadata/schemas': {
        status: 404,
        body: { type: 'about:blank', title: 'No encontrada', status: 404, code: 'not_found' },
      },
    });
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Conexión destino' }), 'destino');

    expect(
      await screen.findByText('No se pudo leer el catálogo de la conexión: escríbelo a mano.'),
    ).toBeInTheDocument();
    await user.type(screen.getByRole('combobox', { name: /Schema destino/ }), 'ventas');
    await user.type(screen.getByRole('combobox', { name: 'Tabla destino' }), 'pedidos');
    expect(screen.getByRole('button', { name: 'Vista previa' })).toBeEnabled();
  });

  it('explica cómo se leen el separador y la codificación del CSV', async () => {
    stubTab();
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);

    expect(await screen.findByText(/Se detectan solos: el separador/)).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Separador' })).toHaveDisplayValue('Automático (;)');
  });

  it('en un insert ofrece ajustar el contador y, en PostgreSQL, conservar los ids identity', async () => {
    const fetchMock = stubTab();
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Conexión destino' }), 'destino');
    await user.type(screen.getByRole('combobox', { name: 'Tabla destino' }), 'clientes');

    expect(screen.getByText(/pon la clave primaria en «\(no cargar\)»/)).toBeInTheDocument();
    // Fuera del insert no aplican: ni se ofrecen ni se envían.
    await user.selectOptions(screen.getByRole('combobox', { name: 'Operación' }), 'update');
    expect(screen.queryByRole('switch', { name: /Ajustar el contador/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('switch', { name: /Conservar los valores/ })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByRole('combobox', { name: 'Operación' }), 'insert');

    expect(
      screen.getByRole('switch', { name: /^Ajustar el contador de la clave primaria tras cargar/ }),
    ).toBeChecked();
    const identity = screen.getByRole('switch', { name: /^Conservar los valores de columnas identity/ });
    expect(identity).not.toBeChecked();
    await user.click(identity);
    await user.click(screen.getByRole('button', { name: 'Vista previa' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as {
      params: Record<string, unknown>;
    };
    expect(body.params).toMatchObject({
      operation: 'insert',
      sync_pk_sequences: true,
      override_identity: true,
    });
  });

  it('desactivar índices: solo en el insert y combinable con el plan paralelo', async () => {
    const fetchMock = stubTab();
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Conexión destino' }), 'destino');
    await user.type(screen.getByRole('combobox', { name: 'Tabla destino' }), 'clientes');

    await user.selectOptions(screen.getByRole('combobox', { name: 'Operación' }), 'delete');
    expect(screen.queryByRole('switch', { name: /^Desactivar los índices/ })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByRole('combobox', { name: 'Operación' }), 'insert');

    const indexes = screen.getByRole('switch', { name: /^Desactivar los índices secundarios/ });
    const parallel = screen.getByRole('switch', { name: /^Plan paralelo automático/ });
    await user.click(parallel);
    await user.click(indexes);
    expect(indexes).toBeChecked();
    expect(parallel).toBeChecked();
    await user.click(screen.getByRole('button', { name: 'Vista previa' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as {
      params: Record<string, unknown>;
    };
    expect(body.params).toMatchObject({ operation: 'insert', parallel: true, disable_indexes: true });
  });

  it('comprobar el recuento del destino: activado por defecto y se puede desactivar en cualquier operación', async () => {
    const fetchMock = stubTab();
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Conexión destino' }), 'destino');
    await user.type(screen.getByRole('combobox', { name: 'Tabla destino' }), 'clientes');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Operación' }), 'delete');

    const verify = screen.getByRole('switch', { name: /^Comprobar el recuento del destino/ });
    expect(verify).toBeChecked();
    await user.click(verify);
    const utc = screen.getByRole('switch', { name: /^Guardar en UTC las fechas con zona/ });
    expect(utc).not.toBeChecked();
    await user.click(utc);
    await user.click(screen.getByRole('button', { name: 'Vista previa' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as {
      params: Record<string, unknown>;
    };
    expect(body.params).toMatchObject({
      operation: 'delete',
      verify_counts: false,
      timezone_policy: 'utc',
    });
  });

  it('con un Parquet no hay separador, codificación ni hoja que elegir', async () => {
    const PARQUET: Upload = {
      ...UPLOAD,
      id: '01JPARQPARQPARQPARQPARQPAR',
      filename: 'datos.parquet',
      kind: 'parquet',
    };
    stubApi({
      ...Object.fromEntries(stubRoutes()),
      'GET /api/v1/projects/5/uploads': { body: [PARQUET] },
      [`GET /api/v1/projects/5/uploads/${PARQUET.id}/info`]: {
        body: { ...INFO, delimiter: null, encoding: null, sheets: null },
      },
    });
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), PARQUET.id);

    expect(
      await screen.findByText(/Parquet: las columnas y sus tipos vienen en el fichero/),
    ).toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: 'Separador' })).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: /^Hoja/ })).not.toBeInTheDocument();
  });

  it('el selector admite .csv, .csv.gz, .xlsx y .parquet', async () => {
    stubTab();
    const user = userEvent.setup();

    await openTab(user);

    const input = document.querySelector('input[type="file"]');
    expect(input).toHaveAttribute('accept', '.csv,.csv.gz,.xlsx,.parquet');
  });

  it('con un Excel, una hoja vacía (o que falla) deja elegir otra', async () => {
    const XLSX: Upload = {
      ...UPLOAD,
      id: '01JXLSXXLSXXLSXXLSXXLSXXLS',
      filename: 'libro.xlsx',
      kind: 'xlsx',
    };
    const SHEETS = ['Vacía', 'Rota', 'Datos'];
    stubApi({
      ...Object.fromEntries(stubRoutes()),
      'GET /api/v1/projects/5/uploads': { body: [XLSX] },
      [`GET /api/v1/projects/5/uploads/${XLSX.id}/info`]: (request) => {
        const sheet = new URL(request.url).searchParams.get('sheet');
        if (sheet === 'Rota') {
          return { status: 422, body: { type: 'about:blank', title: 'El fichero no es válido', status: 422,
                                        detail: 'No se pudo leer el fichero (ValueError).' } }; // prettier-ignore
        }
        return sheet === 'Datos'
          ? { body: { ...INFO, delimiter: null, encoding: null, sheets: SHEETS } }
          : { body: { columns: [], sample: [], sheets: SHEETS } }; // la primera hoja está vacía
      },
    });
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), XLSX.id);

    expect(
      await screen.findByText('La hoja «Vacía» está vacía: elige otra hoja del libro.'),
    ).toBeInTheDocument();
    const sheet = screen.getByRole('combobox', { name: /^Hoja/ });
    expect(screen.queryByRole('combobox', { name: 'Separador' })).not.toBeInTheDocument();

    await user.selectOptions(sheet, 'Rota');
    expect(await screen.findByText('No se pudo leer el fichero (ValueError).')).toBeInTheDocument();
    // El error no se lleva el selector: se puede elegir otra hoja.
    await user.selectOptions(screen.getByRole('combobox', { name: /^Hoja/ }), 'Datos');
    expect(await screen.findByRole('textbox', { name: 'Columna de la tabla para «ID»' })).toHaveValue('ID');
    expect(screen.queryByText(/está vacía: elige otra hoja/)).not.toBeInTheDocument();
  });

  it('sin columnas de la tabla, el mapeo se escribe a mano', async () => {
    stubTab();
    const user = userEvent.setup();

    await openTab(user);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Fichero' }), UPLOAD.id);
    expect(await screen.findByRole('textbox', { name: 'Columna de la tabla para «ID»' })).toHaveValue('ID');
    expect(screen.getByRole('button', { name: 'Vista previa' })).toBeDisabled();
  });
});
