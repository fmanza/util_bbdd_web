# PLAN + AUDIT_PLAN — Rendimiento de la carga bulk por motor

Sesión `2026-12-11-rendimiento-carga` · web 2.13.2 (`98bfda5`) · util_bbdd 7.1.0 (repo origen leído en solo lectura) ·
Fase: PLAN + AUDIT_PLAN (sin implementar). Petición en [00_REQUEST.md](00_REQUEST.md).

Sigue las reglas de [UTIL_BBDD_GAPS_PLAN.md](../../../docs/plan/UTIL_BBDD_GAPS_PLAN.md) §1: la web no parchea
util_bbdd; los huecos se arreglan allí (una ola, una release) y la web los adopta en su propio commit.

## 0. Petición (resumen)

Revisar la carga masiva y mejorar su rendimiento por motor; planificar las mejoras de la web y los huecos de util_bbdd,
midiendo lo necesario; incluir en la misma entrega el arreglo pendiente del test de cierre de sesión.

## 1. Mediciones (2026-12-11)

**Protocolo.** Script `build/logs/bulk_perf/bench_web_bulk.py` (fuera del repo; resultados en `results.jsonl` y
`run.log` de esa carpeta). Llama a `build_bulk_preview` y `run_bulk` reales con un CSV leído por `iter_frames` y
cronometra cada fase envolviendo `_prepare`, `_first`, `_scan`, `_count`, `_load`, `_sync_pk`, `_decodes` y
`read_frame`. Contenedores de `docker-compose.bench.yml` de util_bbdd (PostgreSQL 17, MySQL 8.4, MariaDB 11.4,
SQL Server 2022, Oracle 23 Free) y SQLite en fichero. Tabla de 10 columnas (PK + 9: enteros, decimal, 2 textos, fecha,
fecha y hora, flag, doble; 5 % de nulos en 2 columnas) **con 2 índices secundarios no únicos**; en Oracle las fechas
como texto (`NLS_DATE_FORMAT`). **200 000 filas**, una repetición, Windows 11 con 32 hilos y Docker local. SQL Server
con pymssql (el de la imagen) y con pyodbc + ODBC Driver 18 (`uv run --with pyodbc`). 104 mediciones, 0 errores.

### 1.1 Tiempo de la carga (`_load`, solo escritura) — filas/s

| Motor (driver) | INSERT | UPDATE | DELETE |
|---|---|---|---|
| PostgreSQL (psycopg 3) | 1,69 s · 118 000/s | 4,55 s · 44 000/s | 0,42 s · 476 000/s |
| MySQL (PyMySQL) | 4,10 s · 49 000/s | 6,88 s · 29 000/s | 2,42 s · 83 000/s |
| MariaDB (mariadb) | 3,04 s · 66 000/s | 5,55 s · 36 000/s | 2,31 s · 87 000/s |
| SQL Server (**pymssql**, imagen por defecto) | **35,27 s · 5 700/s** | **160,62 s · 1 250/s** | 2,42 s · 83 000/s |
| SQL Server (pyodbc + ODBC 18) | 4,79 s · 42 000/s | 7,69 s · 26 000/s | 1,41 s · 142 000/s |
| Oracle 23 Free (oracledb) | 7,35 s · 27 000/s | **23,05 s · 8 700/s** | **24,55 s · 8 100/s** |
| SQLite | 2,00 s · 100 000/s | 4,16 s · 48 000/s | 2,17 s · 92 000/s |

- SQL Server: pymssql frente a pyodbc, la carga completa (`run_bulk`) es **6,2× más lenta en INSERT** (36,4 s frente a
  5,9 s), **17,8× en UPDATE** (161,9 s frente a 9,1 s) y 1,3× en DELETE.
- Oracle: el UPDATE es 3–5,5× más lento que en los demás motores y el DELETE 10–58× (sin contar pymssql). El banco
  de util_bbdd (tabla sin índices secundarios) midió 1M filas en 16–18 s; aquí, con 2 índices, 200 000 filas tardan
  23–25 s. El DELETE va por `GenericDeleteStrategy` (`executemany` de un `DELETE … WHERE pk = :pk` por fila).

### 1.2 Peso de las fases de la web

