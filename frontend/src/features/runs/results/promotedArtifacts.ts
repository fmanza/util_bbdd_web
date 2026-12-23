import { type Artifact, isMarkdownDocFile, isSiteFile } from '../useRuns';

/**
 * Artefactos «promovidos» (ADR-016, regla 3): los que se ven o se descargan en una sección de resultados salen del
 * navegador de artefactos y en su lugar se dice cuántos hay y en qué sección. Único punto con esa regla.
 */

/** Grupos de artefactos promovidos; cada uno tiene su mensaje `runs.artifactsBrowser.promoted.<group>`. */
export type PromotedGroup =
  'site' | 'markdown' | 'word' | 'excel' | 'graphs' | 'migrationScript' | 'dumpReport';

/** Script de un plan de migración (`outputs/sql/migracion_<motor>.sql`). */
export const isMigrationScript = (a: Artifact) =>
  a.kind === 'sql' && /^outputs\/sql\/migracion_[^/]+\.sql$/.test(a.path);
/** Informe Excel del volcado de util_bbdd (`outputs/excel/volcado.xlsx`). */
export const isDumpReport = (a: Artifact) => a.kind === 'excel' && a.path === 'outputs/excel/volcado.xlsx';
/** Libro Excel de una operación (`outputs/excel/`): las que generan uno solo lo ofrecen en su cabecera. */
export const isExcelBook = (a: Artifact) => a.kind === 'excel';
/** Imágenes de los grafos (SVG o PNG). */
export const isGraphImage = (a: Artifact) => a.kind === 'graphs' && /\.(svg|png)$/i.test(a.path);

type Rule = readonly [PromotedGroup, (artifact: Artifact) => boolean];

const COMMON: readonly Rule[] = [
  ['site', isSiteFile],
  ['markdown', isMarkdownDocFile],
];
const WORD_EXCEL: readonly Rule[] = [
  ['word', (a) => a.kind === 'word'],
  ['excel', isExcelBook],
];
/** 3.17.0: libro del plan, de lo que pasó en su destino y de la vista previa del volcado. */
const EXCEL: readonly Rule[] = [['excel', isExcelBook]];

const BY_OPERATION: Readonly<Record<string, readonly Rule[]>> = {
  documentation: WORD_EXCEL,
  compare: WORD_EXCEL,
  migrate_plan: [['migrationScript', isMigrationScript], ...EXCEL],
  migrate_apply: EXCEL,
  migrate_undo: EXCEL,
  dump_preview: EXCEL,
  dump_apply: [['dumpReport', isDumpReport]],
  relationship_graph: [['graphs', isGraphImage]],
};

export interface ArtifactListing {
  /** Lo que sigue en el navegador de artefactos. */
  listed: Artifact[];
  /** Grupos promovidos con su recuento (en el orden de las reglas). */
  promoted: { group: PromotedGroup; count: number }[];
}

/** Separa los artefactos de una ejecución entre los que se listan y los que se ven en su sección. */
export function splitArtifacts(operation: string, artifacts: Artifact[]): ArtifactListing {
  const rules = [...COMMON, ...(BY_OPERATION[operation] ?? [])];
  const counts = new Map<PromotedGroup, number>();
  const listed = artifacts.filter((artifact) => {
    const rule = rules.find(([, matches]) => matches(artifact));
    if (!rule) return true;
    counts.set(rule[0], (counts.get(rule[0]) ?? 0) + 1);
    return false;
  });
  return {
    listed,
    promoted: rules.flatMap(([group]) =>
      counts.has(group) ? [{ group, count: counts.get(group) ?? 0 }] : [],
    ),
  };
}
