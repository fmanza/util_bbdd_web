import { describe, expect, it } from 'vitest';

import auditSource from '../../../backend/app/domain/identity/audit.py?raw';
import en from './en/features.json';
import es from './es/features.json';

/** Acciones de `AuditAction` (backend): la pantalla de auditoría muestra la clave en crudo si falta su texto. */
const ACTIONS = [...auditSource.matchAll(/^ {4}[A-Z_]+: Final = "([a-z_]+\.[a-z_]+)"/gm)].map(
  (m) => m[1] as string,
);

describe('textos de las acciones de auditoría', () => {
  it.each([
    ['es', es.admin.audit.actions],
    ['en', en.admin.audit.actions],
  ])('todas tienen texto en %s', (_language, actions: Record<string, Record<string, string>>) => {
    expect(ACTIONS.length).toBeGreaterThan(40);
    const missing = ACTIONS.filter((action) => {
      const [group = '', name = ''] = action.split('.');
      return !actions[group]?.[name];
    });
    expect(missing).toEqual([]);
  });
});
