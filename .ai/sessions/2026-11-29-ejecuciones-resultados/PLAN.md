# PLAN + AUDIT_PLAN — Resultados de ejecuciones: incidencias, pantallas grandes, normalización y ayuda

- Sesión: `2026-11-29-ejecuciones-resultados` · rama `develop` (limpia, tras la release 2.3.0)
- Skill: `new_feature` (varias) + incidencias + huecos de util_bbdd · fase: **PLAN + AUDIT_PLAN** (sin IMPLEMENT)
- Estado: **aprobado** el 2026-11-29 (D1–D9 según la recomendación; E6 añadida). **Cerrado** el 2026-11-30: E1–E4
  publicadas (v2.4.0–v2.7.0); E5 y E6 esperan a util_bbdd (G59–G61).

## 0. Petición (resumen)

1. **Incidencias**: `relationship_graph` falla por *Superó el tiempo máximo (3600 s)* (propuestas); en
   `migrate_plan` MariaDB → Oracle, `DATETIME` pasa a `DATE` y se quiere elegir `DATE` o `TIMESTAMP`, revisando el
   resto de combinaciones.
2. **Mejoras visuales por operación** (documentación, `bulk_preview`, `bulk_apply`, `migrate_plan`, `dump_preview`,
   `dump_apply`, `compare`, `relationship_graph`).
3. **Transversal**: resaltado de log, JSON y SQL en todas las ejecuciones; normalizar las partes comunes.
4. **Ayuda interactiva accesible** para personas que no conocen el proyecto (propuestas y enfoque).
5. Las reglas visuales y de aplicación que se decidan pasan a ser **reglas del proyecto**.

Tamaños reales que hay que soportar: 3 300+ imágenes de grafo; plan de migración con 1 258 avisos, 569 tablas y
6 010 sentencias; volcados de 600 tablas; comparaciones de 236/629 tablas, 65 vistas y 6 rutinas.

## 1. Contexto verificado (lectura del código, 2026-11-29)

| Hecho | Dónde |
|---|---|
| El timeout es único para todas las operaciones: `job_timeout_seconds=3600` (1 s – 7 días), comprobado por el worker desde el arranque del subproceso, sin mirar el progreso | `backend/app/core/config.py:81`, `backend/app/jobs/worker.py:196-199` |
| `generate_all_tables_graphs_ext` recorre las tablas **en serie** (`for idx, table_name in enumerate(...)`); `render_workers` (web: `GRAPH_WORKERS=2`) solo lo usa `prefetch` | util_bbdd `analysis/base.py:835`, `analysis/graphviz_ext.py:707-760`; web `integrations/util_bbdd/documentation.py:52` |
| util_bbdd **no** tiene filtro de tablas en los grafos (sí en documentación G52, plan G56 y volcado G57) | `graphviz_ext.py:1148` |
| `generate_graphs` conoce el reparto tabla → ficheros (`results[tabla]["files"]`) pero solo devuelve la lista plana | `integrations/util_bbdd/documentation.py:628-631` |
| `MigrationPlanner.__init__` no admite sustituir tipos; los mapeos son tablas privadas `migrate/_compat/type_map_*.py` con `proposals` (alternativas) en algunos tipos | util_bbdd `migrate/planner.py:100-113` |
| MariaDB `DATETIME` → Oracle `DATE` es `INFO` («fracciones de segundo… no preservadas»), sin `proposals` | util_bbdd `type_map_mariadb_to_oracle.py:131-136` |
| Vista previa solo para tipos `html`, `graphs` (iframe sandbox) y `markdown`, `sql`, `log`, `manifest` (texto); `bulk/`, `dump/` (`preview.json`, `result.json`, `carga.jsonl`) no la tienen | `backend/app/api/v1/runs.py:62-99` |
| `carga.jsonl` es el registro de auditoría de la carga (JSON Lines: un objeto JSON por línea; la «l» es de *lines*) | `integrations/util_bbdd/bulk.py:52` |
| El navegador de artefactos ya oculta el sitio HTML y las páginas Markdown con un mensaje («N ficheros… en la tarjeta») | `frontend/src/features/runs/ArtifactBrowser.tsx:154-185` |
| ZIP por tipo: `GET /runs/{id}/archive?format=` (hoy formatos de la documentación) | `backend/app/api/v1/runs.py:67, 635-673` |
| `highlight.js` 11.12.0 ya es dependencia (solo SQL, carga diferida, sin resaltar por encima de 200 000 caracteres) | `frontend/src/features/runs/sqlHighlight.ts` |
| Listas grandes hoy: avisos en `Table` sin paginar; tablas en `Accordion`; 200 sentencias; volcado en `Table` completa; diff con «Mostrar más» de 100 en 100; galería de 12 grafos | `migrate/PlanViewer.tsx`, `dump/*.tsx`, `compare/DiffViewer.tsx`, `RunOutputs.tsx` |
| `Stat`, `DownloadButtons` y `fileName` están duplicados en 4–5 visores | `PlanViewer`, `DumpPreviewViewer`, `BulkPreviewViewer`, `RunOutputs`, `DocumentationOutputs` |
| Directriz previa: `Group wrap="nowrap"` recorta badges (`preventGrowOverflow`) → causa probable de la *Severidad* cortada | `TRACEABILITY` de `2026-11-27-ui-menu-formularios` |

