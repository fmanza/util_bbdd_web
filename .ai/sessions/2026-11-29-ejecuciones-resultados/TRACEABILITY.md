# TRACEABILITY

## Session metadata
- id: 2026-11-29-ejecuciones-resultados
- fecha: 2026-11-29
- rama: develop (sin commit)
- skill: new_feature (varias) + incidencias + huecos de util_bbdd
- fase: PLAN + AUDIT_PLAN (GO_CONDICIONAL; D1–D9 aprobadas y E6 añadida el 2026-11-29) + IMPLEMENT E1 + AUDIT_CODE E1 + VERSION 2.4.0 + IMPLEMENT E2 + AUDIT_CODE E2 + VERSION 2.5.0 + IMPLEMENT E3 + AUDIT_CODE E3 + VERSION 2.6.0 + IMPLEMENT E4 + AUDIT_CODE E4 + VERSION 2.7.0 + publicación + version_closure

## Prompt issued
Incidencias: `relationship_graph` falla por «Superó el tiempo máximo (3600 s)» (propuestas); en `migrate_plan`
MariaDB → Oracle, `datetime` se convierte en `DATE` y se quiere elegir `DATE` o `TIMESTAMP`, revisando el resto de
combinaciones. Mejoras visuales en las ejecuciones: documentación (tarjetas contraíbles y contraídas; Word y Excel
fuera de Artefactos con mensaje), `bulk_preview` (parámetros en varias columnas; vista previa de `preview.json`),
`bulk_apply` (vista previa de `carga.jsonl` y `result.json`; por qué `.jsonl`), `migrate_plan` (*Severidad* cortada;
replantear con 1 258 avisos, 569 tablas y 6 010 sentencias; script SQL como descarga principal), `dump_preview` y
`dump_apply` (replantear con 600 tablas; informe descargable; `volcado.xlsx` fuera de Artefactos), `compare`
(replantear con 236/629 tablas, 65 vistas y 6 rutinas; sin Word ni Excel en Artefactos), `relationship_graph`
(3 300+ imágenes; sin listado en Artefactos; búsqueda al estilo del visor Markdown; visor demasiado grande; ZIP).
Resaltado de log, JSON y SQL en todas las ejecuciones; normalizar las partes comunes. Ayuda interactiva accesible
(propuestas y enfoque). Las reglas decididas pasan a ser reglas del proyecto. «Puedes PROPONER ALTERNATIVAS. PLAN y
AUDIT_PLAN», guardado en el proyecto.

## Context supplied
- `CLAUDE.md`, `.github/SHARED_INSTRUCTIONS.md`, `.github/prompts/new_feature.prompt.md`,
  `.github/instructions/frontend.instructions.md`, `docs/plan/ROADMAP.md`, `docs/plan/UTIL_BBDD_GAPS.md`
- `frontend/src/features/runs/{RunDetailPage,RunOutputs,ArtifactBrowser,RunParamsSummary,TableFilterSummary,sqlHighlight}.tsx|ts`,
  `migrate/PlanViewer.tsx`, `documentation/DocumentationOutputs.tsx`, `dump/*`, `bulk/BulkPreviewViewer.tsx`,
  `compare/DiffViewer.tsx`
- `backend/app/core/config.py`, `jobs/worker.py`, `jobs/operations/documentation.py`, `api/v1/runs.py`,
  `workspace/layout.py`, `integrations/util_bbdd/{documentation,migrate,bulk,dump}.py`, `domain/runs/operations.py`
- util_bbdd 5.10.0 (solo lectura): `analysis/graphviz_ext.py`, `analysis/base.py`, `migrate/planner.py`,
  `migrate/_compat/type_map_*.py`

## AI output summary
- Causa del timeout: grafos de todas las tablas generados en serie por util_bbdd con un límite único de 1 h.
- Revisión de los mapeos temporales de las 12 combinaciones de util_bbdd: 7 con opción recomendada, 4 opcionales.
- util_bbdd no permite sustituir tipos en `MigrationPlanner` → propuesta de hueco G59 (y G60 filtro de grafos, G61
  grafos en paralelo).
