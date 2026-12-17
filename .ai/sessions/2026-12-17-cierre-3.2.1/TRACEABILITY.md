# TRACEABILITY

## Session metadata

- id: 2026-12-17-cierre-3.2.1
- fecha: 2026-12-17
- rama: develop
- skill: config_review + documentation + new_feature + version_closure
- fase: PLAN + AUDIT_PLAN + IMPLEMENT + AUDIT_CODE + VERSION (en cada flujo)

## Prompt issued

Ver [00_REQUEST.md](00_REQUEST.md).

## Context supplied

- `CLAUDE.md`, `.github/SHARED_INSTRUCTIONS.md`, `.github/AGENTS.md`, `.github/prompts/*.prompt.md`,
  `.github/agents/*.agent.md`, `.claude/settings.json`
- `docs/` completo, `docs/help/{es,en}/`, `docs/guides/publicar_version.md`
- util_bbdd 8.1.0 (repo origen, solo lectura): `get_connection_spec`, `_odbc_driver.py`, `config.py`

## AI output summary

- Config review (H1–H11, GO): hooks con `$CLAUDE_PROJECT_DIR`, tabla `applyTo` completa, `AGENTS.md` como fuente de
  verdad, formatos de salida de agentes «orientativos»; nuevo `/docs` con prompt `documentation` → PR #69.
- Versión 3.2.0 de `backend/pyproject.toml` y `backend/uv.lock` (se habían quedado en 3.1.2) → PR #70.
- Inventario de documentación (D1–D11, GO_CONDICIONAL): guías, operación, ASVS, arquitectura, ROADMAP, plan de GAPS,
  enmiendas de ADR-003/006/008/009/010/017 y ayuda es/en; `zensical build --strict` sin avisos → PR #71.
- F1: `PROJECT_TAB_HELP` y `detailTabs.ts` (F1 abre la ayuda de cada pestaña del proyecto); F2: textos de permisos
  con los nombres de ADR-014; F3: `catalog._RESOLVED_AT_CONNECT` publica `odbc_driver` sin valor por defecto (G83
  abierto) → PR #72, con la rama de #71 fusionada para resolver `[Unreleased]` y anotar G83 en ROADMAP y plan.
- CI de los cuatro PR 6/6; fusionados en orden y ramas borradas; CI de `develop` 6/6.
- Release 3.2.1 según `publicar_version.md`: 8 ficheros de versión, tests de versión/health 7 passed, CI de `develop`
  y `main` 6/6, `main` por fast-forward, tag anotado y release de GitHub `v3.2.1` (commit `a89db81`).

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| Slash command `/docs` | `.claude/commands/docs.md`, `.github/prompts/documentation.prompt.md` | fusionado |
| Ayuda por pestaña | `frontend/src/help/helpMap.ts`, `frontend/src/features/projects/detailTabs.ts` | fusionado |
| Rodeo G83 | `backend/app/integrations/util_bbdd/catalog.py`, `docs/plan/UTIL_BBDD_GAPS.md` | fusionado |
| Release | tag `v3.2.1`, release de GitHub | publicado |

## Directrices para Futuras IAs

- **[release]**: los `sed` de `publicar_version.md` no avisan si `OLD` no coincide; ejecuta siempre el bloque de
  comprobación con `grep` (en la 3.2.0 `pyproject.toml` y `uv.lock` se quedaron en 3.1.2).
- **[ci]**: `gh run list --commit` exige el SHA completo; con el abreviado no devuelve nada.
- **[ci]**: varias fusiones seguidas en `develop` cancelan las ejecuciones anteriores; vale la de la última.
- **[frontend]**: un módulo con constantes no puede vivir en un `.tsx` de componente (react-refresh) ni llamarse como
  otro fichero salvo mayúsculas (Windows): por eso `detailTabs.ts` y no `projectTabs.ts` junto a `ProjectTabs.tsx`.
- **[util_bbdd]**: `get_connection_spec("sqlserver")` publica `odbc_driver` con el valor de respaldo «ODBC Driver 17»,
  pero al conectar se usa el más reciente instalado; la web lo anula en `_RESOLVED_AT_CONNECT` (G83).
- **[permisos]**: las conexiones compartidas las modifica quien tenga `connections.share`, no solo el administrador
  (ADR-014); los textos de UI y ayuda deben usar las etiquetas de los permisos del rol.
- **[tests]**: vitest completo en local da timeouts con carga; el CI (job `frontend`) es la referencia.

## Veredicto final

Veredicto: CLOSED
Pendientes al cierre:

- Desplegar `v3.2.1` en el servidor (paso 8 de `publicar_version.md`); sin migraciones nuevas.
- G83 abierto en util_bbdd (`default=None` para los parámetros que se resuelven al conectar).
