# SOLICITUD

## Metadatos de la sesión
- id: 2026-12-18-ola15-rendimiento-tipos
- fecha: 2026-12-18
- rama: `develop` (`8370766`, 3.2.2, util_bbdd 9.0.1 fijada)
- skill: new_feature (coordinada desde util_bbdd)
- fase solicitada: PLAN y AUDIT_PLAN únicamente

## Solicitud original saneada
Plan, a partir de las propuestas de util_bbdd (`util_bbdd/.ai/sessions/2026-12-17-propuestas-rendimiento-bulk-dump/PROPUESTAS_MEJORA.md`),
que tenga en cuenta la API y la web y lo coordine todo: por fases, cada una con su commit, y una sola subida de versión en
cada proyecto. PLAN y AUDIT_PLAN. El usuario autoriza modificar util_bbdd_web desde la sesión de util_bbdd.

## Objetivo operativo de esta sesión
- Definir la parte web de la ola 15: historias de la parte A (API de util_bbdd 9.0.1) y de la parte B (util_bbdd 9.1.0).
- Encajarlas con la ADR-006: la fijación de 9.1.0 solo después de su release, con validación local previa sin fijar.
- Una sola subida de versión de la web (3.2.2 → 3.3.0).

## Restricciones explícitas
- Solo PLAN y AUDIT_PLAN; sin IMPLEMENT hasta aprobación.
- Reglas de `.github/SHARED_INSTRUCTIONS.md`, salvo la regla 1, que no aplica en este sentido: la sesión es de util_bbdd y
  el usuario autoriza tocar la web. Los huecos se siguen registrando en `docs/plan/UTIL_BBDD_GAPS.md`.
- Sin commits ni push en esta fase.

## Resultado esperado
- `PLAN.md` (parte web) en esta carpeta, que remite al plan maestro
  `util_bbdd/.ai/sessions/2026-12-18-ola15-rendimiento-tipos/PLAN_AUDIT_PLAN.md`.
- Fila en `.ai/sessions/INDEX.md`.
