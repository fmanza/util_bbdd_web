# Mejoras opcionales del ROADMAP — PLAN + AUDIT_PLAN

Sesión `2026-12-22-mejoras-opcionales` · flujo `new_feature` · solo PLAN y AUDIT_PLAN (sin IMPLEMENT).

Seis mejoras independientes en su mayoría. Cada una es una entrega propia (versión MINOR de la web, su ADR y su
sesión de IMPLEMENT). Este documento las planifica juntas para fijar el orden y lo que comparten.

---

## PLAN

### Hechos verificados (código en `develop`, 2026-12-22)

| Hecho | Dónde | Consecuencia |
|---|---|---|
| El sitio HTML se sirve por `GET /runs/{id}/site/{token}/{ruta}` con token HMAC `user.caducidad.firma`, solo artefactos registrados de tipo `html`, CSP `sandbox` sin `allow-same-origin` y `connect-src 'none'` | ADR-007; `api/v1/runs.py:152,600-609` | El sitio Markdown puede reutilizar la URL firmada; el filtro «solo `html`» y la CSP hay que ampliarlos |
| La documentación Markdown trae `zensical.toml` y se publica con `zensical build --strict` sin Internet (comprobado con Zensical 0.1.1) | ADR-007, enmiendas 2026-11-13 | El build es viable; hoy solo lo hace quien descarga el ZIP |
| `zensical` está solo en el grupo `docs`; la imagen instala `uv sync --frozen --no-dev` | `backend/pyproject.toml:49-52`; `docker/Dockerfile:38-43` | Construir el sitio en el job exige Zensical en el runtime (dependencia nueva de la imagen) |
| `Run.params` guarda los parámetros validados; `relaunch()` encola una copia y rechaza las operaciones `form=False` | `db/models.py:298`; `domain/runs/service.py:357-369` | Plantillas y programadas pueden reutilizar `enqueue()`; las escrituras (`migrate_apply`, `dump_apply`, `dump_restore`, `bulk_preview`, `bulk_apply`) quedan fuera por diseño |
| `enqueue()` valida rol `editor`, alias de conexión, reglas por operación, `max_queued_per_user` y cuota, y audita `run.create` | `domain/runs/service.py:245-312` | Punto único: plantillas, programadas y tokens lanzan por aquí sin duplicar reglas |
| El worker ya tiene un mantenimiento periódico (retención) en su bucle | `jobs/worker.py:149-163` | El disparador de programadas encaja como otra tarea periódica del worker, sin proceso nuevo |
| Sesión de servidor con cookie + CSRF de doble envío firmado; ADR-003 ya prevé «tokens personales para CI: opacos y con hash» | ADR-003; `api/deps.py:81-150` | Los tokens entran como segunda vía en `current_session`; con `Authorization` no hay cookie ni CSRF |
| Permisos de catálogo fijo; el rol «Administrador» recibe todos, también los nuevos | ADR-014 | Un permiso nuevo (`tokens.use`) no rompe roles existentes; el rol «Usuario» no lo tendría |
| No hay correo, webhooks ni notificaciones en el backend | `grep smtp|email|webhook|notification` sin resultados | Las notificaciones parten de cero |
| Rate limiting en memoria, por sesión (`s:`) o IP; reglas creadas al construir el middleware; un solo proceso uvicorn | `core/ratelimit.py`; `core/middleware.py:108-110,160-173`; `api/v1/auth.py:65-68` | Con un proceso, el PUT del admin puede recargar las reglas en caliente sin consultas periódicas |
| Mecanismo de grupos administrables (`SettingGroup`, `admin_settings.effective`) **sin commit**, sesión `2026-12-22-ajustes-web`, ADR-018 en preparación; excluyó `RATE_LIMIT_*` (D-5) | `domain/setting_groups.py`, `domain/admin_settings.py` | `RATE_LIMIT_*` debe esperar a que esa sesión se commitee |
| Última migración Alembic: `0019`; la sesión de ajustes puede añadir otra | `backend/alembic/versions/` | Cada mejora usa el siguiente número libre al implementarse |
| «Plantillas» ya nombra las plantillas de documento (ADR-011, `templates`, `DocumentTemplate`) | `domain/templates/`, `api/v1/templates.py` | Nombre distinto para las de ejecución (D-2) |

---

### M1 — Sitio Markdown construido con Zensical y servido por URL firmada

**Objetivo.** Al terminar una documentación con formato Markdown, construir su sitio con `zensical build` en el job
y servirlo como el sitio HTML (URL firmada, origen opaco), con una tarjeta «Sitio Markdown» que lo abre.

**Rutas.**

| Ruta | Cambio |
|---|---|
| `docker/Dockerfile`, `backend/pyproject.toml`, `uv.lock` | `zensical` pasa del grupo `docs` a dependencia de runtime (o extra `site`, D-1) |
| `backend/app/jobs/operations/documentation.py` | Paso final opcional: `zensical build` en subproceso con timeout, sobre una copia de `outputs/markdown/documentacion/`, salida en `outputs/markdown_site/`; aviso `markdown_site_failed` si falla (la documentación no falla) |
| `backend/app/workspace/layout.py` | Tipo de artefacto `markdown_site` (o reutilizar `html` con prefijo propio, D-1) |
| `backend/app/api/v1/runs.py` | `site_file` admite el nuevo tipo; `site_url_markdown` en el detalle; resolución de `dir/` → `dir/index.html` (Zensical usa URLs de directorio) |
| `backend/app/core/middleware.py` / CSP del sitio | CSP propia del sitio Zensical (ver riesgos: búsqueda) |
| `frontend/src/features/runs/…` (tarjeta Markdown) | Botón «Abrir sitio» y pestaña nueva, como *Sitio HTML* |
| `docs/adr/ADR-007-sitio-html-aislado.md` | Enmienda; `docs/guides/documentacion.md`, `docs/help/{es,en}` |

**Contrato HTTP.** Sin endpoints nuevos: `RunDetailOut.markdown_site_url: str | null` y la ruta existente
`/runs/{id}/site/{token}/{ruta}` sirve también el sitio Markdown. OpenAPI + `gen:api`.

