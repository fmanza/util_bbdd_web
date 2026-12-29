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
import {
  FINISHED,
  MIGRATION_PLAN,
  MIGRATION_REPORT,
  MYSQL_READ_ONLY,
  MYSQL_TARGET,
  NOOP,
  PLAN_ID,
  PLAN_RUN,
  PROJECT,
  RUN,
} from '../../../test/fixtures_runs';
import { chooseOperation } from '../../../test/launch';
import { renderRoute } from '../../../test/render';

const DRY_ID = '01JDRYDRYDRYDRYDRYDRYDRYDR';
// El admin de estas pruebas no tiene «ddl.apply» salvo en `ALLOWED` (ADR-014: el rol base lo tiene todo).
const ADMIN = without(FULL_ADMIN, 'ddl.apply');
const ALLOWED = FULL_ADMIN;

function dryRun(finishedAt: string, status: 'succeeded' | 'failed' = 'succeeded') {
  return {
    ...FINISHED,
    id: DRY_ID,
    operation: 'migrate_apply',
    status,
    finished_at: finishedAt,
    params: { plan_run: PLAN_ID, target_connection: 'destino', mode: 'dry_run' },
  };
}

function stubPlan({
  me = ALLOWED,
  plan = MIGRATION_PLAN,
  applications = [] as unknown[],
  role = 'owner',
  post = { status: 202, body: { ...RUN, id: DRY_ID, status: 'queued' } } as StubResponse,
  extra = {} as Record<string, StubResponse>,
} = {}) {
  stubEventSource();
  return stubApi({
    ...session(me),
    [`GET /api/v1/runs/${PLAN_ID}`]: { body: { ...PLAN_RUN, my_role: role } },
    [`GET /api/v1/runs/${PLAN_ID}/plan`]: { body: plan },
    [`GET /api/v1/runs/${PLAN_ID}/artifacts/52/preview`]: {
      text: 'CREATE TABLE clientes (id INT NOT NULL, PRIMARY KEY (id));\nCREATE TABLE pedidos (id INT);',
    },
    'GET /api/v1/projects/5/connections': { body: [MYSQL_TARGET, MYSQL_READ_ONLY] },
    'GET /api/v1/projects/5/runs': { body: { items: applications, total: applications.length } },
    'POST /api/v1/projects/5/runs': post,
    [`GET /api/v1/runs/${DRY_ID}`]: {
      body: { ...dryRun(new Date().toISOString()), status: 'queued', finished_at: null, my_role: 'owner' },
    },
    'GET /api/v1/projects/5/connections/destino/databases': {
      body: [{ name: 'tienda', current: true, can_create: true }],
    },
    [`GET /api/v1/runs/${DRY_ID}/migration-report`]: { body: MIGRATION_REPORT },
    ...extra,
  });
}

