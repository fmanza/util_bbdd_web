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

## B6 — util_bbdd: `query_timeout` y `lock_timeout` en MySQL y MariaDB (2026-12-16, sin publicar)

Rama `feat/b6-timeouts-mysql-mariadb` de util_bbdd (desde `develop`, sin commit). Verificaciones del banco (MySQL 8.4,
MariaDB 11.4) en `util_bbdd/build/logs/b6_bench_verify.txt`; resuelven los PENDIENTE DE VERIFICAR del PLAN:

- `SET NAMES utf8mb4, SESSION …` en un solo `SET`: lo aceptan los dos (Connector/Python sync y PyMySQL).
- **Corrección al PLAN**: MySQL `max_execution_time` **sí** corta `SELECT … FOR UPDATE`; no corta `INSERT … SELECT`
  ni el resto de escrituras. MariaDB `max_statement_time` corta todo, también un `UPDATE` que espera un bloqueo.
- **Corrección al PLAN**: `SLEEP` (y `BENCHMARK`) cortados por el plazo **no dan error** (devuelven 1 o 0); las
  pruebas usan un producto cartesiano de `information_schema.COLLATIONS`. Errores: 3024 (MySQL), 1969 (MariaDB), 1205
  (bloqueo de filas y de metadatos, los dos motores).
- U-B6.2, **decisión distinta del PLAN**: ni `SET STATEMENT … FOR` ni *hint*. El prólogo de solo lectura guarda el
  plazo de la sesión y fija el suyo (`SET @util_bbdd_saved_timeout = @@SESSION.<var>, SESSION <var> = N`) y el epílogo
  lo restaura con `COALESCE`. No toca el SQL del usuario ya validado, un solo camino para los dos motores y para sync y
  async; verificado que el `SET` vale dentro de `START TRANSACTION READ ONLY` y que la sesión vuelve al valor previo.
- PostgreSQL ya lanzaba `QueryTimeoutError` (test de integración existente, 2 passed). Con B6, también sale
  `QueryTimeoutError` cuando corta el `query_timeout` de la conexión (no solo el `timeout` de la llamada).
- MariaDB async: el `SET NAMES utf8mb4` por defecto nunca va a aiomysql, tampoco como prefijo (`mariadb_aiomysql_init_command`).
- Readiness: código nuevo `mysql_session_lock_timeout_info` cuando `lock_timeout` viene de la conexión.

Pruebas: 26 unitarias nuevas (`tests/unit/connection/test_mysql_mariadb_timeouts.py`); integración nueva
(`tests/integration/test_mysql_mariadb_timeouts.py`, 10) más PostgreSQL y e2e de MySQL/MariaDB: 26 passed contra el
banco (`util_bbdd/build/logs/b6_integration.txt`). Pendiente: B5 (8.1.0 y web 3.2.0).

## B2 — util_bbdd: spike de Oracle (2026-12-16)