- PLAN + AUDIT_PLAN en `PLAN.md`: modelo común de resultados, cambios por operación con alternativas, ayuda (H1–H7,
  contenido C-1/C-2/C-3), 10 reglas de proyecto, 5 entregas; veredicto GO_CONDICIONAL con decisiones D1–D9.
- Aclaraciones: recorridos guiados descartados; G60/G61 como entrega E6 tras util_bbdd; `RunDetail` solo se pide al
  abrir y al terminar (el progreso llega por SSE sin artefactos), corregido en el PLAN.
- Aprobación: «Añádelos como E6 y aprueba D1–D9, empieza E1».
- P4 verificado: `JsonLinesAuditSink` de util_bbdd puede llevar valores de clave en `message`; la vista previa no
  amplía el acceso (misma autorización que la descarga). P6: `bulk_preview` usa el diseño por defecto (tarjeta de un
  tercio, una columna).
- IMPLEMENT E1 — backend: `_previewable` con `JSON_PREVIEW_KINDS` (`.json`/`.jsonl` de bulk, dump, plan, diff,
  audit) y `ArchiveFormat` con `graphs` (`api/v1/runs.py`); test `test_graphs_archive_and_json_previews`; OpenAPI y
  `schema.d.ts` regenerados.
- IMPLEMENT E1 — frontend: `features/runs/results/` (nuevo: `ResultSection`, `StatTiles`/`Stat`, `DownloadBar`/
  `DownloadButton`, `CodeView`/`HighlightedCode`, `artifacts.ts`, `promotedArtifacts.ts`); `sqlHighlight.ts` con
  `loadHighlighter('sql'|'json')`; `SqlBlock` sobre `HighlightedCode`; `ArtifactBrowser` con `splitArtifacts` y
  `CodeView`; `RunOutputs` (informes de la comparación y grafos con ZIP); documentación con secciones plegadas
  (`?md=` abre el Markdown; Word/Excel único en la cabecera); `PlanViewer` (script como botón primario, Severidad
  `nowrap`); `DumpResultView` (`volcado.xlsx` primario); `DiffViewer`, `MigrationReportView`, `BulkResultView`,
  `BulkPreviewViewer`, `DumpPreviewViewer` en `ResultSection`; `defaultLayout` con tarjeta ancha de 3 columnas (>4
  parámetros).
- Reglas: ADR-016 (en `zensical.toml` y `docs/README.md`), sección en `frontend.instructions.md`, `resultRule.test.ts`.
- Docs: guías de proyectos y ejecuciones, documentación, migración, volcado y carga; CHANGELOG `[Unreleased]`.
- Tests: `results.test.tsx`, `resultRule.test.ts`, `launch.test.tsx` (tarjeta ancha), `migrate.test.tsx` (script y
  Severidad); adaptados `documentation.test.tsx`, `markdown.test.tsx`, `markdownViewer.test.tsx` y
  `e2e/documentation.spec.ts` (secciones plegadas).
- Validación: frontend format:check, lint, typecheck, 299/299 tests (`--maxWorkers=3`) y build OK; `zensical build
  --strict` OK; backend en `build/logs/e1_backend.txt`. Sin revisión visual en la imagen local ni E2E ejecutados.
- AUDIT_CODE E1 (`AUDIT_CODE_E1.md`): A1 avisos por formato ocultos al plegar → distintivo «N avisos»; A2 estado del
  resaltado por lenguaje; A3 clave huérfana. Veredicto APROBADO CON CONDICIONES (pytest, revisión visual, E2E).
- Imagen `util_bbdd_web:e1` en una instancia aislada (`COMPOSE_PROJECT_NAME=ubw-e2e`, puerto 8082) y bench PostgreSQL
  17 + MySQL 8.4 (`ubw-bench-pg`, `ubw-bench-mysql`). E2E 24/24. Revisión visual con capturas (claro, oscuro, móvil):
  V1 informes de la comparación plegados (abiertos si hay SQL) con descargas en la cabecera; V2 flecha de
  *Configuración*; V3 `CodeView` con alto máximo y región con nombre. pytest 913 passed. AUDIT_CODE E1: APROBADO.
