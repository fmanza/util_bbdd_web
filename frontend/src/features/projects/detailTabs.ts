// Pestañas del detalle de un proyecto (`?tab=`). Cada una tiene su ayuda en `PROJECT_TAB_HELP` (help/helpMap.ts).

export const PROJECT_TABS = [
  'runs',
  'presets',
  'connections',
  'members',
  'templates',
  'sql',
  'bulk',
  'settings',
] as const;
export type ProjectTab = (typeof PROJECT_TABS)[number];
