// Páginas de la ayuda de la aplicación (ADR-016, regla 10; sesión 2026-11-29, E4). El contenido vive en
// `docs/help/{es,en}/*.md` (fuente única: la SPA lo empaqueta y Zensical lo publica en el sitio); cada página se carga
// bajo demanda en su propio chunk. Las anclas son `<a id="…"></a>` explícitas, iguales en los dos idiomas.

export type HelpLang = 'es' | 'en';

/** Grupos del índice del centro de ayuda (clave i18n `help.groups.<grupo>`). */
export type HelpGroup = 'start' | 'daily' | 'operations' | 'admin' | 'reference';

export interface HelpPage {
  slug: string;
  group: HelpGroup;
}

/** Orden del índice del centro de ayuda. */
export const HELP_PAGES: readonly HelpPage[] = [
  { slug: 'inicio', group: 'start' },
  { slug: 'conexiones', group: 'daily' },
  { slug: 'explorador', group: 'daily' },
  { slug: 'proyectos', group: 'daily' },
  { slug: 'ejecuciones', group: 'daily' },
  { slug: 'documentacion', group: 'operations' },
  { slug: 'grafo', group: 'operations' },
  { slug: 'comparacion', group: 'operations' },
  { slug: 'migracion', group: 'operations' },
  { slug: 'volcado', group: 'operations' },
  { slug: 'carga', group: 'operations' },
  { slug: 'mi-cuenta', group: 'daily' },
  { slug: 'administracion', group: 'admin' },
  { slug: 'glosario', group: 'reference' },
  { slug: 'preguntas', group: 'reference' },
];

export const HELP_GROUPS: readonly HelpGroup[] = ['start', 'daily', 'operations', 'admin', 'reference'];

const SOURCES = import.meta.glob<string>('../../../docs/help/*/*.md', { query: '?raw', import: 'default' });

/** Ruta del módulo de una página (clave de `SOURCES`). */
export const helpSourceKey = (lang: HelpLang, slug: string) => `../../../docs/help/${lang}/${slug}.md`;

/** Idioma de la ayuda a partir del de la interfaz (`en-GB` → `en`). */
export function helpLang(language: string | undefined): HelpLang {
  return language?.startsWith('en') ? 'en' : 'es';
}

/** Markdown de una página; si no existe en ese idioma, el de la otra (nunca debería: lo comprueba un test). */
export async function loadHelpPage(lang: HelpLang, slug: string): Promise<string> {
  const loader =
    SOURCES[helpSourceKey(lang, slug)] ?? SOURCES[helpSourceKey(lang === 'es' ? 'en' : 'es', slug)];
  if (!loader) throw new Error(`Página de ayuda desconocida: ${slug}`);
  return loader();
}

/** Título de una página: su primer `# …`. */
export function helpTitle(markdown: string): string {
  return /^# (.+)$/m.exec(markdown)?.[1]?.trim() ?? '';
}

/** Texto plano de una página por secciones (para el buscador): cada sección con su ancla. */
export function helpSections(
  markdown: string,
): { anchor: string | undefined; title: string; text: string }[] {
  const sections: { anchor: string | undefined; title: string; text: string }[] = [];
  let anchor: string | undefined;
  let current = { anchor: undefined as string | undefined, title: helpTitle(markdown), text: '' };
  for (const line of markdown.split('\n')) {
    const id = /^<a id="([^"]+)"><\/a>$/.exec(line.trim());
    if (id) {
      anchor = id[1];
      continue;
    }
    const heading = /^##+ (.+)$/.exec(line);
    if (heading) {
      sections.push(current);
      current = { anchor, title: heading[1]?.trim() ?? '', text: '' };
      anchor = undefined;
      continue;
    }
    // Sin marcas de Markdown: «[texto](enlace)» → «texto»; negritas, código y tablas, fuera.
    current.text += `${line
      .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
      .replace(/[*`#>]/g, '')
      .replace(/\|/g, ' ')} `;
  }
  sections.push(current);
  return sections.map((s) => ({ ...s, text: s.text.replace(/\s+/g, ' ').trim() }));
}
