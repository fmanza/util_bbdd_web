# Ajustes administrables ampliados y tope de memoria por job — PLAN + AUDIT_PLAN

Sesión `2026-12-22-ajustes-web` (web, `feat(backend,frontend)`, prompt `new_feature`). Esta sesión se detiene tras
AUDIT_PLAN.

## PLAN

### Objetivo

Que toda variable `UBW_*` que regule el **uso** de la aplicación (capacidad, límites, política) sea administrable desde
la web con el mecanismo ya existente: la variable es el valor por defecto, un admin la sobrescribe, se guarda en
`app_settings` y se aplica sin reiniciar. Las que no pueden serlo quedan documentadas con su motivo. Como sustituto
administrable de `UBW_WORKER_MEM_LIMIT`, un **tope de memoria por job**.

### Hechos verificados (código en `develop`, 2026-12-22)

| Hecho | Fuente | Consecuencia |
|---|---|---|
| `UBW_WEB_MEM_LIMIT` y `UBW_WORKER_MEM_LIMIT` son sustituciones de Compose (`mem_limit`); no están en `Settings` (`extra="ignore"`) y el daemon de Docker las aplica al crear el contenedor | `docker-compose.yml:57,67`, `core/config.py:76` | No son administrables sin dar a la app el socket de Docker (root en el host); quedan como tope duro de infraestructura |
| `setrlimit` como tope de memoria rompe numpy/pyarrow (OpenBLAS aborta; *segfault* con 2 GB) | S-4 de `2026-12-22-security-parquet-paginas/NOTAS.md` | El tope por job no puede ser `RLIMIT_AS`/`RLIMIT_DATA`: tiene que ser supervisión del worker |
| El worker ya supervisa a cada hijo en `_enforce_limits` (máximo e inactividad) con límites efectivos releídos cada `LIMITS_REFRESH` = 10 s | `jobs/worker.py:52,230-260` | El tope de memoria encaja como un tercer motivo de parada, con el mismo patrón |
| Patrón de ajustes administrables: rangos con `TypeAdapter`, `overrides()` ignora filas fuera de rango, `effective_*()` = `Settings.model_copy(update=…)` | `domain/storage/settings.py`, `domain/runs/limit_settings.py` | Se repite el patrón; sin migración (`app_settings` es clave/valor JSON) |
| `AppSetting` documenta «solo admite las claves de `domain/storage/settings.py`» | `db/models.py:451-453` | Docstring obsoleta ya hoy (también guarda los límites de ADR-017); se actualiza |
| `worker_concurrency` se lee en cada `claim()` desde `self.settings` | `jobs/worker.py:294` | Administrable leyendo los límites efectivos cacheados; bajar el valor no corta jobs en curso, solo deja de reclamar |
| `max_queued_per_user` se comprueba en `runs/service.py:280`, donde ya se calculan los ajustes efectivos (línea 236) | `domain/runs/service.py` | Cambio de una línea de origen |
| `graph_workers` se lee con `get_settings()` dentro del job, no del contexto (que ya recibe ajustes efectivos) | `jobs/operations/documentation.py:251,345`, `jobs/runner.py:212` | Hay que leerlo del contexto del job |
| `query_timeout_seconds`, `query_max_rows`, `metadata_timeout_seconds`, `connection_test_timeout` se leen del `settings` que reciben los servicios del explorador y de conexiones | `domain/explorer/sql.py:52,117,292`, `explorer/metadata.py`, `connections/service.py:427,475`, `jobs/context.py:114` | Basta con que los routers pasen ajustes efectivos |
| `template_max_mb` se usa en la guarda de subida (`upload_guard.py:78`), el router (`templates.py:64`) y el servicio; `templates_per_scope` en `templates/service.py:112` | — | Igual que `upload_max_mb`, que ya es administrable |
| Política de sesión: `session_idle_minutes` (sesión y caducidad del token del sitio HTML, `runs.py:163`), `session_absolute_hours` (`expires_at` al crear la sesión y `max_age` de la cookie, `deps.py:143`), `login_*` (`auth.py:74-85`), `password_min_length` (`auth.py:143`, `users.py:183,251`) | — | Técnicamente administrables; el cambio de la caducidad absoluta solo afecta a sesiones nuevas |
| Rate limiting: las reglas se crean al construir el middleware y se evalúan en cada petición | `core/middleware.py:108-110,161` | Hacerlas administrables exige recargar reglas en caliente en la ruta más caliente de la API (ver D-5) |

