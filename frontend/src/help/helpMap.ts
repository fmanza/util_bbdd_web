// Qué página de ayuda corresponde a cada pantalla, operación y tarjeta del formulario «Lanzar ejecución»
// (ADR-016, regla 10). `helpMap.test.ts` exige una entrada para cada ruta del menú y cada operación, y que las anclas
// existan en las páginas de los dos idiomas.

import { matchPath } from 'react-router';

import { LAUNCH_LAYOUTS } from '../features/runs/launch/launchLayout';

export interface HelpTopic {
  page: string;
  anchor?: string | undefined;
}

/** Rutas de la aplicación → ayuda. La primera que encaja gana (las más concretas, antes). */
export const ROUTE_HELP: readonly (readonly [pattern: string, topic: HelpTopic])[] = [
  ['/', { page: 'inicio' }],
  ['/help', { page: 'inicio', anchor: 'ayuda' }],
  ['/account/password', { page: 'mi-cuenta', anchor: 'contrasena' }],
  ['/account/storage', { page: 'mi-cuenta', anchor: 'espacio' }],
  ['/account/tokens', { page: 'mi-cuenta', anchor: 'tokens' }],
  ['/projects', { page: 'proyectos' }],
  ['/projects/:projectId', { page: 'proyectos', anchor: 'miembros' }],
  ['/runs', { page: 'ejecuciones' }],
  ['/runs/:runId', { page: 'ejecuciones', anchor: 'detalle' }],
  ['/connections', { page: 'conexiones' }],
  ['/connections/new', { page: 'conexiones', anchor: 'crear' }],
  ['/connections/:connectionId/explore', { page: 'explorador' }],
  ['/connections/:connectionId/edit', { page: 'conexiones', anchor: 'crear' }],
  ['/connections/:connectionId', { page: 'conexiones', anchor: 'probar' }],
  ['/engines', { page: 'conexiones', anchor: 'motores' }],
  ['/engines/:dbType', { page: 'conexiones', anchor: 'motores' }],
  ['/admin/users', { page: 'administracion', anchor: 'usuarios' }],
  ['/admin/roles', { page: 'administracion', anchor: 'roles' }],
  ['/admin/sessions', { page: 'administracion', anchor: 'sesiones' }],
  ['/admin/allowlist', { page: 'administracion', anchor: 'destinos' }],
  ['/admin/audit', { page: 'administracion', anchor: 'auditoria' }],
  ['/admin/templates', { page: 'administracion', anchor: 'plantillas' }],
  ['/admin/queries', { page: 'administracion', anchor: 'queries' }],
  ['/admin/runs', { page: 'administracion', anchor: 'ejecuciones' }],
  ['/admin/run-limits', { page: 'administracion', anchor: 'limites' }],
  ['/admin/storage', { page: 'administracion', anchor: 'almacenamiento' }],
  ['/admin/server-image', { page: 'administracion', anchor: 'imagen' }],
];

/**
 * Pestañas del detalle de un proyecto (`?tab=`) → ayuda. La ruta es la misma para todas, así que la pantalla fija la
 * de su pestaña con `useScreenHelp`; `helpMap.test.ts` exige una entrada por pestaña de `PROJECT_TABS`.
 */
export const PROJECT_TAB_HELP: Readonly<Record<string, HelpTopic>> = {
  runs: { page: 'ejecuciones', anchor: 'lanzar' },
  presets: { page: 'ejecuciones', anchor: 'guardadas' },
  connections: { page: 'proyectos', anchor: 'conexiones' },
  members: { page: 'proyectos', anchor: 'miembros' },
  templates: { page: 'proyectos', anchor: 'plantillas' },
  sql: { page: 'explorador', anchor: 'sql' },
  bulk: { page: 'carga', anchor: 'fichero' },
  settings: { page: 'proyectos', anchor: 'ajustes' },
};

/** Ayuda de una ruta (o la de inicio). */
export function topicForPath(pathname: string): HelpTopic {
  return (
    ROUTE_HELP.find(([pattern]) => matchPath({ path: pattern, end: true }, pathname))?.[1] ?? {
      page: 'inicio',
    }
  );
}

/** Página de ayuda de cada operación (las escrituras, en la de su vista previa). */
export const OPERATION_HELP: Readonly<Record<string, string>> = {
  noop: 'ejecuciones',
  documentation: 'documentacion',
  relationship_graph: 'grafo',
  compare: 'comparacion',
  migrate_plan: 'migracion',
  migrate_apply: 'migracion',
  migrate_undo: 'migracion',
  dump_preview: 'volcado',
  dump_apply: 'volcado',
  dump_restore: 'volcado',
  bulk_preview: 'carga',
  bulk_apply: 'carga',
};

/** Ancla de «Cómo leer el resultado» de cada operación (por defecto, `resultado`). */
const RESULT_ANCHOR: Readonly<Record<string, string>> = {
  noop: 'detalle',
  migrate_apply: 'aplicar',
  migrate_undo: 'borrar',
  dump_apply: 'volcar',
  dump_restore: 'volcar',
  bulk_apply: 'cargar',
};

export function operationTopic(operation: string): HelpTopic {
  return {
    page: OPERATION_HELP[operation] ?? 'ejecuciones',
    anchor: RESULT_ANCHOR[operation] ?? 'resultado',
  };
}

/** Ayuda de una tarjeta del formulario: solo las del diseño propio de la operación (cada una con su ancla). */
export function cardTopic(operation: string, cardId: string): HelpTopic | undefined {
  const page = OPERATION_HELP[operation];
  const layout = LAUNCH_LAYOUTS[operation];
  if (!page || !layout?.some((card) => card.id === cardId)) return undefined;
  return { page, anchor: cardId };
}

/** Enlace interno de una página de ayuda (`pagina.md#ancla`) → tema; `undefined` si no es un enlace de la ayuda. */
export function topicFromHref(href: string): HelpTopic | undefined {
  const match = /^([\w-]+)\.md(?:#([\w-]+))?$/.exec(href);
  return match?.[1] ? { page: match[1], anchor: match[2] } : undefined;
}
