# REQUEST

## Session metadata
- id: 2026-12-21-w12-forkserver
- fecha: 2026-12-21
- rama: develop
- skill: spike → new_feature (Fase B, B-7 del plan `util_bbdd/.ai/sessions/2026-12-20-ola16-pendientes/`)
- fase solicitada: medición de la línea base, PLAN y AUDIT_PLAN

## Solicitud original saneada
«Sí, súbelo y sigue con B-6 y B-7 de la web» (2026-12-21).

## Objetivo operativo de esta sesión
- W-12: arrancar cada job con `forkserver` y precarga en lugar de `spawn`.

## Restricciones explícitas
- Condición de entrada: medición del arranque actual de un job (línea base): hecha, en `MEDICION.md`.
- Puerta de salida: arranque de job −50 % sin fugas de memoria.

## Resultado esperado
- `MEDICION.md` con la línea base; PLAN + AUDIT_PLAN aprobados; después IMPLEMENT, AUDIT_CODE y cierre.
