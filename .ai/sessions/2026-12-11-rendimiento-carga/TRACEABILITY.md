# TRACEABILITY

## Session metadata
- id: 2026-12-11-rendimiento-carga
- fecha: 2026-12-11
- rama: `perf/carga-bulk` (desde `98bfda5`, web 2.13.2; D13-1)
- skill: new_feature (rendimiento de la carga bulk) + huecos de util_bbdd + audit_code + version_closure
- fase: análisis → mediciones → PLAN + AUDIT_PLAN (GO_CONDICIONAL) → aprobado con las decisiones recomendadas →
  IMPLEMENT → AUDIT_CODE → VERSION (2.14.0)

## Prompt issued
«Revisar la carga de datos masiva y buscar mejorar el rendimiento por motor, solo información» → «Sí, planifícalas» →
«Si necesitas medir tiempo hazlo» → «Tenemos pendiente de subir un test de cierre de sesión, incluirlo en esta subida»
→ «Sí, con las recomendadas» (D13-1 a D13-6) → «vale, sigue».

## Context supplied
- `CLAUDE.md`, `.github/SHARED_INSTRUCTIONS.md`, `.github/prompts/new_feature.prompt.md`, `.claude/commands/new-feature.md`
- `docs/plan/UTIL_BBDD_GAPS.md`, `docs/plan/UTIL_BBDD_GAPS_PLAN.md`, `docs/adr/ADR-010-carga-bulk.md`,
  `docs/guides/{carga,conexiones,deployment}.md`, `docs/help/{es,en}/carga.md`
- `backend/app/integrations/util_bbdd/bulk.py`, `backend/app/jobs/operations/bulk.py`,
  `backend/app/domain/uploads/files.py`, `backend/app/api/v1/schemas_bulk.py`, `backend/app/integrations/util_bbdd/progress.py`,
  `frontend/src/features/runs/bulk/{BulkPreviewViewer,BulkResultView}.tsx`, tests de bulk (`tests/{api,unit,integration}`)
- util_bbdd 7.1.0 (solo lectura): `bulk/{crud,options,preview}.py`, `bulk/_execution/{insert_strategies,delete_strategies,
  staging_update,parallel_planner,_driver_quirks}.py`, `bulk/_support/{batch_sizes,prefetch}.py`,
  `factory/{sqlalchemy_engine_factory,_pool_policy}.py`, `docs/guides/benchmarks.md`,
  `.ai/sessions/2026-10-18b-index-modes-bulk-dump/03_G0_MEDICION.md`

## AI output summary
- Informe (solo información) y mediciones por fases (`build/logs/bulk_perf/bench_web_bulk.py`, 200 000 filas, 5
  motores del bench + SQLite, 104 mediciones sin errores): pymssql 6,2× (INSERT) y 17,8× (UPDATE) más lento que
  pyodbc; recuento por PK 83–97 % de la vista previa y 10–40 % de la carga INSERT; PK compuesta 7–11× por clave;
  Excel leído 2 y 3 veces (92–94 %); `pd.concat` con plan de un hilo: 2,3× el CSV en memoria.
- PLAN + AUDIT_PLAN en [PLAN.md](PLAN.md) (GO_CONDICIONAL); el usuario aprobó las decisiones recomendadas.
- IMPLEMENT (rama `perf/carga-bulk`, un commit por punto):