**Pantallas.** Tarjeta Markdown del detalle: «Abrir sitio» (deshabilitado con tooltip si no se construyó; aviso si
falló). Sin cambios en el visor Markdown de la SPA.

**Permisos.** Los del sitio HTML: miembro del proyecto (`viewer`).

**util_bbdd.** Ninguno nuevo: el job ya pasa `mermaid_js_ref`/Mermaid local; Zensical lee el `zensical.toml` que genera
util_bbdd.

**Modelo de datos.** Sin migración (artefactos y `manifest` existentes).

**Riesgos.** Tamaño del sitio por run (assets del tema + índice de búsqueda) en la cuota; tiempo de build en
documentaciones de miles de páginas; Zensical en beta (0.1.x) en la imagen; la búsqueda del tema hace `fetch` del
índice, que la CSP actual (`connect-src 'none'`) y el origen opaco bloquean (PENDIENTE DE VERIFICAR).

---

### M2 — Plantillas de ejecución por proyecto

**Objetivo.** Guardar operación + parámetros con un nombre dentro de un proyecto y lanzar desde ellos (formulario
prellenado o «Lanzar» directo). Base de M3.

**Rutas.**

| Ruta | Cambio |
|---|---|
| `backend/app/db/models.py`, migración nueva | Tabla `run_presets` (`id`, `project_id` FK CASCADE, `name` único por proyecto, `operation`, `params` JSON, `created_by` SET NULL, `created_at`, `updated_at`) |
| `backend/app/domain/presets/` (nuevo) | Servicio: crear (desde un run o desde el formulario), listar, editar, borrar, lanzar (`validate_params` + `enqueue`); estado `valid`/`invalid` calculado al leer |
| `backend/app/api/v1/presets.py` (nuevo), `schemas_presets.py` (nuevo), `api/v1/__init__.py` | Router |
| `backend/app/domain/identity/audit.py` | `preset.create/update/delete`; `run.create` con `preset_id` en `details` |
| `frontend/src/features/presets/` (nuevo) | Lista en el proyecto, «Guardar como plantilla» en el formulario y en el detalle de una ejecución, «Lanzar» |

**Contrato HTTP** (`/api/v1/projects/{project_id}/presets`).

| Método y ruta | Entrada → salida | Errores |
|---|---|---|
| `GET …/presets` | → `PresetOut[]` (`id`, `name`, `operation`, `params`, `valid`, `invalid_reason`, autor, fechas) | 401, 404 |
| `POST …/presets` | `{name, operation, params}` o `{name, from_run}` → 201 `PresetOut` | 403 (rol < editor), 409 (nombre), 422 (operación `form=False` o parámetros) |
| `PATCH …/presets/{id}` | `{name?, params?}` → `PresetOut` | 403, 404, 409, 422 |
| `DELETE …/presets/{id}` | → 204 | 403, 404 |
| `POST …/presets/{id}/runs` | `{}` → 201 `Run` | los de `enqueue` (403, 409 cuota, 422, 429) |

**Pantallas.** Pestaña «Plantillas» del proyecto (carga, vacío con explicación, error, sin permiso: lista visible para
`viewer`, acciones deshabilitadas). «Guardar como plantilla» en formulario y detalle. Plantilla inválida (p. ej. alias
de conexión retirado del proyecto) marcada y sin «Lanzar», con «Editar».

**Permisos.** Ver: `viewer`. Crear, editar, borrar y lanzar: `editor` (mismo criterio que `enqueue`).

**util_bbdd.** Ninguno.

**Riesgos.** Parámetros que dejan de validar tras una versión nueva (se validan al guardar y al lanzar; nunca se
migran en silencio). Referencias a recursos borrables (plantillas de documento, alias): validadas al lanzar por las
reglas existentes de `enqueue`.

---

### M3 — Ejecuciones programadas

**Objetivo.** Lanzar una plantilla de ejecución (M2) con una periodicidad, como el usuario que la programó.

**Rutas.**

| Ruta | Cambio |
|---|---|
| `backend/app/db/models.py`, migración nueva | Tabla `run_schedules` (`id`, `preset_id` FK CASCADE, `owner_id` FK CASCADE, `kind` `daily`/`weekly`/`monthly`/`cron` según D-4, `spec` JSON, `timezone`, `enabled`, `next_run_at` indexado, `last_run_at`, `last_run_id`, `last_error_code`, `consecutive_failures`) |
| `backend/app/domain/schedules/` (nuevo) | Cálculo de `next_run_at` (zoneinfo, DST), alta/baja, `due(now)`; `fire()` reserva con `UPDATE … WHERE id=? AND next_run_at=?` (compare-and-set) y llama a `enqueue` con el usuario dueño |
| `backend/app/jobs/worker.py` | Tarea periódica `schedules_tick` junto a la retención (cada `UBW_WORKER_POLL_SECONDS`, ligera: una consulta indexada) |
| `backend/app/api/v1/schedules.py` (nuevo), esquemas | Router |
| `backend/app/domain/identity/audit.py` | `schedule.create/update/delete/fire`; `run.create` con `schedule_id` |
| `frontend/src/features/schedules/` (nuevo) | Programación en la plantilla (M2): periodicidad, hora, zona, activar; próxima y última ejecución |

**Contrato HTTP** (`/api/v1/projects/{project_id}/schedules`).

| Método y ruta | Entrada → salida | Errores |
|---|---|---|
| `GET …/schedules` | → `ScheduleOut[]` (con `next_run_at`, `last_run_id`, `last_error_code`) | 401, 404 |
| `POST …/schedules` | `{preset_id, kind, spec, timezone, enabled}` → 201 | 403, 404 (plantilla), 422 (periodicidad, zona, intervalo menor que el mínimo D-5) |
| `PATCH …/schedules/{id}` | parcial → `ScheduleOut` | 403, 404, 422 |
| `DELETE …/schedules/{id}` | → 204 | 403, 404 |

**Pantallas.** Bloque «Programación» en cada plantilla; columna «Próxima» en la lista; en el detalle de una ejecución,
«Lanzada por la programación X». Estados de carga, vacío, error y sin permiso.

