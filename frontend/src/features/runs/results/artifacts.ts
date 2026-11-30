// Utilidades de artefactos para las secciones de resultados (ADR-016): nombre, lenguaje de la vista previa y JSON.
import type { CodeLanguage } from '../sqlHighlight';

/** Tamaño máximo (caracteres) del JSON que se sangra: el de la vista previa de la API. */
const PRETTY_MAX_CHARS = 2 * 1024 * 1024;
import type { Artifact } from '../useRuns';

/** Nombre del fichero (último segmento de la ruta). */
export function fileName(artifact: Pick<Artifact, 'path'>): string {
  return artifact.path.split('/').at(-1) ?? artifact.path;
}

/** Lenguaje de la vista previa de un artefacto: SQL, JSON (también JSON Lines, `run.json` y `run.log`) o texto. */
export function artifactLanguage(artifact: Pick<Artifact, 'kind' | 'path'>): CodeLanguage {
  if (artifact.kind === 'sql') return 'sql';
  if (artifact.kind === 'log' || artifact.kind === 'manifest' || /\.jsonl?$/i.test(artifact.path))
    return 'json';
  return 'text';
}

/** `true` si el artefacto es JSON Lines (un objeto JSON por línea): `carga.jsonl`, `volcado.jsonl`, `run.log`. */
export function isJsonLines(artifact: Pick<Artifact, 'kind' | 'path'>): boolean {
  return artifact.kind === 'log' || /\.jsonl$/i.test(artifact.path);
}

/** JSON sangrado para leerlo (un documento JSON válido y no enorme); el resto, tal cual. */
export function prettyJson(code: string): string {
  // Se sangra hasta el máximo de la vista previa (2 MB) aunque no se resalte: una línea de 900 KB no se lee.
  if (code.length > PRETTY_MAX_CHARS) return code;
  try {
    return JSON.stringify(JSON.parse(code), null, 2);
  } catch {
    return code;
  }
}
