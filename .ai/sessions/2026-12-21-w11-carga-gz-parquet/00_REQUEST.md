# REQUEST

## Session metadata
- id: 2026-12-21-w11-carga-gz-parquet
- fecha: 2026-12-21
- rama: develop
- skill: new_feature (Fase B, B-6 del plan `util_bbdd/.ai/sessions/2026-12-20-ola16-pendientes/`)
- fase solicitada: PLAN y AUDIT_PLAN

## Solicitud original saneada
«Sí, súbelo y sigue con B-6 y B-7 de la web» (2026-12-21).

## Objetivo operativo de esta sesión
- W-11: admitir `.csv.gz` y Parquet en la carga bulk, con tope de tamaño descomprimido.
- Resolver `upload_max_mb` frente a `bulk_max_rows`: con los valores por defecto, 1 000 000 de filas en `.csv` no
  caben en 50 MB.

## Restricciones explícitas
- Condición de entrada: plan propio aprobado, con tope de tamaño descomprimido.
- Puerta de salida: suites de la web en verde y carga de 1M de filas desde `.csv.gz`.
- La web no modifica util_bbdd; solo `backend/app/integrations/util_bbdd/` lo importa.

## Resultado esperado
- PLAN + AUDIT_PLAN aprobados; después IMPLEMENT, AUDIT_CODE y cierre en esta carpeta.