**Permisos.** Ver: `viewer`. Crear, cambiar y borrar: `editor`. Al disparar se comprueba de nuevo: usuario activo,
miembro `editor` del proyecto, plantilla válida, cuota y `max_queued_per_user`; si falla, no se encola, se guarda
`last_error_code` y, tras N fallos seguidos (D-6), la programación se desactiva y se notifica (M5).

**util_bbdd.** Ninguno.

**Riesgos.** Varios workers: dos disparos del mismo instante (resuelto con compare-and-set). Worker parado: al volver
no recupera los disparos perdidos en bloque, solo el siguiente (D-6). Carga acumulada si un job tarda más que su
periodo: no se encola si la programación tiene uno en cola o en curso.

---

### M4 — Tokens de API personales

**Objetivo.** Tokens opacos por usuario para que CI lance y consulte ejecuciones sin sesión de navegador
(previsto en ADR-003).

**Rutas.**

| Ruta | Cambio |
|---|---|
| `backend/app/db/models.py`, migración nueva | Tabla `api_tokens` (`id`, `user_id` FK CASCADE, `name`, `prefix` (8 car. visibles), `token_hash` SHA-256 único, `scopes` JSON, `expires_at` obligatorio, `created_at`, `last_used_at`, `revoked_at`) |
| `backend/app/domain/identity/tokens.py` (nuevo) | Emitir (`ubw_pat_` + 256 bits, se muestra una sola vez), verificar (hash, caducidad, revocado, usuario activo, permiso), revocar; `last_used_at` como mucho una vez por minuto (como `last_seen_at`) |
| `backend/app/api/deps.py` | `current_session`/`current_user`: con `Authorization: Bearer ubw_pat_…` y sin cookie, autentica por token; con token **no** se exige CSRF; dependencia `require_scope(...)` en las rutas permitidas; el resto responde 403 a un token |
| `backend/app/core/middleware.py` | Clave de rate limiting `t:<hash>` para peticiones con token |
| `backend/app/domain/identity/permissions.py` | Permiso nuevo `tokens.use` (ADR-014: el rol Administrador lo recibe solo) |
| `backend/app/domain/identity/users.py`, `sessions.py` | Desactivar usuario o cambiar su rol revoca sus tokens (D-8 para el cambio de contraseña) |
| `backend/app/api/v1/tokens.py` (nuevo), esquemas | Router propio y del admin |
| `frontend/src/features/account/tokens/` (nuevo), administración | «Tokens de API» en la cuenta; lista y revocación en *Administración → Sesiones* |

**Contrato HTTP.**

| Método y ruta | Entrada → salida | Errores |
|---|---|---|
| `GET /api/v1/me/tokens` | → `TokenOut[]` (sin secreto: `prefix`, `scopes`, fechas) | 401 |
| `POST /api/v1/me/tokens` | `{name, scopes, expires_in_days}` → 201 `TokenCreated` (`token` en claro una vez) | 403 (sin `tokens.use`), 422 (caducidad > máximo D-7, ámbito desconocido), 409 (máximo de tokens por usuario) |
| `DELETE /api/v1/me/tokens/{id}` | → 204 | 404 |
| `GET /api/v1/admin/tokens`, `DELETE /api/v1/admin/tokens/{id}` | lista de todos / revocar | 403 (sin `sessions.manage`) |

Ámbitos iniciales (D-7): `runs:read` (proyectos, ejecuciones, artefactos, ZIP) y `runs:launch` (POST de runs y de
plantillas). Nunca: administración, conexiones (lectura de parámetros), explorador SQL, escrituras en BD destino, ni
gestión de tokens.

**Pantallas.** Cuenta → «Tokens de API»: lista, crear (diálogo con el token y «Copiar», aviso de que no se volverá a
ver), revocar con confirmación. Sin permiso: sección oculta con texto explicativo.

**util_bbdd.** Ninguno.

**Riesgos.** Token filtrado en logs de CI (caducidad obligatoria, prefijo identificable para escáneres de secretos,
revocación); el token nunca en logs propios (el middleware registra la ruta, no cabeceras; verificar `request_id` y
`access_logger`); confusión cookie + bearer en la misma petición (se rechaza con 400).

---

### M5 — Notificaciones al terminar una ejecución

**Objetivo.** Avisar al usuario que lanzó (o programó) una ejecución cuando termina, falla o se cancela, sin tener la
página del detalle abierta.

**Rutas (opción recomendada en D-9: notificaciones dentro de la aplicación).**

| Ruta | Cambio |
|---|---|
| `backend/app/db/models.py`, migración nueva | Tabla `notifications` (`id`, `user_id` FK CASCADE, `kind`, `run_id` SET NULL, `params` JSON, `created_at`, `read_at`); preferencia por usuario (`notify_runs`: `none`/`long`/`all`, D-10) |
| `backend/app/jobs/runner.py` / `worker.py` | Al cerrar un run (estado final) crea la notificación en la misma transacción que el estado; también para fallos de una programación (M3) |
| `backend/app/domain/notifications/` (nuevo), `api/v1/notifications.py` (nuevo) | Listar, contar no leídas, marcar leídas; purga con la retención (90 días) |
| `frontend/src/app/…` | Campana en la cabecera con recuento (polling de TanStack Query, 30 s, solo con la pestaña visible), panel con enlaces al detalle; opcional: `Notification` del navegador si el usuario lo activa |

**Contrato HTTP.** `GET /api/v1/me/notifications?unread=&limit=&offset=`, `GET /api/v1/me/notifications/count`,
`POST /api/v1/me/notifications/read` (`{ids}` o `{all: true}`). Textos compuestos en el frontend desde `kind` + `params`
(i18n, ADR-015).

**Pantallas.** Campana con contador accesible (`aria-live` discreto), panel con estados de carga/vacío/error;
preferencias en la cuenta.

**Permisos.** Solo las propias. Un enlace a un run de un proyecto del que ya no es miembro da 404 al abrirlo (no se
filtra contenido en la notificación: solo operación, proyecto y estado).

**util_bbdd.** Ninguno.

