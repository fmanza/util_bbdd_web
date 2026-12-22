# ADR-003 — Autenticación por sesión en cookie con CSRF

- **Estado**: Aceptado (implementado en la Fase 1, 0.2.0)
- **Fecha**: 2026-10-19
- **Modificado por**: [ADR-014](ADR-014-roles-y-permisos.md) (los roles dejan de ser `admin`/`user`: roles con
  permisos de un catálogo)

## Contexto

SPA y API se sirven desde el mismo origen. Se necesitan usuarios, roles y revocación inmediata (un admin debe poder
cerrar la sesión de otro).

## Decisión

- **Sesión de servidor** (tabla `sessions`, identificador aleatorio de 256 bits) en cookie
  `HttpOnly; Secure; SameSite=Lax; Path=/`, rotada al iniciar sesión, con caducidad por inactividad y absoluta.
- **CSRF** con token de doble envío (cookie no `HttpOnly` + cabecera `X-CSRF-Token`) en métodos no seguros.
- Contraseñas con **Argon2id** (`pwdlib[argon2]`); bloqueo temporal tras intentos fallidos.
- Primer admin creado por CLI; sin credenciales por defecto.
- **No JWT**: no aporta nada con un solo origen y complica la revocación; los tokens personales para CI (mejora
  opcional) serán tokens opacos almacenados con hash.

## Consecuencias

- Una consulta a `sessions` por petición (barata en SQLite con índice).
- En desarrollo sin HTTPS, `Secure` se desactiva solo con `UBW_ENVIRONMENT=development`.

## Notas de implementación (Fase 1)

- En `sessions` se guarda el **SHA-256 del token**, no el token: una copia de `config.db` no permite suplantar
  sesiones.
- CSRF de **doble envío firmado**: con sesión, el token es `HMAC-SHA256(ubw_app_secret_key, token_de_sesión)`, lo que
  anula la inyección de cookies desde subdominios. Antes del login, `GET /api/v1/auth/csrf` entrega un token
  aleatorio (protege el propio login).
- Login con un único error genérico (usuario inexistente, desactivado, bloqueado o contraseña mala) y verificación
  contra un hash ficticio para igualar tiempos.
- `last_seen_at` se actualiza como mucho una vez por minuto (SQLite tiene un único escritor).
- Cambiar la contraseña cierra las demás sesiones del usuario; desactivar o restablecer la contraseña cierra todas.
- Debe quedar siempre un admin activo (`409`); un admin no puede desactivarse ni quitarse el rol. Desde la 1.22.0 un
  usuario sin proyectos ni conexiones en uso también se puede borrar ([ADR-013](ADR-013-borrado-de-usuarios.md)).
- Pendiente para la Fase 10: prefijo `__Host-` en las cookies y *rate limiting* por IP del login.

## Enmienda 2026-10-23 (1.0.0): prefijo `__Host-` y rate limiting del login

Lo «pendiente para la Fase 10» está hecho. Con `Secure` (todo entorno salvo `development`) las cookies son
`__Host-ubw_session` y `__Host-ubw_csrf` (ASVS 3.4.4); en `development`, sin prefijo. El login limita por IP los
intentos por minuto y los fallidos en 15 minutos (`UBW_RATE_LIMIT_LOGIN_PER_MINUTE`, `UBW_RATE_LIMIT_LOGIN_FAILURES`;
429 con `Retry-After`), además del bloqueo por cuenta.

## Enmienda 2026-12-22: consultas pasivas

La campana de notificaciones (sesión `2026-12-22-mejoras-opcionales`, M5) pide el recuento de no leídas cada 30 s.
Como toda petición autenticada renueva `last_seen_at`, una pestaña abierta mantendría viva la sesión para siempre y
anularía el cierre por inactividad. `resolve_session(..., touch=False)` y la dependencia `PassiveSession`
(`app/api/deps.py`) validan la sesión igual pero no la renuevan; solo las usa `GET /api/v1/auth/me/notifications/count`.
Cualquier otro sondeo automático nuevo debe usarlas también.

## Enmienda 2026-12-22: tokens de API personales

Tokens opacos para CI (M4). `ubw_pat_` + 256 bits aleatorios; en `api_tokens` solo su SHA-256 y 8 caracteres para
reconocerlo. Se ve una vez, al crearlo.

- **Cerrado por defecto**: una ruta solo admite un token si su endpoint lleva `@allow_token("<ámbito>")`
  (`app/api/deps.py`); las demás responden 403. `tests/api/test_tokens.py` fija la lista y llama a todas las rutas con el
  token de un administrador. Marcar una ruta nueva es una decisión de seguridad.
- **Ámbitos**: `runs:read` y `runs:launch`. Lanzar solo admite operaciones con formulario: las escrituras en una BD
  destino exigen una persona que vea la vista previa y confirme.
- **Validez**, en cada petición: no caducado, usuario activo y rol con `tokens.use`. Además se aplican sus permisos y su
  membresía de siempre. Desactivar al usuario, cambiarle el rol o quitar `tokens.use` a su rol **borra** sus tokens;
  cambiar la contraseña, no (D-8).
- **Crear** uno pide la contraseña y exige una sesión: ni una sesión robada ni otro token bastan. Los fallos cuentan con
  los del inicio de sesión para el límite de la IP.
- **CSRF**: no se exige con un token válido, porque el navegador no envía `Authorization` por su cuenta. Sesión y token en
  la misma petición: 400.
- **Límites**: cada token cuenta como una sesión; los no válidos cuentan además por IP, para que inventar tokens no
  esquive el límite.
- **Auditoría**: `token.create`, `token.revoke`, `token.revoke_all`, y `api_token` (el prefijo) en lo que se haga con uno.

## Enmienda 2026-12-22: cookies sin comprobar y contraseña actual

- Una sesión tiene su propia cuenta de peticiones solo cuando la aplicación la ha comprobado (`SlidingWindowLimiter.trust`,
  al iniciar sesión y en cada petición autenticada; se olvida tras una hora). Hasta entonces su cookie cuenta como
  anónima, por IP. Tras un reinicio, la primera petición de cada sesión cuenta así.
- Los fallos con la contraseña actual al cambiarla se suman a los del inicio de sesión para el límite de la IP.