| Fase | Medido | Lectura |
|---|---|---|
| Recuento de coincidencias por PK (`_scan`) en la **vista previa** | 83–97 % del tiempo de la vista previa (PostgreSQL 59 % por la primera conexión) | La vista previa es casi solo este recuento |
| `_scan` en la **carga INSERT** (solo informativo: ya lo hizo la vista previa) | PostgreSQL **40 %**, MariaDB 20 %, SQLite 17 %, MySQL 16 %, SQL Server pyodbc 16 %, Oracle 10 %, pymssql 2 % | Se puede quitar (B2) |
| `_scan` en la carga UPDATE / DELETE (necesario: `MatchesChangedError`) | UPDATE 10–21 %; DELETE 12–67 % (PostgreSQL 67 %, SQL Server pyodbc 44 %) | Más rápido solo desde util_bbdd (G73) |
| PK compuesta (`OR` de `AND`, lotes de 200) frente a simple (`IN` de 1000) | **7–11× más tiempo por clave** (PostgreSQL 45 µs frente a 6 µs; SQLite 24 frente a 2,2) | 1M claves compuestas ≈ 45 s por pasada en PostgreSQL (G73) |
| Excel de 100 000 filas (8,3 MB): una lectura | **4,95 s** (≈ 20 000 filas/s, openpyxl) | — |
| Excel en la vista previa / en la carga | 2 lecturas (10,25 de 10,92 s, **94 %**) / 3 lecturas (15,13 de 16,51 s, **92 %**) | Leerlo una vez (B1): −47 % y −61 % estimados |
| Pasada de decodificación del CSV | 0,10 s por 1M filas (143 MB); 2–3 por ejecución | Despreciable: sin cambio |
| Lectura por bloques del CSV | 1,07 s por 1M filas | No es cuello de botella |
| `pd.concat` con «Paralelo» marcado (1M filas) | DataFrame de **327 MB** para un CSV de 143 MB (2,3×); tiempo igual (± ruido) | Memoria sin beneficio cuando va en un hilo (B3) |
| `COUNT(*)` ×3 | ≤ 0,08 s con 200 000 filas | Sin cambio (D12-5) |
| `_prepare` (engine, reflexión, `BulkCrud.preview`) | 0,02–0,19 s (0,4–0,75 s en la primera conexión) | Sin cambio (`reflect_foreign_keys=False` no se puede medir aquí: tabla sin FK) |

### 1.3 Opciones de util_bbdd ya disponibles

| Opción | Medido (carga completa, 200 000 filas) | Conclusión |
|---|---|---|
| Paralelo no atómico (`ParallelOptions(mode="auto")`, 4 hilos) en INSERT | MySQL 1,35×, MariaDB 2,0×, SQL Server pyodbc 1,73×, pymssql 2,43×; PostgreSQL, Oracle y SQLite: el planificador deja 1 hilo | Merece un aviso en la vista previa (B4) |
| Paralelo en UPDATE con 200 000 filas | El planificador deja 1 hilo en todos los motores | Sin aviso por debajo de su umbral |
| `BatchOptions(prefetch_blocks=True)` | MariaDB −24 % / −11 %, pymssql −17 % / −8 %; MySQL +6 % / +16 %, SQL Server pyodbc +6 % / +7 % (INSERT / UPDATE) | **No concluyente** con una repetición: no se adopta sin medir más (B6) |

## 2. Mejoras en la web (sin util_bbdd nuevo)

| Id | Mejora | Dónde | Efecto medido | Contrato |
|---|---|---|---|---|
| **B1** | Excel leído **una vez por ejecución**: `_frames` del job guarda el `DataFrame` del `.xlsx` y cada pasada lo reutiliza (el CSV sigue por bloques) | `jobs/operations/bulk.py` `_frames` | Excel 100 000 filas: vista previa 10,9 → ~5,8 s; carga 16,5 → ~6,4 s | No |
| **B2** | La **carga INSERT no vuelve a contar** las coincidencias por PK (`matches` = `null` en `result.json`); UPDATE y DELETE siguen contando | `integrations/util_bbdd/bulk.py` `run_bulk` (l. 440) | −10 % a −40 % de la carga INSERT (−2 % con pymssql); con Excel, una lectura menos | `BulkResultOut.matches` ya es `int \| null` |
| **B3** | **Lectura por bloques cuando el plan es de un hilo**: solo se junta el fichero si hay plan paralelo de más de un hilo y se aceptó la carga no atómica; `memory_warning` solo en ese caso | `bulk.py` `_load` (l. 534) y `run_bulk` (`expected_rows` = filas de la vista previa); `jobs/operations/bulk.py` `run_preview` | Evita 2,3× el tamaño del CSV en memoria (1M filas: 327 MB) sin perder tiempo | No |
| **B4** | **Avisos de rendimiento** en la vista previa: `performance_hints: [{code, params}]` con `sqlserver_pymssql` (con las cifras de §1.1) y `parallel_available` (hilos que daría el modo automático si no se marcó «Paralelo»; no atómica) | `bulk.py` `build_bulk_preview` (`engine.dialect.driver`, `BulkCrud(engine, parallel=ParallelOptions(mode="auto")).parallel_plan`), `schemas_bulk.py`, OpenAPI, `schema.d.ts`, `BulkPreviewViewer.tsx`, i18n es/en | Informa de 6–18× (pymssql) y de 1,35–2,4× (paralelo) | Campo nuevo opcional (`[]` por defecto) |
| **B5** | **Documentación**: «Rendimiento por motor» en la guía de la carga (tabla §1.1, pymssql frente a pyodbc, paralelo, Excel, PK compuesta), ayuda es/en, conexiones y despliegue (`WITH_ODBC=true` para cargas en SQL Server) y enmienda de ADR-010 | `docs/guides/{carga,conexiones,deployment}.md`, `docs/help/{es,en}/carga.md`, `docs/adr/ADR-010-carga-bulk.md`, `CHANGELOG.md` | — | — |
| **B6** | *(Condicional)* `prefetch_blocks` por motor solo si 3 repeticiones alternas confirman ≥ 5 % (candidatos: MariaDB y pymssql) | `bulk.py` `_bulk_crud` | Pendiente de medir (§1.3) | No |
| **T1** | Test de cierre de sesión: `findByRole('menuitem', { name: 'Cerrar sesión', hidden: true })` (el menú de Mantine queda en `display: none` en jsdom) | `frontend/src/features/auth/auth.test.tsx` | Verificado: 16/16, Prettier y ESLint limpios | No |

