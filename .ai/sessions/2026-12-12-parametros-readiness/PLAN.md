# PLAN — Parámetros de los motores, readiness y W-15.1/W-15.2

Sesión `2026-12-12-parametros-readiness`. Base: web 2.14.0 + W-15.0 (`d1f9518`), util_bbdd 7.2.1. Solo PLAN y
AUDIT_PLAN: no se implementa nada hasta que se aprueben las decisiones de §7.

## 1. Objetivo

1. **W-15.1**: aviso en la vista previa de la carga cuando el UPDATE irá fila a fila (G72, ya en util_bbdd 7.2.0).
2. **W-15.2**: opción «Desactivar los índices secundarios durante la carga» en el INSERT (G71, util_bbdd 7.2.0).
3. **Parámetros de conexión normalizados**: un vocabulario común entre motores, solo los parámetros que hacen falta y
   un catálogo que diga a quien lo usa *qué* rellenar y *cómo* (grupos, etiquetas en su idioma, unidades, reglas).
   Se admite romper la API: util_bbdd 8.0.0 (MAJOR) y la HTTP de la web 3.0.0.
4. **Readiness ampliado**: más comprobaciones para preparar la BD por motor (escritura y carga masiva incluidas),
   en el idioma del usuario y agrupadas, más un catálogo estático de «qué se comprueba» visible sin conectar.

## 2. Situación actual (verificada)

### 2.1 Parámetros de conexión

Fuente: `database_types.json` → `get_db_type_info_static(db_type)["connection_params"]` (`required`, `optional[]`
con `name/type/default/options/description`, `kinds`); la web lo traduce en
`backend/app/integrations/util_bbdd/catalog.py` (`ParamSpec`) y el formulario (`ConnectionFormPage.tsx`,
`connectionSchema.ts`) muestra los requeridos + una lista fija `PRIMARY` y el resto en «Opciones avanzadas».

Problemas encontrados (util_bbdd 7.2.1):

| # | Problema | Ejemplos |
|---|---|---|
| P1 | Mismo concepto, nombres distintos por motor | Conexión: `connect_timeout` (MySQL, MariaDB, PostgreSQL) frente a `login_timeout` (SQL Server); `timeout` significa cosas distintas en SQL Server y SQLite. Vida en el pool: `pool_recycle` (MySQL; MariaDB solo async), `max_lifetime` (Oracle), `max_idle` (PostgreSQL). TLS: `ssl`+`ssl_*` (MariaDB), `ssl_*` sin `ssl` (MySQL), `sslmode` (PostgreSQL, sin CA ni certificado de cliente), `encryption`+`trust_cert` (SQL Server), `protocol=tcps` (Oracle) |
| P2 | Alias y parámetros sin efecto expuestos como si fueran opciones | `dbname` (alias de `database`, PostgreSQL); `database` en Oracle (alias de `service_name`); `encoding` en Oracle («Ignorado»); `pool_size` en SQLite («parámetro ignorado»); `as_dict` en SQL Server (formato de resultados, no de conexión); `pool_name` (MariaDB) |
| P3 | Reglas que el catálogo no expresa | Oracle solo declara `user`/`password` como requeridos, pero necesita `dsn` **o** `host`+`service_name`/`sid`; `driver_name` solo aplica con `sql_server_driver=pyodbc`; `oracle_client_path` solo con `oracle_thick_mode`; `ssl_key` exige `ssl_cert` |
| P4 | Sin metadatos de presentación | Sin grupo, sin etiqueta (la web muestra el nombre técnico `tcp_keepalives_idle`), sin unidad (segundos), sin rango; descripciones solo en español aunque la web tiene interfaz en inglés |
| P5 | Duplicados y errores del catálogo | HSQLDB declara `jdbc_url` y `jdbc_jar` en `required` **y** en `optional`; la descripción de `timeout` de SQL Server dice «conexión» pero el código usa `login_timeout` para conectar (semántica de `timeout` **PENDIENTE DE VERIFICAR** en `connection_sqlserver.py`; en pymssql es el tiempo de las consultas) |
| P6 | Parámetros de nicho en el formulario de la web | 17 opcionales en PostgreSQL (keepalives ×4, `fallback_application_name`, `target_session_attrs` multi-host, `options` libpq en bruto), 18 en MySQL, 18 en MariaDB, 15 en SQL Server |

La web abre siempre `SyncDatabaseManager(..., use_pool=False)`, pero `get_sqlalchemy_engine()` sí aplica
`pool_size/max_overflow/pool_timeout/pool_recycle` al pool del Engine (`factory/_pool_policy.py`), que usan la carga y
el volcado paralelos: los parámetros de pool **no** son inútiles en la web, pero solo esos cuatro.

