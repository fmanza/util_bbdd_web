# TRACEABILITY

## Session metadata

- id: 2026-12-25-fix-auditoria-medios-bajos
- fecha: 2026-12-25
- rama: `release/3.18.6`, sobre `develop` con la 3.18.5
- skill: hotfix
- fase: PLAN + IMPLEMENT + AUDIT_CODE propio, sin parada tras AUDIT_PLAN (el usuario pidió publicarlo). Backend y frontend
  en paralelo, en dos worktrees

## Prompt issued

«después sigue con los hallazgos medios de la auditoría», «después sigue con los hallazgos bajos» y «publica también una versión
con los medios y bajos».

## Causa y arreglo

Los 21 medios y los 15 bajos, uno por uno, en [el informe de la auditoría](../2026-12-24-auditoria-web/AUDIT_CODE.md).

## Validación

- Una prueba por arreglo, comprobada contra el código anterior (falla sin él). Sin prueba propia: B-15 (Compose).
- Backend completo (unido a la 3.18.5, con util_bbdd 10.1.0), ruff, mypy, contrato OpenAPI y `zensical build --strict`. Frontend: prettier, eslint, `tsc`, Vitest completo y
  `vite build`. Los E2E, en el CI.

## Directrices para Futuras IAs

- **[runs]**: `service.referenced_runs` dice qué ejecuciones usa otra activa. Todo borrado de filas de `runs` debe respetarlo: de
  la vista previa sale el destino de la escritura (`targets.write_target`).
- **[runs]**: `purge_run` borra la carpeta antes de escribir; quien purga varias confirma tras cada una. El bloqueo de escritura
  llega con el *autoflush* de la segunda, no con la primera.
- **[log]**: `run.log` lo leen todos los miembros. `RunLogFormatter` quita el texto de todo logger que no sea `app.*`.
- **[conexiones]**: los parámetros que deciden el servidor son los de tipo `host`, `port` y `path` del catálogo
  (`_DESTINATION_KINDS`).
- **[sql]**: las funciones de PostgreSQL se buscan con `exp.Anonymous` de sqlglot, que resuelve comillas, `U&""` y esquema.
- **[identidad]**: en la BD, `failed_attempts` se suma con una expresión; con `+= 1` se pierden los intentos simultáneos.
- **[frontend]**: las confirmaciones escritas viven dentro del `Modal`, y la vista de una ejecución se monta con `key={runId}`.
- **[frontend]**: el título de cada página lo pone `PageTitle` (o `usePageTitle`).

## Veredicto final

Veredicto: GO_CONDICIONAL
Pendientes al cierre: los del informe de la auditoría.
