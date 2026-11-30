import { describe, expect, it } from 'vitest';

import { groupWarnings, MAX_MESSAGES_PER_CATEGORY } from './planWarnings';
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