| Punto | Commit | Cambio |
|---|---|---|
| T1 | `5f8ea15` | `test(frontend)`: `hidden: true` en el `menuitem` «Cerrar sesión» |
| B1 | `e8913ad` | `_frames` del job lee el `.xlsx` una vez por ejecución |
| B2 | `5d8fe11` | `run_bulk` no llama a `_scan` en un insert (`matches` = `null`) |
| B3 | `5e47f07` | `_whole`: solo se junta el fichero con un plan de más de un hilo para `expected_rows`; `memory_warning` igual |
| B4 | `721e4f3` | `performance_hints` (`sqlserver_pymssql`, `parallel_available`): integración, esquema, OpenAPI, cliente, UI, i18n |
| B4 (AUDIT_CODE) | `504f8d9` | Un fallo del plan del aviso (consulta de `TEMP`) no hace fallar la vista previa |
| B6 | `3dd45b6` | `prefetch_blocks` solo en el INSERT con pymssql (`_prefetch`) |
| B5 | `c9fdf55` | Guía «Rendimiento por motor», conexiones, despliegue, ayuda es/en, ADR-010, G71–G76 y Grupo 13 |
| VERSION | (release) | CHANGELOG 2.14.0, versiones, `INDEX.md` y esta sesión |

- B6 (D13-3), 3 repeticiones con el orden alternado (`build/logs/bulk_perf/prefetch.jsonl`, 48 mediciones), mediana de
  `_load`: INSERT con pymssql −8,4 % (el único ≥ 5 %; las dos parejas limpias −8 y −10 %, como el −10,6 % de
  util_bbdd); UPDATE con pymssql +1,3 % (atípicos de 107 y 329 s); MariaDB +7,4 / +3,0 %; MySQL +4,2 / −4,0 %;
  pyodbc +0,6 / +2,0 % (INSERT / UPDATE). Se adopta solo en el INSERT con pymssql.
- Medición «después» (`build/logs/bulk_perf/after.jsonl`, `bench_after.py`, el `_frames` del job y `expected_rows`
  como `run_apply`): Excel de 100 000 filas, vista previa 10,92 → 5,31 s (−51 %) y carga 16,51 → 5,82 s (−65 %); la
  carga INSERT ya no tiene fase `_scan` (0,8–1,2 s menos por 200 000 filas; 0,45 s en SQLite); los avisos no añaden
  tiempo medible a la vista previa (tiempo sin fase ≤ 0,03 s) y salen como se esperaba en los motores reales
  (`sqlserver_pymssql` en INSERT/UPDATE con pymssql, `parallel_available(4)` en el INSERT de MySQL, MariaDB y SQL
  Server). La escritura (`_load`, código de util_bbdd sin cambios) salió más lenta que por la mañana en MySQL,
  PostgreSQL (UPDATE) y Oracle: deriva del entorno, comprobada con el A/B de abajo.
- A/B 2.13.2 frente a 2.14.0 en la misma franja (`build/logs/bulk_perf/ab.jsonl`, `ab_run.py` con un worktree de
  `98bfda5`, 2 pasadas con el orden alternado, 24 mediciones sin errores; vista previa + carga de 200 000 filas): el
  INSERT pierde la fase `_scan` en los tres motores (MySQL 0,85 s, PostgreSQL 1,15 s, Oracle 0,80 s) y el UPDATE la
  conserva (0,94–3,9 s, igual que antes). Media de la carga: PostgreSQL INSERT 3,37 → 1,90 s (−43 %), UPDATE
  8,07 → 7,04 s; Oracle INSERT 11,65 → 10,17 s, UPDATE 50,0 → 48,5 s; MySQL INSERT 6,42 → 6,75 s y UPDATE 10,98 →
  11,56 s. La escritura (`_load`, util_bbdd sin cambios) varía ±15 % entre pasadas de la misma versión (MySQL INSERT
  5,33–7,27 s, Oracle UPDATE 35,9–53,0 s) y se solapa entre versiones: no hay regresión atribuible al código.
- AUDIT_CODE: un hallazgo corregido (`504f8d9`); sin cambios de seguridad (los avisos llevan código, driver y
  números); contrato con valor por defecto (las vistas previas anteriores se leen igual; la 2.13.2 ignora el campo).