### Clasificación de las variables `UBW_*`

| Grupo | Variables | Estado tras este cambio |
|---|---|---|
| Ya administrables | `USER_QUOTA_MB`, `QUOTA_PURGE`, `QUOTA_PURGE_TARGET_PCT`, `RUN_RETENTION_DAYS`, `RUN_RETENTION_PER_PROJECT`, `UPLOAD_RETENTION_DAYS`, `UPLOAD_MAX_MB`, `UPLOAD_MAX_UNCOMPRESSED_MB`, `BULK_MAX_ROWS`, `JOB_TIMEOUT_SECONDS`, `JOB_IDLE_TIMEOUT_SECONDS`, `JOB_TIMEOUT_OVERRIDES` | Sin cambios |
| A. Capacidad de las ejecuciones | `WORKER_CONCURRENCY`, `MAX_QUEUED_PER_USER`, `GRAPH_WORKERS`, `JOB_MEMORY_LIMIT_MB` (**nueva**) | Administrables (`runs.admin`) |
| B. Explorador y conexiones | `QUERY_TIMEOUT_SECONDS`, `QUERY_MAX_ROWS`, `METADATA_TIMEOUT_SECONDS`, `CONNECTION_TEST_TIMEOUT` | Administrables (`runs.admin`, D-2) |
| C. Plantillas | `TEMPLATE_MAX_MB`, `TEMPLATES_PER_SCOPE` | Administrables (`storage.manage`) |
| D. Política de sesión y contraseñas | `SESSION_IDLE_MINUTES`, `SESSION_ABSOLUTE_HOURS`, `LOGIN_MAX_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES`, `PASSWORD_MIN_LENGTH` | Administrables (`sessions.manage`) si se aprueba D-4 |
| Excluidas: infraestructura de Compose | `TAG`, `PORT`, `WEB_MEM_LIMIT`, `WORKER_MEM_LIMIT`, `FORWARDED_ALLOW_IPS` | Las lee Docker o uvicorn antes de que exista la app |
| Excluidas: arranque y rutas | `ENVIRONMENT`, `DATA_DIR`, `WORKSPACE_DIR`, `STATIC_DIR`, `FILES_DIR`, `ORACLE_CLIENT_DIR`, `MERMAID_JS`, `LOG_LEVEL`, `WORKER_START_METHOD`, `ISOLATED_START_METHOD`, `WORKER_POLL_SECONDS` | Se fijan al arrancar el proceso; varias son frontera de seguridad (`FILES_DIR`) |
| Excluidas: secretos | `APP_SECRET_KEY`, `FERNET_KEYS`, `METRICS_TOKEN` | Regla no negociable 5 (Docker secrets, nunca en SQLite) |
| Excluidas en esta iteración | `RATE_LIMIT_*` | D-5 |

### Diseño

**1. Registro común de ajustes efectivos.** Nuevo `backend/app/domain/admin_settings.py`: `effective(db, settings)`
aplica, en una sola lectura de `app_settings`, los grupos de almacenamiento (ADR-012), límites de tiempo (ADR-017) y
los nuevos A–D. `effective_settings` y `effective_limits` siguen existiendo y no cambian de comportamiento (sin
refactor de sus llamadas actuales); los consumidores de las claves nuevas usan `effective`. En la API, una dependencia
`EffectiveSettingsDep` (una consulta a una tabla de decenas de filas) solo en los routers que lo necesitan.

**2. Grupos nuevos**, cada uno con su módulo de rangos al estilo de `storage/settings.py`:

