# Arquitectura

## Vista general

```mermaid
flowchart LR
    B[Navegador<br/>React SPA] -- HTTPS JSON + SSE<br/>cookie de sesión --> API
    subgraph web [Contenedor web]
      API[FastAPI<br/>/api + estáticos]
    end
    subgraph worker [Contenedor worker]
      W[Worker<br/>un subproceso por job]
    end
    API -- encola --> R[(runs en config.db)]
    W -- consume --> R
    API <--> C[(SQLite config.db<br/>volumen data)]
    W --> WS[/Volumen workspace/]
    API -- lee / descarga --> WS
    W -- util_bbdd --> DB[(BD de usuarios<br/>Oracle, PG, MSSQL…)]
```

- **Un origen**: la API sirve la SPA (`/`) y la API (`/api`); sin CORS. En producción va detrás de un proxy TLS
  ([Puesta en marcha](guides/puesta_en_marcha.md)).
- **Middleware HTTP** (`core/middleware.py`, ASGI): `request_id`, cabeceras de seguridad (CSP), rate limiting en
  memoria, línea de acceso JSON y métricas Prometheus (`/metrics`, opcional con *bearer*).
- **Una imagen**: `web` (uvicorn) y `worker` comparten imagen, volúmenes y secretos.
- **Contrato**: `openapi/openapi.json` genera `frontend/src/api/schema.d.ts`.

## Capas del backend

```mermaid
flowchart TB
    api[api/ routers] --> domain[domain/ servicios]
    domain --> db[db/ modelos y sesión]
    domain --> integ[integrations/util_bbdd/<br/>capa anticorrupción]
    jobs[jobs/ worker] --> domain
    jobs --> integ
    jobs --> ws[workspace/]
    integ --> lib[(util_bbdd<br/>versión fijada en backend/pyproject.toml)]
```

| Paquete | Responsabilidad | Fase |
|---|---|---|
| `core/` | Ajustes `UBW_*` y Docker secrets, logging JSON con `request_id`, errores RFC 9457, tokens de sesión y CSRF, middleware HTTP (cabeceras, rate limiting, métricas) | 0 → 10 |
| `db/` | Engine SQLite con PRAGMA, base declarativa, modelos (`users`, `sessions`, `audit_log`…), Alembic, copia y restauración (`backup.py`) | 0 → 10 |
| `api/` | `/api/health`, `/metrics` (Prometheus), `upload_guard.py` (rechaza una subida solo con sus cabeceras: sesión, CSRF y `Content-Length`); `api/v1/` con los routers de negocio (entre ellos `roles.py`, ADR-014, y `admin_run_limits.py`: `/api/v1/admin/run-limits`, ADR-017) | 0 → 10 |
| `integrations/util_bbdd/` | Único importador de util_bbdd: `catalog.py`, `isolated.py` (subproceso con timeout), `probe.py`, `metadata.py` (schemas, snapshot, DDL), `sql.py` (guardián `sqlglot`, solo lectura, queries nombradas), `audit_sink.py`, `progress.py` (progreso y cancelación cooperativa), una por operación (`documentation.py`, `compare.py`, `migrate.py` con `migrate_target.py` (destino: comprobar, aplicar y deshacer) y `databases.py` (listar y crear bases), `dump.py`, `bulk.py`), `table_filter.py` (filtro de tablas por patrones) y `excel_template.py` | 0 → 9 |
| `domain/` | `identity/` (usuarios, sesiones y auditoría; `roles.py` y `permissions.py`: roles con permisos de un catálogo, ADR-014; `transfer.py`: transferir lo de un usuario antes de borrarlo, ADR-013), `engines/`, `connections/`, `projects/`, `runs/` (cola, reglas de escritura en una BD destino, vistas previas y resultados, borrado por un admin, índice Markdown; `limits.py` y `limit_settings.py`: límites de tiempo por operación e inactividad, administrables, ADR-017; `health.py`: estado del worker para `/api/health`), `explorer/` (caché de metadatos, queries nombradas, SQL libre), `uploads/` (ficheros de carga validados), `templates/` (plantillas de documento y mapas de trazabilidad, ADR-011), `storage/` (ajustes administrables, purga por cuota, ADR-012) y `sorting.py` (orden de las listas por lista blanca) | 1 → 9 |
| `i18n/` | Idioma de los mensajes del backend (ADR-015): errores de la API y fallos de las ejecuciones como clave del catálogo (`i18n/catalog/*.py`) con parámetros, compuestos en el idioma de `Accept-Language` | — (2.1.0) |
| `cli.py` | `create-admin`, `rotate-secrets` (rotación Fernet), `backup`, `verify-backup` y `restore` | 1 → 10 |
| `jobs/` | Worker (`worker.py`), cola sobre `runs` (`queue.py`), subproceso por job (`runner.py`), contexto y `operations/` (`documentation`, `compare`, `migrate`, `dump`, `bulk` y `noop`) | 3 → 9 |
| `workspace/` | `layout.py`: carpetas por ejecución, rutas seguras, `run.json`, artefactos, ZIP en *streaming* | 3 |

