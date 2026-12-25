# ROADMAP — util_bbdd_web

Plan por fases para exponer toda la funcionalidad de util_bbdd 4.0.0 en una aplicación web multiusuario. Cada fase
se implementa con `/phase <n>` (prompt `phase_implementation`) y se cierra con una versión MINOR (`0.<n+1>.0`).

Versión actual: **3.18.10** (util_bbdd 10.5.0).

Orden: de **solo lectura** a **escritura en BD**, para que los controles (roles, `read_only`, confirmaciones,
auditoría) estén probados antes de las operaciones destructivas.

| Fase | Nombre | Versión | Estado |
|---|---|---|---|
| 0 | Fundaciones | 0.1.0 | ✅ Cerrada (2026-10-19) |
| 1 | Identidad y multiusuario | 0.2.0 | ✅ Cerrada (2026-10-20) |
| 2 | Catálogo de motores y conexiones | 0.3.0 | ✅ Cerrada (2026-10-20) |
| 3 | Proyectos y motor de ejecuciones | 0.4.0 | ✅ Cerrada (2026-10-22) |
| 4 | Explorador de metadatos | 0.5.0 | ✅ Cerrada (2026-10-22) |
| 5 | Documentación y grafos | 0.6.0 | ✅ Cerrada (2026-10-22) |
| 6 | Comparación de esquemas | 0.7.0 | ✅ Cerrada (2026-10-22) |
| 7 | Migración DDL | 0.8.0 | ✅ Cerrada (2026-10-22) |
| 8 | Volcado de datos | 0.9.0 | ✅ Cerrada (2026-10-23) |
| 9 | Carga bulk | 0.10.0 | ✅ Cerrada (2026-10-23) |
| 10 | Endurecimiento y release | 1.0.0 | ✅ Cerrada (2026-10-23) |

**DoD común a todas las fases**: comandos de desarrollo en verde (backend y frontend), OpenAPI exportado y cliente
regenerado, migración Alembic con `downgrade`, tests de autorización (401/404), imagen construida y `/api/health`
200, CHANGELOG, documentación de usuario de lo implementado y `TRACEABILITY.md` de la sesión.

---

## Fase 0 — Fundaciones ✅

- Estructura backend (FastAPI) y frontend (Vite + React + TS), capa anticorrupción con util_bbdd.
- `/api/health`, errores RFC 9457, logging JSON, SQLite con WAL, Alembic (revisión vacía `0001`).
- Docker multi-stage (`runtime`, `backend-dev`), compose con `web` y `worker` (perfil), secretos, endurecimiento.
- Cliente OpenAPI generado, layout con navegación por fases, i18n en español.
- CI (backend, frontend, imagen + health), Dependabot con *cooldown* de 14 días.
- Configuración IA (Claude Code + Copilot), ADR-001…006, este ROADMAP y `UTIL_BBDD_GAPS.md`.

## Fase 1 — Identidad y multiusuario ✅

**Historias**

- Como admin, creo, desactivo y reactivo usuarios y asigno el rol `admin` o `user`.
- Como usuario, inicio y cierro sesión, y cambio mi contraseña.
- Como admin, veo y revoco sesiones activas, y consulto el registro de auditoría.

**Backend**: modelos `users`, `sessions`, `audit_log`; `pwdlib[argon2]`; cookie de sesión + CSRF (ADR-003);
bloqueo por intentos; comando `python -m app.cli create-admin`; dependencia `current_user` / `require_admin`.
**Endpoints**: `POST /api/v1/auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/password`,
`/api/v1/users` (CRUD admin), `/api/v1/sessions` (admin), `GET /api/v1/audit` (admin).
**Frontend**: pantalla de login, guardas de ruta, menú de usuario, administración de usuarios y sesiones.
**Tests**: hash y verificación, bloqueo, CSRF obligatorio, cookie con flags, IDOR, E2E de login.

## Fase 2 — Catálogo de motores y conexiones ✅

**Historias**

- Veo la ficha de cada motor: nombre, descripción, rango de versiones, puerto por defecto, drivers (y si están
  instalados), características, soporte async, operaciones disponibles (p. ej. migración) y parámetros de conexión.
