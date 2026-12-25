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
 * Aplica un cambio respetando la exclusión entre excluir la PK y forzar identity (no tiene sentido cargar la PK y a la
 * vez excluirla). Paralelo y desactivar índices se combinan desde util_bbdd 9.1.0 (W-06).
 */
export function bulkOptionsReducer(
  state: BulkOptionsState,
  { option, value }: BulkOptionChange,
): BulkOptionsState {
  const next = { ...state, [option]: value };
  if (value && option === 'excludePk') next.overrideIdentity = false;
  if (value && option === 'overrideIdentity') next.excludePk = false;
  return next;
}
