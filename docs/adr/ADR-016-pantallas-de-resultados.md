# ADR-016 — Pantallas de resultados de las ejecuciones

- **Estado**: Aceptado
- **Fecha**: 2026-11-30
- **Sesión**: `.ai/sessions/2026-11-29-ejecuciones-resultados` (entrega E1, 2.4.0)

## Contexto

Cada operación (documentación, grafos, comparación, migración, volcado, carga) pintaba sus resultados a su manera:
tarjetas y títulos propios, una copia de `Stat` y de los botones de descarga en cada visor, código a veces resaltado
y a veces en un `Code block` sin colores, y un navegador de artefactos que repetía lo que ya estaba en la pantalla (Word
y Excel de la documentación, el script de la migración, el informe del volcado, miles de imágenes de grafos).

Los esquemas reales son grandes: 3 300 imágenes de grafos, planes con 1 258 avisos y 6 010 sentencias, volcados de
600 tablas, comparaciones de 629 tablas. Lo que funcionaba con 10 tablas deja una página de scroll inmenso.

## Decisión

Un esqueleto común para el detalle de una ejecución y unas piezas compartidas en
`frontend/src/features/runs/results/`:

```text
Cabecera (acciones) → Estado → Metadatos → ▸ Configuración → ▾ Resultado principal → ▸ otras secciones → Artefactos
```

1. **`ResultSection`**: cada resultado es una sección plegable (título como botón con `aria-expanded` y
   `aria-controls`; resumen y acciones siempre visibles). Plegada **no monta** su contenido (iframes y listas no se
   cargan hasta abrirla). Con más de una sección, las secundarias empiezan plegadas; en la documentación, todas
   (un enlace `?md=` abre la del Markdown).
2. **Listas grandes** (2.6.0): ninguna vista pinta más de 100 elementos de golpe: `DataTable` en modo cliente (25 por
   página, búsqueda y orden) o `MasterDetail` (lista de 20 por página con búsqueda y detalle); los contadores del
   resumen filtran (`Stat` con `onClick`, `aria-pressed`); «Con incidencias» por defecto por encima de 50 elementos;
   un aviso nombra como mucho 10 objetos («… y N más»). Ver la enmienda «Listados».
3. **Artefactos promovidos** (`results/promotedArtifacts.ts`, único punto): lo que se ve o se descarga en una sección
   sale del navegador de artefactos, que dice cuántos hay y en qué sección. Hoy: sitio HTML y Markdown de la
   documentación; Word y Excel de la documentación y la comparación; imágenes de los grafos; script
   `migracion_<motor>.sql` del plan; `volcado.xlsx` del volcado; desde la 3.17.0, los libros de `outputs/excel/` del
   plan, del modo seco, de la aplicación, de «borrar lo creado» y de la vista previa del volcado.
4. **Descargas** (`results/DownloadBar.tsx`): el fichero principal de cada operación es el botón **primario** de la
   cabecera de su sección (script del plan, informe del volcado; Word/Excel de la documentación cuando hay uno solo);
   ZIP por tipo con `GET /runs/{id}/archive?format=` (formatos de la documentación y `graphs`). El libro Excel de un
   resultado se ofrece con `results/ExcelBook.tsx` (3.17.0); si no se pudo escribir, la sección lo dice y el resultado
   no cambia.
5. **Código** (`results/CodeView.tsx`): todo fichero o fragmento de código se muestra con `CodeView`/`HighlightedCode`:
   resaltado SQL o JSON con `highlight.js` (JSON cubre JSON Lines, `run.json` y `run.log`, que es JSON), «Copiar» en
   texto plano y sin resaltar por encima de `MAX_HIGHLIGHT_CHARS`. El JSON se sangra; JSON Lines se explica.
6. **Estados y badges** nunca se recortan: celdas `white-space: nowrap` y `NO_CLIP_BADGE` (`results/badges.ts`): la
   etiqueta del Badge de Mantine lleva `overflow: hidden` y, en una tabla, su ancho mínimo es 0 (la celda `nowrap`
   sola no basta; caso real «INFORMACI…» en el resumen del plan).
7. **Pares clave-valor** en rejilla de varias columnas (`autoGrid`); una tarjeta de parámetros sin diseño propio y con
   más de 4 campos ocupa todo el ancho en tres columnas.
8. **Imágenes grandes** (2.6.0): `ImageViewer` (ajustar al ancho, zoom de 25 % a 400 %, 100 %, abrir en pestaña); SVG
   como `<img>`, nunca incrustado.
9. **Informes CSV** (2.6.0, `results/csv.ts` y `CsvButtons`): generados en el navegador, UTF-8 con BOM, separador según el idioma y celdas que
   empiezan por `=`, `+`, `-`, `@`, tabulador o retorno neutralizadas (CSV injection).
