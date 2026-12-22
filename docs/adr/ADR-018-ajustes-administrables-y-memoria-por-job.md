# ADR-018 — Ajustes administrables ampliados y tope de memoria por ejecución

- **Estado**: Aceptado
- **Fecha**: 2026-12-22
- **Completa**: [ADR-012](ADR-012-almacenamiento-administrable.md) (mecanismo de ajustes administrables) y
  [ADR-017](ADR-017-limites-de-tiempo-de-los-jobs.md) (límites de tiempo)
- **Sesión**: `.ai/sessions/2026-12-22-ajustes-web`

## Contexto

Solo 12 variables `UBW_*` se podían cambiar desde la web (almacenamiento, ADR-012; límites de tiempo, ADR-017). El
resto de límites de uso (jobs simultáneos, ejecuciones por usuario, procesos `dot`, límites del explorador, plantillas,
política de sesión y contraseñas) exigía editar `.env` y reiniciar.

La 3.5.x añadió `UBW_WEB_MEM_LIMIT` y `UBW_WORKER_MEM_LIMIT`: son `mem_limit` de Docker Compose, que el daemon aplica
al crear el contenedor. No llegan a la aplicación y cambiarlos desde la web exigiría montar el socket de Docker (root
en el host), contra el endurecimiento de los contenedores (`read_only`, `cap_drop: ALL`).

Un tope de memoria por ejecución con `resource.setrlimit` se descartó: con numpy y pyarrow aborta al importar o
termina en *segfault* con ficheros legítimos (S-4 de `.ai/sessions/2026-12-22-security-parquet-paginas`).

## Decisión

1. **Mismo mecanismo que ADR-012**: cada ajuste parte de su variable, un admin lo sobrescribe desde la web, se guarda en
   `app_settings` validado con el rango de la web (una fila fuera de rango se ignora) y se aplica sin reiniciar.
   `domain/setting_groups.py` (`SettingGroup`) lo da hecho para los grupos sencillos.
2. **Grupos nuevos**:

   | Grupo | Ajustes y rango en la web | Pantalla y permiso |
   |---|---|---|
   | Capacidad | `worker_concurrency` 1–16 (la variable admite 32), `max_queued_per_user` 1–1000, `graph_workers` 1–16, `job_memory_limit_mb` 0 o 256–262 144 | *Límites de las ejecuciones*, `runs.admin` |
   | Explorador y conexiones | `query_timeout_seconds` 1–600, `query_max_rows` 1–10 000, `metadata_timeout_seconds` 1–1800, `connection_test_timeout` 1–120 | *Límites de las ejecuciones*, `runs.admin` |
   | Plantillas | `template_max_mb` 1–200, `templates_per_scope` 1–500 | *Almacenamiento*, `storage.manage` |
   | Política de sesión | `session_idle_minutes` 5–1440, `session_absolute_hours` 1–720, `login_max_attempts` 3–20, `login_lockout_minutes` 1–1440, `password_min_length` 12–128 | *Sesiones*, `sessions.manage` |

   Los rangos de la política no bajan de los mínimos de ASVS nivel 2 aunque la variable lo permita (contraseña de 12
   caracteres, 2.1.1). Sin permisos nuevos (ADR-014).
3. **Ajustes efectivos en un solo punto**: `domain/admin_settings.effective(db, settings)` aplica todos los grupos. En
   la API, `SettingsDep` entrega ya los ajustes efectivos a todos los routers (FastAPI los calcula una vez por
   petición); `RawSettingsDep` da los de las variables y solo lo usan las pantallas que administran los ajustes
   (necesitan el valor por defecto) y la protección CSRF. La guarda de subidas, el contexto de
   cada job y la creación del administrador por CLI llaman a `effective`. El worker relee capacidad y tiempos cada 10 s.
4. **Tope de memoria por ejecución** (`UBW_JOB_MEMORY_LIMIT_MB`, `0` = sin tope por defecto): en cada vuelta (1 s) el
   worker lee `/proc` una vez (`core/memory.py`) y suma el RSS de cada job y de sus descendientes (procesos `dot`,
   tareas aisladas). Si pasa del tope, mata los descendientes ya localizados, termina el job y lo cierra con
   `job_memory_limit` (`jobs.memory_limit`: tope, memoria medida, último progreso; los ficheros se conservan y, en un
   volcado, se encola la restauración de constraints como tras un timeout). Al terminar cada job se registra en el log
   su pico (`peak_rss_mb`). Sin `/proc` (Windows) no se mide y se avisa una vez; la API lo dice (`memory_supported`).
