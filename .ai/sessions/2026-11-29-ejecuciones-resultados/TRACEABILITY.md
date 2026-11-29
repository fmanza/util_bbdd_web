# TRACEABILITY

## Session metadata
- id: 2026-11-29-ejecuciones-resultados
- fecha: 2026-11-29
- rama: develop (sin commit)
- skill: new_feature (varias) + incidencias + huecos de util_bbdd
- fase: PLAN + AUDIT_PLAN (GO_CONDICIONAL; D1–D9 aprobadas y E6 añadida el 2026-11-29) + IMPLEMENT E1 + AUDIT_CODE E1 + VERSION 2.4.0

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

## Artefactos generados
| Artefacto | Ruta | Estado |
|---|---|---|
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-11-29-ejecuciones-resultados/PLAN.md` | emitido, aprobado |
| AUDIT_CODE E1 | `.ai/sessions/2026-11-29-ejecuciones-resultados/AUDIT_CODE_E1.md` | emitido |
| VERSION 2.4.0 | `CHANGELOG.md`, campos de versión, `INDEX.md` | completado (sin commit) |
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
- **[e2e/local]**: los specs borran sus proyectos al terminar; para revisar pantallas con datos hay que generar
  ejecuciones aparte. Si se deja el bench con tablas migradas, `migrate.spec.ts` falla en el modo seco: restaurar con
  `uv run python -m tests.integration.e2e_migrate_fixture teardown` y `setup`.
- **[e2e/local]**: con `UTIL_BBDD_BENCH_PASSWORD` en el entorno, `pytest` ejecuta los tests de integración del bench
  (también MariaDB); para la suite del CI, `-m "not integration"`.
- **[frontend/resultados]**: `ResultSection` plegada no monta su contenido; en tests hay que pulsar el botón con el
  título de la sección (p. ej. `getByRole('button', { name: 'HTML' })`) antes de buscar iframes o visores.

## Veredicto final
Veredicto: CLOSED (E1 → v2.4.0, sin commit); la sesión sigue abierta para E2–E4
Pendientes al cierre:
- Commit, tag y despliegue de 2.4.0 (`docs/guides/publicar_version.md`, pasos 5-8).
- E2–E4; E5 y E6 tras util_bbdd (G59–G61 a registrar en `UTIL_BBDD_GAPS.md` en E2); verificar P1, P2, P3 y P5.
