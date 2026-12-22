# Unificación del trabajo en curso — PLAN

## Session metadata

- id: 2026-12-22-unificacion
- fecha: 2026-12-22
- rama: develop
- skill: coordinación (→ AUDIT_CODE + version_closure)
- solicitud: «Quiero unificar todo el trabajo que se está realizando en esta nueva sesión» (propuesta aprobada por el
  usuario el 2026-12-22)

## Objetivo

Una sola sesión coordinadora para util_bbdd_web: sin escrituras simultáneas en el árbol de `develop`, una suite y un
AUDIT_CODE sobre el `HEAD` final y un único cierre de versión con todo lo que hay en `[Unreleased]`.

## Estado de partida (2026-12-22)

`develop` en `2bbe9e1`, **1 commit por delante** de `origin/develop` (M2 sin subir). Worktree
`claude/nice-franklin-8ba68e` (`7d5f87c`) ya fusionado en `develop` (`c5c7a91`) y sin cambios.

Sin commit en el árbol (sesión *Huecos pendientes WEB y API*, M5 notificaciones):

- `backend/app/db/models.py`, `backend/app/domain/runs/service.py`, `backend/app/jobs/runner.py`
- `backend/alembic/versions/0021_notifications.py`, `backend/app/domain/notifications.py` (nuevos)

### Sesiones de la web y su pendiente

| Sesión | Estado | Pendiente que se trae aquí |
|---|---|---|
| Huecos pendientes WEB y API | en curso → pausa pedida | M5 notificaciones a medias (API, `notify_runs`, sondeo sin renovar la sesión, frontend, contrato) |
| AUDIT_CODE de los cuatro pendientes tras 9.4.0 | en curso → se deja terminar | Veredicto y hallazgos; se incorporan a la tabla de abajo |
| Traspaso util_bbdd y util_bbdd_web | esperando CI | CI de `d2a0667` |
| Preparar los pendientes tras util_bbdd 9.4.0 | inactiva | — (push `8244857..d2a0667` hecho) |
| Medir el pico de memoria de los jobs del worker | inactiva | Pruebas de integración contra el bench sin resultado |
| UBW_WORKER_MEM_LIMIT parametrización web | inactiva | VERSION de `2026-12-22-ajustes-web`; repetir la suite completa (`test_i18n`) |
| Contenedores locales sin uso | inactiva | — |

### Sesiones `.ai/sessions` del día

| Sesión | Estado | Pendiente |
|---|---|---|
| `2026-12-22-ajustes-web` | GO_CONDICIONAL, commits `5c40a6e`, `8244857` | VERSION; suite completa |
| `2026-12-22-worker-mem-limit` | GO, `60f7d56` + merge `c5c7a91` | `memory_warning` avisa también en INSERT paralelo (fuera de alcance → deuda) |
| `2026-12-22-correcciones-auditoria` | condición cumplida (`d2a0667`) | Entrada en INDEX.md y TRACEABILITY |
| `2026-12-22-isolated-forkserver` | `18a98d3`, AUDIT_CODE APROBADO CON CONDICIONES | F-1..F-3 cerrados en `5c40a6e`; confirmar en el AUDIT_CODE único |
| `2026-12-22-security-parquet-paginas` / `-cabeceras` | `aa64f83` RECHAZADO → corregido en `5c40a6e`/`34b4b69` | Confirmar en el AUDIT_CODE único |
| `2026-12-22-mejoras-opcionales` | M1 descartada; M6 (`94b4454`) y M2 (`2bbe9e1`) hechas | M5 en curso; M3 y M4 sin empezar; bench de integración en exclusiva |

## Pasos

1. **Congelar**: *Huecos pendientes* para y entrega el estado de M5; *AUDIT_CODE* termina y entrega su veredicto.
   Nadie más escribe en el árbol de `develop`.
2. **M5 notificaciones** (aquí): terminar backend, `export_openapi.py` + `npm run gen:api`, frontend, i18n es/en,
   tests; commit propio `feat: …`.
3. **Suites completas** sobre el `HEAD` resultante (backend, frontend, `zensical build --strict`); integración contra
   el bench con el bench en exclusiva. Logs en `build/logs/unificacion_*.txt`.
4. **AUDIT_CODE único** de `origin/develop..HEAD` más lo que quede abierto de los AUDIT_CODE del día.
5. **`/version-closure`**: una MINOR con todo `[Unreleased]`; TRACEABILITY de esta sesión con las directrices;
   INDEX.md con las sesiones del día.
6. **Limpieza** (con confirmación del usuario): borrar el worktree y la rama `claude/nice-franklin-8ba68e`; archivar
   las sesiones de la web cerradas; push solo si el usuario lo pide.

M3 (ejecuciones programadas) y M4 (tokens de API) quedan fuera de esta versión: empiezan después del cierre.

## Registro

