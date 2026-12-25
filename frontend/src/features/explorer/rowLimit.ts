/** Máximo de filas por consulta que admite la API (`limit`, 1-10 000). */
export const MAX_ROW_LIMIT = 10_000;

/** Límite escrito: `null` si está vacío (el del servidor), `undefined` si no es un entero entre 1 y el máximo. */
export function parseRowLimit(text: string): number | null | undefined {
  const value = text.trim();
  if (!value) return null;
  const limit = Number(value);
  return /^\d+$/.test(value) && limit >= 1 && limit <= MAX_ROW_LIMIT ? limit : undefined;
}