- Etiquetas i18n de los parámetros de `bulk_preview`, `bulk_apply`, `dump_apply`, `dump_restore` y `migrate_apply`
  (`runs.params.*`) y opciones `insert`/`update`/`delete`/`dry_run`/`apply` (`runs.options.*`), es/en.
- VERSION 2.4.0: CHANGELOG `[2.4.0] - 2026-11-30`; versión en `backend/pyproject.toml`, `backend/app/__init__.py`,
  `frontend/package.json` (+ `package-lock.json`), `backend/uv.lock`, `openapi/openapi.json` (+ `schema.d.ts`) y
  `.env.example`; fila en `.ai/sessions/INDEX.md`. Sin commit (propuesto).
- Commit `0d94646` (`release: v2.4.0 …`) en la rama `feat/ejecuciones-resultados-e1` (sin push). Instancia `ubw-e2e`
  y bench parados (quedan los volúmenes `ubw-e2e_data` y `ubw-e2e_workspace`).
- IMPLEMENT E2 (D1: T-A + T-B + T-C): P1 verificado (`finalize_run` registra lo generado al cortar).
  `app/domain/runs/limits.py` (nuevo: `job_timeout`, `idle_timeout`, `format_duration`); `Settings.job_timeout_overrides`
  (JSON) y `job_idle_timeout_seconds` (1800); `OperationSpec.timeout_seconds` (6 h documentación, grafo y comparación)
  e `idle_timeout` (solo grafo); worker `_enforce_limits`/`_track_progress` (progreso en memoria, sin migración) y
  mensajes `jobs.timeout_after`/`jobs.idle_timeout` con último progreso; `OperationOut.timeout_seconds` e
  `idle_timeout_seconds`; «Lanzar ejecución» muestra los límites (`formatLimit`).
- Hallazgo: `docker-compose.yml` no pasaba `UBW_JOB_TIMEOUT_SECONDS`; ahora pasa las tres variables (vacía = `{}`) y
  `.env.example` las documenta (probado con `docker compose config`, también JSON con comillas desde `.env`).
- Docs: ADR-017, G59–G61 en `UTIL_BBDD_GAPS.md`, `architecture.md`, `deployment.md`, `documentacion.md`,
  `troubleshooting.md`, ADR-002; CHANGELOG `[Unreleased]`.
- Tests: `tests/unit/test_job_limits.py` (precedencia, rango, inactividad, duración, worker), catálogo en
  `test_documentation.py`, motivo en `test_runs.py`; `launch.test.tsx` (texto del límite); fixtures con
  `timeout_seconds`.
- Petición del usuario: «Los parámetros deben ser configurados visualmente por un administrador». Decisión: página
  *Administración → Límites de las ejecuciones* (`/admin/run-limits`, sección *Operación*, permiso existente
  `runs.admin`) con el mecanismo de ADR-012 (`app_settings`, variables como valor por defecto, sin reiniciar).
  Backend: `app/domain/runs/limit_settings.py` (nuevo: `effective_limits`, `limits_state`, `update_limits`; auditoría
  `run.limits_update` solo con lo que fija el admin), `app/api/v1/admin_run_limits.py` (nuevo: `GET`/`PATCH`, 422
  traducible `api.unknown_operations`), catálogo y worker con los límites efectivos (worker: caché de 10 s).
  Frontend: `features/admin/RunLimitsPage.tsx` y `useRunLimits.ts` (nuevos; minutos, «Restablecer», origen del valor
  por defecto), menú y ruta, textos es/en, ayuda del permiso. Tests: `tests/api/test_run_limits.py`,
  `features/admin/runLimits.test.tsx`. Docs: ADR-017 (puntos 5-6), `usuarios_y_sesiones.md` › Límites de las
  ejecuciones, `guia_usuario.md`, `troubleshooting.md`, `documentacion.md`, `deployment.md`, CHANGELOG.
- Imagen `util_bbdd_web:e2` en `ubw-e2e` (8082): capturas de la página (claro, oscuro, móvil; sin scroll horizontal
  ni errores) y prueba de punta a punta: guardar 480 min para el grafo → catálogo 28800 s y auditoría con solo ese
  cambio; restablecer → 21600 s.
