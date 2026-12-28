import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, stubApi, USER } from '../../test/api';
import { CONNECTION, ORACLE_ENGINE, PG_ENGINE, SQLITE_ENGINE } from '../../test/fixtures';
import { renderRoute } from '../../test/render';

const ENGINES = { 'GET /api/v1/engines': { body: [PG_ENGINE, SQLITE_ENGINE] } };

describe('ConnectionsPage', () => {
  it('lista conexiones con destino, acceso y última prueba', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/connections': {
        body: {
          items: [
            CONNECTION,
            {
              ...CONNECTION,
              id: 8,
              name: 'Común',
              visibility: 'shared',
              editable: false,
              last_test_ok: false,
            },
          ],
          total: 2,
        },
      },
    });

    renderRoute('/connections');

    const row = (await screen.findByRole('rowheader', { name: 'Común' })).closest('tr') as HTMLElement;
    expect(within(row).getByText('Compartida')).toBeInTheDocument();
    expect(within(row).getByText('Fallida')).toBeInTheDocument();
    expect(screen.getAllByText('db.corp:5432/ventas')).toHaveLength(2);
    expect(screen.getByText('Sin probar')).toBeInTheDocument();
  });

  it('muestra el estado vacío', async () => {
    stubApi({ ...session(USER), 'GET /api/v1/connections': { body: { items: [], total: 0 } } });

    renderRoute('/connections');

    expect(await screen.findByText(/No hay conexiones/)).toBeInTheDocument();
  });
});

