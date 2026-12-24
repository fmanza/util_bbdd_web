import { describe, expect, it } from 'vitest';

/**
 * Regla de las pantallas de resultados (ADR-016, `frontend.instructions.md`): los visores usan las piezas comunes de
 * `features/runs/results/` en lugar de copiarlas.
 */
/** Recortes (`slice(0, …)`) que no esconden elementos de una lista, con su motivo. */
const CUTS_ALLOWED: Readonly<Record<string, readonly string[]>> = {
  // El resumen de los nombres: el botón de al lado abre la lista entera.
  '/src/features/runs/results/ExpandableNames.tsx': ['names.slice(0, shown)'],
  // Aviso que nombra 10 tablas: están todas en la tabla de debajo, con su contador que filtra.
  '/src/features/runs/dump/dumpIssues.ts': ['names.slice(0, max)'],
  // El principio de una huella y de un SQL que se descarga entero.
  '/src/features/runs/ArtifactBrowser.tsx': ['selected.sha256.slice(0, 16)'],
  '/src/features/runs/bulk/BulkPreviewViewer.tsx': ['lines.slice(0, SQL_LINES)'],
  // Partes de una ruta, no una lista.
  '/src/features/runs/documentation/markdownNav.ts': [
    'text.slice(0, hashAt)',
    "current.split('/').slice(0, -1)",
    'value.slice(0, at)',
  ],
  '/src/features/runs/documentation/MarkdownViewer.tsx': ['...stack.slice(0, at + 1)'],
};
const LIST_SOURCES = import.meta.glob<string>(
  ['/src/features/runs/**/*.{ts,tsx}', '/src/features/explorer/**/*.{ts,tsx}'],
  { query: '?raw', import: 'default', eager: true },
);

const SOURCES = import.meta.glob<string>(['/src/features/runs/**/*.tsx', '!/src/**/*.test.tsx'], {
  query: '?raw',
  import: 'default',
  eager: true,
});

/** `Code block` permitido fuera de `CodeView`: una URL en el modal de enlace externo (no es código ni un fichero). */
const CODE_BLOCK_ALLOWED = new Set([
  '/src/features/runs/results/CodeView.tsx',
  '/src/features/runs/documentation/MarkdownViewer.tsx',
]);

describe('regla de las pantallas de resultados', () => {
  it('ningún visor define su propio Stat ni sus botones de descarga', () => {
    const offenders = Object.entries(SOURCES)
      .filter(([path]) => !path.includes('/results/'))
      .filter(([, code]) => /function (Stat|DownloadButtons)\b/.test(code))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });

  it('el código y los ficheros se muestran con CodeView', () => {
    const offenders = Object.entries(SOURCES)
      .filter(([path, code]) => !CODE_BLOCK_ALLOWED.has(path) && /<Code block\b/.test(code))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });

  it('ningún visor recorta una lista sin dar acceso al resto (regla 2)', () => {
    const cuts = Object.entries(LIST_SOURCES)
      .filter(([path]) => !path.includes('.test.'))
      .flatMap(([path, code]) =>
        [...code.matchAll(/[\w.]+(?:\([^()]*\))?\.slice\(\s*0\s*,[^)]*\)/g)].map(([cut]) => ({ path, cut })),
      );
    expect(cuts.filter(({ path, cut }) => !CUTS_ALLOWED[path]?.includes(cut))).toEqual([]);
    // Una excepción que ya no hace falta se quita.
    for (const [path, allowed] of Object.entries(CUTS_ALLOWED)) {
      expect(cuts.filter((x) => x.path === path).map(({ cut }) => cut)).toEqual(
        expect.arrayContaining([...allowed]),
      );
    }
  });

  it('NO_CLIP_BADGE se expande: como `style` compila, pero no hace nada (regla 6)', () => {
    const offenders = Object.entries(SOURCES)
      .filter(([, code]) => code.includes('={NO_CLIP_BADGE}'))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });

  it('los elementos de lista clicables reciben el foco (un NavLink sin href ni component es un <a> sin destino)', () => {
    const offenders = Object.entries(SOURCES)
      .filter(([, code]) => /<NavLink\b(?![^>]*\b(?:component|href)=)[^>]*>/.test(code))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });
});