### 2.2 Readiness

`SyncDatabaseManager.get_engine_readiness()` → `EngineReadinessReport(findings, dynamic, supported, error)`; la web lo
expone en `GET /connections/{id}/readiness` (`probe.py`, subproceso aislado) y lo pinta en
`ConnectionDetailPage.tsx`. Comprobaciones actuales:

| Motor | Estáticas (`conn_params`) | Dinámicas (servidor) |
|---|---|---|
| MySQL/MariaDB | `autocommit`, `pool_size`, `pool_timeout`, `read/write_timeout` | umbrales de `SHOW VARIABLES` (`max_allowed_packet` ≥ 64 MB, `innodb_buffer_pool_size` ≥ 1 GB), `innodb_flush_log_at_trx_commit`, `innodb_redo_log_capacity`/`innodb_log_file_size`, `innodb_write_io_threads` |
| PostgreSQL | `pool_size`, `keepalives`, `sslmode`, `pool_timeout` | `work_mem`, `maintenance_work_mem`, `synchronous_commit`, `shared_buffers`, `effective_cache_size`, `random_page_cost`, `max_connections` |
| SQL Server | `use_mars`, `pool_size`, `max_overflow`, `pool_timeout`, `sql_server_driver` | MAXDOP, `cost threshold for parallelism`, `fill factor`, `recovery_model` |
| Oracle | `pool_size`, `max_lifetime`, `arraysize/prefetchrows` | `v$parameter` (permiso), `cursor_sharing`, `db_writer_processes`, SGA/PGA, `undo_retention` |
| SQLite | `database`, `timeout` | `journal_mode`, `synchronous`, `cache_size`, `temp_store` |

Problemas:

- **R1 — Idioma**: la web devuelve `finding.recommendation` (siempre español) y `report.error` (texto español,
  p. ej. «Sin engine: solo checks estáticos»). `AdvisoryFinding` trae `code`/`params` desde 6.0.0 y
  `recommendation_in(translator)`, pero `Translator` vive en `util_bbdd._core.i18n` (privado): la web no puede
  pedir el inglés sin importar un módulo privado.
- **R2 — Sin categoría ni propósito**: los hallazgos de pool se mezclan con los del servidor; un usuario que solo
  documenta ve avisos de escritura y viceversa.
- **R3 — No comprueba lo que bloquea o degrada una escritura**: servidor en solo lectura (réplica), privilegios que
  los cambios recientes de bulk ya consultan (G72: `TEMP`, `CREATE TEMPORARY TABLES`), nivel de compatibilidad de
  SQL Server para `OPENJSON` (G73/G76: `BULK_UPDATE_OPENJSON_UNAVAILABLE`), modo estricto,
  formatos de fecha de sesión (lección del banco 2026-12-11: Oracle interpreta las fechas de un CSV con
  `NLS_DATE_FORMAT`), codificación, cuota de tablespace, `foreign_keys` de SQLite.
- **R4 — Sin catálogo estático**: la ficha del motor no puede decir qué se comprueba ni qué permiso hace falta (Oracle
  necesita `SELECT_CATALOG_ROLE` para `v$parameter`) antes de crear una conexión.

### 2.3 W-15.1 y W-15.2 (util_bbdd 7.2.1, firmas verificadas)

- `BulkCrud.preview(..., count_matches=False)` calcula `BulkPreview.update_strategy: BulkUpdateStrategy | None`
  también sin contar (`crud.py:1033`): `kind` (`staging` \| `row_by_row` \| `executemany`), `reason`
  (`BULK_UPDATE_STAGING_AVAILABLE`, `BULK_UPDATE_PRIVILEGE_UNVERIFIED`, `BULK_UPDATE_TEMP_PRIVILEGE_MISSING`,
  `BULK_UPDATE_STAGING_DISABLED`, `BULK_UPDATE_OPENJSON_UNAVAILABLE`, `BULK_UPDATE_DIALECT_WITHOUT_STAGING`),
  `verified`, `privilege`. La web ya llama a `crud.preview(..., count_matches=False)` en `_prepare` (`bulk.py:211`)
  y descarta el campo.
- `bulk_insert_from_chunks(..., disable_indexes: bool | Literal["secondary"] = False)` y
  `BulkCrud.last_maintenance_result: MaintenanceScopeResult | None` con `index_results: list[IndexActionResult]`
  (`table_name`, `index_name`, `dialect`, `action` ∈ `rebuilt|recreated|failed|unsupported|skipped`, `error_msg`).
  Solo índices secundarios **no únicos**; PostgreSQL bloquea la tabla (`ACCESS EXCLUSIVE`), SQL Server `Sch-M`;
  Oracle `UNUSABLE` con DDL que confirma y, si el proceso muere, los índices quedan `UNUSABLE`; InnoDB lo omite en la
  carga atómica (consta en el resultado); SQLite sin soporte.
