// Buscador del centro de ayuda: todas las palabras (sin distinguir tildes ni mayúsculas) en el título o el texto de
// una sección; primero las que aciertan en el título.

import type { HelpPage } from './pages';

export interface SearchablePage extends HelpPage {
  title: string;
  sections: { anchor: string | undefined; title: string; text: string }[];
}

export interface HelpResult {
  slug: string;
  anchor: string | undefined;
  pageTitle: string;
  section: string;
  snippet: string;
}

const MAX_RESULTS = 30;
const SNIPPET = 140;

/** Minúsculas y sin diacríticos: «migración» encuentra «migracion». */
export function fold(text: string): string {
  return text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();
}

export function searchHelp(pages: readonly SearchablePage[], query: string): HelpResult[] {
  const terms = fold(query)
    .split(/\s+/)
    .filter((term) => term.length >= 2);
  if (terms.length === 0) return [];
  const results: (HelpResult & { score: number })[] = [];
  for (const page of pages) {
    for (const section of page.sections) {
      const title = fold(`${page.title} ${section.title}`);
      const text = fold(section.text);
      if (!terms.every((term) => title.includes(term) || text.includes(term))) continue;
      const at = Math.max(0, text.indexOf(terms[0] ?? '') - 40);
      const snippet = section.text.slice(at, at + SNIPPET).trim();
      results.push({
        slug: page.slug,
        anchor: section.anchor,
        pageTitle: page.title,
        // La introducción de la página (sin sección propia) se nombra solo por la página.
        section: section.title && section.title !== page.title ? section.title : '',
        snippet: `${at > 0 ? '… ' : ''}${snippet}${section.text.length > at + SNIPPET ? ' …' : ''}`,
        score: terms.filter((term) => title.includes(term)).length,
      });
    }
  }
  return results
    .sort((a, b) => b.score - a.score)
    .slice(0, MAX_RESULTS)
    .map(({ score: _score, ...result }) => result);
}
