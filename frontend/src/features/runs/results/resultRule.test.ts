import { describe, expect, it } from 'vitest';

/**
 * Regla de las pantallas de resultados (ADR-016, `frontend.instructions.md`): los visores usan las piezas comunes de
 * `features/runs/results/` en lugar de copiarlas.
 */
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

  it('los elementos de lista clicables reciben el foco (un NavLink sin href ni component es un <a> sin destino)', () => {
    const offenders = Object.entries(SOURCES)
      .filter(([, code]) => /<NavLink\b(?![^>]*\b(?:component|href)=)[^>]*>/.test(code))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });
});
