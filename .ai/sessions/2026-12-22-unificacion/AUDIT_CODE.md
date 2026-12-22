# AUDIT_CODE — M5 notificaciones al terminar una ejecución (`4e01963`)

Agentes: Code Auditor + Frontend Reviewer. Solo lectura. Fecha: 2026-12-22.

## PLAN

- **Alcance**: `git diff 2bbe9e1..4e01963` (30 ficheros, +1460/−14).
- **Backend**: `app/domain/notifications.py`, `alembic/versions/0021_notifications.py`, `app/db/models.py`,
  `app/api/v1/notifications.py`, `app/api/v1/{__init__,auth,schemas}.py`, `app/api/deps.py`,
  `app/domain/identity/{sessions,users}.py`, `app/jobs/runner.py`, `app/domain/runs/service.py`,
  `tests/api/test_{notifications,auth,backup}.py`.
- **Frontend**: `features/notifications/{NotificationBell.tsx,useNotifications.ts,notifications.test.tsx}`,
  `app/Layout.tsx`, `i18n/{es,en}/core.json`, `test/api.ts`, `api/schema.d.ts`.
- **Contrato y documentación**: `openapi/openapi.json`, ADR-003, ayuda `mi-cuenta.md` es/en, CHANGELOG, ROADMAP.
- **Contexto**: § M5 e «IMPLEMENT — M5» de `2026-12-22-mejoras-opcionales/PLAN_AUDIT_PLAN.md` (D-9, D-10, S-6).
- **Foco**: todo.

## AUDIT_PLAN

| Riesgo | Tipo | Qué se comprueba |
|---|---|---|
| El sondeo de 30 s mantiene viva una sesión abandonada | Seguridad | `PassiveSession` y `resolve_session(touch=False)` |
| Ver o marcar notificaciones ajenas (IDOR) | Seguridad | Filtros por `user_id` en lista, recuento y lectura |
| Fuga de datos en `params` (parámetros, mensajes, secretos) | Seguridad | Contenido de `params` (S-6) |
| Una ejecución termina sin avisar, o avisa dos veces | Funcional | Todos los caminos a estado final |
| Un fallo del aviso rompe el cierre de la ejecución o el worker | Técnico | Transacción y propagación de excepciones |
| La migración no es reversible en SQLite | Técnico | `upgrade`/`downgrade` de la 0021 frente a la 0015 |
| Contrato desalineado | Contrato | `export_openapi --check`, `schema.d.ts` |
| Accesibilidad e i18n de la campana | Frontend | Nombres accesibles, `aria-live`, foco, claves es/en |

## AUDIT_CODE

### Verificaciones sin hallazgo (confirmadas)

- **Sesión pasiva**: `backend/app/api/deps.py:106-119` valida igual que `current_session` y solo omite la
  renovación (`backend/app/domain/identity/sessions.py:79`). La caducidad y el borrado de sesiones caducadas siguen
  igual. Solo la usa `GET …/count` (`backend/app/api/v1/notifications.py:38-41`). Lo cubre
  `test_count_does_not_keep_the_session_alive`.
- **IDOR**: la lista, el recuento y la lectura filtran por `Notification.user_id == user.id`
  (`backend/app/domain/notifications.py:80`, `:87`, `:103`). Las ids ajenas se ignoran sin dar error y sin revelar
  si existen. Lo cubre `test_only_own_notifications_are_seen_and_marked`. La ruta no admite id de usuario.
- **Datos en `params`**: solo operación, proyecto, estado, código de error y duración
  (`backend/app/domain/notifications.py:58-65`). No lleva parámetros, mensajes ni rutas.
- **Validación de la lectura**: `NotificationsRead` (`backend/app/api/v1/schemas.py:605-617`) exige `ids` o
  `all: true`, no los dos ni ninguno; `extra="forbid"`; como mucho 100 ids.
- **Caminos a estado final**: todos pasan por `finalize_run`: `runner.py:244/247/251/256` y
  `worker.py:168/210/244`. La excepción es la cancelación de una ejecución en cola
  (`backend/app/domain/runs/service.py:392`), que no avisa a propósito (está documentado en el docstring del módulo).
  `finalize_run` es idempotente con `only_if_running`, así que no hay avisos duplicados.
- **Migración**: la 0021 sigue el patrón de la 0015 (`ADD COLUMN` con `CHECK` en la columna; `DROP COLUMN` válido
  en SQLite porque el `CHECK` es de esa misma columna). `PRAGMA foreign_keys=ON` (`backend/app/db/session.py:18`)
  hace efectivos `CASCADE` y `SET NULL`. `test_backup.py` espera la revisión 0021.
- **Contrato**: `export_openapi.py --check` sin cambios pendientes (`build/logs/unificacion_backend_static.txt`);
  `schema.d.ts` está regenerado y el frontend solo usa tipos generados (`useNotifications.ts:7-8`).
- **Frontend**:
  - El botón tiene nombre accesible con el recuento (`NotificationBell.tsx:111-118`, con `aria-expanded` y
    `aria-haspopup`).
  - El panel se nombra con `aria-labelledby` (`:124-128`) y gestiona el foco con `trapFocus` y `returnFocus`
    (`:106-107`).
  - Hay estados de carga, vacío y error (`:140-147`, `:167`).
  - Las claves están en es/en, en `core.json`.
  - El sondeo no corre con la pestaña oculta, y la lista solo se pide con el panel abierto
    (`useNotifications.ts:15-32`).
  - Las mutaciones invalidan la caché (`:39`, `:48`).
  - No hay `any` ni `dangerouslySetInnerHTML`.