- Validación: backend `ruff format --check`, `ruff check`, `mypy` (143 ficheros), contrato OpenAPI y `pytest` (1072
  passed, 12 skipped; `build/logs/backend_checks.txt`); integración bulk en los 5 motores del bench (10 passed, con
  B6); frontend formato, lint, tipos, Vitest (50 ficheros, 338 tests) y build (`build/logs/frontend_checks.txt`);
  `zensical build --strict` sin incidencias; `uv lock --check`.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| REQUEST | `.ai/sessions/2026-12-11-rendimiento-carga/00_REQUEST.md` | emitido |
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-11-rendimiento-carga/PLAN.md` | aprobado (decisiones recomendadas) |
| Mediciones | `build/logs/bulk_perf/{results,prefetch,after,ab}.jsonl` y sus scripts (git-ignored) | completado |
| Código, tests, contrato y docs | commits `5f8ea15`..`c9fdf55` y la release en `perf/carga-bulk` | completado |

## Directrices para Futuras IAs
- **[bulk/medición]**: `build/logs/bulk_perf/bench_web_bulk.py` mide por fases la vista previa y la carga reales
  envolviendo las funciones de `integrations/util_bbdd/bulk.py` (las busca como globales del módulo en cada llamada);
  se ejecuta desde `backend/` con `uv run --frozen --with pyodbc python <script> --out … --tmp …`.
- **[bulk/medición]**: los tiempos de escritura del bench derivan a lo largo de un día (otros contenedores, estado de
  InnoDB/Oracle): para comparar versiones, A/B alternado en la misma franja (`ab_run.py` con un worktree de la versión
  anterior y `uv run --project <backend actual>`), no contra una medición de horas antes.
- **[bulk/medición]**: `zensical build` con `--only-group docs` resincroniza `backend/.venv`: no lo lances mientras
  un script de medición o `pytest` usan ese entorno.
- **[bulk/medición]**: los contenedores bench de util_bbdd se levantan desde el repo util_bbdd con
  `docker compose -f docker-compose.bench.yml up -d --wait`; las conexiones están en
  `tests/integration/test_bench_engines.py` (`BENCH`, `UTIL_BBDD_BENCH_PASSWORD`).
- **[bulk/Oracle]**: las fechas de un CSV llegan como texto y Oracle las interpreta con `NLS_DATE_FORMAT` de la sesión
  (en el contenedor `DD-MON-RR`): para medir, columnas de fecha como `VARCHAR2`.
- **[bulk/SQL Server]**: la imagen por defecto usa pymssql; con 200 000 filas la carga es 6,2× (INSERT) y 17,8×
  (UPDATE) más lenta que con pyodbc + ODBC Driver 18 (`WITH_ODBC=true`, `sql_server_driver=pyodbc`). El recuento de
  coincidencias con pymssql también es lento (6–11 s por 200 000 claves frente a ~1 s con pyodbc).
- **[bulk/carga]**: la carga solo junta el fichero en memoria con un plan paralelo de más de un hilo para las filas de
  la vista previa (`run_bulk(expected_rows=…)`, `_whole`); sin `expected_rows` conserva el comportamiento anterior.
- **[bulk/carga]**: `performance_hints` es la lista genérica de avisos de la vista previa (`{code, params}`); la
  interfaz ignora códigos que no conoce. W-15.1 añadirá `update_row_by_row` (G72).
- **[bulk/carga]**: `prefetch_blocks` se activa solo donde se midió ≥ 5 % (`_prefetch`: INSERT con pymssql); medir
  con repeticiones alternas antes de ampliarlo: una sola pasada dio −24 % en MariaDB que con 3 se quedó en +7 %.

## Veredicto final
Veredicto: GO
Pendientes al cierre:
- Push, PR y merge de `perf/carga-bulk` (sin hacer: necesitan petición del usuario).
- Ola 13 en util_bbdd (G71–G76, util_bbdd 7.2.0) y W-15 en la web: sesiones propias.
- Contenedores bench en marcha (se paran con `docker compose -f docker-compose.bench.yml down -v` en el repo util_bbdd).