**Riesgos.** Escrituras extra en SQLite por cada run (una fila; despreciable). Polling: 1 petición cada 30 s por
pestaña visible, dentro del rate limit por sesión. Correo y webhooks fuera de esta entrega (SMTP = secretos nuevos;
webhook = SSRF, tendría que pasar por la allowlist).

---

### M6 — `RATE_LIMIT_*` administrable (D-5 de `2026-12-22-ajustes-web`)

**Objetivo.** Que un admin ajuste los límites de peticiones desde la web, sin reiniciar y sin consultas periódicas en
la ruta caliente.

**Rutas.**

| Ruta | Cambio |
|---|---|
| `backend/app/domain/ratelimit_settings.py` (nuevo) | `SettingGroup` `RATE_LIMIT` con `rate_limit_api_per_minute`, `…_anonymous_per_minute`, `…_login_per_minute`, `…_login_failures`, `…_uploads_per_hour` y rangos de la web (mínimos que impiden bloquear la SPA, D-11) |
| `backend/app/core/middleware.py` | `HttpMiddleware.reload(settings)` sustituye `api_rule`/`anonymous_rule`/`upload_rule` (asignación atómica de una tupla inmutable) |
| `backend/app/api/v1/auth.py` | Reglas de login leídas del mismo objeto recargable (hoy se construyen con `settings` en cada petición) |
| `backend/app/main.py` | Al arrancar, aplica las filas de `app_settings`; guarda el middleware en `app.state` para recargarlo |
| `backend/app/api/v1/admin_rate_limits.py` (nuevo) | `GET`/`PUT /api/v1/admin/rate-limits` (valor efectivo, variable, si está sobrescrito); el PUT guarda, audita y recarga |
| `frontend/src/features/admin/…` | Sección «Límites de peticiones» en *Administración → Seguridad* |

**Permisos.** `sessions.manage` (D-12).

**Fuera.** `RATE_LIMIT_ENABLED` sigue solo por variable: desactivar una defensa no se hace desde la propia web.

**Riesgos.** Varios procesos de API: el PUT recarga solo el proceso que lo recibe (hoy hay uno; documentado en la guía
de despliegue; si algún día hay varios, recarga al arrancar + aviso). Valores demasiado bajos que dejan a la SPA en 429:
rangos mínimos.

---

## AUDIT_PLAN

### Riesgos funcionales

| # | Riesgo | Mitigación |
|---|---|---|
| A-1 | Programar una operación que escribe en una BD destino saltaría el modo seco y la confirmación explícita (regla no negociable 6) | M2 y M3 solo admiten operaciones `form=True`; test que recorre el catálogo y exige que ninguna de `WRITE_OPERATIONS` ni `bulk_preview` sea programable |
| A-2 | Una plantilla queda inválida tras subir de versión o quitar un alias del proyecto | Validación al leer (`valid`, `invalid_reason`) y al lanzar; nunca se reescriben parámetros sin el usuario |
| A-3 | Programaciones que se acumulan (job más largo que el periodo, worker caído) | No encolar si la programación tiene un run activo; sin recuperación en bloque de disparos perdidos (D-6) |
| A-4 | La búsqueda del sitio Zensical no funciona con `connect-src 'none'` y origen opaco | PENDIENTE DE VERIFICAR al empezar M1; alternativas en D-1 |
| A-5 | Programaciones de un usuario que deja de ser miembro o se desactiva | Se comprueba al disparar; tras N fallos se desactiva y se notifica; borrar el usuario borra sus programaciones (CASCADE), auditable |

### Riesgos técnicos

| # | Riesgo | Mitigación |
|---|---|---|
| T-1 | Zensical 0.1.x (beta) en la imagen runtime: tamaño, CVE (Trivy), cambios de formato | Versión exacta con tope, build en subproceso con timeout, fallo no fatal; medir el tamaño de la imagen en IMPLEMENT |
| T-2 | Tamaño del sitio por run (cuota y retención) | Medir con una documentación grande; si supera un umbral, construir bajo demanda y cachear (D-1 b) |
| T-3 | Varios workers disparando la misma programación | `UPDATE … WHERE next_run_at = :visto` y comprobación de filas afectadas; test con dos workers |
| T-4 | Zonas horarias y cambios de hora | `zoneinfo` (stdlib), `next_run_at` en UTC; tests de las dos transiciones de DST en Europe/Madrid |
| T-5 | Recarga en caliente del rate limiter con peticiones en vuelo | Reglas como tupla inmutable asignada de una vez; el limitador ya es seguro entre hilos |
| T-6 | Cambios de contrato en seis entregas | Cada entrega exporta OpenAPI y regenera el cliente en el mismo cambio (regla 7) |

### Riesgos de seguridad

| # | Riesgo | Mitigación |
|---|---|---|
| S-1 | Token de API robado = acceso a ejecuciones y artefactos de todos los proyectos del usuario | Hash SHA-256, caducidad obligatoria (máx. D-7), ámbitos mínimos, prefijo `ubw_pat_` reconocible, revocación propia y del admin, `last_used_at`, auditoría `token.create/revoke/use` (use solo el primero del día) |
| S-2 | CSRF: aceptar bearer sin CSRF abre la puerta si también llega la cookie | Petición con cookie de sesión **y** `Authorization` → 400; el bearer nunca lo envía el navegador solo |
| S-3 | Un token llega a rutas de administración, conexiones o SQL | Lista blanca por ruta (`require_scope`): toda ruta sin ámbito declarado rechaza tokens; test de arquitectura que recorre las rutas |
| S-4 | Sitio Zensical: JS del tema ejecutándose con contenido de la BD documentada | Mismo origen opaco y `sandbox` que ADR-007; si la búsqueda necesita `connect-src`, solo `'self'` y solo bajo la ruta firmada del propio sitio |
| S-5 | Rate limits demasiado altos desde la web (fuerza bruta de login) | Rango máximo en la web para `login_*`; `RATE_LIMIT_ENABLED` no administrable; auditoría del cambio |
| S-6 | Las notificaciones revelan nombres de proyectos ajenos | Solo se crean para el usuario que lanzó o programó; al abrir se comprueba la pertenencia |
| S-7 | Programaciones como vía para eludir la cuota o la concurrencia | Pasan por `enqueue`: mismas reglas que una ejecución manual; intervalo mínimo (D-5) |