- Validación E2: backend ruff, mypy, contrato y pytest 926 passed (`-m "not integration"`); frontend 303/303, lint,
  tipos y build; `zensical build --strict` OK tras corregir el ancla (`#límites-de-las-ejecuciones`: los slugs
  conservan las tildes) y `uv sync --frozen` después.
- AUDIT_CODE E2 (`AUDIT_CODE_E2.md`): A1 (alta) `_track_progress` sin capturar excepciones podía parar el worker y
  todas sus ejecuciones → `try/except`, sin juzgar la inactividad esa vuelta; A2 auditoría solo de lo que fija el
  admin; A3 cabecera vacía con texto para lectores de pantalla. Veredicto APROBADO.
- VERSION 2.5.0: CHANGELOG `[2.5.0] - 2026-11-30`; versión en `pyproject.toml`, `__init__.py`, `package.json`
  (+ lock), `uv.lock`, `openapi.json` (+ `schema.d.ts`) y `.env.example`; fila de `INDEX.md` ampliada.
- Push y PR #36 (2.4.0 + 2.5.0) contra `develop`. E3 en la rama `feat/ejecuciones-resultados-e3` (desde la de E1/E2).
- IMPLEMENT E3: P5 verificado (`DataTable` en modo cliente: búsqueda, orden, 25 por página, recuento accesible).
  Comunes nuevos en `features/runs/results/`: `csv.ts` + `CsvButtons` (BOM, `;`/`,` por idioma, fórmulas
  neutralizadas), `MasterDetail` (50 por página, búsqueda, detalle), `ImageViewer` (ajustar, zoom, 100 %, pestaña
  nueva) y `Stat` con `onClick`/`aria-pressed`. Volcado: `dump/DumpTables.tsx` + `dumpIssues.ts` (contadores que
  filtran, «Con incidencias» por defecto con más de 50, CSV) y avisos con como mucho 10 nombres. Plan:
  `migrate/PlanSections.tsx` + `planWarnings.ts` (Resumen agrupado → Avisos filtrados, Tablas en lista-detalle,
  Script completo). Comparación: `EntryList` en `MasterDetail`, contadores que filtran. Grafos: `graphs/graphGroups.ts`
  (tabla y página desde el nombre de util_bbdd) y navegador con `ImageViewer`; aviso de volumen en «Lanzar ejecución».
- Simplificaciones frente al PLAN: (1) G-A sin endpoint ni `index.json`: el detalle ya trae todos los artefactos (deuda
  aceptada), así que el agrupado, la búsqueda y la paginación se hacen en el navegador, también en ejecuciones
  antiguas; el endpoint paginado irá con la deuda de `RunDetail`. (2) T-D sin estimación: aviso fijo en el formulario;
  la cuenta real llegará con el filtro de grafos (G60, E6), cuyo «Probar patrones» ya lee el catálogo.
- Hallazgo de accesibilidad: `NavLink` sin `href` se pinta como `<a>` sin destino (sin foco de teclado); arreglado en
  `MasterDetail` y `ArtifactBrowser` (`component="button"`) y comprobado en `resultRule.test.ts`.
- Docs: ADR-016 (reglas 2, 8 y 9), `frontend.instructions.md`, guías de migración, volcado, comparación y
  documentación; CHANGELOG `[Unreleased]`.
- Revisión visual de E3 con datos grandes (imagen `util_bbdd_web:e3`, proyecto `revision-e3`): SQLite de 150 tablas
  con FK (origen, variante y destino del volcado, generadas en el scratchpad) y schema `grande` de 150 tablas en el
  bench PostgreSQL; grafo (221 imágenes), comparación (49 tablas con diferencias), vista previa (150 tablas, 10 con
  incidencias), volcado (falla en 5 tablas, a propósito) y plan a Oracle (750 avisos). Claro, oscuro y móvil: sin
  scroll horizontal ni errores de consola; ninguna vista pinta más de 25 filas.