**Descartado por la medición:** cachear la detección de codificación del CSV (0,1 s por 1M filas), quitar o estimar los
`COUNT(*)` (D12-5 los mantiene y cuestan ≤ 0,08 s con 200 000 filas) y `reflect_foreign_keys=False` (sin efecto
medible aquí).

## 3. Huecos de util_bbdd (G71–G76)

Se anotan en `docs/plan/UTIL_BBDD_GAPS.md` y como **Ola 13** (util_bbdd 7.2.0, MINOR: solo parámetros opcionales y
mejoras internas) en `UTIL_BBDD_GAPS_PLAN.md`. Se implementan en una sesión del repo util_bbdd; las marcadas «a medir»
solo se hacen si su banco (`scripts/bench_bulk.py`) da ≥ 15 % con 1M filas.

| # | Hueco | Impacto medido o documentado | Petición | Fase |
|---|---|---|---|---|
| G71 | `maintenance_scope` exige una `bulk_session` abierta y los `*_from_chunks` fallan dentro de una: la carga por bloques no puede desactivar índices | util_bbdd: −88 % Oracle, −25 % PostgreSQL, −22 % SQL Server (3,5M filas, 2 índices secundarios); aquí Oracle inserta a 27 000 filas/s con 2 índices; el banco de util_bbdd, sin índices secundarios, a ~95 000/s | `bulk_insert_from_chunks(..., disable_indexes="secondary")` (sin tocar constraints) con `index_results` del resultado | U-13.3 |
| G72 | La vista previa no dice si el UPDATE irá por tabla temporal o fila a fila (sin `TEMP` en PostgreSQL o `CREATE TEMPORARY TABLES` en MySQL/MariaDB solo hay un WARNING en el log) | util_bbdd: 2,35× (PostgreSQL) y 12,5× (MySQL/MariaDB) más lento | `BulkPreview.update_strategy` (`staging` \| `row_by_row` \| `executemany`) con el motivo, sin escribir en el destino | U-13.2 |
| G73 | `count_matches` hace un `IN` de 1000 claves (PK compuesta: `OR` de `AND` de 200) | 83–97 % de la vista previa; 12–67 % de la carga UPDATE/DELETE; PK compuesta 7–11× más por clave | Una consulta por bloque según el motor: `= ANY`/`unnest` (PostgreSQL), OPENJSON (SQL Server), `IN` de filas (MySQL/MariaDB) | U-13.1 |
| G74 | UPDATE y DELETE de Oracle por fila (`executemany`) | 200 000 filas: UPDATE 23 s y DELETE 24,5 s (8 000–8 700 filas/s) con 2 índices | Por conjunto (tabla temporal global + `MERGE`/`DELETE … IN (SELECT …)`), a medir con y sin índices | U-13.4 (a medir) |
| G75 | INSERT de PostgreSQL con `override_identity` sale de COPY a `executemany` (`TextClause`, `crud.py:655`) | Sin medir | COPY, que escribe las columnas identity como `OVERRIDING SYSTEM VALUE` (verificar en el banco) | U-13.5 (a medir) |
| G76 | UPDATE de SQL Server fila a fila (sin tabla temporal) | pyodbc: 26 000 filas/s (frente a 42 000/s del INSERT); pymssql: 1 250/s | `#tmp` + carga rápida + `UPDATE … FROM`, a medir | U-13.6 (a medir) |

