# REQUEST

## Session metadata

- id: 2026-12-17-tech-debt-3.2.2
- fecha: 2026-12-17
- rama: develop
- skill: tech_debt + version_closure
- fase solicitada: inventario de deuda técnica, implementación, pendientes, util_bbdd 9.0.1 y release

## Solicitud original saneada

`/tech-debt` (todo el repo, análisis + IMPLEMENT, se autoriza romper la API, sin síntomas concretos); «implementa B1 a
B7 menores» y commit; PLAN y AUDIT_PLAN de los tres pendientes (Mantine 9.9.1, saltos mayores, G83) e implementarlos
con un commit por ítem; redactar la petición de G83 para util_bbdd; tras publicarse util_bbdd 9.0.1, subirla, push y
revisar el CI (`testTimeout` de vitest si hay timeouts); `/version-closure` → v3.2.2, release completa.

## Objetivo operativo de esta sesión

- Reducir la deuda técnica sin cambiar el comportamiento ni la API HTTP.
- Consumir util_bbdd 9.0.1 y retirar el rodeo de G83.
- Publicar util_bbdd_web 3.2.2.

## Restricciones explícitas

- No modificar util_bbdd; huecos a `docs/plan/UTIL_BBDD_GAPS.md`.
- Sin commits ni push salvo petición; sin `git add -A`.
- Dependencias con la política de antigüedad (corte `exclude-newer` 2026-12-10).

## Resultado esperado

- Commits en `develop`, CI en verde, tag y release `v3.2.2`; esta carpeta con su `TRACEABILITY.md`.