### Simplificaciones aplicadas

- Programadas **sobre plantillas**: no hay un segundo almacén de parámetros ni un formulario propio.
- Disparador dentro del worker existente: sin proceso, contenedor ni cola nuevos.
- Periodicidades predefinidas en lugar de cron libre (D-4): sin dependencia nueva y fáciles de explicar en la UI.
- Notificaciones solo dentro de la app; correo y webhooks quedan como mejora posterior.
- Rate limiting sin recarga periódica: el PUT recarga el único proceso de la API.

### Dependencias y orden propuesto

```text
M6 (tras commitear 2026-12-22-ajustes-web)   ─┐
M4 Tokens                                     ├─ independientes entre sí
M1 Sitio Zensical (tras verificar A-4)        ─┘
M2 Plantillas ──► M3 Programadas ──► M5 Notificaciones (M5 también vale sin M3)
```

Orden recomendado por valor y riesgo: **M6** (pequeña, cierra D-5) → **M2** → **M5** → **M3** → **M4** → **M1**
(la de más riesgo técnico, con una sonda previa de Zensical en la imagen). Cada una: su sesión de IMPLEMENT, su ADR
o enmienda, versión MINOR y CHANGELOG.

### Decisiones para el usuario

| # | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Cómo y cuándo construir el sitio Zensical | a) en el job, siempre que haya Markdown; b) bajo demanda (botón «Construir sitio», job `markdown_site` aparte, resultado cacheado en el run); c) no hacerlo | **b)**: no gasta cuota ni tiempo en runs que nadie abre y aísla los fallos de Zensical; empezar con una sonda de A-4 y T-1 |
| D-2 | Nombre de las «plantillas de ejecución» | a) «Plantillas» (choca con las de documento, ADR-011); b) «Ejecuciones guardadas»; c) «Preajustes» | **b)** en la interfaz; `run_presets` en el código |
| D-3 | Operaciones admitidas en plantillas y programadas | a) solo `form=True` (documentación, grafo, comparación, plan de migración, vista previa de volcado); b) incluir escrituras con confirmación previa | **a)**: la regla 6 exige modo seco y confirmación en cada escritura |
| D-4 | Periodicidad | a) diaria/semanal/mensual con hora y zona; b) expresión cron (dependencia `croniter` o parser propio) | **a)**; cron libre como ampliación si se pide |
| D-5 | Intervalo mínimo entre disparos | a) 1 h; b) 15 min; c) sin mínimo | **a)**: las operaciones son pesadas (ADR-002) |
| D-6 | Disparos perdidos y fallos | a) solo el siguiente disparo al volver; desactivar tras 3 fallos seguidos; b) recuperar todos | **a)** |
| D-7 | Ámbitos y caducidad de los tokens | a) `runs:read` y `runs:launch`, caducidad máx. 365 días, 10 por usuario; b) también lectura de conexiones y explorador | **a)** |
| D-8 | Cambiar la contraseña revoca los tokens | a) sí; b) no (solo desactivar o cambiar de rol) | **b)**: un token de CI no depende de la contraseña; revocación explícita disponible. Desactivar y cambiar de rol sí revocan |
| D-9 | Canal de notificaciones | a) dentro de la app (+ `Notification` del navegador opcional); b) además correo SMTP; c) webhooks | **a)** |
| D-10 | Qué notificar por defecto | a) ejecuciones de más de 1 min y todos los fallos; b) todas; c) ninguna hasta activarlo | **a)**, configurable por usuario |
| D-11 | Rangos de `RATE_LIMIT_*` en la web | a) API 120–6000/min, anónimo 60–3000/min, login 5–60/min, fallos 3–50/15 min, subidas 10–1000/h; b) los de la variable (≥ 1) | **a)** |
| D-12 | Permiso para `RATE_LIMIT_*` | a) `sessions.manage`; b) permiso nuevo | **a)**: es política de acceso, como la de sesión y contraseñas (D-4 de ajustes-web) |

**Aprobadas por el usuario el 2026-12-22: D-1 a D-12 con la opción recomendada.**

### Veredicto

**`GO_CONDICIONAL`** — condiciones:

1. ~~Decisiones D-1 a D-12 aprobadas.~~ Cumplida (2026-12-22).
2. M6 empieza solo después de commitear la sesión `2026-12-22-ajustes-web` (usa su `SettingGroup` y su ADR-018).
3. M1 empieza con una sonda: Zensical en la imagen runtime (tamaño y Trivy) y comportamiento de la búsqueda con la
   CSP de ADR-007 (A-4). Si la búsqueda exige relajar el origen opaco, M1 pasa a `NO_GO` y se replantea.
4. M3 no empieza sin M2 implementada.

### Sonda de M1 (2026-12-22): resultado

Documentación Markdown real generada con util_bbdd 9.3.0 (SQLite, 3 tablas y 1 vista) y construida con
`zensical==0.1.6` (la de `uv.lock`) en un entorno aislado (`uvx --isolated`, sin tocar `backend/.venv`). El sitio se
sirvió con la CSP de ADR-007 y se probó con el Chromium de Playwright del frontend, como pestaña y dentro del
`iframe sandbox` de la SPA. (El panel del navegador integrado de la app bloquea por su cuenta los recursos de un
documento con `sandbox`, `ERR_BLOCKED_BY_CLIENT`: no sirve para esta prueba.)

| Comprobación | Resultado |
|---|---|
| Build | `zensical build --strict` sin incidencias, 0,12 s; sitio de 570 KB en 17 ficheros (tema + `search.json`) |
| Estilos y navegación con la CSP de ADR-007 | Funcionan (CSS y JS del tema cargan desde `'self'`) |
| Búsqueda con `connect-src 'none'` (ADR-007) | **No funciona**: la CSP bloquea el `fetch` de `search.json` |
| Búsqueda con `connect-src 'self'` + `worker-src 'self'` | **No funciona**: el documento tiene origen `null` y el servidor no da `Access-Control-Allow-Origin` (CORS) |
| Script en línea del tema | Lanza `SecurityError` al leer `localStorage` (sin `allow-same-origin`); el botón de búsqueda no responde |
| Fuentes de Google | El tema las pide si `font` no es `false`; la CSP las bloquea. Con `mermaid_js_ref` (lo que pasa la web) util_bbdd ya pone `font = false` |