- Creo conexiones con un formulario generado desde los `connection_params` del motor, las pruebo y veo su informe
  de readiness.
- Como admin, creo conexiones compartidas (otros las usan sin ver el secreto) y gestiono la allowlist de destinos.

**util_bbdd**: `SyncDatabaseManager.get_supported_db_types()`, `get_db_type_info_static(db_type)`,
`database_types.json` (vía la capa anticorrupción), `core.capabilities.is_async_supported`,
`connection.build_conn_params`, `get_database_info()`, `get_engine_readiness()`.
**Backend**: modelo `connections` con `secret_enc` (Fernet, ADR-004), `visibility`, `read_only`; allowlist; prueba
de conexión en el worker o con timeout corto; saneado de errores.
**Endpoints**: `GET /api/v1/engines`, `GET /engines/{db_type}`, `/api/v1/connections` (CRUD),
`POST /connections/{id}/test`, `GET /connections/{id}/readiness`, `/api/v1/admin/allowlist`.
**Frontend**: catálogo de motores con matriz de capacidades, formulario dinámico (RHF + Zod generado), detalle de
conexión con prueba y readiness.
**Mejora incluida**: matriz de capacidades por motor y operación construida en la capa anticorrupción (GAPS G4/G5).

## Fase 3 — Proyectos y motor de ejecuciones ✅

**Historias**

- Creo proyectos, invito miembros (`owner`/`editor`/`viewer`) y asocio conexiones con alias (`origen`, `destino`).
- Lanzo una ejecución y sigo su progreso; la cancelo.
- Veo el historial de ejecuciones del proyecto **agrupado por ejecución** (operación, usuario, estado, duración,
  artefactos), filtro y busco; abro cada artefacto (vista previa HTML/Markdown/SVG/SQL) y descargo el ZIP.
- Relanzo una ejecución con los mismos parámetros.

**Backend**: `projects`, `project_members`, `project_connections`, `runs`, `artifacts`; cola de jobs y worker con un
subproceso por job (ADR-002); SSE `GET /api/v1/runs/{id}/events`; workspace (ADR-005) con `run.json`, `run.log`,
`outputs/<formato>/`; `RunAuditSink` (implementa `util_bbdd.audit.AuditSink`); retención y cuotas.
Job de prueba `noop` para validar el motor antes de las operaciones reales.
**Frontend**: lista y detalle de proyecto, miembros, conexiones del proyecto, historial de ejecuciones, detalle de
ejecución con progreso en vivo (`aria-live`), navegador de artefactos con vistas previas en `iframe sandbox`.

## Fase 4 — Explorador de metadatos ✅

**util_bbdd**: `get_schema_metadata(schema, *, kinds, tables) -> SchemaSnapshot`, `metadata_source`,
`metadata/ddl.py`, `get_available_queries()`, `execute_query_many/one()`, `execute_custom_many/one()`.
**Funcionalidad**: árbol schema → tablas/vistas/rutinas; detalle de tabla (columnas, claves, índices, FK, DDL);
ejecutor de queries nombradas; SQL libre solo para rol autorizado, sobre conexión `read_only`, con timeout y límite
de filas; caché del snapshot por conexión con invalidación manual.

## Fase 5 — Documentación y grafos ✅

**util_bbdd**: `DatabaseDocumentation(db_manager, directorio_salida, fichero_salida=…, imprimir, formatos,
batch_window_seconds=0).generate()`; `GraphvizRelationshipGraphExt` (`generate_graphviz_graph_paginated_ext`,
`generate_all_tables_graphs_ext`).
**Funcionalidad**: ejecución `documentation` (Word/Excel/HTML, opciones de `imprimir`), ejecución
`relationship_graph` (tabla o todas, profundidad, dirección, columnas, SVG/PNG); sitio HTML navegable aislado
(ADR-007), descargas y galería de grafos en la web.

## Fase 6 — Comparación de esquemas ✅

**util_bbdd**: `SchemaComparator().compare(source: Inspector, target: Inspector, *, source_schema, target_schema,
include_tables, include_views, include_indices, include_foreign_keys, include_comments, include_routines)` →
`SchemaDiff`; `SchemaDiffReporter(...).render(diff, output_dir, format)` / `render_all`.
**Funcionalidad**: ejecución `compare` entre dos conexiones o schemas; visor del diff navegable; descargas SQL,
HTML, Word, Excel y Markdown. **Mejora opcional** (incluida): comparar dos ejecuciones `compare` en fechas distintas
(nuevas, resueltas y persistentes).