describe('visor del plan', () => {
  it('resume el plan, filtra avisos, muestra tipos y resalta el SQL', async () => {
    stubPlan();
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);

    expect(await screen.findByText('postgresql (public) → mysql')).toBeInTheDocument();
    // 2.4.0: el script es la descarga principal del plan y no se lista en Artefactos.
    expect(
      within(screen.getByRole('region', { name: 'Plan de migración' })).getByRole('link', {
        name: /: Descargar migracion_mysql\.sql$/,
      }),
    ).toHaveAttribute('href', `/api/v1/runs/${PLAN_ID}/artifacts/52`);
    expect(
      screen.getByText('1 script de la migración: descárgalo en «Plan de migración».'),
    ).toBeInTheDocument();
    // Ayuda de la sección (H3): «Cómo leer esta sección» abre la página de la migración.
    await user.click(
      within(screen.getByRole('region', { name: 'Plan de migración' })).getByRole('button', {
        name: 'Cómo leer esta sección',
      }),
    );
    const help = await screen.findByRole('dialog', { name: 'Ayuda' });
    expect(
      await within(help).findByRole('heading', { name: 'Plan de migración DDL', level: 1 }),
    ).toBeInTheDocument();
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Ayuda' })).not.toBeInTheDocument());

    // 2.6.0: abre en «Resumen» con los avisos agrupados por severidad y categoría (ADR-016).
    const summary = screen.getByRole('table', { name: 'Avisos agrupados' });
    expect(within(summary).getAllByRole('row')).toHaveLength(3);
    expect(within(summary).getByText('text → VARCHAR(80)')).toBeInTheDocument();
    await user.click(within(summary).getByRole('button', { name: 'Ver los avisos de TYPE' }));

    // «Ver» lleva a «Avisos» filtrado por esa categoría; la severidad no se parte ni se recorta.
    const warnings = await screen.findByRole('table', { name: 'Avisos' });
    expect(within(warnings).getAllByRole('row')).toHaveLength(2);
    expect(within(warnings).getAllByRole('cell')[0]).toHaveStyle({ whiteSpace: 'nowrap' });
    // «Ver» fija severidad y categoría: sin categoría sigue la severidad de ese grupo.
    await user.selectOptions(screen.getByRole('combobox', { name: 'Categoría' }), '');
    expect(within(screen.getByRole('table', { name: 'Avisos' })).getAllByRole('row')).toHaveLength(2);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Severidad' }), 'all');
    expect(within(screen.getByRole('table', { name: 'Avisos' })).getAllByRole('row')).toHaveLength(3);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Severidad' }), 'INFO');
    expect(within(screen.getByRole('table', { name: 'Avisos' })).getAllByRole('row')).toHaveLength(2);

    // Tablas: lista con búsqueda y detalle de la elegida (columnas y sus avisos).
    await user.click(screen.getByRole('tab', { name: 'Tablas (1)' }));
    const list = await screen.findByRole('list', { name: 'Tablas' });
    expect(within(list).getByRole('button', { name: /clientes/ })).toHaveAttribute('aria-current', 'true');
    expect(screen.getByRole('cell', { name: 'integer' })).toBeInTheDocument();
    expect(screen.getByRole('cell', { name: 'id (PK)' })).toBeInTheDocument();
    expect(screen.getByText('Avisos de la tabla (2)')).toBeInTheDocument();

    // Script completo con resaltado (el artefacto, no las sentencias sueltas).
    await user.click(screen.getByRole('tab', { name: 'Script (2 sentencias)' }));
    await waitFor(() => expect(document.querySelector('.ubw-sql .hljs-keyword')).not.toBeNull());
    expect(document.querySelector('.ubw-sql')?.textContent).toContain('CREATE TABLE clientes');
  });

  it('bloquea un plan con FK entre tipos distintos en MySQL', async () => {
    stubPlan({
      plan: {
        ...MIGRATION_PLAN,
        fk_blocking: true,
        fk_mismatches: [
          {
            table: 'pedidos',
            foreign_key: 'fk_cli',
            column: 'cliente_id',
            column_type: 'DOUBLE',
            ref_table: 'clientes',
            ref_column: 'id',
            ref_type: 'INT(11)',
          },
        ],
      },
    });

    renderRoute(`/runs/${PLAN_ID}`);

    expect(await screen.findByText('Claves foráneas que el destino rechazará')).toBeInTheDocument();
    expect(screen.getByText('pedidos.cliente_id (DOUBLE)')).toBeInTheDocument();
    expect(screen.getByText('Este plan no se puede aplicar (ver los avisos de arriba).')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Modo seco' })).not.toBeInTheDocument();
  });

  const eligible = (column: string, sourceType: string, targetType: string, proposals: string[]) => ({
    table: 'clientes',
    column,
    category: 'TYPE',
    target_type: targetType,
    message: `${sourceType} admite otro tipo destino con column_overrides`,
    severity: 'INFO' as const,
    source_type: sourceType,
    proposals,
    code: 'TYPE_CHOICE_AVAILABLE',
  });
  const ELIGIBLE_PLAN = {
    ...MIGRATION_PLAN,
    warnings: [
      ...MIGRATION_PLAN.warnings,
      eligible('alta', 'TIMESTAMPTZ', 'DATETIME(6)', ['TIMESTAMP(6)', 'DATETIME(6)', 'VARCHAR(40)']),
      eligible('datos', 'JSONB', 'JSON', ['JSON', 'LONGTEXT']),
    ],
    column_overrides: { 'CLIENTES.ALTA': 'DATETIME(6)', 'public.clientes.notas': 'TEXT' },
  };

  it('elige el tipo destino por columna y replanifica con los mismos parámetros (W-B6)', async () => {
    const fetchMock = stubPlan({ plan: ELIGIBLE_PLAN });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);

    expect(
      await screen.findByText(/CLIENTES\.ALTA → DATETIME\(6\), public\.clientes\.notas → TEXT/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Tipos elegibles (2)' }));
    const alta = screen.getByRole('combobox', { name: 'Tipo destino de clientes.alta' });
    // La elección guardada casa con la columna sin distinguir mayúsculas.
    expect(alta).toHaveValue('DATETIME(6)');
    expect(within(alta).getByRole('option', { name: 'TIMESTAMP(6) (por defecto)' })).toHaveValue(
      'TIMESTAMP(6)',
    );
    const replan = screen.getByRole('button', { name: 'Replanificar' });
    expect(replan).toBeDisabled();

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Tipo destino de clientes.datos' }),
      'LONGTEXT',
    );
    await user.selectOptions(alta, '');
    expect(replan).toBeEnabled();
    await user.click(replan);

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as unknown;
    expect(body).toEqual({
      operation: 'migrate_plan',
      params: {
        ...PLAN_RUN.params,
        column_overrides: 'public.clientes.notas=TEXT; clientes.datos=LONGTEXT',
      },
    });
  });

  it('los tipos elegidos siguen ahí al cambiar de pestaña y volver', async () => {
    stubPlan({ plan: ELIGIBLE_PLAN });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);
    await user.click(await screen.findByRole('tab', { name: 'Tipos elegibles (2)' }));
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Tipo destino de clientes.datos' }),
      'LONGTEXT',
    );
    await user.click(screen.getByRole('tab', { name: 'Resumen' }));
    await user.click(screen.getByRole('tab', { name: 'Tipos elegibles (2)' }));

    expect(screen.getByRole('combobox', { name: 'Tipo destino de clientes.datos' })).toHaveValue('LONGTEXT');
    expect(screen.getByRole('button', { name: 'Replanificar' })).toBeEnabled();
  });

  it('muestra la versión mínima y la conversión de cada alternativa por columna (ola 16, W-1)', async () => {
    const fetchMock = stubPlan({
      plan: {
        ...MIGRATION_PLAN,
        warnings: [...MIGRATION_PLAN.warnings, eligible('uid', 'RAW', 'LONGBLOB', ['LONGBLOB', 'UUID'])],
      },
      extra: {
        'GET /api/v1/engines/migration/type-choices': {
          body: [
            {
              source_type: 'RAW(16)',
              default: 'LONGBLOB',
              alternatives: ['UUID'],
              code: 'TYPE_CHOICE_VALUE_CONVERSION',
              reason: 'uuid',
              min_version: ['10.7'],
              value_adapters: ['uuid_from_bytes'],
            },
          ],
        },
      },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);

    await user.click(await screen.findByRole('tab', { name: 'Tipos elegibles (1)' }));
    const uid = screen.getByRole('combobox', { name: 'Tipo destino de clientes.uid' });
    expect(
      await within(uid).findByRole('option', {
        name: 'UUID (desde la 10.7) · convierte los valores: bytes → UUID',
      }),
    ).toHaveValue('UUID');
    const query = new URL(callsTo(fetchMock, 'GET', '/api/v1/engines/migration/type-choices')[0]?.url ?? '')
      .searchParams;
    expect([query.get('source'), query.get('target')]).toEqual([
      MIGRATION_PLAN.source_engine,
      MIGRATION_PLAN.target_engine,
    ]);
  });

  it('ofrece por columna las alternativas de util_bbdd 9.2.0 con n y CHECK, y las envía tal cual (W-6)', async () => {
    const fetchMock = stubPlan({
      plan: {
        ...MIGRATION_PLAN,
        warnings: [
          ...MIGRATION_PLAN.warnings,
          eligible('estado', 'ENUM', 'VARCHAR2(255 CHAR)', ['VARCHAR2(255 CHAR)', 'VARCHAR2(n CHAR) CHECK']),
          eligible('notas', 'NVARCHAR', 'NCLOB', ['NCLOB', 'VARCHAR2(n CHAR)']),
        ],
      },
      extra: { 'GET /api/v1/engines/migration/type-choices': { body: [] } },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);

    await user.click(await screen.findByRole('tab', { name: 'Tipos elegibles (2)' }));
    const estado = screen.getByRole('combobox', { name: 'Tipo destino de clientes.estado' });
    expect(
      within(estado).getByRole('option', {
        name: 'VARCHAR2(n CHAR) CHECK · n = valor más largo; solo admite los valores del ENUM',
      }),
    ).toHaveValue('VARCHAR2(n CHAR) CHECK');
    const notas = screen.getByRole('combobox', { name: 'Tipo destino de clientes.notas' });
    expect(
      within(notas).getByRole('option', { name: 'VARCHAR2(n CHAR) · n = longitud de la columna' }),
    ).toHaveValue('VARCHAR2(n CHAR)');

    await user.selectOptions(estado, 'VARCHAR2(n CHAR) CHECK');
    await user.selectOptions(notas, 'VARCHAR2(n CHAR)');
    await user.click(screen.getByRole('button', { name: 'Replanificar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as {
      params: Record<string, unknown>;
    };
    expect(body.params['column_overrides']).toBe(
      'clientes.estado=VARCHAR2(n CHAR) CHECK; clientes.notas=VARCHAR2(n CHAR)',
    );
  });

  it('sin rol editor se ven los tipos elegibles pero no se replanifica (W-B6)', async () => {
    stubPlan({ plan: ELIGIBLE_PLAN, role: 'viewer' });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);

    await user.click(await screen.findByRole('tab', { name: 'Tipos elegibles (2)' }));
    expect(screen.getByRole('combobox', { name: 'Tipo destino de clientes.datos' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Replanificar' })).not.toBeInTheDocument();
    expect(screen.getByText(/hace falta el rol editor/)).toBeInTheDocument();
  });
});

describe('aplicar un plan', () => {
  it('sin permiso o sin ser propietario se explica y no se ofrece', async () => {
    stubPlan({ me: ADMIN });
    renderRoute(`/runs/${PLAN_ID}`);
    expect(await screen.findByText(/necesitas el permiso «Aplicar DDL»/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Modo seco' })).not.toBeInTheDocument();
  });

  it('un editor con permiso no puede aplicar', async () => {
    stubPlan({ role: 'editor' });
    renderRoute(`/runs/${PLAN_ID}`);
    expect(
      await screen.findByText('Solo el propietario del proyecto puede aplicar migraciones.'),
    ).toBeInTheDocument();
  });

  it('lanza el modo seco solo sobre destinos del motor y no de solo lectura', async () => {
    const fetchMock = stubPlan();
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);
    const select = await screen.findByRole('combobox', { name: 'Conexión destino' });
    expect(within(select).queryByRole('option', { name: /lectura/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Aplicar…' })).toBeDisabled();
    await user.selectOptions(select, 'destino');
    expect(screen.getByText(/Lanza un modo seco correcto/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Modo seco' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toEqual({
      operation: 'migrate_apply',
      params: { plan_run: PLAN_ID, target_connection: 'destino', mode: 'dry_run' },
    });
  });

  it('con un modo seco reciente exige casilla y alias escrito antes de aplicar', async () => {
    const fetchMock = stubPlan({ applications: [dryRun(new Date().toISOString())] });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Conexión destino' }), 'destino');
    await user.click(screen.getByRole('button', { name: 'Aplicar…' }));
    const dialog = await screen.findByRole('dialog');
    const submit = within(dialog).getByRole('button', { name: 'Aplicar ahora' });
    expect(within(dialog).getByText('No es atómico')).toBeInTheDocument();
    expect(submit).toBeDisabled();

    await user.click(within(dialog).getByRole('checkbox', { name: /Entiendo que no es atómico/ }));
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
      'Destino',
    );
    expect(submit).toBeDisabled();
    await user.clear(within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }));
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
      'destino',
    );
    await user.click(submit);

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toEqual({
      operation: 'migrate_apply',
      params: {
        plan_run: PLAN_ID,
        target_connection: 'destino',
        mode: 'apply',
        dry_run_run: DRY_ID,
        confirm: 'destino',
        on_error: 'undo',
        skip_missing_references: false,
      },
    });
  });

  it('al cerrar y reabrir hay que volver a confirmar, con las opciones por defecto', async () => {
    stubPlan({ applications: [dryRun(new Date().toISOString())] });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Conexión destino' }), 'destino');
    await user.click(screen.getByRole('button', { name: 'Aplicar…' }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('checkbox', { name: /Entiendo que no es atómico/ }));
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
      'destino',
    );
    await user.click(within(dialog).getAllByRole('radio')[1] as HTMLElement);
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: 'Aplicar…' }));
    const again = await screen.findByRole('dialog');
    expect(within(again).getByRole('checkbox', { name: /Entiendo que no es atómico/ })).not.toBeChecked();
    expect(within(again).getByRole('textbox', { name: 'Escribe «destino» para confirmar' })).toHaveValue('');
    expect(within(again).getAllByRole('radio')[0]).toBeChecked();
  });

  it('un modo seco de hace más de una hora no permite aplicar', async () => {
    const old = new Date(Date.now() - 61 * 60 * 1000).toISOString();
    stubPlan({ applications: [dryRun(old)] });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Conexión destino' }), 'destino');

    expect(screen.getByRole('button', { name: 'Aplicar…' })).toBeDisabled();
    expect(screen.getByRole('table', { name: 'Modos secos y aplicaciones' })).toHaveTextContent('Modo seco');
  });
});

describe('auditoría de la Fase 7', () => {
  it('muestra dentro del modal el error de la API al aplicar', async () => {
    stubPlan({
      applications: [dryRun(new Date().toISOString())],
      post: {
        status: 422,
        body: {
          title: 'Parámetros de la ejecución no válidos',
          status: 422,
          detail: 'El modo seco tiene más de 60 minutos: repítelo.',
        },
      },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${PLAN_ID}`);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Conexión destino' }), 'destino');
    await user.click(screen.getByRole('button', { name: 'Aplicar…' }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('checkbox', { name: /Entiendo que no es atómico/ }));
    await user.type(
      within(dialog).getByRole('textbox', { name: 'Escribe «destino» para confirmar' }),
      'destino',
    );
    await user.click(within(dialog).getByRole('button', { name: 'Aplicar ahora' }));

    expect(await within(dialog).findByText(/más de 60 minutos/)).toBeInTheDocument();
  });

  it('una aplicación en curso se cancela entre sentencias tras confirmarlo', async () => {
    stubEventSource();
    const running = {
      ...dryRun(new Date().toISOString()),
      status: 'running',
      finished_at: null,
      params: { plan_run: PLAN_ID, target_connection: 'destino', mode: 'apply' },
      my_role: 'owner',
    };
    const fetchMock = stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DRY_ID}`]: { body: running },
      [`POST /api/v1/runs/${DRY_ID}/cancel`]: { status: 202, body: { ...running, cancel_requested: true } },
    });
    const user = userEvent.setup();

    renderRoute(`/runs/${DRY_ID}`);

    await user.click(await screen.findByRole('button', { name: 'Cancelar' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cancelar la aplicación' });
    expect(within(dialog).getByText(/quedan en el destino/)).toBeInTheDocument();
    expect(callsTo(fetchMock, 'POST', `/api/v1/runs/${DRY_ID}/cancel`)).toHaveLength(0);
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar entre sentencias' }));
    await waitFor(() => expect(callsTo(fetchMock, 'POST', `/api/v1/runs/${DRY_ID}/cancel`)).toHaveLength(1));
    expect(screen.queryByText(/no se puede cancelar/)).not.toBeInTheDocument();
  });
});

describe('informe de la aplicación', () => {
  it('muestra la sentencia que falló y que la aplicación fue parcial', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DRY_ID}`]: {
        body: {
          ...dryRun(new Date().toISOString(), 'failed'),
          params: { plan_run: PLAN_ID, target_connection: 'destino', mode: 'apply' },
          my_role: 'owner',
          error_code: 'apply_partial',
          error_message: 'Falló la sentencia 2/2',
        },
      },
      [`GET /api/v1/runs/${DRY_ID}/migration-report`]: {
        body: {
          ...MIGRATION_REPORT,
          mode: 'apply',
          statements_hash: 'a'.repeat(64),
          statements: 2,
          applied: 1,
          failed_position: 2,
          failed_statement: 'CREATE TABLE pedidos',
          error: "Table 'pedidos' already exists",
        },
      },
    });

    renderRoute(`/runs/${DRY_ID}`);

    expect(await screen.findByText('Falló la sentencia 2')).toBeInTheDocument();
    expect(screen.getByText('Sentencias aplicadas: 1 de 2.')).toBeInTheDocument();
    expect(
      screen.getByText('Las sentencias anteriores quedaron aplicadas en el destino.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver el plan' })).toHaveAttribute('href', `/runs/${PLAN_ID}`);
    expect(screen.queryByRole('button', { name: 'Relanzar' })).not.toBeInTheDocument();
  });

  it('el modo seco lista lo que el destino rechaza y avisa si la comprobación es parcial', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DRY_ID}`]: {
        body: {
          ...dryRun(new Date().toISOString(), 'failed'),
          my_role: 'owner',
          error_code: 'object_invalid',
        },
      },
      [`GET /api/v1/runs/${DRY_ID}/migration-report`]: {
        body: {
          ...MIGRATION_REPORT,
          mode: 'dry_run',
          statements_hash: 'a'.repeat(64),
          statements: 2,
          applied: 0,
          objects: [{ statement: 't: clave primaria (c LONGTEXT)', error: 'mysql no admite ese tipo' }],
          partial: true,
        },
      },
    });

    renderRoute(`/runs/${DRY_ID}`);

    const table = await screen.findByRole('table', { name: 'Objetos que el destino rechaza' });
    expect(within(table).getByText('t: clave primaria (c LONGTEXT)')).toBeInTheDocument();
    expect(within(table).getByText('mysql no admite ese tipo')).toBeInTheDocument();
    expect(screen.getByText('Comprobación parcial')).toBeInTheDocument();
    expect(screen.queryByText('Modo seco correcto')).not.toBeInTheDocument();
  });

  it('dice cuántas sentencias quedaron aplicadas al cancelar', async () => {
    stubEventSource();
    stubApi({
      ...session(ALLOWED),
      [`GET /api/v1/runs/${DRY_ID}`]: {
        body: {
          ...dryRun(new Date().toISOString()),
          status: 'cancelled',
          params: { plan_run: PLAN_ID, target_connection: 'destino', mode: 'apply' },
          my_role: 'owner',
          error_code: 'cancelled',
          error_message: 'Cancelada entre sentencias: quedaron aplicadas 1 de 2 en el destino.',
        },
      },
      [`GET /api/v1/runs/${DRY_ID}/migration-report`]: {
        body: { ...MIGRATION_REPORT, mode: 'apply', applied: 1, cancelled: true },
      },
    });

    renderRoute(`/runs/${DRY_ID}`);

    expect(await screen.findByText('Cancelada entre sentencias')).toBeInTheDocument();
    expect(
      screen.getByText('Se aplicaron 1 de 2 sentencias antes de cancelar; quedan en el destino.'),
    ).toBeInTheDocument();
  });
});