Adopción en la web tras 7.2.0: **W-15.0** fijar 7.2.0 (commit propio) · **W-15.1** aviso de UPDATE fila a fila (G72,
código `update_row_by_row` en `performance_hints`) · **W-15.2** opción «Desactivar índices secundarios durante la carga»
(solo INSERT; G71): casilla del formulario, aviso por motor en la vista previa (bloqueo de la tabla; en Oracle el DDL
confirma antes y después y los índices quedan `UNUSABLE` si se mata el subproceso), `index_results` en el resultado y
enmienda de ADR-010 (regla 6: escritura en destino). G73–G76 no cambian la web: llegan al subir de versión.

## 4. Entregas y commits

**Entrega A — web 2.14.0** (esta sesión, tras aprobar). Rama `perf/carga-bulk` creada desde la rama actual con
`git switch -c` (se lleva el cambio pendiente de T1). Un commit por línea:

1. `test(frontend): menú de usuario con hidden en el test de cierre de sesión` — T1
2. `perf(backend): la carga bulk lee el Excel una vez por ejecución` — B1
3. `perf(backend): la carga INSERT no vuelve a contar las coincidencias por PK` — B2
4. `perf(backend): carga por bloques cuando el plan paralelo es de un hilo` — B3
5. `feat: avisos de rendimiento en la vista previa de la carga bulk` — B4 (backend → OpenAPI → `gen:api` → frontend)
6. `docs: rendimiento de la carga bulk por motor y huecos G71–G76` — B5 y §3 (GAPS, GAPS_PLAN con la Ola 13)
7. `release: v2.14.0 - rendimiento de la carga bulk` — CHANGELOG y versiones (`/version-closure`)

B6 solo entra si la medición repetida lo justifica (commit `perf(backend)` propio antes del 7).

**Entrega B — util_bbdd 7.2.0** (Ola 13; sesión propia en el repo util_bbdd): U-13.1 a U-13.6 en el orden de §3.

**Entrega C — web 2.15.0**: W-15.0 a W-15.2.

## 5. Tests

| Id | Test | Fichero |
|---|---|---|
| B1 | `read_frame` se llama **una vez** en la vista previa y en la carga de un `.xlsx`, y el `DataFrame` guardado no cambia tras la carga (columnas y valores) | `tests/unit/test_bulk_units.py` |
| B2 | INSERT: `count_matches` no se llama en la carga y `result["matches"] is None`; UPDATE/DELETE siguen contando y `MatchesChangedError` se mantiene | `tests/unit/test_bulk_chunks.py` (l. 133 pasa de `1` a `None`), `test_bulk_units.py` |
| B3 | Con «Paralelo» y `require_atomic`, o con plan de 1 hilo, se usa `bulk_*_from_chunks` sin `pd.concat`; con plan > 1 hilo y no atómica, `*_from_df`; `memory_warning` solo con plan > 1 hilo | `test_bulk_units.py`, `tests/api/test_bulk.py` |
| B4 | `performance_hints` vacío en SQLite; `sqlserver_pymssql` con un engine `mssql+pymssql` simulado; `parallel_available` con el plan simulado; vista previa antigua sin el campo → `[]`; el frontend muestra el aviso (por rol/texto) en es y en | `test_bulk_units.py`, `tests/api/test_bulk.py`, `bulkRun.test.tsx`, `i18n.test.ts` |
| Banco | `tests/integration/test_bench_bulk.py` sigue en verde en los 5 motores; INSERT con `matches` `None` en la carga | `tests/integration/` |
| Rendimiento | Repetir `bench_web_bulk.py` tras B1–B3 (y para B6, 3 repeticiones alternas) y anotar el antes/después en TRACEABILITY | `build/logs/bulk_perf/` |

Y los «Comandos de desarrollo» completos de SHARED (backend, contrato, frontend y `zensical build --strict`).

---

# AUDIT_PLAN

## Riesgos funcionales

- **B2**: `result.json` de un INSERT deja de traer las coincidencias en el momento de cargar. La UI no las usa en el
  INSERT (el texto `mismatch.insert` solo usa `committed` y `delta`) y el campo ya es nullable. Una PK duplicada que
  aparezca entre la vista previa y la carga la sigue detectando el motor (falla o se aparta con `isolate`).
- **B3**: con «Paralelo» marcado y un plan de un hilo, la carga pasa a ir por bloques, igual que sin paralelo (mismo
  resultado y la misma atomicidad). El plan se calcula con las filas de la vista previa (mismo fichero, SHA-256).
