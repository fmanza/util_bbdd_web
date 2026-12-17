import { matchPath } from 'react-router';
import { describe, expect, it } from 'vitest';

import { ADMIN_NAV, MAIN_NAV } from '../app/navigation';
import { LAUNCH_LAYOUTS } from '../features/runs/launch/launchLayout';
import es from '../i18n/es/features.json';
import { PROJECT_TABS } from '../features/projects/detailTabs';
import {
  cardTopic,
  OPERATION_HELP,
  operationTopic,
  PROJECT_TAB_HELP,
  ROUTE_HELP,
  topicForPath,
} from './helpMap';
import { HELP_PAGES } from './pages';

/**
 * Regla 10 de ADR-016: cada pantalla del menú, cada operación y cada tarjeta de «Lanzar ejecución» tienen su ayuda en
 * español e inglés, con las mismas páginas y anclas, y los enlaces entre páginas llevan a páginas y anclas que existen.
 */
const SOURCES = import.meta.glob<string>('../../../docs/help/*/*.md', {
  query: '?raw',
  import: 'default',
  eager: true,
});

const pages: Record<string, Record<string, { anchors: Set<string>; text: string }>> = { es: {}, en: {} };
for (const [path, text] of Object.entries(SOURCES)) {
  const [, lang, slug] = /docs\/help\/(\w+)\/([\w-]+)\.md$/.exec(path) ?? [];
  if (!lang || !slug) continue;
  pages[lang] ??= {};
  (pages[lang] as Record<string, { anchors: Set<string>; text: string }>)[slug] = {
    anchors: new Set([...text.matchAll(/<a id="([\w-]+)"><\/a>/g)].map((m) => m[1] ?? '')),
    text,
  };
}

const exists = (page: string, anchor?: string) =>
  ['es', 'en'].every((lang) => {
    const entry = pages[lang]?.[page];
    return entry !== undefined && (anchor === undefined || entry.anchors.has(anchor));
  });

describe('ayuda de la aplicación (ADR-016, regla 10)', () => {
  it('las mismas páginas y anclas en español e inglés, y todas en el índice', () => {
    const slugs = Object.keys(pages.es ?? {}).sort();
    expect(slugs.length).toBeGreaterThan(10);
    expect(Object.keys(pages.en ?? {}).sort()).toEqual(slugs);
    expect(HELP_PAGES.map((p) => p.slug).sort()).toEqual(slugs);
    for (const slug of slugs) {
      expect([...(pages.en?.[slug]?.anchors ?? [])].sort(), slug).toEqual(
        [...(pages.es?.[slug]?.anchors ?? [])].sort(),
      );
    }
  });

  it('cada entrada del menú tiene su ayuda y las de las rutas existen', () => {
    const links = [...MAIN_NAV, ...ADMIN_NAV].flatMap((section) => section.items.map((item) => item.to));
    for (const to of links) {
      expect(
        ROUTE_HELP.some(([pattern]) => matchPath({ path: pattern, end: true }, to)),
        to,
      ).toBe(true);
    }
    for (const [pattern, topic] of ROUTE_HELP) {
      expect(exists(topic.page, topic.anchor), `${pattern} → ${topic.page}#${topic.anchor ?? ''}`).toBe(true);
    }
    expect(topicForPath('/admin/run-limits')).toEqual({ page: 'administracion', anchor: 'limites' });
    expect(topicForPath('/connections/3/explore')).toEqual({ page: 'explorador' });
  });

  it('cada pestaña del detalle de un proyecto tiene su ayuda', () => {
    expect(Object.keys(PROJECT_TAB_HELP).sort()).toEqual([...PROJECT_TABS].sort());
    for (const [tab, topic] of Object.entries(PROJECT_TAB_HELP)) {
      expect(exists(topic.page, topic.anchor), `${tab} → ${topic.page}#${topic.anchor ?? ''}`).toBe(true);
    }
  });

  it('cada operación tiene su página con «Cómo leer el resultado»', () => {
    const operations = Object.keys(es.runs.params);
    for (const operation of operations) {
      expect(OPERATION_HELP[operation], operation).toBeDefined();
      const topic = operationTopic(operation);
      expect(exists(topic.page, topic.anchor), `${operation} → ${topic.page}#${topic.anchor ?? ''}`).toBe(
        true,
      );
    }
  });

  it('cada tarjeta de «Lanzar ejecución» tiene su sección en la página de la operación', () => {
    for (const [operation, cards] of Object.entries(LAUNCH_LAYOUTS)) {
      for (const card of cards) {
        const topic = cardTopic(operation, card.id);
        expect(topic, `${operation}/${card.id}`).toBeDefined();
        expect(exists(topic?.page ?? '', topic?.anchor), `${operation}/${card.id}`).toBe(true);
      }
    }
    // Las tarjetas del diseño por defecto (operaciones sin diseño propio) no llevan icono.
    expect(cardTopic('noop', 'main')).toBeUndefined();
  });

  it('los enlaces entre páginas llevan a páginas y anclas que existen', () => {
    for (const lang of ['es', 'en']) {
      for (const [slug, page] of Object.entries(pages[lang] ?? {})) {
        for (const match of page.text.matchAll(/\]\(([\w-]+)\.md(?:#([\w-]+))?\)/g)) {
          expect(exists(match[1] ?? '', match[2]), `${lang}/${slug} → ${match[0]}`).toBe(true);
        }
      }
    }
  });
});
