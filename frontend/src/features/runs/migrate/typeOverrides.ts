import type { TFunction } from 'i18next';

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

/**
 * Texto de una alternativa de tipo destino: con su versión mínima del destino (`min_version`, util_bbdd 9.1.0) y la
 * conversión de valores que hace la carga al copiar los datos (`value_adapters`, util_bbdd 9.1.0).
 */
export function alternativeLabel(
  t: TFunction,
  type: string,
  since: string | null | undefined,
  adapter: string | null | undefined,
): string {
  const label = since ? t('runs.types.since', { type, version: since }) : type;
  if (!adapter) return label;
  return t('runs.types.converts', {
    label,
    adapter: t(`runs.types.adapter.${adapter}`, { defaultValue: adapter }),
  });
}

/** Elección del catálogo que corresponde a un aviso `TYPE_CHOICE_AVAILABLE`: sus `proposals` son `[default, …alternativas]`. */
export function choiceForProposals<T extends { default: string; alternatives: string[] }>(
  choices: readonly T[] | undefined,
  proposals: readonly string[] | null | undefined,
): T | undefined {
  if (!choices || !proposals?.length) return undefined;
  const wanted = proposals.map((p) => p.toUpperCase()).join('|');
  return choices.find((c) => [c.default, ...c.alternatives].map((p) => p.toUpperCase()).join('|') === wanted);
}
