# AUDIT_CODE — Entrega E4 (ayuda interactiva accesible)

- Fecha: 2026-11-30 · rama `feat/ejecuciones-resultados-e4` (sin commit)
- Alcance: `docs/help/{es,en}/` (30 páginas), `frontend/src/help/`, `ResultSection`/`LaunchCard`/`RunDetailPage`,
  `HomePage`, `UserMenu`, router, `vite.config.ts`, `docker/Dockerfile`, `.dockerignore`, `zensical.toml`, i18n.
  Sin cambios de backend.

## Hallazgos corregidos

En la revisión visual (antes de esta auditoría):

| # | Severidad | Hallazgo | Corrección |
|---|---|---|---|
| V1 | Alta | Desde «Lanzar ejecución», el panel de ayuda se abría **detrás** del modal (los dos con `zIndex` 200) | `zIndex={400}` en el `Drawer`; verificado en el navegador: panel encima y con el foco |
| V2 | Media | El título y las secciones a las que se salta quedaban bajo la cabecera fija del panel | `scroll-margin-top` en el contenido y sus anclas |
| V3 | Baja | Fragmentos del buscador con espacios sueltos y «Glosario › Glosario» | Marcas de Markdown quitadas (no sustituidas por espacios); sin sección propia, solo el título |

En esta auditoría:

| # | Severidad | Hallazgo | Corrección |
|---|---|---|---|
| A1 | Media | DOMPurify (protección anti-«clobbering») **quita `id="target"`** al sanear: el «?» de las tarjetas *Destino* (comparación, migración, volcado) abría la página sin saltar a su sección. `helpMap.test.ts` no lo veía porque comprueba el Markdown, no el HTML saneado | Las anclas se prefijan con `help-` antes de sanear (`HELP_ID_PREFIX`), lo que además evita repetir un `id` de la aplicación; test que salta a `#target` y comprueba todas las anclas de la página |
| A2 | Baja | El texto del inicio («Las secciones se habilitan fase a fase según el ROADMAP») era de la fase 0 y es lo primero que lee una persona nueva | Dice qué hace la aplicación y remite a «Primeros pasos» y a la ayuda (es/en) |

## Revisión sin hallazgos bloqueantes

- **Seguridad**: el contenido es propio y aun así se sanea con `sanitizeMarkdownHtml` (DOMPurify, sin scripts,
  iframes ni formularios); los enlaces externos se abren con `noopener noreferrer`; sin endpoints nuevos ni datos del
  usuario en la ayuda. «Primeros pasos» solo pide recuentos (`limit=1`) de lo que el usuario ya puede ver.
- **Accesibilidad**: `Drawer` de Mantine (foco atrapado, Esc, retorno del foco); contenido en línea (no iframe), con
  encabezados reales; índice como `nav` con grupos y `aria-current`; resultados con recuento `aria-live`; asistente
  con `Radio.Group` etiquetado; botones de icono con nombre; F1 siempre y «?» solo fuera de campos de texto.
- **Mantenimiento**: una fuente única (`docs/help`) para la SPA y el sitio; `helpMap.test.ts` exige paridad es/en,
  ayuda para cada ruta del menú, operación y tarjeta, y enlaces internos válidos.
- **Rendimiento**: cada página se carga bajo demanda en su chunk (uno por idioma); el centro de ayuda carga las 15 del
  idioma (pocos KB) para el índice y el buscador.
- **Build**: verificado que la imagen copia `docs/help` (Dockerfile + excepción en `.dockerignore`).

## Observaciones no corregidas (aceptadas)

- O1: los enlaces internos de la ayuda (`pagina.md`) no se abren en otra pestaña con Ctrl+clic: navegan dentro del
  panel o del centro.
- O2: «Primeros pasos» no comprueba que la conexión se haya **probado** ni que esté asociada a un proyecto (no hay un
  dato barato para ello): marca «conexión creada» y «proyecto creado».
- O3: las páginas inglesas están en el sitio de documentación bajo «English», sin traducir la navegación del sitio.

## Pruebas

- Frontend: format, lint, tipos, 321/321 tests y build; tras A1, `help/` y `launch/` 22/22.
- Docs: `zensical build --strict`.
- E2E contra la imagen `e4`: 22 + 2 omitidos (bench).
- Revisión visual (usuario nuevo y administrador; claro, oscuro, móvil): sin scroll horizontal ni errores.

## Veredicto: **APROBADO**