- `bulk_*_from_df` no tiene `disable_indexes`; el plan paralelo tiene `ParallelOptions(disable_indexes=…)`, que
  util_bbdd midió más lento con varios hilos en PostgreSQL y MariaDB (`parallel_loader.py:1016`).
- `performance_hints` (2.14.0) ya es una lista genérica `{code, params: dict[str, int | str]}` y la interfaz ignora
  los códigos que no conoce.

### 2.4 Documentación consultada (comprobaciones nuevas)

- PostgreSQL «Populating a Database»: subir `max_wal_size` temporalmente durante la carga; `maintenance_work_mem`
  acelera la recreación de índices; quitar índices antes de cargar ayuda pero frena a otros usuarios.
- MySQL «Bulk Data Loading for InnoDB Tables»: `unique_checks`/`foreign_key_checks` de sesión, inserción en orden de
  PK, INSERT de varias filas. `max_allowed_packet` limita el tamaño de cada sentencia; util_bbdd ya exige ≥ 64 MB
  (`mariadb/_variables.py`; el MariaDB del banco tiene 64 MB): falta relacionarlo con el tamaño real del lote.
- SQL Server «Prerequisites for Minimal Logging in Bulk Import»: con recuperación `FULL` todo se registra y el log
  puede llenarse; mínimo registro solo con `SIMPLE`/`BULK_LOGGED`, `TABLOCK` y tabla no replicada.
- python-oracledb «Batch Statement and Bulk Copy Operations»: `batcherrors`, `batch_size` (3.4.0) y `setinputsizes`;
  `arraysize` no afecta a las inserciones (la recomendación estática actual `arraysize/prefetchrows` se revisa).

## 3. Diseño

### 3.1 Vocabulario canónico de parámetros (util_bbdd 8.0.0)

Un parámetro, un nombre, en todos los motores donde existe. Grupos fijos y en este orden:

| Grupo | Parámetros canónicos | Notas por motor |
|---|---|---|
| `target` Destino | `host`, `port`, `database`, `schema` | Oracle: `target_mode` ∈ `service`\|`sid`\|`dsn` con `service_name`/`sid`/`dsn` (regla `one_of`); SQLite: `database` (ruta); HSQLDB: `jdbc_url`, `jdbc_jar`. `schema` solo donde no coincide con `database` (PostgreSQL, SQL Server, Oracle, HSQLDB) |
| `auth` Credenciales | `user`, `password` | `password` opcional solo en HSQLDB y SQLite (sin él) |
| `tls` Cifrado | `tls_mode` ∈ `disable`\|`prefer`\|`require`\|`verify-ca`\|`verify-full`, `tls_ca`, `tls_cert`, `tls_key` | Traducción interna: PostgreSQL `sslmode`/`sslrootcert`/`sslcert`/`sslkey`; MySQL/MariaDB `ssl_*` + `ssl_verify_cert`/`ssl_verify_identity`; SQL Server `encryption` + `trust_cert` (`require` = cifrado sin validar, `verify-full` = cifrado validado); Oracle `tcps` (modos admitidos **PENDIENTE DE VERIFICAR** con python-oracledb: probablemente solo `disable`/`verify-full`). Cada motor declara qué modos admite |
| `timeouts` Tiempos | `connect_timeout`, `query_timeout`, `lock_timeout` | `login_timeout` (SQL Server) → `connect_timeout`; `timeout` de SQL Server → `query_timeout` si se confirma P5; `timeout` de SQLite (espera de bloqueo) → `lock_timeout`; `read_timeout`/`write_timeout` de MySQL/MariaDB se quedan como avanzados del motor; PostgreSQL gana `query_timeout` (`statement_timeout` de sesión) en lugar del `options` en bruto |
| `driver` Controlador | `driver`, `odbc_driver`, `oracle_client_mode` ∈ `thin`\|`thick`, `oracle_client_path` | `sql_server_driver` → `driver`; `driver_name` → `odbc_driver` (`applies_when: driver=pyodbc`); `oracle_thick_mode` → `oracle_client_mode` |
| `pool` Rendimiento | `pool_size`, `max_overflow`, `pool_timeout`, `pool_recycle` | Los cuatro del Engine (§2.1) en todos los motores de servidor; `max_lifetime` (Oracle) → `pool_recycle`; `max_idle` (PostgreSQL, pool asyncpg) se queda como avanzado del motor; SQLite sin grupo |
| `advanced` Avanzado | `close_timeout`, `application_name`, `catalog_charset_mode`, `charset`, `read_timeout`, `write_timeout`, `keepalives`, `use_mars`, `autocommit`, `isolation_level`, `connection_properties`, `unix_socket` | Solo donde aplican; nivel `advanced` (plegado) |

