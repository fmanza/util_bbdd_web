# TRACEABILITY

## Session metadata
- id: 2026-12-15-plan-pendientes
- fechas: 2026-12-15 (inventario, PLAN + AUDIT_PLAN) y 2026-12-16 (B0)
- ramas: `perf/excel-recuentos` (PR #65) hasta B0; `fix/bulk-borradas-sin-recuento` (3.1.1)
- nota: la 3.1.0 la publicó otra sesión el 2026-12-15 (merge del PR #65 a las 22:24 UTC, tag y release a las
  22:35) mientras se escribía este PLAN; B0 verificó por tanto la 3.1.0 ya publicada y la corrección H-B0-1 sale
  como 3.1.1 (PATCH)
- skill: tech_debt (PLAN + AUDIT_PLAN) y verificación de la 3.1.0 (B0)

## Prompt issued
«Revisa los dos proyectos y las conversaciones buscando deuda o tareas no ejecutadas» → «Sí, ponla al día» →
«PLAN y AUDIT_PLAN de lo pendiente» → «Incluir D-P5 y dar por terminada D-P6» → «Aprobar y empezar B0».

## Decisiones
- D-P1–D-P4, D-P7–D-P9: aprobadas con la recomendación del PLAN.
- D-P5: incluida (bloque B6). D-P6: cerrada (el issue ORA-03106 no se publica).

## B0 — verificación de la 3.1.0 (2026-12-16)

| Paso | Resultado | Evidencia |
|---|---|---|
| Banco de integración (`tests/integration/test_bench_bulk.py`, 5 motores) | 20 passed en 30 s | `build/logs/b0_bench_bulk.txt` |
| Carga con `verify_counts=False` en los 5 motores (comprobación ad hoc, fuera del repositorio) | 5 passed: sin `COUNT(*)`, `target_rows_*` y `verified` a `null`, datos correctos en el destino. **Hallazgo H-B0-1** (abajo) | `build/logs/b0_verify_counts_off.txt` |
| Imagen 3.1.0 (`docker compose up -d --build`) | `/api/health`: `version 3.1.0`, `util_bbdd_version 8.0.0`, base de datos y worker ok | `build/logs/b0_compose_build.txt` |
| E2E (`UBW_E2E_SQLITE=1`, sin migración) | 23 passed, 1 skipped (la migración, que necesita `UBW_E2E_MIGRATE=1` y el bench de `docker/compose.e2e.yml`; la 3.1.0 no la toca) en 1,1 min | `build/logs/b0_e2e.txt` |
| Medición de la carga de 400 filas | De la vista previa y la carga del proyecto «Prueba» del 2026-12-15 22:41-22:43 (UTC), ya con la 3.1.0 y el recuento activado: vista previa **11,4 s** (antes 64 s) y carga **20,0 s** (antes 55 s). No se relanzó para no volver a escribir en el MariaDB del usuario | `runs` de `/data/config.db` (lectura) |

### H-B0-1: «Filas borradas» sin recuento cuenta las claves que no existían

Con «Comprobar el recuento del destino» desactivado, `applied_rows` (backend, `app/jobs/operations/bulk.py:237`) y
`appliedRows` (frontend, `features/runs/bulk/BulkResultView.tsx:19`) dan las enviadas menos las apartadas en cualquier
operación. En un borrado con claves inexistentes el número sale de más: fichero `{2, 98}` sobre una tabla con la
clave 2 → «Filas borradas: 2» con 1 fila borrada (los 5 motores). La alerta «Sin comprobar el recuento del destino» lo
dice («las filas son las que util_bbdd confirmó»), pero la etiqueta afirma «borradas». En la actualización el criterio
es el mismo con o sin recuento (ya incluía las claves inexistentes) y en la inserción coincide.

Corregido en la 3.1.1 («Sí, corrígelo», 2026-12-16): sin recuento, un borrado da `min(enviadas − apartadas,
matches)`. `matches` lo cuenta `run_bulk` por PK justo antes de borrar (sin `COUNT(*)`; `MatchesChangedError` si
cambió desde la vista previa). Mismo criterio en `applied_rows` (backend: mensaje del resultado) y `appliedRows`
(frontend: «Filas borradas»); textos es/en de «Sin comprobar el recuento del destino», `docs/guides/carga.md` y la
entrada 3.1.1 del CHANGELOG. Tests: 2 casos en `test_bulk_message_counts_applied_rows_not_committed`,
un borrado con una clave inexistente en `test_without_verify_counts_the_target_table_is_never_counted` (SQLite) y
«sin recuento, un borrado no cuenta las claves que no existían en el destino» en `bulkRun.test.tsx`.

### Validación tras corregir H-B0-1 (2026-12-16)

- Backend: `ruff format --check`, `ruff check`, `mypy` (143 ficheros) y `export_openapi.py --check` en verde
  (`build/logs/b0_fix_backend_checks.txt`); `pytest -m "not integration"`: 1028 passed, 2 skipped (necesitan `sh`)
  en 772 s (`build/logs/b0_fix_backend_pytest.txt`).
- Frontend: `format:check`, `lint`, `typecheck`, 353 tests (51 ficheros) y `build` en verde.
- Documentación: `zensical build --strict` sin incidencias (`build/logs/b0_fix_zensical.txt`).
- La imagen 3.1.0 en marcha se construyó antes de la corrección: hay que reconstruirla tras el merge.
- Banco parado al terminar (lo levantó esta sesión).

## Publicación de la 3.1.1 (2026-12-16)

- PR #66 (`fix/bulk-borradas-sin-recuento`) con el CI en verde (backend, frontend, docs, audit, e2e, image); merge,
  `main` = `develop` = `v3.1.1` en `9dfe101`, release de GitHub.
- Instancia local: `UBW_TAG=3.1.1` en `.env` y `docker compose up -d --build`; `/api/health` responde 3.1.1.

## B1 — web 3.1.2 con util_bbdd 8.0.1 (2026-12-16)

- Rama `chore/util-bbdd-8.0.1`. Pin y URL del wheel en `backend/pyproject.toml`; `uv lock`: solo cambia util-bbdd
  (8.0.0 → 8.0.1); el hash del lock coincide con el `.sha256` de la release `v8.0.1`.
- H2 del PLAN no se cumplió tal cual: con 8.0.1 los tests pasaban sin tocarlos, porque el corpus no combinaba
  `oracle_client_path` con el modo. Al añadirlo, la cadena `0018` → `0019` (`effective_client_mode`, función pura
  ya existente) coincide con 8.0.1 en parámetros y notas; solo difiere el **orden** de `renamed` (8.0.1 traduce la
  ruta del cliente antes que el TLS), que la 0018 solo cuenta por nombre en la auditoría: se compara sin orden.
  Test nuevo: el corpus tiene más de 100 Oracle que la 0019 corrige.
- Diferencia deliberada que el corpus no ejercita (los parámetros de 7.x no traen `oracle_client_mode`): con ruta y
  `oracle_client_mode='thin'` explícito, la 0019 pasa a `thick` y 8.0.1 lo respeta (documentado en la 0019).
- G7 cerrado en `UTIL_BBDD_GAPS.md` y en `util_bbdd/.ai/CURRENT_STATE.md` (decisión de ADR-003, revisado en 6.0.0).
- Validación: ruff (formato y lint), mypy (143 ficheros) y contrato en verde; `pytest -m "not integration"`: 1027
  passed y 2 fallos esperados (`test_health_ok` y `test_noop_succeeds_with_artifacts_manifest_and_log` fijaban
  `8.0.0`), corregidos y repasados (3 passed) (`build/logs/b1_backend_pytest.txt`). Frontend sin cambios de código.
