# PLAN: cinco pendientes de util_bbdd_web y util_bbdd

## Session metadata

- id: 2026-12-24-plan-resto-pendientes
- fecha: 2026-12-24
- rama: `claude/plan-resto-pendientes-888725` (en `72a49fd`, igual que `origin/develop`, 3.18.0)
- librería consultada: `util_bbdd` en `34b156a1` (`develop`, 10.0.1), solo lectura
- fase: PLAN (el AUDIT_PLAN está en `02_AUDIT_PLAN.md`)
- estado: aprobado el 2026-12-24 con D1 a D6 e implementado; resultado y cambios sobre el plan en `TRACEABILITY.md`

Las rutas de los puntos 1 y 2 son de la web. Las de los puntos 3, 4 y 5, de la librería.

## Resumen

| # | Punto | Lo comprobado | Propuesta | Va en | Tamaño |
|---|---|---|---|---|---|
| 1 | Prueba inestable | Causa encontrada y reproducida: es un fallo del código en Windows, no de la prueba | Arreglar `safe_path` | web 3.18.1 | Pequeño |
| 2 | «Primeras filas» | Confirmado: a 375 px se pierden columnas y no hay forma de verlas | Contenedor con desplazamiento | web 3.18.1 | Pequeño |
| 3 | `_create_flat_sheet` | Confirmado: sin llamadas. Alimentaba una lista que tampoco lee nadie | Borrar las dos cosas | librería 10.0.2 | Pequeño |
| 4 | Etiquetas | Las cuatro están en `develop`. La `v0.18.1` local y la de GitHub son commits distintos | No publicar; alinear la local | sin versión | Mínimo |
| 5 | Ejemplo de Oracle | El ejemplo ya admite el modo thick por la URL; falta probarlo y decirlo | Probar y documentar; no cambiar el `.py` | librería 10.0.2 | Pequeño |

## 1. Prueba inestable: `test_previous_documentation_is_checked_on_launch` (web)

**Qué pasa hoy**

- La prueba está en `backend/tests/api/test_documentation_markdown.py:448`. Lanza dos documentaciones seguidas en un
  proyecto recién creado, y el worker las ejecuta a la vez (`worker_concurrency` = 2, `backend/app/core/config.py:95`).
- El registro del fallo se conserva en la carpeta principal: `build/logs/w11_0_pytest.txt` (2026-11-06, commit
  `9f7e57e`). Fallo: el primer job murió con `UnsafePathError` en `run_dir` → `safe_path`, y la ejecución quedó como
  `worker_crash`.
- Es el único fallo de esta prueba que he encontrado en los registros. Si la otra sesión vio uno distinto y más
  reciente: `PENDIENTE DE VERIFICAR`.

**Causa** (reproducida)

`safe_path` resuelve la ruta y comprueba que quede dentro del workspace (`backend/app/workspace/layout.py:113-115`).
En Windows, `Path.resolve()` usa `ntpath.realpath`, que con una ruta que aún no existe hace dos consultas:

