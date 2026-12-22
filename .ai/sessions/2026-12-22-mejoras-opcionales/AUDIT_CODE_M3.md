# AUDIT_CODE — M3 ejecuciones programadas

Agentes: Code Auditor + Frontend Reviewer. Solo lectura. Fecha: 2026-12-22.

## PLAN

- **Alcance**: cambios sin commit sobre `11f1f23`: `domain/runs/schedules.py`, `api/v1/{schedules,schemas_schedules}.py`,
  `jobs/worker.py`, `db/models.py`, migración `0022`, `domain/notifications.py`, `domain/runs/{presets,service,errors}.py`,
  `i18n/catalog/runs.py`; `features/schedules/`, `PresetsTab.tsx`, `RunDetailPage.tsx`, `NotificationBell.tsx` y los
  textos es/en.
- **Contexto**: § M3 de `PLAN_AUDIT_PLAN.md` (D-3 a D-6; riesgos A-1, A-3, A-5, T-3, T-4, S-7).
- **Foco**: todo, con revisión específica de los mensajes de internacionalización.

## AUDIT_PLAN

| Riesgo | Tipo | Qué se comprueba |
|---|---|---|
| Programar una escritura en una BD destino (A-1) | Seguridad | Que solo se lancen ejecuciones guardadas (`form=True`) |
| Lanzar con permisos que ya no se tienen, o de otro proyecto | Seguridad | `_launch`, `get_schedule`, `owner` |
| Doble disparo o disparo perdido (T-3) | Concurrencia | `_claim` y lo que se escribe después de reservar |
| Una excepción para el worker | Técnico | `Worker.schedules`, `fire_due` |
| Textos sin traducir, engañosos o con distinto sentido en es/en | i18n | Claves, marcadores, a quién se dirige cada texto y dónde se muestra |

## AUDIT_CODE

### Verificado sin hallazgo

- **Escrituras**: `presets.launch` vuelve a pasar por `_spec` (`form=True`) antes de `enqueue`; no hay otro camino.
- **Permisos**: `_launch` exige usuario activo y `get_membership` + `editor` en cada disparo. `get_schedule` responde 404
  a las de otro proyecto. Un cambio pasa la programación a nombre de quien lo hace.
- **Doble disparo**: `UPDATE … WHERE next_run_at = :visto`; probado con dos sesiones.
- **Worker**: `fire_due` aísla cada programación y `Worker.schedules` captura el resto.
- **Contrato**: `export_openapi --check` sin diferencias; `schema.d.ts` regenerado.
- **i18n, estructura**: mismas claves y marcadores en es y en (`features.json`, `core.json`, catálogo del backend);
  ningún texto visible escrito en el código; `last_error` se compone en el idioma de quien consulta.

### Hallazgos

| # | Severidad | Hallazgo | Evidencia |
|---|---|---|---|
| F-1 | Media (i18n) | **La auditoría muestra la clave en crudo.** `AuditPage` traduce `admin.audit.actions.<acción>` y faltan las cuatro `project.schedule_*`: se vería `project.schedule_create` en los dos idiomas. Ninguna prueba lo vigila | `AuditPage.tsx:60`; `features.json:280` (es, en); `audit.py` `PROJECT_SCHEDULE_*` |
| F-2 | Media (i18n) | **El motivo del fallo se dirige a la persona equivocada.** `last_error` reutiliza textos en segunda persona: «**Tu** rol en el proyecto no permite esta acción», «**Tienes** 5 ejecuciones en cola». Los lee cualquier miembro, y hablan de quien guardó la programación. Si este ya no es miembro, dice «Proyecto no encontrado» | `schedules.py:326-332`; `identity.py:27-28`, `runs.py:50` |
| F-3 | Media | **Reponer el disparo con la cola llena puede pisar un cambio del usuario.** Tras `rollback` se escribe `next_run_at = planned` sin condición: si entre medias alguien la desactivó o cambió la hora, se pierde ese cambio de próxima | `schedules.py:326` |
| F-4 | Baja (i18n) | **Texto repetido**: «No se lanzó la última vez: No se lanzó porque…» (igual en inglés) | `ScheduleSummary.tsx:45`; `schedules.missed`, `schedules.previous_active` |
| F-5 | Baja (i18n) | **Esperando sitio en la cola** se muestra como «No se lanzó la última vez», cuando sigue pendiente | `ScheduleSummary.tsx:45` |
| F-6 | Baja (i18n) | «Se lanza en nombre de ana. Al guardar pasa a lanzarse en el tuyo» también si el que mira es ana | `ScheduleModal.tsx:130` |
| F-7 | Baja (i18n) | Inglés incoherente: `Disabled` en la tabla y «turned off» en la campana y el diálogo. La lista vacía de la campana y el nombre de la preferencia solo hablan de ejecuciones, y *Ninguna* también calla las programaciones desactivadas | `features.json:2048`; `core.json` `notifications.*` |
| F-8 | Baja (UX) | «Quitar programación» borra sin confirmar; la regla del proyecto pide confirmación en las acciones destructivas | `ScheduleModal.tsx:139` |
| F-9 | Baja (i18n) | `ScheduleUpdate` lanza `ValueError` con texto en español: el usuario recibe el genérico «Valor no válido» (ADR-015.4 pide `PydanticCustomError` con clave). Mismo caso, anterior a M3, en `schemas_presets.py:38,40` y `schemas.py:619` | `schemas_schedules.py:50` |

### Tests que faltan

- Que cada acción de `AuditAction` tenga su texto en es y en (F-1).
- Cambio de la programación entre la reserva y la reposición (F-3).

**Veredicto:** `APROBADO CON CONDICIONES` — corregir F-1 a F-9 antes del commit.

### Correcciones (2026-12-22)

F-1 a F-9 corregidos en el mismo cambio. Además:

- F-1: faltaban también los textos de otras 13 acciones anteriores a M3 (`role.*`, `template.*`, `upload.*`,
  `storage.*`, `run.delete`, `project.runs_delete`, `connection.params_migrate`). Lo vigila
  `frontend/src/i18n/auditActions.test.ts`.
- F-9: corregidos también los tres `ValueError` anteriores a M3, a petición del usuario. Lo vigilan dos pruebas nuevas
  en `backend/tests/unit/test_i18n.py`.

## VERSION

Sin commit propio: M3 aún no está confirmada y las correcciones van en su `feat`.