Se **retiran** del catálogo (P2/P6): `dbname`, `database` de Oracle, `encoding` de Oracle, `as_dict`, `pool_size` de
SQLite, `pool_name`, `fallback_application_name`, `tcp_keepalives_idle/interval/count`, `target_session_attrs`,
`options` de PostgreSQL (sustituido por `query_timeout`), `check_same_thread`, `cached_statements`, y los duplicados
de HSQLDB. `init_command` sigue fuera (`blocked`). Los nombres viejos se rechazan (`CONNECTION_PARAM_RENAMED`, con
el nombre nuevo en `params`), sin alias en tiempo de ejecución; la conversión la hace `migrate_conn_params`.

### 3.2 Catálogo tipado (util_bbdd 8.0.0)

API nueva en `util_bbdd.connection` (sustituye a `get_db_type_info_static()["connection_params"]`, que desaparece de
la ficha):

```python
spec = get_connection_spec("oracle", locale="en")      # ConnectionSpec, cacheable
spec.groups      # tuple[ParamGroup(code, label)]
spec.params      # tuple[ConnectionParamSpec]
spec.rules       # tuple[ParamRule(kind="one_of"|"requires"|"applies_when", params, when)]
spec.validate({"user": "u", "host": "db"})  # tuple[ParamIssue(code, params)] sin conectar
migrate_conn_params("postgresql", {"dbname": "app", "sslmode": "require"})
# -> MigratedParams(params={"database": "app", "tls_mode": "require"}, renamed=(("dbname", "database"), …), dropped=())
```

`ConnectionParamSpec`: `name`, `group`, `level` (`basic`\|`advanced`), `type`, `required`, `default`, `options`
(con etiqueta localizada), `unit` (`s`, `connections`…), `min`/`max`, `kind` (como hoy: `plain`, `secret`, `host`,
`port`, `path`, `blocked`), `label`, `help` (es/en desde `data/i18n/<idioma>/connection.json`). `build_conn_params` y
`prepare_and_validate` usan el mismo `spec.validate` (una sola fuente de reglas).

### 3.3 Readiness ampliado (util_bbdd 8.0.0)

- `AdvisoryFinding` gana `category` (`connection`, `pool`, `server`, `session`, `privileges`, `storage`) y
  `purposes` (subconjunto de `read`, `write`, `bulk`); `EngineReadinessReport.error` pasa a `error_code` estable
  (`READINESS_STATIC_ONLY`, `READINESS_NO_CONNECTION`…).
- `get_engine_readiness(*, locale="es", purpose=None)` y `assess(..., locale=…)`: recomendación ya traducida; sin
  exponer `Translator`.
- `readiness_catalog(db_type, *, locale)`: lista estática de comprobaciones (`code`, `param`, `category`,
  `purposes`, `dynamic`, `privilege` necesario, `what` y `why` localizados).
- Comprobaciones nuevas (todas de lectura; las de privilegios reutilizan `metadata/facts.py`, ADR-003):

| Motor | Nuevas | Por qué |
|---|---|---|
| Todos los de servidor | servidor/BD en solo lectura | Una carga contra una réplica falla al final; mejor saberlo antes |
| PostgreSQL | `transaction_read_only`/`pg_is_in_recovery()`; privilegio `TEMP` (G72); `max_wal_size`; `statement_timeout`, `lock_timeout`, `idle_in_transaction_session_timeout` ≠ 0; `server_encoding`; `DateStyle`/`TimeZone` (INFO) | UPDATE 2,35× más lento sin `TEMP`; checkpoints frecuentes; una carga larga cortada por un timeout de sesión |
| MySQL/MariaDB | `read_only`/`super_read_only`; `CREATE TEMPORARY TABLES` (G72, con `verified`); `max_allowed_packet` frente al tamaño del lote (hoy solo un umbral fijo de 64 MB); `sql_mode` sin `STRICT_TRANS_TABLES`; `character_set_server`/colación; `net_read_timeout`/`net_write_timeout`/`wait_timeout`; `innodb_lock_wait_timeout`; `innodb_buffer_pool_size`; `log_bin` (INFO) | UPDATE 12,5× más lento sin el privilegio; sin modo estricto se truncan valores en silencio |
| SQL Server | `compatibility_level` < 130 (sin `OPENJSON`: recuento y UPDATE rápidos de 7.2.0 desactivados); BD `READ_ONLY`; uso y crecimiento del log (`sys.dm_db_log_space_usage`, crecimiento en %) junto a `recovery_model`; `is_read_committed_snapshot_on` (INFO) | G73/G76; log lleno con `FULL` en cargas grandes |
| Oracle | `open_mode` (READ ONLY); `NLS_DATE_FORMAT`/`NLS_TIMESTAMP_FORMAT`/`NLS_NUMERIC_CHARACTERS` de sesión (`nls_session_parameters`, sin privilegios); `NLS_CHARACTERSET`; `MAX_STRING_SIZE`; cuota en el tablespace por defecto (`user_ts_quotas`); revisar `arraysize/prefetchrows` (no afecta al INSERT) | Fechas de CSV mal interpretadas; ORA-01536 a mitad de carga |
| SQLite | `foreign_keys` desactivado; fichero o conexión de solo lectura (`query_only`) | Las FK no se comprueban en la carga |

