import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { TFunction } from 'i18next';
import { createInstance } from 'i18next';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, stubApi } from '../../../test/api';
import { stubEventSource } from '../../../test/eventSource';
import { NOOP, ORACLE_CONNECTION, PROJECT, RUN, RUN_ID } from '../../../test/fixtures_runs';
import { chooseOperation } from '../../../test/launch';
import { renderRoute } from '../../../test/render';
import enFeatures from '../../../i18n/en/features.json';
import esFeatures from '../../../i18n/es/features.json';
import type { Operation } from '../useRuns';
import { alternativeLabel, choiceForProposals, formatOverrides, parseOverrides } from './typeOverrides';

// «Tipos de datos» del plan de migración (2.8.0, util_bbdd 6.0.0 `type_overrides`/`type_choices`).

const param = (
  name: string,
  type: Operation['params'][number]['type'],
  extra: Partial<Operation['params'][number]> = {},
): Operation['params'][number] => ({
  name,
  type,
  required: false,
  default: null,
  description: name,
  minimum: null,
  maximum: null,
  options: null,
  group: null,
  ...extra,
});

const MIGRATE_PLAN: Operation = {
  name: 'migrate_plan',
  title: 'Plan de migración DDL',
  description: 'Plan',
  form: true,
  timeout_seconds: 3600,
  params: [
    param('source_connection', 'connection', { required: true }),
    param('source_schema', 'string'),
    param('target_engine', 'string', {
      required: true,
      options: ['mariadb', 'oracle', 'postgresql', 'sqlserver'],
    }),
    param('target_version', 'string', { group: 'general' }),
    param('oracle_max_string_size', 'string', {
      group: 'oracle',
      options: ['4000', '32767'],
      default: '4000',
    }),
    param('type_overrides', 'string', { group: 'types' }),
  ],
};

const CHOICES = [
  {
    source_type: 'DATE',
    default: 'DATETIME',
    alternatives: ['DATE'],
    code: 'TYPE_CHOICE_DATE_HAS_TIME',
    reason: 'DATE de Oracle incluye la hora',
  },
  {
    source_type: 'TIMESTAMP WITH TIME ZONE',
    default: 'DATETIME(6)',
    alternatives: ['VARCHAR(35)'],
    code: 'TYPE_CHOICE_TIME_ZONE',
    reason: 'zona',
  },
];

const WITH_VERSION = {
  source_type: 'RAW(16)',
  default: 'BYTEA',
  alternatives: ['UUID'],
  code: 'TYPE_CHOICE_VALUE_CONVERSION',
  reason: 'uuid',
  min_version: ['10'],
  value_adapters: ['uuid_from_bytes'],
};

// Origen MariaDB, para el par MariaDB → Oracle (con origen Oracle el destino Oracle no tiene catálogo).
const MARIADB_CONNECTION = {
  ...ORACLE_CONNECTION,
  id: 4,
  alias: 'tienda',
  connection_id: 10,
  connection_name: 'Tienda MariaDB',
  db_type: 'mariadb',
};

const TEXT_CHOICE = {
  source_type: 'TEXT',
  default: 'CLOB',
  code: 'TYPE_CHOICE_INLINE_TEXT',
  reason: 'texto',
};

// util_bbdd 9.2.0 (L5): ENUM con CHECK, de la longitud del valor más largo.
const ENUM_CHOICE = {
  source_type: 'ENUM',
  default: 'VARCHAR2(255 CHAR)',
  alternatives: ['VARCHAR2(n CHAR) CHECK'],
  code: 'TYPE_CHOICE_ENUM_CHECK',
  reason: 'enum',
};

