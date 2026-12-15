# PLAN + AUDIT_PLAN: pendientes de util_bbdd_web y util_bbdd tras 3.1.0 / 8.0.1

- Fecha: 2026-12-15
- Estado: **PLAN + AUDIT_PLAN; pendiente de aprobación** (decisiones D-P1 a D-P7, §4; D-P5 incluida y D-P6 cerrada
  por el usuario el 2026-12-15; nuevas D-P8 y D-P9 del bloque B6). No se ha tocado código.
- Alcance: los pendientes del inventario de `00_REQUEST.md`. Fuera: las mejoras opcionales del ROADMAP (§3.8).

## 0. Hechos verificados que condicionan el plan

| # | Hecho | Fuente |
|---|---|---|
| H1 | La 3.1.0 no añade migraciones de Alembic (la última es `0019_oracle_client_mode_efectivo.py`, de la 3.0.1) | `git diff --name-only develop..HEAD` |
| H2 | `test_frozen_migration_equals_migrate_conn_params` compara la copia congelada de la `0018` con `migrate_conn_params` de la util_bbdd instalada; con 8.0.1 un Oracle con `oracle_client_path` y sin modo da `thick` y nota `ORACLE_CLIENT_MODE_EFFECTIVE`, que la `0018` no produce (lo corrige la `0019`) | `backend/tests/unit/test_conn_params_migration.py:119`, CHANGELOG 8.0.1 |
| H3 | La web solo usa `is_removed`/`renamed_to` de `migrate_params` (`catalog.legacy_param`): las notas de la migración no llegan al usuario | `backend/app/integrations/util_bbdd/catalog.py:210` |
| H4 | G74: el spike de 7.2.0 midió `JSON_TABLE` (UPDATE 18,2 s, DELETE 17,4 s) y tabla temporal **privada** (17,0 s) frente a la vía actual (11,1 s y 15,6 s) con 200 000 filas y 2 índices. **No** se midió una tabla temporal **global** ni el *binding* de colecciones (`TABLE(:arr)`) | `util_bbdd/.ai/sessions/2026-12-11-ola13-carga-bulk/TRACEABILITY.md:45-47` |
| H5 | `count_matches` en Oracle sigue en la vía de 7.1.0 (`IN` de 1000 claves); el `IN` de filas es 46 veces más lento que el `OR` de `AND` en Oracle 23 | `util_bbdd/src/util_bbdd/bulk/_execution/match_count.py:13-14,38` |
| H6 | G7 ya es una decisión documentada: `comparar` usa `Inspector` a propósito (tipos genéricos de SQLAlchemy para comparar motores distintos); revisado en 6.0.0 | `util_bbdd/docs/adr/ADR-003-metadata-centralizada.md:58` |
| H7 | El banco ya trae los ficheros para los fallos de entorno: `docker-compose.bench-tls.yml` (MariaDB con CA propia) y `docker-compose.bench-hsqldb.yml` (servidor HSQLDB; el cliente necesita Java y el jar) | `util_bbdd/tests/integration/test_mariadb_tls_own_ca.py:3-8`, `docker-compose.bench-hsqldb.yml:1-18` |
| H9 | Todas las vías de MySQL y MariaDB (directa, `QueuePool` sobre `pymysql.connect`, aiomysql y el pool nativo de MariaDB) salen de `to_driver_kwargs()` de `MySQLConnectionConfig`/`MariaDBConnectionConfig`; PyMySQL, aiomysql y MariaDB Connector/Python aceptan `init_command`. MariaDB ya envía uno propio (`SET NAMES utf8mb4`), lo vuelve a ejecutar en cada entrega del pool (el *reset* de sesión lo deshace) y exige que sea **una sola sentencia** | `util_bbdd/src/util_bbdd/connection/config.py:139,182,252-265,359`, `connection/mysql/pool_connection_mysql.py:64-68`, `connection/_aiomysql.py:37`, `connection/mariadb/pool_connection_mariadb.py:116-189` |
| H10 | PostgreSQL ya tiene `query_timeout` y `lock_timeout`, Oracle y SQL Server `query_timeout`, SQLite `lock_timeout`; MySQL y MariaDB, ninguno | `connection/config.py:438-495,562-644,691-755,807`; `data/connection_spec.json` |
| H11 | `execute_custom_result(timeout=…)` solo corta la consulta **en el servidor** en PostgreSQL (`SET LOCAL statement_timeout`, D8-4). El explorador de la web mata su subproceso a los `timeout + 5` s: en MySQL y MariaDB la consulta sigue ejecutándose en el servidor | `util_bbdd/src/util_bbdd/executors/_read_only.py:71-78`; `backend/app/integrations/util_bbdd/sql.py:9,163-168,229-233` |
| H8 | D14-4 descartó `query_timeout`/`lock_timeout` en MySQL/MariaDB porque PyMySQL y Connector/Python no tienen opción de cliente e `init_command` es `blocked` en la web | `util_bbdd/.ai/sessions/2026-12-12-ola14-parametros-readiness/PLAN_AUDIT_PLAN.md:185,447` |

