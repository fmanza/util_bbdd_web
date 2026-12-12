# REQUEST

## Session metadata
- id: 2026-12-12-parametros-readiness
- fecha: 2026-12-12
- rama: `chore/util-bbdd-7.2.1` (web 2.14.0 + W-15.0, util_bbdd 7.2.1)
- skill: new_feature (PLAN + AUDIT_PLAN) con huecos de util_bbdd
- fase solicitada: PLAN y AUDIT_PLAN de todo; sin IMPLEMENT

## Solicitud original saneada
1. Revisión de los parámetros de los motores: ya se separan los obligatorios de los opcionales; revisar por motor si
   se puede normalizar esta información quedándonos solo con lo necesario. Se puede romper el API, pero debe ser muy
   usable y directo para quien lo usa.
2. Readiness del motor: ver si se puede incluir más información para una correcta parametrización de la base de datos
   por motor; ver los últimos cambios que pedían comprobaciones en bulk; se puede buscar información en internet.
3. W-15.1 (aviso de UPDATE fila a fila) y W-15.2 (desactivar índices en la carga), pendientes en la web.
4. PLAN y AUDIT_PLAN de todo.

## Objetivo operativo de esta sesión
- Inventario por motor de los parámetros de conexión de util_bbdd 7.2.1 y de cómo los usa la web.
- Inventario de las comprobaciones de `EngineReadinessAdvisor` y de lo que falta para preparar la BD (bulk incluido).
- PLAN + AUDIT_PLAN de W-15.1, W-15.2, la normalización de parámetros y el readiness ampliado, con los huecos nuevos
  de util_bbdd y las decisiones para el usuario.

## Restricciones explícitas
- Solo PLAN y AUDIT_PLAN: detenerse y esperar aprobación antes de IMPLEMENT.
- Se admite romper la API (util_bbdd y la HTTP de la web) si el resultado es más usable.
- Regla 1: util_bbdd no se modifica desde la web; los huecos van a `docs/plan/UTIL_BBDD_GAPS.md` (al aprobar).

## Resultado esperado
- `.ai/sessions/2026-12-12-parametros-readiness/{00_REQUEST,PLAN,TRACEABILITY}.md`.