describe('formulario de lanzamiento', () => {
  it('no ofrece aplicar y muestra solo las opciones del motor destino', async () => {
    stubEventSource();
    const MIGRATE_PLAN = {
      name: 'migrate_plan',
      title: 'Plan de migración DDL',
      description: 'Plan',
      form: true,
      params: [
        {
          name: 'source_connection',
          type: 'connection',
          required: true,
          default: null,
          description: 'o',
          minimum: null,
          maximum: null,
        },
        {
          name: 'target_engine',
          type: 'string',
          required: true,
          default: null,
          description: 'd',
          minimum: null,
          maximum: null,
          options: ['mariadb', 'mysql', 'postgresql'],
        },
        {
          name: 'charset',
          type: 'string',
          required: false,
          default: null,
          description: 'c',
          minimum: null,
          maximum: null,
          group: 'mysql',
        },
        {
          name: 'pg_schema',
          type: 'string',
          required: false,
          default: null,
          description: 'p',
          minimum: null,
          maximum: null,
          group: 'postgresql',
        },
      ],
    };
    const APPLY = {
      ...MIGRATE_PLAN,
      name: 'migrate_apply',
      title: 'Aplicar migración DDL',
      form: false,
      params: [],
    };
    stubApi({
      ...session(ALLOWED),
      'GET /api/v1/projects/5': { body: PROJECT },
      'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
      'GET /api/v1/projects/5/connections': { body: [MYSQL_TARGET] },
      'GET /api/v1/operations': { body: [NOOP, MIGRATE_PLAN, APPLY] },
    });
    const user = userEvent.setup();

    renderRoute('/projects/5');
    await user.click(await screen.findByRole('button', { name: 'Lanzar ejecución' }));
    const dialog = await screen.findByRole('dialog');
    await chooseOperation(user, dialog, 'Plan de migración DDL');
    expect(within(dialog).queryByRole('radio', { name: 'Aplicar migración DDL' })).not.toBeInTheDocument();

    expect(within(dialog).queryByRole('group', { name: 'Destino MariaDB/MySQL' })).not.toBeInTheDocument();
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Motor destino' }), 'mysql');
    expect(within(dialog).getByRole('group', { name: 'Destino MariaDB/MySQL' })).toBeInTheDocument();
    expect(within(dialog).queryByRole('group', { name: 'Destino PostgreSQL' })).not.toBeInTheDocument();
  });

  it('al cambiar de motor destino no se envían las opciones del anterior', async () => {
    stubEventSource();
    const param = { required: false, description: 'x', minimum: null, maximum: null, default: null };
    const MIGRATE_PLAN = {
      name: 'migrate_plan',
      title: 'Plan de migración DDL',
      description: 'Plan',
      form: true,
      params: [
        { ...param, name: 'source_connection', type: 'connection', required: true },
        {
          ...param,
          name: 'target_engine',
          type: 'string',
          required: true,
          options: ['mysql', 'postgresql'],
        },
        { ...param, name: 'charset', type: 'string', group: 'mysql' },
        { ...param, name: 'pg_schema', type: 'string', group: 'postgresql' },
      ],
    };
    const fetchMock = stubApi({
      ...session(ALLOWED),
      'GET /api/v1/projects/5': { body: PROJECT },
      'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
      'GET /api/v1/projects/5/connections': { body: [MYSQL_TARGET] },
      'GET /api/v1/operations': { body: [NOOP, MIGRATE_PLAN] },
      'POST /api/v1/projects/5/runs': { status: 202, body: { ...RUN, status: 'queued' } },
    });
    const user = userEvent.setup();

    renderRoute('/projects/5');
    await user.click(await screen.findByRole('button', { name: 'Lanzar ejecución' }));
    const dialog = await screen.findByRole('dialog');
    await chooseOperation(user, dialog, 'Plan de migración DDL');
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Conexión origen' }), 'destino');
    const engine = within(dialog).getByRole('combobox', { name: 'Motor destino' });
    await user.selectOptions(engine, 'mysql');
    const mysql = within(dialog).getByRole('group', { name: 'Destino MariaDB/MySQL' });
    await user.type(within(mysql).getByRole('combobox'), 'utf8mb4');
    await user.selectOptions(engine, 'postgresql');
    const postgres = within(dialog).getByRole('group', { name: 'Destino PostgreSQL' });
    await user.type(within(postgres).getByRole('textbox'), 'ventas');
    await user.click(within(dialog).getByRole('button', { name: 'Lanzar' }));

    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as {
      params: Record<string, unknown>;
    };
    expect(body.params).toMatchObject({ target_engine: 'postgresql', pg_schema: 'ventas' });
    expect(body.params).not.toHaveProperty('charset');
  });

  it('elige el primer motor destino y solo ofrece NUMBER y ancho de INT con origen Oracle', async () => {
    stubEventSource();
    const param = { required: false, description: 'x', minimum: null, maximum: null };
    const MIGRATE_PLAN = {
      name: 'migrate_plan',
      title: 'Plan de migración DDL',
      description: 'Plan',
      form: true,
      params: [
        { ...param, name: 'source_connection', type: 'connection', required: true, default: null },
        {
          ...param,
          name: 'target_engine',
          type: 'string',
          required: true,
          default: null,
          options: ['mariadb', 'mysql'],
        },
        {
          ...param,
          name: 'number_fallback',
          type: 'string',
          default: 'DOUBLE',
          options: ['DOUBLE', 'DECIMAL(38,10)', 'NUMERIC'],
          group: 'general',
        },
        { ...param, name: 'int_display_width', type: 'integer', default: 11, group: 'mysql' },
        { ...param, name: 'charset', type: 'string', default: null, group: 'mysql' },
      ],
    };
    const ORACLE_SOURCE = {
      ...MYSQL_TARGET,
      id: 9,
      alias: 'origen',
      connection_name: 'Oracle',
      db_type: 'oracle',
    };
    const fetchMock = stubApi({
      ...session(ALLOWED),
      'GET /api/v1/projects/5': { body: PROJECT },
      'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
      'GET /api/v1/projects/5/connections': { body: [MYSQL_TARGET, ORACLE_SOURCE] },
      'GET /api/v1/operations': { body: [NOOP, MIGRATE_PLAN] },
      'POST /api/v1/projects/5/runs': { status: 202, body: { ...RUN, status: 'queued' } },
      // W-2 (util_bbdd 9.1.0): tipo real de cada valor en el destino elegido.
      'GET /api/v1/engines/migration/fallback-choices': {
        body: {
          number_fallback: [
            { value: 'DOUBLE', target_type: 'DOUBLE' },
            { value: 'DECIMAL(38,10)', target_type: 'DECIMAL(38,10)' },
            { value: 'NUMERIC', target_type: 'DECIMAL(65,30)' },
          ],
          numeric_fallback: [],
        },
      },
    });
    const user = userEvent.setup();

    renderRoute('/projects/5');
    await user.click(await screen.findByRole('button', { name: 'Lanzar ejecución' }));
    const dialog = await screen.findByRole('dialog');
    await chooseOperation(user, dialog, 'Plan de migración DDL');

    const engine = within(dialog).getByRole('combobox', { name: 'Motor destino' });
    expect(engine).toHaveValue('');
    await user.selectOptions(engine, 'mariadb');
    expect(within(dialog).getByRole('group', { name: 'Destino MariaDB/MySQL' })).toBeInTheDocument();

    const source = within(dialog).getByRole('combobox', { name: 'Conexión origen' });
    await user.selectOptions(source, 'destino');
    expect(within(dialog).queryByLabelText('NUMBER sin precisión')).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText('Ancho de INT')).not.toBeInTheDocument();
    await user.selectOptions(source, 'origen');
    expect(within(dialog).getByLabelText('NUMBER sin precisión')).toBeInTheDocument();
    expect(within(dialog).getByLabelText('Ancho de INT')).toBeInTheDocument();
    expect(
      await within(dialog).findByRole('option', { name: 'NUMERIC → DECIMAL(65,30) en el destino' }),
    ).toBeInTheDocument();
    expect(within(dialog).getByRole('option', { name: 'DOUBLE' })).toBeInTheDocument();
    const fallbackCalls = fetchMock.mock.calls.map(([r]) => new URL((r as Request).url));
    expect(
      fallbackCalls.find((u) => u.pathname.endsWith('/fallback-choices'))?.searchParams.get('target'),
    ).toBe('mariadb');

    await user.click(within(dialog).getByRole('button', { name: 'Lanzar' }));
    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = (await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()) as {
      params: Record<string, unknown>;
    };
    expect(body.params).toMatchObject({ source_connection: 'origen', target_engine: 'mariadb' });
  });
});
