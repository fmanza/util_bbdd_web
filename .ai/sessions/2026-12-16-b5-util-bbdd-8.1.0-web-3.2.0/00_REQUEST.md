# REQUEST

## Session metadata
- id: 2026-12-16-b5-util-bbdd-8.1.0-web-3.2.0
- fecha: 2026-12-16
- rama: util_bbdd `release/8.1.0` (desde `develop` 119e2ab); web `feat/util-bbdd-8.1.0` (desde `develop` 5df9cff)
- skill: new_feature (web) + version_closure (util_bbdd)
- fase solicitada: PLAN + AUDIT_PLAN; detenerse antes de IMPLEMENT

## Solicitud original saneada
«Sí, empieza B5» — bloque B5 del plan `2026-12-15-plan-pendientes`: publicar util_bbdd 8.1.0 y la web 3.2.0.

## Objetivo operativo de esta sesión
- util_bbdd 8.1.0 publicada (tag, release con wheel y `.sha256`) con B6, B2, B3 y B4.
- Web 3.2.0 con util_bbdd 8.1.0 fijada y los parámetros nuevos documentados y probados.
- Notas de B3 y B4 de la sesión anterior (sin commit) incluidas en la 3.2.0.

## Restricciones explícitas
- No modificar util_bbdd desde la web; solo `integrations/util_bbdd/` importa util_bbdd.
- Push, merge, tag y release solo con petición expresa; sin `git add -A`.
- Detenerse tras AUDIT_PLAN.

## Resultado esperado
- `PLAN.md` (PLAN + AUDIT_PLAN) en esta carpeta; tras la aprobación, IMPLEMENT, AUDIT_CODE y VERSION en
  `TRACEABILITY.md`.
