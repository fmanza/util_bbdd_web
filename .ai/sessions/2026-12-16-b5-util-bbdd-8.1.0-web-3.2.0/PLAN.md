# PLAN + AUDIT_PLAN: B5 — util_bbdd 8.1.0 y web 3.2.0

Parte del bloque B5 de [`2026-12-15-plan-pendientes`](../2026-12-15-plan-pendientes/PLAN.md). En `develop` de
util_bbdd (119e2ab) ya están B6 (#36), B2 (#37), B3 (#38) y B4 (#39); CHANGELOG `[Unreleased]` marcado MINOR (8.1.0).

# PLAN

## Parte 1 — util_bbdd 8.1.0 (`docs/guides/release_guide.md`)

### 1.1 Corrección previa: regla de `tls_ca` en Oracle (hallazgo de este PLAN)

B4 añadió `tls_ca` a Oracle y la librería lo rechaza en modo thick (`CONNECTION_PARAM_INVALID`), pero
`connection_spec.json` no lo dice: la web, que aplica las reglas del spec en el formulario, lo ofrecería en thick y el
error saldría al conectar.

- `src/util_bbdd/data/connection_spec.json`, reglas de Oracle: `{"kind": "applies_when", "params": ["tls_ca"],
  "when": {"oracle_client_mode": "thin"}}` (mismo patrón que `verify-ca`; el valor efectivo usa el por defecto
  `thin`, así que sin modo explícito sigue aplicando).
- Test unitario del spec: `ConnectionSpec.validate` con `tls_ca` + thick → `CONNECTION_PARAM_NOT_APPLICABLE`; con thin
  o sin modo → sin incidencias.
- `docs/guides/connection_guide.md`: la nota de Oracle ya lo dice; no cambia.

### 1.2 Commit de versión (rama `release/8.1.0` desde `develop`)

Ficheros de la tabla del paso 4 de la guía: `CHANGELOG.md` (`[Unreleased]` → `[8.1.0] - 2026-12-16`),
`pyproject.toml`, `README.md`, `docs/index.md`, `docs/roadmap.md`, pie de `docs/architecture.md`
(`gen_arquitectura_capas.py`), líneas de instalación `@v8.0.1` → `@v8.1.0`, `.ai/CURRENT_STATE.md` y
`.ai/sessions/SESSIONS_DIGEST.md`. `tests/unit/test_docs_version.py` lo comprueba.
Commit: `release: v8.1.0 - tiempos de MySQL/MariaDB, recuento de Oracle, UPDATE paralelo de SQL Server y tls_ca de Oracle`.

### 1.3 Comprobaciones (paso 3 de la guía)

ruff format/check, mypy, `pytest` completo, `zensical build --strict`, `gen_arquitectura_capas.py`. Integración: ya
ejecutada bloque a bloque contra el banco (B6 MySQL/MariaDB, B2 Oracle 23/11, B3 SQL Server, B4 TLS/HSQLDB); no se
repite entera (D-B5-1).

### 1.4 Publicación (con tu petición expresa en cada paso externo)

1. Push de `release/8.1.0` y PR a `main` (mismo patrón que 8.0.0 y 8.0.1: PR con merge commit). CI en verde.
2. Merge; `develop` avanza por fast-forward hasta el merge de `main` (como tras 8.0.1).
3. Tag anotado `v8.1.0` sobre ese merge; `docs-release.yml` crea la release con el ZIP de la documentación.
4. Wheel (`python -m build`), `.sha256`, prueba del wheel en un venv limpio, `gh release upload` y notas de la release
   con la sección 8.1.0 del CHANGELOG.

## Parte 2 — Web 3.2.0 (`/new-feature`)

- **Objetivo**: fijar util_bbdd 8.1.0 y llevar a la web lo que trae: `query_timeout`/`lock_timeout` en MySQL y
  MariaDB, `tls_ca` en Oracle (thin), corte en el servidor del SQL libre en MySQL/MariaDB.
- **Contrato HTTP**: sin cambios. Los parámetros llegan por `get_connection_spec` (catálogo de motores y formulario por
  grupos) y las comprobaciones de readiness por `readiness_catalog`; `export_openapi.py --check` debe seguir limpio.
- **Pantallas**: formulario de conexión (grupos *Tiempos de espera* y *Cifrado*) sin código nuevo; textos y ayudas
  vienen de util_bbdd en es/en.
- **Permisos**: los de conexiones, sin cambios.
- **util_bbdd**: `get_connection_spec`, `readiness_catalog`, `execute_custom_result(timeout=…, read_only=True)` (firmas
  verificadas en `develop` de util_bbdd en B6 y B4).
- **Restricciones**: sin migraciones (parámetros nuevos opcionales, sin renombrados); sin dependencias nuevas.

### Rutas

| Ruta | Cambio |
|---|---|
| `backend/pyproject.toml`, `backend/uv.lock` | `util_bbdd[…]==8.1.0` y URL del wheel `v8.1.0`; `uv lock` (solo cambia util-bbdd; hash = `.sha256` de la release) |
| `backend/app/integrations/util_bbdd/sql.py` | Docstring: el servidor corta también en MySQL y MariaDB (`QueryTimeoutError`, categoría `timeout` → 504 ya existente) |
| `backend/tests/unit/test_connections_domain.py` | Catálogo: MySQL y MariaDB con `query_timeout`/`lock_timeout` (grupo `timeouts`, clase `plain`); Oracle con `tls_ca` (`path`) y su regla `applies_when` |
| `backend/tests/api/test_connections.py` | Crear una conexión Oracle thick con `tls_ca` → 422 con la regla; MySQL con `lock_timeout` → se guarda |
| `backend/tests/unit/` (clasificación) | `QueryTimeoutError` de util_bbdd → código `timeout` (si no hay ya un test por categoría) |
| `docs/guides/conexiones.md` | Notas por motor: `tls_ca` en Oracle (thin; con `verify-full`, conectar por nombre); `query_timeout`/`lock_timeout` en MySQL/MariaDB y aviso de que en MariaDB corta también escrituras (D-B5-2) |
| `docs/guides/explorador.md` | El límite lo aplica también el servidor en PostgreSQL, MySQL y MariaDB |
| `docs/plan/UTIL_BBDD_GAPS.md` | Versión fijada 8.1.0; G73 (Oracle), G74 y O13-2 cerrados; D14-8/H11 cerrados (ya con las notas de B2–B4 sin commit) |
| `CHANGELOG.md`, `backend/pyproject.toml`, `frontend/package.json` (+ lock) | 3.2.0 (MINOR) |
| `.ai/sessions/2026-12-15-plan-pendientes/TRACEABILITY.md`, `INDEX.md` | Notas de B3/B4 (ya escritas) y cierre del plan |

### Modelo de datos

Sin cambios: los parámetros nuevos se guardan cifrados con el resto de `params`; `tls_ca` es `kind: path` (carpeta de
ficheros, como en MySQL/MariaDB/PostgreSQL).

### Verificación

Comandos de SHARED (backend y frontend), `export_openapi.py --check`, `zensical build --strict` (sin pytest en
paralelo), imagen local 3.2.0 con health ok y comprobación en la UI del formulario de Oracle (thin/thick) y MySQL.

# AUDIT_PLAN

## Riesgos funcionales

- **`query_timeout` en conexiones de escritura (MariaDB).** `max_statement_time` corta cualquier sentencia: una
  conexión con `query_timeout` usada como destino de volcado o carga puede cortar un `INSERT` largo. En PostgreSQL
  ya pasaba con `statement_timeout`. → D-B5-2.
- **`verify-full` de Oracle con IP**: falla (python-oracledb no compara SAN de IP). Documentado en util_bbdd; la guía
  de la web lo repite.
- **Conexiones guardadas**: sin cambio de comportamiento (todo nuevo es opcional, por defecto sin efecto).

## Riesgos técnicos

- Regla nueva del spec (1.1): la web la aplica sin código; si el test de catálogo de la web compara reglas exactas,
  hay que actualizarlo.
- Publicar 8.1.0 sin repetir la integración completa (D-B5-1): cada bloque ya pasó la suya en el banco; el CI cubre
  unitarios en Ubuntu y Windows.
- `uv lock` debe cambiar solo util-bbdd (`exclude-newer` sigue igual).

## Riesgos de seguridad

- `tls_ca` es una ruta: la web ya la confina a la carpeta de ficheros (`kind: path`). Sin secretos nuevos.
- `query_timeout`/`lock_timeout` son enteros validados; el `init_command` lo compone la librería (D-P5); el
  `init_command` del usuario sigue bloqueado en la web.

## Simplificaciones

- Sin código de frontend: el formulario es genérico por spec.
- Sin migración Alembic ni ADR.

## Decisiones

| Id | Decisión | Recomendación |
|---|---|---|
| D-B5-1 | Integración completa antes de publicar 8.1.0, o la ya hecha por bloque | La ya hecha por bloque (B2–B4, B6) + CI |
| D-B5-2 | `query_timeout` en destinos de escritura: solo documentarlo, o que la web lo quite en los jobs de escritura | Documentarlo (como ya ocurre con PostgreSQL) |
| D-B5-3 | Regla de `tls_ca` (1.1) en la 8.1.0, o publicar sin ella | En la 8.1.0 |

**Veredicto: GO_CONDICIONAL** — condiciones: D-B5-1 a D-B5-3 y tu petición expresa para push, PR, merge, tag y
release de cada repositorio.