- **B4**: los avisos son informativos; no bloquean ni cambian lo que se carga.

## Riesgos técnicos

- **Validez de la medición**: una repetición, 200 000 filas, Docker local y Oracle 23 Free (2 CPU). Sirve para
  ordenar; las cifras de la documentación se dan como orientativas, con su protocolo. `prefetch_blocks` (B6) no se
  adopta sin repetir.
- **B1**: el `DataFrame` del Excel queda vivo entre pasadas; el pico de memoria no sube (antes cada pasada lo leía
  entero) y lo acota `upload_max_uncompressed_mb`. Ningún consumidor lo modifica (`_mapped` y `BulkCrud` trabajan sobre
  copias): lo comprueba el test.
- **B4**: el plan hipotético del modo automático consulta el privilegio `TEMP` en el UPDATE de PostgreSQL (lectura,
  una vez). Contrato: campo nuevo con valor por defecto; OpenAPI y `schema.d.ts` en el mismo commit (regla 7).
- **Entrega C (W-15.2)**: es DDL en el destino. PostgreSQL bloquea la tabla (`ACCESS EXCLUSIVE`) durante la carga y
  SQL Server con `Sch-M`. En Oracle el DDL confirma antes y después, y si el worker mata el subproceso los índices
  quedan `UNUSABLE`, así que hay que registrarlos antes de cargar para poder reconstruirlos. MySQL y MariaDB lo omiten
  en la carga atómica. Se decidirá con su propio AUDIT_PLAN.

## Seguridad

- Sin secretos nuevos: los avisos llevan el código, el nombre del driver y números.
- El script de medición escribe solo tablas `ubw_perf_*` en las bases `bench` de los contenedores locales y las borra
  al terminar.
- W-15.2 cumple la regla 6: owner con `data.write`, conexión no `read_only`, vista previa que lo muestra y
  confirmación explícita.

## Accesibilidad (WCAG 2.2 AA)

- Los avisos de B4 usan el mismo `Alert` con título que `parallelTitle` y `memory_warning`; textos en i18n; los tests
  consultan por rol y texto.

## Simplificaciones propuestas

- B1 en el job (cierre de `_frames`) en lugar de cambiar `iter_frames`: el CSV no cambia y la caché vive lo que dura
  la ejecución.
- B4 con un solo campo genérico (`performance_hints`) que reutilizan W-15.1 y W-15.2, en lugar de un booleano por aviso
  como `memory_warning`.

## Fuera de alcance

- Lector de Excel `calamine` (dependencia nueva): se decide con la medición tras B1 (D13-5).
- Cambiar la imagen por defecto a ODBC (D13-6).
- Commits periódicos (`commit_every_n_chunks`) como opción de la web: no aceleran la carga (benchmarks de util_bbdd);
  solo acotan el undo log de MySQL/MariaDB.
- `LOAD DATA LOCAL INFILE` (riesgo de lectura de ficheros), `bulk_copy` de pymssql (no aplica CHECK ni FK) y
  `APPEND_VALUES` de Oracle (ORA-12838 con varios lotes en una transacción).

## Veredicto: **GO_CONDICIONAL**

Condiciones: respuesta a D13-1 a D13-6. La Entrega A no depende de util_bbdd; B y C esperan a util_bbdd 7.2.0.

## 6. Decisiones para el usuario

| # | Decisión | Recomendación |
|---|---|---|
| D13-1 | Rama de la Entrega A | `perf/carga-bulk` desde la actual, llevándose T1 (la rama `test/logout-menu-hidden` queda sin usar) |
| D13-2 | Avisos en la vista previa (B4) en 2.14.0, con cambio de contrato | Sí (el aviso de pymssql es lo de más impacto para quien no lea la guía) |
| D13-3 | `prefetch_blocks` (B6) | Medir con 3 repeticiones alternas en IMPLEMENT; adoptarlo solo por motor y con ≥ 5 % |
| D13-4 | Índices secundarios: esperar a util_bbdd 7.2.0 (G71) o rodeo en la web (`*_from_df` por bloque dentro de `bulk_session` + `maintenance_scope`, con progreso y rechazos propios) | Esperar a G71: el rodeo duplicaría la lógica de bloques, progreso y rechazos de `*_from_chunks` |
| D13-5 | Excel con `calamine` (dependencia nueva) | No por ahora; medir después de B1 |
| D13-6 | Imagen por defecto con ODBC (`WITH_ODBC=true`) | No (EULA de msodbcsql18 y tamaño); documentarlo y avisar (B4/B5) |