10. **Ayuda** (2.7.0): el contenido vive en `docs/help/{es,en}/*.md` (fuente única: la SPA lo empaqueta y el sitio lo
    publica), con anclas explícitas `<a id="…"></a>` iguales en los dos idiomas. `frontend/src/help/helpMap.ts` asigna
    página y ancla a cada ruta (`ROUTE_HELP`), operación (`OPERATION_HELP`, «Cómo leer el resultado») y tarjeta de
    «Lanzar ejecución» (su `id`). Una ruta del menú, una operación o una tarjeta nuevas sin su página y ancla en los
    dos idiomas hacen fallar `help/helpMap.test.ts`. Las secciones de resultados reciben su tema con
    `ResultSection help`; una pantalla puede fijar el suyo con `useScreenHelp`.

Backend: la vista previa como texto se amplía a los `.json` y `.jsonl` de `bulk/`, `dump/`, `plan/`, `diff/` y
`audit/` (`JSON_PREVIEW_KINDS`), con el mismo permiso que su descarga y el límite de 2 MB.

## Enmienda: listados (2026-12-23)

La regla 2 vale para toda la aplicación, no solo para las ejecuciones, y se completa: **ninguna lista esconde
elementos**. Todo elemento se alcanza buscando o pasando páginas; un «y N más» solo se admite si la lista entera está en
la misma pantalla.

| Qué se lista | Pieza |
|---|---|
| Nombres para elegir uno | `components/NameList.tsx`: letras y páginas; la búsqueda la pone la pantalla |
| Nombres con su detalle al lado | `MasterDetail`, con `letters` si son nombres de tabla |
| Filas con varias columnas | `DataTable`, con `CsvButtons` si sirve como informe |
| Una lista dentro de un aviso | Entera hasta 10 (`SHORT_LIST`); con más, `DataTable` |
| Una lista de un informe, con CSV | `results/ReportTable.tsx`: entera hasta 10; con más, `DataTable` y CSV, con las mismas columnas |
| Nombres en una línea | `results/ExpandableNames.tsx`: los primeros y un botón que abre la lista entera |

- **Letras** (`components/letters.ts`): con más de 40 nombres y sin búsqueda. La regla es la de `index_letter` de
  util_bbdd: `a`-`z` sin tildes, `0-9` y `otros`, con sus mismos casos de prueba. Antes, el visor Markdown separaba `Á`
  de `A` y cada dígito.
- **La letra no basta**: con prefijos comunes (`MVG_*`) casi todo cae en una, así que cada letra se reparte en páginas.
- **Resultado de una consulta** (`features/explorer/ResultTable.tsx`): `DataTable` con CSV y sin letras, porque son datos.
  La clave de cada columna es su posición: puede haber dos con el mismo nombre. Los textos llegan de la API cortados a
  2 000 caracteres (`MAX_CELL_CHARS`), también en el CSV, y la pantalla lo dice.
- **Tabla dentro de un aviso**: el cuerpo de `Alert` lleva `minWidth: 0` en el tema (`app/theme.ts`); sin él, la tabla
  lo ensancha y en móvil se cortan el texto y las páginas.
- **Sin virtualización ni dependencias nuevas.** Medido en Chromium con la compilación de producción (mediana):

| Pantalla | Pintado antes | Pintado después | Tecla en la búsqueda antes | Después |
|---|---|---|---|---|
| Explorador, 600 tablas | 84 ms | 31 ms | 19 ms | 15 ms |
| Explorador, 3 000 tablas | 281 ms | 32 ms | 48 ms | 16 ms |
| Consulta, 10 000 filas × 8 columnas | 1 328 ms | 39 ms | No había | 15 ms |

- **Orden por texto**: un solo `Intl.Collator` en `components/tableState.ts`. Con 10 000 filas, ordenar por una columna de
  texto pasa de 437 a 39 ms, y cada tecla de la búsqueda con ese orden puesto, de 416 a 36 ms. `localeCompare` con
  opciones da el mismo orden, pero mucho más despacio.
- **Informe de migración** (3.15.0): conflictos, objetos rechazados, vistas, claves que faltan o sin crear y claves largas
  usan `ReportTable`. Los fallos y lo borrado ya eran `DataTable`; ahora también tienen CSV, con la sentencia entera.

## Consecuencias

- Las reglas 1, 3, 5 y la ausencia de copias de `Stat`/`DownloadButtons` las comprueba
  `features/runs/results/resultRule.test.ts`; el resto, los tests de cada visor. Desde la enmienda, también falla si un
  visor recorta una lista (`slice(0, …)`) sin estar en sus excepciones, y los `bigLists.test.tsx` prueban cada pantalla
  con 0, 1, 40, 41 y 600 elementos.
- Plegar la documentación obliga a un clic más para ver el sitio o el Markdown; a cambio la página carga sin iframes y
  las descargas siguen en la cabecera.
- `carga.jsonl`, `volcado.jsonl` y `migracion.jsonl` (auditoría de util_bbdd) pueden llevar valores de clave en los
  mensajes de error; la vista previa no amplía quién los ve (ya se descargaban con el mismo permiso).
- Fuera de alcance: `RunDetail` sigue trayendo todos los artefactos (deuda: resumen por tipo y listado paginado).