## Frontend

```text
src/
  app/        # App, Providers (Mantine + TanStack Query), router, Layout, menú lateral (navigation.ts), 404, tema
  api/        # client.ts (openapi-fetch) + schema.d.ts (generado)
  features/   # una carpeta por funcionalidad: health, auth, engines, connections, explorer, projects, runs (con
              # documentation/, compare/, migrate/, dump/, bulk/, launch/, results/ y graphs/), bulk, templates,
              # storage, admin; runs/results/: secciones, visores y descargas comunes de resultados (ADR-016);
              # runs/graphs/: grafos de relaciones agrupados por tabla
  help/       # ayuda de la aplicación: panel (F1), centro de ayuda y primeros pasos; pages.ts carga
              # docs/help/{es,en}/*.md con import.meta.glob, cada página en su propio chunk
  i18n/       # es/ y en/, cada uno con core.json (inicial) y features.json (con la primera ruta lazy)
  components/ # UI compartida (DataTable, NameList y letras, ErrorAlert, NoPermission, estado de listas, formato de fechas)
  test/       # setup de Vitest, render y stub de la API por ruta
public/
  color-scheme.js  # script clásico del <head>: pinta el primer fotograma con el último tema (sin destello)
```

**Tema** (1.21.0): `Me.color_scheme` (`light`, `dark` o `auto`) se guarda en la cuenta con
`PATCH /api/v1/auth/me/preferences`. La SPA lo aplica con el gestor de Mantine sobre `localStorage['ubw-color-scheme']`,
que solo es la copia que lee `color-scheme.js` antes de que arranque React; al cargar, la cuenta manda. El script se
sirve desde el propio origen, así que la CSP de la SPA (`script-src 'self'`) no cambia. Los iframes de Markdown toman
el tema efectivo ([ADR-007](adr/ADR-007-sitio-html-aislado.md)).

## Configuración