5. **Sigue fuera de la web**: los topes de Compose (`UBW_WEB_MEM_LIMIT`, `UBW_WORKER_MEM_LIMIT`, `UBW_PORT`, `UBW_TAG`,
   `UBW_FORWARDED_ALLOW_IPS`), lo que se fija al arrancar (rutas, `UBW_ENVIRONMENT`, `UBW_LOG_LEVEL`, métodos de
   arranque, `UBW_WORKER_POLL_SECONDS`, `UBW_ORACLE_CLIENT_DIR`, `UBW_MERMAID_JS`), los secretos (regla 5) y
   `UBW_RATE_LIMIT_ENABLED` (desactivar una defensa no se hace desde la propia web). Los límites del rate limiting
   (`UBW_RATE_LIMIT_*`) pasaron a la web en la enmienda de abajo.

## Consecuencias

- El tope de memoria por ejecución **no es duro**: un pico más rápido que una vuelta del worker lo para el `mem_limit`
  del contenedor, que sigue siendo la red. Conviene tope × jobs simultáneos < `UBW_WORKER_MEM_LIMIT`; la pantalla
  muestra ese producto. Ese tope del contenedor vale 4 GB por defecto (medido en la sesión
  `2026-12-22-worker-mem-limit`); si salta, el núcleo mata el job, no el worker, y el run queda como `out_of_memory`
  ([ADR-002](ADR-002-ejecucion-de-jobs.md)).
- El RSS cuenta entera la memoria compartida con el servidor `forkserver`: un job recién creado marca unos 103 MB de
  RSS (37 MB de PSS; medido el 2026-12-22 en la imagen). Sobrestima un poco, nunca infravalora; por eso el mínimo de
  la web es 256 MB.
- Bajar los jobs simultáneos no detiene los que corren: el worker deja de reclamar hasta bajar del nuevo valor.
- La duración máxima de la sesión se fija al iniciarla: un cambio vale para las sesiones nuevas. La inactividad se
  evalúa en cada petición y vale también para las abiertas. La longitud mínima vale para contraseñas nuevas o cambiadas.
- Cada petición con `SettingsDep` lee `app_settings` (cinco consultas por clave primaria sobre decenas de filas, una por
  grupo): unos 0,95 ms medidos en Windows con carga. Si pesara, se puede leer la tabla de una vez para todos los grupos.
- Los cambios se auditan: `run.limits_update` (con claves `capacity.*` y `explorer.*`), `storage.update`,
  `session.policy_update` y `session.rate_limits_update`.

## Enmienda 2026-12-22: límites de peticiones (`UBW_RATE_LIMIT_*`)

Sesión `.ai/sessions/2026-12-22-mejoras-opcionales/` (M6; decisiones D-11 y D-12).

- Grupo `RATE_LIMITS` (`domain/ratelimit_settings.py`) con `rate_limit_api_per_minute` (120–6000),
  `rate_limit_anonymous_per_minute` (60–3000), `rate_limit_login_per_minute` (5–60), `rate_limit_login_failures`
  (3–50) y `rate_limit_uploads_per_hour` (10–1000). Los mínimos evitan dejar la SPA en 429; los máximos del login
  mantienen el freno a la fuerza bruta. Permiso `sessions.manage`, en *Administración → Sesiones*;
  `GET`/`PATCH /api/v1/admin/rate-limits`; auditoría `session.rate_limits_update`.
- El login lee los límites de los ajustes efectivos, como cualquier ruta. El middleware no puede usar `SettingsDep`:
  sus reglas viven en `RateLimitRules` (`core/ratelimit.py`), un objeto inmutable que se sustituye de una vez.
- **Recarga sin consultas propias**: `effective_settings_dep`, que ya lee `app_settings` en cada petición, actualiza
  `RateLimitRules` si los valores cambiaron; el `PATCH` la actualiza en el acto. Así el cambio llega también a cada
  proceso de la API (en la siguiente petición que calcule los ajustes), sin recarga periódica en la ruta caliente. El
  PLAN preveía que solo el `PATCH` recargara las reglas: esto lo cubre y además vale con varios procesos.
- Hasta la primera petición con `SettingsDep` tras arrancar, el middleware aplica las variables. Un valor guardado
  fuera de rango se ignora, como en el resto de grupos: no puede dejar la API inaccesible.