**Conclusión: se cumple la cláusula de la condición 3 → M1 pasa a `NO_GO` tal como está planteada.** Para tener
búsqueda habría que, como mínimo, permitir `connect-src 'self'` y responder `search.json` con
`Access-Control-Allow-Origin: null`, que abre la lectura de ese fichero a cualquier documento con origen opaco. Ese es
justo el relajamiento que ADR-007 evita. Y aun así el script del tema falla con `localStorage`.

Replanteo (decisión nueva D-13):

| Opción | Qué supone |
|---|---|
| a) Descartar M1 | El visor Markdown de la SPA ya tiene árbol, buscador y navegación (1.12.0), y el ZIP se publica fuera con `zensical build`. Coste cero |
| b) Sitio sin búsqueda | Desactivar la búsqueda en el `zensical.toml` del build (PENDIENTE DE VERIFICAR que Zensical 0.1.x lo permite) y aceptar el error de `localStorage` (cosmético si no rompe la navegación; verificar). Aporta poco frente al visor |
| c) Relajar ADR-007 solo para `search.json` | `connect-src 'self'` + `Access-Control-Allow-Origin: null` en ese fichero; enmienda de ADR-007 y revisión de seguridad. Contradice el motivo de ADR-007 |

Recomendación: **a)**. Se retira del ROADMAP con el motivo.

**D-13 aprobada por el usuario el 2026-12-22: a) M1 descartada.** Orden restante: M6 → M2 → M5 → M3 → M4.

**Hallazgo aparte (no es de M1), PENDIENTE DE VERIFICAR con una ejecución real de la web:** con una conexión SQLite,
la documentación Markdown escribe la **ruta absoluta del fichero en el servidor** en `docs/index.md` (título),
`manifest.json`, `catalog.json`, `llms.txt` y `llms-full.txt`. La web pasa a util_bbdd la ruta ya resuelta dentro de
`UBW_FILES_DIR` (`connections.params.resolve_paths`), así que la verían todos los miembros del proyecto. Es la misma
clase de exposición que G23 (resuelto en la comparación con etiquetas propias). Si se confirma, sería un hueco nuevo
(G94): una etiqueta de la base de datos configurable en `DatabaseDocumentation`, como `source_label` en la
comparación. Hoy la web solo puede cambiar `site_name`.

---

## IMPLEMENT — M6 `RATE_LIMIT_*` administrable (2026-12-22)

Tras el commit de `2026-12-22-ajustes-web` (`5c40a6e`), que trae `SettingGroup` y ADR-018.

| Fichero | Cambio |
|---|---|
| `backend/app/domain/ratelimit_settings.py` (nuevo) | Grupo `RATE_LIMITS` con los rangos de D-11; `update_rate_limits` audita `session.rate_limits_update` |
| `backend/app/core/ratelimit.py` | `RuleSet` (inmutable) y `RateLimitRules` (`current`, `update(settings)` solo si cambian) |
| `backend/app/core/middleware.py`, `backend/app/main.py` | El middleware lee `rules.current` en cada petición; `app.state.rate_limit_rules` |
| `backend/app/api/deps.py` | `effective_settings_dep` actualiza las reglas con los ajustes efectivos que ya calcula |
| `backend/app/domain/admin_settings.py`, `domain/identity/audit.py` | Grupo en `effective`; acción `RATE_LIMITS_UPDATE` |
| `backend/app/api/v1/admin_rate_limits.py` (nuevo), `api/v1/__init__.py` | `GET`/`PATCH /api/v1/admin/rate-limits` (`sessions.manage`), `enabled` de solo lectura |
| `openapi/openapi.json`, `frontend/src/api/schema.d.ts` | Contrato y cliente regenerados |
| `frontend/src/features/admin/RateLimitsCard.tsx` (nuevo), `SessionsPage.tsx`, `useAdmin.ts`, `i18n/{es,en}/features.json` | Tarjeta «Límites de peticiones» en *Sesiones*, aviso si está desactivado, acción de auditoría traducida |
| Pruebas | `test_admin_settings.py` (+4), `test_hardening.py` (+2, constructor del middleware), `admin.test.tsx` (+1) |
| Documentación | Enmienda de ADR-018, `deployment.md`, `troubleshooting.md`, ayuda es/en, `CHANGELOG.md`, `.env.example`, `ROADMAP.md` |

Desviaciones del PLAN (justificadas):

- La acción de auditoría es `session.rate_limits_update`, no `rate_limits.update`: así entra en el filtro «Sesiones» de
  la auditoría y se traduce como `session.policy_update`.
- `PATCH` en lugar de `PUT`, como el resto de ajustes administrables.
- La recarga no depende solo del `PATCH`: la hace `effective_settings_dep` en cada petición que ya lee `app_settings`
  (sin consultas nuevas), así que vale también con varios procesos de la API.

Comprobaciones (2026-12-22, Windows):

| Comando | Resultado | Log |
|---|---|---|
| `ruff format --check`, `ruff check`, `mypy`, `export_openapi.py --check` | Sin incidencias (154 ficheros en mypy) | — |
| `pytest` completo | 1313 passed, 14 skipped, **1 failed** ajeno a M6 (ver abajo) | `build/logs/m6_pytest.txt` |
| `test_i18n.py`, `test_parquet_pages.py`, `test_upload_formats.py`, `test_upload_guard.py` tras la corrección | 103 passed | — |
| `npm run format:check`, `lint`, `typecheck`, `test`, `build` | Sin incidencias; 381 tests | `build/logs/m6_vitest.txt` |
| `zensical build --strict` | Sin incidencias | `build/logs/m6_zensical.txt` |

Fallo ajeno corregido: `test_user_facing_errors_carry_a_msg` marcaba `domain/uploads/files.py:198`
(`PublicError("invalid_config", …)`, de la sesión `2026-12-22-correcciones-auditoria`, commit `5c40a6e`): el código
del error es un literal posicional y la prueba lo toma por texto. Se pasa con nombre (`code=`, `msg=`), como el resto
de llamadas a `PublicError`. Sin cambio de comportamiento.