| Variable | Por defecto (imagen) | Uso |
|---|---|---|
| `UBW_ENVIRONMENT` | `production` | `development`, `test` o `production`; `development` habilita `/api/docs` y `/api/openapi.json` y quita el prefijo `__Host-` de las cookies (HTTP local) |
| `UBW_DATA_DIR` | `/data` | `config.db` |
| `UBW_WORKSPACE_DIR` | `/workspace` | Salidas por ejecución |
| `UBW_STATIC_DIR` | `/app/static` | Build del frontend |
| `UBW_MERMAID_JS` | `/app/vendor/mermaid.min.js` | Mermaid que se incrusta en el informe HTML de comparación (sin él, los diagramas se ven como texto) y que se añade al ZIP de una documentación Markdown (sin él, el ZIP avisa con `X-UBW-Warning`) |
| `UBW_LOG_LEVEL` | `INFO` | Nivel de log |
| `UBW_SESSION_IDLE_MINUTES` | `60` | Caducidad de la sesión por inactividad; administrable (Sesiones)* |
| `UBW_SESSION_ABSOLUTE_HOURS` | `12` | Caducidad absoluta de la sesión (de las sesiones que se inicien); administrable (Sesiones)* |
| `UBW_LOGIN_MAX_ATTEMPTS` | `5` | Fallos seguidos que bloquean la cuenta; administrable (Sesiones)* (3–20) |
| `UBW_LOGIN_LOCKOUT_MINUTES` | `15` | Duración del bloqueo; administrable (Sesiones)* |
| `UBW_PASSWORD_MIN_LENGTH` | `12` | Longitud mínima de contraseña (máximo fijo: 128); administrable (Sesiones)* (desde 12) |
| Secret `ubw_app_secret_key` | — | Firma del token CSRF; **obligatorio** en producción (sin él la API no arranca) |
| `UBW_FILES_DIR` | `/data/files` | Única carpeta a la que pueden apuntar los parámetros de ruta (SQLite, JAR, certificados) |
| `UBW_ORACLE_CLIENT_DIR` | vacía | Carpeta del Instant Client de Oracle relativa a `UBW_FILES_DIR`; el *entrypoint* la pone en `LD_LIBRARY_PATH` (modo thick, imagen `WITH_ORACLE_THICK`) |
| `TMPDIR` | `/workspace/.tmp` | Lo fija el *entrypoint*: las subidas se reciben en el volumen workspace, no en el `/tmp` del contenedor |
| `UBW_CONNECTION_TEST_TIMEOUT` | `15` | Segundos máximos de una prueba o readiness (se mata el subproceso); administrable (Límites)* |
| `UBW_WORKER_CONCURRENCY` | `2` | Jobs simultáneos del worker; administrable (Límites)* (1–16) |
| `UBW_WORKER_POLL_SECONDS` | `1` | Sondeo de la cola y latido |
| `UBW_WORKER_START_METHOD` | `forkserver` | Cómo arranca cada job: `forkserver` (módulos precargados, 0,05 s) o `spawn` (intérprete nuevo, 2,5 s; vuelta atrás). Sin `forkserver` (Windows), `spawn` ([ADR-002](adr/ADR-002-ejecucion-de-jobs.md)) |
| `UBW_ISOLATED_START_METHOD` | `forkserver` | Cómo arranca la API cada tarea aislada (prueba de conexión, explorador): `forkserver` (util_bbdd precargada, 0,023 s) o `spawn` (0,35 s; vuelta atrás). Dentro de los jobs, siempre `spawn` ([ADR-002](adr/ADR-002-ejecucion-de-jobs.md)) |
| `UBW_JOB_TIMEOUT_SECONDS` | `3600` | Duración máxima de un job sin límite propio (ADR-017); administrable (Límites)* |
| `UBW_JOB_TIMEOUT_OVERRIDES` | `{}` | Duración máxima por operación en JSON (`{"relationship_graph": 43200}`); manda sobre la del catálogo (6 h para documentación, grafos, comparación, volcado y carga bulk); administrable (Límites)* |
| `UBW_JOB_IDLE_TIMEOUT_SECONDS` | `1800` | Segundos sin progreso tras los que se detiene el grafo de relaciones (`0` desactiva); administrable (Límites)* |
| `UBW_GRAPH_WORKERS` | `2` | Procesos de Graphviz (`dot`) simultáneos de cada grafo de relaciones de todas las tablas y de los diagramas de la documentación (`render_workers` de util_bbdd). Más procesos, menos tiempo y más CPU por ejecución; administrable (Límites)* |
| `UBW_JOB_MEMORY_LIMIT_MB` | `0` | Memoria máxima (RSS del job y de sus procesos hijos) tras la que el worker detiene un job (`job_memory_limit`); `0` sin tope. Lo mide el worker cada vuelta en Linux: no es un tope duro ([ADR-018](adr/ADR-018-ajustes-administrables-y-memoria-por-job.md)); administrable (Límites)* (0 o desde 256) |
| `UBW_MAX_QUEUED_PER_USER` | `5` | Ejecuciones en cola o en curso por usuario (429); administrable (Límites)* |
| `UBW_USER_QUOTA_MB` | `1024` | Espacio de workspace por usuario (`0` sin límite); administrable (Almacenamiento)* |
| `UBW_RUN_RETENTION_DAYS` | `30` | Purga de ejecuciones terminadas más antiguas (`0` desactiva); administrable (Almacenamiento)* |
| `UBW_RUN_RETENTION_PER_PROJECT` | `100` | Ejecuciones conservadas por proyecto (`0` desactiva); administrable (Almacenamiento)* |
| `UBW_QUOTA_PURGE` | `false` | Al llegar a la cuota, purgar las ejecuciones más antiguas del usuario; administrable (Almacenamiento)* |
| `UBW_QUOTA_PURGE_TARGET_PCT` | `80` | Porcentaje de la cuota hasta el que baja esa purga (10–95); administrable (Almacenamiento)* |
| `UBW_METADATA_TIMEOUT_SECONDS` | `120` | Lectura de schemas, snapshot o DDL; administrable (Límites)* |
| `UBW_QUERY_TIMEOUT_SECONDS` | `30` | Queries nombradas y SQL libre; administrable (Límites)* |
| `UBW_QUERY_MAX_ROWS` | `1000` | Filas máximas de una consulta (máx. 10 000); administrable (Límites)* |
| `UBW_UPLOAD_MAX_MB` | `50` | Tamaño máximo de un fichero de carga bulk (máx. 2048); administrable (Almacenamiento)* |
| `UBW_UPLOAD_MAX_UNCOMPRESSED_MB` | `300` | Tamaño descomprimido máximo de un `.xlsx`; administrable (Almacenamiento)* |
| `UBW_UPLOAD_RETENTION_DAYS` | `7` | Purga de ficheros subidos sin uso (`0` desactiva); administrable (Almacenamiento)* |
| `UBW_BULK_MAX_ROWS` | `1000000` | Filas máximas de un fichero de carga; administrable (Almacenamiento)* |
| `UBW_TEMPLATE_MAX_MB` | `10` | Tamaño máximo de una plantilla de documento Word o Excel; administrable (Almacenamiento)* |
| `UBW_TEMPLATES_PER_SCOPE` | `20` | Plantillas como máximo en el catálogo global y en cada proyecto; administrable (Almacenamiento)* |
| `UBW_RATE_LIMIT_*` | ver [despliegue](guides/deployment.md#cabeceras-y-rate-limiting) | Límites por sesión, por IP sin sesión, login y subidas |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Proxies de confianza para `X-Forwarded-*` (uvicorn) |
| Secret `ubw_metrics_token` | — | Activa `/metrics` con *bearer* (opcional) |
| Secret `ubw_fernet_keys` | — | Cifrado de conexiones (ADR-004); **obligatorio** en producción |

Decisiones: [ADR-001](adr/ADR-001-stack-y-proyecto-aparte.md) ·
[ADR-002](adr/ADR-002-ejecucion-de-jobs.md) · [ADR-003](adr/ADR-003-autenticacion-sesiones.md) ·
[ADR-004](adr/ADR-004-cifrado-secretos.md) · [ADR-005](adr/ADR-005-workspace-y-ejecuciones.md) ·
[ADR-006](adr/ADR-006-integracion-util-bbdd.md) · [ADR-007](adr/ADR-007-sitio-html-aislado.md) ·
[ADR-008](adr/ADR-008-aplicar-migraciones.md) · [ADR-009](adr/ADR-009-volcado-de-datos.md) ·
[ADR-010](adr/ADR-010-carga-bulk.md) · [ADR-011](adr/ADR-011-plantillas-de-documento.md) ·
[ADR-012](adr/ADR-012-almacenamiento-administrable.md) · [ADR-013](adr/ADR-013-borrado-de-usuarios.md) · [ADR-014](adr/ADR-014-roles-y-permisos.md) ·
[ADR-015](adr/ADR-015-idioma-de-los-mensajes-de-la-api.md) ·
[ADR-016](adr/ADR-016-pantallas-de-resultados.md) · [ADR-017](adr/ADR-017-limites-de-tiempo-de-los-jobs.md) ·
[ADR-018](adr/ADR-018-ajustes-administrables-y-memoria-por-job.md).

\* *Administrable*: la variable es el valor por defecto; un admin puede cambiarlo sin reiniciar en la pantalla que se
indica (*Administración → Almacenamiento*, *Límites de las ejecuciones* o *Sesiones*), y entonces manda el de la web
hasta que lo restablezca. El rango de la web puede ser más estrecho que el de la variable
([ADR-012](adr/ADR-012-almacenamiento-administrable.md), [ADR-018](adr/ADR-018-ajustes-administrables-y-memoria-por-job.md)).
`UBW_WEB_MEM_LIMIT` y `UBW_WORKER_MEM_LIMIT` (topes de memoria de los contenedores en Compose) no son administrables:
los aplica Docker al crear el contenedor.