1. La primera falla con un código, por ejemplo «no existe la carpeta padre».
2. Al final repite la consulta. Solo quita el prefijo `\\?\` si el código de error es el mismo.

Si entre las dos otro job crea `users/1/projects/1/runs`, el código cambia y la ruta queda como `\\?\C:\…`. Entonces
`is_relative_to` da `False` y una ruta correcta se rechaza. El código de `realpath` se ha leído en Python 3.15.3.

| Comprobación (2026-12-24, Windows, Python 3.15.3) | Resultado |
|---|---|
| Crear la carpeta justo entre las dos consultas (forzado) | `UnsafePathError`, igual que en el registro |
| Dos procesos reales, 45 s | 1515 fallos en 3265 carpetas nuevas |
| Lo mismo quitando el prefijo, 30 s | 3354 fallos sin el arreglo y 0 con él, en 4239 carpetas |
| La prueba original, 6 veces seguidas | 6 correctas: la ventana es muy corta |

**Alcance real**: afecta a cualquier uso de la web en Windows sin Docker, no solo a la prueba. La imagen publicada es
Linux y no usa `ntpath`, así que no le afecta.

**Cambio propuesto**: en `safe_path`, quitar el prefijo de ruta extendida (`\\?\` y `\\?\UNC\`) de `base` y de
`candidate` antes de compararlas y de devolver el resultado. Las validaciones de la ruta relativa no cambian.

**Ficheros**: `backend/app/workspace/layout.py`, `backend/tests/unit/test_runs_units.py`, `CHANGELOG.md`.

**Pruebas**

- Unitaria, solo en Windows: sustituye `ntpath._getfinalpathname` para crear la carpeta padre tras el primer fallo. Es
  determinista. Debe fallar sin el arreglo.
- Unitaria de la función que quita el prefijo: letra de unidad, UNC y ruta sin prefijo. Corre también en el CI (Linux).
- `test_safe_path_rejects_escapes` (`backend/tests/unit/test_runs_units.py:54`) sigue pasando sin cambios.
- La prueba inestable no se toca: ni reintentos ni esperas.

**Riesgo**: bajo, pero es una función de seguridad; necesita revisión específica. **Versión**: web 3.18.1 (PATCH).

## 2. Tabla «Primeras filas» en móvil (web)

**Qué pasa hoy**

- La tabla está en `frontend/src/features/runs/bulk/BulkPreviewViewer.tsx:372`, sin contenedor con desplazamiento.
- Va dentro de un `Card` (`frontend/src/features/runs/results/ResultSection.tsx:46`), y `Card` recorta lo que sobra
  (`overflow: hidden`). La muestra lleva todas las columnas y hasta 20 filas
  (`backend/app/integrations/util_bbdd/bulk.py:64`).

Medido con el Mantine del proyecto (9.9.1) en Chromium, en una página de prueba con el mismo `Card`:

| Caso, 8 columnas | 375 px | 320 px | 1280 px |
|---|---|---|---|
| Como hoy | 634 px recortados, sin desplazamiento | 689 px recortados | Correcto |
| Con `Table.ScrollContainer` | 0 recortados; se desplaza | 0 recortados; se desplaza | Correcto |

No se ha medido en la aplicación en marcha.

**Causa**: el PR 78 (`4fd744a`) no cubre este caso. Allí se parte el texto largo (`overflowWrap: 'anywhere'`) en los
avisos, la ruta y las columnas ignoradas. En una tabla de datos, partir cada celda la haría ilegible.

**Cambio propuesto**: envolver la tabla en `Table.ScrollContainer`, como ya hacen `DataTable.tsx:159` y
`ReportTable.tsx:37`, con dos detalles:

- `minWidth={0}`: la tabla ocupa lo que necesita. Con el `640` de otras tablas, un fichero de 2 columnas tendría
  desplazamiento sin necesidad (331 px medidos a 375).
- El área que se desplaza, con `tabIndex={0}`, `role="region"` y nombre accesible.

**WCAG 2.2 AA**

- 1.4.10 (reajuste): las tablas de datos admiten desplazamiento en dos dimensiones; la página no debe tenerlo.
- 2.1.1 (teclado): Chromium ya da foco a un área que se desplaza; en otros navegadores, `PENDIENTE DE VERIFICAR`. Con
  `tabIndex={0}` no depende del navegador.
- 4.1.2 (nombre y función): el área enfocable necesita nombre; se reutiliza `bulk.preview.sample`.

**Ficheros**: `BulkPreviewViewer.tsx`, `bulkRun.test.tsx`, `frontend/e2e/bulk.spec.ts`, `CHANGELOG.md`.

**Pruebas**

- Vitest: la tabla está dentro de una región con nombre y enfocable. jsdom no maqueta: no puede medir el recorte.
- Playwright, en la vista previa de `bulk.spec.ts:105` y con un fichero de columnas suficientes: a 375 y 320 px, el
  `Card` no recorta y la última columna se alcanza con el teclado. Mismo patrón que `frontend/e2e/bigLists.ts:70`.

**Riesgo**: bajo. **Versión**: web 3.18.1, junto al punto 1.

**Otras tablas**: `BulkTab`, `UploadCard`, `BulkResultView`, `DumpPreviewViewer`, `DumpResultView`, `ApplyPanel` y
`PlanViewer` (migración) y `DiffViewer` tampoco tienen contenedor. No las he medido: `PENDIENTE DE VERIFICAR`.

## 3. `_create_flat_sheet` (librería)

**Qué pasa hoy**

- La función está en `src/util_bbdd/doc/infrastructure/renderers/excel_generator.py:856-875`. Su nombre aparece una
  sola vez en el repositorio: la definición. Se ha buscado en `src`, `tests`, `docs`, `scripts`, plantillas y
  configuración, y no hay `getattr` que construya nombres `_create…` en `doc/`.
- Perdió su llamada en `6fc10ca6` (2026-10-03), cuando la hoja enriquecida pasó a todos los motores.

**Más código muerto junto a ella**

- `data_flat`: se crea en la línea 126, pasa por cinco métodos y se rellena en la 806 con una fila por columna de cada
  tabla. Solo la leía `_create_flat_sheet`. Hoy ocupa memoria sin uso.
- `comentario`, en `_add_columns_section`, solo sirve para rellenar `data_flat`.
- `build_diagram_reading_aids` (`renderers/shared/diagram_legend.py:54`): en `src` no la llama nadie, pero tiene prueba
  (`tests/unit/i18n/test_doc_office_locale.py:133`). Es un caso aparte.

**No es código muerto**: la cabecera `FLAT` (la usa la hoja enriquecida) ni `build_flat_base_data`.

**Cambio propuesto**: borrar `_create_flat_sheet`, `data_flat` y el parámetro `comentario` que queda sin uso. Dejar
`build_diagram_reading_aids`.

**Ficheros**: `excel_generator.py`, `tests/unit/test_export_safety.py:131` (llama a `_process_table` con `data_flat`
por posición) y `CHANGELOG.md`.

**Pruebas**: las de `doc/`, `ruff` y `mypy`; y comparar hoja a hoja un Excel generado antes y después con SQLite.

**Riesgo**: bajo; son métodos privados. **Versión**: librería 10.0.2 (PATCH). Quitar `data_flat` reduce algo la
memoria: **no está medido** y, por tu norma, se consulta (decisión D3).

## 4. Etiquetas antiguas (librería)

| Etiqueta | Commit | Versión en `pyproject.toml` | ¿En `develop`? | ¿En el CHANGELOG? | GitHub |
|---|---|---|---|---|---|
| `v0.35.3` | `81ff2210` | 0.35.3 | Sí | Sí, línea 3818 | No está |
| `v1.2.0` | `65b2071f` | 1.2.0 | Sí | Sí, línea 2910 | No está |
| `v2.0.0` | `4e946e4c` | **1.2.0** | Sí | Sí, línea 2897 | No está |
| `v2.1.0` | `eacd2eb1` | 2.1.0 | Sí | Sí, línea 2879 | No está |
| `v0.18.1` local | `38c94ada` | 0.18.0 | **No** | Sí, línea 5282 | — |
| `v0.18.1` GitHub | `3468c104` | 0.18.0 | Sí | Sí | Publicada, sin release |

- `v0.18.1`: las dos son etiquetas ligeras, así que `3468c104` **es** el commit, no un objeto de etiqueta. Los dos
  commits tienen el mismo padre, título y hora de autor. Solo cambia `CHANGELOG.md`: la local tiene 65 líneas más. Es
  el mismo commit rehecho unos 4 minutos después. Ninguna rama contiene el local.
- `v2.0.0`: instalar desde ella daría un paquete que dice ser 1.2.0. El código sí es el de la 2.0.0: las dos
  excepciones ya no están.
- `.ai/CURRENT_STATE.md:30` dice que `v0.18.1` está sobre `61dd5f2`. No coincide con ninguna de las dos.

**Qué se lanza al subir una etiqueta `v*`**: GitHub usa los workflows del commit etiquetado. Los cuatro commits ya
tienen `docs-release.yml` (crea o actualiza una release con el ZIP) y `tests.yml` (se lanza con cualquier `push`).

- La acción que crea la release no fija `make_latest`, y el valor por defecto de GitHub es `true`. Una release de la
  2.1.0 podría quedar como «Latest» en lugar de la 10.0.1.
- GitHub no genera eventos si se suben más de tres etiquetas a la vez. Las cuatro en un solo `push` no lanzarían nada;
  de una en una, sí.

| Opción | Ventaja | Riesgo |
|---|---|---|
| **A. Dejar las cuatro en local** (recomendada) | Nada cambia fuera | Quien clone no las ve; los commits sí están |
| B. Subir las cuatro en un solo `push` | Historial completo, sin releases | Publica una `v2.0.0` que dice ser 1.2.0; si se suben por separado, crea releases |
| C. Borrar las cuatro en local | Local igual que GitHub | Se pierde la referencia; no aporta nada |

Para `v0.18.1`: **no mover la publicada**. Se puede alinear la local con GitHub, y así `git fetch --tags` deja de
chocar. El commit `38c94ada` quedaría sin referencia; su contenido propio es solo texto del CHANGELOG.

**Ficheros**: ninguno obligatorio. Opcional: corregir `.ai/CURRENT_STATE.md:30` y cerrar la fila 1 de `.ai/HANDOFF.md`.
**Pruebas**: comparar `git ls-remote --tags origin` con las locales. **Versión**: ninguna.

## 5. Ejemplo `migrate_oracle_mariadb.py` en Oracle 11 (librería)

**Qué pasa hoy**

- El ejemplo pasa a la conexión todos los parámetros de la URL (`docs/examples/migrate_oracle_mariadb.py:29`). Sin más,
  conecta en modo thin, que no admite Oracle 11 (`docs/guides/drivers.md:45`).
- **Ya admite el modo thick sin tocar el código**. Comprobado sin servidor: con esta URL, la configuración de la
  librería activa el modo thick.

  ```text
  oracle+oracledb://lector:clave@servidor:1521/?service_name=XE&oracle_client_mode=thick&oracle_client_path=C:/oracle/instantclient_19_32
  ```

- El cliente 19.32 de `C:\oracle` carga bien con `oracledb` 26.2.0. No se ha conectado a ningún servidor.
- La página del ejemplo no menciona ni Oracle 11 ni estos parámetros.

**Por qué sigue sin probar**: `test_migrate_oracle_mariadb` (`tests/integration/test_docs_examples_engines.py:321`)
ejecuta el ejemplo en otro proceso. El lanzador de Oracle 11 (`run_thick.py`, sesión `2026-12-20-p09-oracle-tuplas`)
solo activa el modo thick en el proceso de pytest. Además, `run.sh` no define `UTIL_BBDD_TEST_ORACLE_ADMIN_URL`, así
que la prueba se salta.

**Cómo probarlo**, sin cambiar ni el ejemplo ni la prueba:

1. Arrancar el contenedor `util_bbdd_bench_oracle11`, que ya existe y está parado.
2. Usar la imagen `util_bbdd_oracle11_thick:local`, que ya existe, con dos variables:
   - `UTIL_BBDD_TEST_ORACLE_ADMIN_URL`: SYSTEM en `XE`, sin parámetros de cliente. La usa pytest, ya en modo thick.
   - `UTIL_BBDD_TEST_ORACLE_URL`: la misma, con `oracle_client_mode=thick` y
     `oracle_client_path=/opt/oracle/instantclient_19_33`. La recibe el ejemplo.
3. Lanzar solo `test_migrate_oracle_mariadb`, que crea su usuario y lo borra al final. Guardar la salida en
   `build/logs/` y volver a parar el contenedor.

La clave se lee del contenedor al ejecutar, como en `run.sh`; no se escribe en ningún fichero.

**Cambio propuesto**: solo documentación. En `docs/examples/migrate_oracle_mariadb.md` §4, un apartado «Oracle 11» con
la URL, el requisito de Instant Client y un enlace a `docs/guides/drivers.md`. En el `.py`, como mucho una línea en el
docstring. Otra lógica en el ejemplo repetiría lo que ya hace la URL.

**Ficheros**: `docs/examples/migrate_oracle_mariadb.md`, `CHANGELOG.md`, `.ai/HANDOFF.md:49`.
**Pruebas**: la ejecución anterior y `zensical build --strict`.
**Riesgo**: bajo. Si la prueba falla en Oracle 11, el fallo sería de la librería y se abriría aparte.
**Versión**: librería 10.0.2, con el punto 3.