| Fecha | Paso | Resultado |
|---|---|---|
| 2026-12-22 | 1 | Pausa pedida a *Huecos pendientes* y resultado pedido a *AUDIT_CODE* |
| 2026-12-22 | 1 | *Huecos pendientes* parada. M5 implementada sin commit: modelo `Notification` + `User.notify_runs`, migración `0021`, API `/auth/me/notifications` (lista, `count`, `read`), `PassiveSession` (el `count` no renueva la sesión), campana con sondeo de 30 s, ayuda es/en, enmienda de ADR-003, CHANGELOG. Frontend 389/389; ruff, mypy y `export_openapi --check` sin incidencias. Pendiente: suite completa del backend (en curso → `build/logs/m5_pytest.txt`) y `zensical build --strict` (después, nunca en paralelo con pytest; al acabar, `uv sync --frozen`) |
| 2026-12-22 | 1 | *AUDIT_CODE* terminado sobre `2bbe9e1` limpio (`git archive`): backend Linux 1234 passed / 114 skipped / 0 failed, mypy 157 ficheros, OpenAPI al día; frontend 386 passed y build; zensical `--strict` sin incidencias (`build/logs/push_develop_*.txt`, comprobados). Veredictos: `18a98d3` APROBADO CON CONDICIONES (F-1..F-3 corregidos); `aa64f83` RECHAZADO → S-5..S-11 corregidos en `5c40a6e`/`34b4b69`; remediación APROBADO CON CONDICIONES, condición cumplida sobre `8244857`. Aviso: con la suite del backend en paralelo, `bulk.test.tsx` y `tableFilter.test.tsx` caen por timeout de 5 s |
| 2026-12-22 | 2 | M5 verificada aquí: backend completo con M5 en Windows 1348 passed / 14 skipped / 0 failed (`build/logs/m5_pytest.txt`); `zensical build --strict` sin incidencias (`build/logs/unificacion_zensical.txt`); `uv sync --frozen` hecho. Revisados `PassiveSession`/`resolve_session(touch=False)`, endpoints y `NotificationsRead` (exige `ids` o `all`, no ambos; solo las propias). Commit `4e01963` (aprobado por el usuario), sin push |
| 2026-12-22 | 3 | Sobre `4e01963`: frontend format, lint, typecheck, 389 passed (53 ficheros) y build (`build/logs/unificacion_frontend.txt`); backend ruff format/check, mypy 159 ficheros y `export_openapi --check` sin incidencias (`build/logs/unificacion_backend_static.txt`). pytest: el de M5 corrió sobre el mismo contenido (1348 passed). Integración contra el bench: anotada aquí como no ejecutada por error; ver el paso 5 |
| 2026-12-22 | 4 | AUDIT_CODE de `4e01963` (`AUDIT_CODE.md`): APROBADO CON CONDICIONES. Condición F-1 (MEDIUM): aislar `notify_run_finished` para que un fallo no deje la ejecución sin cerrar ni pare el worker. F-2 (LOW) tests; F-3/F-4 informativos |
| 2026-12-22 | 4 | F-1 y F-2 corregidos (aprobado por el usuario): aviso en SAVEPOINT que no propaga + 5 tests; `test_notifications.py` 19 passed; estáticas sin incidencias; suite completa → `build/logs/unificacion_pytest_f1.txt` |
| 2026-12-22 | 4 | Suite completa del backend con F-1/F-2: 1353 passed / 14 skipped / 0 failed (`build/logs/unificacion_pytest_f1.txt`); commit `fix(backend)` aprobado por el usuario |
| 2026-12-22 | 5 | CI de `d2a0667` en verde (run 51023321994). Las pruebas del bench sí corrieron en `unificacion_pytest_f1.txt` (bench levantado, sin otro proceso): solo se saltan 10 casos exclusivos de otro motor. Versión 3.6.0 sincronizada; detalle en `TRACEABILITY.md` |
| 2026-12-22 | 5 | Suites sobre 3.6.0 en verde (1353 / 389) e imagen comprobada. Commit de release, push, publicación, despliegue local y limpieza pedidos por el usuario |
| 2026-12-22 | 5 | `919c6c5` subido; CI en rojo solo en `e2e` (run 51040655300): `name: 'Ejecuciones'` coincide también con «Ejecuciones guardadas» (M2). Selectores con `exact: true` en 6 specs; E2E local 24 passed. Publicación en espera del nuevo CI |
| 2026-12-22 | 5 | CI de `72c1b2b` en verde (run 51044121068, seis jobs). 3.6.0 publicada: `main` y tag `v3.6.0` en `72c1b2b`, release de GitHub |
| 2026-12-22 | 6 | util_bbdd 9.4.0 en `develop` (`[Unreleased]`), hash igual al de la release: backend 1353 passed / 14 skipped en seis partes simultáneas (4 min 35 s; `build/logs/ubb940_*.txt`), frontend 389, zensical y estáticas sin incidencias |
| 2026-12-22 | 7 | CI de `main` (`72c1b2b`) y `develop` (`11f1f23`) en verde. 3.6.0 desplegada en local (8080): copia previa comprobada, BD `0019` → `0021`, mismos datos. 15 sesiones archivadas, worktree e imágenes `mem` y `backend-dev` borrados. Traspaso al día en util_bbdd (`934f240f`). M3 sigue en `2026-12-22-mejoras-opcionales` |