**PENDIENTE DE VERIFICAR** (antes de IMPLEMENT de cada entrega): (P1, verificado en E2: sí, `finalize_run` registra lo
que haya en la carpeta) si al matar un job por timeout se registran los artefactos ya escritos (`finalize_run`); (P2) si el origen MySQL usa los mapeos de MariaDB; (P3) si el IR conserva la
precisión fraccionaria (`DATETIME(6)`) para emitir `TIMESTAMP(6)`; (P4) qué contiene cada línea de `carga.jsonl`
(sin valores de filas, regla 5 / G34); (P5) si `DataTable` admite paginación y búsqueda en cliente para reutilizarlo;
(P6) qué tarjeta muestra «Parámetros de configuración» en una columna en `bulk_preview` (captura de pantalla).

---

## 2. Incidencia 1 — `relationship_graph` supera 3600 s

Causa: 3 300+ imágenes generadas **en serie** por util_bbdd (un `dot` por tabla/página) con un límite único de 1 h.

| # | Propuesta | Dónde | Coste | Efecto |
|---|---|---|---|---|
| T-A | **Timeout por operación**: `OperationSpec.timeout_seconds` (por defecto el global) y `UBW_JOB_TIMEOUT_OVERRIDES` (`relationship_graph=21600,documentation=21600`) | web | Bajo | Desbloquea ya el caso |
| T-B | **Timeout por inactividad**: además del máximo absoluto, fallar si no hay progreso en `UBW_JOB_IDLE_TIMEOUT_SECONDS` (p. ej. 900 s); `relationship_graph` avisa tabla a tabla | web (worker lee la marca del último progreso) | Medio | Un job largo pero vivo no se mata; uno colgado cae pronto |
| T-C | **Resultado parcial**: al superar el tiempo, conservar y registrar las imágenes ya generadas, estado `failed` con mensaje «N de M tablas» y descarga/ZIP disponibles | web (P1) | Bajo-medio | No se pierde 1 h de trabajo |
| T-D | **Estimación previa** en «Lanzar ejecución»: «N tablas con relaciones ≈ M imágenes» y aviso si supera un umbral, sugiriendo una tabla o el filtro | web + metadatos (ya hay lectura de schema) | Medio | Expectativas claras |
| T-E | **Filtro de tablas** «Incluir/Excluir» con «Probar patrones», como documentación/plan/volcado | util_bbdd **G60** + web | Medio | Grafos de un módulo |
| T-F | **Generación en paralelo** de todas las tablas (usar `prefetch`/`render_workers`) y `UBW_GRAPH_WORKERS` configurable | util_bbdd **G61** + web | Medio (fuera) | Divide el tiempo por nº de procesos `dot` |

**Recomendación**: T-A + T-C + T-B en esta sesión (solo web); T-D en la entrega de pantallas; T-E y T-F como huecos
G60/G61 en `docs/plan/UTIL_BBDD_GAPS.md` (no se modifica util_bbdd, regla 1).

## 3. Incidencia 2 — Tipos de fecha y hora en `migrate_plan`

