# TRACEABILITY

## Session metadata
- id: 2026-12-15-rendimiento-excel-recuentos
- fecha: 2026-12-15
- rama: `perf/excel-recuentos` (sobre `develop` `9336ac2`)
- skill: new_feature
- fase: diagnóstico (solo información) + PLAN + AUDIT_PLAN + M1 + IMPLEMENT + AUDIT_CODE + VERSION

## Prompt issued
1. «Analizar el motivo por el que en el proyecto "Ejecución Carga bulk" en subir 400 registros tarda 55 segundos, la
   vista previa ha tardado mucho también y la lectura del fichero también. Dame solo información»
2. «PLAN y AUDIT_PLAN de los puntos 2 a 4»

## Context supplied
- `CLAUDE.md`, `.github/SHARED_INSTRUCTIONS.md`, `.github/prompts/new_feature.prompt.md`.
- `.ai/sessions/2026-12-11-rendimiento-carga/` (B1, D12-5, D13-5).
- Código: `backend/app/integrations/util_bbdd/bulk.py`, `backend/app/jobs/operations/bulk.py`,
  `backend/app/domain/uploads/files.py`, `backend/app/api/v1/schemas_bulk.py`.
- util_bbdd (solo lectura): `bulk/crud.py`, `metadata/storage.py`.

## AI output summary
- **Origen de los datos:** ejecuciones `bulk_preview` `01M9X6EKZG3DVPFXPH0WC1E8Q3` y `bulk_apply`
  `01M9X6JA5P88PAHDR90A5D4HFV` del proyecto 17. Se leyeron de `config.db` en solo lectura y de sus `run.log`,
  `result.json` y `carga.jsonl`.
- **Perfil de `build_bulk_preview`:** cProfile en el worker, en modo seco, sin commit en `config.db`, con el script por
  stdin porque el contenedor es de solo lectura.
  - 2 aperturas de openpyxl dominan el tiempo; el 99 % está en `read_string_table`.
  - `SELECT count(*)` tarda 8,7 s.
- **Inspección del `.xlsx`:**
  - 4 hojas, una de 1 000 000 de filas;
  - `sharedStrings.xml` de 92,5 MB con 2 997 954 cadenas distintas;
  - `load_workbook` tarda 15,1 s.
- **Log de acceso de `web`:** `GET …/uploads/{id}/info` tardó 46 985 ms.
- **Verificado en el entorno:**
  - pandas 3.1.2: `ExcelFile` (gestor de contexto, `sheet_names`, `parse(nrows=…)`), `engine="calamine"`,
    `python-calamine` ≥ 0.4.0 y la obsolescencia del motor por defecto.
  - PyPI: `python-calamine` 0.10.0 (2026-11-27, MIT, wheels cp315 manylinux x86_64/aarch64 y win_amd64).
- **Documentos emitidos:** `00_REQUEST.md` y `PLAN.md` (PLAN + AUDIT_PLAN, veredicto GO_CONDICIONAL). No se cambió
  código.
- **Aprobación:** el usuario aprobó las recomendaciones D-1 a D-4 («Aprobar las recomendaciones»).
- **Rama (D-1):** `perf/excel-recuentos`, creada desde `b7b564b` (hotfix 3.0.1, ya confirmado y subido). Durante
  IMPLEMENT, la sesión «Normalización parámetros motores», que trabaja en la misma carpeta, fusionó el PR #64 y dejó la
  copia en `develop`. Los cambios sin confirmar se devolvieron con `git stash` y la rama se rebasó sobre `develop`
  (`9336ac2`) sin conflictos.
- **E1** (`d91b407`):
  - `_workbook` / `_read_xlsx` / `_load` en `files.py` con `pd.ExcelFile` y `pd.read_excel(book, …)`
    (`ExcelFile.parse` está obsoleto en pandas 3.1);
  - test `test_excel_is_opened_once_per_read`.
