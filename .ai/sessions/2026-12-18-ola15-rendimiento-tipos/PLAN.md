# PLAN + AUDIT_PLAN (parte web) · Ola 15: rendimiento de carga y volcado, y tipos en la migración

- **Plan maestro** (librería y web, con el detalle de cada historia de util_bbdd, las puertas de medición y el AUDIT_PLAN
  completo): `../../../../util_bbdd/.ai/sessions/2026-12-18-ola15-rendimiento-tipos/PLAN_AUDIT_PLAN.md`.
- **Versiones**: web 3.2.2 → **3.3.0** (MINOR), con util_bbdd 9.0.1 → **9.1.0**. Una sola subida en cada proyecto.
- **Rama propuesta**: `feat/ola15-rendimiento-tipos` desde `develop` (`8370766`).
- **Estado**: PLAN y AUDIT_PLAN aprobados el 2026-12-18 (recomendaciones de D-1 a D-5; D-3 hasta L3.6). IMPLEMENT en curso.

## 1. Coordinación con util_bbdd

| Hito | Qué | Cuándo |
|---|---|---|
| H2 · parte A | Historias que solo usan la API de util_bbdd 9.0.1 | En cualquier momento, en paralelo con la librería |
| H6 · validación | La parte B escrita y probada contra la librería local, en un entorno desechable (`uv venv` aparte + `uv pip install -e ../util_bbdd`), **sin tocar** `backend/pyproject.toml` ni `uv.lock` (ADR-006 intacta); sin commits o en una rama local `wip/ola15` sin publicar | Antes de la release 9.1.0: si falla, se corrige la librería antes de publicarla |
| H8 · parte B | `chore(backend): util_bbdd 9.1.0` y después las historias de la parte B, cada una con su commit | Después de la release 9.1.0 (wheel y `.sha256` publicados) |
| H9 · VERSION | `release: v3.3.0 - …` | Al final |

## 2. Historias

En cada historia:
- backend: `ruff format --check`, `ruff check`, `mypy` y `pytest --cov` (≥ 90);
- frontend: `format:check`, `lint`, `typecheck`, `test:coverage` y `build`;
- `gen:api` sin diferencias;
- i18n es/en y ayuda `docs/help/{es,en}` con las mismas anclas;
- CHANGELOG en `[Unreleased]`.

### Parte A (util_bbdd 9.0.1)

| ID | Commit | Cambios | Tests |
|---|---|---|---|
| W-A1 · W-13 + W-14 | `fix(backend): modo IDENTITY de Oracle en el plan de migración` | `integrations/util_bbdd/migrate.py:79`, `:97` (y el mismo `Literal` en `domain/runs/operations.py:437`): `identity` → `identity_by_default_on_null` (la librería solo acepta `sequence_trigger` o `identity_by_default_on_null`); el `Literal` no cambia, así las ejecuciones guardadas siguen valiendo | `MigrationPlanner` real con cada valor de los `Literal` de `MigratePlanParams` (hoy el plan hacia Oracle con IDENTITY falla siempre) |
| W-A2 · W-01 | `perf(backend): aplicar el volcado sin repetir los recuentos de la vista previa` | `integrations/util_bbdd/dump.py:286-309`: `run_dump` compara la huella sin `_count` | `tests/unit/test_dump_units.py`, `tests/api/test_dump.py` (número de `COUNT(*)`) |
| W-A3 · W-08 | `perf(backend): sin conexiones directas sobrantes en carga y volcado` | `integrations/util_bbdd/bulk.py:229`, `dump.py:170-171`, `:344-345`, `:387`: engine de `util_bbdd.factory` y `dispose()` | Los de carga y volcado |
| W-A4 · W-03 | `perf(backend): recuentos de la vista previa del volcado en paralelo` | `dump.py:184-198`, hilos acotados sobre el engine con pool | `test_dump_units.py` |
| W-A5 · W-05 | `fix(backend): dump_apply y bulk_apply con el límite de trabajos largos` | `domain/runs/operations.py:777-805` → `LONG_JOB_TIMEOUT` (`:657`); ADR-017 y guías (`usuarios_y_sesiones`, `troubleshooting`, `volcado`, `carga`, `deployment`) | `tests/unit/test_job_limits.py`, `tests/api/test_run_limits.py` |
| W-A6 · W-04 | `feat: opciones de rendimiento del volcado` | `parallel_pk_ranges` (1 o `auto`), `manage_indexes="all"` (solo con truncado y `on_error="raise"`) y `commit_every_n_chunks`: `domain/runs/operations.py:487-536`, `integrations/util_bbdd/dump.py:71-131`, `jobs/operations/dump.py:40-53`, `frontend/src/features/runs/launch/launchLayout.ts:154-172`, i18n, ayuda y `docs/guides/volcado.md` | Modelo, `tests/api/test_dump.py`, frontend |
| W-A7 · W-10 | `perf(backend): hashes de los artefactos una sola vez` | `jobs/runner.py:175`, `:185`; `workspace/layout.py:161-185` | `test_runs_units.py`, `tests/api/test_runs.py` |

### Parte B (util_bbdd 9.1.0)