### 3.1 Revisión de combinaciones (mapeos actuales de util_bbdd 5.10.0)

| Origen → destino | Tipo origen | Destino actual | Alternativa razonable | ¿Ofrecer opción? |
|---|---|---|---|---|
| MariaDB/MySQL* → Oracle | `DATETIME` | `DATE` (INFO, pierde fracciones) | `TIMESTAMP` / `TIMESTAMP(n)` | **Sí** (caso reportado) |
| MariaDB/MySQL* → Oracle | `TIME` | `VARCHAR2(15)` | `INTERVAL DAY TO SECOND` (ya en `proposals`) | **Sí** |
| MariaDB/MySQL* → Oracle | `TIMESTAMP` | `TIMESTAMP` (WARNING TZ) | `TIMESTAMP WITH LOCAL TIME ZONE` | Opcional |
| SQL Server → Oracle | `DATETIME` | `DATE` (pierde milisegundos) | `TIMESTAMP(3)` | **Sí** |
| SQL Server → Oracle | `TIME` | `VARCHAR2(15)` | `INTERVAL DAY TO SECOND` | **Sí** |
| SQL Server → Oracle | `SMALLDATETIME` / `DATETIME2` | `DATE` / `TIMESTAMP` | — | No |
| Oracle → MariaDB/MySQL | `DATE` | `DATETIME` | `DATE` (si no guarda hora) | **Sí** (inversa) |
| Oracle → PostgreSQL | `DATE` | `TIMESTAMP` | `DATE` / `TIMESTAMP(0)` | **Sí** |
| Oracle → SQL Server | `DATE` | `DATETIME2` | `DATE` / `DATETIME2(0)` | **Sí** |
| MariaDB → PostgreSQL | `TIMESTAMP` | `TIMESTAMPTZ` | `TIMESTAMP` | Opcional |
| MariaDB → SQL Server | `TIMESTAMP` | `DATETIME2` | `DATETIMEOFFSET` | Opcional |
| SQL Server → MariaDB | `DATETIMEOFFSET` | `VARCHAR(35)` | `DATETIME(6)` (pierde zona) | Opcional |
| PostgreSQL → MariaDB/SQL Server/Oracle | `DATE`, `TIMESTAMP[TZ]`, `TIME` | equivalentes | — | No |

\* P2: confirmar que el origen MySQL usa la tabla de MariaDB.

### 3.2 Alternativas

| # | Enfoque | Valoración |
|---|---|---|
| M-A | **Hueco G59 en util_bbdd**: `MigrationPlanner(type_overrides={"DATETIME": "TIMESTAMP"})` validado contra las alternativas del mapeo, y una función pública `type_choices(source, target)` con tipo, destino por defecto, alternativas y motivo. La web pinta un grupo **«Tipos de datos»** en el formulario con un selector por tipo aplicable al par de motores, y el plan muestra en *Avisos* qué tipos tienen alternativa | **Recomendada**: genérica (todas las `proposals`, no solo fechas), validada y con el IR coherente (FK, hash del plan) |
| M-B | La web reescribe el DDL generado (`DATE` → `TIMESTAMP` por regex) | **Rechazada**: frágil, rompe la comprobación de FK (`fk_mismatches`), el hash del plan y la regla «no inventar» |
| M-C | Cambiar en util_bbdd el valor por defecto a `TIMESTAMP(n)` cuando `fsp > 0` | Parcial: arregla la pérdida de fracciones, no da elección (P3) |
| M-D | Selector **por columna** en el visor del plan y relanzar | Potente pero complejo; fase posterior sobre M-A (`type_overrides` por `tabla.columna`) |

**Recomendación**: M-A (G59) con M-C como mejora dentro del mismo hueco; M-D más adelante. La entrega web E5 queda
**bloqueada** hasta la release de util_bbdd que lo resuelva (como G52/G56/G57).

---

## 4. Normalización: modelo común de la pantalla de resultados

Hoy cada visor resuelve a su manera resumen, listas, descargas y código. Se propone un **esqueleto único** del detalle
de ejecución y una caja de componentes compartidos en `frontend/src/features/runs/results/` (nuevo).

