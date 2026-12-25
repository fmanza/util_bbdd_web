# Revisión OWASP ASVS 4.0.3 — nivel 2 (release 1.0.0)

- **Fecha**: 2026-10-23 (Fase 10)
- **Alcance**: API (`backend/app`), SPA (`frontend/src`), imagen Docker y despliegue con Docker Compose tras un proxy
  TLS. util_bbdd se trata como dependencia (ADR-006).
- **Método**: revisión del código y de la configuración por capítulo. Cada control se prueba en el CI (tests de API y
  Vitest) o en la E2E contra la imagen. Dependencias auditadas con `npm audit` y `pip-audit` (job `audit` del CI,
  [.github/workflows/ci.yml](https://github.com/fmanza/util_bbdd_web/blob/develop/.github/workflows/ci.yml)).
- **Resultado**: sin hallazgos CRITICAL ni HIGH abiertos. Los corregidos en esta fase están marcados **Corregido** y
  tienen test; los riesgos aceptados están al final.
- **Evidencias revisadas**: 2026-11-23, contra la 1.21.0. Ningún veredicto cambia; se actualizan las evidencias
  de la CSP (hash del puente del visor Markdown, 1.15.0), las subidas (rechazo por cabeceras, 1.10.1) y las
  preferencias de la cuenta (`PATCH /api/v1/auth/me/preferences`, 1.21.0), y se añade 8.2.2.
- **Evidencias de control de acceso revisadas**: 2026-12-17, contra la 3.2.0, solo en V1 (punto único de control de
  acceso), V4 (4.1.x y 4.3.1) y 8.2.2: roles con permisos (ADR-014) en lugar de `AdminUser`, y todas las claves de
  `localStorage`. No es una nueva revisión completa; ningún veredicto cambia.

## V1 Arquitectura

| Control | Estado | Evidencia |
|---|---|---|
| Capas y dependencias definidas | Cumple | `.ai/architecture.md`; `tests/unit/test_architecture.py` (capas, ACL de util_bbdd) |
| Decisiones de seguridad documentadas | Cumple | ADR-003 (sesiones), ADR-004 (cifrado), ADR-007 (sitio aislado), ADR-008/009/010 (escritura), ADR-014 (roles y permisos) |
| Un único punto de control de acceso | Cumple | `api/deps.py` (`CurrentUser`, `require_permission(...)` y sus alias `UserManager`, `RoleManager`, `AuditReader`…, `csrf_protect`), `get_membership`/`get_access` por rol |

## V2 Autenticación

| Control | Estado | Evidencia |
|---|---|---|
| 2.1.1–2.1.2 longitud 12–128 | Cumple | `passwords.check_policy`, `UBW_PASSWORD_MIN_LENGTH` |
| 2.1.7 contraseñas comunes o filtradas | **Corregido** | Lista local del NCSC (45 578 entradas, sin llamadas externas): `domain/identity/data/` |
| 2.2.1 anti-automatización | **Corregido** | Bloqueo por cuenta (ADR-003) + límite por IP de intentos y fallos de login (`test_hardening.py`) |
| 2.4.1 almacenamiento | Cumple | Argon2id (pwdlib), rehash al cambiar parámetros |
| 2.5.x recuperación | Cumple | Sin autoservicio: el admin restablece y se revocan las sesiones |
| 2.2.3/2.7 MFA | Riesgo aceptado | Ver al final |
| Mensajes genéricos y mismo tiempo | Cumple | Mismo error para usuario inexistente, desactivado o bloqueado; `burn_verification` |

## V3 Sesiones

| Control | Estado | Evidencia |
|---|---|---|
| 3.2.1 token nuevo al autenticar | Cumple | Rotación en el login (`test_auth.py`) |
| 3.2.3 token no almacenado en claro | Cumple | Solo SHA-256 en `sessions` |
| 3.3.1–3.3.2 caducidad por inactividad y absoluta | Cumple | `UBW_SESSION_IDLE_MINUTES` / `UBW_SESSION_ABSOLUTE_HOURS` |
| 3.3.3 cerrar las demás sesiones al cambiar la contraseña | Cumple | `change_password` revoca las demás |
| 3.3.4 ver y cerrar sesiones activas | Cumple | *Sesiones* (usuario y admin) |
| 3.4.1–3.4.3 `Secure`, `HttpOnly`, `SameSite` | Cumple | `set_auth_cookies` |
| 3.4.4 prefijo `__Host-` | **Corregido** | `__Host-ubw_session` y `__Host-ubw_csrf` con TLS (E2E `security.spec.ts`) |
| 3.5.x CSRF | Cumple | Doble envío firmado con HMAC de la sesión en todo método no seguro de `/api/v1` |

## V4 Control de acceso

| Control | Estado | Evidencia |
|---|---|---|
| 4.1.x denegar por defecto, en el servidor | Cumple | Dependencias por ruta; roles de proyecto `owner`/`editor`/`viewer` y permisos del rol de cada usuario (`domain/identity/permissions.py`, ADR-014): 403 si el rol no tiene ninguno de los que pide la ruta |
| 4.2.1 IDOR | Cumple | Recursos de otro proyecto → 404 (tests por fase: runs, uploads, conexiones); las preferencias solo de la propia cuenta, sin identificador de usuario (`test_update_preferences_only_changes_own_account`) |
| 4.3.1 administración | Cumple | `require_permission(...)` por área de administración (`users.manage`, `roles.manage`, `audit.read`…); E2E de usuario sin administración y de miembros con rol |
| Operaciones destructivas | Cumple | Regla 6 de SHARED: permiso + owner + modo seco + confirmación (ADR-008/009/010) |

## V5 Validación, sanitización y codificación

| Control | Estado | Evidencia |
|---|---|---|
| 5.1.x validación de entrada | Cumple | Pydantic con `extra="forbid"`, patrones de identificadores y límites |
| 5.2.x HTML no confiable | Cumple | React escapa; Markdown y HTML generados en iframes `sandbox` con CSP propia (ADR-007); el visor Markdown limpia el HTML con DOMPurify |
| 5.2.6 SSRF | Cumple | Allowlist de destinos (en Oracle, todos los del `dsn`, leídos con el driver, y sin proxy), bloqueo de metadatos cloud (Fase 2) |
| 5.3.4 inyección SQL | Cumple | SQLAlchemy con parámetros; SQL libre solo de lectura con `sqlglot` (en SQL Server, además, comprobación de palabras reservadas) y transacción de solo lectura |
| 5.3.x rutas de fichero | Cumple | Parámetros de ruta confinados a `UBW_FILES_DIR`; workspace con rutas seguras |

## V7 Errores y registro

| Control | Estado | Evidencia |
|---|---|---|
| 7.1.1–7.1.2 sin secretos ni datos sensibles | Cumple | Mensajes de motor saneados (`_engine_message`, `redact_values`); `test_auth.py` comprueba que el token no se registra |
| 7.1.3 eventos de seguridad | Cumple | `audit_log` (login, bloqueo, permisos, escrituras en destino); el cambio de tema no se audita por no tener efecto en la seguridad (`test_update_preferences_is_not_audited`) |
| 7.1.4 formato común con contexto | **Corregido** | JSON con `request_id` y ruta plantilla; `X-Request-ID` en respuestas y *problem details* |
| 7.4.1 errores genéricos | Cumple | *Problem details* sin trazas; 500 sin detalle |

## V8 Protección de datos

| Control | Estado | Evidencia |
|---|---|---|
| 8.2.1 caché de respuestas sensibles | **Corregido** | `Cache-Control: no-store` en `/api` salvo descargas con política propia |
| 8.2.2 almacenamiento del navegador | Cumple | En `localStorage` solo preferencias de interfaz, nada sensible: tema (`ubw-color-scheme`, `public/color-scheme.js` y `app/colorScheme.ts`), idioma (`ubw-language`, `i18n/index.ts`), menú lateral (`ubw.nav.collapsed`, `ubw.nav.folded`, `app/Layout.tsx`; se lee la antigua `ubw.nav.adminOpened`) y la guía de inicio oculta (`ubw.home.gettingStarted`, `help/GettingStarted.tsx`); sin `sessionStorage`. La sesión va en cookie `HttpOnly` |
| 8.3.x datos en reposo | Cumple | Secretos de conexión con Fernet (ADR-004); copias sin claves (`app.cli backup`) |
| 8.3.4 datos sensibles en URL | Cumple con nota | Solo el sitio HTML usa URL firmada y temporal (ADR-007) |

## V9 Comunicaciones

| Control | Estado | Evidencia |
|---|---|---|
| 9.1.x TLS | Cumple (despliegue) | Proxy TLS obligatorio fuera de localhost (`deployment.md`); HSTS en producción con HTTPS |
| Confianza en cabeceras del proxy | **Corregido** | `FORWARDED_ALLOW_IPS` explícito en el compose |

## V10 Código malicioso e integridad

| Control | Estado | Evidencia |
|---|---|---|
| 10.3.2 integridad de dependencias | **Corregido** | Locks con hash; util_bbdd desde la release con SHA-256 en `uv.lock` (ADR-006) |
| Edad mínima de versiones | Cumple | `exclude-newer` y `npm --before` (excepciones justificadas) |

## V12 Ficheros

| Control | Estado | Evidencia |
|---|---|---|
| 12.1.x tamaño y bombas zip | Cumple | `UBW_UPLOAD_MAX_MB`, tamaño descomprimido de `.xlsx`, `.csv.gz` (medido por bloques en la subida) y Parquet (pie y tamaño leído sin expandir diccionarios) (Fase 9 y W-11; administrables, ADR-012); subida sin sesión, sin CSRF, sin `Content-Length` o demasiado grande rechazada solo con las cabeceras, sin escribir en disco (`api/upload_guard.py`, 401/403/411/413) |
| 12.2.1 tipo real | Cumple | Contenido verificado; macros rechazadas |
| 12.3.x nombres y rutas | Cumple | Nombre propio (`<ulid>.<ext>`), fuera de la raíz web |
| 12.5.x | Cumple | Descargas con `nosniff`, CSP `sandbox` y `Content-Disposition` |

## V13 API

| Control | Estado | Evidencia |
|---|---|---|
| 13.1.x | Cumple | Mismo origen, sin CORS; métodos explícitos por ruta |
| 13.2.x JSON | Cumple | Pydantic; tipos de contenido fijados por FastAPI |
| Exposición del esquema | **Corregido** | `/api/openapi.json` y `/api/docs` solo fuera de producción |
| Límites de uso | **Corregido** | Rate limiting por sesión/IP y de subidas; 429 con `Retry-After` |

## V14 Configuración

| Control | Estado | Evidencia |
|---|---|---|
| 14.1.x build reproducible | Cumple | Imagen multi-stage con versiones fijas; contenedor `read_only`, sin capacidades, usuario sin privilegios |
| 14.2.1 componentes sin vulnerabilidades conocidas | **Corregido** | opentelemetry-api 1.45.1 (CVE-2026-114603) y Vite 8.3.4; ver riesgos para mariadb. Desde la 2.1.1, job `audit` del CI (`pip-audit` y `npm audit`, también semanal; [guía](../guides/onboarding_dev.md#auditoría-de-dependencias)); desde la 2.2.0, Trivy sobre la imagen (paquetes de Debian y de Python) |
| 14.3.2 sin modo depuración ni cabecera `Server` | Cumple | `--no-server-header`, `/api/docs` fuera de producción |
| 14.4.x cabeceras | **Corregido** | CSP de la SPA (`script-src 'self'` y el hash del puente del visor Markdown, `MARKDOWN_BRIDGE_SHA256` en `core/middleware.py`; sin `'unsafe-inline'`), `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP, `frame-ancestors 'none'`; la E2E falla ante una violación de CSP |
| 14.5.x | Cumple | Sin CORS; `X-Request-ID` validado |

## Riesgos aceptados

| Riesgo | Motivo | Mitigación |
|---|---|---|
| Sin MFA propio | Despliegue en red interna; el ROADMAP no lo incluye | Poner delante un proxy con SSO/MFA si se expone fuera de la red interna |
| `style-src 'unsafe-inline'` | Mantine inyecta `<style>` y atributos `style` | `script-src 'self'` sin `'unsafe-inline'` (solo el hash del puente del visor Markdown); sin datos de usuario como CSS |
| Rate limiting en memoria por proceso | `web` es un solo proceso uvicorn | Con varios procesos se multiplica el límite (documentado); el bloqueo por cuenta está en la BD |
| `mariadb` 1.1.15 (PYSEC-2026-217) | Aviso del C API con `big5` y escape manual; OSV marca la 1.1.15 y PyPI ya no (2026-12-24). Revisar el 2027-02-26 | La web no escapa a mano (parámetros enlazados) y usa `utf8mb4` |
| Contenido de negocio en artefactos | Es el propósito de la aplicación (SQL generado, rechazos, ficheros subidos) | Visibles solo para los miembros del proyecto; retención configurable |
