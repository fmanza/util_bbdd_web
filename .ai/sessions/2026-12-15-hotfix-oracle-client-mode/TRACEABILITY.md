# TRACEABILITY

## Session metadata
- id: 2026-12-15-hotfix-oracle-client-mode
- fecha: 2026-12-15
- ramas: web `fix/oracle-client-mode` (3.0.1); util_bbdd `hotfix/oracle-client-path` (8.0.1). Locales.
- skill: hotfix (RCA + fix mínimo) a partir de la revisión de la 3.0.0 desplegada
- veredicto: fix aplicado y validado; publicación (push, tag, release) pendiente de aprobación

## Prompt issued
«Revisa si está todo correcto en esta sesión» → hallazgo → «Sí, corrígelo».

## RCA
- Síntoma: la conexión Oracle `SURVEYUFV` (ruta del Instant Client, sin modo) quedó en thin tras la 3.0.0; las otras
  dos conexiones al mismo servidor usan thick.
- Causa: util_bbdd 7.2.1 iniciaba el cliente thick con solo `oracle_client_path` (`OracleConnection.connect`, rama
  «Modo legacy» con `db_validator` y `client_path_support=true`; `OraclePoolConnection` igual), sin mirar
  `oracle_thick_mode`. 8.0.0 solo lo inicia con `oracle_client_mode='thick'`, y `migrate_conn_params` (y su copia
  congelada en la migración web `0018`) traducía por el nombre (`oracle_thick_mode` → thin/thick, o nada sin la marca),
  no por el efecto, a diferencia de lo que ya hacía con TLS.
- Alcance en la instalación local: 1 de 3 conexiones Oracle (nunca probada); ninguna con `oracle_thick_mode=False`.

## Fix
- util_bbdd 8.0.1: `_oracle_client` en `connection/migrate_params.py`: con ruta → `thick` (nota
  `ORACLE_CLIENT_MODE_EFFECTIVE` si no venía o decía `False`); `oracle_client_mode` ya presente no se toca. Tests en
  `tests/unit/connection/test_migrate_params.py`; `docs/api/error_codes.md` regenerado; guía de migración 8.0.
- Web 3.0.1: migración `0019` (no toca la `0018` publicada): Oracle con ruta y sin modo o `thin` → `thick`, auditoría
  con recuentos; bajada sin cambios. Test en `tests/api/test_cli_and_migrations.py`.

## Directrices para Futuras IAs
- **[util_bbdd/oracle]**: en 7.x la ruta del cliente bastaba para el modo thick (también con `oracle_thick_mode=False`);
  al traducir parámetros viejos, se traduce el efecto, no el nombre, como con TLS.
- **[migraciones]**: una migración publicada no se reescribe: la corrección va en una nueva (`0019`), que no depende
  de una versión nueva de util_bbdd (copia propia de la regla).
- **[validación]**: en util_bbdd, usa `venv/Scripts/python.exe`; el Python global no tiene los extras y la suite no
  llega a recoger los tests.