```text
Cabecera (título, proyecto, acciones: cancelar, relanzar, ZIP, eliminar)
Estado (badge, progreso, error, avisos generales)
Metadatos (usuario, fecha, duración, tamaño)
▸ Configuración (plegada, ya existe)
▾ <Resultado principal de la operación>     ← ResultSection
    Resumen: StatTiles (contadores clicables que filtran)
    Barra de descargas: informe principal (primario) · ZIP · otros
    Avisos agrupados
    Explorador del contenido: FilterBar + lista paginada o maestro-detalle
▸ <Otras secciones>                          ← ResultSection (plegadas por defecto)
▸ Artefactos (solo lo no promovido + «N ficheros en la sección X»)
```

| Componente (nuevo) | Sustituye / unifica |
|---|---|
| `ResultSection` | `Card` + `Title` de cada visor y `FormatCard`; plegable (`aria-expanded`, `aria-controls`), contador en el título, acciones a la derecha; prop `defaultOpen` |
| `StatTiles` | los `Stat` duplicados; cada contador puede ser un botón que aplica el filtro correspondiente |
| `DownloadBar` | `DownloadButtons` duplicados; un botón **primario** (el fichero principal) y secundarios; ZIP por tipo |
| `FilterBar` | búsqueda + filtros por estado/severidad/categoría + «Solo con incidencias»; anuncia nº de resultados (`aria-live`) |
| `PagedList` / `PagedTable` | tablas largas: 50/100 por página, ordenación, paginación accesible; sobre `DataTable` si P5 lo permite |
| `MasterDetail` | patrón del visor Markdown: lista a la izquierda (búsqueda, índice por letra, badges) y detalle a la derecha; en móvil, lista → detalle |
| `CodeView` | `SqlCode`/`SqlBlock`/`Code block`: resaltado `sql`, `json`, `jsonl`, `log` (y texto), copiar, descargar, ajuste de línea, sin resaltar por encima de `MAX_HIGHLIGHT_CHARS` |
| `ImageViewer` | galería/visor de imágenes grandes: ajustar al ancho, zoom ±, 100 %, desplazar, abrir en pestaña nueva |
| `promotedArtifacts(run)` | regla de qué artefactos se muestran en su sección y salen del navegador de artefactos con mensaje |

**Paginación frente a virtualización**: se recomienda **paginación + búsqueda + agrupación** (sin dependencias
nuevas, accesible con teclado y lector de pantalla, imprimible). La virtualización (`@tanstack/react-virtual`) solo se
reserva para `CodeView` de scripts enormes si la medición lo exige.

---

## 5. Cambios por operación

### 5.1 Documentación
- Tarjetas de formato (Word, Excel, HTML, Markdown) como `ResultSection` **plegadas por defecto** (el título, el
  recuento, el ZIP y la descarga principal siguen visibles con la tarjeta plegada).
- **Artefactos**: Word y Excel salen del listado con el mensaje «N ficheros Word/Excel en su tarjeta», como el sitio
  HTML y las páginas Markdown.

### 5.2 `bulk_preview`
- «Parámetros de configuración» en **varias columnas** (rejilla `autoGrid`, P6).
- `preview.json` con vista previa (`CodeView` JSON).

### 5.3 `bulk_apply`
- `carga.jsonl` y `result.json` con vista previa. `.jsonl` = **JSON Lines** (un registro por línea): se mantiene el
  nombre (estándar) y la vista previa lo explica («JSON Lines: un registro por línea») y lo muestra como lista de
  registros resaltados, con «ver como texto».

### 5.4 `migrate_plan` (1 258 avisos, 569 tablas, 6 010 sentencias)
- *Severidad* sin recortar: columna `nowrap` y badge con `preventGrowOverflow={false}`/`flexShrink: 0`.
- **Descarga del script** (`migracion_<motor>.sql`) como **botón primario** en la cabecera de «Plan de migración»
  (sale de Artefactos con mensaje).
- Alternativas de pantalla:

| # | Diseño | Pros | Contras |
|---|---|---|---|
| P-A | Pestañas actuales + `FilterBar` + `PagedTable` (búsqueda, severidad, categoría, tabla) | Cambio pequeño | Sigue siendo una lista de 1 258 filas |
| P-B | **Resumen agrupado + maestro-detalle por tabla**: pestaña *Resumen* con avisos agrupados por categoría y mensaje («DATETIME → DATE: 340 columnas», clic = filtrar); pestaña *Tablas* con lista (búsqueda, badges de errores/avisos) y detalle de la tabla: columnas origen → destino, sus avisos y su DDL; *Script* = descarga + `CodeView` con búsqueda | Escala a miles; responde «¿qué le pasa a esta tabla?»; reutiliza el patrón del visor Markdown | Más trabajo |
| P-C | Solo resumen en pantalla y el detalle en un informe descargable (Excel/HTML) | Mínimo en la SPA | Pierde la exploración |

  **Recomendación: P-B** (con la tabla de avisos paginada de P-A dentro de *Resumen* › «Ver todos»).

### 5.5 `dump_preview` y `dump_apply` (600 tablas)
- Misma estructura: `StatTiles` (tablas, filas origen, con avisos, vacías, a truncar / correctas, con error, con
  rechazos) clicables; `FilterBar` con «Solo con incidencias» **activo por defecto** cuando hay más de 50 tablas;
  `PagedTable` ordenable por posición, filas o estado; avisos agrupados (hoy listan todas las tablas en una frase).
- **Informe descargable** de la vista previa y del resultado — alternativas:
  - R-A **CSV generado en el navegador** a partir de `preview.json`/`result.json` (lo filtrado o todo), UTF-8 con BOM,
    separador `;` en español y `,` en inglés, **neutralizando fórmulas** (CSV injection). Sin backend ni dependencias.
  - R-B Excel generado por el job como artefacto (`vista_previa.xlsx`) — dependencia directa de `openpyxl` y más
    código de backend.
  - **Recomendación: R-A** (R-B si se quiere el mismo aspecto que `volcado.xlsx`).
- `volcado.xlsx` — alternativas: V-A **botón primario «Informe del volcado (Excel)»** en la cabecera de «Resultado del
  volcado» y fuera de Artefactos con mensaje (**recomendada**); V-B en los dos sitios; V-C solo en Artefactos
  destacado arriba.

### 5.6 `compare` (236/629 tablas, 65 vistas, 6 rutinas)
- Alternativas: C-A mejorar lo actual (`FilterBar` + paginación en cada pestaña); **C-B maestro-detalle** por tipo de
  objeto (lista con badge añadido/eliminado/modificado y búsqueda; detalle con columnas, índices, FK y
  `DefinitionDiff`) con `StatTiles` por estado (**recomendada**).
- **Artefactos**: Word y Excel salen del listado con mensaje (se descargan en «Informes»).

### 5.7 `relationship_graph` (3 300+ imágenes)
- **Índice de grafos** — alternativas: G-A **endpoint paginado** `GET /runs/{id}/graphs?q=&offset=&limit=` →
  `{total, items: [{table, files: [{artifact_id, name, size_bytes}]}]}`, construido desde un `graphs/index.json` que
  escribe el job con el reparto tabla → ficheros (**recomendada**: búsqueda en servidor, sin traer 3 300 nombres);
  G-B solo `index.json` descargado y filtrado en el navegador.
- **Visor**: `MasterDetail` al estilo del visor Markdown (búsqueda, índice por letra, tabla → sus páginas) e
  `ImageViewer` (ajustar, zoom, abrir en pestaña). El SVG se muestra como `<img>` (no ejecuta scripts) desde la URL de
  vista previa; hoy la vista en Artefactos es a tamaño natural y no se ve entero.
- **ZIP de todos los grafos**: `archive?format=graphs` y botón en la cabecera.
- **Artefactos**: sin el listado de imágenes; mensaje «N imágenes en Grafos».
- Estimación previa y timeout: § 2.

### 5.8 Transversal
- **Resaltado** con `CodeView` en *todas* las vistas de código: SQL (ya), JSON (`preview.json`, `result.json`,
  `run.json`/manifest), JSON Lines, log (`run.log`: nivel, fecha, logger con una gramática propia ligera sobre
  `highlight.js`). Colores del tema claro/oscuro.