## 1. Orden y versiones

```text
B0  web 3.1.0: verificar → publicar (PR #65)            ← primero; bloquea B1
B1  web 3.1.1: util_bbdd 8.0.1 + cierre de G7            ← tras B0
B2  util_bbdd: spike Oracle (G74 + recuento PK simple)    ┐
B3  util_bbdd: medir UPDATE paralelo SQL Server OPENJSON  ├ independientes entre sí y de B0/B1
B4  util_bbdd: banco completo (TLS MariaDB, HSQLDB, TCPS) ┘
B6  util_bbdd: query_timeout y lock_timeout en MySQL/MariaDB (D-P5)  ← independiente de B2–B4
B5  util_bbdd 8.1.0 (B6 y lo que salga de B2–B4) → web 3.2.0
```

B2–B4 no tocan los mismos ficheros. B2 y B3 no deben correr a la vez contra el banco (lección de la ola 13: un A/B
en marcha choca con otro, ORA-00054).

## 2. PLAN

### B0 — Web 3.1.0: verificar y publicar

Lo que la `TRACEABILITY` de la 3.1.0 dejó sin hacer, **antes** de fusionar:

1. Banco de integración: `docker compose -f docker-compose.bench.yml up -d --wait` en util_bbdd y
   `uv run --frozen pytest tests/integration/test_bench_bulk.py` en la web (salida a `build/logs/`).
2. Imagen 3.1.0: `docker compose up -d --build`, `curl http://127.0.0.1:8080/api/health` (debe decir `3.1.0`) y
   `npm run e2e` (con `scripts/e2e_prepare.sh`).
3. Medición: la carga de 400 filas del proyecto «Ejecución Carga bulk» en el worker, con y sin «Comprobar el recuento
   del destino»; anotar lectura, vista previa y carga junto a los 55 s de partida.
4. Si todo pasa: fusionar el PR #65, etiqueta y release `v3.1.0` (pasos 6–7 de `docs/guides/publicar_version.md`).
   **Necesita tu petición expresa** (push, merge, tag).

Los cambios de documentación de estado sin commit (`.ai/sessions/INDEX.md`, `docs/plan/UTIL_BBDD_GAPS.md`) van en un
commit `docs:` aparte dentro del PR #65, o en B1 (D-P1).

### B1 — Web 3.1.1 (PATCH): util_bbdd 8.0.1 y G7

- `backend/pyproject.toml`: `util_bbdd[...]==8.0.1` y URL del wheel `v8.0.1`; `uv lock` (hash nuevo en `uv.lock`).
- Test de H2: comparar la **cadena** `0018` → `0019` con `migrate_conn_params` de 8.0.1, en lugar de la `0018` sola.
  Si la `0019` no expone una función pura reutilizable, se extrae (sin cambiar lo que hace) a un módulo que importen
  la migración y el test. Las notas: la `0019` no produce `ORACLE_CLIENT_MODE_EFFECTIVE`; el test acepta esa nota
  solo en los Oracle con ruta (lista explícita, no un comodín).