- Correcciones tras la revisión: (1) el resumen agrupaba solo por categoría (todo «TYPE»): ahora también por mensaje
  si una categoría tiene hasta 20 mensajes distintos (5 grupos: BOOLEAN, JSONB, TIME, TEXT, TIMESTAMPTZ), con filtro
  de mensaje en *Avisos*; (2) listas de `MasterDetail` de 20 en 20 (con 50, mucho scroll); (3) JSON sangrado hasta
  2 MB; (4) **la *Severidad* seguía cortada** («INFORMACI…»): la etiqueta del Badge de Mantine tiene `overflow:
  hidden` y en una tabla su ancho mínimo es 0; la corrección de la 2.4.0 (celda `nowrap`) no bastaba y no se vio
  porque aquel plan no tenía avisos. `results/badges.ts` (`NO_CLIP_BADGE`) en severidad, volcado y comparación; la
  revisión mide los badges recortados (`scrollWidth > clientWidth`): 0 en todas las pantallas.
- Validación E3: frontend format, lint, tipos, tests y build; `zensical build --strict`; E2E 23 + 1 omitido
  (migración: sin bench MySQL) contra la imagen `e3`. Sin cambios de backend.
- AUDIT_CODE E3 (`AUDIT_CODE_E3.md`): A1 clave de fila de *Avisos* por posición (avisos idénticos), A2 `useMemo` del
  agrupado de grafos, A3 `revokeObjectURL` diferido. Veredicto APROBADO.
- VERSION 2.6.0: CHANGELOG `[2.6.0] - 2026-11-30`; versión en `pyproject.toml`, `__init__.py`, `package.json`
  (+ lock), `uv.lock`, `openapi.json` (+ `schema.d.ts`) y `.env.example`; fila de `INDEX.md` ampliada.
- CI del PR #36: falló el job `image` (Trivy: `zlib1g` CVE-2026-85091 y `libzstd1` CVE-2026-124851, HIGH con
  arreglo en Debian). Causa: la build del CI usa `cache-from: type=gha` y la capa con `apt-get upgrade` (sin cambios)
  venía de la caché. Arreglo en `feat/ejecuciones-resultados-e1` (commit `34c9805`): `ARG APT_REFRESH` en la etapa
  `runtime`, fecha del día en el CI y en `publicar_version.md`; verificado en local (paquetes `+deb12u1`, Trivy sin
  hallazgos). La rama E3 se rebasó encima (conflicto solo en el CHANGELOG: la entrada va en 2.6.0).
- Push de `feat/ejecuciones-resultados-e1` (fix de Trivy) y de `feat/ejecuciones-resultados-e3`; PR #37 (2.6.0,
  depende del #36). E4 en la rama `feat/ejecuciones-resultados-e4` (desde la de E3).
- IMPLEMENT E4 (D8: H1–H5 con contenido C-1): 15 páginas por idioma en `docs/help/{es,en}/` (generadas con un
  script del scratchpad a partir de las guías y revisadas contra los textos de la interfaz: «Try patterns», «Solo
  distintos del valor por defecto actual»), con anclas `<a id>` por tarjeta de «Lanzar ejecución» y por sección, y en
  el sitio (`zensical.toml`, «Ayuda de la aplicación» y «English»). Frontend `src/help/`: `pages.ts` (carga diferida
  por página e idioma con `import.meta.glob`), `helpMap.ts` (rutas, operaciones y tarjetas), `helpContext.ts`,
  `HelpProvider` (panel lateral, F1 y «?» fuera de campos, `zIndex` 400 sobre los modales), `HelpContent` (Markdown
  saneado en línea, enlaces `pagina.md#ancla` internos, `scroll-margin-top`), `HelpCenterPage` (`/help`: índice,
  buscador sin tildes, asistente), `GettingStarted` (inicio), `HelpButton`/`HelpLink`. `ResultSection help` en los
  visores; `useScreenHelp` en el detalle de la ejecución; `LaunchCard help` por tarjeta. Vite `server.fs.allow`,
  Dockerfile `COPY docs/help/` y `.dockerignore` con `!docs/help`.
