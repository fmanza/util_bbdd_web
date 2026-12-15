/** Categorías del readiness de util_bbdd 8.0.0 en el orden en que se muestran. */
export const READINESS_CATEGORIES = [
  'connection',
  'pool',
  'server',
  'session',
  'privileges',
  'storage',
] as const;
export type ReadinessCategory = (typeof READINESS_CATEGORIES)[number];

/** Para qué se usa la base de datos: filtra los hallazgos por `purposes`. */
export const READINESS_PURPOSES = ['read', 'write', 'bulk'] as const;
export type ReadinessPurpose = (typeof READINESS_PURPOSES)[number];

/** Agrupa por categoría en el orden de `READINESS_CATEGORIES`, sin las categorías vacías. */
export function byCategory<T extends { category: ReadinessCategory }>(
  items: T[],
): [ReadinessCategory, T[]][] {
  return READINESS_CATEGORIES.map(
    (category) => [category, items.filter((item) => item.category === category)] as [ReadinessCategory, T[]],
  ).filter(([, group]) => group.length > 0);
}