- Vista previa en el backend para `.json`/`.jsonl` de `bulk/`, `dump/`, `plan/`, `diff/` (por sufijo, con el límite
  de tamaño actual → 413).

---

## 6. Ayuda interactiva accesible — propuestas

Público: personas que no han trabajado en el proyecto (usuarios funcionales y administradores).

| # | Propuesta | Descripción | Recomendada |
|---|---|---|---|
| H1 | **Ayuda contextual** | Botón «?» en la cabecera de cada pantalla (y atajo `F1`/`?`) que abre un panel lateral (`Drawer`) con el apartado de esa pantalla; foco atrapado, `Esc` cierra, vuelve el foco al botón | Sí |
| H2 | **Centro de ayuda** `/help` | Índice, búsqueda en texto completo, glosario, preguntas frecuentes y «¿Qué operación necesito?» (asistente por preguntas → operación recomendada y enlace a *Lanzar ejecución*) | Sí |
| H3 | **«Cómo leer esta pantalla»** en cada resultado | Enlace en cada `ResultSection` a su explicación (qué es *Severidad*, *frontera*, *rechazos*, *ciclos*…) | Sí |
| H4 | **«Más información»** en los campos | Las ayudas cortas ya existen bajo cada campo; se añade un enlace al apartado detallado del parámetro | Sí |
| H5 | **Primeros pasos** en Inicio | Lista de comprobación: crear conexión → probarla → crear proyecto → lanzar una documentación; se oculta al completarla | Sí |
| H6 | Recorridos guiados (*tours*) con resaltado | Requiere librería (`driver.js`, `react-joyride`), frágiles ante cambios de la UI y con peor accesibilidad | No (más adelante) |
| H7 | Ayuda con IA | Fuera de alcance (datos sensibles, dependencia externa) | No |

**Enfoque del contenido** — alternativas:
- C-1 **Markdown bilingüe en `docs/help/{es,en}/`** (nuevo), una página por pantalla/operación con anclas por
  parámetro; el build de la SPA lo importa (`?raw`) y lo pinta con `marked` + `sanitizeMarkdownHtml` **en línea**
  (no en iframe, para lectores de pantalla y búsqueda); Zensical lo publica también en el sitio. Fuente única
  (**recomendada**).
- C-2 Textos en `i18n/*/features.json`: bilingüe y validado por `i18n.test.ts`, pero inmanejable para textos largos.
- C-3 Enlazar al sitio Zensical publicado: sin trabajo en la SPA, pero exige desplegar el sitio y sale de la app.

Mapa `ruta → página#ancla` en `frontend/src/help/helpMap.ts`; test que exige ayuda para cada ruta del menú y cada
operación del catálogo, y las mismas páginas y anclas en es/en. Las guías actuales de `docs/guides/` siguen como
referencia larga; la ayuda enlaza a ellas.

---

## 7. Reglas del proyecto (se incorporan al implementar)

Nuevo **ADR-016 «Pantallas de resultados de ejecución»** y sección en `.github/instructions/frontend.instructions.md`
(con test de regla donde sea posible, como `formRule.test.tsx`):

1. **Esqueleto único** del detalle (§ 4); cada resultado es una `ResultSection` plegable; con más de una sección,
   las secundarias empiezan plegadas.
2. **Listas grandes**: ninguna vista pinta más de 100 filas/elementos de golpe; búsqueda + filtros + paginación, o
   maestro-detalle; los contadores del resumen filtran; «Solo con incidencias» por defecto por encima de 50.
3. **Artefactos promovidos**: lo que se muestra o descarga en una sección sale del navegador de artefactos con el
   mensaje «N ficheros … en la sección X»; un único punto (`promotedArtifacts`).
4. **Descargas**: el fichero principal de cada operación es el botón primario de su sección; ZIP por tipo.
5. **Código**: siempre con `CodeView` (resaltado, copiar, límite de tamaño); nunca `Code block` suelto.
6. **Badges y estados** nunca se recortan (`nowrap` + `preventGrowOverflow={false}`).
7. **Pares clave-valor** en rejilla de varias columnas (`autoGrid`).
8. **Imágenes grandes** en `ImageViewer`; SVG como `<img>`, nunca HTML incrustado.
9. **Informes CSV** generados en cliente con BOM, separador por idioma y fórmulas neutralizadas.
10. **Ayuda**: cada ruta y operación nueva añade su página de ayuda en es/en (test).

