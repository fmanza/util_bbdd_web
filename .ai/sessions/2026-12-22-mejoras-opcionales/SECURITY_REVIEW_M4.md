# SECURITY_REVIEW — M4 tokens de API personales (2026-12-22)

## PLAN

Alcance: cambios de M4 sobre `4def9cf`. Backend: `app/api/deps.py`, `api/upload_guard.py`, `api/v1/tokens.py`,
`schemas_tokens.py`, endpoints con `@allow_token`, `core/middleware.py`, `core/security.py`,
`domain/identity/{tokens,users,roles,audit,permissions}.py`, migración `0023`. Frontend: `features/tokens/`.
Foco: autenticación, autorización, secretos y abuso. Revisión hecha por la misma sesión que implementó M4: no es
independiente.

## AUDIT_PLAN

| # | Hipótesis | Resultado |
|---|---|---|
| H1 | Un token llega a una ruta no prevista (o a una futura) | Descartada: sin `@allow_token` se rechaza; una prueba llama a todas las rutas de OpenAPI con el token de un administrador |
| H2 | Un token lanza una escritura en destino | Descartada: 403 en las cinco operaciones `form=False`, y no se marca `relaunch` |
| H3 | Un token crea o revoca tokens | Descartada: rutas sin marcar |
| H4 | IDOR sobre proyectos, ejecuciones o tokens ajenos | Descartada: mismos servicios y membresía que la sesión; 404 |
| H5 | Saltarse CSRF o mezclar credenciales | Descartada: solo un token válido, en una ruta marcada, evita CSRF; con cookie, 400 |
| H6 | El secreto acaba en BD, logs, auditoría o caché | Descartada: prueba sobre el fichero SQLite y los registros; `gcTime: 0` en la SPA |
| H7 | Un token sobrevive a la pérdida de acceso | Descartada para desactivar, cambiar de rol y quitar el permiso. Ver S-1 y S-3 |
| H8 | Tokens inventados esquivan el límite de peticiones | Descartada: cuentan por IP |
| H9 | Una sesión robada se convierte en acceso duradero | **Confirmada**: S-1 |

## AUDIT_CODE

### S-1 — MEDIUM — Una sesión abierta bastaba para crear un token de un año. Corregido

`api/v1/tokens.py` (`create_token`). Quien use un navegador desatendido o robe la cookie crea un token; la víctima cambia
la contraseña, que cierra las demás sesiones pero no revoca tokens (D-8), y el atacante sigue leyendo sus proyectos.
Remediación: el alta exige `current_password`; los fallos se auditan y comparten el límite por IP con los del inicio de
sesión. Prueba: `test_an_open_session_is_not_enough_to_create_a_token`.

### S-2 — LOW — Contador de tokens no válidos sin límite de memoria con el rate limiting desactivado. Corregido

`api/deps.py` (`api_token`) anotaba cada fallo aunque nadie limpiara el contador. Ahora solo con el límite activo.

### S-3 — LOW — Restaurar una copia recupera los tokens revocados después de hacerla. Documentado

Inherente a la copia. Aviso en `docs/guides/deployment.md`: revisarlos tras restaurar.

### S-4 — LOW — La URL firmada del sitio HTML sobrevivía a la revocación. Corregido durante la implementación

`GET /runs/{id}` devolvía `site_url`, válida un rato sin credenciales. Con un token va vacía.

### Riesgo residual aceptado

- D-8: cambiar o restablecer la contraseña no revoca los tokens. La ayuda lo dice al usuario y al administrador.
- Un seguimiento en vivo (`/events`) ya abierto continúa hasta que termina la ejecución aunque se revoque el token; igual
  que con una sesión.
- Un token muestra la lista de ejecuciones guardadas y los nombres de los proyectos de su usuario.

### Anteriores a M4 (corregidos después, en `[Unreleased]` tras la 3.8.0)

- **P-1 — LOW** — `core/middleware.py` (`_rate_limit`): una cookie de sesión inventada tiene su propia cuenta con el
  límite de sesión, así que variarla esquiva el límite de las peticiones anónimas. No da acceso; el inicio de sesión tiene
  su propio límite por IP. Remediación: contar por IP las cookies no válidas, como los tokens.
- **P-2 — LOW** — `POST /auth/password` no limita los intentos con la contraseña actual incorrecta (sí los audita).
  Remediación: `limit_password_failures`, ya disponible en `api/v1/auth.py`.

**Veredicto:** sin `CRITICAL` ni `HIGH`. S-1 y S-2 corregidos y S-3 documentado: no bloquea el merge.

## VERSION

- [x] Pruebas de S-1 y S-4 en `tests/api/test_tokens.py`
- [x] Enmienda de ADR-003, ayuda y guía de despliegue
