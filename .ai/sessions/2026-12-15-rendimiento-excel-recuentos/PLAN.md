# PLAN + AUDIT_PLAN: lectura de Excel y recuentos del destino en la carga bulk

- **Sesión:** `2026-12-15-rendimiento-excel-recuentos`
- **Versiones:** web 3.0.1 (hotfix `fix/oracle-client-mode` sin confirmar), util_bbdd 8.0.0, pandas 3.1.2, openpyxl
  3.1.5.
- **Fase:** PLAN + AUDIT_PLAN, sin implementar. La petición está en [00_REQUEST.md](00_REQUEST.md).
- **Antecedente:** [2026-12-11-rendimiento-carga](../2026-12-11-rendimiento-carga/PLAN.md). Allí se leyó el Excel una
  vez por ejecución (B1), se aplazó calamine (D13-5) y se mantuvieron los `COUNT(*)` porque costaban ≤ 0,08 s con
  200 000 filas (D12-5).

## 0. Petición (resumen)

Planificar tres mejoras:

1. **E1 (punto 2):** abrir el Excel una sola vez por lectura.
2. **E2 (punto 3):** lector `calamine`.
3. **E3 (punto 4):** no pagar el `COUNT(*)` de tablas destino grandes.

Todas salen del diagnóstico de la carga de 400 filas del proyecto «Prueba», que tarda 55 s.

## 1. Mediciones (2026-12-15, contenedor `util_bbdd_web-worker-1`, solo lectura)

**Caso.**

- **Fichero:** `pruebas_bulk_202610301057.xlsx`, de 65 MB.
- **Hojas:** 4. Las dos primeras tienen 400 filas. La tercera (`pruebas_bulk_202610301816`) tiene 1 000 000 de filas
  (445 MB descomprimida).
- **Tabla de cadenas común del libro** (`sharedStrings.xml`): 92,5 MB descomprimida, con 5 004 830 referencias y
  2 997 954 cadenas distintas.
- **Destino:** MariaDB `192.168.1.103`, tabla `pruebas_util.pruebas_bulk` con 23 161 133 filas.
- **Caché de MariaDB:** `innodb_buffer_pool_size` = 128 MB.

| Medición | Resultado | Cómo |
|---|---|---|
| `openpyxl.load_workbook(read_only=True, data_only=True)` | **15,1 s** por apertura, sea cual sea la hoja | Cronómetro en el worker. cProfile: el 99 % está en `read_string_table` |
| `GET …/uploads/{id}/info` (lectura del fichero en el asistente) | **46 985 ms** | Log de acceso de `util_bbdd_web-web-1`, 15:51:52 |
| Vista previa (`bulk_preview`) | 63 s | `run.log`: el SQL de muestra se escribe a los 31 s, después llegan el recuento y los avisos |
| Carga (`bulk_apply`) | 55 s | `run.log` + `carga.jsonl` |
| INSERT de 400 filas | **0,23 s** | `elapsed_s` de la auditoría |
| `SELECT count(*) FROM pruebas_util.pruebas_bulk` | **8,7 s** en caliente; probablemente unos 30 s en frío | Envoltorio de `Connection._execute_context` en el perfil de la vista previa. El dato en frío se deduce del hueco de 32 s tras el SQL de la vista previa real |
| Resto de sentencias SQL de la vista previa (14) | 0,1 s en total | Mismo perfil |

**Cuántas veces se abre el libro:**

| Paso | Aperturas | Dónde |
|---|---|---|
| Lectura del fichero (`describe`) | 3 | `read_frame(nrows=5)` llama a `sheet_names()` y a `pd.read_excel()`; después `describe` vuelve a llamar a `sheet_names()` (`domain/uploads/files.py:183,187,241`) |
| Vista previa | 2 | `read_frame` (`sheet_names` + `read_excel`); B1 ya evita leerlo más veces |
| Carga | 2 | Igual |

**Reparto de los 55 s de la carga:**

| Paso | Tiempo |
|---|---|
| 2 aperturas del Excel | unos 30 s |
| `COUNT(*)` antes | unos 9-15 s |
| INSERT | 0,23 s |
| `COUNT(*)` después | unos 9 s |

**Reparto de los 63 s de la vista previa:**

| Paso | Tiempo |
|---|---|
| 2 aperturas del Excel | unos 30 s |
| `COUNT(*)` en frío | unos 30 s |

## 2. PLAN

### E1: el Excel se abre una sola vez por lectura (punto 2)

