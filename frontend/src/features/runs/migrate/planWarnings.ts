// Avisos del plan de migración: severidades y agrupación del resumen (ADR-016).

import type { PlanWarning } from './useMigrate';

export type Severity = PlanWarning['severity'];

export const SEVERITIES: readonly Severity[] = ['ERROR', 'WARNING', 'INFO'];
export const SEVERITY_COLORS: Record<Severity, string> = { ERROR: 'red', WARNING: 'yellow', INFO: 'gray' };

/** Mensajes distintos de una categoría a partir de los cuales se agrupa solo por categoría (los mensajes llevan nombres). */
export const MAX_MESSAGES_PER_CATEGORY = 20;

export interface WarningGroup {
  severity: Severity;
  category: string;
  /** Mensaje del grupo si se agrupa por mensaje; `undefined` si es la categoría entera. */
  message?: string | undefined;
  count: number;
  tables: number;
  sample: PlanWarning;
}

/**
 * Avisos agrupados para el resumen (ADR-016): por severidad, categoría y **mensaje** cuando los mensajes se repiten
 * («BOOLEAN → NUMBER(1,0)»: 150 tablas); si una categoría tiene más de `MAX_MESSAGES_PER_CATEGORY` mensajes distintos
 * (llevan nombres de tablas o columnas), por categoría. Con 1 258 avisos, unas pocas filas.
 */
export function groupWarnings(warnings: readonly PlanWarning[]): WarningGroup[] {
  const messages = new Map<string, Set<string>>();
  for (const w of warnings) {
    const key = `${w.severity}|${w.category}`;
    messages.set(key, (messages.get(key) ?? new Set<string>()).add(w.message));
  }
  const groups = new Map<string, { group: WarningGroup; tables: Set<string> }>();
  for (const w of warnings) {
    const category = `${w.severity}|${w.category}`;
    const byMessage = (messages.get(category)?.size ?? 0) <= MAX_MESSAGES_PER_CATEGORY;
    const key = byMessage ? `${category}|${w.message}` : category;
    const entry = groups.get(key) ?? {
      group: {
        severity: w.severity,
        category: w.category,
        message: byMessage ? w.message : undefined,
        count: 0,
        tables: 0,
        sample: w,
      },
      tables: new Set<string>(),
    };
    entry.group.count += 1;
    if (w.table) entry.tables.add(w.table);
    groups.set(key, entry);
  }
  return [...groups.values()]
    .map(({ group, tables }) => ({ ...group, tables: tables.size }))
    .sort((a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity) || b.count - a.count);
}
