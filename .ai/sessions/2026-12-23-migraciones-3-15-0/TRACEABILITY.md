# TRACEABILITY

## Session metadata
- id: 2026-12-23-migraciones-3-15-0
- fecha: 2026-12-23
- rama: `feature/migraciones-3.15.0`
- skill: new_feature
- fase: IMPLEMENT + AUDIT_CODE. PLAN y AUDIT_PLAN, en util_bbdd:
  `.ai/sessions/2026-12-23-plan-migrate-destino-fallos/01_PLAN.md` (W1 a W8)

## AI output summary
- util_bbdd 10.0.0 fijada; el hash de `uv.lock` es el de la release.
- W1 y W2: `target_database`, huella de la base real en el modo seco y en «una sola escritura».
- W3 y W4: `on_error`, `skip_missing_references`, fallos con su causa y `pendientes.sql`.
- W5: operación `migrate_undo`. W6: listar y crear bases. W7: charset y collation opcionales y comprobados.
- W8: ayuda es/en, guía y enmienda de ADR-008. OpenAPI y cliente regenerados. Sin migración de `config.db`.

## Directrices para Futuras IAs
- **[migrate]**: `migrate.py` planifica y `migrate_target.py` habla con el destino. Toda escritura pasa por
  `DryRunTarget`: si la base, el charset o la collation cambian, `TargetChangedError` antes de escribir.
- **[migrate]**: el informe guarda `target_fingerprint`; la API no lo devuelve. Sin él (anteriores a la 3.15.0), el modo seco
  no sirve y «borrar lo creado» exige que la conexión se asociara antes que la ejecución.
- **[migrate]**: las posiciones aplicadas salen del informe; si no lo hay, de `migracion.jsonl`.
- **[runs]**: en MySQL y MariaDB el schema de un volcado o una carga es la base (`WriteTarget.database_on`).
- **[UI]**: el texto que se escribe para confirmar lo da el servidor (`confirm_text`): `alias` o `alias/base`.
- **[tests/bench]**: el usuario `bench` no puede crear bases en MySQL ni MariaDB; `test_bench_migrate_target.py` usa `root`,
  como util_bbdd. Para ese usuario `can_create` es `None`, no `False`.

## Veredicto final
Veredicto: GO
- Backend: 1432 pruebas en verde. Frontend: 426. E2E: 26, con fallo, comprobación y borrado en MySQL real.
- Motores reales: 108 en verde y 5 fallos anteriores a esta versión (`test_bench_explorer.py`, `ddl.value` es un diccionario
  desde la 3.13.0).
- Revisión de seguridad de crear y borrar: un hallazgo, corregido (borrar solo en la base donde se enseñó la lista).

Pendientes al cierre:
- Ninguno. Publicación de la 3.15.0 autorizada el 2026-12-23.
