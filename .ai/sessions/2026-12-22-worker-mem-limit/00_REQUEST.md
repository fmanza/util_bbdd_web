# REQUEST

## Session metadata
- id: 2026-12-22-worker-mem-limit
- fecha: 2026-12-22
- rama: `claude/nice-franklin-8ba68e` (worktree desde `develop`, `18a98d3`)
- skill: medición → `new_feature` acotado (`feat(docker)` / `fix(backend)` según D-5)
- fase solicitada: PLAN y AUDIT_PLAN; se detiene a la espera de aprobación

## Solicitud original saneada
Sesión lanzada desde otra sesión de Claude Code. La revisión de seguridad `2026-12-22-security-parquet-paginas` (S-2)
vio que Compose no limitaba la memoria de ningún contenedor. Su remediación (`2026-12-22-security-parquet-cabeceras`,
D-4) puso `mem_limit` en `web` (2 GB por defecto, `UBW_WEB_MEM_LIMIT`; la validación de un Parquet legítimo de 1M de
filas llega a 435 MB) y dejó `worker` sin tope (`UBW_WORKER_MEM_LIMIT=0`) porque nadie ha medido el pico de los jobs
grandes. Esta sesión da el dato para fijarlo.

## Objetivo operativo de esta sesión
1. Inventario de los jobs del worker y de cuáles pueden tener picos altos de memoria, con los topes de la carga
   (`UBW_UPLOAD_MAX_MB`, `UBW_UPLOAD_MAX_UNCOMPRESSED_MB`), la carga con plan paralelo y el Excel.
2. Plan de medición reproducible del pico por job y del contenedor entero (cgroup `memory.peak`, VmHWM de cada
   proceso), con concurrencia (`UBW_WORKER_CONCURRENCY`).
3. Propuesta del valor por defecto (o fórmula por concurrencia), qué ve el usuario si se supera y qué documentar
   (`docs/guides/deployment.md` › «Ficheros grandes en la carga», `.env.example`, `CHANGELOG.md`).

## Restricciones explícitas
- PLAN → AUDIT_PLAN y parada; decisiones como D-n con recomendación; veredicto GO / GO_CONDICIONAL / NO_GO.
- Sin commits ni push salvo petición; nunca `git add -A`.
- No modificar util_bbdd (`C:\Desarrollo\python\libs\util_bbdd`, solo lectura).
- Logs `.txt` en `build/logs/`. Respuestas en español.

## Dependencia con otra sesión
El `mem_limit` de los dos servicios, sus variables en `.env.example` y el párrafo de `deployment.md` son cambios **sin
commit** en el checkout principal (sesión `2026-12-22-security-parquet-cabeceras`). Este worktree parte de `18a98d3` y
no los tiene. IMPLEMENT se hace sobre `develop` una vez confirmados esos cambios (ver D-7).

## Resultado esperado
- `PLAN_AUDIT_PLAN.md` con inventario, plan de medición listo para ejecutar, decisiones y veredicto.
- Tras aprobación: medición (logs en `build/logs/`, `MEDICION.md` en la sesión), cambio de Compose/documentación y
  cierre.