## IMPLEMENT — M2 ejecuciones guardadas (2026-12-22)

| Fichero | Cambio |
|---|---|
| `backend/app/db/models.py`, `backend/alembic/versions/0020_run_presets.py` (nuevo) | Tabla `run_presets` (nombre único por proyecto, `CASCADE` con el proyecto, `SET NULL` con el autor) |
| `backend/app/domain/runs/presets.py` (nuevo), `domain/runs/errors.py` | Servicio: crear (formulario o `from_run`), listar con validez, renombrar/cambiar parámetros, borrar, lanzar; errores 404/409/422 |
| `backend/app/domain/runs/service.py` | `enqueue(..., preset_id=None)`: `run.create` lleva `preset_id` |
| `backend/app/domain/identity/audit.py`, `i18n/catalog/runs.py` | `project.preset_create/_update/_delete`; títulos y mensajes es/en |
| `backend/app/api/v1/presets.py`, `schemas_presets.py` (nuevos), `api/v1/runs.py`, `api/v1/__init__.py` | CRUD bajo `/projects/{id}/presets`; lanzar en `runs.py` (`202`, `RunOut`), junto al resto de lanzamientos |
| `openapi/openapi.json`, `frontend/src/api/schema.d.ts` | Contrato y cliente regenerados |
| `frontend/src/features/presets/` (nuevo), `ProjectDetailPage.tsx`, `detailTabs.ts`, `RunDetailPage.tsx`, `help/helpMap.ts`, `i18n/{es,en}/features.json` | Pestaña «Ejecuciones guardadas», botón «Guardar ejecución» en el detalle (solo `form=True`) |
| Pruebas | `tests/api/test_presets.py` (13, incluye todas las operaciones `form=False`), `presets.test.tsx` (5) |
| Documentación | Ayuda es/en (`ejecuciones#guardadas`), `CHANGELOG.md`, `ROADMAP.md` |

Desviaciones del PLAN (justificadas):

- La acción de auditoría es `project.preset_*` (no `preset.*`): entra en el filtro «Proyectos» de la auditoría.
- Lanzar responde `202` (no `201`), como `POST /projects/{id}/runs` y `relaunch`.
- «Guardar como…» solo en el detalle de una ejecución (`from_run`), no en el formulario de lanzamiento: el formulario
  ya produce una ejecución, y guardar desde ella usa parámetros ya validados por el servidor. La API admite también
  `operation` + `params`.
- La validez se calcula al leer con `validate_params` y los alias del proyecto; los parámetros guardados nunca se
  reescriben solos (se corrigen con `PATCH`).
- Sin ADR nuevo: no hay decisión de arquitectura más allá de D-2/D-3.

Comprobaciones (2026-12-22, Windows):

| Comando | Resultado | Log |
|---|---|---|
| `ruff format --check`, `ruff check`, `mypy`, `export_openapi.py --check` | Sin incidencias (157 ficheros en mypy) | — |
| `pytest` completo | 1322 passed, 14 skipped, 10 failed + 2 errors: 1 de M2 (corregido) y 11 del bench local (ver abajo) | `build/logs/m2_pytest.txt` |
| `test_backup.py` tras la corrección | 7 passed | — |
| `npm run format:check`, `lint`, `typecheck`, `test`, `build` | Sin incidencias; 386 tests | `build/logs/m2_vitest.txt` |
| `zensical build --strict` | Sin incidencias | `build/logs/m2_zensical.txt` |

