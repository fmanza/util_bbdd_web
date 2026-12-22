# REQUEST

## Session metadata
- id: 2026-12-22-security-parquet-cabeceras
- fecha: 2026-12-22
- rama: develop
- skill: security_review → remediación (`security(backend)`)
- fase solicitada: PLAN y AUDIT_PLAN; IMPLEMENT tras aprobación

## Solicitud original saneada
«Sigue con el pendiente de Parquet con las recomendaciones» (2026-12-22). La revisión
`2026-12-22-security-parquet-paginas` midió un hallazgo HIGH (S-1) y uno MEDIUM (S-2). Su paso 4 pide planificar la
remediación en una sesión aparte.

## Objetivo operativo de esta sesión
- Cerrar S-1: que la validación de un Parquet no descomprima más de `upload_max_uncompressed_mb`.
- Cerrar S-2: límite de memoria por contenedor.

## Restricciones explícitas
- La mitigación aprobada (M-1, subproceso con `setrlimit`) no es viable (S-4). Esta sesión propone M-4 y **espera
  aprobación** antes de IMPLEMENT.
- Sin cambio de contrato HTTP; la web no modifica util_bbdd; sin commit salvo petición.

## Resultado esperado
- `PLAN_AUDIT_PLAN.md` aprobado; después IMPLEMENT, AUDIT_CODE (con los ficheros de la prueba de concepto) y cierre.
