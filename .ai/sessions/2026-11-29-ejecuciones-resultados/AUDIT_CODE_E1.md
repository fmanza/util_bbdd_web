# AUDIT_CODE — Entrega E1 (base común de resultados)

- Fecha: 2026-11-30 · rama `develop` (sin commit)
- Alcance: diff de E1 (`backend/app/api/v1/runs.py`, `frontend/src/features/runs/**`, i18n, docs, E2E)

## Hallazgos corregidos en esta auditoría

| # | Severidad | Hallazgo | Corrección |
|---|---|---|---|
| A1 | Media | Con las tarjetas de la documentación plegadas, los **avisos por formato** (p. ej. plantilla Word no aplicada) dejaban de verse sin desplegar; antes estaban siempre a la vista | Distintivo amarillo «N avisos» en la cabecera de la tarjeta (`runs.outputs.warningsBadge`), visible plegada; test en `documentation.test.tsx` |
| A2 | Baja | `HighlightedCode` guardaba el HTML resaltado solo por `code`: con el mismo texto y otro lenguaje podía mostrar un instante el resaltado anterior | El estado incluye `language` (`results/CodeView.tsx`) |
| A3 | Nit | Clave i18n huérfana `runs.outputs.documentation` tras reescribir `RunOutputs` | Eliminada en es/en |

## Revisión visual (imagen `util_bbdd_web:e1`, instancia aislada `ubw-e2e` en 8082)

Capturas en claro, oscuro y móvil (390 px) del detalle de documentación, grafo, comparación, plan, volcado y carga,
con ejecuciones reales de la E2E. Sin scroll horizontal de página ni errores de consola (salvo el 401 esperado de
`/auth/me` antes del login). Corregido tras la revisión:

| # | Hallazgo | Corrección |
|---|---|---|
| V1 | «Informes de la comparación» empezaba abierta (regla 1: es secundaria) | Plegada; sus descargas pasan a la cabecera. Con script SQL se abre, para que su aviso (no ejecutado, incluye DROP) se lea antes de descargarlo |
| V2 | La flecha de *Configuración* apuntaba abajo estando plegada (al revés que `ResultSection`) | Misma convención: a la derecha plegada, abajo abierta |
| V3 | `CodeView` reservaba 420 px fijos: hueco en blanco con ficheros cortos (muy visible en móvil) | Alto máximo (`ScrollArea.Autosize`); el nombre accesible pasa a un contenedor `role="region"` (Autosize no lo propaga) |

Verificado visualmente: JSON y JSON Lines resaltados en ambos temas; script SQL e informe del volcado como botón
primario; mensajes de artefactos promovidos; tarjeta Markdown plegada con su ZIP; parámetros de `bulk_preview` en tres
columnas a todo el ancho.

Pendiente fuera de E1 (anterior): en *Configuración* de `bulk_preview`/`bulk_apply` las etiquetas son los nombres
técnicos (`target_connection`, `on_error`…): faltan las claves `runs.params.bulk_*`.

## Revisión sin hallazgos bloqueantes

- **Autorización**: `archive?format=graphs` y la vista previa de JSON usan el mismo `service.get_access` y
  `get_artifact` que antes (404 sin pertenencia); no hay endpoints nuevos.
- **Seguridad**: los JSON se sirven como `text/plain` con `nosniff` (`PlainTextResponse` + `_SAFE_HEADERS`) y se pintan
  como texto o como salida escapada de `highlight.js`; límite de 2 MB (413). Las imágenes de la galería se abren en
  pestaña nueva desde la URL de vista previa, con su CSP `sandbox` (un SVG con scripts no los ejecuta). Los `.jsonl`
  de auditoría pueden traer valores de clave en mensajes de error (verificado en `JsonLinesAuditSink`); la vista previa
  no amplía quién los ve (riesgo aceptado y documentado en ADR-016).
- **Tipado**: sin `any`; `mypy --strict` y `tsc -b` limpios; `ArchiveFormat` coincide con el `Literal` del backend.
- **Accesibilidad**: `ResultSection` con encabezado real, botón con `aria-expanded`/`aria-controls`, región con
  `aria-labelledby`; icono decorativo `aria-hidden`; resumen y acciones fuera del encabezado.
- **Rendimiento**: `splitArtifacts` es lineal (3 300 artefactos sin coste apreciable); plegada, una sección no monta
  iframes ni listas.
- **Regla del proyecto**: `resultRule.test.ts` (sin `Stat`/`DownloadButtons` propios ni `Code block` fuera de
  `CodeView`; excepción justificada: la URL del modal de enlace externo del visor Markdown).

## Observaciones no corregidas (aceptadas o para E3)

- O1: los botones de los informes de la comparación ya no llevan el tipo delante («Word · …»); la extensión del
  fichero lo indica.
- O2: plegar una sección desmonta su contenido: al volver a abrir el Markdown se pierde la página elegida (salvo con
  `?md=`). Aceptado (evita cargar iframes); revisar en E3 si molesta.
- O3: la galería de grafos sigue limitada a 12 imágenes; el resto, en el ZIP. El visor con búsqueda es E3.
- O4: el `style` `overflow: visible` del badge de *Severidad* es redundante con la celda `nowrap`; inocuo.

## Pruebas

- Frontend: format:check, lint, typecheck, 299/299 tests con `--maxWorkers=3` y build antes de la auditoría;
  tras A1–A3, `features/runs` e i18n 158/158, lint y tipos OK.
- Backend: ruff format, ruff check, mypy y `export_openapi.py --check` OK (`build/logs/e1_backend.txt`).
- Docs: `zensical build --strict` OK.
- Tras V1–V3: frontend format:check, lint, typecheck, 299/299 tests y build OK.
- Backend: pytest 913 passed, 2 skipped, 99 deselected (`-m "not integration"`, como el CI). La primera ejecución dio
  errores en masa por lanzar `zensical build` (`--only-group docs`) en paralelo, que resincroniza `.venv`; la segunda,
  un test de integración MariaDB porque el entorno define `UTIL_BBDD_BENCH_PASSWORD` sin MariaDB.
- E2E (Playwright contra la imagen `e1`, SQLite + bench PostgreSQL 17/MySQL 8.4): 24/24. La migración falló una vez
  por datos dejados en el bench al generar ejecuciones para la revisión visual; tras `e2e_migrate_fixture teardown` +
  `setup`, en verde.
- *Severidad*: sin avisos en el plan de la E2E; el `nowrap` lo cubre `migrate.test.tsx`.

## Veredicto: **APROBADO**

E1 lista para VERSION 2.4.0.