Umbrales exactos y valores por defecto de cada versión: **PENDIENTE DE VERIFICAR** en el banco de util_bbdd (5
motores) antes de fijarlos; donde no haya umbral defendible, nivel INFO.

### 3.4 Web

- **Conexiones**: `GET /engines/{db_type}` devuelve `groups[]`, `params[]` (campos de §3.2 con `label`/`help` según
  `Accept-Language`, ADR-015) y `rules[]`. El formulario pinta un bloque por grupo (básicos visibles, avanzados
  plegados en su grupo), `one_of` como `SegmentedControl` (Oracle: Servicio / SID / DSN), `applies_when` oculta el
  campo, unidades como sufijo y la validación de zod generada de `rules`. Desaparece la lista fija `PRIMARY` de
  `connectionSchema.ts`. El grupo `pool` se titula «Rendimiento (carga y volcado en paralelo)».
- **Migración de datos**: Alembic con el mapa de renombrado congelado en la propia migración (las migraciones no
  importan util_bbdd, ADR-006) y un test que lo compara con `migrate_conn_params` de 8.0.0; los parámetros
  retirados se descartan y se cuenta cuántas conexiones cambiaron (log, sin valores). Downgrade inverso para los
  renombrados (los descartados no vuelven).
- **Readiness**: localizado, agrupado por categoría, filtro «Para qué la usas» (leer / escribir / cargar), privilegio
  que falta visible, y en la ficha del motor (`EngineDetailPage.tsx`) una sección «Preparar la base de datos» con
  `readiness_catalog` (sin conexión).

### 3.5 W-15.1 — Aviso de UPDATE fila a fila (G72)

- `bulk.py` `_prepare`: guarda `preview.update_strategy` en `prepared`; `performance_hints(engine, options, rows,
  update_strategy)` añade:
  - `update_row_by_row` `{privilege}` si `kind == "row_by_row"` (aviso amarillo);
  - `update_privilege_unverified` `{privilege}` si `reason == "BULK_UPDATE_PRIVILEGE_UNVERIFIED"` (informativo);
  - `update_openjson_unavailable` si `reason == "BULK_UPDATE_OPENJSON_UNAVAILABLE"` (SQL Server < 130).
  - `executemany` por motor sin vía por conjuntos (Oracle, SQLite, HSQLDB): sin aviso (no hay alternativa).
- Contrato: sin campos nuevos (`code` y `params: dict[str, int | str]` ya admiten el privilegio); se amplía la
  descripción de `BulkHintOut.code` → OpenAPI y `gen:api` en el mismo commit.
- Frontend: `BulkPreviewViewer.tsx` y `features.json` es/en (textos con el privilegio y qué pedir al DBA).

### 3.6 W-15.2 — Desactivar índices secundarios en la carga (G71)

- `BulkPreviewParams.disable_indexes: bool = False` (solo `insert`; con `update`/`delete` o con `parallel` → 422 con
  `code` propio, ADR-015). Mutuamente excluyente con «Paralelo» en el formulario (D16-7).
- Vista previa: cuenta los índices secundarios no únicos (inspector, lectura) y añade a `performance_hints`
  `indexes_disable` `{count, engine_note}` con la nota por motor: `postgresql_lock`, `sqlserver_lock`,
  `oracle_ddl_commit`, `innodb_atomic_skipped` (no tendrá efecto), `sqlite_unsupported`; con 0 índices,
  `indexes_none` (la opción no hace nada).
- Carga: `_stream` pasa `disable_indexes="secondary"` a `bulk_insert_from_chunks`; `result.json` lleva
  `index_results` (`index_name`, `action`, `error_msg` saneado); `BulkResultView.tsx` los lista; un `failed` deja el
  resultado en aviso (filas cargadas, índice por reconstruir) con el DDL que muestra util_bbdd si lo hay.
