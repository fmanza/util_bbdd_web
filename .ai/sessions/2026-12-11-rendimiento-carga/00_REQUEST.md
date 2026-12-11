# REQUEST

## Session metadata
- id: 2026-12-11-rendimiento-carga
- fecha: 2026-12-11
- rama: `test/logout-menu-hidden` (desde `develop` en `98bfda5`, web 2.13.2); la implementación irá en una rama nueva
- skill: new_feature (mejoras de rendimiento de la carga bulk) + huecos de util_bbdd
- fase solicitada: PLAN + AUDIT_PLAN (con mediciones)

## Solicitud original saneada
1. «Revisar la carga de datos masiva y buscar mejorar el rendimiento por motor, solo información.»
2. Tras el informe: «Sí, planifícalas» (las mejoras de la web y los huecos de util_bbdd).
3. «Si necesitas medir tiempo hazlo.»
4. «Tenemos pendiente de subir un test de cierre de sesión, incluirlo en esta subida.»

## Objetivo operativo de esta sesión
- Medir por fases la vista previa y la carga de la web en los 5 motores del banco y SQLite (SQL Server con pymssql y
  con pyodbc), para ordenar las mejoras por su efecto real.
- PLAN de las mejoras en la web (sin util_bbdd nuevo) y de los huecos que debe resolver util_bbdd (G71+), con sus
  entregas, tests y documentación.
- AUDIT_PLAN con riesgos, decisiones para el usuario y veredicto.
- Incluir en la misma entrega el arreglo pendiente de `frontend/src/features/auth/auth.test.tsx` (cierre de sesión).

## Restricciones explícitas
- Regla 1: no modificar util_bbdd; sus huecos van a `docs/plan/UTIL_BBDD_GAPS.md`.
- La carga sigue siendo atómica salvo aceptación expresa (ADR-010, G36); no se retiran las defensas de D12-5.
- Detenerse tras AUDIT_PLAN y esperar aprobación antes de IMPLEMENT.
- Sin commits ni push salvo petición.

## Resultado esperado
- `.ai/sessions/2026-12-11-rendimiento-carga/` con `00_REQUEST.md`, `PLAN.md` (PLAN + AUDIT_PLAN) y `TRACEABILITY.md`.
- Mediciones en `build/logs/bulk_perf/` (`results.jsonl`, `run.log`, script de medición).
