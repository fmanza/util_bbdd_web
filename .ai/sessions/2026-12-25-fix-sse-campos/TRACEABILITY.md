# TRACEABILITY

## Session metadata

- id: 2026-12-25-fix-sse-campos
- fecha: 2026-12-25
- rama: `fix/sse-y-campos-numericos`, desde `develop` en `76c9acc`
- skill: hotfix
- fase: PLAN + AUDIT_PLAN (aprobado por el usuario) + IMPLEMENT + AUDIT_CODE propio
- publicación: PR 91, versión 3.18.4

## Prompt issued

«Implementa los tres»: los hallazgos altos pendientes de la auditoría de la web del 2026-12-24, en tres PR. Este es el de
API e interfaz (A-8 y A-11).

## Causa y arreglo

| Hallazgo | Causa | Arreglo |
|---|---|---|
| A-8 SSE | La sesión de la petición sigue abierta hasta que acaba el stream | `check_visible_run` cierra la sesión tras comprobar el acceso |
| A-11 campos | `onChange` ignoraba el valor vacío y el borrador conservaba el número anterior | `PendingNumber` admite texto; `isIncomplete` bloquea «Guardar» y el campo se marca |

## Validación

- Pruebas nuevas en `tests/api/test_runs.py`, `runLimits.test.tsx`, `storage.test.tsx` y `admin.test.tsx`; fallan sin el arreglo.
- ruff, mypy, contrato OpenAPI, prettier, eslint, `tsc`, Vitest completo y `vite build`.

## Directrices para Futuras IAs

- **[sse]**: un endpoint que emita durante mucho tiempo no debe conservar `DbSession`: cierra la sesión antes de emitir.
- **[frontend]**: `NumberInput` de Mantine da `''` al vaciar el campo. Guárdalo en el borrador, no lo descartes.

## Veredicto final

Veredicto: GO_CONDICIONAL
Pendientes al cierre:

- En la confirmación de la carga masiva, con 0 coincidencias, el campo de filas vacío cuenta como 0. Sin efecto en los datos.
