// Reglas de las listas del volcado (ADR-016): qué es una incidencia y cuándo se filtra por ellas al entrar.

import type { DumpPreviewTable } from './useDump';

/** A partir de cuántas tablas la lista empieza filtrada por «Con incidencias» (ADR-016, regla 2). */
export const ISSUES_FIRST_FROM = 50;

/** Los primeros `max` nombres y «y N más»: un aviso no lista 600 tablas. */
export function namesList(names: string[], andMore: (count: number) => string, max = 10): string {
  const shown = names.slice(0, max).join(', ');
  return names.length > max ? `${shown} ${andMore(names.length - max)}` : shown;
}

/** Incidencias de una tabla en la vista previa: sin destino, columnas obligatorias sin dato, columnas omitidas,
 * referencias fuera, en un ciclo o con filas en el destino que no se vacía. */
export function previewHasIssues(table: DumpPreviewTable, truncate: boolean): boolean {
  return (
    table.target_table === null ||
    table.missing_target_columns.length > 0 ||
    table.skipped_columns.length > 0 ||
    table.outside_references.length > 0 ||
    table.in_cycle ||
    (!truncate && (table.target_rows ?? 0) > 0)
  );
}