- `docs/plan/UTIL_BBDD_GAPS.md`: versión fijada 8.0.1; G7 → «Cerrado: decisión de ADR-003 de util_bbdd (revisado en
  6.0.0), no es deuda». Mismo cambio en `util_bbdd/.ai/CURRENT_STATE.md` (fila G7 de «Pendientes tras v8.0.1»).
- CHANGELOG 3.1.1, versión en `backend/app/__init__.py`, `pyproject.toml`, `package.json`, `openapi.json`.
- Sin migración, sin cambio de API (el contrato no cambia: `export_openapi.py --check` lo confirma).

### B2 — util_bbdd: spike de Oracle (G74 y recuento con PK simple)

Spike en solo lectura del código de la librería (scripts en `build/logs/ola15/`, git-ignored), con tabla e índices
propios (no `zz_util_bbdd_bench`), 200 000 filas y 2 índices, como en la ola 13:

| Variante | Para | Qué se mide |
|---|---|---|
| V1 *binding* de colección: `DELETE … WHERE pk IN (SELECT column_value FROM TABLE(:arr))` con `SYS.ODCINUMBERLIST`/`ODCIVARCHAR2LIST` (`conn.gettype`) | DELETE y recuento con PK simple | tiempo frente a la vía actual |
| V2 V1 + `MERGE … USING (SELECT … FROM TABLE(:arr_pk), TABLE(:arr_col)…)` | UPDATE con PK simple | ídem |
| V3 tabla temporal **global** creada una vez (`ON COMMIT DELETE ROWS`) + `executemany` de inserción + `MERGE`/`DELETE … IN (SELECT …)` | UPDATE y DELETE | ídem, más el coste de crearla |
| V4 recuento con `OR` de `AND` frente a `IN` en tandas de 1000 con PK simple | recuento | confirma la línea base de 77 s/M |

Puerta: se implementa una variante solo si mejora ≥ 30 % en Oracle 23 **y** no empeora en el Oracle 11 del banco
(`util_bbdd_bench_oracle11`) o se limita a la versión donde mejora. Si ninguna pasa, G74 y el recuento se cierran como
«medido, sin cambio» en el CHANGELOG, en `CURRENT_STATE.md` y en `UTIL_BBDD_GAPS.md` de la web, con las cifras.

`ODCIVARCHAR2LIST` está limitado a `VARCHAR2(4000)`: claves más largas, de tipo fecha o binarias se quedan en la vía
actual (**PENDIENTE DE VERIFICAR** en el spike que `ODCINUMBERLIST` no pierde precisión con `NUMBER(38)`).

### B3 — util_bbdd: UPDATE paralelo de SQL Server con OPENJSON

Medir con `scripts/bench_bulk.py` UPDATE de 200 000 filas con 1, 2 y 4 hilos (pyodbc y pymssql). Resultado:

- Si el paralelo no gana: actualizar solo la regla y su documentación (`parallel_plan` y la guía de rendimiento) con
  la cifra; PATCH.
- Si gana: ajustar el umbral de `parallel_plan` para SQL Server; MINOR en B5.

### B4 — util_bbdd: banco completo

1. MariaDB con CA propia: `scripts/bench_tls_certs.py` + override `docker-compose.bench-tls.yml` y
   `tests/integration/test_mariadb_tls_own_ca.py` (procedimiento ya escrito; solo ejecutarlo y dejar el log).
2. HSQLDB: necesita Java en el cliente (D-P3).
3. Oracle TCPS: configurar un listener TCPS con *wallet* (`orapki` dentro del contenedor) en un override nuevo
   `docker-compose.bench-oracle-tls.yml`; si conecta, probar `tls_mode` y un `tls_ca` de Oracle (thin, `ssl_context`)
   y llevar `tls_ca` a 8.1.0 (cierra D14-8). Si no se consigue en un tiempo acotado, se documenta como no verificable
   en el banco (D-P4).

### B6 — util_bbdd: `query_timeout` y `lock_timeout` en MySQL y MariaDB (D-P5)

Revoca D14-4: el motivo era que el **usuario** no puede enviar `init_command` desde la web (`blocked`); aquí lo
compone la **librería** con valores enteros validados, igual que ya hace con `SET NAMES utf8mb4` (H9).

