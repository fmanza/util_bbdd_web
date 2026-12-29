// Avisos del plan de migración: severidades, agrupación del resumen (ADR-016) y texto de los avisos con código.

import type { TFunction } from 'i18next';

import type { PlanWarning } from './useMigrate';

export type Severity = PlanWarning['severity'];

export const SEVERITIES: readonly Severity[] = ['ERROR', 'WARNING', 'INFO'];
export const SEVERITY_COLORS: Record<Severity, string> = { ERROR: 'red', WARNING: 'yellow', INFO: 'gray' };

/** Mensajes distintos de una categoría a partir de los cuales se agrupa solo por categoría (los mensajes llevan nombres). */
export const MAX_MESSAGES_PER_CATEGORY = 20;

export interface WarningGroup {
  severity: Severity;
  category: string;
  /** Mensaje del grupo si se agrupa por mensaje; `undefined` si es la categoría entera o un código. */
  message?: string | undefined;
  /** Código del grupo (`ORACLE_LENGTH_EXCEEDED`, `TYPE_CHOICE_AVAILABLE`…) si sus avisos lo tienen. */
  code?: string | undefined;
  count: number;
  tables: number;
  sample: PlanWarning;
}

/**
 * Avisos agrupados para el resumen (ADR-016): los que tienen **código** de util_bbdd, por severidad, categoría y código
 * (sus mensajes cambian con cada columna o longitud: `VARCHAR(5000)`, `VARCHAR(8000)`…); el resto, por severidad,
 * categoría y **mensaje** cuando los mensajes se repiten («BOOLEAN → NUMBER(1,0)»: 150 tablas) y, si una categoría tiene
 * más de `MAX_MESSAGES_PER_CATEGORY` mensajes distintos (llevan nombres de tablas o columnas), por categoría. Con 1 258
 * avisos, unas pocas filas.
 */
export function groupWarnings(warnings: readonly PlanWarning[]): WarningGroup[] {
  const messages = new Map<string, Set<string>>();
  for (const w of warnings) {
    if (w.code) continue;
    const key = `${w.severity}|${w.category}`;
    messages.set(key, (messages.get(key) ?? new Set<string>()).add(w.message));
  }
  const groups = new Map<string, { group: WarningGroup; tables: Set<string> }>();
  for (const w of warnings) {
    const category = `${w.severity}|${w.category}`;
    const byMessage = !w.code && (messages.get(category)?.size ?? 0) <= MAX_MESSAGES_PER_CATEGORY;
    const key = w.code ? `${category}|code|${w.code}` : byMessage ? `${category}|${w.message}` : category;
    const entry = groups.get(key) ?? {
      group: {
        severity: w.severity,
        category: w.category,
        message: byMessage ? w.message : undefined,
        code: w.code ?? undefined,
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

/** Clave estable de un grupo del resumen (para React y los tests). */
export const groupKey = (g: WarningGroup): string =>
  `${g.severity}|${g.category}|${g.code ?? ''}|${g.message ?? ''}`;

/**
 * Lo que la migración no puede trasladar igual (util_bbdd 9.7.0): un aviso por tabla y código, con los **elementos**
 * afectados (índices, columnas, `CHECK`) en `proposals`, no tipos alternativos.
 */
export const LOSS_CODES = [
  'CHECK_SKIPPED',
  'GENERATED_COLUMN_FLATTENED',
  'COLLATION_LOST',
  'IDENTITY_SEED_LOST',
  'ON_UPDATE_LOST',
  'DEFAULT_EXPRESSION_SKIPPED',
  'INDEX_PREDICATE_TRANSLATED',
  'INDEX_PREDICATE_LOST',
  'INDEX_METHOD_LOST',
  'INDEX_PREFIX_LOST',
  'INDEX_INCLUDE_LOST',
  'TEXT_KEY_UNSUPPORTED',
  'TIME_RANGE_REDUCED',
  // util_bbdd 11.1.0 y 11.2.0
  'PRECISION_REDUCED',
  'AUTO_INCREMENT_LOST',
  'CONSTRAINT_DISABLED_IN_SOURCE',
] as const;
type LossCode = (typeof LOSS_CODES)[number];

const lossCode = (w: PlanWarning): LossCode | undefined =>
  w.proposals.length > 0 ? LOSS_CODES.find((code) => code === w.code) : undefined;

/** `TIME_RANGE_REDUCED` hacia un texto de Oracle (util_bbdd 11.2.0): no caben las horas negativas ni de 100 en adelante. */
const lossKey = (code: LossCode, w: PlanWarning) =>
  code === 'TIME_RANGE_REDUCED' && w.target_type.startsWith('VARCHAR2') ? 'TIME_RANGE_REDUCED_TEXT' : code;

/**
 * Texto de un aviso en el idioma de la interfaz: los códigos que la web conoce se traducen con los datos del aviso
 * (W-5 de la ola 16); el resto, el mensaje de util_bbdd tal cual.
 *
 * `ORACLE_LENGTH_EXCEEDED` (util_bbdd 9.2.0): longitud de texto o binario que no cabe en el tipo en línea de Oracle;
 * `target_type` es el tipo emitido y `proposals[0]`, si lo hay, el que tendría con `MAX_STRING_SIZE=EXTENDED`.
 *
 * Fila de MariaDB/MySQL que no cabe (util_bbdd 9.3.0, opción `mariadb_row_size`): `TYPE_ROW_SIZE_TEXT` es una columna
 * pasada a `TEXT`/`BLOB` con `"fit"`; `TABLE_ROW_TOO_LARGE`, la tabla que sigue sin caber, y con `"warn"` sus
 * `proposals` son **nombres de columna** (las que `"fit"` pasaría), no tipos. Los bytes de la fila y el límite quedan
 * en el mensaje de util_bbdd (`plan.json`).
 */
export function warningText(t: TFunction, w: PlanWarning): string {
  if (w.code === 'ORACLE_LENGTH_EXCEEDED' && w.source_type) {
    const text = t('migrate.codes.ORACLE_LENGTH_EXCEEDED', { source: w.source_type, target: w.target_type });
    const extended = w.proposals[0];
    return extended ? `${text} ${t('migrate.codes.extendedProposal', { type: extended })}` : text;
  }
  if (w.code === 'TYPE_ROW_SIZE_TEXT' && w.source_type && w.table) {
    return t('migrate.codes.TYPE_ROW_SIZE_TEXT', {
      source: w.source_type,
      target: w.target_type,
      table: w.table,
    });
  }
  if (w.code === 'TABLE_ROW_TOO_LARGE' && w.table) {
    const text = t('migrate.codes.TABLE_ROW_TOO_LARGE', { table: w.table });
    const hint =
      w.proposals.length > 0
        ? t('migrate.codes.rowSizeProposal', { columns: w.proposals.join(', ') })
        : t('migrate.codes.rowSizeManual');
    return `${text} ${hint}`;
  }
  const loss = lossCode(w);
  if (loss) return `${t(`migrate.codes.${lossKey(loss, w)}`)}: ${w.proposals.join('; ')}`;
  return w.message;
}

/** Si `warningText` ya incluye las `proposals` del aviso (no hace falta la línea «Alternativas: …»). */
export const textHasProposals = (w: PlanWarning): boolean =>
  (w.code === 'ORACLE_LENGTH_EXCEEDED' && Boolean(w.source_type)) ||
  (w.code === 'TABLE_ROW_TOO_LARGE' && Boolean(w.table)) ||
  lossCode(w) !== undefined;