- **M1** (`build/logs/excel_perf/m1_calamine.py`, `m1.json`, `m1_entities.py`, `m1_entities.json`), con 3
  repeticiones alternas.

  | Caso | openpyxl | calamine |
  |---|---|---|
  | Libro real (`describe` / hoja de 400 filas) | 13,9-14,8 s | 0,96-1,06 s |
  | Hoja de 1 M de filas | 47,2 s | 11,3 s |
  | 100 000 filas generadas | 5,7-6,6 s | 0,86-0,95 s |

  - `assert_frame_equal` verdadero en los tres casos y con el libro de tipos (enteros, decimales, fechas,
    booleanos, vacíos, ceros a la izquierda, fórmulas sin caché, columna mixta).
  - Entidades XML (billion laughs y externa, en la hoja y en `sharedStrings.xml`): calamine no las expande y el libro
    falla en ≤ 1 ms. openpyxl también falla (límite de amplificación de expat / entidad no definida).
  - La regla de adopción se cumple.
- **E2** (`4fb08e3`):
  - `python-calamine>=0.10.0` (`uv lock`: solo se añade 0.10.0) y `XLSX_ENGINE = "calamine"`;
  - tests `test_calamine_reads_the_same_frame_as_openpyxl` y `test_a_workbook_with_xml_entities_is_rejected`.
- **E3** (`82d24fc`):
  - `verify_counts` en `BulkPreviewParams`, `BulkOptions`, `build_bulk_preview` (`_timed_count`, `count_hints`,
    `target_count_slow` ≥ 5 s) y `run_bulk`;
  - `applied_rows` y `result_message` en el job;
  - esquemas (`target_rows` y `target_rows_before` nullables, `verify_counts`), OpenAPI y `schema.d.ts`;
  - interruptor en `BulkTab.tsx`, «sin contar» en `BulkPreviewViewer.tsx` y `BulkResultView.tsx`, i18n es/en;
  - tests en backend (3) y frontend (3 nuevos y fixtures).
  - Desviación del PLAN: no hizo falta catálogo i18n en el backend, porque los mensajes de progreso del job van en
    español directo.
- **Docs** (`3c69433`): `carga.md` (guía), ayuda es/en, enmienda de ADR-010, nota de D12-5 en G70 y CHANGELOG
  (`[Unreleased]`). `zensical build --strict` sin incidencias.
- **Validación:**
  - frontend: `format:check`, `lint`, `typecheck`, `npm test` (51 ficheros, 352 tests) y `build` en verde;
  - backend: `ruff format --check`, `ruff check`, `mypy` (143 ficheros) y `export_openapi.py --check` en verde
    (`build/logs/backend_checks.txt`);
  - `pytest -m "not integration"`: 1025 passed, 2 skipped (necesitan `sh`) en 625 s (`build/logs/backend_pytest.txt`).
  - Un primer `pytest` sin `-m` se paró a mano: `tests/integration/test_bench_bulk.py` daba errores y esperaba a
    agotar el tiempo de conexión porque los contenedores bench de util_bbdd no estaban levantados. **No verificado:**
    el banco de integración en los 5 motores.
- **AUDIT_CODE:** revisión del diff `develop..HEAD`, sin hallazgos que bloqueen.
  - `verified` solo se calcula con los dos recuentos.
  - `applied_rows` en el backend y `appliedRows` en el frontend tratan cualquiera de los dos recuentos a `null`.
  - El aviso de «sin verificar» (`uncounted`) ya no salta cuando el recuento se desactivó.
  - Los errores de calamine siguen llegando como `UploadContentError` (`_workbook` → `workbook_unreadable`;
    `_reading` → `unreadable`).
  - No hay más consumidores de `target_rows` en el backend ni en los e2e.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| REQUEST | `.ai/sessions/2026-12-15-rendimiento-excel-recuentos/00_REQUEST.md` | emitido |
| PLAN + AUDIT_PLAN | `.ai/sessions/2026-12-15-rendimiento-excel-recuentos/PLAN.md` | emitido |
| M1 | `build/logs/excel_perf/` (fuera del repo) | medido |
| IMPLEMENT | rama `perf/excel-recuentos`: `d91b407` (E1), `4fb08e3` (E2), `82d24fc` (E3), `3c69433` (docs) | completado |

## Directrices para Futuras IAs
- **[bulk/Excel]**: openpyxl parsea entera la tabla de cadenas común del libro (`xl/sharedStrings.xml`) en cada
  `load_workbook`, también con `read_only=True` y aunque se lea otra hoja. Una hoja grande en el mismo libro encarece
  la lectura de una hoja pequeña (15,1 s con 3 M de cadenas distintas).
- **[bulk/Excel]**: `read_frame` y `describe` (`domain/uploads/files.py`) abrían el libro 2 y 3 veces
  (`sheet_names()` + `pd.read_excel()`).