- `test_backup_and_restore_round_trip` fijaba la revisión de Alembic `0019`: pasa a `0020`.
- `tests/integration/test_bench_{dump,migrate}.py` (fuera del CI): el bench local estaba levantado y otro proceso lo
  usaba a la vez (`ubw_it_cliente` «already exists» / «doesn't exist»). En M6 el bench estaba apagado y se saltaron.
  No tocan código de M2; pendiente repetirlas con el bench en exclusiva.

## IMPLEMENT — M5 notificaciones (2026-12-22)

| Fichero | Cambio |
|---|---|
| `backend/app/db/models.py`, `alembic/versions/0021_notifications.py` (nuevo) | Tabla `notifications` (`CASCADE` con el usuario, `SET NULL` con la ejecución) y `users.notify_runs` (`none`/`long`/`all`, por defecto `long`, con `CHECK`) |
| `backend/app/domain/notifications.py` (nuevo) | `wants` (D-10), `notify_run_finished`, listar, recuento, marcar leídas, purga a 90 días |
| `backend/app/jobs/runner.py` | `finalize_run` crea el aviso en la misma transacción que el estado final |
| `backend/app/domain/runs/service.py` | `apply_retention` purga también las notificaciones antiguas |
| `backend/app/domain/identity/sessions.py`, `app/api/deps.py` | `resolve_session(touch=False)` y `PassiveSession`: el recuento no renueva la sesión |
| `backend/app/api/v1/notifications.py` (nuevo), `schemas.py`, `auth.py`, `domain/identity/users.py`, `api/v1/__init__.py` | Endpoints bajo `/auth/me/notifications`; `notify_runs` en `Me` y en las preferencias |
| `openapi/openapi.json`, `frontend/src/api/schema.d.ts` | Contrato y cliente regenerados |
| `frontend/src/features/notifications/` (nuevo), `app/Layout.tsx`, `i18n/{es,en}/core.json`, `test/api.ts` | Campana con recuento (30 s, pestaña visible), panel con lista, «Marcar todas» y preferencia |
| Pruebas | `tests/api/test_notifications.py` (14), `test_auth.py` y `test_backup.py` (campo y revisión), `notifications.test.tsx` (3) |
| Documentación | Ayuda es/en (`mi-cuenta#notificaciones`), enmienda de ADR-003, `CHANGELOG.md`, `ROADMAP.md` |

Desviaciones del PLAN (justificadas):

- Rutas bajo `/api/v1/auth/me/notifications` (no `/api/v1/me/...`): ahí viven ya `/auth/me`, sus preferencias y «Mi
  espacio».
- La preferencia está en el panel de la campana, no en una página de cuenta: es donde se ven los avisos.
- Hallazgo de seguridad no previsto en AUDIT_PLAN: el sondeo renovaba la sesión y anulaba el cierre por inactividad.
  Se resuelve con la sesión pasiva (enmienda de ADR-003) y una prueba que lo vigila.
- Sin `Notification` del navegador (era opcional en D-9): exige pedir permiso y no aporta con la campana.
- Una ejecución en cola cancelada a mano no avisa (se cierra en `cancel_run`, no en `finalize_run`); las demás
  cancelaciones avisan según la preferencia (`long`: si duró más de 1 minuto).
- Los textos de la campana van en `core.json`: la cabecera está en el paquete inicial (`coreKeys.test.ts`).

## IMPLEMENT — M3 ejecuciones programadas (2026-12-22)

| Fichero | Cambio |
|---|---|
| `backend/app/db/models.py`, `alembic/versions/0022_run_schedules.py` (nuevo) | Tabla `run_schedules` (una por ejecución guardada) y `runs.schedule_name` |
| `backend/app/domain/runs/schedules.py` (nuevo) | `next_run` (zoneinfo), alta, cambio, baja y `fire_due` (reserva por *compare-and-set*, omisiones, fallos y desactivación) |
| `backend/app/jobs/worker.py` | `schedules()` en cada `tick`, antes de `claim`; nunca para el worker |
| `backend/app/domain/runs/{presets,service,errors}.py`, `domain/notifications.py`, `domain/identity/audit.py`, `i18n/catalog/runs.py` | `schedule_id` en la auditoría de `run.create`, aviso `schedule_disabled`, `project.schedule_*` |
| `backend/app/api/v1/{schedules,schemas_schedules}.py` (nuevos), `runs.py`, `schemas*.py` | CRUD bajo `/projects/{id}/schedules`; `schedule_name` en `RunOut` |
| `frontend/src/features/schedules/` (nuevo), `PresetsTab.tsx`, `RunDetailPage.tsx`, `NotificationBell.tsx`, i18n | Columna «Programación», diálogo «Programar», origen en el detalle y aviso en la campana |
| Pruebas | `test_schedules_next_run.py`, `test_schedules.py`, `schedules.test.tsx` |
| Documentación | Ayuda es/en, `CHANGELOG.md`, `ROADMAP.md`, `deployment.md` |

Desviaciones y concreciones del PLAN:

- Una programación por ejecución guardada (`409` si ya tiene): una sola celda y un solo diálogo. Campos `time`,
  `weekday` y `day` en columnas en vez de `spec` JSON; sin `kind = cron` (D-4). El intervalo mínimo (D-5) se cumple solo.
- D-6 «solo el siguiente»: un disparo con menos de 1 h de retraso se lanza (un reinicio del worker no pierde la noche);
  con más, se omite. Omitir (retraso o anterior activa) no cuenta como fallo.
- Con la cola llena (`max_queued_per_user`, 5 por defecto) se reintenta durante esa hora sin contar como fallo: si no,
  seis programaciones a la misma hora desactivarían la sexta a la tercera noche.
- Los tres fallos seguidos son de lanzamiento. Una ejecución que se lanza y falla no cuenta: ya avisa M5.
- `owner` es quien la guardó por última vez: nadie reactiva una programación con la cuota y los permisos de otro.
- `last_error` guarda el `Msg` (ADR-015), no un código: la API lo da en el idioma de quien consulta.
- Si el worker muere entre reservar y encolar, ese disparo se pierde; el orden contrario podría lanzarlo dos veces.

Comprobaciones (2026-12-22, `build/logs/m3_*.txt`): estáticas y contrato sin diferencias; backend en seis partes
simultáneas, 1394 passed y 14 skipped (con el bench), más las 57 de los validadores corregidos después; frontend 397
passed (`--maxWorkers=8`: con un proceso por núcleo, en una máquina de 32, caducan esperas); zensical `--strict`; E2E
25 specs en una instancia aparte, con `schedules.spec.ts` nuevo: el worker lanzó la programación a su hora
(12:08:00.04). Migración `0022`: bajada a `0021` y subida, sin errores. AUDIT_CODE: `AUDIT_CODE_M3.md`.

## IMPLEMENT — M4 tokens de API personales (2026-12-22)

| Fichero | Cambio |
|---|---|
| `backend/alembic/versions/0023_api_tokens.py`, `db/models.py` | Tabla `api_tokens` |
| `backend/app/domain/identity/tokens.py` (nuevo) | Emitir, validar, listar y revocar |
| `backend/app/api/deps.py`, `upload_guard.py`, `core/{security,middleware}.py` | `api_token`, `@allow_token`, CSRF, límites y auditoría con el prefijo del token |
| `backend/app/api/v1/{tokens,schemas_tokens}.py` (nuevos), `runs.py`, `projects.py`, `presets.py`, `operations.py` | Rutas de gestión y 23 endpoints marcados (21 de lectura, 2 de lanzamiento) |
| `backend/app/domain/identity/{permissions,users,roles}.py` | Permiso `tokens.use` y revocación al perder el acceso |
| `frontend/src/features/tokens/` (nuevo), `SessionsPage.tsx`, menú, i18n | «Tokens de API» en la cuenta y en *Administración → Sesiones* |
| Pruebas | `test_tokens.py`, `tokens.test.tsx`, `e2e/tokens.spec.ts` |

Desviaciones y concreciones del PLAN:

- Rutas propias bajo `/auth/me/tokens`, como las notificaciones, y no `/me/tokens`.
- Revocar **borra** la fila, como las sesiones, sin `revoked_at`: no hay un estado que olvidar comprobar. La auditoría
  conserva quién y cuándo.
- `@allow_token` en el endpoint en vez de `require_scope` en cada ruta: lo no marcado queda cerrado.
- Lanzar no incluye cancelar ni relanzar (D-7). Crear pide la contraseña (S-1 de `SECURITY_REVIEW_M4.md`).
- Quitar `tokens.use` a un rol también revoca los tokens de sus usuarios.
