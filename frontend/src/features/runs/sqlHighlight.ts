// Resaltado de código con `highlight.js` (núcleo + SQL y JSON), cargado una vez por lenguaje y bajo demanda. Lo usan
// `CodeView`/`HighlightedCode` (artefactos, migración, explorador, carga) y el visor Markdown (bloques ```sql del DDL
// de util_bbdd). JSON cubre también JSON Lines y `run.log` (el log de la ejecución es JSON, una línea por evento).
//
// `highlight.js` escapa el código y solo añade `<span class="hljs-…">`: su salida es segura como HTML.

export type Highlighter = (code: string) => string;
/** Lenguajes con resaltado; `text` se muestra tal cual. */
export type CodeLanguage = 'sql' | 'json' | 'text';

/** Por encima de este tamaño (caracteres) no se resalta: miles de `<span>` harían lenta la vista previa (hasta 2 MB). */
export const MAX_HIGHLIGHT_CHARS = 200_000;

const highlighters = new Map<Exclude<CodeLanguage, 'text'>, Promise<Highlighter>>();
let core: Promise<(typeof import('highlight.js/lib/core'))['default']> | null = null;

const GRAMMARS = {
  sql: () => import('highlight.js/lib/languages/sql'),
  json: () => import('highlight.js/lib/languages/json'),
} as const;

/** Función que devuelve el HTML resaltado de `language` (carga `highlight.js` y la gramática la primera vez). */
export function loadHighlighter(language: Exclude<CodeLanguage, 'text'>): Promise<Highlighter> {
  let loaded = highlighters.get(language);
  if (!loaded) {
    core ??= import('highlight.js/lib/core').then((module) => module.default);
    loaded = Promise.all([core, GRAMMARS[language]()]).then(([hljs, grammar]) => {
      hljs.registerLanguage(language, grammar.default);
      return (code: string) => hljs.highlight(code, { language, ignoreIllegals: true }).value;
    });
    highlighters.set(language, loaded);
  }
  return loaded;
}

/** Resaltador de SQL (compatibilidad: visor Markdown y tests). */
export function loadSqlHighlighter(): Promise<Highlighter> {
  return loadHighlighter('sql');
}

/**
 * Resalta los bloques ```sql de un HTML de `marked` (`<pre><code class="language-sql">`). El resto queda igual; sin
 * bloques SQL no carga `highlight.js`. El resultado debe pasar después por `sanitizeMarkdownHtml`.
 */
export async function highlightSqlBlocks(html: string): Promise<string> {
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const blocks = Array.from(doc.querySelectorAll('pre > code.language-sql'));
  if (blocks.length === 0) return html;
  const highlight = await loadSqlHighlighter();
  for (const code of blocks) {
    if (code.textContent.length > MAX_HIGHLIGHT_CHARS) continue;
    code.innerHTML = highlight(code.textContent);
    code.classList.add('hljs');
  }
  return doc.body.innerHTML;
}
