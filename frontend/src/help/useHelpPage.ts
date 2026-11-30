import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import { sanitizeMarkdownHtml } from '../features/runs/documentation/markdownFrame';
import { helpLang, loadHelpPage } from './pages';

/** HTML saneado de una página de ayuda (el contenido es propio, pero se sanea igual: ADR-016). */
/** Prefijo de los `id` de las anclas: DOMPurify quita los que coinciden con propiedades de `document` o de los
 * formularios (`target`, `action`…, protección anti-«clobbering») y, sin prefijo, podrían repetir un `id` de la
 * aplicación. */
export const HELP_ID_PREFIX = 'help-';

async function renderHelp(markdown: string): Promise<string> {
  const { marked } = await import('marked');
  const prefixed = markdown.replace(/<a id="([\w-]+)"><\/a>/g, `<a id="${HELP_ID_PREFIX}$1"></a>`);
  return sanitizeMarkdownHtml(await marked.parse(prefixed, { gfm: true }));
}

export function useHelpPage(slug: string) {
  const { i18n } = useTranslation();
  const lang = helpLang(i18n.language);
  return useQuery({
    queryKey: ['help', lang, slug],
    queryFn: async () => {
      const markdown = await loadHelpPage(lang, slug);
      return { markdown, html: await renderHelp(markdown) };
    },
    staleTime: Infinity,
  });
}