- **[bulk/recuentos]**: `_count` (`integrations/util_bbdd/bulk.py`) es un `COUNT(*)` exacto. En MariaDB con 23 M de
  filas cuesta unos 9 s en caliente y unos 30 s en frío con `innodb_buffer_pool_size` de 128 MB. La medición del
  2026-12-11 (≤ 0,08 s) era con 200 000 filas.
- **[medición]**: el contenedor del worker tiene la raíz de solo lectura (`docker cp` falla). Los scripts de
  diagnóstico se pasan por stdin: `docker exec -i util_bbdd_web-worker-1 sh -c 'cd /app; /opt/venv/bin/python -' <
  script.py`.
- **[medición]**: el log de acceso de `util_bbdd_web-web-1` (`app.access`) da la duración de cada petición en `ms`, útil
  para medir `/uploads/{id}/info` sin instrumentar.
- **[bulk/Excel]**: `XLSX_ENGINE` (`domain/uploads/files.py`) es el único punto que elige el lector de `.xlsx`. Todas
  las lecturas pasan por `_workbook` (una apertura) y `pd.read_excel(book, …)`; no se usa `ExcelFile.parse`, obsoleto
  en pandas 3.1.
- **[bulk/Excel]**: openpyxl escribe las cadenas *inline* (`t="inlineStr"`), sin `xl/sharedStrings.xml`. Para probar
  la tabla de cadenas común hay que construirla a mano (`build/logs/excel_perf/m1_entities.py`, `shared()`).
- **[bulk/recuentos]**: `verify_counts=False` deja `target_rows`, `target_rows_before`, `target_rows_after` y
  `verified` en `None`. `applied_rows` y la interfaz usan entonces `committed − rejected`. Los resultados anteriores a
  la 3.1.0 no traen `verify_counts`: se leen como `true`.
- **[git]**: varias sesiones comparten `C:\Desarrollo\python\libs\util_bbdd_web`. Otra sesión puede cambiar la rama
  activa (p. ej. a `develop` tras fusionar un PR) y los cambios sin confirmar viajan con ella. Antes de confirmar,
  comprueba `git branch --show-current`.

## Veredicto final
Veredicto: GO. Versión 3.1.0 cerrada en `perf/excel-recuentos`.

- **Release:** commit `release: v3.1.0 - lectura de Excel y recuentos opcionales en la carga bulk`. Cambia las siete
  versiones de `docs/guides/publicar_version.md` § 5. `UBW_TAG` de `.env.example` estaba en 2.12.0 y pasa a 3.1.0.
- **Comprobado tras subir la versión:** `uv lock --check --offline`, `export_openapi.py` (solo `info.version`),
  `gen:api` sin cambios y `pytest -k "version or health"` (7 passed).
- **API HTTP:** no hay endpoints nuevos ni retirados.
  - `BulkPreviewParams.verify_counts` es opcional, por defecto `true`.
  - `BulkPreviewOut.target_rows` y `BulkResultOut.target_rows_before` pasan a ser nullables.
  - Se añade `verify_counts` en la vista previa y en el resultado.
  - Se añade el código de aviso `target_count_slow`.
- **Migraciones:** ninguna (Alembic sigue en `0019`); no hay variables `UBW_*` nuevas.
- **Compatibilidad:** util_bbdd 8.0.0, pandas 3.1.2 y `python-calamine` 0.10.0 (rueda abi3 para Linux y Windows).
- **Rollback:** imagen 3.0.1 (`UBW_TAG=3.0.1`), sin `alembic downgrade`. Los `preview.json` y `result.json` de la
  3.1.0 con `verify_counts: false` llevan recuentos `null`. La interfaz de la 3.0.1 los espera numéricos: en esas ejecuciones
  los recuentos y las filas aplicadas pueden salir vacíos o mal calculados (no comprobado). Las demás no cambian.

Pendientes al cierre:
- Push y PR de `perf/excel-recuentos` hacia `develop`, y después la publicación (pasos 6-8 de `publicar_version.md`).
  Ninguno está hecho: necesitan petición.
- Banco de integración (`tests/integration/test_bench_bulk.py`) con los contenedores bench levantados.
- `docker compose up -d --build`, `/api/health` y E2E con la imagen 3.1.0 (no ejecutados).
- Medir en el worker la misma carga de 400 filas con la imagen 3.1.0.
