# TRACEABILITY — 2026-12-16-b5-util-bbdd-8.1.0-web-3.2.0

## Session metadata
- skill: new_feature (web) + version_closure (util_bbdd)
- plan padre: `2026-12-15-plan-pendientes` (bloque B5)

## Prompt issued
«Sí, empieza B5».

## Context supplied
PLAN anterior, guías de publicación de los dos repositorios, `develop` de util_bbdd en 119e2ab.

## AI output summary
- PLAN + AUDIT_PLAN en `PLAN.md` (GO_CONDICIONAL). Aprobado con D-B5-1 a D-B5-3 recomendadas («Aprobar y empezar»).
- **util_bbdd 8.1.0 publicada**: `fix(connection)` de la regla `applies_when` de `tls_ca` (5200726) y
  `release: v8.1.0` (0f5d55a) en `release/8.1.0`; PR #40 a `main` (merge 3a86432), `develop` por fast-forward,
  tag `v8.1.0`, release con wheel, `.sha256` (4883696e…6033), ZIP de documentación y notas del CHANGELOG. Wheel
  descargado = construido; instalado en venv limpio: 8.1.0, `tls_ca` con su regla, tiempos de MariaDB.
  Comprobaciones: pytest 7995 passed / 705 skipped, ruff, mypy, zensical, `test_docs_version`.
- **Web 3.2.0** (rama `feat/util-bbdd-8.1.0`): pin 8.1.0 (`uv.lock`: solo util-bbdd, hash = `.sha256`), tests de
  catálogo y API, guías de conexiones y explorador, GAPS, docstring de `sql.py`, versión 3.2.0, CHANGELOG, OpenAPI
  (solo versión). Frontend: format, lint, typecheck, 353 tests y build en verde. Backend: ruff, mypy y
  `export_openapi --check` en verde.
- Incidencia: la suite del backend se quedó parada dos veces hacia el 31 % (`test_user_transfer`, que lanza un job
  en el worker) mientras se ejecutaban otros `uv run` en paralelo; el test solo pasa en 11 s. Relanzada sin nada en
  paralelo.
- Causa real: `UTIL_BBDD_BENCH_PASSWORD` está en el entorno, así que `tests/integration/test_bench_*` no se saltan y
  esperan a los motores del banco (parados). Con `-m "not integration"` (lo que ejecuta el CI, sin esa variable):
  **1032 passed, 2 skipped, 109 deselected** en 12 min. `zensical build --strict` sin incidencias.
- Imagen local 3.2.0 (`UBW_TAG=3.2.0` en `.env`, `docker compose up -d --build`): health `version 3.2.0`,
  `util_bbdd_version 8.1.0`, base de datos y worker ok. Por la API (`/api/v1/engines/{db}`, sesión del admin de e2e):
  MySQL y MariaDB con `query_timeout`/`lock_timeout` (grupo `timeouts`), Oracle con `tls_ca` (grupo `tls`) y la
  regla `applies_when` thin. El formulario no se ha revisado visualmente (es genérico por spec).

## Artefactos generados
- `00_REQUEST.md`, `PLAN.md`, este fichero.

## Directrices para Futuras IAs
- **[pruebas web]**: con `UTIL_BBDD_BENCH_PASSWORD` en el entorno, `pytest` del backend ejecuta la integración
  contra el banco; sin el banco en marcha, usar `-m "not integration"` (lo mismo que el CI).
- **[util_bbdd spec]**: un parámetro que la configuración rechaza según otro (p. ej. `tls_ca` en thick) necesita su
  regla `applies_when` en `connection_spec.json`, o los formularios generados lo ofrecen y el error sale al conectar.
- **[publicación util_bbdd]**: release por PR a `main` con merge commit, `develop` por fast-forward al merge, tag sobre
  el merge y wheel construido desde `main` (hash comprobado contra el descargado).

## Veredicto final
<!-- se completa en VERSION -->
