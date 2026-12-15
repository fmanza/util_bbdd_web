# REQUEST

## Session metadata
- id: 2026-12-15-rendimiento-excel-recuentos
- fecha: 2026-12-15
- rama: `fix/oracle-client-mode` (con el hotfix 3.0.1 sin confirmar); la implementación irá en una rama propia
- skill: new_feature (rendimiento de la lectura de Excel y de los recuentos de la carga bulk)
- fase solicitada: PLAN + AUDIT_PLAN

## Solicitud original saneada
1. «Analizar el motivo por el que en el proyecto "Ejecución Carga bulk" en subir 400 registros tarda 55 segundos, la
   vista previa ha tardado mucho también y la lectura del fichero también. Dame solo información.»
2. Tras el diagnóstico: «PLAN y AUDIT_PLAN de los puntos 2 a 4».

Los puntos 2 a 4 del diagnóstico son:

- 2: abrir el Excel una sola vez por lectura.
- 3: lector de Excel `calamine`.
- 4: no pagar el `COUNT(*)` de tablas grandes.

El punto 1 (subir el fichero como CSV o con la hoja sola) no requiere código.

## Objetivo operativo de esta sesión
- PLAN de los puntos 2 a 4, con las mediciones del diagnóstico.
- AUDIT_PLAN con riesgos, decisiones para el usuario y veredicto.

## Restricciones explícitas
- Detenerse tras AUDIT_PLAN y esperar aprobación antes de IMPLEMENT.
- Regla 1: no modificar util_bbdd.
- Decisión D12-5: los recuentos del destino se mantienen como defensa.
- Sin commits ni push salvo petición.

## Resultado esperado
`.ai/sessions/2026-12-15-rendimiento-excel-recuentos/` con `00_REQUEST.md`, `PLAN.md` (PLAN + AUDIT_PLAN) y
`TRACEABILITY.md`.
