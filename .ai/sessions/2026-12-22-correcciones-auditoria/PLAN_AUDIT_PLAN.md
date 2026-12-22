# Correcciones del AUDIT_CODE de `aa64f83` (Parquet) y `18a98d3` (forkserver) — PLAN + AUDIT_PLAN

Sesión `2026-12-22-correcciones-auditoria` (web). Origen: `2026-12-22-security-parquet-paginas/AUDIT_CODE.md`
(RECHAZADO: S-5 a S-10) y `2026-12-22-isolated-forkserver/AUDIT_CODE.md` (APROBADO CON CONDICIONES: F-1 a F-3).
Esta sesión se detiene tras AUDIT_PLAN.

## PLAN

### Hechos medidos (2026-12-22, pyarrow 26.0.1, `backend/.venv` en Windows)

Pruebas de concepto fuera del repositorio (`poc.py`, `poc_c.py`, `poc_rows.py`, en `audit-code-poc/` de las notas
compartidas), con el generador `2026-12-22-security-parquet-paginas/scripts/gen_parquet_malo.py`.

| # | Hecho | Consecuencia |
|---|---|---|
| S-5 | Cabecera con el campo 2 como `i32` (50 MB, el real) y repetido al final como `i64` (10): `declared_uncompressed` da 10; Arrow lee los 50 MB. El Thrift C++ de Arrow solo asigna el campo si llega como `i32`; el lector propio se queda con el último entero de cualquier tipo | El tope nuevo no acota nada frente a un atacante: S-1 sigue abierto |
| S-6 | Parquet legítimo de 485 KB (1 000 columnas `int64` a cero, diccionario/RLE): páginas 47 KB, pie 256 KB, pico del *pool* de Arrow 541 MB con tope 300 MB. `_parquet_decoded_bytes` compara después de cada bloque de 50 000 filas | Hace falta un tope **antes** de leer para las columnas que no son texto |
| S-7 | `created_by = "parquet-mr version 1.2.8"` y una página de 82 bytes justo tras `total_compressed_size`: declarado 5 bytes; Arrow lee la página (1 MB) por el relleno PARQUET-816 (hasta 100 bytes tras el fragmento) | El recorrido de páginas tiene que tener en cuenta ese relleno o rechazar esos ficheros |
| **S-11 (nuevo)** | Pie del fichero con `num_rows = 1` y un grupo de 1 000 filas: `metadata.num_rows` da 1, `read_table` e `iter_batches` dan 1 000. Con el grupo declarando 10 filas y 1 000 valores en las páginas, Arrow lee 10 | El tope `bulk_max_rows` (`files.py`, `metadata.num_rows`) se salta con el pie del fichero. Las filas que manda Arrow son las de **cada grupo**: sirven para S-6 |
| F-1 | `mypy` en Windows: `PipeConnection` no es `Connection` (`isolated.py:169`, `:192`). En Linux pasa | Solo el tipo; sin cambio de comportamiento |

**Gravedad de S-11**: MEDIUM. Salta el tope de filas de la carga
(1M por defecto); la memoria la sigue acotando el tope de tamaño (S-6 una vez corregido).

### Diseño

**1. Lector Thrift estricto (S-5)** — `parquet_pages.py`:

- En la estructura de primer nivel de `PageHeader`, los campos 1 (`type`), 2 (`uncompressed_page_size`) y 3
  (`compressed_page_size`) tienen que llegar como `i32` (tipo compact 5) y **una sola vez**. Otro tipo, o repetido →
  `PageHeaderError` («Parquet ilegible»). Ningún escritor legítimo los repite ni los cambia de tipo.
- El resto de campos se sigue saltando como hoy (Thrift C++ también los salta).

**2. Relleno PARQUET-816 (S-7)** — `parquet_pages.py`:

- Arrow amplía el rango si `created_by` es de la aplicación `parquet-mr` con versión < 1.2.9 o sin versión legible
  (`ApplicationVersion` y `PARQUET_816_FIXED_VERSION` de Arrow).
