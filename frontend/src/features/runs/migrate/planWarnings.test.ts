import { describe, expect, it } from 'vitest';

import { createInstance } from 'i18next';

import enFeatures from '../../../i18n/en/features.json';
import esFeatures from '../../../i18n/es/features.json';
import { groupWarnings, MAX_MESSAGES_PER_CATEGORY, textHasProposals, warningText } from './planWarnings';
import type { PlanWarning } from './useMigrate';

const warning = (table: string, message: string, extra: Partial<PlanWarning> = {}): PlanWarning => ({
  table,
  column: 'c',
  category: 'TYPE',
  message,
  severity: 'WARNING',
  proposals: [],
  target_type: '',
  ...extra,
});

describe('resumen de avisos del plan', () => {
  it('agrupa por mensaje cuando se repite: una fila por conversión con sus tablas', () => {
    const warnings = [
      ...['t1', 't2', 't3'].map((t) => warning(t, 'BOOLEAN → NUMBER(1,0)')),
      ...['t1', 't2'].map((t) => warning(t, 'JSONB → CLOB')),
      warning('t1', 'TEXT → CLOB', { severity: 'INFO' }),
      warning('t9', 'Sin PK', { severity: 'ERROR', category: 'PK' }),
    ];
    const groups = groupWarnings(warnings);
    expect(groups.map((g) => [g.severity, g.message, g.count, g.tables])).toEqual([
      ['ERROR', 'Sin PK', 1, 1],
      ['WARNING', 'BOOLEAN → NUMBER(1,0)', 3, 3],
      ['WARNING', 'JSONB → CLOB', 2, 2],
      ['INFO', 'TEXT → CLOB', 1, 1],
    ]);
  });

  it('con demasiados mensajes distintos en una categoría, una sola fila de la categoría', () => {
    const warnings = Array.from({ length: MAX_MESSAGES_PER_CATEGORY + 1 }, (_, i) =>
      warning(`t${i}`, `Nombre acortado: t${i}`, { category: 'NAME' }),
    );
    const [group, ...rest] = groupWarnings(warnings);
    expect(rest).toHaveLength(0);
    expect(group).toMatchObject({
      category: 'NAME',
      message: undefined,
      count: MAX_MESSAGES_PER_CATEGORY + 1,
    });
  });
});

// util_bbdd 9.2.0 (W-5 de la ola 16): longitud que no cabe en el tipo en línea de Oracle, de texto y de binario.
const TEXT_EXCEEDED = warning(
  'clientes',
  'VARCHAR(5000) supera límite VARCHAR2 Oracle (4000); mapeado a CLOB',
  {
    column: 'notas',
    code: 'ORACLE_LENGTH_EXCEEDED',
    source_type: 'VARCHAR(5000)',
    target_type: 'CLOB',
    proposals: ['VARCHAR2(5000 CHAR)'],
  },
);
const BINARY_EXCEEDED = warning('fotos', 'VARBINARY(40000) supera límite RAW Oracle (2000); mapeado a BLOB', {
  column: 'imagen',
  code: 'ORACLE_LENGTH_EXCEEDED',
  source_type: 'VARBINARY(40000)',
  target_type: 'BLOB',
  proposals: [],
});

const i18n = createInstance();
void i18n.init({
  resources: { es: { translation: esFeatures }, en: { translation: enFeatures } },
  lng: 'es',
  interpolation: { escapeValue: false },
});

describe('avisos con código', () => {
  it('se agrupan por código aunque cada mensaje sea distinto', () => {
    const warnings = [
      TEXT_EXCEEDED,
      BINARY_EXCEEDED,
      warning('t1', 'BOOLEAN → NUMBER(1,0)'),
      warning('t2', 'BOOLEAN → NUMBER(1,0)'),
    ];
    const groups = groupWarnings(warnings);
    expect(groups.map((g) => [g.code, g.message, g.count, g.tables])).toEqual([
      ['ORACLE_LENGTH_EXCEEDED', undefined, 2, 2],
      [undefined, 'BOOLEAN → NUMBER(1,0)', 2, 2],
    ]);
  });

  it('no cuentan para el límite de mensajes distintos de su categoría', () => {
    const coded = Array.from({ length: MAX_MESSAGES_PER_CATEGORY + 1 }, (_, i) =>
      warning(`t${i}`, `VARCHAR(${5000 + i}) → CLOB`, { code: 'ORACLE_LENGTH_EXCEEDED' }),
    );
    const groups = groupWarnings([...coded, warning('t1', 'JSONB → CLOB')]);
    expect(groups.find((g) => !g.code)?.message).toBe('JSONB → CLOB');
  });

  it('ORACLE_LENGTH_EXCEEDED se traduce, con la alternativa EXTENDED si la hay', () => {
    const t = i18n.getFixedT('es');
    expect(warningText(t, TEXT_EXCEEDED)).toBe(
      'VARCHAR(5000) supera la longitud máxima de su tipo en Oracle: se emite CLOB. ' +
        'Con MAX_STRING_SIZE=EXTENDED (32767) sería VARCHAR2(5000 CHAR).',
    );
    expect(warningText(t, BINARY_EXCEEDED)).toBe(
      'VARBINARY(40000) supera la longitud máxima de su tipo en Oracle: se emite BLOB.',
    );
    expect(warningText(i18n.getFixedT('en'), BINARY_EXCEEDED)).toBe(
      'VARBINARY(40000) exceeds the maximum length of its Oracle type: BLOB is emitted.',
    );
    expect(textHasProposals(TEXT_EXCEEDED)).toBe(true);
  });

  it('sin tipo origen o con otro código, el mensaje de util_bbdd', () => {
    const t = i18n.getFixedT('es');
    expect(warningText(t, { ...TEXT_EXCEEDED, source_type: null })).toBe(TEXT_EXCEEDED.message);
    const other = warning('t1', 'Tipo elegido', { code: 'TYPE_OVERRIDDEN', source_type: 'DATE' });
    expect(warningText(t, other)).toBe('Tipo elegido');
    expect(textHasProposals(other)).toBe(false);
  });
});
