# TRACEABILITY

## Session metadata

- id: 2026-12-25-fix-worker
- fecha: 2026-12-25
- rama: `fix/worker-bloqueos-huerfanos`, desde `develop` en `76c9acc`
- skill: hotfix
- fase: PLAN + AUDIT_PLAN (aprobado por el usuario) + IMPLEMENT + AUDIT_CODE propio
- publicación: PR 90, versión 3.18.4

## Prompt issued

«Implementa los tres»: los hallazgos altos pendientes de la auditoría de la web del 2026-12-24, en tres PR. Este es el de
worker (A-9 y A-10).

## Causa y arreglo

| Hallazgo | Causa | Arreglo |
|---|---|---|
| A-10 bloqueo | Un `OperationalError` en `tick` salía de `run_forever` | Se registra y la vuelta siguiente lo reintenta. `_Child.closing` conserva el motivo de un cierre sin guardar |
| A-9 huérfanas | Solo se buscaban al arrancar, con 30 s sin latido | `Worker.orphans`, cada minuto y con 5 min sin latido |

## Validación

- `tests/api/test_worker_recovery.py`, nuevo: 10 pruebas sin subprocesos.
- ruff, mypy y `zensical build --strict`. La suite completa, con los tres PR juntos.

## Directrices para Futuras IAs

- **[worker]**: un job sale de `children` **después** de `finalize_run`. Al revés, un fallo de `config.db` dejaría el run «En
  curso» sin dueño.
- **[worker]**: el repaso periódico espera 5 min, no 30 s: la retención se aplica dentro de `tick` y retrasa los latidos de
  otro worker vivo.
- **[worker]**: `run_forever` solo captura `OperationalError`; cualquier otro error sigue parando el proceso.

## Veredicto final

Veredicto: GO_CONDICIONAL
Pendientes al cierre:

- Un `config.db` inaccesible de forma permanente ya no reinicia el contenedor: `/api/health` pasa a `stale` y el log repite
  «Fallo de config.db; se reintenta».
- Un job cuyo propio subproceso encuentra la BD bloqueada sigue pudiendo fallar.