- Opción recomendada (D-2 a): **rechazar** esos ficheros con `parquet_unreadable` cuando `created_by` contiene
  `parquet-mr` (sin distinguir mayúsculas) y la versión no se puede confirmar ≥ 1.2.9. Son ficheros de 2013 o
  anteriores; un falso positivo rechaza, nunca acepta a ciegas.
- La regla exacta (qué cadenas activan el relleno) se comprueba en IMPLEMENT leyendo `ApplicationVersion` de Arrow 26
  y con el caso C (con y sin versión, con mayúsculas distintas). Si la lectura del código lo desmiente, se ajusta y se
  anota.

**3. Tope antes de leer las columnas (S-6) y filas por grupo (S-11)** — `files.py`, en `_check_parquet`:

- `rows = Σ row_group(i).num_rows`. Si un grupo declara filas negativas → ilegible. El tope `bulk_max_rows` se
  comprueba con `max(rows, metadata.num_rows)` (S-11). Que los dos no coincidan no se rechaza por sí mismo (D-4).
- `estimated = rows × Σ ancho(columna)` con el esquema Arrow (`schema_arrow`), **antes** de `declared_uncompressed`
  y de leer nada:
  - ancho fijo: `type.bit_width / 8` (booleano: 1/8), más 1/8 por la máscara de nulos;
  - texto y binario (se leen como diccionario): 4 bytes del índice por fila; el diccionario ya lo acotan las páginas;
  - cualquier otro tipo que no tenga ancho fijo y no sea texto: hoy solo pueden ser los anidados, ya rechazados; si
    aparece otro, se rechaza (`parquet_unreadable`) en vez de suponer.
- Si `estimated > max_uncompressed` → `parquet_uncompressed_too_large` (mensaje existente).
- `_parquet_decoded_bytes` se queda: sigue midiendo lo que ocupan los textos expandidos (W-11). Con el tope previo,
  ningún bloque puede pasar de `max_uncompressed` en las columnas de ancho fijo.
- **Coste para ficheros legítimos**: el de 1M filas × 8 columnas de W-11 estima del orden de 50 MB (< 300 MB). Se mide
  en IMPLEMENT con el fichero `_legitimo_1m` de la revisión.

**4. Validación fuera del proceso de la API (S-8, defensa en profundidad)** — D-3:

- Opción a) recomendada: `_check_parquet` corre en un subproceso con `run_isolated` (ya con `forkserver`, ~0,02 s), sin
  `setrlimit`. Si algo se salta los topes, el OOM del contenedor `web` mata al hijo (el proceso más grande del
  *cgroup*) y la API responde 422 `parquet_unreadable` en vez de caer.
- La tarea no es de util_bbdd, así que no va en `integrations/util_bbdd/`. Dos formas: mover la ejecución aislada
  (`run_isolated`, `TaskResult`) a un módulo neutro de `core/`, o llamar a `isolated` desde `domain/uploads` (no
  importa util_bbdd al cargarse). Se elige en IMPLEMENT con el test de arquitectura (ADR-006): solo
  `integrations/util_bbdd/` puede importar util_bbdd, y la tarea de Parquet no lo hace.
- El hijo necesita `pyarrow` precargado para que no cueste: comprobar si `ISOLATED_PRELOAD` ya lo trae (util_bbdd
  importa pandas/pyarrow) o añadir `app.domain.uploads.files`.
- Si se elige b) (no hacerlo ahora), S-8 queda como riesgo aceptado y documentado en ADR-010.

**5. Forkserver (F-1, F-2, F-3)** — `isolated.py`, `core/processes.py`:

- F-1: `_start(..., send: object, ...)`: la conexión solo se pasa a `args`, no se usa dentro. Sin `sys.platform` ni
  `# type: ignore`.
- F-2: reintentar solo con `ConnectionError` y `EOFError` (el fallo medido es `ConnectionResetError`); otro `OSError`
  sale sin aviso engañoso.
