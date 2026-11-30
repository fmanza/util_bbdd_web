# AUDIT_CODE — Entrega E3 (pantallas con muchas tablas)

- Fecha: 2026-11-30 · rama `feat/ejecuciones-resultados-e3` (sin commit)
- Alcance: `frontend/src/features/runs/{results,dump,migrate,compare,graphs}/…`, `RunOutputs.tsx`,
  `ArtifactBrowser.tsx`, «Lanzar ejecución», i18n, guías, ADR-016, `frontend.instructions.md`. Sin cambios de backend.

## Hallazgos corregidos

En la revisión visual con datos grandes (antes de esta auditoría):

| # | Severidad | Hallazgo | Corrección |
|---|---|---|---|
| V1 | Alta | La *Severidad* seguía cortada («INFORMACI…»): la etiqueta del Badge de Mantine tiene `overflow: hidden` y en una tabla su ancho mínimo es 0; la celda `nowrap` de la 2.4.0 no bastaba | `results/badges.ts` (`NO_CLIP_BADGE`) en severidad, volcado y comparación; medido en el navegador: 0 badges recortados |
| V2 | Media | `NavLink` sin `href` se pinta como `<a>` sin destino: la lista de artefactos y las nuevas listas no recibían el foco con el teclado | `component="button"`; regla en `resultRule.test.ts` |
| V3 | Media | El resumen del plan agrupaba solo por categoría: todo «TYPE» en dos filas | Agrupa también por mensaje (hasta 20 distintos por categoría) y filtra por mensaje |
| V4 | Baja | Listas de `MasterDetail` de 50: mucho scroll | 20 por página |
| V5 | Baja | JSON de 900 KB en una sola línea | Sangrado hasta 2 MB (sin resaltar por encima de 200 000 caracteres) |

En esta auditoría:

| # | Severidad | Hallazgo | Corrección |
|---|---|---|---|
| A1 | Media | Clave de fila de *Avisos* = severidad + categoría + objeto + mensaje: dos avisos idénticos de la misma columna repetían clave y React mezclaba filas | Clave por posición en la lista (`Map` aviso → índice) |
| A2 | Baja | `GraphBrowser` reagrupaba las 3 300 imágenes en cada render (p. ej. cada clic de zoom): la lista filtrada era un array nuevo | `useMemo` sobre `run.artifacts` |
| A3 | Baja | `URL.revokeObjectURL` en el mismo ciclo que el clic: algún navegador aún no ha empezado la descarga | Se libera a los 10 s |

## Revisión sin hallazgos bloqueantes

- **Seguridad**: los CSV se generan en el navegador (sin endpoint nuevo) con las celdas que empiezan por `=`, `+`,
  `-`, `@`, tabulador o retorno neutralizadas (`csv.test.ts`); los números negativos se quedan como números. Las
  imágenes son `<img>` desde la vista previa con CSP `sandbox`. No hay HTML crudo nuevo.
- **Contrato**: sin cambios de API; el agrupado de grafos se deduce del nombre de util_bbdd
  (`graphviz_ext_<tabla>[_page<N>]`), también para ejecuciones antiguas.
- **Rendimiento**: ninguna vista pinta más de 25 filas o 20 elementos; agrupados y filtros con `useMemo` donde el
  coste depende del tamaño (avisos, grafos).
- **Accesibilidad**: contadores que filtran como `<button aria-pressed>`, listas con nombre, recuentos con
  `aria-live`, paginación con etiquetas, marco de la imagen enfocable (`tabIndex=0`) para desplazarlo con el teclado,
  botones de zoom con nombre.
- **Tipado y reglas**: sin `any` ni aserciones no nulas; helpers fuera de los componentes (`dumpIssues.ts`,
  `planWarnings.ts`, `graphGroups.ts`) por Fast Refresh.

## Observaciones no corregidas (aceptadas)

- O1: el detalle de la ejecución sigue trayendo todos los artefactos (deuda conocida); el índice de grafos paginado
  en el servidor irá con ella.
- O2: sin estimación previa del grafo (solo aviso); llegará con el filtro de grafos (G60, E6).
- O3: en móvil, el distintivo del rol en la cabecera («Administr…») se recorta; anterior a E3 y fuera de las pantallas
  de resultados.
- O4: `ImageViewer` con zoom antes de que cargue la imagen no cambia el tamaño hasta conocer su ancho real.

## Pruebas

- Frontend: format, lint, tipos, 310/310 tests y build; tras A1–A3, `features/runs` 158/158, lint y tipos.
- Docs: `zensical build --strict`.
- E2E contra la imagen `e3`: 23 + 1 omitido (migración: sin bench MySQL).
- Revisión visual con datos grandes (claro, oscuro, móvil): sin scroll horizontal, sin errores, 0 badges recortados.

## Veredicto: **APROBADO**
