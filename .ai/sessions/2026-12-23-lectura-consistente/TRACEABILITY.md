# TRACEABILITY

## Session metadata
- id: 2026-12-23-lectura-consistente
- fecha: 2026-12-23
- rama: `feature/lectura-consistente-3.14.0`
- skill: new_feature
- fase: IMPLEMENT + AUDIT_CODE. PLAN y AUDIT_PLAN, en util_bbdd:
  `.ai/sessions/2026-12-23-plan-ficheros-consistencia-listados-excel/02_LECTURA_CONSISTENTE.md` (H10 y H11)

## AI output summary
- util_bbdd 9.10.0 fijada; el hash de `uv.lock` es el de la release.
- Opción `read_consistency` en `dump_preview`; `consistent_read` en el resultado; un texto por motivo de rechazo.
- Avisos propios en la vista previa y confirmación en el resultado. OpenAPI, ayuda es/en, guía y enmienda de ADR-009.
- Pruebas: ver el veredicto.

## Directrices para Futuras IAs
- **[dump]**: `DUMP_CONSISTENT_READ_UNAVAILABLE` lleva `params["reason"]`. El texto de la librería no se muestra: con
  `open_failed` puede llevar el del driver.
- **[dump]**: los recuentos de la vista previa no salen de la foto; la foto se abre al empezar la carga.
- **[tests/Oracle]**: una transacción de solo lectura no lee una tabla creada hace segundos (`ORA-01466`). Las pruebas
  esperan con `_wait_until_readable`.
- **[E2E en local]**: `e2e_prepare.sh` no cambia la contraseña de un administrador que ya existe. Con contraseña nueva,
  recrear la instancia (`docker compose down -v` de ese proyecto). Con `MSYS_NO_PATHCONV` definida, el script falla.

## Veredicto final
Veredicto: GO
Pendientes al cierre:
- Ninguno. Publicación de la 3.14.0 autorizada el 2026-12-23.