- F-3: una frase en el docstring de `core/processes.py`: quien quiera `forkserver` en la API con otra precarga tiene que
  saber que se queda con la de `isolated` (y, si se hace D-3 a, añadir lo que necesite a `ISOLATED_PRELOAD`).

### Cambios

| Fichero | Cambio | Hallazgo |
|---|---|---|
| `backend/app/domain/uploads/parquet_pages.py` | Campos 1–3 `i32` y únicos; función `pads_chunks(created_by) -> bool` (regla de Arrow) | S-5, S-7 |
| `backend/app/domain/uploads/files.py` | `_check_parquet`: filas por grupo, `max(rows, num_rows)` para `bulk_max_rows`, estimación de ancho fijo antes de leer, rechazo por `created_by`; docstrings | S-6, S-7, S-11 |
| `backend/app/domain/uploads/service.py` (o donde se llame a `check_content` para Parquet) | Si D-3 a): validación del Parquet con `run_isolated` | S-8 |
| `backend/app/integrations/util_bbdd/isolated.py` | `send: object`; reintento solo con `ConnectionError`/`EOFError`; precarga si D-3 a) | F-1, F-2, S-8 |
| `backend/app/core/processes.py` | Docstring | F-3 |
| `backend/tests/unit/test_parquet_pages.py` | Casos: campo 2 y campo 3 duplicados con otro tipo; campo 2 como `i64` solo; `created_by` antiguo, sin versión y con mayúsculas; fichero de 1 000 columnas `int64` (generado en la prueba) rechazado **sin** llamar a `_parquet_decoded_bytes`; pie con `num_rows` menor que la suma de los grupos → `too_many_rows` | S-5, S-6, S-7, S-9, S-11 |
| `backend/tests/fixtures/uploads/` | Fixtures pequeños de A (campo duplicado) y C (relleno), < 2 KB cada uno, generados con el script de la revisión | S-9 |
| `backend/tests/unit/test_isolated_start_method.py` | Si D-3 a): prueba de que un hijo que muere al validar da 422 y la API sigue | S-8 |
| `CHANGELOG.md` | `[Unreleased]` § Security: corregir el texto de S-1 (no estaba cerrado) y añadir S-5/S-6/S-7/S-11 | S-10 |
| `docs/adr/ADR-010-carga-bulk.md` | Enmienda: tipos estrictos, relleno, tope previo por ancho fijo, filas por grupo; S-8 (subproceso o riesgo aceptado) | — |

**No se toca** ninguno de los ficheros con cambios sin commit de `2026-12-22-ajustes-web` (lista en `git status`).
`CHANGELOG.md` es el único compartido posible: se edita solo la sección § Security y se revisa el `git diff` antes del
commit.

### Comprobaciones

- Comandos de desarrollo del backend (ruff format, ruff, mypy **en Windows y en Linux**, `pytest`,
  `export_openapi.py --check` sin cambios) y `zensical build --strict`.
- Pruebas de concepto de la auditoría (A, B, C) y de S-11, más H-1 a H-6 de la revisión, en `backend-dev` con
  `--memory=1g`: A con una página de 600 MB y B con 4 000 columnas rechazados **antes** de leer, con un pico pequeño y
  sin proceso muerto. Log en `build/logs/correcciones_auditoria_poc.txt`.
- Ficheros legítimos: los 16 de `test_parquet_pages.py`, `_legitimo_1m` (validación ≤ +0,2 s) y uno de otro escritor
  (DuckDB o Polars si están disponibles; si no, PENDIENTE DE VERIFICAR, como en el plan anterior).
- Si D-3 a): latencia de la subida de un Parquet pequeño (≤ +0,1 s) y el caso «hijo muerto → 422, API viva».

### Riesgos de regresión