- Oracle y muerte del subproceso (límite de tiempo E2): antes de cargar se escribe `outputs/indexes.json` con los
  índices que se van a marcar `UNUSABLE`; si la ejecución termina por límite, el resultado los muestra con
  `ALTER INDEX … REBUILD` para copiar. La web no lanza DDL de reparación por su cuenta (D16-8).
- Regla 6: misma comprobación de escritura (`targets.py`), confirmación del alias, y casilla explícita
  `accept_index_ddl` en `BulkApplyParams` cuando la vista previa tenía `disable_indexes` (como `accept_non_atomic`).
- ADR-010: enmienda «2026-12-xx: índices secundarios en la carga».

## 4. Huecos nuevos de util_bbdd (a `UTIL_BBDD_GAPS.md` al aprobar)

| Id | Hueco | Propuesta | Fase |
|---|---|---|---|
| G77 | Mismo concepto con nombres distintos por motor (timeouts, TLS, pool, driver) | Vocabulario canónico §3.1 y `migrate_conn_params` | U-14.2 |
| G78 | El catálogo no tiene grupos, etiquetas, unidades, rangos ni reglas (`one_of`, `requires`, `applies_when`); descripciones solo en español | `get_connection_spec(db_type, locale)` y `spec.validate` §3.2 | U-14.1 |
| G79 | Alias, parámetros ignorados, duplicados y descripciones erróneas en `database_types.json` (P2, P5) | Retirarlos en 8.0.0; corregir `timeout` de SQL Server | U-14.2 |
| G80 | La recomendación y el error del readiness solo en español para un consumidor (`Translator` privado) | `locale` en `get_engine_readiness`/`assess` y `error_code` | U-14.3 |
| G81 | Readiness sin categoría ni propósito y sin comprobaciones de escritura/carga (R2, R3) | `category`, `purposes` y las comprobaciones de §3.3 | U-14.4 |
| G82 | No hay catálogo estático de comprobaciones (qué, por qué, privilegio) | `readiness_catalog(db_type, locale)` | U-14.5 |

## 5. Entregas y commits

**Entrega A — web 2.15.0** (no depende de util_bbdd; rama `feat/carga-w15` desde `develop` tras fusionar W-15.0):

1. `feat: aviso de UPDATE fila a fila en la vista previa de la carga` — W-15.1 (backend → OpenAPI → `gen:api` → UI).
2. `feat: desactivar los índices secundarios durante la carga` — W-15.2 (backend, contrato, UI, ADR-010).
3. `docs: carga con índices desactivados y estrategia del UPDATE` — guía de carga, «Rendimiento por motor», ayuda
   es/en, GAPS (G71/G72 «Web: resuelto»).
4. `release: v2.15.0 - …` (`/version-closure`).

**Entrega B — util_bbdd 8.0.0** (ola 14, sesión propia en el repo util_bbdd; MAJOR):

| Id | Commit | Huecos |
|---|---|---|
| U-14.1 | `feat(connection)!: catálogo tipado de parámetros por motor` | G78 |
| U-14.2 | `feat(connection)!: vocabulario común de parámetros y migrate_conn_params` | G77, G79 |
| U-14.3 | `feat(connection): readiness en el idioma pedido y error_code` | G80 |
| U-14.4 | `feat(connection): categorías, propósitos y comprobaciones de escritura del readiness` | G81 |
| U-14.5 | `feat(connection): readiness_catalog` | G82 |
| U-14.6 | `docs: guía de migración a 8.0.0 (parámetros de conexión)` | — |

**Entrega C — web 3.0.0** (tras util_bbdd 8.0.0):

| Id | Commit | Cambio |
|---|---|---|
| W-16.0 | `chore(backend)!: util_bbdd 8.0.0` | Pin, wheel, lock; `catalog.py` sobre `get_connection_spec`; `KNOWN_PARAMS` desaparece (el test pasa a comparar con el spec) |
| W-16.1 | `feat(backend)!: parámetros de conexión con el vocabulario de util_bbdd 8` | Migración Alembic de `connections.params`; esquemas `EngineParamOut` con `group/level/label/help/unit/min/max` + `groups`/`rules`; OpenAPI + cliente |
| W-16.2 | `feat(frontend): formulario de conexión por grupos` | Grupos, `one_of`, `applies_when`, unidades, zod desde `rules` |
| W-16.3 | `feat: readiness en el idioma del usuario, por categorías y propósito` | Backend (`locale`, `purpose`), contrato, UI; ficha del motor con «Preparar la base de datos» |
| W-16.4 | `docs: conexiones y preparación de la base de datos por motor` | `docs/guides/conexiones.md`, ayuda es/en, ADR-004 (enmienda), GAPS |
| — | `release: v3.0.0 - …` | API HTTP incompatible (`/engines`, `params` de conexión) |