- Tests: `help/helpMap.test.ts` (paridad es/en, menú, operaciones, tarjetas y enlaces internos), `help/help.test.tsx`
  (F1, «?», enlaces, centro, buscador, asistente, primeros pasos), H3 en `migrate.test.tsx`, H4 en `launch.test.tsx`.
- Revisión visual (imagen `e4`, usuario nuevo y admin; claro, oscuro, móvil): sin scroll horizontal ni errores.
  Corregido: el panel se abría **detrás** del modal de «Lanzar ejecución» (`zIndex`); el título y las anclas quedaban
  bajo la cabecera fija del panel (`scroll-margin-top`); fragmentos del buscador con espacios sueltos y «Glosario ›
  Glosario». Verificado: panel encima y con el foco al abrirlo desde una tarjeta.
- Validación E4: frontend format, lint, tipos, 321 tests y build; `zensical build --strict`; E2E 22 + 2 omitidos
  (bench) contra la imagen `e4`. Sin cambios de backend.
- AUDIT_CODE E4 (`AUDIT_CODE_E4.md`): A1 DOMPurify quitaba `id="target"` (anti-«clobbering») y el «?» de las
  tarjetas *Destino* no saltaba a su sección → anclas con prefijo `help-` y test; A2 texto del inicio desfasado.
  Veredicto APROBADO.
- VERSION 2.7.0: CHANGELOG `[2.7.0] - 2026-11-30`; versión en `pyproject.toml`, `__init__.py`, `package.json`
  (+ lock), `uv.lock`, `openapi.json` (+ `schema.d.ts`) y `.env.example`; fila de `INDEX.md` ampliada.
- CI del PR #38: falló `e2e` (`runs.spec.ts`: con la BD vacía del CI, «Primeros pasos» del inicio añade enlaces «Ir a
  Proyectos» y el selector `link 'Proyectos'` sin `exact` encontraba tres). En local no salía porque el admin ya tenía
  proyectos. Arreglo `7309015` (selector exacto), verificado en una instancia con volúmenes nuevos (8083); CI en verde.
- Publicación (a petición del usuario): PR #36, #37 y #38 fusionados en orden con merge commit; CI de `develop` en
  `cc3252b` en verde (los de los merges intermedios, cancelados por concurrencia); `main` por fast-forward a `develop`;
  tags anotados `v2.4.0` (`0d94646`), `v2.5.0` (`d3ea14e`), `v2.6.0` (`36d0be7`) y `v2.7.0` (`cc3252b`); releases
  de GitHub con las notas del CHANGELOG (v2.7.0 como *latest*).
- Despliegue en el servidor (`/opt/util_bbdd_web`): no realizado; sin acceso desde esta sesión (comandos entregados al
  usuario). Instancia local del puerto 8080 actualizada de 2.3.0 a 2.7.0 a petición: sin ejecuciones en curso, copia
  `ubw-backup-20261130T123649Z` (revisión 0017) también en `build/backups/`, `UBW_TAG=2.7.0` en `.env`,
  `APT_REFRESH=$(date +%F) docker compose up -d --build`; `/api/health` 2.7.0, Alembic 0017, 88 ejecuciones, sin
  errores en los registros, `/help` 200. Imágenes de la sesión (`e1`–`e4`, `apt-check`, `2.4.0`–`2.6.0`) y volúmenes
  `ubw-e2e_*` borrados a petición; quedan `util_bbdd_web:2.7.0` y `2.3.0` (vuelta atrás).