B6 fusionado en `develop` de util_bbdd (PR #36). Spike en `util_bbdd/build/logs/ola15/` (git-ignored):
`spike_oracle_b2.py`, resultados `b2_oracle23.json` y `b2_oracle11_count.json`. Tabla propia de 10 columnas, 200 000
filas, 2 índices, mediana de 5 repeticiones intercaladas; verificación del UPDATE con `SUM(id * a)` (detecta filas
desalineadas entre colecciones). Oracle 11 (XE 11.2.0.2) en modo thick con Instant Client 19, usuario `system` (el
contenedor no tiene `bench`) y tabla propia borrada al terminar.

| Oracle 23 | Vía actual | V1 colección | V2 colecciones + MERGE | V3 tabla temporal global | V4 `OR` |
|---|---|---|---|---|---|
| UPDATE | 8,25 s | — | 8,97 s (+9 %) | 9,00 s (+9 %) | — |
| DELETE | 13,21 s | 13,04 s (−1 %) | — | 12,32 s (−7 %) | — |
| Recuento PK simple | 3,72 s | **0,10 s (−97 %)** | — | — | 5,42 s (+46 %) |

Oracle 11, recuento: 4,60 s → 0,28 s con colección (−94 %); `OR` +36 %. Crear la tabla temporal global: 0,01 s.

- Puerta del 30 %: **solo el recuento** la pasa (y no empeora en 11). G74 se cierra «medido, sin cambio».
- PENDIENTE DE VERIFICAR resueltos: `ODCINUMBERLIST` conserva `NUMBER(38)` exacto en 23 (thin) y 11 (thick); el
  *binding* de colecciones funciona en 11 en modo thick (en thin no hay conexión posible a 11).
- La línea base de 77 s/M de la ola 13 no se reprodujo: la vía actual mide 18,6 s/M en el banco.
- Implementado en la rama `feat/b2-oracle-count` de util_bbdd: `_count_oracle` en `bulk/_execution/match_count.py`
  (PK simple, numérica entera/decimal o texto no Unicode ≤ 4000 bytes; el resto, vía de 7.1.0). 15 tests unitarios
  nuevos; integración de recuento y vista previa: 6 passed en Oracle 23 y 6 en Oracle 11 (pytest con thick iniciado
  antes), y comprobación de que la colección se usa de verdad (`check_fast_path.py`, 50 000 claves en 3 bloques).

## B3 — util_bbdd: UPDATE paralelo de SQL Server con OPENJSON (2026-12-16)

B2 fusionado en `develop` de util_bbdd (PR #37). Medida con `scripts/bench_parallel.py` (calentamiento, 5 tandas
alternas, criterio del planificador), banco SQL Server 2022 en `51433` (el PLAN decía `51833`), solo este A/B en marcha.
Resultados en `util_bbdd/build/logs/ola15/b3_mssql_pyodbc.md` y `b3_mssql_pymssql.log`.

| Driver | Filas | 1 hilo | 2 hilos | 4 hilos |
|---|---|---|---|---|
| pyodbc | 200K | 3,37 s | 2,42 s (1,39×) | 1,94 s (1,74×, gana) |
| pyodbc | 1M | 16,49 s | 11,85 s (1,39×) | 9,85 s (1,67×, gana) |
| pymssql | 200K | 3,74 s | 2,24 s (1,67×, gana) | 1,58 s (2,37×, gana) |

- El paralelo **gana**: regla `("memory", "mssql", "update")` de `ParallelRule(4, 1_000_000, …)` a
  `ParallelRule(4, 200_000, …)` con la cifra de OPENJSON (rama `perf/b3-mssql-parallel-update`). MINOR, en la 8.1.0.
- pymssql con 1M se interrumpió a propósito (preparar cada tanda con pymssql lleva ~6 min; el PLAN pedía 200K).
- Documentado en `docs/guides/benchmarks.md`, `docs/api/bulk_parallel.md`, CHANGELOG y `CURRENT_STATE.md` (O13-2).

## B4 — util_bbdd: banco completo (2026-12-16)

B3 fusionado en `develop` de util_bbdd (PR #38). Rama `feat/b4-oracle-tls-ca`. Logs en `util_bbdd/build/logs/ola15/b4_*`.

| Punto | Resultado |
|---|---|
| MariaDB con CA propia | `test_mariadb_tls_own_ca.py` 9 passed (`docker-compose.bench-tls.yml`, recreado sin `-V`: conserva los datos) |
| HSQLDB | 156 passed, 0 saltados (`test_hsqldb_server.py` 5): el equipo ya tiene JDK 25, sin contenedor con Java (D-P3 no hizo falta); jar de octubre comprobado con su `.sha1` |
| Oracle TCPS | Conecta. La imagen *slim* no trae `orapki` y el listener no abre un wallet PEM (TNS-00566 en 4 variantes): con permiso del usuario, jars de `orapki` de Maven Central (`oraclepki` 23.26.4.0.0, `osdt_core`/`osdt_cert` 21.24.0.0, SHA-1 comprobados) y wallet auto-login creado en el equipo (`scripts/bench_oracle_wallet.py`) |
| `tls_ca` de Oracle | En 8.1.0 (cierra D14-8): `ssl_context` en modo thin, error en thick; `test_oracle_tls_own_ca.py` 9 passed |

- python-oracledb compara el host con el CN y los SAN de tipo DNS, no con los de IP (DPY-6006 con `127.0.0.1`): el
  certificado de Oracle del banco lleva `CN=localhost` y `DNS:localhost`; `verify-full` hay que usarlo con nombre.
- La integración de Oracle por TCP en el contenedor recreado: 84 passed; los 33 fallos y errores son de migración y
  volcado hacia PostgreSQL, MySQL y SQL Server, parados (conexión rechazada).
- Para la web (B5): `tls_ca` aparece solo en el grupo `tls` del formulario de Oracle (spec); la ruta del fichero es un
  `kind: path` como en MySQL, MariaDB y PostgreSQL.

