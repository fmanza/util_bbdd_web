---
applyTo: "frontend/**/*.{ts,tsx}"
---
# Frontend (React + TypeScript) — reglas

> **TL;DR** — TypeScript estricto, componentes funcionales, datos solo vía TanStack Query y el cliente OpenAPI
> generado, UI con Mantine, textos en i18n, accesibilidad WCAG 2.2 AA.

## Estructura
- `src/features/<área>/`: páginas, componentes y hooks de una funcionalidad (`useX.ts` con TanStack Query).
- `src/components/`: UI compartida sin lógica de negocio.
- `src/api/`: `client.ts` (único punto con `fetch`) y `schema.d.ts` (generado, no editar).
- Rutas en `src/app/router.tsx`, hijas de `Layout`; páginas de cada fase con `lazy` para dividir el bundle.

## Datos
- `queryKey` estables y jerárquicas (`['projects', projectId, 'runs']`); invalidar tras mutaciones.
- Errores: `ApiError` con *problem details*; mostrar `title`/`detail`, nunca trazas.
- Progreso de ejecuciones por SSE (Fase 3) con *fallback* a `refetchInterval`.

## UI y accesibilidad
- Mantine; tema en `app/theme.ts` (lo aplica `app/Providers.tsx`); modo oscuro automático.
- **Accesibilidad**, piezas comunes: colores con contraste en `app/palette.ts` (`theme.test.tsx` calcula los ratios) y bordes y
  foco en `app/global.css`; diálogos con `components/Modal.tsx` (devuelve el foco; ESLint prohíbe el `Modal` de Mantine);
  cargas con `components/Loading.tsx`; página con error con `components/PageError.tsx`; si desaparece lo que tenía el
  foco, `guardFocus` (`components/focus.ts`). El nombre accesible empieza por el texto visible.
- **Formularios con ayuda y varias columnas** (regla del proyecto): la ayuda (`description`) va **debajo** del campo
  (orden `label → input → description → error`, fijado en el tema; no se cambia con `inputWrapperOrder`). Las filas de
  campos usan `align="flex-start"` (o `alignItems: 'start'` en rejilla) y etiquetas de una línea, así todos los
  campos empiezan a la misma altura. El botón de un formulario en línea va dentro de `components/InlineAction.tsx`,
  nunca con márgenes fijos (`mt={50}`). Lo comprueba `components/formRule.test.tsx`.
- **Pantallas de resultados de ejecución** (regla del proyecto, [ADR-016](../../docs/adr/ADR-016-pantallas-de-resultados.md)):
  piezas comunes de `features/runs/results/`, nunca copias. Cada resultado es una `ResultSection` plegable (con más de
  una sección, las secundarias plegadas; resumen y acciones visibles plegada); cifras con `StatTiles`/`Stat`; el
  fichero principal de la operación, botón primario de su cabecera (`DownloadButton primary`), y ZIP por tipo; todo
  código o fichero de texto con `CodeView`/`HighlightedCode` (SQL o JSON, «Copiar», sin `Code block` suelto); lo que se
  ve en una sección sale de Artefactos por `promotedArtifacts.ts`, con su mensaje; estados y badges con `nowrap` y `NO_CLIP_BADGE`
  (`results/badges.ts`), sin recortar; pares clave-valor en `autoGrid` de varias columnas. Listas grandes (en toda la aplicación): `DataTable` (modo cliente),
  `MasterDetail` o `components/NameList` (nombres, con letras y páginas), nunca un «y N más» sin forma de ver el resto; con contadores que filtran (`Stat` con `onClick`) y «Con incidencias» por defecto por encima de 50;
  informes con `CsvButtons` (`results/csv.ts`: BOM, separador por idioma, fórmulas neutralizadas); imágenes con
  `ImageViewer`; elementos de lista clicables como `<button>` (un `NavLink` sin `href` no recibe el foco). Lo comprueba `features/runs/results/resultRule.test.ts`.
- **Ayuda de la aplicación** (regla del proyecto, ADR-016 regla 10): cada ruta del menú, operación y tarjeta de
  «Lanzar ejecución» tiene su página y ancla en `docs/help/{es,en}/*.md` y su entrada en `src/help/helpMap.ts`
  (`help/helpMap.test.ts` lo comprueba). Las secciones de resultados pasan `help={operationTopic(…)}` a
  `ResultSection`; una pantalla con tema propio usa `useScreenHelp`. El contenido se escribe para personas que no
  conocen el proyecto: qué es, cómo se hace, qué significa cada opción y cómo leer el resultado.
- Cada vista con estados de carga, vacío, error y sin permiso.
- Formularios: React Hook Form + Zod; errores asociados al campo; formularios de conexión generados desde los
  `connection_params` del catálogo de motores.
- Acciones destructivas: modal de confirmación que repite el nombre del recurso y muestra el modo seco.
- Vistas previas HTML de artefactos en `iframe` con `sandbox` (sin `allow-scripts` salvo necesidad justificada).

## Estilo
- Sin `any`; tipos del cliente generado; `import type` para tipos.
- Textos con `useTranslation()`; claves en `core.json` (lo que se ve sin pasar por una ruta lazy) o `features.json`
  (pantallas; se carga con la primera ruta lazy), **en `src/i18n/es/` y en `src/i18n/en/`** (inglés británico, términos
  en `.ai/glossary.md`). `i18n.test.ts` exige las mismas claves y marcadores en los dos idiomas, y `literals.test.ts`,
  que ningún texto visible esté escrito en el código.
- Permisos: `can(me, 'permiso')` (`features/auth/useAuth.ts`); las rutas y el menú de *Administración* toman el permiso
  de su entrada en `app/navigation.ts` (ADR-014). Nada compara con un nombre de rol.
- Prettier + ESLint (`npm run lint`) sin avisos.