- **Rechazar Parquet legítimos**: por la estimación de ancho fijo (ficheros anchos y largos cerca del tope) o por
  `created_by` antiguo. Mitigación: mensajes existentes, medidos con `_legitimo_1m`; el tope es administrable.
- **Estimación que se queda corta**: Arrow añade búferes de desplazamientos o copias; el pico real es ~1,3–3× lo
  estimado (medido en la revisión). El tope del contenedor (2 GB) y D-3 a) cubren el margen.
- **D-3 a)**: el resultado de `run_isolated` tiene que ser serializable (hoy `check_content` lanza
  `UploadContentError` con un `Msg`, que `PublicError` ya transporta).

## AUDIT_PLAN

### Decisiones para el usuario

| # | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-1 | Lector Thrift (S-5) | a) campos 1–3 `i32` y únicos, si no ilegible; b) imitar Thrift C++ (ignorar el campo de otro tipo y quedarse con el último `i32`) | **a)**: más estricto que Arrow y más simple; ningún escritor legítimo repite ni cambia de tipo esos campos. b) depende de seguir al detalle el código generado |
| D-2 | Relleno PARQUET-816 (S-7) | a) rechazar los `created_by` que lo activan; b) recorrer también el relleno | **a)**: b) obliga a leer bytes que pueden ser del fragmento siguiente y abre otra vía de desajuste; los ficheros afectados son de parquet-mr ≤ 1.2.8 (2013) |
| D-3 | Proceso de la API (S-8) | a) validar el Parquet en un subproceso `run_isolated` (`forkserver`, sin `setrlimit`); b) no por ahora, riesgo aceptado en ADR-010 | **a)**: esta auditoría encontró tres vías en un *parser* propio; si aparece una cuarta, debe morir un hijo y no la API. Cuesta ~0,02 s por subida. Si prefieres un cambio más pequeño ahora, b) y se revisa en la siguiente ola |
| D-4 | Pie con `num_rows` distinto de la suma de los grupos (S-11) | a) usar el mayor para el tope de filas; b) rechazar como ilegible si no coinciden | **a)**: corrige el salto sin rechazar escritores con pies raros pero legibles. b) es más estricto; elígelo si prefieres no aceptar ficheros incoherentes |
| D-5 | Columnas de ancho no fijo que no son texto (tras rechazar las anidadas) | a) rechazar con `parquet_unreadable`; b) no estimarlas y dejar que las mida `_parquet_decoded_bytes` | **a)**: hoy no se conoce ninguna; si aparece, se añade su ancho con una prueba |
| D-6 | Commits | a) dos: `security(backend): …` (Parquet, S-5 a S-11) y `fix(backend): …` (F-1 a F-3); b) uno | **a)**: tipos distintos; el de seguridad se puede revisar y revertir solo |
| D-7 | Versión | a) `develop`, `[Unreleased]` § Security; b) parche 3.5.1 | **a)**, como D-6 de la remediación anterior: la instancia es local. **b)** si hay editores que no son de confianza |

### Cumplimiento

| Regla | Estado |
|---|---|
| Sin cambio de contrato HTTP: códigos y mensajes existentes | ✅ |
| La web no modifica util_bbdd; `files.py` y `parquet_pages.py` no importan util_bbdd (ADR-006) | ✅ (D-3 a: se verifica con el test de arquitectura) |
| Sin `setrlimit` (S-4) | ✅ |
| Secretos: la validación no maneja credenciales | ✅ |
| Tipado estricto, sin `# type: ignore`; mypy también en Windows | ✅ |
| Pruebas deterministas, sin medir memoria en la suite (se comprueba que no se lee) | ✅ |
| No se tocan los ficheros de la sesión `2026-12-22-ajustes-web` | ✅ |
| Logs en `build/logs/` | ✅ |

### Veredicto

**GO_CONDICIONAL**: listo para IMPLEMENT al aprobar D-1 a D-7. Condición: la lectura de `ApplicationVersion` de
Arrow 26 confirma la regla de S-7 (si no, se ajusta D-2 antes de seguir).