function stubForm() {
  stubEventSource();
  return stubApi({
    ...session(ADMIN),
    'GET /api/v1/projects/5': { body: PROJECT },
    'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
    'GET /api/v1/projects/5/connections': { body: [ORACLE_CONNECTION, MARIADB_CONNECTION] },
    'GET /api/v1/operations': { body: [NOOP, MIGRATE_PLAN] },
    'GET /api/v1/engines/migration/type-choices': (request: Request) => {
      const query = new URL(request.url).searchParams;
      if (query.get('target') === 'oracle') {
        // util_bbdd 9.2.0: con MAX_STRING_SIZE=4000 no se ofrece VARCHAR2(32767 CHAR)
        const extended = query.get('oracle_max_string_size') === '32767';
        const alternatives = ['VARCHAR2(4000 CHAR)', ...(extended ? ['VARCHAR2(32767 CHAR)'] : [])];
        return { body: [ENUM_CHOICE, { ...TEXT_CHOICE, alternatives }] };
      }
      if (query.get('target') === 'sqlserver') {
        // util_bbdd 9.1.0: con la versión del destino solo vuelven las alternativas que tiene
        return {
          body:
            query.get('target_version') === '9'
              ? [{ ...WITH_VERSION, alternatives: [], min_version: [] }]
              : [WITH_VERSION],
        };
      }
      return { body: query.get('source') === 'oracle' && query.get('target') === 'mariadb' ? CHOICES : [] };
    },
    'POST /api/v1/projects/5/runs': { status: 202, body: { ...RUN, status: 'queued' } },
    [`GET /api/v1/runs/${RUN_ID}`]: { body: { ...RUN, status: 'queued', artifacts: [] } },
  });
}

