# TRACEABILITY

## Session metadata

- id: 2026-12-25-fix-seguridad
- fecha: 2026-12-25
- rama: `fix/seguridad-consultas-conexiones-plantillas`, desde `develop` en `76c9acc`
- skill: hotfix
- fase: PLAN + AUDIT_PLAN (aprobado por el usuario) + IMPLEMENT + AUDIT_CODE propio
- publicación: PR 89, versión 3.18.4

## Prompt issued

«Implementa los tres»: los hallazgos altos pendientes de la auditoría de la web del 2026-12-24, en tres PR. Este es el de
seguridad (A-5, A-6 y A-7).

## Causa y arreglo

| Hallazgo | Causa | Arreglo |
|---|---|---|
| A-6 SQL Server | `validate_read_only` no cubre toda la gramática de T-SQL (G106) | `sql._check_tsql`: palabras reservadas que empiezan otra sentencia y orígenes de datos externos |
| A-7 Oracle | La allowlist interpretaba el `dsn` por su cuenta y no como el driver | `oracle_dsn.oracle_dsn_hosts` usa `oracledb.ConnectParams`; todos los hosts, sin proxy, solo TCP y TCPS |
| A-5 plantillas | `untemplate` leía el ZIP antes de comprobar su tamaño | `files._check_uncompressed`, antes de leer |

## Validación

- Pruebas nuevas en `test_sql_guard.py`, `test_connections_domain.py`, `test_templates_units.py` y `api/test_connections.py`.
- ruff, mypy, contrato OpenAPI y `zensical build --strict`. La suite completa, con los tres PR juntos.

## Directrices para Futuras IAs

- **[sql]**: `_check_tsql` se apoya en que son palabras *reservadas* de T-SQL. No añadas palabras que no lo sean: rechazaría
  nombres válidos. `MERGE` y `USE` también aparecen en pistas de consulta (`_TSQL_ONLY_BEFORE`).
- **[conexiones]**: los destinos de un `dsn` de Oracle salen siempre del analizador del driver. El esquema se comprueba antes
  de llamarlo, porque con `config-file://` leería un fichero.

## Veredicto final

Veredicto: GO_CONDICIONAL
Pendientes al cierre:

- Sin probar contra un SQL Server ni un Oracle reales.
- Un texto sin cerrar en el SQL libre lanza `TokenError` de sqlglot, sin mensaje propio (G106). Es anterior.
- Las conexiones con proxy y las consultas guardadas con `OPENROWSET`, `OPENQUERY` u `OPENDATASOURCE` dejan de funcionar.