Reglas de aplicación (ADR-016 o ADR-017 «Límites de los jobs»): timeout por operación + inactividad; resultados
parciales al superar el tiempo.

---

## 8. Entregas propuestas

| Entrega | Alcance | Contrato HTTP | Versión |
|---|---|---|---|
| **E1** Base común + incidencias rápidas | Componentes de § 4, `CodeView` (sql/json/jsonl/log), vista previa `.json/.jsonl`, artefactos promovidos (Word/Excel en documentación y comparación, `volcado.xlsx`, script SQL, grafos), *Severidad*, rejilla de configuración, tarjetas de documentación plegadas, reglas 1-8 | `ArtifactOut.previewable` (más casos), `archive?format=graphs` | 2.4.0 |
| **E2** Timeout de jobs | T-A, T-B, T-C; ADR de límites; G60/G61 en GAPS | `OperationOut.timeout_seconds` (opcional, para avisar en el formulario) | 2.4.0 o 2.4.1 |
| **E3** Pantallas grandes | `migrate_plan` P-B, `dump_preview`/`dump_apply` + informes R-A, `compare` C-B, grafos G-A + `ImageViewer` + estimación T-D; regla 9 | `GET /runs/{id}/graphs` | 2.5.0 |
| **E4** Ayuda | H1–H5 con contenido C-1; regla 10 | ninguno | 2.6.0 |
| **E5** Tipos en la migración | Formulario «Tipos de datos», alternativas en el plan | `MigratePlanParams.type_overrides` | tras util_bbdd con **G59** |
| **E6** Grafos: filtro y paralelo | G60: «Incluir/Excluir» con «Probar patrones» en `relationship_graph`; G61: grafos de todas las tablas en paralelo y `UBW_GRAPH_WORKERS` | `RelationshipGraphParams.table_include/table_exclude` | tras util_bbdd con **G60/G61** |

**Resultado** (2026-11-30): E1 → **2.4.0**; E2 → **2.5.0** (con configuración desde la web, pedida durante la
entrega); E3 → **2.6.0** (sin endpoint de grafos ni estimación previa: ver TRACEABILITY); E4 → **2.7.0**. Las
versiones de la tabla eran la propuesta inicial.

Cada entrega: su propio IMPLEMENT → AUDIT_CODE → VERSION; tests Vitest por componente/visor, tests de API
(previewable, archive graphs, endpoint de grafos, timeouts) y E2E del detalle de ejecución.

---

# AUDIT_PLAN

## Riesgos funcionales
- **Ocultar artefactos** puede desorientar a quien los buscaba ahí: mitigado con el mensaje y el enlace a la sección.
- **Tarjetas plegadas por defecto** en la documentación esconden el visor Markdown/HTML: el título conserva descarga
  y ZIP; si molesta, se recuerda el estado por usuario en `localStorage` (`ubw.runs.sections`).
- **«Solo con incidencias» por defecto** puede parecer que faltan tablas: el contador dice «12 de 600» y el filtro
  se ve activo.
- **Timeout más largo** ocupa un hueco de `UBW_WORKER_CONCURRENCY` durante horas: máximo absoluto por operación
  acotado (≤ 24 h) y timeout por inactividad.
- E5 depende de una release de util_bbdd: si no llega, el caso del usuario no se resuelve; se documenta el hueco G59
  con el caso real y, mientras, la nota en *Avisos* («DATETIME → DATE: pierde fracciones; alternativa TIMESTAMP»).

## Riesgos técnicos
- **`RunDetail` con 3 300+ artefactos**: el progreso llega por SSE con instantáneas **sin** artefactos
  (`useLiveRun`, `useRuns.ts:109-145`); el detalle completo se pide al abrir la página y una vez al terminar (los
  artefactos se registran en `finalize_run`, `jobs/runner.py:175`). Coste: una respuesta de ~1 MB por apertura (y la
  documentación Markdown también trae miles), no en cada sondeo. G-A evita pintarlos; el payload sigue. Propuesta
  derivada (fuera de alcance, deuda D-nueva): `RunDetail` con resumen por tipo y
  `GET /runs/{id}/artifacts?kind=&q=&offset=`.