**U-B6.1 Parámetros de conexión** (`MySQLConnectionConfig`, `MariaDBConnectionConfig`, `connection_spec.json`,
textos es/en en `data/i18n/*/connection.json`):

| Parámetro | Unidad, por defecto | MariaDB | MySQL |
|---|---|---|---|
| `query_timeout` | s, 0 = sin límite | `max_statement_time` (s; todas las sentencias) | `max_execution_time` (ms; **solo `SELECT` de lectura**, D-P8) |
| `lock_timeout` | s, 0 = sin límite | `lock_wait_timeout` (metadatos) + `innodb_lock_wait_timeout` (filas) | ídem |

- Un solo `SET` con varias asignaciones (`SET NAMES utf8mb4, SESSION max_statement_time = 30, …`): sigue siendo una
  sentencia, como exige `_single_statement`. **PENDIENTE DE VERIFICAR** en el banco que MariaDB 11.4 y MySQL 8 aceptan
  `NAMES` combinado con otras asignaciones; si no, `NAMES` va en su `init_command` y los tiempos se aplican tras
  conectar con un `cursor.execute` propio (mismo sitio que la reejecución del pool de MariaDB).
- Con un `init_command` propio del usuario **y** alguno de los dos tiempos: error de configuración con `code` estable
  (`CONNECTION_INIT_COMMAND_CONFLICT`, D-P9), sin mezclar SQL ajeno con el generado.
- MariaDB async excluye hoy el `init_command` por defecto (`connection/mariadb/async_connection_mariadb.py:15-23`):
  con tiempos, envía solo las asignaciones de tiempo, sin `NAMES`.
- Pool: MySQL (`QueuePool` + `pymysql.connect`) aplica el `init_command` en cada conexión nueva y el *reset* por
  `rollback` no borra variables de sesión; MariaDB lo reaplica en cada entrega (H9). Tests de que una conexión
  reutilizada conserva los tiempos.
- `migrate_conn_params`: sin cambios (no hay nombre antiguo que traducir).
- Readiness: hoy lee `innodb_lock_wait_timeout` de la **sesión** para la carga bulk (umbral 50 s en
  `connection/mariadb/_readiness.py:29`, `connection/_readiness_checks.py:134`). Con `lock_timeout` en la conexión,
  esa comprobación verá el valor fijado por la conexión: el texto del informe tiene que decir de dónde sale el valor y
  no recomendar subirlo en el servidor si lo fijó la conexión.

**U-B6.2 `execute_custom_result(timeout=…)` en el servidor** (cierra H11 para el explorador de la web):

- MariaDB: `SET STATEMENT max_statement_time = N FOR <sql>` (una sentencia, solo dura esa consulta).
- MySQL: hint `/*+ MAX_EXECUTION_TIME(ms) */` tras el `SELECT`, o `SET SESSION max_execution_time` y restaurarlo al
  terminar (**PENDIENTE DE VERIFICAR** cuál encaja con `read_only=True` y `validate_read_only`, que exige una sola
  sentencia de lectura: el *hint* no añade sentencias).
- Error de tiempo agotado: `QueryTimeoutError` (`QUERY_TIMEOUT_ERROR`, categoría `timeout`,
  `docs/api/error_codes.md:233`) en los dos motores; **PENDIENTE DE VERIFICAR** que PostgreSQL ya lo lanza con
  `statement_timeout` (`executors/_read_only.py:82`) para que la web muestre lo mismo en los tres.

**U-B6.3 Pruebas.** Unitarias: SQL generado por motor, valores 0, conflicto con `init_command`, async sin `NAMES`.
Integración (banco MySQL 8 y MariaDB 11.4): `SELECT SLEEP(5)` con `query_timeout=1` falla; `UPDATE` bloqueado por otra
sesión falla a `lock_timeout`; conexión reutilizada del pool conserva ambos; `execute_custom_result(timeout=1)` corta
en el servidor (la consulta ya no aparece en `information_schema.PROCESSLIST`).