## Artefactos generados
| Artefacto | Ruta | Estado |
|---|---|---|
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-11-29-ejecuciones-resultados/PLAN.md` | emitido, aprobado |
| AUDIT_CODE E1 | `.ai/sessions/2026-11-29-ejecuciones-resultados/AUDIT_CODE_E1.md` | emitido |
| VERSION 2.4.0 | `CHANGELOG.md`, campos de versión, `INDEX.md` | completado (sin commit) |
| AUDIT_CODE E4 | `.ai/sessions/2026-11-29-ejecuciones-resultados/AUDIT_CODE_E4.md` | emitido |
| VERSION 2.7.0 | `CHANGELOG.md`, campos de versión, `INDEX.md` | completado |
| Publicación | PR #36–#38, tags `v2.4.0`–`v2.7.0`, releases de GitHub | completado |
| Despliegue local | instancia del puerto 8080 en 2.7.0, copia en `build/backups/` | completado |
| IMPLEMENT E4 | `docs/help/{es,en}/`, `frontend/src/help/`, `ResultSection`/`LaunchCard`, Dockerfile, `zensical.toml` | completado |
| AUDIT_CODE E3 | `.ai/sessions/2026-11-29-ejecuciones-resultados/AUDIT_CODE_E3.md` | emitido |
| VERSION 2.6.0 | `CHANGELOG.md`, campos de versión, `INDEX.md` | completado |
| IMPLEMENT E3 | `frontend/src/features/runs/{results,dump,migrate,compare,graphs}/…`, guías, ADR-016 | completado |
| AUDIT_CODE E2 | `.ai/sessions/2026-11-29-ejecuciones-resultados/AUDIT_CODE_E2.md` | emitido |
| VERSION 2.5.0 | `CHANGELOG.md`, campos de versión, `INDEX.md` | completado |
| IMPLEMENT E2 | `backend/app/{domain/runs/limits.py,domain/runs/limit_settings.py,api/v1/admin_run_limits.py,jobs/worker.py,…}`, `frontend/src/features/admin/RunLimitsPage.tsx`, `docker-compose.yml`, `docs/adr/ADR-017-…`, `frontend/src/features/runs/launch/…` | completado (sin commit) |
| IMPLEMENT E1 | `backend/app/api/v1/runs.py`, `frontend/src/features/runs/…`, `docs/…`, `.github/instructions/frontend.instructions.md`, `CHANGELOG.md` | completado (sin commit) |

## Directrices para Futuras IAs
- **[util_bbdd/grafos]**: `generate_all_tables_graphs_ext` genera tabla a tabla en serie (`analysis/base.py:835`);
  `render_workers` solo afecta a `prefetch`, así que subir `GRAPH_WORKERS` no acelera el grafo de todas las tablas.
- **[util_bbdd/migrate]**: `MigrationPlanner` (5.10.0) no admite sustituir tipos; los mapeos están en
  `migrate/_compat/type_map_<origen>_to_<destino>.py` y algunos traen `proposals` (alternativas) sin forma de elegirlas.
- **[web/artefactos]**: desde E1, `.json`/`.jsonl` de `bulk/`, `dump/`, `plan/`, `diff/` y `audit/` tienen vista
  previa (`JSON_PREVIEW_KINDS`, `api/v1/runs.py`); `carga.jsonl` es JSON Lines y `run.log` también es JSON por línea
  (`JsonFormatter`), así que el «resaltado de log» es el de JSON.
- **[frontend/resultados]**: qué artefactos salen de *Artefactos* se decide solo en
  `features/runs/results/promotedArtifacts.ts` (cada grupo con su clave `runs.artifactsBrowser.promoted.<grupo>`).
- **[frontend/i18n]**: la *Configuración* del detalle etiqueta cada parámetro con `runs.params.<operación>.<nombre>`
  (con el alias de la API: `schema`, no `schema_name`) y sus valores con `runs.options.<valor>`; sin clave muestra el
  nombre técnico. Una operación o un parámetro nuevos necesitan sus claves en es/en.
- **[backend/jobs]**: el límite de una ejecución sale de `limits.job_timeout` sobre los ajustes **efectivos**
  (`limit_settings.effective_limits`: admin > `UBW_JOB_TIMEOUT_OVERRIDES` > catálogo > general); nunca con `Settings` a secas
  y la inactividad de `limits.idle_timeout`; una operación nueva que avise objeto a objeto puede activar
  `OperationSpec.idle_timeout`, nunca una escritura que solo para entre pasos.
- **[docker/compose]**: una variable `UBW_*` nueva solo llega a los contenedores si se añade a `x-app.environment` de
  `docker-compose.yml`; un `dict` de `Settings` vacío (`""`) rompe el arranque: usar `${VAR:-{}}`.
- **[frontend/Mantine]**: un `Badge` en una celda de tabla se recorta aunque la celda sea `nowrap`: su etiqueta lleva
  `overflow: hidden` (ancho mínimo 0). Usar `NO_CLIP_BADGE` (`features/runs/results/badges.ts`) y comprobarlo en el
  navegador midiendo `.mantine-Badge-label` (`scrollWidth > clientWidth`): jsdom no calcula el layout.
- **[e2e/local]**: para revisar pantallas «con muchas tablas» los fixtures de la E2E no sirven (2-3 tablas); el
  generador de la sesión (SQLite de 150 tablas con FK + schema `grande` en el bench PostgreSQL) y un script de
  Playwright que crea el proyecto por la API (cabecera `X-CSRF-Token` con la cookie `ubw_csrf`) lo resuelven.
- **[ci/image]**: con caché de capas (`type=gha` o local) el `apt-get upgrade` de la etapa `runtime` no recoge parches
  nuevos; hay que pasar `APT_REFRESH=<fecha>` (el CI lo hace a diario) o Trivy falla en cuanto Debian publica uno.
- **[frontend/ayuda]**: el contenido de la ayuda está en `docs/help/{es,en}/*.md` (no en `frontend/`): la SPA lo
  importa con `import.meta.glob('../../../docs/help/*/*.md')`, Vite necesita `server.fs.allow` y la imagen
  `COPY docs/help/` más `!docs/help` en `.dockerignore`. Una ruta, operación o tarjeta nueva sin página y ancla en los
  dos idiomas hace fallar `help/helpMap.test.ts`.