- Agrupar avisos por «mensaje normalizado» depende del texto de util_bbdd: agrupar por `category` + tipo origen →
  destino cuando exista, y por mensaje literal en el resto.
- `index.json` de grafos solo existe en ejecuciones nuevas: las antiguas caen a deducir la tabla del nombre de fichero
  (o a una lista plana paginada).
- Gramática de log propia en `highlight.js`: mantenerla mínima (fecha, nivel, `extra`) y con test.
- Complejidad (C901 ≤ 12): los visores grandes se dividen en subcomponentes; sin `any`.

## Seguridad
- **SVG como `<img>`**: el navegador no ejecuta scripts ni carga recursos externos en ese contexto; la URL de vista
  previa conserva la CSP `sandbox` del backend. «Abrir en pestaña nueva» usa la misma URL (CSP aplicada).
- **CSV injection**: anteponer `'` a celdas que empiezan por `=`, `+`, `-`, `@`, tabulador o retorno (OWASP).
- **Vista previa de `.json/.jsonl`**: mismos permisos que la descarga (miembro del proyecto) y límite de tamaño;
  verificar P4 (sin valores de filas ni secretos, regla 5).
- **Ayuda en Markdown**: contenido propio, pero se sanea igual (`sanitizeMarkdownHtml`) y sin HTML crudo.
- Endpoint de grafos: autorización como `GET /runs/{id}` (404 sin pertenencia, test IDOR); `q` acotado (≤ 100) y
  `limit` ≤ 200.
- Timeout por operación: solo configurable por entorno (no por el usuario en el formulario).

## Accesibilidad (WCAG 2.2 AA)
- `ResultSection`: botón con `aria-expanded`/`aria-controls`, encabezado real; paginación con `nav` y
  `aria-current`; filtros con `aria-live="polite"` para el nº de resultados; `ImageViewer` con botones etiquetados y
  teclado (+/−/0); `Drawer` de ayuda con foco atrapado y retorno; contraste del resaltado en ambos temas.

## Simplificaciones propuestas
- Paginación en lugar de virtualización (sin dependencias).
- CSV en cliente en lugar de Excel en servidor.
- Un solo `MasterDetail` para plan, comparación y grafos (y el visor Markdown como referencia, sin reescribirlo).
- Ayuda sin *tours* ni librerías nuevas.

## Fuera de alcance
- Modificar util_bbdd (G59, G60, G61 se registran en `UTIL_BBDD_GAPS.md`).
- Paginación de artefactos en `RunDetail` (deuda nueva).
- Selector de tipos por columna (M-D).

## Veredicto: **GO_CONDICIONAL**

Condiciones:
1. El usuario aprueba (o cambia) las decisiones D1–D9 de § 9.
2. P1–P6 se verifican al empezar la entrega que los usa.
3. E5 queda bloqueada hasta util_bbdd con G59, y E6 hasta util_bbdd con G60/G61.

## 9. Decisiones para el usuario

| # | Decisión | Recomendación |
|---|---|---|
| D1 | Timeout del grafo | T-A + T-C + T-B (web); G60 filtro y G61 paralelo en util_bbdd |
| D2 | Tipos de fecha | M-A (hueco G59 con `type_overrides` y `type_choices`), M-C dentro; M-D después |
| D3 | Pantallas grandes del plan | P-B (resumen agrupado + maestro-detalle) |
| D4 | Volcado (vista previa y resultado) | Tabla paginada + filtros + «Solo con incidencias»; informe R-A (CSV en cliente) |
| D5 | `volcado.xlsx` | V-A (botón primario en «Resultado del volcado», fuera de Artefactos) |
| D6 | Comparación | C-B (maestro-detalle) |
| D7 | Índice de grafos | G-A (endpoint paginado + `index.json`) e `ImageViewer` |
| D8 | Ayuda | H1–H5 con contenido C-1 (`docs/help/{es,en}`) |
| D9 | Entregas y orden | E1 → E2 → E3 → E4; E5 y E6 tras util_bbdd |

**Aprobadas** D1–D9 (2026-11-29).
