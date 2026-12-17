# REQUEST

## Session metadata

- id: 2026-12-17-cierre-3.2.1
- fecha: 2026-12-17
- rama: develop (ramas de trabajo `chore/config-review`, `fix/version-3.2.0`, `docs/inventario-3.2.0`,
  `fix/permisos-ayuda-odbc`, ya fusionadas y borradas)
- skill: config_review + documentation + new_feature + version_closure
- fase solicitada: revisión de la configuración IA, inventario de documentación, correcciones pendientes y release

## Solicitud original saneada

`/config-review` (auditoría y después completa), crear el slash command `/docs`, `/docs revisa y actualiza`
(inventario completo: guías, ayuda de la aplicación, operación y técnica/ADR), corregir aparte la versión de
`pyproject.toml` y `uv.lock`, «sigue con lo pendiente» (F1–F3), abrir y fusionar los PR, publicar la 3.2.1 y cerrarla
con `/version-closure`.

## Objetivo operativo de esta sesión

- Configuración IA coherente (Claude/Copilot) y slash command `/docs`.
- Documentación y ayuda es/en al día con la 3.2.0 (util_bbdd 8.1.0, ADR-014).
- Corregir la ayuda por pestaña del proyecto, los textos de permisos y el driver ODBC por defecto (G83).
- Publicar util_bbdd_web 3.2.1.

## Restricciones explícitas

- No modificar util_bbdd; huecos a `docs/plan/UTIL_BBDD_GAPS.md`.
- Sin commits ni push salvo petición; sin `git add -A`.

## Resultado esperado

- PR #69–#72 fusionados en `develop`; tag y release `v3.2.1`; esta carpeta con su `TRACEABILITY.md`.
