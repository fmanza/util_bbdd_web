// Grafos de relaciones agrupados por tabla (ADR-016). util_bbdd nombra cada imagen `graphviz_ext_<tabla>` o, si el
// grafo se reparte en varias, `graphviz_ext_<tabla>_page<N>` (`GraphvizRelationshipGraphExt`): la tabla sale del
// nombre, también en ejecuciones antiguas, sin índice aparte.

import type { Artifact } from '../useRuns';

export interface GraphGroup {
  /** Nombre de la tabla tal como queda en el fichero (util_bbdd sustituye los caracteres no válidos). */
  table: string;
  /** Imágenes de la tabla en orden de página. */
  pages: Artifact[];
}

const PREFIX = 'graphviz_ext_';
const NAME = /^(.*?)(?:_page(\d+))?\.(svg|png)$/i;

/** Tabla y página de una imagen de grafo; las que no siguen el patrón van con su nombre de fichero. */
export function graphPage(path: string): { table: string; page: number } {
  const file = path.split('/').at(-1) ?? path;
  const match = NAME.exec(file);
  const stem = match?.[1] ?? file;
  return {
    table: stem.startsWith(PREFIX) ? stem.slice(PREFIX.length) : stem,
    page: match?.[2] ? Number(match[2]) : 1,
  };
}

/** Imágenes agrupadas por tabla, por orden alfabético y con las páginas en orden. */
export function groupGraphs(images: readonly Artifact[]): GraphGroup[] {
  const groups = new Map<string, { page: number; artifact: Artifact }[]>();
  for (const artifact of images) {
    const { table, page } = graphPage(artifact.path);
    groups.set(table, [...(groups.get(table) ?? []), { page, artifact }]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' }))
    .map(([table, pages]) => ({
      table,
      pages: pages.sort((a, b) => a.page - b.page).map((p) => p.artifact),
    }));
}
