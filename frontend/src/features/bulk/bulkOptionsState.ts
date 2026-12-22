/** Opciones de la carga (interruptores del formulario). */
export interface BulkOptionsState {
  isolate: boolean;
  parallel: boolean;
  verifyCounts: boolean;
  /** Fechas con zona hacia columnas que no la guardan: en UTC en vez de la hora local del fichero (3.9.0). */
  utcDates: boolean;
  disableIndexes: boolean;
  syncPk: boolean;
  excludePk: boolean;
  overrideIdentity: boolean;
}

export const INITIAL_BULK_OPTIONS: BulkOptionsState = {
  isolate: false,
  parallel: false,
  verifyCounts: true,
  utcDates: false,
  disableIndexes: false,
  syncPk: true,
  excludePk: false,
  overrideIdentity: false,
};

export interface BulkOptionChange {
  option: keyof BulkOptionsState;
  value: boolean;
}

/**
 * Aplica un cambio respetando las exclusiones: paralelo ↔ desactivar índices (W-15.2) y excluir la PK ↔ forzar
 * identity (no tiene sentido cargar la PK y a la vez excluirla).
 */
export function bulkOptionsReducer(
  state: BulkOptionsState,
  { option, value }: BulkOptionChange,
): BulkOptionsState {
  const next = { ...state, [option]: value };
  if (value && option === 'parallel') next.disableIndexes = false;
  if (value && option === 'disableIndexes') next.parallel = false;
  if (value && option === 'excludePk') next.overrideIdentity = false;
  if (value && option === 'overrideIdentity') next.excludePk = false;
  return next;
}