### Hallazgos

| Id | Severidad | Tipo | Evidencia | Hallazgo |
|---|---|---|---|---|
| F-1 | MEDIUM | Robustez (confirmado el camino; el disparador es hipotético) | `backend/app/jobs/runner.py:193`, `backend/app/jobs/worker.py:230-246`, `:417-422` | Ver el detalle debajo de la tabla. |
| F-2 | LOW | Tests | `backend/tests/api/test_notifications.py` | Faltan casos de extremo a extremo: preferencia `none` con el worker, usuario desactivado (`notifications.py:51`), cancelación en cola sin aviso y `run_id` a `NULL` al borrar la ejecución (`SET NULL`). `wants` sí está parametrizado (`:91`). |
| F-3 | INFO | i18n / RFC 9457 | `backend/app/api/v1/schemas.py:616` | `ValueError` con texto literal: el 422 sale con el genérico `validation.value_error` («Valor no válido.»), no con un mensaje propio. Es el mismo patrón que M2 (`schemas_presets.py:38-40`) y es coherente, así que no requiere cambio. |
| F-4 | INFO | Accesibilidad | `frontend/src/features/notifications/NotificationBell.tsx:99` | La región `aria-live` anuncia el recuento en la primera carga si hay notificaciones sin leer. Es aceptable (WCAG 4.1.3); basta con anotarlo. |

**Detalle de F-1.** `notify_run_finished` corre dentro de `finalize_run`, antes del `commit` y sin aislar: si lanza
una excepción inesperada (un error de programación o de datos), se pierde el cierre de la ejecución.

- **En el hijo** (camino de éxito, `runner.py:256`, fuera del `try`): el proceso sale con excepción, `reap()` la
  cierra como `worker_crash` y vuelve a llamar a `notify_run_finished`.
- **En el proceso del worker**: `reap()` no protege esa llamada, la excepción sale de `tick()` y `run_forever`
  termina. El worker se para y detiene todos los jobs en curso como `interrupted`.

Una función secundaria, el aviso, puede así tumbar la principal. Hoy no hay ningún caso conocido que la haga fallar.

### Resto de criterios

- **Concurrencia (SQLite)**: el aviso se inserta en la misma transacción corta que el estado final. Sin escrituras
  adicionales fuera de ella; `purge_old` va en la transacción de la retención.
- **Rendimiento**: índice `(user_id, created_at)` para la lista y el recuento; el recuento es un `COUNT` por usuario
  cada 30 s por pestaña visible, despreciable.
- **Tipado**: `mypy --strict` sin errores (159 ficheros); `params` como `dict[str, Any]` en el modelo y el esquema,
  y el frontend lo estrecha con un tipo local (`NotificationBell.tsx:39-44`).
- **Suites**: backend 1348 passed / 14 skipped (`build/logs/m5_pytest.txt`); frontend 389 passed y build
  (`build/logs/unificacion_frontend.txt`); `zensical build --strict` sin incidencias.

**Veredicto:** `APROBADO CON CONDICIONES`

Condición: corregir F-1. Hay que aislar el aviso para que un fallo de `notify_run_finished` no impida cerrar la
ejecución ni pare el worker. Por ejemplo:

- `db.begin_nested()` + `except Exception` con `logger.warning(..., exc_info=True)` en `notify_run_finished`, o en
  su llamada desde `finalize_run`;
- un test que fuerce la excepción y compruebe que la ejecución acaba en su estado y que el worker sigue.

F-2 es recomendable en el mismo cambio. F-3 y F-4 no requieren acción.

## VERSION

Cambio derivado propuesto:

```text
fix(backend): el aviso de fin de ejecución no impide cerrarla ni para el worker

- notify_run_finished en un SAVEPOINT; un fallo se registra y no se propaga (F-1)
- Tests: fallo forzado del aviso, preferencia none, usuario desactivado,
  cancelación en cola sin aviso y run_id a NULL (F-2)
```

Pruebas sugeridas: `pytest tests/api/test_notifications.py tests/api/test_runs.py`; suite completa del backend
antes del cierre de versión.

## Corrección de F-1 y F-2 (2026-12-22, aprobada por el usuario)

- **F-1**:
  - `notify_run_finished` (`backend/app/domain/notifications.py`) vuelca primero los cambios de `run` fuera del
    SAVEPOINT. Así, un fallo propio del cierre se sigue propagando.
  - El aviso (`_build` + `add`) va en `db.begin_nested()`. Cualquier excepción deshace solo el SAVEPOINT, se
    registra («Aviso de fin de ejecución no creado», `exc_info=True`) y no se propaga.
- **F-2**: cinco tests nuevos en `backend/tests/api/test_notifications.py`:
  - fallo forzado del INSERT del aviso: la ejecución queda `failed` con su código, no hay aviso y el warning queda en
    el log;
  - preferencia `none` con un fallo;
  - usuario desactivado;
  - cancelación en cola sin aviso;
  - borrado de la ejecución: la notificación se conserva con `run_id` a `NULL`.
- `test_notifications.py`: 19 passed. ruff, mypy (159 ficheros) y `export_openapi --check` sin incidencias. La suite
  completa está en `build/logs/unificacion_pytest_f1.txt`.