## Fase 7 — Migración DDL ✅

**util_bbdd**: `MigrationPlanner(source_engine, target_engine, charset, collation, number_fallback, engine,
int_display_width, sql_server_collation, pg_schema, oracle_identity_mode, view_strategy).plan(connection, schema)`
→ `MigrationPlan` (`emit_ddl()`, `emit_statements()`, `warnings`, `execute(target_connection, *, audit_sink)`).
**Funcionalidad**: ejecución `migrate_plan` (scripts por motor destino + avisos); visor del plan; ejecución separada
`migrate_apply` con doble confirmación, conexión destino no `read_only` y rol autorizado. Solo combinaciones
soportadas (oracle, mariadb, mysql, sqlserver, postgresql; origen ≠ destino). Hecho según ADR-008: permiso
`can_apply_ddl` + owner, modo seco obligatorio (hash del plan, conflictos, vistas y FK entre tipos distintos).

## Fase 8 — Volcado de datos ✅

**util_bbdd**: `DumpOrchestrator(DumpConfig(source_engine, target_engine, source_schema, target_schema, tables,
chunk_size, output_dir, truncate_target, manage_indexes, max_parallel_tables, on_error, audit_sink, …)).run()` →
`DumpResult` (`report`, `load_order`, `cycles_detected`, `table_results`…).
**Funcionalidad**: vista previa del orden de carga por FK y ciclos (modo seco); ejecución `dump` con confirmación;
informe Excel y resumen por tabla. `truncate_target` desactivado por defecto en la UI. Hecho según ADR-009: permiso
`can_write_data` + owner, vista previa obligatoria (60 min, misma estructura), «VACIAR» para vaciar, rechazos
aislados; además, bundle repartido (vendors y traducciones de pantallas en chunks propios).

## Fase 9 — Carga bulk ✅

**util_bbdd**: `BulkCrud(engine, *, batch, audit, rejects, execution, parallel)` con
`bulk_insert/update/delete_from_df` y `_from_chunks`, `maintenance_scope(...)`, `parallel_plan(...)`.
**Funcionalidad**: subida CSV/Excel validada (tamaño, tipo, columnas), mapeo de columnas, vista previa,
insert/update/delete con plan paralelo, SQL generado como artefacto, rechazos y auditoría. Hecho según ADR-010:
subidas `multipart` con contenido verificado, vista previa con filas afectadas y SQL (`generar_sql=True`, G35),
permiso `can_write_data` + owner, confirmación del alias y, en update/delete, de las filas afectadas; paralelo
opcional con aceptación de que no es atómico (G36).

## Fase 10 — Endurecimiento y release 1.0 ✅

- Revisión OWASP ASVS nivel 2 (`/security-review` completo) y remediación.
- Cabeceras de seguridad, rate limiting de login y API, métricas Prometheus, logs JSON con `request_id`.
- Backup y restauración de `config.db` (`sqlite3 .backup`) y del workspace; guía de despliegue tras proxy TLS.
- E2E de todos los flujos; prueba de carga básica; imagen variante HSQLDB/ODBC verificada.
- Publicación de util_bbdd en un índice privado o GitHub Releases y retirada del wheel vendorizado (ADR-006).

Hecho: informe [ASVS L2](../security/ASVS_L2.md) con remediación (cookies `__Host-`, contraseñas comunes, CSP y
cabeceras, OpenAPI oculto en producción, dependencias con CVE), rate limiting propio en memoria, `/metrics` con
*bearer*, logs JSON con `request_id`, `app.cli backup|verify-backup|restore`, guía tras proxy TLS (nginx, Caddy),
E2E de miembros, seguridad y CSP en toda la suite, `scripts/load_test.py`, variantes HSQLDB/ODBC verificadas y
wheel de util_bbdd 4.0.0 en la release `v4.0.0` con hash en `uv.lock`.

## Después de la 1.0: huecos de util_bbdd ✅