**U-B6.4 Documentación**: guía de parámetros de conexión y `error_codes.md`; CHANGELOG 8.1.0 (MINOR: parámetros
nuevos opcionales, por defecto sin efecto).

**Web (en B5, 3.2.0)**: los dos parámetros llegan solos al formulario por grupos (`get_connection_spec`, grupo
`timeouts`, clase `plain`); tests del catálogo y de la ficha de MySQL/MariaDB; guía de conexiones y ayuda es/en; el
explorador no cambia de código (ya pasa `timeout`), pero su guía deja de decir que solo PostgreSQL corta en el servidor.

### B5 — util_bbdd 8.1.0 y web 3.2.0

B6 y lo que salga de B2–B4, un `/new-feature` por repositorio (PLAN + AUDIT_PLAN propios, que parten de este). En la
web, el pin, lo de B6 y, si `tls_ca` de Oracle entra, el parámetro en el formulario por grupos (viene de
`get_connection_spec`; no requiere código salvo textos y tests).

### Otros

- F5, issue ORA-03106: **cerrado** por decisión del usuario (D-P6, 2026-12-15); el borrador se queda como histórico.
- `.pyc` huérfanos de los `async_adapter` retirados en `util_bbdd/src/util_bbdd/metadata/*/__pycache__`: borrarlos
  (git-ignored, sin efecto en el código).

### 3.8 Fuera de este plan: mejoras opcionales del ROADMAP

Sitio Zensical servido por URL firmada, plantillas de ejecución por proyecto, ejecuciones programadas, tokens de API
personales, notificaciones y `config.db` en PostgreSQL. Cada una necesita su propio `/new-feature` con ADR; ninguna
es deuda (D-P7).

---

# AUDIT_PLAN

## Riesgos funcionales

- **B0 sin verificar antes de fusionar**: la 3.1.0 cambia el lector de Excel (calamine) y el cálculo de `verified` y
  `applied_rows`; la `TRACEABILITY` advierte que, con el recuento desactivado, los recuentos y las filas aplicadas
  pueden salir vacíos o mal calculados (no comprobado). Por eso B0 verifica primero y fusiona después.
- **B1, Oracle**: subir a 8.0.1 no cambia las conexiones ya guardadas (la `0019` ya las dejó en `thick`), pero
  `migrate_conn_params` deja de coincidir con la `0018` sola (H2). Si el test se relaja con un comodín, una regresión
  real en otra regla pasaría sin aviso: la excepción tiene que ser explícita.
- **B2, rechazos por fila**: hoy, con `rejects=RejectOptions(on_error="isolate")`, Oracle aísla las filas malas
  con `batcherrors` de `executemany` (`bulk/_support/oracle_batch_errors.py`, S-5; bisección con LOB por ORA-03106).
  Una sentencia por conjuntos (`MERGE`, `DELETE … IN (SELECT …)`) falla entera: la vía nueva solo valdría sin
  aislamiento de rechazos, con *fallback* a la actual, y los contadores (`rows_committed`) se comprueban contra la
  vía actual en el spike.

## Riesgos técnicos

- **B2, tabla temporal global**: crearla es DDL (commit implícito en Oracle) y deja un objeto en el schema del
  usuario; necesita `CREATE TABLE`. No puede crearse a mitad de una carga atómica. Si V3 es la ganadora, tiene que
  ser opcional y crearse fuera de la transacción de la carga, con su nombre y su limpieza documentados.
- **B2, Oracle 11**: `TABLE(:arr)` con colecciones de `SYS` existe desde 10g, pero el *binding* de tipos con
  python-oracledb en modo thin requiere 12.1+ para algunos tipos (**PENDIENTE DE VERIFICAR** en el spike).
- **B3**: el banco de SQL Server en `51833` tiene que estar en marcha y solo con este A/B.
- **B4, TCPS**: la imagen de Oracle Free y su listener pueden no admitir TCPS sin reconstruir; el tiempo se acota (D-P4).
- **B6, MySQL solo corta `SELECT`**: `max_execution_time` no se aplica a DML ni a `SELECT … FOR UPDATE` en MySQL;
  un `query_timeout` en una conexión de carga no protege un `UPDATE` largo. Mismo nombre que en PostgreSQL y Oracle
  con alcance menor: la ayuda del parámetro tiene que decirlo (D-P8).
