# REQUEST

## Session metadata
- id: 2026-12-22-correcciones-auditoria
- fecha: 2026-12-22
- rama: develop
- skill: security_review → remediación (`security(backend)`) + `fix(backend)`
- fase solicitada: PLAN y AUDIT_PLAN; IMPLEMENT tras aprobación

## Solicitud original saneada
«Prepara el plan de corrección de todo» (2026-12-22), tras el AUDIT_CODE independiente de `18a98d3` y `aa64f83`:
`2026-12-22-isolated-forkserver/AUDIT_CODE.md` y `2026-12-22-security-parquet-paginas/AUDIT_CODE.md`.

## Objetivo operativo de esta sesión
- Cerrar S-5 a S-10 de `aa64f83` (veredicto RECHAZADO) y el hallazgo nuevo S-11 (medido al preparar este plan).
- Cerrar F-1 a F-3 de `18a98d3` (veredicto APROBADO CON CONDICIONES).

## Restricciones explícitas
- Sin `resource.setrlimit` (S-4 de `2026-12-22-security-parquet-paginas`).
- La sesión `worker-mem-limit` (`2026-12-22-ajustes-web`) tiene cambios sin commit en la web: no se tocan sus ficheros
  y el commit solo incluye los de esta sesión.
- Sin cambio de contrato HTTP; la web no modifica util_bbdd; sin commit salvo petición.

## Resultado esperado
- `PLAN_AUDIT_PLAN.md` aprobado; después IMPLEMENT, AUDIT_CODE (con las pruebas de concepto) y cierre.
