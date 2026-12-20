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

/** Alternativa con la longitud de la columna (`VARCHAR2(n CHAR)`, util_bbdd 9.2.0): `n` no es un número fijo. */
const COLUMN_LENGTH = /\(N[ )]/i;
/** Alternativa de `ENUM` con `CHECK (columna IN (...))` (util_bbdd 9.2.0): el sufijo ` CHECK` del catálogo. */
const WITH_CHECK = / CHECK$/i;

/** Tipo destino con lo que significan `n` y ` CHECK` en las alternativas de util_bbdd 9.2.0; si no, tal cual. */
function describedType(t: TFunction, type: string): string {
  if (WITH_CHECK.test(type)) return t('runs.types.enumCheck', { type });
  if (COLUMN_LENGTH.test(type)) return t('runs.types.columnLength', { type });
  return type;
}

/**
 * Texto de una alternativa de tipo destino: con su versión mínima del destino (`min_version`, util_bbdd 9.1.0), la
 * conversión de valores que hace la carga al copiar los datos (`value_adapters`, util_bbdd 9.1.0) y, en las de
 * util_bbdd 9.2.0, qué es `n` (la longitud de la columna o del valor más largo del `ENUM`) y qué añade ` CHECK`. El
 * valor que se envía sigue siendo el tipo tal cual.
 */
export function alternativeLabel(
  t: TFunction,
  rawType: string,
  since: string | null | undefined,
  adapter: string | null | undefined,
): string {
  const type = describedType(t, rawType);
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
