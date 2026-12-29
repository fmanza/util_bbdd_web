import { describe, expect, it } from 'vitest';

import { createInstance } from 'i18next';

import enFeatures from '../../../i18n/en/features.json';
import esFeatures from '../../../i18n/es/features.json';
import {
  groupWarnings,
  LOSS_CODES,
  MAX_MESSAGES_PER_CATEGORY,
  textHasProposals,
  warningText,
} from './planWarnings';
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

  it('TYPE_ROW_SIZE_TEXT se traduce con la tabla y los tipos (util_bbdd 9.3.0)', () => {
    const w = warning('ancha', "VARCHAR(4000) pasa a TEXT: la fila de 'ancha' no cabe en MariaDB…", {
      column: 'notas',
      code: 'TYPE_ROW_SIZE_TEXT',
      source_type: 'VARCHAR2(4000 CHAR)',
      target_type: 'TEXT',
    });
    expect(warningText(i18n.getFixedT('es'), w)).toBe(
      'VARCHAR2(4000 CHAR) pasa a TEXT: la fila de ancha no cabe en MariaDB/MySQL (error 1118). ' +
        'Se pierde la longitud máxima; los datos caben igual.',
    );
    expect(textHasProposals(w)).toBe(false);
  });

  it('TABLE_ROW_TOO_LARGE lista como columnas sus proposals, o remite a «Tipo por columna» sin ellas', () => {
    const tooLarge = (proposals: string[]): PlanWarning =>
      warning('ancha', "La fila de 'ancha' ocupa 70000 bytes…", {
        column: null,
        category: 'TABLE',
        severity: proposals.length ? 'WARNING' : 'ERROR',
        code: 'TABLE_ROW_TOO_LARGE',
        target_type: '(fila demasiado grande)',
        proposals,
      });
    const t = i18n.getFixedT('es');
    const withColumns = tooLarge(['notas', 'detalle']);
    expect(warningText(t, withColumns)).toBe(
      'La fila de ancha no cabe en MariaDB/MySQL: CREATE TABLE fallará con el error 1118. ' +
        'Con «Pasar columnas a TEXT/BLOB» pasarían: notas, detalle.',
    );
    expect(textHasProposals(withColumns)).toBe(true);
    expect(warningText(i18n.getFixedT('en'), tooLarge([]))).toBe(
      'The row of ancha does not fit in MariaDB/MySQL: CREATE TABLE will fail with error 1118. ' +
        'Move columns to TEXT/BLOB in «Type per column» or remove columns from indexes and keys.',
    );
  });

  it('lo que la migración no traslada lista sus elementos en los dos idiomas (util_bbdd 9.7.0)', () => {
    for (const code of LOSS_CODES) {
      const w = warning('t', 'Mensaje de util_bbdd', {
        column: null,
        code,
        proposals: ['ix_a (a)', 'ix_b (b)'],
      });
      for (const lang of ['es', 'en']) {
        const text = warningText(i18n.getFixedT(lang), w);
        expect(text).toMatch(/: ix_a \(a\); ix_b \(b\)$/);
        expect(text).not.toContain('migrate.codes');
      }
      expect(textHasProposals(w)).toBe(true);
    }
  });

  it('TIME_RANGE_REDUCED distingue el destino de texto de Oracle de una hora del día (util_bbdd 11.2.0)', () => {
    const time = (target_type: string) =>
      warningText(
        i18n.getFixedT('es'),
        warning('t', 'x', { column: null, code: 'TIME_RANGE_REDUCED', target_type, proposals: ['hora'] }),
      );
    expect(time('TIME')).toMatch(/solo una hora del día.*: hora$/);
    expect(time('VARCHAR2')).toMatch(/texto de Oracle.*INTERVAL DAY TO SECOND las guarda: hora$/);
  });

  it('las FK sin ON DELETE u ON UPDATE conservan el mensaje de util_bbdd, que nombra las tablas', () => {
    for (const code of ['FK_ON_DELETE_IGNORED', 'FK_ON_UPDATE_IGNORED']) {
      const w = warning('a', "FK 'f' de 'a' a 'b': SQL Server no admite…", { category: 'FOREIGN_KEY', code });
      expect(warningText(i18n.getFixedT('es'), w)).toBe(w.message);
    }
  });

  it('sin tipo origen o con otro código, el mensaje de util_bbdd', () => {
    const t = i18n.getFixedT('es');
    expect(warningText(t, { ...TEXT_EXCEEDED, source_type: null })).toBe(TEXT_EXCEEDED.message);
    const other = warning('t1', 'Tipo elegido', { code: 'TYPE_OVERRIDDEN', source_type: 'DATE' });
    expect(warningText(t, other)).toBe('Tipo elegido');
    expect(textHasProposals(other)).toBe(false);
  });
});