Resolver en util_bbdd los huecos de [UTIL_BBDD_GAPS.md](UTIL_BBDD_GAPS.md) y retirar los rodeos de la web, por
tipo de ejecución y en paralelo en los dos repositorios: [UTIL_BBDD_GAPS_PLAN.md](UTIL_BBDD_GAPS_PLAN.md).
Con util_bbdd 9.3.0 no queda ningún hueco abierto (la 9.3.0 no abre ninguno): G83 (valor por defecto del driver ODBC) se resolvió en la 9.0.1 y
la web retiró su rodeo, G84-G89 (rendimiento y tipos) en la 9.1.0 y G90-G93 (tipos hacia Oracle y `ENUM`) en la 9.2.0; G16, G69 y G70 son informativos (la web mantiene su bloqueo o su defensa) y G7 se cerró el 2026-12-16 (no es deuda).

## Después de la 1.0: documentación Markdown ✅

Formato **Markdown** de util_bbdd 5.3.0 en la operación `documentation` (1.11.0; sesión
`.ai/sessions/2026-11-06-doc-markdown/`): carpeta completa en `outputs/markdown/documentacion/`, Mermaid local
(`UBW_MERMAID_JS`), mapa de trazabilidad como plantilla `trace` (ADR-011) y cambios respecto de una documentación
anterior en el visor de diferencias. Guía: [documentacion.md](../guides/documentacion.md#documentación-markdown). No es
un hueco de API: es capacidad nueva. G49 (validador público del mapa) se resolvió en util_bbdd 5.7.0 y la web 1.18.0.

## Después de la 1.0: salida de la documentación por formato ✅

Detalle de una documentación con una tarjeta por formato (Word, Excel, HTML, Markdown), ZIP por formato
(`GET /runs/{id}/archive?format=`), avisos por formato, vista previa solo de las páginas `.md` y visor Markdown con
árbol, buscador y navegación entre páginas (1.12.0; sesión `.ai/sessions/2026-11-06-doc-output-cards/`; enmienda de
ADR-007). G50 (`mermaid.min.js` copiado en cada run) y G51 (índice de páginas de la documentación) se resolvieron
en util_bbdd 5.4.0 y la web 1.13.0 (ola 11: Mermaid añadido al ZIP, árbol con nombres reales).
Guía: [documentacion.md](../guides/documentacion.md#resultados-una-tarjeta-por-formato).

## Después de la 1.0: explorador, eliminación de ejecuciones y listas ✅

Explorador a toda altura con scroll en cada pestaña (el DDL largo salía cortado) y «Copiar DDL»; *Administración →
Ejecuciones de todos* para eliminar ejecuciones (fila y ficheros), una o todas las de un proyecto, con confirmación;
y todas las listas con orden por columna, 25 filas por página y búsqueda (1.14.0; sesión
`.ai/sessions/2026-11-06-explorer-runs-lists/`).

## Después de la 1.0: filtro de tablas y enlaces del visor Markdown ✅

util_bbdd 5.5.0: filtro de tablas y vistas con patrones (*Incluir*, *Excluir*, *Listar la frontera*) y **Probar
patrones** antes de lanzar, `README.md` de la salida Markdown con su aviso en la tarjeta, enlaces del visor Markdown
bajo la CSP de la SPA (puente autorizado por hash, enmienda de ADR-007) y documentación a todo el ancho (1.15.0;
sesión `.ai/sessions/2026-11-12-doc-filtro-csp/`; G52–G54).

## Después de la 1.0: `zensical.toml` en la documentación Markdown ✅

util_bbdd 5.6.0: la carpeta Markdown trae `zensical.toml` en lugar de `mkdocs.yml` y el grupo `docs` pide
`zensical>=0.1.1,<0.2` (1.16.0; sesión `.ai/sessions/2026-11-13-zensical-toml/`; G55).

## Después de la 1.0: DDL con resaltado SQL y «Copiar» ✅

DDL con resaltado SQL en el visor Markdown (con **Copiar** en cada bloque, dentro del iframe aislado), en el
explorador y en la vista previa de los scripts `.sql` (con **Copiar SQL**); E2E de la CSP y de Almacenamiento al día y
`exclude-newer` adelantado (1.17.0; sesión `.ai/sessions/2026-11-13-ddl-resaltado/`; enmienda de ADR-007).

## Después de la 1.0: util_bbdd 5.8.0 y mapa de trazabilidad validado al subirlo ✅

El mapa de trazabilidad se valida al subirlo con `validate_trace_map` (G49); util_bbdd 5.8.0 pone el nombre antes que
el tipo en los diagramas Mermaid y elige el driver ODBC de SQL Server más reciente (1.18.0; sesión
`.ai/sessions/2026-11-13-util-bbdd-5-8/`).

## Después de la 1.0: filtro de tablas en la migración DDL y el volcado ✅

util_bbdd 5.9.0: filtro de tablas («Incluir», «Excluir», «Probar patrones») en el plan de migración DDL y en la vista
previa del volcado (1.19.0; sesión `.ai/sessions/2026-11-16-filtro-tablas/`; G56/G57).

## Después de la 1.0: ventana «Lanzar ejecución» y menú lateral agrupado ✅

Ventana «Lanzar ejecución» ancha con tarjetas por operación y lista agrupada por intención, y menú lateral agrupado
con iconos (1.20.0; sesión `.ai/sessions/2026-11-17-lanzar-menu/`).

## Después de la 1.0: tema claro, oscuro o del sistema ✅

Tema guardado en la cuenta (`Me.color_scheme`, `PATCH /api/v1/auth/me/preferences`, migración 0012 sin recrear
`users`), sin destello al cargar, con el visor Markdown, las vistas previas y los diagramas Mermaid en el tema
(1.21.0; sesión `.ai/sessions/2026-11-23-tema-color/`; enmienda de ADR-007).

## Después de la 1.0: borrado y transferencia de usuarios ✅

Eliminar un usuario sin dependencias (`DELETE /api/v1/users/{id}`) y, antes, transferir a otro lo que lo impide:
proyectos creados (con su carpeta), propiedad y conexiones en uso (`POST /api/v1/users/{id}/transfer`, con diario
recuperable por el worker) (1.22.0; sesiones `.ai/sessions/2026-11-24-usuarios-borrado/` y
`.ai/sessions/2026-11-24-usuarios-transferencia/`; [ADR-013](../adr/ADR-013-borrado-de-usuarios.md) y enmienda de
ADR-005).

## Después de la 1.0: roles y permisos ✅

Roles con permisos de un catálogo en *Administración → Roles* (`/api/v1/roles`), menú y rutas por permiso y sin
escalada, e idioma de la interfaz español/inglés por usuario (2.0.0, API incompatible; sesión
`.ai/sessions/2026-11-25-roles-idioma/`; [ADR-014](../adr/ADR-014-roles-y-permisos.md)). Antes, en la 1.24.0, el
parámetro **Idioma** de los documentos e informes (util_bbdd 5.10.0; sesión `.ai/sessions/2026-11-25-idioma-salida/`).

## Después de la 1.0: mensajes de la API en español e inglés ✅

Errores de la API, 422 y fallos de las ejecuciones en el idioma de `Accept-Language`, con `code` estable y catálogo en
`backend/app/i18n/` (2.1.0; sesión `.ai/sessions/2026-11-26-errores-idioma/`;
[ADR-015](../adr/ADR-015-idioma-de-los-mensajes-de-la-api.md)).

## Después de la 1.0: pantallas de resultados, límites de tiempo y ayuda ✅

Sesión `.ai/sessions/2026-11-29-ejecuciones-resultados/`, por entregas:

- E1: base común de las pantallas de resultados (`features/runs/results/`, artefactos promovidos, vistas previas
  JSON) (2.4.0; [ADR-016](../adr/ADR-016-pantallas-de-resultados.md)).
- E2: límite de tiempo por operación y por inactividad, configurable en *Administración → Límites de las ejecuciones*
  (`/api/v1/admin/run-limits`) (2.5.0; [ADR-017](../adr/ADR-017-limites-de-tiempo-de-los-jobs.md)).
- E3: pantallas con muchas tablas (plan agrupado y en lista-detalle, volcado filtrable con CSV, comparación y grafos
  en lista-detalle) (2.6.0).
- E4: ayuda de la aplicación en español e inglés, con el contenido en `docs/help/` (2.7.0).
- E5 y E6 con util_bbdd 6.0.0: tipos de datos en el plan de migración (G59) y filtro y paralelismo de los grafos
  (G60, G61, `UBW_GRAPH_WORKERS`) (2.8.0).

## Después de la 1.0: rendimiento de la carga bulk ✅

Medido por fases en los 5 motores del bench y SQLite: Excel leído una vez, INSERT sin recuento de coincidencias y
avisos de rendimiento en la vista previa (2.14.0; sesión `.ai/sessions/2026-12-11-rendimiento-carga/`); util_bbdd
7.2.1, aviso del UPDATE fila a fila y opción de desactivar los índices secundarios (2.15.0; sesión
`.ai/sessions/2026-12-12-parametros-readiness/`); Excel con calamine y opción «Comprobar el recuento del destino»
(3.1.0; sesión `.ai/sessions/2026-12-15-rendimiento-excel-recuentos/`). Enmiendas de ADR-010.

## Después de la 1.0: parámetros de conexión de util_bbdd 8 y readiness ✅

util_bbdd 8.0.0: parámetros de conexión con nombres comunes entre motores (migración `0018` de las conexiones
guardadas), formulario por grupos con las reglas de util_bbdd y readiness en el idioma del usuario, por categoría y
propósito, con «Preparar la base de datos» en la ficha del motor (3.0.0, API incompatible; sesión
`.ai/sessions/2026-12-15-util-bbdd-8/`; G77–G82). Oracle con ruta del cliente y sin modo vuelve a `thick` con la
migración `0019` (3.0.1; sesión `.ai/sessions/2026-12-15-hotfix-oracle-client-mode/`).

## Después de la 1.0: util_bbdd 8.0.1 y 8.1.0 ✅

Plan de pendientes (sesión `.ai/sessions/2026-12-15-plan-pendientes/`): borradas de una carga sin recuento (3.1.1),
util_bbdd 8.0.1 y G7 cerrado (3.1.2), y util_bbdd 8.1.0 con `query_timeout`/`lock_timeout` en MySQL y MariaDB,
`tls_ca` de Oracle (modo thin) y el recuento de Oracle de G73 (3.2.0; sesión
`.ai/sessions/2026-12-16-b5-util-bbdd-8.1.0-web-3.2.0/`).

## Mejoras opcionales (fuera de fase, decidir al planificar)

Planificadas (PLAN + AUDIT_PLAN aprobados, `GO_CONDICIONAL`) en `.ai/sessions/2026-12-22-mejoras-opcionales/`, en
este orden: `RATE_LIMIT_*` administrable (tras la sesión `2026-12-22-ajustes-web`), plantillas de ejecución
(«Ejecuciones guardadas»), notificaciones, ejecuciones programadas y tokens de API personales.

- ~~Plantillas de ejecución por proyecto.~~ Hecho (M2): «Ejecuciones guardadas» del proyecto, sin escrituras en destino.
- ~~Ejecuciones programadas.~~ Hecho (M3): sobre las ejecuciones guardadas, cada día, semana o mes; cron libre, si se
  pide.
- ~~Tokens de API personales para lanzar ejecuciones desde CI.~~ Hecho (M4, ADR-003 enmendado): lectura y lanzamiento de
  ejecuciones, sin escrituras en destino.
- ~~Notificaciones al terminar una ejecución larga.~~ Hecho (M5): campana dentro de la aplicación, preferencia por usuario.
- ~~`RATE_LIMIT_*` administrable desde la web.~~ Hecho (M6, ADR-018 enmendado).
- Migración de `config.db` a PostgreSQL si crece la concurrencia (solo URL de SQLAlchemy + Alembic).

Descartada (2026-12-22, D-13): sitio de la documentación Markdown construido con `zensical build` y servido por URL
firmada. Con la CSP de ADR-007 (origen opaco, `connect-src 'none'`) la búsqueda del tema no funciona, y hacerla
funcionar exige `connect-src 'self'` y `Access-Control-Allow-Origin: null`, el relajamiento que ADR-007 evita. El
visor Markdown de la SPA ya tiene árbol, buscador y navegación, y el ZIP se publica fuera con `zensical build`.