describe('formulario de conexión', () => {
  it('genera los campos del motor y valida con Zod sin llamar a la API', async () => {
    const fetchMock = stubApi({
      ...session(USER),
      ...ENGINES,
      'GET /api/v1/engines/postgresql': { body: PG_ENGINE },
    });
    const user = userEvent.setup();

    renderRoute('/connections/new?db_type=postgresql');

    expect(await screen.findByRole('textbox', { name: /^Servidor/ })).toBeInTheDocument();
    expect(screen.getByLabelText(/^Contraseña/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Opciones avanzadas (1)' })).toBeInTheDocument();
    // Etiqueta de util_bbdd 8 con el nombre técnico en la ayuda; los básicos (TLS incluido) visibles.
    expect(screen.getByText('Nombre o IP del servidor (host)')).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: /^Modo TLS/ })).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Visibilidad/)).not.toBeInTheDocument();

    await user.type(screen.getByRole('textbox', { name: /^Puerto/ }), 'abc');
    await user.click(screen.getByRole('button', { name: 'Crear conexión' }));

    expect(await screen.findByText('El nombre es obligatorio')).toBeInTheDocument();
    expect(screen.getByText('«Servidor» es obligatorio')).toBeInTheDocument();
    expect(screen.getByText('La contraseña es obligatoria')).toBeInTheDocument();
    expect(screen.getByText('Debe ser un número entero')).toBeInTheDocument();
    expect(callsTo(fetchMock, 'POST', '/api/v1/connections')).toHaveLength(0);
  });

  it('envía params tipados y la contraseña aparte, y abre el detalle', async () => {
    const fetchMock = stubApi({
      ...session(USER),
      ...ENGINES,
      'GET /api/v1/engines/postgresql': { body: PG_ENGINE },
      'POST /api/v1/connections': { status: 201, body: CONNECTION },
      'GET /api/v1/connections/7': { body: CONNECTION },
    });
    const user = userEvent.setup();

    renderRoute('/connections/new?db_type=postgresql');
    await user.type(await screen.findByRole('textbox', { name: /^Nombre/ }), 'Ventas');
    await user.type(screen.getByRole('textbox', { name: /^Servidor/ }), 'db.corp');
    await user.type(screen.getByRole('textbox', { name: /^Usuario/ }), 'lector');
    await user.type(screen.getByRole('textbox', { name: /^Base de datos/ }), 'ventas');
    await user.type(screen.getByRole('textbox', { name: /^Puerto/ }), '5433');
    await user.type(screen.getByLabelText(/^Contraseña/), 'secreta');
    await user.click(screen.getByRole('button', { name: 'Crear conexión' }));

    expect(await screen.findByRole('heading', { name: 'Ventas' })).toBeInTheDocument();
    const [request] = callsTo(fetchMock, 'POST', '/api/v1/connections');
    expect(await request?.json()).toEqual({
      name: 'Ventas',
      description: '',
      db_type: 'postgresql',
      params: { host: 'db.corp', user: 'lector', database: 'ventas', port: 5433 },
      password: 'secreta',
      read_only: true,
      visibility: 'private',
    });
  });

  it('agrupa los parámetros y en Oracle elige servicio, SID o DSN y envía solo el elegido', async () => {
    const fetchMock = stubApi({
      ...session(USER),
      'GET /api/v1/engines': { body: [PG_ENGINE, ORACLE_ENGINE] },
      'GET /api/v1/engines/oracle': { body: ORACLE_ENGINE },
      'POST /api/v1/connections': { status: 201, body: CONNECTION },
      'GET /api/v1/connections/7': { body: CONNECTION },
    });
    const user = userEvent.setup();

    renderRoute('/connections/new?db_type=oracle');
    expect(await screen.findByRole('group', { name: 'Destino' })).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Credenciales' })).toContainElement(
      screen.getByLabelText(/^Contraseña/),
    );
    expect(
      screen.getByRole('group', { name: 'Rendimiento (carga y volcado en paralelo)' }),
    ).toBeInTheDocument();
    // Unidad como sufijo y en la ayuda.
    expect(screen.getByText('En segundos. (connect_timeout)')).toBeInTheDocument();
    expect(screen.getByText('conex.')).toBeInTheDocument();
    // Destino: por defecto el nombre de servicio; SID y DSN no se muestran.
    expect(screen.getByRole('radio', { name: 'Nombre de servicio' })).toBeChecked();
    expect(screen.getByRole('textbox', { name: /^Nombre de servicio/ })).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: /^SID/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: /^DSN/ })).not.toBeInTheDocument();

    await user.type(screen.getByRole('textbox', { name: /^Nombre de servicio/ }), 'FREEPDB1');
    await user.click(screen.getByRole('radio', { name: 'SID' }));
    await user.type(screen.getByRole('textbox', { name: /^SID/ }), 'ORCL');
    await user.type(screen.getByRole('textbox', { name: /^Nombre/ }), 'Ora');
    await user.type(screen.getByRole('textbox', { name: /^Usuario/ }), 'bench');
    await user.type(screen.getByLabelText(/^Contraseña/), 'secreta');
    await user.click(screen.getByRole('button', { name: 'Crear conexión' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/connections')).toHaveLength(1));
    const [request] = callsTo(fetchMock, 'POST', '/api/v1/connections');
    const body: unknown = await request?.json();
    expect(body).toHaveProperty('params', { user: 'bench', sid: 'ORCL' });
  });

  it('SQLite no pide contraseña y explica la carpeta de ficheros', async () => {
    stubApi({ ...session(ADMIN), ...ENGINES, 'GET /api/v1/engines/sqlite': { body: SQLITE_ENGINE } });

    renderRoute('/connections/new?db_type=sqlite');

    expect(await screen.findByRole('textbox', { name: /^Fichero de la base de datos/ })).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Contraseña/)).not.toBeInTheDocument();
    expect(screen.getByText(/UBW_FILES_DIR/)).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: /^Visibilidad/ })).toBeInTheDocument();
  });

  it('muestra en el campo el error 422 del servidor', async () => {
    stubApi({
      ...session(USER),
      ...ENGINES,
      'GET /api/v1/engines/sqlite': { body: SQLITE_ENGINE },
      'POST /api/v1/connections': {
        status: 422,
        body: {
          title: 'Parámetros de conexión no válidos',
          status: 422,
          detail: 'Ruta fuera de UBW_FILES_DIR',
          errors: [
            { loc: ['body', 'params', 'database'], msg: 'Ruta fuera de la carpeta', type: 'value_error' },
          ],
        },
      },
    });
    const user = userEvent.setup();

    renderRoute('/connections/new?db_type=sqlite');
    await user.type(await screen.findByRole('textbox', { name: /^Nombre/ }), 'Local');
    await user.type(screen.getByRole('textbox', { name: /^Fichero de la base de datos/ }), '../config.db');
    await user.click(screen.getByRole('button', { name: 'Crear conexión' }));

    expect(await screen.findByText('Ruta fuera de la carpeta')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Parámetros de conexión no válidos');
  });

  it('en edición conserva la contraseña si se deja vacía', async () => {
    const fetchMock = stubApi({
      ...session(USER),
      'GET /api/v1/connections/7': { body: CONNECTION },
      'GET /api/v1/engines/postgresql': { body: PG_ENGINE },
      'PATCH /api/v1/connections/7': { body: CONNECTION },
    });
    const user = userEvent.setup();

    renderRoute('/connections/7/edit');
    const host = await screen.findByRole('textbox', { name: /^Servidor/ });
    expect(host).toHaveValue('db.corp');
    expect(screen.getByText('Déjala vacía para conservar la guardada.')).toBeInTheDocument();
    await user.clear(host);
    await user.type(host, 'db2.corp');
    await user.click(screen.getByRole('button', { name: 'Guardar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'PATCH', '/api/v1/connections/7')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'PATCH', '/api/v1/connections/7')[0]?.json()) as Record<
      string,
      unknown
    >;
    expect(body.params).toEqual({ host: 'db2.corp', user: 'lector', database: 'ventas', port: 5432 });
    expect(body).not.toHaveProperty('password');
  });
});

describe('editar una conexión compartida', () => {
  async function savedBody(me: object) {
    const shared = { ...CONNECTION, visibility: 'shared' };
    const fetchMock = stubApi({
      ...session(me),
      'GET /api/v1/connections/7': { body: shared },
      'GET /api/v1/engines/postgresql': { body: PG_ENGINE },
      'PATCH /api/v1/connections/7': { body: shared },
    });
    const user = userEvent.setup();
    renderRoute('/connections/7/edit');
    await screen.findByRole('textbox', { name: /^Servidor/ });
    await user.click(screen.getByRole('button', { name: 'Guardar' }));
    await waitFor(() => expect(callsTo(fetchMock, 'PATCH', '/api/v1/connections/7')).toHaveLength(1));
    return (await callsTo(fetchMock, 'PATCH', '/api/v1/connections/7')[0]?.json()) as object;
  }

  it('sin permiso para compartir no envía la visibilidad (el campo no se ve)', async () => {
    expect(await savedBody(USER)).not.toHaveProperty('visibility');
  });

  it('con permiso envía la elegida', async () => {
    expect(await savedBody(ADMIN)).toMatchObject({ visibility: 'shared' });
  });
});

describe('duplicar conexión', () => {
  const SHARED_RW = {
    ...CONNECTION,
    description: 'BD de ventas',
    visibility: 'shared' as const,
    read_only: false,
    editable: false,
    owner_id: 1,
  };

  it('el detalle ofrece «Duplicar» también en una compartida no editable', async () => {
    stubApi({ ...session(USER), 'GET /api/v1/connections/7': { body: SHARED_RW } });

    renderRoute('/connections/7');

    expect(await screen.findByRole('link', { name: 'Duplicar' })).toHaveAttribute(
      'href',
      '/connections/new?copy_from=7',
    );
    expect(screen.queryByRole('link', { name: 'Editar' })).not.toBeInTheDocument();
  });

  it('rellena el alta sin contraseña, privada y de solo lectura, y crea con POST', async () => {
    const fetchMock = stubApi({
      ...session(USER),
      'GET /api/v1/connections/7': { body: SHARED_RW },
      'GET /api/v1/engines/postgresql': { body: PG_ENGINE },
      'GET /api/v1/connections': {
        body: { items: [{ ...CONNECTION, id: 9, name: 'Ventas (copia)', owner_id: USER.id }], total: 1 },
      },
      'POST /api/v1/connections': { status: 201, body: { ...CONNECTION, id: 10, name: 'Ventas (copia 2)' } },
      'GET /api/v1/connections/10': { body: { ...CONNECTION, id: 10, name: 'Ventas (copia 2)' } },
    });
    const user = userEvent.setup();

    renderRoute('/connections/new?copy_from=7');

    expect(await screen.findByRole('heading', { name: 'Duplicar Ventas' })).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: /^Nombre/ })).toHaveValue('Ventas (copia 2)');
    expect(screen.getByRole('textbox', { name: /^Servidor/ })).toHaveValue('db.corp');
    expect(screen.getByLabelText(/^Contraseña/)).toHaveValue('');
    expect(screen.getByText(/no la contraseña/)).toBeInTheDocument();
    expect(screen.getByRole('switch', { name: /^Solo lectura/ })).toBeChecked();

    await user.click(screen.getByRole('button', { name: 'Crear conexión' }));
    expect(await screen.findByText('La contraseña es obligatoria')).toBeInTheDocument();
    expect(callsTo(fetchMock, 'POST', '/api/v1/connections')).toHaveLength(0);

    // La lista de nombres ocupados se pide una sola vez, ya con el nombre de la original.
    const lists = callsTo(fetchMock, 'GET', '/api/v1/connections');
    expect(lists).toHaveLength(1);
    expect(new URL(lists[0]?.url ?? '').searchParams.get('q')).toBe('Ventas');
    expect(screen.getByRole('status')).toHaveTextContent('Copia de «Ventas»');

    await user.type(screen.getByLabelText(/^Contraseña/), 'secreta');
    await user.click(screen.getByRole('button', { name: 'Crear conexión' }));

    expect(await screen.findByRole('heading', { name: 'Ventas (copia 2)' })).toBeInTheDocument();
    const [request] = callsTo(fetchMock, 'POST', '/api/v1/connections');
    expect(await request?.json()).toEqual({
      name: 'Ventas (copia 2)',
      description: 'BD de ventas',
      db_type: 'postgresql',
      params: { host: 'db.corp', user: 'lector', database: 'ventas', port: 5432 },
      password: 'secreta',
      read_only: true,
      visibility: 'private',
    });
  });

  it('SQLite: el aviso no menciona la contraseña', async () => {
    const LOCAL = {
      ...CONNECTION,
      id: 5,
      name: 'Local',
      db_type: 'sqlite',
      params: { database: 'local.db' },
    };
    stubApi({
      ...session(USER),
      'GET /api/v1/connections/5': { body: LOCAL },
      'GET /api/v1/engines/sqlite': { body: SQLITE_ENGINE },
      'GET /api/v1/connections': { body: { items: [], total: 0 } },
    });

    renderRoute('/connections/new?copy_from=5');

    // Mientras carga, el estado es «Cargando…».
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Se han copiado la descripción y los parámetros.'),
    );
    expect(screen.getByRole('status')).not.toHaveTextContent(/contraseña/);
    expect(screen.getByRole('textbox', { name: /^Nombre/ })).toHaveValue('Local (copia)');
    expect(screen.getByRole('textbox', { name: /^Fichero de la base de datos/ })).toHaveValue('local.db');
  });

  it('con copy_from no válido avisa sin quedarse cargando', async () => {
    const fetchMock = stubApi({ ...session(USER) });

    renderRoute('/connections/new?copy_from=abc');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'La conexión que se quiere duplicar no es válida.',
    );
    expect(screen.getByRole('link', { name: 'Empezar una conexión vacía' })).toBeInTheDocument();
    expect(callsTo(fetchMock, 'GET', '/api/v1/connections')).toHaveLength(0);
  });

  it('muestra el error si no se puede cargar el motor', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/connections/7': { body: CONNECTION },
      'GET /api/v1/engines/postgresql': { status: 500, body: { title: 'Error interno', status: 500 } },
      'GET /api/v1/connections': { body: { items: [], total: 0 } },
    });

    renderRoute('/connections/new?copy_from=7');

    expect(await screen.findByRole('alert')).toHaveTextContent('Error interno');
  });

  it('si la original no existe, avisa y ofrece el alta vacía', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/connections/99': {
        status: 404,
        body: { title: 'Conexión no encontrada', status: 404 },
      },
    });

    renderRoute('/connections/new?copy_from=99');

    expect(await screen.findByRole('alert')).toHaveTextContent('Conexión no encontrada');
    expect(screen.getByRole('link', { name: 'Empezar una conexión vacía' })).toHaveAttribute(
      'href',
      '/connections/new',
    );
  });
});