describe('tipos de datos del plan de migración', () => {
  it('ofrece las alternativas del par de motores y envía la elección', async () => {
    const fetchMock = stubForm();
    const user = userEvent.setup();
    renderRoute('/projects/5');
    await user.click(await screen.findByRole('button', { name: 'Lanzar ejecución' }));
    const dialog = await screen.findByRole('dialog');
    await chooseOperation(user, dialog, MIGRATE_PLAN.title);

    const types = within(dialog).getByRole('group', { name: 'Tipos de datos' });
    expect(within(types).getByText(/Elige la conexión origen y el motor destino/)).toBeInTheDocument();
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Conexión origen' }), 'ventas');
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Motor destino' }), 'mariadb');

    const date = await within(types).findByRole('combobox', { name: /^DATE/ });
    expect(within(types).getByText(/El DATE de Oracle incluye la hora/)).toBeInTheDocument();
    expect(within(date).getByRole('option', { name: 'DATETIME (por defecto)' })).toBeInTheDocument();
    await user.selectOptions(date, 'DATE');

    await user.click(within(dialog).getByRole('button', { name: 'Lanzar' }));
    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    expect(await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json()).toMatchObject({
      operation: 'migrate_plan',
      params: { source_connection: 'ventas', target_engine: 'mariadb', type_overrides: 'DATE=DATE' },
    });
  });

  it('muestra la versión mínima de cada alternativa y la pide a la API con la versión del destino', async () => {
    const fetchMock = stubForm();
    const user = userEvent.setup();
    renderRoute('/projects/5');
    await user.click(await screen.findByRole('button', { name: 'Lanzar ejecución' }));
    const dialog = await screen.findByRole('dialog');
    await chooseOperation(user, dialog, MIGRATE_PLAN.title);
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Conexión origen' }), 'ventas');
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Motor destino' }), 'sqlserver');

    const types = within(dialog).getByRole('group', { name: 'Tipos de datos' });
    const raw = await within(types).findByRole('combobox', { name: /^RAW\(16\)/ });
    // Versión mínima y conversión de valores de la alternativa (util_bbdd 9.1.0, W-1 de la ola 16).
    expect(
      within(raw).getByRole('option', { name: 'UUID (desde la 10) · convierte los valores: bytes → UUID' }),
    ).toBeInTheDocument();
    expect(within(types).getByText(/convertir los valores al copiar/)).toBeInTheDocument();

    await user.type(within(dialog).getByRole('textbox', { name: 'Versión del destino' }), '9');
    await waitFor(() =>
      expect(
        callsTo(fetchMock, 'GET', '/api/v1/engines/migration/type-choices').some(
          (r) => new URL(r.url).searchParams.get('target_version') === '9',
        ),
      ).toBe(true),
    );
    await waitFor(() =>
      expect(within(types).queryByRole('option', { name: /UUID/ })).not.toBeInTheDocument(),
    );
  });

  it('pide los tipos según MAX_STRING_SIZE de Oracle y avisa de la elección que quita', async () => {
    const fetchMock = stubForm();
    const user = userEvent.setup();
    renderRoute('/projects/5');
    await user.click(await screen.findByRole('button', { name: 'Lanzar ejecución' }));
    const dialog = await screen.findByRole('dialog');
    await chooseOperation(user, dialog, MIGRATE_PLAN.title);
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Conexión origen' }), 'tienda');
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Motor destino' }), 'oracle');
    const types = within(dialog).getByRole('group', { name: 'Tipos de datos' });

    // ENUM con CHECK (W-6): motivo traducido y qué es n en la alternativa.
    const enumSelect = await within(types).findByRole('combobox', { name: /^ENUM/ });
    expect(within(types).getByText(/solo admite los valores del ENUM\.$/)).toBeInTheDocument();
    expect(
      within(enumSelect).getByRole('option', {
        name: 'VARCHAR2(n CHAR) CHECK · n = valor más largo; solo admite los valores del ENUM',
      }),
    ).toHaveValue('VARCHAR2(n CHAR) CHECK');

    // Con el valor por defecto (4000, STANDARD) la alternativa de EXTENDED no se ofrece.
    let text = await within(types).findByRole('combobox', { name: /^TEXT/ });
    expect(within(text).queryByRole('option', { name: 'VARCHAR2(32767 CHAR)' })).not.toBeInTheDocument();
    expect(
      callsTo(fetchMock, 'GET', '/api/v1/engines/migration/type-choices').every(
        (r) => new URL(r.url).searchParams.get('oracle_max_string_size') === '4000',
      ),
    ).toBe(true);

    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'MAX_STRING_SIZE' }), '32767');
    text = await within(types).findByRole('combobox', { name: /^TEXT/ });
    await waitFor(() =>
      expect(within(text).getByRole('option', { name: 'VARCHAR2(32767 CHAR)' })).toBeInTheDocument(),
    );
    await user.selectOptions(text, 'VARCHAR2(32767 CHAR)');

    // Al volver a 4000 la elección deja de valer: se quita y se avisa.
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'MAX_STRING_SIZE' }), '4000');
    expect(
      await within(types).findByText(
        'Se ha quitado una elección que este destino ya no admite: TEXT → VARCHAR2(32767 CHAR).',
      ),
    ).toBeInTheDocument();
    expect(within(types).getByRole('combobox', { name: /^TEXT/ })).toHaveValue('');

    await user.click(within(types).getByRole('button', { name: 'Cerrar el aviso' }));
    expect(within(types).queryByText(/Se ha quitado una elección/)).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Lanzar' }));
    await waitFor(() => expect(callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')).toHaveLength(1));
    const body = await callsTo(fetchMock, 'POST', '/api/v1/projects/5/runs')[0]?.json();
    expect(body.params).toMatchObject({ target_engine: 'oracle', oracle_max_string_size: '4000' });
    expect(body.params.type_overrides ?? null).toBeNull();
  });

  it('sin alternativas para el par lo dice y no envía tipos', async () => {
    stubForm();
    const user = userEvent.setup();
    renderRoute('/projects/5');
    await user.click(await screen.findByRole('button', { name: 'Lanzar ejecución' }));
    const dialog = await screen.findByRole('dialog');
    await chooseOperation(user, dialog, MIGRATE_PLAN.title);
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Conexión origen' }), 'ventas');
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Motor destino' }), 'postgresql');

    const types = within(dialog).getByRole('group', { name: 'Tipos de datos' });
    expect(await within(types).findByText(/no tiene tipos con alternativas/)).toBeInTheDocument();
  });
});