**Objetivo.** Cada lectura de un `.xlsx` abre el libro una vez y saca de esa apertura la lista de hojas y los datos.

**Rutas:**

- `backend/app/domain/uploads/files.py`:
  - Nueva función interna `_read_xlsx(path, options, nrows) -> tuple[DataFrame, list[str]]`. Usa
    `with pd.ExcelFile(path, engine=XLSX_ENGINE) as book:` (verificado en pandas 3.1.2: `ExcelFile` es gestor de
    contexto, con `sheet_names` y `parse(sheet_name, nrows=…)`). Comprueba la hoja con `book.sheet_names`, que ya
    está leída, y lee con `book.parse`.
  - `read_frame` la usa en la rama de Excel.
  - `describe` la usa también, sin el segundo `sheet_names()`. Con una hoja vacía devuelve las hojas de la misma
    apertura en lugar de reabrir el libro.
  - Un libro que no se puede abrir sigue dando `uploads.workbook_unreadable` y una hoja que no existe,
    `uploads.missing_sheet`.
  - `sheet_names()` se queda para quien la importe; hoy solo la usa este módulo.
- **`XLSX_ENGINE = "openpyxl"` explícito.** pandas 3.1 marca como obsoleto no indicar el motor, porque su valor por
  defecto cambiará a calamine (`io/excel/_base.py`, `deprecated:: 3.1.0`). Fijarlo evita el aviso y un cambio de
  lector sin querer al subir pandas.

**Contrato HTTP, modelo de datos, migración:** sin cambios.

**Efecto esperado en este caso:**

| Paso | Antes | Después |
|---|---|---|
| Lectura (`/info`) | unos 47 s | unos 15 s |
| Vista previa | 63 s | unos 48 s |
| Carga | 55 s | unos 40 s |

**Tests:**

- `tests/unit/test_bulk_units.py` o un nuevo `tests/unit/test_upload_files.py`:
  - `pd.ExcelFile` se abre **una vez** en `describe`, en `read_frame` y en la hoja vacía (se cuenta con un
    `monkeypatch` que envuelve `pd.ExcelFile`).
  - Los errores `missing_sheet`, `workbook_unreadable` y `no_columns` no cambian.
  - `describe` de una hoja vacía sigue devolviendo las hojas.
- Los tests de API de subida y de vista previa con `.xlsx` siguen en verde.

**Commit:** `perf(backend): el Excel se abre una vez por lectura`.

### E2: lector `calamine` para `.xlsx` (punto 3, condicionado a la medición M1)

**Objetivo.** Leer los `.xlsx` con `python-calamine` (Rust) mediante `pd.ExcelFile(engine="calamine")` en lugar de
openpyxl. La tabla de cadenas común es la que cuesta, y calamine la lee en Rust.

**Dependencia (verificada en PyPI el 2026-12-15):**

- `python-calamine==0.10.0`, publicada el 2026-11-27 y dentro de `exclude-newer = "2026-12-10T23:59:59Z"`.
- Licencia MIT.
- Wheels `cp315` para manylinux x86_64 y aarch64 y para win_amd64.
- pandas 3.1.2 exige `python-calamine` ≥ 0.4.0 (`compat/_optional.py`).

openpyxl se queda: util_bbdd lo usa para escribir Excel.

**M1, medición previa (primer paso de IMPLEMENT, antes de añadir la dependencia).** Script en `build/logs/excel_perf/`
con `uv run --frozen --with python-calamine==0.10.0`:

1. **Tiempo** de `describe`, de `read_frame` de la hoja de 400 filas y de la hoja de 1M filas de este libro, y de un
   Excel de 100 000 filas sin cadenas compartidas grandes (el del banco del 2026-12-11). Motores: openpyxl y calamine,
   3 repeticiones alternas.
2. **Equivalencia** del `DataFrame` entre los dos motores: columnas, `dtypes` y valores. Casos:
   - enteros, decimales, fechas y fechas con hora;
   - booleanos, celdas vacías, texto con ceros a la izquierda;
   - fórmulas con valor en caché (openpyxl lee con `data_only=True`);
   - una hoja vacía.
3. **SQL de muestra** (`carga_insert.sql`) y resultado de `BulkCrud.preview` iguales con los dos motores sobre el
   fichero de pruebas.

**Regla de adopción:**

- Calamine entra solo si cumple las dos condiciones:
  - la apertura es al menos 3 veces más rápida en el libro grande;
  - los frames son iguales o las diferencias se pueden normalizar en `files.py` sin tocar util_bbdd.