| Módulo | Claves y rango en la web (las variables pueden salirse del rango, como hoy) |
|---|---|
| `domain/runs/limit_settings.py` (se amplía) | `worker_concurrency` 1–16; `max_queued_per_user` 1–1000; `graph_workers` 1–16; `job_memory_limit_mb` 0 (sin tope) o 256–262 144 |
| `domain/explorer/limit_settings.py` (nuevo) | `query_timeout_seconds` 1–600; `query_max_rows` 1–10 000; `metadata_timeout_seconds` 1–1800; `connection_test_timeout` 1–120 |
| `domain/storage/settings.py` (se amplía) | `template_max_mb` 1–200; `templates_per_scope` 1–500 |
| `domain/identity/policy_settings.py` (nuevo, D-4) | `session_idle_minutes` 5–1440; `session_absolute_hours` 1–720; `login_max_attempts` 3–20; `login_lockout_minutes` 1–1440; `password_min_length` **12**–128 (ASVS 2.1.1: la web no baja de 12 aunque la variable admita 8) |

**3. Tope de memoria por job** (`UBW_JOB_MEMORY_LIMIT_MB`, por defecto `0` = sin tope):

- Nuevo `backend/app/jobs/memory.py`: `tree_rss_bytes(pid, proc=Path("/proc")) -> int | None`. Una pasada por
  `/proc/*/stat` construye el árbol (ppid) y suma el RSS de `/proc/<pid>/statm` del job y de sus descendientes
  (procesos `dot`, tareas aisladas). Sin `/proc` (Windows) devuelve `None` y el tope queda inactivo con un aviso en el
  log una sola vez. Sin dependencias nuevas (no `psutil`).
- `Worker._enforce_limits`: tercer motivo de parada `job_memory_limit` (mensaje i18n `jobs.memory_limit` con el tope y
  la memoria medida), con `_stop_child` y por tanto con `_restore_after` (los volcados con constraints desactivadas se
  restauran igual que tras un timeout). En esa parada se matan también los descendientes ya localizados (D-3).
- Al terminar cada job se registra en el log su pico de RSS medido (`extra={"peak_rss_mb": …}`), para elegir con datos
  `UBW_WORKER_MEM_LIMIT` y el tope por job (deployment.md lo deja hoy «hasta medir»).
- **No es un tope duro**: se mide en cada vuelta del worker (`worker_poll_seconds`, 1 s). Un pico más rápido lo para el
  `mem_limit` del contenedor, que se mantiene como red. Documentado: tope por job × concurrencia < `UBW_WORKER_MEM_LIMIT`.
- `worker_concurrency` se lee de los límites efectivos cacheados (`_limits`), no de `self.settings`.

### Contrato HTTP

| Endpoint | Cambio |
|---|---|
| `GET/PUT /api/v1/admin/run-limits` (`runs.admin`) | `RunLimitsOut` añade `capacity` (`concurrency`, `max_queued_per_user`, `graph_workers`, `memory_limit_mb`) y `explorer` (cuatro límites); cada uno `{value, default, overridden}`. `RunLimitsUpdate` acepta esos campos (`null` = volver a la variable). 422 fuera de rango |
| `GET/PUT /api/v1/admin/storage` (`storage.manage`) | Añade `template_max_mb` y `templates_per_scope` a los valores existentes |
| `GET/PUT /api/v1/admin/session-policy` (nuevo, `sessions.manage`, D-4) | Cinco valores `{value, default, overridden}`; auditado como los demás cambios de ajustes |
| Errores | RFC 9457, códigos existentes de validación; 403 sin permiso o CSRF |

`scripts/export_openapi.py` + `npm run gen:api` en el mismo cambio.

### Pantallas

- **Administración › Límites de las ejecuciones** (`RunLimitsPage.tsx`, hoy «Límites de tiempo»): secciones nuevas
  «Capacidad» y «Explorador y conexiones», con el mismo componente de tarjeta (valor, pista `UBW_*`, «Restablecer»).
  Aviso en la tarjeta de memoria si el valor × concurrencia supera lo razonable y cuando el servidor no puede medir
  memoria (campo `memory_supported` en la respuesta).
- **Administración › Almacenamiento** (`StoragePage.tsx`): tarjetas de plantillas.
- **Administración › Sesiones** (`SessionsPage.tsx`, D-4): sección «Política de sesión y contraseñas».
- Estados de carga, error y sin permiso: los de cada página; textos en `i18n/es` y `i18n/en`.

### Permisos

`runs.admin` (A y B), `storage.manage` (C), `sessions.manage` (D). Sin permisos nuevos (ADR-014 intacto).

### util_bbdd

No se usa ningún punto de entrada nuevo. `graph_workers` sigue pasando a `render_workers`/`workers` como hoy.

