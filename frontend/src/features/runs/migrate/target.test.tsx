import { screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, type StubResponse, stubApi, USER } from '../../../test/api';
import { stubEventSource } from '../../../test/eventSource';
import {
  FINISHED,
  MIGRATION_PLAN,
  MIGRATION_REPORT,
  MYSQL_TARGET,
  PLAN_ID,
  PLAN_RUN,
  RUN,
} from '../../../test/fixtures_runs';
import { renderRoute } from '../../../test/render';
import { collationsOf, proposedText } from './databaseText';
import type { DatabaseOptions, MigrationReport } from './useMigrate';

// Web 3.15.0: base de destino, crearla, qué hacer si algo falla y borrar lo creado.
const DRY_ID = '01JDRYDRYDRYDRYDRYDRYDRYDR';
const APPLY_ID = '01JAPPLYAPPLYAPPLYAPPLYAPP';
const UNDO_ID = '01JUNDOUNDOUNDOUNDOUNDOUND';
const RUNS = '/api/v1/projects/5/runs';
const DATABASES = '/api/v1/projects/5/connections/destino/databases';

const collation = (name: string, charset: string | null, isDefault = false) => ({
  name,
  charset,
  default: isDefault,
});
const OPTIONS: DatabaseOptions = {
  can_create: true,
  charsets: ['latin1', 'utf8mb4'],
  collations: [
    collation('latin1_spanish_ci', 'latin1'),
    collation('latin1_swedish_ci', 'latin1', true),
    collation('utf8mb4_0900_ai_ci', 'utf8mb4', true),
    collation('utf8mb4_spanish_ci', 'utf8mb4'),
  ],
  default_charset: 'utf8mb4',
  default_collation: 'utf8mb4_0900_ai_ci',
};
const REFERENCE = {
  table: 'pedidos',
  constraint: 'fk_empleado',
  columns: ['empleado_id'],
  ref_schema: 'RRHH',
  ref_table: 'EMPLEADOS',
  ref_columns: ['id'],
  reason: 'table' as const,
  detail: '',
};

function dryRun(database: string | null = null) {
  return {
    ...FINISHED,
    id: DRY_ID,
    operation: 'migrate_apply',
    finished_at: new Date().toISOString(),
    params: { plan_run: PLAN_ID, target_connection: 'destino', target_database: database, mode: 'dry_run' },
  };
}

function stubPlan(extra: Record<string, StubResponse> = {}, params: Record<string, unknown> = {}) {
  stubEventSource();
  return stubApi({
    ...session(ADMIN),
    [`GET /api/v1/runs/${PLAN_ID}`]: {
      body: { ...PLAN_RUN, params: { ...PLAN_RUN.params, ...params }, my_role: 'owner' },
    },
    [`GET /api/v1/runs/${PLAN_ID}/plan`]: { body: MIGRATION_PLAN },
    'GET /api/v1/projects/5/connections': { body: [MYSQL_TARGET] },
    [`GET ${RUNS}`]: { body: { items: [], total: 0 } },
    [`POST ${RUNS}`]: { status: 202, body: { ...RUN, id: DRY_ID, status: 'queued' } },
    [`GET ${DATABASES}`]: {
      body: [
        { name: 'tienda', current: true, can_create: true },
        { name: 'solo_ver', current: false, can_create: false },
        { name: 'ventas', current: false, can_create: null },
      ],
    },
    [`GET ${DATABASES}/options`]: { body: OPTIONS },
    ...extra,
  });
}

async function openTarget(user: UserEvent) {
  renderRoute(`/runs/${PLAN_ID}`);
  await user.selectOptions(await screen.findByRole('combobox', { name: 'Conexión destino' }), 'destino');
}

async function sent(fetchMock: ReturnType<typeof stubApi>, path = RUNS) {
  await waitFor(() => expect(callsTo(fetchMock, 'POST', path)).toHaveLength(1));
  return (await callsTo(fetchMock, 'POST', path)[0]?.json()) as { params: Record<string, unknown> };
}