| ID | Commit | Necesita de util_bbdd | Cambios |
|---|---|---|---|
| W-B0 | `chore(backend): util_bbdd 9.1.0` | Release 9.1.0 | `docs/guides/publicar_version.md:48-88`: `backend/pyproject.toml` (3 líneas), `uv lock --upgrade-package util-bbdd`, hash contra el `.sha256`, `tests/api/test_health.py:16`, `tests/api/test_runs.py:177`; comprobar que un plan de migración guardado con 9.0.1 sigue aplicándose |
| W-B1 · W-02 | `perf(backend): el volcado comprueba la huella sin volver a planificar` | `DumpOrchestrator.run(expected_fingerprint=…)`, `DumpPlanChangedError` | `integrations/util_bbdd/dump.py:180`, `:307-309`, `:355`; error traducido (es/en) |
| W-B2 · D-03 | `feat: recuento estimado en la vista previa del volcado` (solo si D-1 = sí) | `DumpConfig.row_count_mode`, `estimate_row_counts` | Opción «Recuento: exacto/estimado»; «≈ N filas» en el `*Out` de la vista previa: `openapi.json` + `gen:api` |
| W-B3 · W-06 | `perf(backend): carga en paralelo por bloques sin juntar el fichero` | `bulk_*_from_chunks(parallel=…)` | `integrations/util_bbdd/bulk.py:720-751` sin `pd.concat`; `domain/runs/operations.py:614` permite `disable_indexes` con paralelo |
| W-B4 · tipos | `feat: tipos de datos y opciones de Oracle en el plan de migración` | Catálogo ampliado, `target_version`, `number_fallback_choices`, `numeric_fallback`, `oracle_length_semantics`, `oracle_max_string_size` | `MigratePlanParams` y `PlannerOptions`; `TypeChoices.tsx` con la versión mínima; `TypeChoiceOut.min_version` (contrato); `number_fallback` leído de la librería (W-14) |
| W-B5 · grupo «Datos» | `feat: grupo «Datos» y escritura del volcado` | `type_check`, `profile_data`, políticas de valores, `bfile_mode` y los spikes que pasen (`server_side_copy`, `oracle_write_mode`, `max_chunk_bytes`) | `DumpParams`, `DumpOptions`/`_config`, `launchLayout.ts` (`SHOWN_WHEN` por motor), i18n, ayuda y guía |
| W-B6 · tipo por columna | `feat: tipo destino por columna en el visor del plan` | `MigrationPlanner(column_overrides=…)`, aviso `TYPE_CHOICE_AVAILABLE` | Backend: `column_overrides` en `MigratePlanParams` (`domain/runs/operations.py`) y `PlannerOptions` (`integrations/util_bbdd/migrate.py`), con contrato y `gen:api`. Frontend: selector en las columnas elegibles de `PlanViewer.tsx`, botón «Replanificar» y panel «Tipos elegibles en este esquema» con el número de columnas; i18n y ayuda |
| W-B7 | `docs: huecos G84 en adelante resueltos en util_bbdd 9.1.0` | — | `docs/plan/UTIL_BBDD_GAPS.md` (entradas desde G84 y cabecera, hoy desfasada en «8.1.0»), `UTIL_BBDD_GAPS_PLAN.md`, guías |

**VERSION (H9)**: `release: v3.3.0 - …`.
- Se cambia la versión en 7 sitios: CHANGELOG, `backend/pyproject.toml`, `backend/app/__init__.py`,
  `frontend/package.json` y su lock, `uv.lock`, `info.version` de `openapi.json` y `UBW_TAG` de `.env.example`.
- `tests/integration/test_bench_dump.py` se ejecuta con el banco.

## 3. Fuera de alcance en la web

- W-07 (variante ODBC de la imagen): decisión de despliegue D13-6; P-02 de la librería acelera pymssql sin tocar la imagen.
- W-09 (`reflect_foreign_keys`): medido sin efecto en `2026-12-11-rendimiento-carga`.
- W-11 (`.csv.gz`, Parquet) y W-12 (`forkserver`): sesiones propias.

## 4. AUDIT_PLAN (parte web)

- **Riesgos funcionales**:
  - W-A1 cambia el valor que llega a la librería, pero no el de la API de la web.
  - W-A5 alarga el límite de dos operaciones de escritura, acotado como las demás operaciones largas (ADR-017).
  - Los planes de migración guardados con 9.0.1 tienen otra huella si se vuelven a planificar con 9.1.0 (cambios de DDL
    que corrigen pérdidas): se comprueba en W-B0 y se avisa en la guía de migración.
- **Riesgos técnicos**:
  - La regla 3 se mantiene: todo lo nuevo pasa por `integrations/util_bbdd/`.
  - El contrato (`openapi.json`) solo cambia en W-B2, W-B4 y W-B6.
  - La paridad i18n y de ayuda la vigilan `tests/unit/test_i18n.py`, `i18n.test.ts` y `helpMap.test.ts`.
- **Riesgos de seguridad**:
  - Opciones nuevas validadas con `Literal` y rangos.
  - `bfile_mode="content"` y `server_side_copy` son opt-in y se documentan.
  - Las reglas 5 y 6 (secretos y escritura en destino) no cambian.
- **Simplificaciones**: W-B2 desaparece si D-1 = no. W-B6 está en alcance (D-3 decidido: hasta L3.6).
- **Veredicto**: **GO_CONDICIONAL**, con las condiciones y decisiones del plan maestro (D-1 a D-5). La parte A puede
  empezar en cuanto se apruebe.
