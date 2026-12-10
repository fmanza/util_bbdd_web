# TRACEABILITY

## Session metadata
- id: 2026-12-09-python-3-15
- fecha: 2026-12-09
- rama: `chore/python-3.15` (PR #47), `docs/pysec-mariadb-1.1.15` (PR #49) y `release/v2.11.0`
- skill: tech_debt (versión de Python) + version_closure
- fase: PLAN + IMPLEMENT + AUDIT_CODE (CI) + VERSION

## Prompt issued
Revisar la compatibilidad con Python 3.15 de util_bbdd y util_bbdd_web y si conviene subir; después, pasar
util_bbdd_web a 3.15, arreglar el CI, revisar la excepción de mariadb y cerrar la 2.11.0.

## Context supplied
- `backend/pyproject.toml`, `backend/uv.lock`, `docker/Dockerfile`, `.github/workflows/ci.yml`
- `docs/guides/publicar_version.md`, `.github/instructions/sync.instructions.md`
- API JSON de PyPI (wheels cp315), OSV (PYSEC-2026-217), avisos GHSA de DOMPurify, Trivy 0.76.1 en local

## AI output summary
- Backend a 3.15: `requires-python >=3.15,<3.16`, ruff `py315`, mypy 3.15, imagen `python:3.15.2-slim-bookworm`
  (3.15.3 tenía un día), CI en 3.15. `uv lock` con `exclude-newer` 2026-11-25 y `--upgrade-package` solo de los
  paquetes sin wheel cp315 (pydantic/pydantic-core, PyYAML, httptools, mariadb, pyodbc, JPype1 con
  `exclude-newer-package`) y ruff 0.17.6.
- Local con 3.15.0: ruff, mypy, contrato OpenAPI y 954 tests (`-m "not integration"`); `backend-dev` construye.
- CI de la PR #47: `image` fallaba por 5 HIGH en el `pip` del Python del sistema de la base → se desinstala pip y se
  borra `ensurepip/_bundled` en `runtime`; `audit` fallaba (también en `develop` desde el 2026-12-07) por DOMPurify
  < 3.5.0 → 3.5.0 con `--before=2026-11-25`. CI en verde y fusión.
- PR #49: OSV sigue marcando mariadb 1.1.15 con PYSEC-2026-217; se mantiene la excepción y se corrige la versión
  citada en `onboarding_dev.md` y `ASVS_L2.md`.
- Cierre 2.11.0: CHANGELOG, `pyproject.toml`, `app/__init__.py`, `package.json`/lock, `uv.lock`, `openapi.json`,
  `.env.example`.

- 2026-12-10: util_bbdd 7.0.0 en el backend (PR #51: dependencia, URL del wheel, `uv.lock` con el hash de la release y
  los tests de versión de health y del manifiesto) y release 2.11.1 (PATCH).
- 2026-12-10: dependencias npm del frontend (PR #48, puesta al día con develop), `.trivyignore` sin excepciones
  (PR #53: Trivy sin el fichero da 0 hallazgos HIGH/CRITICAL con la base 3.15.2) y release 2.11.2 (PATCH).
- 2026-12-10: actualización a las últimas versiones con excepción única a la regla de las dos semanas (PR #55): Node
  26.15.0, Python 3.15.3, uv 0.13.13, `setup-uv` v10.4.2, `uv lock --upgrade` (FastAPI 0.166, cryptography 51.0.1,
  pwdlib 0.4.2…), npm al día, fix de hash mal formado en `passwords.py`; util_bbdd 7.0.1 y release 2.12.0 (MINOR).

## Artefactos generados
| Artefacto | Ruta | Estado |
|---|---|---|
| Python 3.15 | PR #47 | fusionado |
| Excepción mariadb | PR #49 | fusionado |
| Release 2.11.0 | `CHANGELOG.md` § 2.11.0 | completado |
| util_bbdd 7.0.0 | PR #51 | fusionado |
| Release 2.11.1 | `CHANGELOG.md` § 2.11.1 | completado |
| Dependencias npm | PR #48 | fusionado |
| `.trivyignore` sin excepciones | PR #53 | fusionado |
| Release 2.11.2 | `CHANGELOG.md` § 2.11.2 | completado |
| Últimas versiones (Node 26, FastAPI 0.166) | PR #55 | fusionado |
| Release 2.12.0 | `CHANGELOG.md` § 2.12.0 | completado |

## Directrices para Futuras IAs
- **[python]**: el backend solo admite Python 3.15 desde la 2.11.0 (`requires-python >=3.15,<3.16`); util_bbdd 6.1.0 funciona en 3.15 y la 7.0.0 (solo 3.15, sin cambios de API) es opcional.
- **[docker]**: la imagen `runtime` desinstala el `pip` del Python del sistema y borra `ensurepip/_bundled`; la base 3.15.2 trae urllib3/msgpack/setuptools vendorizados que Trivy marca HIGH. No lo vuelvas a instalar: la app corre desde `/opt/venv`.
- **[dependencias]**: `uv lock` respeta las versiones fijadas aunque cambie `requires-python`; para una versión nueva de Python hay que subir con `--upgrade-package` los paquetes sin wheel `cp3XX` (búscalos en `uv.lock`: ni `cp3XX`, ni `abi3`, ni `none-any`; ruff da falso positivo por ser `py3-none-<plataforma>`).
- **[dependencias]**: `uv pip install` dentro de `backend/` aplica el `exclude-newer` del `pyproject.toml`; para probar versiones recientes fuera del lock, ejecútalo desde otro directorio.
- **[seguridad]**: PYSEC-2026-217 marca todas las versiones del paquete `mariadb` (rango sin versión corregida); el fallo está en la biblioteca C (`libmariadb3` de Debian en la imagen). Revisión de la excepción: 2027-02-26.
- **[tests]**: `pytest` sin `-m "not integration"` en local se queda colgado en `tests/integration` (bench con BD reales); el CI no los ejecuta.
- **[trivy]**: en Git Bash, monta `.trivyignore` con `MSYS_NO_PATHCONV=1`; si no, Trivy no lo encuentra y sale con código 1 sin hallazgos.
- **[trivy]**: `.trivyignore` está vacío (solo comentarios) desde la 2.11.2 y no se borra: el job `image` del CI lo monta. Una excepción nueva va con su fila en `onboarding_dev.md` › Auditoría de dependencias.
- **[ci]**: `astral-sh/setup-uv` no publica etiqueta de versión mayor desde la v8: hay que fijar la versión completa (`@v10.4.2`); `@v10` no resuelve.
- **[frontend]**: TypeScript no puede pasar de 5.x mientras `openapi-typescript` (7.13) declare `peer typescript ^5.x`; además `typescript-eslint` 8.75 exige `<6.1`.
- **[seguridad]**: pwdlib ≥ 0.4 lanza `HashVerificationError` con un hash Argon2 mal formado y `UnknownHashError` con uno no reconocido; `verify_password` los trata como contraseña no válida.
- **[dependencias]**: la regla de las dos semanas se saltó una sola vez (2026-12-10, decisión del responsable); en la siguiente actualización el corte vuelve a ser hoy menos 14 días.
- **[frontend]**: en este equipo Vitest completo da fallos por timeout que cambian en cada ejecución y pasan al lanzar el fichero solo; no son regresiones (el CI pasa).

## Veredicto final
Veredicto: CLOSED
Pendientes al cierre:
- Desplegar la 2.12.0 en los servidores (`publicar_version.md` § 8): basta reconstruir la imagen.