### Cambios por fichero

| Fichero | Cambio |
|---|---|
| `backend/app/core/config.py` | `job_memory_limit_mb` y docstring |
| `backend/app/domain/admin_settings.py` (nuevo) | `effective(db, settings)` de todos los grupos |
| `backend/app/domain/runs/limit_settings.py` | Claves de capacidad y memoria; estado para la API |
| `backend/app/domain/explorer/limit_settings.py` (nuevo) | Rangos y estado del grupo B |
| `backend/app/domain/storage/settings.py`, `storage/service.py` | Claves de plantillas |
| `backend/app/domain/identity/policy_settings.py` (nuevo) | Grupo D (D-4) |
| `backend/app/api/deps.py` | `EffectiveSettingsDep` |
| `backend/app/api/v1/admin_run_limits.py`, `admin_storage.py`, `admin_session_policy.py` (nuevo), `api/v1/__init__` o `main.py` | Esquemas y rutas |
| `backend/app/api/v1/explorer*.py`, `connections.py`, `templates.py`, `auth.py`, `runs.py`, `api/upload_guard.py` | Ajustes efectivos donde se leen las claves nuevas |
| `backend/app/domain/runs/service.py` | `max_queued_per_user` de los efectivos |
| `backend/app/jobs/memory.py` (nuevo), `jobs/worker.py` | RSS del árbol, parada por memoria, pico en el log, concurrencia efectiva |
| `backend/app/jobs/operations/documentation.py` | `graph_workers` del contexto del job |
| `backend/app/i18n/catalog/*.py` | `jobs.memory_limit` (es/en) |
| `backend/app/db/models.py` | Docstring de `AppSetting` |
| `openapi/openapi.json`, `frontend/src/api/schema.d.ts` | Regenerados |
| `frontend/src/features/admin/RunLimitsPage.tsx`, `StoragePage.tsx`, `SessionsPage.tsx`, `i18n/{es,en}/features.json` | Tarjetas nuevas |
| `.env.example`, `docker-compose.yml` | `UBW_JOB_MEMORY_LIMIT_MB` (cuando la sesión Parquet esté commiteada, para no mezclar) |
| `docs/adr/ADR-018-ajustes-administrables-y-memoria-por-job.md` (nuevo), `ADR-012`, `ADR-017` (remisión), `docs/guides/deployment.md`, `docs/help/{es,en}/administracion.md`, `docs/architecture.md`, `CHANGELOG.md`, `zensical.toml` | Documentación, tabla «variable → dónde se administra» |

### Pruebas

- Unit: `tree_rss_bytes` con un `/proc` falso (árbol de tres niveles, pid desaparecido a mitad, sin `/proc`); rangos
  de cada grupo (fila fuera de rango ignorada); `effective` combina todos los grupos y la variable sigue mandando sin fila.
- Worker: hijo por encima del tope → `failed`/`job_memory_limit` y `_restore_after` llamado (RSS sustituido); tope `0` o
  `None` → no se para; bajar la concurrencia efectiva no reclama más jobs y no mata los que corren.
- API: GET/PUT de cada endpoint, `null` restablece, 422 fuera de rango, 403 sin permiso; cada consumidor usa el valor
  efectivo (cola por usuario, filas del explorador, tamaño de plantilla, longitud de contraseña, caducidad de sesión).
- Frontend: tarjetas nuevas (render, restablecer, error de validación) en `runLimits.test.tsx`, `storage.test.tsx` y
  `admin.test.tsx`.
- Imagen: prueba manual con un job de documentación grande y tope bajo en `docker compose`, para verificar que `/proc`
  es legible con `read_only` y `cap_drop: ALL` (PENDIENTE DE VERIFICAR).

### Riesgos

- **Subir la concurrencia** desde la web puede agotar la memoria del contenedor del worker: el rango web es 1–16 (la
  variable admite 32) y la tarjeta avisa.
- **Política de contraseñas** relajada por un admin: la web no baja de 12 caracteres ni de 3 intentos.
- **Tope de memoria falso positivo**: el RSS cuenta páginas compartidas del `forkserver` (precarga de módulos), así que
  un job sobrestima su memoria. Hay que medir en la imagen cuánto aporta la precarga y documentarlo (o usar PSS de
  `/proc/<pid>/smaps_rollup`, más caro; ver D-6).
