import type { TFunction } from 'i18next';
import { describe, expect, it } from 'vitest';

import { ORACLE_ENGINE, PG_ENGINE } from '../../test/fixtures';
import {
  blockedOptions,
  buildConnectionSchema,
  type ConnectionFormValues,
  defaultChoice,
  hiddenParams,
  oneOfRules,
} from './connectionSchema';

const t = ((key: string, options?: Record<string, unknown>) =>
  options ? `${key} ${JSON.stringify(options)}` : key) as unknown as TFunction;

const ORACLE_PARAMS = {
  user: 'u',
  dsn: '',
  host: '',
  service_name: '',
  sid: '',
  tls_mode: '',
  connect_timeout: '',
  oracle_client_mode: '',
  oracle_client_path: '',
  pool_size: '',
};

function oracle(params: Partial<typeof ORACLE_PARAMS>, choice = 'service_name'): ConnectionFormValues {
  return {
    name: 'ora',
    description: '',
    password: 'p',
    read_only: true,
    visibility: 'private',
    params: { ...ORACLE_PARAMS, ...params },
    choices: { '0': choice },
  };
}

const schema = buildConnectionSchema(ORACLE_ENGINE, t, { hasStoredPassword: false });

function errors(values: ConnectionFormValues): Record<string, string> {
  const result = schema.safeParse(values);
  if (result.success) return {};
  return Object.fromEntries(result.error.issues.map((issue) => [issue.path.join('.'), issue.message]));
}

describe('reglas de util_bbdd 8 en el formulario de conexión (W-16.2)', () => {
  it('one_of: elige el que tiene valor o, si ninguno, el primero de clase plain (no el DSN)', () => {
    const found = oneOfRules(ORACLE_ENGINE)[0];
    if (!found) throw new Error('Oracle sin regla one_of');
    const { rule } = found;

    expect(defaultChoice(ORACLE_ENGINE, rule, {})).toBe('service_name');
    expect(defaultChoice(ORACLE_ENGINE, rule, { sid: 'ORCL' })).toBe('sid');
    expect(defaultChoice(ORACLE_ENGINE, rule, { dsn: 'db:1521/x' })).toBe('dsn');
  });

  it('one_of: solo se envía el elegido y es obligatorio', () => {
    const result = schema.safeParse(oracle({ service_name: 'FREEPDB1', sid: 'ORCL' }, 'sid'));

    expect(result.success && result.data.params).toEqual({ user: 'u', sid: 'ORCL' });
    expect(errors(oracle({}, 'sid'))['params.sid']).toContain('connections.form.required');
  });

  it('requires: Oracle thick pide la ruta del cliente', () => {
    expect(
      errors(oracle({ service_name: 'x', oracle_client_mode: 'thick' }))['params.oracle_client_path'],
    ).toContain('connections.form.requiredWhen');
    expect(errors(oracle({ service_name: 'x', oracle_client_mode: 'thin' }))).toEqual({});
  });

  it('applies_when con values: verify-ca solo con thin (el valor por defecto)', () => {
    expect(blockedOptions(ORACLE_ENGINE, 'tls_mode', { oracle_client_mode: '' })).toEqual(new Set());
    expect(blockedOptions(ORACLE_ENGINE, 'tls_mode', { oracle_client_mode: 'thick' })).toEqual(
      new Set(['verify-ca']),
    );
    expect(
      errors(
        oracle({
          service_name: 'x',
          tls_mode: 'verify-ca',
          oracle_client_mode: 'thick',
          oracle_client_path: 'ic',
        }),
      ),
    ).toEqual({ 'params.tls_mode': 'connections.form.option' });
  });

  it('applies_when sin values oculta el campo y no lo envía', () => {
    const engine = {
      ...PG_ENGINE,
      rules: [
        { kind: 'applies_when' as const, params: ['application_name'], when: { tls_mode: '*' }, values: [] },
      ],
    };

    expect(hiddenParams(engine, { tls_mode: '' }, {}).has('application_name')).toBe(false); // default «prefer»
    expect(
      hiddenParams({ ...engine, params: engine.params.map((p) => ({ ...p, default: null })) }, {}, {}),
    ).toEqual(new Set(['application_name']));
  });
});
