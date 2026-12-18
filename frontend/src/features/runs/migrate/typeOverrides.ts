/** `"DATETIME=TIMESTAMP; TIME=INTERVAL DAY TO SECOND"` ⇄ `{ DATETIME: 'TIMESTAMP', … }` (parámetro `type_overrides`). */
export function parseOverrides(value: string | null | undefined): Record<string, string> {
  const result: Record<string, string> = {};
  for (const part of (value ?? '').split(';')) {
    const [source, target] = part.split('=');
    if (source?.trim() && target?.trim()) result[source.trim().toUpperCase()] = target.trim().toUpperCase();
  }
  return result;
}

export function formatOverrides(overrides: Record<string, string>): string {
  return Object.entries(overrides)
    .map(([source, target]) => `${source}=${target}`)
    .join('; ');
}

/** Clave de `column_overrides` de una columna: `TABLA.COLUMNA` con los nombres del origen. */
export function columnKey(table: string, column: string | null | undefined): string {
  return `${table}.${column ?? ''}`;
}