- **`/proc` del árbol**: un descendiente que se reasigna a init (doble fork) escapa de la suma; ningún proceso actual lo
  hace (`dot` y las tareas aisladas son hijos directos).

## AUDIT_PLAN

### Riesgos funcionales, técnicos y de seguridad

| # | Riesgo | Mitigación en el plan |
|---|---|---|
| A-1 | Consumidores que siguen leyendo `get_settings()` y no ven el cambio de la web (como hoy `graph_workers`) | Prueba de API o de job por cada clave nueva comprobando el valor efectivo; `grep` de `get_settings()` en `jobs/` y `domain/` en AUDIT_CODE |
| A-2 | Coste de leer `app_settings` en cada petición del explorador y del login | Una consulta indexada por PK sobre decenas de filas; solo en routers que lo necesitan; sin caché para no introducir incoherencia entre procesos |
| A-3 | Cambiar `session_absolute_hours` no afecta a sesiones ya abiertas (su `expires_at` está guardado) | Documentado en la ayuda; es el comportamiento esperado |
| A-4 | El tope de memoria no es duro | Se mantiene `mem_limit` del contenedor; documentado |
| A-5 | Auditoría: cambiar la política de seguridad debe quedar registrado | Se usa `audit` como hoy en almacenamiento y límites |
| A-6 | Mezclar con los cambios sin commit de la sesión Parquet (`docker-compose.yml`, `.env.example`, `deployment.md`, `CHANGELOG.md`) | Implementar después de commitear esa sesión |

### Simplificaciones posibles

- Hacer solo A (capacidad + memoria) y C (plantillas) en esta iteración; B y D en otra.
- Prescindir del registro común (`admin_settings.effective`) y ampliar `effective_settings` de almacenamiento con todas
  las claves: menos código, pero mezcla responsabilidades y el nombre engaña.

### Decisiones para el usuario

| # | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Alcance de esta iteración | a) A + B + C + D; b) A + C ahora, B y D después; c) solo A | **a)**, en tres commits (A, B + C, D): todos usan el mismo patrón y la prueba de cada consumidor es pequeña |
| D-2 | Permiso del grupo B (explorador y conexiones) | a) `runs.admin`; b) permiso nuevo `limits.manage` | **a)**: son límites de tiempo de tareas, como los de ADR-017; un permiso nuevo cambia ADR-014 sin necesidad clara |
| D-3 | Al parar un job por memoria, matar también sus descendientes | a) sí, los que ya se localizaron para medir; b) solo el job, como los timeouts | **a)**: un `dot` huérfano seguiría consumiendo la memoria que se intenta liberar |
| D-4 | Política de sesión y contraseñas administrable (grupo D) | a) sí, con rangos endurecidos (contraseña ≥ 12, intentos 3–20); b) no, solo por variable | **a)**: es «uso» de la aplicación y el admin ya puede crear usuarios y roles; los mínimos ASVS se fijan en el rango |
| D-5 | `RATE_LIMIT_*` | a) fuera en esta iteración; b) administrable con recarga de reglas cada N segundos en el middleware | **a)**: es defensa frente a abuso en la ruta más caliente; recargarla añade estado y una consulta periódica por proceso. Se registra como posible mejora |
| D-6 | Medida de memoria | a) RSS de `statm` (barato) con la precarga del `forkserver` medida y documentada; b) PSS de `smaps_rollup` (exacto con páginas compartidas, ~10× más caro) | **a)**, con medición en la imagen durante IMPLEMENT; si la precarga pesa más de ~150 MB por job, pasar a b) |
| D-7 | Valor por defecto de `UBW_JOB_MEMORY_LIMIT_MB` | a) `0` (sin tope) hasta medir picos con el log nuevo; b) un valor ya (p. ej. 4096) | **a)**: coherente con `UBW_WORKER_MEM_LIMIT=0`; el log de picos da el dato para fijarlo |

**Veredicto:** `GO_CONDICIONAL` — condiciones: decisiones D-1 a D-7 aprobadas, sesión de seguridad Parquet commiteada
antes de IMPLEMENT (A-6) y verificación de `/proc` en la imagen al inicio de IMPLEMENT.