- Si no las cumple, E2 se descarta y queda anotado en TRACEABILITY con las cifras.

**Rutas si se adopta:**

- `backend/pyproject.toml` (dependencia, con un comentario sobre su motivo) y `uv.lock`.
- `XLSX_ENGINE = "calamine"` en `files.py`.
- `sheet_names()` pasa a usar `pd.ExcelFile` para no depender de openpyxl en la lectura.
- Imagen Docker reconstruida. Trivy y `pip-audit` la cubren en el CI.

**Contrato HTTP:** sin cambios.

**Tests:**

- Los de E1 con el motor nuevo.
- Un test de equivalencia con un `.xlsx` de fixtures generado en el test con openpyxl (tipos de M1).
- Un test de que un `.xlsx` con entidades XML (*billion laughs*) en `sharedStrings.xml` falla con `UploadContentError`
  o se lee sin expandirlas, en tiempo acotado.

**Documentación:**

- `docs/guides/carga.md` § «Rendimiento por motor» (Excel).
- `docs/guides/onboarding_dev.md` si recoge las dependencias.
- `CHANGELOG.md`.

**Commit:** `perf(backend): lectura de Excel con calamine`.

### E3: opción «Comprobar el recuento del destino» (punto 4)

**Objetivo.** Hacer opcional, por ejecución, la defensa de D12-5: el `COUNT(*)` de la vista previa y los de antes y
después de la carga, con `verified`.

- Activada por defecto: el comportamiento actual no cambia.
- La vista previa avisa cuando el recuento es lento, con el tiempo medido y no estimado.
- Desactivarla ahorra los tres `COUNT(*)`, a cambio de no comprobar con el recuento lo que util_bbdd dice haber
  confirmado. `committed` es fiable desde util_bbdd 4.5.0 (G37/G70).

**Rutas por capa:**

- **Backend, parámetros:**
  - `domain/runs/operations.py`: `BulkPreviewParams.verify_counts: bool = Field(default=True, …)`.
  - Las vistas previas antiguas sin el campo valen `True`.
- **Integración** (`integrations/util_bbdd/bulk.py`):
  - `BulkOptions.verify_counts`.
  - `build_bulk_preview`:
    - con la opción, `target_rows` es el `COUNT(*)` cronometrado; sin ella, `None`;
    - aviso `target_count_slow` (`params.seconds`) en `performance_hints` si el recuento tardó ≥
      `SLOW_COUNT_SECONDS` = 5 s.
  - `run_bulk`:
    - sin la opción, no hay `_count` antes ni después;
    - `target_rows_before` y `target_rows_after` son `None`, `verified` es `None` y `verify_counts: false` queda en el
      resultado.
- **Job** (`jobs/operations/bulk.py`):
  - `applied_rows` ya trata `target_rows_after is None` como `committed − rejected`.
  - `result_message` distingue «recuento no solicitado» del caso actual «no se pudo contar (¿read_timeout?)», que
    comprueba `result.get("verify_counts", True)`.
- **Contrato** (`api/v1/schemas_bulk.py`):
  - entrada: `verify_counts` en el esquema de la vista previa;
  - `BulkPreviewOut.target_rows: int | None`;
  - `BulkResultOut.target_rows_before: int | None`;
  - `BulkResultOut.verify_counts: bool = True`;
  - código `target_count_slow` en la descripción de `performance_hints`.
  - Después: `scripts/export_openapi.py` y `npm run gen:api` (regla 7).
- **i18n backend:** `i18n/catalog/runs.py`, mensaje final sin recuento.
- **Frontend:**
  - `features/bulk/BulkTab.tsx`: casilla en las opciones, junto a «Desactivar índices», con texto de ayuda.
  - `features/runs/bulk/BulkPreviewViewer.tsx`: `target_rows` nulo se muestra como «—» con «sin contar», y el aviso
    `target_count_slow`.
  - `features/runs/bulk/BulkResultView.tsx`: «antes» nulo y `appliedRows` con `target_rows_before` nulo.
  - `i18n/{es,en}/features.json`.
- **Documentación:**
  - `docs/guides/carga.md` §2 y §4 y «Rendimiento por motor».
  - `docs/help/{es,en}/carga.md`.
  - Enmienda de `docs/adr/ADR-010-carga-bulk.md`.
  - Nota de D12-5 en `docs/plan/UTIL_BBDD_GAPS.md` G70: se mantiene por defecto y se puede desactivar por ejecución.
  - `CHANGELOG.md`.

**Modelo de datos y migración:** ninguno. Los parámetros van en el JSON de `runs.params` y el valor por defecto cubre
los antiguos.

