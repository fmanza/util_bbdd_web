# ADR-006 — Integración con util_bbdd: capa anticorrupción y versión fijada

- **Estado**: Aceptado (punto 2 revisado en la Fase 10: wheel de GitHub Releases)
- **Fecha**: 2026-10-19 (revisión: 2026-10-23)

## Contexto

util_bbdd 4.0.0 no está publicado en un índice accesible (el repositorio GitHub responde 404 sin credenciales y el
tag aún no se ha subido). El build de Docker y el CI deben ser reproducibles sin credenciales.

## Decisión

1. **Capa anticorrupción**: solo `backend/app/integrations/util_bbdd/` importa `util_bbdd`. Expone funciones y tipos
   propios; lo verifica `backend/tests/unit/test_architecture.py`.
2. **Wheel de la release** (desde la Fase 10): `[tool.uv.sources]` apunta a
   `https://github.com/fmanza/util_bbdd/releases/download/v4.0.0/util_bbdd-4.0.0-py3-none-any.whl` y `uv.lock`
   fija su SHA-256 `a9a71aec8bc5659bf93ebc7ae80101068df8564e9c8b5345957cd19acc729f60` (el mismo fichero que estuvo
   vendorizado en `vendor/wheels/` hasta la 0.10.0; la release lleva también `…whl.sha256`). `uv sync --frozen`
   rechaza un wheel con otro hash (verificado). El build y el CI lo descargan sin credenciales: el repositorio es
   público.
3. **Extras usados**: `oracle, mariadb, mysql, postgresql, migrate, analysis`; drivers sin extra en util_bbdd
   (`pymssql`, `aiosqlite`, `jaydebeapi`, `pyodbc`) declarados en la web (GAPS G3).
4. **Actualizar util_bbdd**: comprobar que la release tiene el wheel (si no, subirlo con `gh release upload`),
   cambiar versión en `dependencies` y la URL en `[tool.uv.sources]`, `uv lock`, ejecutar la suite y los tests de
   contrato de la capa, nota en el CHANGELOG.

## Enmienda 2026-11-16 (1.19.0): versión actual y extras

- **Punto 2**: la URL y el SHA-256 son los de la release `v4.0.0`, la fijada en la Fase 10. Cada subida de util_bbdd
  cambia versión, URL y hash con el procedimiento del punto 4; hoy es la `v5.10.0` (`backend/pyproject.toml`, hash en
  `backend/uv.lock`).
- **Punto 3**: desde util_bbdd 4.1.0 (web 1.1.0) `pymssql` y `aiosqlite` llegan con los extras `sqlserver` y
  `sqlite-async` (GAPS G3 resuelto). Extras usados: `oracle, mariadb, mysql, postgresql, sqlserver, sqlite-async,
  migrate, analysis`. `jaydebeapi` y `pyodbc` siguen en la web, como extras opcionales de las variantes de imagen
  (`hsqldb`, `odbc`).

## Enmienda (2026-12-17): dónde se fija la versión

- **Punto 2**: la versión de util_bbdd se fija solo en `backend/pyproject.toml`: la dependencia
  (`util_bbdd[…]==<versión>`) y la URL del wheel de la release en `[tool.uv.sources]`; el hash está en
  `backend/uv.lock`. La versión que cita la enmienda anterior era la de entonces; a 2026-12-17 es la 8.1.0 (web
  3.2.0).

## Alternativas descartadas

- `git+https://…@v4.0.0`: en 2026-10 requería credenciales; ahora el repositorio es público, pero obligaría a
  construir la librería en cada build (backend de build y `git` en la imagen) en vez de instalar el wheel de la
  release.
- Ruta local `../util_bbdd`: el build dependería del árbol de trabajo, no de una versión.

## Plan de salida

Hecho en la Fase 10: wheel publicado en la release `v4.0.0` y `vendor/` retirado. Si util_bbdd se publica en un
índice (PyPI o privado), bastará con quitar la entrada de `[tool.uv.sources]`.
