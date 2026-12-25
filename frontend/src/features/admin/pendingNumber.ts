/** Cambio pendiente de un ajuste numérico: el valor nuevo, `null` (volver al valor por defecto) o un texto si el campo
 * está vacío o a medias. */
export type PendingNumber = number | string | null;

/** Algún campo del borrador está vacío o a medias: no se puede guardar. */
export function isIncomplete(draft: object): boolean {
  return Object.values(draft).some((value) => typeof value === 'string');
}