**Permisos:** los de la vista previa y la carga, sin cambios. La regla 6 no cambia: modo seco, confirmación, owner con
`data.write` y conexión no `read_only`.

**Efecto esperado en este caso, con la opción desactivada:**

- Vista previa: −9 a −30 s.
- Carga: unos −18 s.

Con E1 y E3, la carga de 400 filas bajaría de 55 s a unos 15 s. Con E2, si M1 lo confirma, a unos pocos segundos.

**Tests:**

- `test_bulk_units.py`:
  - con `verify_counts=False`, `_count` no se llama en la vista previa ni en la carga, y `target_rows`, `before`,
    `after` y `verified` son `None`;
  - con `True` no cambia nada;
  - `target_count_slow` aparece con un `_count` simulado lento y no aparece con uno rápido.
- `tests/api/test_bulk.py`:
  - una vista previa sin el campo vale `True`;
  - el resultado sin recuento valida contra `BulkResultOut`;
  - el mensaje final no menciona `read_timeout`.
- Frontend:
  - `bulk.test.tsx`: la casilla envía `verify_counts`;
  - `bulkRun.test.tsx`: «—», el aviso y el resultado sin «antes»;
  - `i18n.test.ts`.
- `tests/integration/test_bench_bulk.py` en verde con la opción por defecto.

**Commit:** `feat: opción para no comprobar el recuento del destino en la carga bulk`.

### Entrega

- **Rama:** `perf/excel-recuentos`, desde `develop` una vez cerrado el hotfix 3.0.1 (D-1).
- **Commits:**
  1. E1.
  2. E2 (o la nota de su descarte).
  3. E3 (backend → OpenAPI → `gen:api` → frontend).
  4. `docs`.
  5. `release: v3.1.0 - lectura de Excel y recuentos opcionales en la carga bulk` (MINOR: E3 añade campos).
- **Antes de cerrar IMPLEMENT:** los «Comandos de desarrollo» de SHARED (backend, contrato, frontend y
  `zensical build --strict`).
- **Medición final:** repetir la medición en el worker con el mismo libro (antes/después en TRACEABILITY).

---

# AUDIT_PLAN

## Riesgos funcionales

- **E1:** el comportamiento no cambia (mismas hojas, mismos datos y errores). El único cambio visible es el tiempo.
- **E2:**
  - Los dos lectores pueden dar tipos distintos: números enteros como `int` o `float`, fechas como `datetime` o
    `date`, celdas vacías, booleanos. Eso llegaría a la muestra, al SQL generado y a la normalización de `BulkCrud`.
  - Por eso M1 compara frames y SQL antes de adoptarlo, y la regla de adopción lo descarta si no son equivalentes.
  - Las fórmulas sin valor en caché pueden diferir: openpyxl con `data_only=True` da `None`. Se incluye en M1.
- **E3:**
  - Con la opción desactivada se pierde la detección de escrituras concurrentes en el destino, que fue el motivo de
    D12-5.
  - Por eso va **activada por defecto**, es una decisión por ejecución que queda en `runs.params` y el resultado lo
    dice (`verify_counts: false`).
  - En DELETE, `verified` dependía de `before − after == matches`: sin recuento queda `None`. `matches` se sigue
    contando y `MatchesChangedError` se mantiene.
- **Aviso `target_count_slow`:** es informativo y usa el tiempo real del recuento de esa vista previa, que varía con
  la caché. El umbral de 5 s es orientativo.

## Riesgos técnicos

- **E2:**
  - Es una dependencia nativa nueva. Tiene wheels cp315 para las plataformas de la imagen y de desarrollo; Trivy y
    `pip-audit` la vigilan.
  - **Sin abi3:** cada salto de Python necesitará su wheel. Hoy `requires-python` es `>=3.15,<3.16`.
  - **Pendiente de verificar en M1:** que calamine (quick-xml) no expande entidades XML de un fichero hostil. El
    límite de tamaño descomprimido (`check_content`) se mantiene delante.
- **E3, contrato:**
  - `target_rows` y `target_rows_before` pasan a ser nullables. Los clientes generados lo reflejan (`schema.d.ts`) y
    el frontend debe tratar `null` donde hoy hace restas (`BulkResultView.tsx:20-21`).
  - Es un cambio compatible para lectores que toleren `null`, pero el tipo cambia: MINOR, con nota en CHANGELOG.