describe('alternativeLabel y choiceForProposals', () => {
  const t = ((key: string, options?: Record<string, string>) =>
    key === 'runs.types.since'
      ? `${options?.type} (desde la ${options?.version})`
      : key === 'runs.types.converts'
        ? `${options?.label} · ${options?.adapter}`
        : (options?.defaultValue ?? key)) as unknown as TFunction;

  it('compone la versión mínima y la conversión, o solo el tipo', () => {
    expect(alternativeLabel(t, 'UUID', '10', 'uuid_from_bytes')).toBe('UUID (desde la 10) · uuid_from_bytes');
    expect(alternativeLabel(t, 'TIMESTAMP', null, null)).toBe('TIMESTAMP');
  });

  it('casa un aviso por sus proposals, sin distinguir mayúsculas', () => {
    expect(choiceForProposals([WITH_VERSION], ['bytea', 'uuid'])).toBe(WITH_VERSION);
    expect(choiceForProposals([WITH_VERSION], ['BYTEA'])).toBeUndefined();
    expect(choiceForProposals(undefined, ['BYTEA', 'UUID'])).toBeUndefined();
  });
});

describe('alternativas de util_bbdd 9.2.0 (W-6)', () => {
  const i18n = createInstance();
  void i18n.init({
    resources: { es: { translation: esFeatures }, en: { translation: enFeatures } },
    lng: 'es',
    interpolation: { escapeValue: false },
  });

  it('explican n y CHECK, con la versión mínima y la conversión si las hay', () => {
    const es = i18n.getFixedT('es');
    expect(alternativeLabel(es, 'VARCHAR2(n CHAR)', null, null)).toBe(
      'VARCHAR2(n CHAR) · n = longitud de la columna',
    );
    expect(alternativeLabel(es, 'VARCHAR(n) CHECK', null, null)).toBe(
      'VARCHAR(n) CHECK · n = valor más largo; solo admite los valores del ENUM',
    );
    expect(alternativeLabel(es, 'NVARCHAR(n) CHECK', '2016', null)).toBe(
      'NVARCHAR(n) CHECK · n = valor más largo; solo admite los valores del ENUM (desde la 2016)',
    );
    expect(alternativeLabel(i18n.getFixedT('en'), 'VARCHAR2(n CHAR)', null, null)).toBe(
      'VARCHAR2(n CHAR) · n = column length',
    );
    // Sin n ni CHECK, como antes (NVARCHAR(MAX) o NUMBER(1,0) no son la plantilla de longitud).
    expect(alternativeLabel(es, 'NVARCHAR(MAX)', null, null)).toBe('NVARCHAR(MAX)');
    expect(alternativeLabel(es, 'NUMBER(1,0)', null, null)).toBe('NUMBER(1,0)');
  });

  it('los motivos nuevos están traducidos en los dos idiomas', () => {
    for (const lng of ['es', 'en']) {
      const t = i18n.getFixedT(lng);
      for (const code of ['TYPE_CHOICE_INLINE_TEXT_MAY_NOT_FIT', 'TYPE_CHOICE_ENUM_CHECK']) {
        expect(t(`runs.types.reason.${code}`)).not.toBe(`runs.types.reason.${code}`);
      }
    }
  });
});

describe('type_overrides como texto', () => {
  it('se lee y se escribe en el formato del backend', () => {
    expect(parseOverrides(' date = date ;TIME=Interval day to second;')).toEqual({
      DATE: 'DATE',
      TIME: 'INTERVAL DAY TO SECOND',
    });
    expect(formatOverrides({ DATE: 'DATE', TIME: 'VARCHAR2(15)' })).toBe('DATE=DATE; TIME=VARCHAR2(15)');
  });
});