- **B6, tiempos que cortan escrituras**: en MariaDB `max_statement_time` sí corta DML. Una conexión usada para
  volcados o cargas con `query_timeout` corto fallará a mitad (igual que hoy en PostgreSQL con `statement_timeout`);
  la carga atómica se deshace, la no atómica deja lo confirmado, como cualquier otro error. Documentarlo.
- **B6, `init_command` combinado**: si `SET NAMES` no se combina en un solo `SET` (PENDIENTE DE VERIFICAR), la vía
  alternativa añade una ida y vuelta por conexión nueva.
- **Uso del banco**: los contenedores bench están parados ahora; levantarlos ocupa memoria junto a
  `doc_organize_web` y `litellm`, que están en marcha.

## Seguridad

- B1 no toca secretos: el pin cambia la librería que traduce parámetros, no el cifrado de `connections.params`.
- B4 genera claves y *wallets* de prueba: siempre bajo `build/` (git-ignored), nunca en el repositorio.
- B2 usa SQL con colecciones enlazadas: nada de interpolar claves en el texto SQL.
- B6 interpola en SQL solo enteros ya validados por la config (`_to_int`, `min_value=0`); nunca texto del usuario. El
  parámetro `init_command` sigue `blocked` en la web: B6 no abre esa puerta.
- U-B6.2 añade texto a la consulta del usuario (`SET STATEMENT … FOR`, *hint*): se aplica **después** de
  `validate_read_only` y el guardián de la web, sobre la consulta ya validada.

## Simplificaciones propuestas

- G7 no se implementa: se cierra con la decisión que ya existe (H6).
- B6 reutiliza el `init_command` que la librería ya compone (H9): ningún *listener* nuevo ni ruta nueva de conexión.

## Alternativas descartadas

- Implementar G74 directamente sin spike: la ola 13 demostró que dos variantes razonables empeoraban (H4).
- Fusionar el PR #65 y verificar después: la instancia desplegada es la única copia de trabajo del usuario.

## Fuera de alcance

- Mejoras opcionales del ROADMAP (§3.8). S-1 (`bulk` con procesos) sigue aparcado (NO_GO hasta ≥ 10M filas/tabla).

## Veredicto: **GO_CONDICIONAL**

Condiciones: tu petición expresa para el push, el merge y la etiqueta de B0; decisiones D-P1 a D-P4, D-P7 a D-P9
(D-P5 incluida y D-P6 cerrada); verificaciones del banco de B6 al empezar U-B6.1.

## 4. Decisiones para el usuario

| # | Decisión | Recomendación |
|---|---|---|
| D-P1 | Dónde van los cambios de documentación de estado sin commit de la web | En un commit `docs:` dentro del PR #65 (son del mismo día y no tocan código) |
| D-P2 | Hacer B2 (spike de Oracle) | Sí, con la puerta del 30 %; si no pasa, se cierra G74 para siempre |
| D-P3 | HSQLDB en el banco: instalar un JDK en el equipo, ejecutar esos tests en un contenedor con Java, o aceptar el salto | Contenedor con Java (no instala nada en el equipo) |
| D-P4 | Oracle TCPS: intentarlo con un máximo de medio día | Sí; si no se consigue, `tls_ca` de Oracle queda documentado como no verificable |
| D-P5 | `query_timeout`/`lock_timeout` de MySQL/MariaDB | **Incluida** (usuario, 2026-12-15): bloque B6 |
| D-P6 | Issue ORA-03106 | **Cerrada** (usuario, 2026-12-15): no se publica |
| D-P7 | Mejoras opcionales del ROADMAP | Fuera de este plan; elegir una para un `/new-feature` aparte cuando quieras |
| D-P8 | `query_timeout` en MySQL, que solo corta `SELECT` | Ofrecerlo con esa limitación en la ayuda (mismo nombre que en el resto de motores) |
| D-P9 | `init_command` propio más tiempos | Error de configuración con `code` estable, sin mezclar |