## 6. Tests

| Id | Test | Fichero |
|---|---|---|
| W-15.1 | `update_row_by_row` con estrategia `row_by_row` simulada; `update_privilege_unverified`; `update_openjson_unavailable`; sin aviso con `staging`, en INSERT/DELETE y con `executemany` de Oracle; UI es/en por rol/texto | `tests/unit/test_bulk_units.py`, `tests/api/test_bulk.py`, `bulkRun.test.tsx`, `i18n.test.ts` |
| W-15.1 bench | PostgreSQL sin `TEMP` y MySQL/MariaDB sin `CREATE TEMPORARY TABLES` → aviso y carga fila a fila coherente | `tests/integration/test_bench_bulk.py` |
| W-15.2 | 422 con `update`, `delete` o `parallel`; `disable_indexes="secondary"` llega a `bulk_insert_from_chunks`; `index_results` en `result.json` y en la UI; `accept_index_ddl` obligatorio; aviso por motor; `indexes_none` sin índices | unit, api, frontend |
| W-15.2 bench | 5 motores: índices iguales tras éxito, error y cancelación cooperativa; Oracle sin `UNUSABLE`; InnoDB `skipped`; límite de tiempo en Oracle → `indexes.json` y DDL de reconstrucción en el resultado | `tests/integration/` |
| W-16.1 | Migración: renombrados, descartados, conexiones sin cambios, downgrade; mapa congelado = `migrate_conn_params` | `tests/unit/test_migrations.py` |
| W-16.2 | Formulario Oracle con los tres modos; `applies_when` (ODBC solo con pyodbc); textos es/en; validación de `requires` | `connections.test.tsx` |
| W-16.3 | Readiness en inglés con `Accept-Language: en`; filtro de propósito; catálogo en la ficha del motor sin conexión | api + frontend |

Y los «Comandos de desarrollo» completos de SHARED (backend, contrato, frontend, `zensical build --strict`).

---

# AUDIT_PLAN

## Riesgos funcionales

- **Conexiones existentes (W-16.1)**: un parámetro retirado que alguien usaba de verdad (p. ej. `options` con un
  `search_path`, `target_session_attrs` con multi-host) deja de aplicarse. Mitigación: antes de la migración, informe
  (solo nombres y recuento, sin valores) de qué conexiones tienen parámetros que se descartan; la migración los
  registra en `audit_log` como cambio de sistema; decisión D16-3 sobre `options`.
- **TLS unificado**: traducir `encryption=optional` / `trust_cert` de SQL Server o `ssl` sin CA de MariaDB a
  `tls_mode` puede cambiar la verificación efectiva. Mitigación: tabla de equivalencias explícita en U-14.2 con tests
  por motor y conexión real del banco con cada modo; ante una combinación ambigua, `migrate_conn_params` elige la que
  **no rebaja** la seguridad y lo indica en `renamed`.
- **W-15.2**: es DDL en el destino. Bloqueo de la tabla durante toda la carga (PostgreSQL, SQL Server); en Oracle,
  confirmación implícita antes y después, e índices `UNUSABLE` si se mata el subproceso. En InnoDB atómico no hace
  nada (se avisa en la vista previa para que nadie la marque esperando ganar tiempo).
- **W-15.1**: informativo; no cambia la carga. `verified=False` en MySQL con roles puede decir «sin privilegio» o lo
  contrario (R2 de la ola 13): por eso es un aviso distinto e informativo.
- **Readiness con más consultas**: más SQL por informe (todas lecturas de catálogo/variables). Se mide la duración en
  el banco; objetivo < 1 s por motor con conexión local.

## Riesgos técnicos

- **Cadena de dependencias**: la Entrega C espera a util_bbdd 8.0.0. La Entrega A no, y no debe bloquearse por ella.
- **Contrato**: 3.0.0 rompe `/engines` y los `params` de `POST/PATCH /connections`; solo los consume la SPA del mismo
  despliegue, pero una pestaña abierta durante el despliegue enviaría nombres viejos → 422 con
  `CONNECTION_PARAM_RENAMED` y el nombre nuevo (mensaje claro, no pérdida de datos).
- **ADR-006**: la migración Alembic no importa util_bbdd; el mapa se congela en la migración y un test lo compara.
- **ADR-003 (util_bbdd)**: los privilegios y variables nuevos se leen desde `metadata/facts.py` o los validadores
  por motor, nunca SQL de catálogo fuera de `metadata/` salvo el `SHOW`/`v$parameter` ya existente en los
  validadores.
- **Semánticas sin verificar**: `timeout` de SQL Server (P5), modos TLS de Oracle, valores por defecto de
  `max_allowed_packet`: marcados **PENDIENTE DE VERIFICAR**; se verifican en el código de util_bbdd y en el banco al
  inicio de U-14.2/U-14.4, no se asumen.