describe('ConnectionDetailPage', () => {
  it('prueba la conexión y muestra la versión', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/connections/7': { body: CONNECTION },
      'POST /api/v1/connections/7/test': {
        body: {
          ok: true,
          duration_ms: 42,
          server_version: '17.2',
          tested_at: '2026-10-20T08:00:00Z',
          error: null,
        },
      },
    });
    const user = userEvent.setup();

    renderRoute('/connections/7');
    expect(await screen.findByText('Guardada (cifrada)')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Probar conexión' }));

    expect(await screen.findByText('Conexión correcta')).toBeInTheDocument();
    expect(screen.getByText('Versión del servidor 17.2 · 42 ms')).toBeInTheDocument();
  });

  it('muestra el mensaje saneado de un fallo y el readiness', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/connections/7': { body: CONNECTION },
      'POST /api/v1/connections/7/test': {
        body: {
          ok: false,
          duration_ms: 0,
          server_version: null,
          tested_at: '2026-10-20T08:00:00Z',
          error: { code: 'not_allowed', message: 'El destino no está en la lista de destinos permitidos.' },
        },
      },
      'GET /api/v1/connections/7/readiness': {
        body: {
          supported: true,
          dynamic: true,
          reason: null,
          detail: null,
          checked_at: '2026-10-20T08:00:00Z',
          findings: [
            {
              level: 'WARNING',
              param: 'shared_buffers',
              current: '128MB',
              recommendation:
                'Subir a 25 % de la RAM del servidor y reiniciar el servicio en una ventana de mantenimiento',
              code: 'PG_SHARED_BUFFERS_LOW',
              check: 'postgresql.shared_buffers',
              category: 'server',
              purposes: ['bulk'],
            },
            {
              level: 'CRITICAL',
              param: 'TEMP',
              current: 'false',
              recommendation: 'GRANT TEMP ON DATABASE ventas TO lector',
              code: 'PG_TEMP_PRIVILEGE',
              check: 'postgresql.temp_tables_privilege',
              category: 'privileges',
              purposes: ['write'],
            },
          ],
          error: null,
        },
      },
    });
    const user = userEvent.setup();

    renderRoute('/connections/7');
    await user.click(await screen.findByRole('button', { name: 'Probar conexión' }));
    expect(await screen.findByText('La conexión ha fallado')).toBeInTheDocument();
    expect(screen.getByText(/lista de destinos permitidos/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Readiness' }));
    expect(await screen.findByText('shared_buffers')).toBeInTheDocument();
    // El nivel no se recorta con puntos suspensivos aunque la recomendación sea larga.
    expect(screen.getByText('WARNING')).toHaveStyle({ overflow: 'visible' });
    // W-16.3: agrupado por categoría y filtrable por propósito.
    expect(
      within(screen.getByRole('table', { name: 'Servidor' })).getByText('shared_buffers'),
    ).toBeInTheDocument();
    expect(within(screen.getByRole('table', { name: 'Privilegios' })).getByText('TEMP')).toBeInTheDocument();
    await user.click(screen.getByRole('radio', { name: 'Escribir' }));
    expect(screen.queryByRole('table', { name: 'Servidor' })).not.toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Privilegios' })).toBeInTheDocument();
    await user.click(screen.getByRole('radio', { name: 'Leer' }));
    expect(screen.getByText('Nada que revisar para este uso.')).toBeInTheDocument();
  });

  it('borra tras confirmar repitiendo el nombre', async () => {
    const fetchMock = stubApi({
      ...session(USER),
      'GET /api/v1/connections/7': { body: CONNECTION },
      'DELETE /api/v1/connections/7': { status: 204 },
      'GET /api/v1/connections': { body: { items: [], total: 0 } },
    });
    const user = userEvent.setup();

    renderRoute('/connections/7');
    await user.click(await screen.findByRole('button', { name: 'Borrar' }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('Se borrará la conexión «Ventas»');
    await user.click(within(dialog).getByRole('button', { name: 'Borrar' }));

    expect(await screen.findByText(/No hay conexiones/)).toBeInTheDocument();
    expect(callsTo(fetchMock, 'DELETE', '/api/v1/connections/7')).toHaveLength(1);
  });

  it('una compartida ajena no ofrece editar ni borrar', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/connections/7': { body: { ...CONNECTION, visibility: 'shared', editable: false } },
    });

    renderRoute('/connections/7');

    expect(await screen.findByRole('button', { name: 'Probar conexión' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Editar' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Borrar' })).not.toBeInTheDocument();
  });

  it('una conexión no visible muestra el 404', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/connections/99': { status: 404, body: { title: 'Conexión no encontrada', status: 404 } },
    });

    renderRoute('/connections/99');

    expect(await screen.findByRole('alert')).toHaveTextContent('Conexión no encontrada');
  });
});