- **[frontend/Mantine]**: un `Drawer` abierto desde un `Modal` queda detrás si no se le sube el `zIndex` (los dos usan
  200); y el contenido al que se salta con `scrollIntoView` queda bajo su cabecera fija sin `scroll-margin-top`.
- **[frontend/DOMPurify]**: `sanitizeMarkdownHtml` quita los `id` que coinciden con propiedades de `document` o de
  los formularios (`target`, `action`…): un ancla propia debe llevar prefijo (`help-` en la ayuda) y comprobarse en el
  HTML ya saneado, no en el Markdown.
- **[e2e/local]**: los specs borran sus proyectos al terminar; para revisar pantallas con datos hay que generar
  ejecuciones aparte. Si se deja el bench con tablas migradas, `migrate.spec.ts` falla en el modo seco: restaurar con
  `uv run python -m tests.integration.e2e_migrate_fixture teardown` y `setup`.
- **[e2e/local]**: con `UTIL_BBDD_BENCH_PASSWORD` en el entorno, `pytest` ejecuta los tests de integración del bench
  (también MariaDB); para la suite del CI, `-m "not integration"`.
- **[frontend/resultados]**: `ResultSection` plegada no monta su contenido; en tests hay que pulsar el botón con el
  título de la sección (p. ej. `getByRole('button', { name: 'HTML' })`) antes de buscar iframes o visores.

## Veredicto final
Veredicto: CLOSED — E1 → v2.4.0, E2 → v2.5.0, E3 → v2.6.0, E4 → v2.7.0, publicadas (PR #36–#38 fusionados, tags y
releases) e instalada la 2.7.0 en la instancia local.
Pendientes al cierre:
- Desplegar la 2.7.0 en el servidor (`docs/guides/publicar_version.md`, paso 8; sin migraciones ni variables
  obligatorias nuevas).
- E5 (tipos destino en la migración) y E6 (filtro y paralelo en los grafos), cuando util_bbdd resuelva G59, G60 y G61
  (registrados en `docs/plan/UTIL_BBDD_GAPS.md`).
- Verificar en E5: P2 (origen MySQL con los mapeos de MariaDB) y P3 (precisión fraccionaria en el IR).
- Deuda aceptada: `RunDetail` trae todos los artefactos (resumen por tipo y listado paginado; con ella, el índice de
  grafos paginado en el servidor); estimación previa del grafo (con G60).
- Borrar la copia `build/backups/ubw-backup-20261130T123649Z/` cuando se confirme la 2.7.0 local.