- **Readiness `purpose=bulk` y vista previa**: no se mezclan en esta ola (la vista previa ya tiene sus avisos); como
  mucho, un enlace al readiness desde la vista previa.

## Seguridad

- `kind` (`secret`, `host`, `path`, `blocked`) se conserva para cada parámetro canónico: la allowlist de hosts y la
  carpeta de ficheros siguen aplicando (`tls_ca`/`tls_cert`/`tls_key`, `oracle_client_path`, `jdbc_jar` → `path`;
  `dsn`, `jdbc_url` → `host`). Test: ningún parámetro del spec queda sin `kind` (falla cerrado como hoy).
- Retirar `options` de PostgreSQL elimina una vía de fijar parámetros de sesión arbitrarios desde el formulario
  (`-c …`); `query_timeout` cubre el caso legítimo.
- El readiness y la migración no registran valores (solo nombres de parámetro y códigos); `readiness_catalog` no
  toca la BD.
- W-15.2 cumple la regla 6: rol con `data.write`, conexión no `read_only`, vista previa que lo muestra,
  confirmación del alias y `accept_index_ddl`. Los `error_msg` de `index_results` pasan por
  `sanitize_error_message` (util_bbdd 7.1.0) antes de `result.json`.

## Accesibilidad (WCAG 2.2 AA)

- Grupos del formulario como `fieldset` con `legend`; `SegmentedControl` con etiqueta accesible; unidades dentro de
  la etiqueta o como `rightSection` con `aria-describedby`; los avisos nuevos con el mismo `Alert` con título; tests
  por rol y texto en es y en.

## Simplificaciones propuestas

- W-15.1 sin campos nuevos en el contrato (reutiliza `performance_hints`).
- W-15.2 solo por la vía de bloques (sin `ParallelOptions.disable_indexes`): una sola ruta y la atómica.
- No mantener alias de nombres viejos en tiempo de ejecución: una conversión explícita (`migrate_conn_params`) y un
  error claro, en lugar de dos nombres válidos durante toda la 8.x.
- La web deja de mantener `KNOWN_PARAMS` y `PRIMARY`: el spec de util_bbdd es la única fuente.

## Fuera de alcance

- Cambiar la imagen por defecto a ODBC (D13-6) y lector `calamine` (D13-5).
- Ajustar el servidor desde la web (`ALTER SYSTEM`, `SET GLOBAL`…): el readiness recomienda, no cambia nada.
- `unique_checks`/`foreign_key_checks` de sesión en MySQL o `TABLOCK` en SQL Server durante la carga: decisiones de
  util_bbdd, a medir en su banco si se plantean (no se proponen aquí).
- Multi-host de PostgreSQL (`target_session_attrs`).

## Veredicto: **GO_CONDICIONAL**

Condiciones: respuesta a D16-1 a D16-8. La Entrega A puede empezar en cuanto se aprueben D16-6 a D16-8; las Entregas
B y C necesitan D16-1 a D16-5 y una sesión propia en util_bbdd.

## 7. Decisiones para el usuario

| # | Decisión | Recomendación |
|---|---|---|
| D16-1 | Alcance de la ruptura en util_bbdd | **8.0.0 MAJOR** con vocabulario canónico y catálogo tipado (no un 7.3.0 que solo añada metadatos: dejaría P1/P2 vivos) |
| D16-2 | Nombres viejos | **Rechazados** con `CONNECTION_PARAM_RENAMED` + `migrate_conn_params`; sin alias en tiempo de ejecución |
| D16-3 | `options` de PostgreSQL y parámetros retirados en conexiones guardadas | **Retirar** `options` (sustituido por `query_timeout`) y descartar en la migración con informe previo por nombre |
| D16-4 | TLS unificado (`tls_mode`) | **Sí** en PostgreSQL, MySQL, MariaDB y SQL Server; Oracle con los modos que python-oracledb admita de verdad |
| D16-5 | API HTTP de la web | **3.0.0** (incompatible en `/engines` y `params`); textos de `label`/`help` según `Accept-Language` |
| D16-6 | Avisos de W-15.1 | `update_row_by_row` (aviso), `update_privilege_unverified` (info) y `update_openjson_unavailable` (aviso); sin aviso para `executemany` de Oracle/SQLite |
| D16-7 | W-15.2 con «Paralelo» | **Excluyentes** (la opción solo en la carga por bloques, atómica) |
| D16-8 | Oracle con la ejecución cortada por límite | `indexes.json` previo y DDL de reconstrucción **mostrado** en el resultado; la web no ejecuta la reparación |