- **E1:** en un `.xlsx` corrupto, el error de `pd.ExcelFile` llega desde otro punto. El envoltorio `_reading()` y el
  mensaje `workbook_unreadable` deben cubrirlo, y lo verifica el test.
- **Lo que no se resuelve:** aunque se lea la hoja de 400 filas, openpyxl parsea la tabla de cadenas común del libro
  entero. Sin E2, un libro con hojas grandes ajenas sigue costando unos 15 s por lectura. El punto 1 del diagnóstico
  (CSV o libro con solo la hoja) sigue siendo la recomendación de uso, y la guía lo dirá.

## Seguridad

- **E1 y E3:** sin superficie nueva. El fichero sigue pasando por `check_content`: tamaño descomprimido, macros y
  contenido.
- **E2:** analizador nativo de un fichero del usuario. Mitigaciones: el límite de tamaño previo, el test de entidades
  XML y que corre en el subproceso del job o en el hilo de la petición `/info`, como hoy. Si M1 no puede verificar el
  comportamiento ante entidades, E2 no entra.
- **E3:** no expone datos nuevos: el aviso lleva segundos. Desactivar la comprobación no relaja la regla 6.

## Accesibilidad (WCAG 2.2 AA)

- La casilla de E3 usa el mismo `Checkbox` con etiqueta y descripción que «Desactivar índices».
- El aviso usa el `Alert` con título de `performance_hints`.
- «—» lleva texto accesible («sin contar»), no solo el guion.
- Los tests consultan por rol y texto.

## Simplificaciones propuestas

- **E1:** una sola función interna `_read_xlsx` para `read_frame` y `describe`, sin caché entre peticiones. La caché
  por ejecución de B1 ya cubre las pasadas del job.
- **E2:** sin ajuste `UBW_*` para elegir el lector. Una constante en `files.py`; si M1 lo valida, no hace falta
  marcha atrás en caliente.
- **E3:** el aviso de lentitud se calcula con el recuento que ya se hace, sin estimaciones del catálogo.

## Alternativas descartadas

- **Estimación del catálogo** (`information_schema.TABLES.TABLE_ROWS`, `pg_class.reltuples`, `num_rows`…):
  - util_bbdd 8.0.0 no la ofrece (verificado: `metadata/storage.py` da tamaños, no filas);
  - la web tendría que mantener SQL de catálogo por motor, contra el espíritu de ADR-006;
  - además no sirve para `verified`, que necesita un recuento exacto.
  - Podría pedirse como hueco G83 si se quiere mostrar «≈ N filas» en la vista previa (D-4).
- **Desactivar el recuento automáticamente por encima de un umbral:** la vista previa seguiría pagando el primer
  `COUNT(*)`, y retirar una defensa sin que el usuario lo decida contradice D12-5.
- **Reutilizar el recuento de la vista previa como «antes» de la carga:** las escrituras entre la vista previa y la
  carga darían un `verified` falso.
- **Leer solo la hoja pedida sin la tabla de cadenas común:** ni openpyxl ni pandas lo permiten. Se descarta
  implementar un lector propio de XML.

## Fuera de alcance

- Convertir automáticamente el Excel a CSV al subirlo.
- Cachear `describe` entre peticiones (cambiar de hoja en el asistente vuelve a leer el libro).
- Subir `innodb_buffer_pool_size` de ese MariaDB: es configuración del servidor. El informe de preparación ya lo avisa.

## Veredicto: **GO_CONDICIONAL**

**Condiciones:**

1. Respuesta a D-1 a D-4.
2. E2 solo entra si M1 cumple la regla de adopción y el test de entidades XML.

E1 y E3 no dependen de util_bbdd ni de M1.

## 3. Decisiones para el usuario

| # | Decisión | Recomendación |
|---|---|---|
| D-1 | Rama y versión | `perf/excel-recuentos` desde `develop` después de confirmar y fusionar el hotfix 3.0.1 (hoy sin confirmar en `fix/oracle-client-mode`). Release 3.1.0 |
| D-2 | E2: medir y, si cumple, añadir `python-calamine==0.10.0` | Sí, con M1 como puerta. Revoca D13-5 («medir después de B1»): B1 ya está y el caso de hoy lo justifica |
| D-3 | E3: opción por ejecución, activada por defecto, con aviso a partir de 5 s | Sí. Enmienda D12-5 sin retirarla: la defensa sigue por defecto |
| D-4 | Pedir a util_bbdd una estimación de filas del catálogo (G83) para mostrar «≈ N filas» con la comprobación desactivada | No por ahora. Con E3, la vista previa muestra «sin contar» |