describe('base de datos de destino', () => {
  it('sale la de la conexión, avisa de la que no admite tablas y manda la elegida', async () => {
    const fetchMock = stubPlan();
    const user = userEvent.setup();
    await openTarget(user);

    const select = await screen.findByRole('combobox', { name: 'Base de datos' });
    await within(select).findByRole('option', { name: 'tienda (la de la conexión)' });
    expect(select).toHaveValue('');
    await user.selectOptions(select, 'solo_ver');
    expect(screen.getByText(/no puede crear tablas en esta base/)).toBeInTheDocument();
    await user.selectOptions(select, 'ventas');
    expect(screen.queryByText(/no puede crear tablas en esta base/)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Modo seco' }));

    expect((await sent(fetchMock)).params).toEqual({
      plan_run: PLAN_ID,
      target_connection: 'destino',
      mode: 'dry_run',
      target_database: 'ventas',
    });
  });

  it('si la lista no se puede leer se escribe a mano', async () => {
    const fetchMock = stubPlan({
      [`GET ${DATABASES}`]: { status: 502, body: { title: 'Sin conexión', status: 502 } },
    });
    const user = userEvent.setup();
    await openTarget(user);

    await user.type(await screen.findByRole('textbox', { name: 'Base de datos' }), 'ventas');
    await user.click(screen.getByRole('button', { name: 'Modo seco' }));

    expect((await sent(fetchMock)).params['target_database']).toBe('ventas');
  });

  it('no se elige en Oracle', async () => {
    stubPlan({
      [`GET /api/v1/runs/${PLAN_ID}/plan`]: { body: { ...MIGRATION_PLAN, target_engine: 'oracle' } },
      'GET /api/v1/projects/5/connections': { body: [{ ...MYSQL_TARGET, db_type: 'oracle' }] },
    });
    const user = userEvent.setup();
    await openTarget(user);

    expect(screen.getByRole('button', { name: 'Modo seco' })).toBeEnabled();
    expect(screen.queryByLabelText('Base de datos')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Crear base de datos…' })).not.toBeInTheDocument();
  });

  it('el modo seco solo vale para su base y al aplicar manda lo elegido', async () => {
    const fetchMock = stubPlan({
      [`GET ${RUNS}`]: { body: { items: [dryRun('ventas')], total: 1 } },
      [`GET /api/v1/runs/${DRY_ID}/migration-report`]: {
        body: {
          ...MIGRATION_REPORT,
          database: 'ventas',
          confirm_text: 'destino/ventas',
          missing_references: [REFERENCE],
        },
      },
    });
    const user = userEvent.setup();
    await openTarget(user);
    expect(await screen.findByRole('cell', { name: 'destino/ventas' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Aplicar…' })).toBeDisabled();
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Base de datos' }), 'ventas');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Aplicar…' })).toBeEnabled());
    await user.click(screen.getByRole('button', { name: 'Aplicar…' }));

    const dialog = await screen.findByRole('dialog', { name: 'Aplicar la migración' });
    expect(within(dialog).getByRole('radio', { name: 'Deshacer' })).toBeChecked();
    expect(
      within(dialog).getByRole('checkbox', { name: 'No crear la clave que apunta a una tabla que falta' }),
    ).toBeChecked();
    await user.click(within(dialog).getByRole('radio', { name: 'Continuar' }));
    await user.click(within(dialog).getByRole('checkbox', { name: /Entiendo que no es atómico/ }));
    await user.type(within(dialog).getByRole('textbox', { name: /^Escribe «destino\/ventas»/ }), 'destino');
    expect(within(dialog).getByRole('button', { name: 'Aplicar ahora' })).toBeDisabled();
    await user.type(within(dialog).getByRole('textbox', { name: /^Escribe «destino\/ventas»/ }), '/ventas');
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar ahora' }));

    expect((await sent(fetchMock)).params).toEqual({
      plan_run: PLAN_ID,
      target_connection: 'destino',
      mode: 'apply',
      target_database: 'ventas',
      dry_run_run: DRY_ID,
      confirm: 'destino/ventas',
      on_error: 'continue',
      skip_missing_references: true,
    });
  });
});

describe('crear la base de datos', () => {
  it('propone lo del plan, filtra la collation por el charset y deja elegida la creada', async () => {
    const created = { name: 'ventas_2027', charset: 'utf8mb4', collation: 'utf8mb4_spanish_ci' };
    const fetchMock = stubPlan(
      { [`POST ${DATABASES}`]: { status: 201, body: created } },
      { charset: 'latin1', collation: 'latin1_spanish_ci' },
    );
    const user = userEvent.setup();
    await openTarget(user);
    await user.click(screen.getByRole('button', { name: 'Crear base de datos…' }));
    const dialog = await screen.findByRole('dialog', { name: 'Crear una base de datos en «destino»' });
    const charset = await within(dialog).findByRole('combobox', { name: 'Charset' });
    expect(charset).toHaveValue('latin1');
    const collationInput = within(dialog).getByRole('combobox', { name: 'Collation' });
    expect(collationInput).toHaveValue('latin1_spanish_ci');

    await user.selectOptions(charset, 'utf8mb4');
    expect(collationInput).toHaveValue('utf8mb4_0900_ai_ci');
    expect(within(dialog).getByText(/El plan crea las tablas con latin1/)).toBeInTheDocument();
    await user.click(collationInput);
    expect(screen.queryByRole('option', { name: 'latin1_spanish_ci' })).not.toBeInTheDocument();
    await user.click(await screen.findByRole('option', { name: 'utf8mb4_spanish_ci' }));
    const submit = within(dialog).getByRole('button', { name: 'Crear' });
    await user.type(within(dialog).getByRole('textbox', { name: 'Nombre' }), '2027');
    expect(submit).toBeDisabled();
    await user.clear(within(dialog).getByRole('textbox', { name: 'Nombre' }));
    await user.type(within(dialog).getByRole('textbox', { name: 'Nombre' }), 'ventas_2027');
    await user.click(submit);

    expect(await sent(fetchMock, DATABASES)).toEqual(created);
    expect(await screen.findByText('Base de datos «ventas_2027» creada')).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Base de datos' })).toHaveValue('ventas_2027');
  });

  it('sin permiso en el servidor lo dice y no deja crear; si no se sabe, sí', async () => {
    stubPlan({ [`GET ${DATABASES}/options`]: { body: { ...OPTIONS, can_create: false } } });
    const user = userEvent.setup();
    await openTarget(user);
    await user.click(screen.getByRole('button', { name: 'Crear base de datos…' }));
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText('Sin permiso en el servidor')).toBeInTheDocument();
    await user.type(within(dialog).getByRole('textbox', { name: 'Nombre' }), 'ventas');
    expect(within(dialog).getByRole('button', { name: 'Crear' })).toBeDisabled();
  });

  it('muestra en la ventana el rechazo del servidor', async () => {
    stubPlan({
      [`GET ${DATABASES}/options`]: { body: { ...OPTIONS, can_create: null } },
      [`POST ${DATABASES}`]: {
        status: 409,
        body: { title: 'La base de datos ya existe', status: 409, detail: 'Elígela en la lista.' },
      },
    });
    const user = userEvent.setup();
    await openTarget(user);
    await user.click(screen.getByRole('button', { name: 'Crear base de datos…' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(await within(dialog).findByRole('textbox', { name: 'Nombre' }), 'ventas');
    await user.click(within(dialog).getByRole('button', { name: 'Crear' }));
    expect(await within(dialog).findByText('La base de datos ya existe')).toBeInTheDocument();
  });

  it('valores de partida sin charset en el plan', () => {
    const none = { charset: null, collation: null };
    expect(proposedText(OPTIONS, 'mysql', none)).toEqual({
      charset: 'utf8mb4',
      collation: 'utf8mb4_0900_ai_ci',
    });
    const sqlserver = { ...OPTIONS, charsets: [], default_charset: null, default_collation: 'B' };
    sqlserver.collations = [collation('A', null), collation('B', null)];
    expect(proposedText(sqlserver, 'sqlserver', none)).toEqual({ charset: '', collation: 'B' });
    expect(proposedText(sqlserver, 'sqlserver', { charset: null, collation: 'a' }).collation).toBe('A');
    expect(collationsOf(sqlserver, '')).toHaveLength(2);
    // Solo la collation en el plan: el charset sale de ella.
    expect(proposedText(OPTIONS, 'mysql', { charset: null, collation: 'latin1_spanish_ci' })).toEqual({
      charset: 'latin1',
      collation: 'latin1_spanish_ci',
    });
  });
});

function stubReport(
  report: Partial<MigrationReport> | null,
  { me = ADMIN as object, mode = 'apply', status = 'failed', role = 'owner' } = {},
) {
  stubEventSource();
  return stubApi({
    ...session(me),
    [`GET /api/v1/runs/${APPLY_ID}`]: {
      body: {
        ...FINISHED,
        id: APPLY_ID,
        operation: 'migrate_apply',
        status,
        params: { plan_run: PLAN_ID, target_connection: 'destino', mode },
        my_role: role,
      },
    },
    ...(report
      ? {
          [`GET /api/v1/runs/${APPLY_ID}/migration-report`]: {
            body: { ...MIGRATION_REPORT, mode, ...report } as MigrationReport,
          },
        }
      : {}),
    [`POST ${RUNS}`]: { status: 202, body: { ...RUN, id: UNDO_ID, status: 'queued' } },
    [`GET /api/v1/runs/${UNDO_ID}`]: {
      body: { ...RUN, id: UNDO_ID, status: 'queued', operation: 'migrate_undo', my_role: 'owner' },
    },
  });
}

const UNDO = {
  dry_run: false,
  complete: false,
  cancelled: false,
  database: 'ventas',
  schema_name: '',
  error: null as string | null,
  undone: [{ kind: 'table', name: 'pedidos' }],
  kept: [{ kind: 'table', name: 'clientes', reason: 'has_rows' as const, detail: '' }],
};

describe('informe de la migración', () => {
  it('lista los fallos con su causa, las claves sin crear y lo borrado', async () => {
    stubReport({
      applied: 1,
      confirm_text: 'destino/ventas',
      error: 'Falló',
      failures: [
        {
          position: 2,
          statement: 'CREATE TABLE a (x INT)',
          error: '1005',
          detail: 'errno 150',
          caused_by: null,
        },
        { position: 3, statement: 'CREATE INDEX i ON a (x)', error: '1146', detail: null, caused_by: 2 },
      ],
      skipped: [{ position: 4, statement: 'ALTER TABLE pedidos…', reference: REFERENCE }],
      undo: UNDO,
    });

    renderRoute(`/runs/${APPLY_ID}`);

    const failures = await screen.findByRole('table', { name: 'Sentencias que fallaron' });
    expect(within(failures).getByText('Causa: errno 150')).toBeInTheDocument();
    expect(within(failures).getByText('Consecuencia de la 2')).toBeInTheDocument();
    expect(screen.getByText('Destino: destino/ventas')).toBeInTheDocument();
    const skipped = screen.getByRole('table', { name: 'Claves sin crear' });
    expect(within(skipped).getByText('RRHH.EMPLEADOS (id)')).toBeInTheDocument();
    expect(screen.getByText('No se pudo borrar todo lo creado')).toBeInTheDocument();
    const undone = screen.getByRole('table', { name: 'Objetos creados por la migración' });
    expect(
      within(undone).getByRole('row', { name: /clientes Tabla Se queda Tiene filas/ }),
    ).toBeInTheDocument();
    expect(within(undone).getByRole('row', { name: /pedidos Tabla Borrado/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Comprobar qué se borraría' })).toBeInTheDocument();
  });

  it('el modo seco dice qué charset llevarán las tablas y avisa de lo que no cabe', async () => {
    stubReport(
      {
        text: {
          charset: 'latin1',
          charset_origin: 'database',
          collation: 'latin1_spanish_ci',
          collation_origin: 'database',
          exists: true,
          unicode: false,
        },
        missing_references: [REFERENCE],
        long_keys: [
          { table: 't', key: 'uk', columns: ['a', 'b'], size: 4000, limit: 3072, effect: 'rejected' },
        ],
      },
      { mode: 'dry_run' },
    );

    renderRoute(`/runs/${APPLY_ID}`);

    expect(
      await screen.findByText('Las tablas llevarán latin1 / latin1_spanish_ci, de la base de datos.'),
    ).toBeInTheDocument();
    expect(screen.getByText('El charset no es Unicode')).toBeInTheDocument();
    expect(screen.getByText(/^t\.uk \(a, b\): 4000 bytes/)).toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Claves a tablas que faltan' })).toHaveTextContent(
      'pedidos.fk_empleado',
    );
    expect(screen.queryByRole('button', { name: 'Comprobar qué se borraría' })).not.toBeInTheDocument();
  });

  it.each([
    ['correcta', { applied: 2 }, { status: 'succeeded' }],
    ['que no creó nada', { applied: 0 }, {}],
    ['ya deshecha', { applied: 1, undo: { ...UNDO, kept: [], complete: true } }, {}],
  ])('no ofrece borrar en una aplicación %s', async (_name, report, options) => {
    stubReport(report, options);
    renderRoute(`/runs/${APPLY_ID}`);
    expect(await screen.findByText(/^Sentencias aplicadas/)).toBeInTheDocument();
    expect(screen.queryByText('Borrar lo creado')).not.toBeInTheDocument();
  });

  it('sin informe también ofrece borrar, y lanza antes la comprobación', async () => {
    const fetchMock = stubReport(null, { status: 'failed' });
    const user = userEvent.setup();
    renderRoute(`/runs/${APPLY_ID}`);
    await user.click(await screen.findByRole('button', { name: 'Comprobar qué se borraría' }));
    expect(await sent(fetchMock)).toEqual({
      operation: 'migrate_undo',
      params: { apply_run: APPLY_ID, mode: 'dry_run' },
    });
  });

  it('sin permiso o sin ser propietario explica por qué no se puede borrar', async () => {
    stubReport({ applied: 1 }, { me: USER });
    renderRoute(`/runs/${APPLY_ID}`);
    expect(await screen.findByText(/Para borrar lo creado necesitas el permiso/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Comprobar qué se borraría' })).not.toBeInTheDocument();
  });
});

function stubUndo(report: Partial<typeof UNDO>, params: Record<string, unknown>, status = 'succeeded') {
  stubEventSource();
  return stubApi({
    ...session(ADMIN),
    [`GET /api/v1/runs/${UNDO_ID}`]: {
      body: {
        ...FINISHED,
        id: UNDO_ID,
        operation: 'migrate_undo',
        status,
        params: { apply_run: APPLY_ID, ...params },
        my_role: 'owner',
      },
    },
    [`GET /api/v1/runs/${UNDO_ID}/undo-report`]: {
      body: { ...UNDO, apply_run: APPLY_ID, confirm_text: 'destino/ventas', ...report },
    },
    [`POST ${RUNS}`]: { status: 202, body: { ...RUN, id: DRY_ID, status: 'queued' } },
  });
}

describe('borrar lo creado', () => {
  it('desde la comprobación se confirma escribiendo el destino', async () => {
    const fetchMock = stubUndo({ dry_run: true }, { mode: 'dry_run' });
    const user = userEvent.setup();
    renderRoute(`/runs/${UNDO_ID}`);

    expect(await screen.findByText('Se borrarían: 1. Se quedan: 1.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver la aplicación' })).toHaveAttribute(
      'href',
      `/runs/${APPLY_ID}`,
    );
    expect(screen.queryByRole('button', { name: 'Relanzar' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Borrar 1 objeto…' }));
    const dialog = await screen.findByRole('dialog', { name: 'Borrar lo creado' });
    const submit = within(dialog).getByRole('button', { name: 'Borrar ahora' });
    expect(submit).toBeDisabled();
    await user.type(within(dialog).getByRole('textbox'), 'destino/ventas');
    await user.click(submit);

    expect(await sent(fetchMock)).toEqual({
      operation: 'migrate_undo',
      params: { apply_run: APPLY_ID, mode: 'apply', dry_run_run: UNDO_ID, confirm: 'destino/ventas' },
    });
  });

  it('si no se puede borrar nada no ofrece el botón', async () => {
    stubUndo({ dry_run: true, undone: [] }, { mode: 'dry_run' });
    renderRoute(`/runs/${UNDO_ID}`);
    expect(await screen.findByText('No hay nada que se pueda borrar.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Borrar \d/ })).not.toBeInTheDocument();
  });

  it('un borrado interrumpido dice qué quedó y el error del motor', async () => {
    stubUndo({ cancelled: true, error: 'Lost connection' }, { mode: 'apply' }, 'failed');
    renderRoute(`/runs/${UNDO_ID}`);
    expect(await screen.findByText('Borrados: 1. Se quedan: 1.')).toBeInTheDocument();
    expect(screen.getByText('Lost connection')).toBeInTheDocument();
    expect(screen.getByText(/Se canceló a mitad/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Borrar \d/ })).not.toBeInTheDocument();
  });
});
