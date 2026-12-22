# REQUEST

## Session metadata
- id: 2026-12-22-isolated-forkserver
- fecha: 2026-12-22
- rama: develop (solo lectura)
- skill: refactor
- fase solicitada: PLAN y AUDIT_PLAN, sin IMPLEMENT

## Solicitud original saneada
Pendiente 5 de `util_bbdd/.ai/HANDOFF.md` § 3: pasar a `forkserver` la ejecución aislada
(`backend/app/integrations/util_bbdd/isolated.py`). Contexto: `.ai/sessions/2026-12-21-w12-forkserver/NOTAS.md`
(D-3 de W-12 la dejó fuera y la anotó como siguiente candidato).

## Objetivo operativo de esta sesión
- Inventario de quién llama a `run_isolated` y desde qué procesos (API y jobs).
- Riesgos propios de un servidor `forkserver` en el proceso de uvicorn, frente a los del worker (W-12).
- Plan con puerta de entrada (línea base medida) y de salida, decisiones D-n y veredicto.

## Restricciones explícitas
- Solo lectura del código; solo se escriben los ficheros de esta sesión.
- Sin commit, push ni cambio de rama. La web nunca modifica util_bbdd.
- Sin cambio funcional: mismos resultados, mismos códigos de error y mismo timeout.

## Resultado esperado
- `00_REQUEST.md` y `PLAN_AUDIT_PLAN.md` en esta carpeta.
