# TRACEABILITY

## Session metadata
- id: 2026-12-17-tech-debt-3.2.2
- fecha: 2026-12-17
- rama: develop
- skill: tech_debt + version_closure
- fase: PLAN + AUDIT_PLAN + IMPLEMENT + AUDIT_CODE + VERSION

## Prompt issued
`/tech-debt` con Área «Todo el repo», Scope «Análisis + IMPLEMENT», Compatibilidad «Se autoriza romper», Síntomas
«Ninguno concreto». Después: «implementa B1 a B7 menores», «haz el commit», «Hacer las tres cosas pendientes, PLAN y
AUDIT_PLAN», «implementa en ese orden con un commit por ítem», «P3 redactar texto para implementar», «Ya se ha
realizado G83 en util_bbdd […] v9.0.1 […] PLAN y AUDIT_PLAN», «implementa U1, haz push y revisa el CI» y
`/version-closure` (v3.2.2, release completa, Docker levantado).

## Context supplied
- `CLAUDE.md`, `.github/SHARED_INSTRUCTIONS.md`, `.github/prompts/tech_debt.prompt.md`,
  `.github/prompts/version_closure.prompt.md`, `.github/instructions/sync.instructions.md`
- `docs/guides/publicar_version.md`, `docs/plan/UTIL_BBDD_GAPS.md`, `docs/plan/ROADMAP.md`
- Repo de util_bbdd en solo lectura (`C:\Desarrollo\python\libs\util_bbdd`, tags v9.0.0 y v9.0.1)
- Memoria del agente: vitest desde PowerShell, build Docker local con `--no-build` en el 8081

## AI output summary
- Inventario (AUDIT_CODE): capa anticorrupción y routers finos verificados; deuda B1 (complejidad), B2 (umbral C901),
  B3 (8 `type: ignore`), B4 (sin suelo de cobertura), B5 (npm menores), B6 (BulkTab), B7 (G83 externo).
  Veredicto `DEUDA_MENOR`.
- `10ea0a4` refactor: `update_user`/`transfer_user` divididas; C901 12 → 10 (SHARED al día); `type: ignore` → `cast`
  y `files.parse_kind`; `fail_under = 90` (backend 91 %) y umbrales vitest 90/81/88/91 con `npm run test:coverage`
  en el CI; `BulkTab` → `UploadCard` + `BulkOptions` + `bulkOptionsState.ts` (reducer de exclusiones). B6 en
  `ProjectTabs`: hipótesis refutada (4 pestañas con 2–3 estados), sin cambio.
- Pendientes: jest-dom 8 ya estaba en el repo (error de diagnóstico por `node_modules` local); `1ebbf25` Mantine 9.9.1
  con `env="test"` en las pruebas (causa en jsdom verificada con diff 9.9.0↔9.9.1 y en Chrome con una página
  temporal, ya retirada); `8d16c1e` TypeScript 6.0.3, revertido en `3cb9d73` porque rompió `npm ci` en el CI
  (peer `typescript@^5.x` de openapi-typescript 7.13.0); `a97d89b` estado de G83 y petición redactada (fuera del repo).
- `3703550` util_bbdd 9.0.1: `uv.lock` con uv 0.13.13 (solo cambia `util-bbdd`; hash = `.sha256` de la release);
  retirado `_RESOLVED_AT_CONNECT`; G83 resuelto en GAPS y ROADMAP; tests de versión actualizados.
- CI 50144996677 en rojo (`npm ci`, TS 6) → revert → CI 50146797859 en verde en los 6 jobs. `testTimeout` sin cambio:
  vitest con cobertura en el CI, 355/355 en 65 s.
- Release 3.2.2: versión en los 7 sitios de `sync.instructions.md`, comprobada con `grep`.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| Inventario de deuda (PLAN → AUDIT_CODE) | conversación | emitido |
| IMPLEMENT deuda | `backend/app/…`, `frontend/src/features/bulk/…`, `frontend/vite.config.ts`, `.github/workflows/ci.yml` | completado |
| Petición G83 a util_bbdd | fuera del repo (resuelta en util_bbdd 9.0.1) | entregada |
| util_bbdd 9.0.1 | `backend/pyproject.toml`, `backend/uv.lock`, `backend/app/integrations/util_bbdd/catalog.py` | completado |
| Versión 3.2.2 | `CHANGELOG.md`, `pyproject.toml`, `__init__.py`, `package*.json`, `uv.lock`, `openapi.json`, `.env.example` | completado |

## Directrices para Futuras IAs
- **[dependencias]**: valida una subida npm con `npm ci`, no con `npm install`: TypeScript 6.0.3 pasó en local y rompió
  el CI por el peer `typescript@^5.x` de openapi-typescript 7.13.0 (la última a 2026-12-17). TS 6/7 esperan a
  openapi-typescript; TS 7 además a typescript-eslint (`<6.1.0`).
- **[dependencias]**: «Current» de `npm outdated` es el `node_modules` local; haz `npm ci` antes de diagnosticar. El
  corte de `--before` es el `exclude-newer` de `backend/pyproject.toml`.
- **[frontend]**: las pruebas montan Mantine con `env="test"` (`Providers` y `src/test/render.tsx`). Sin él, desde
  Mantine 9.9.1 el desplegable de un combobox queda con `visibility: hidden` en jsdom y las opciones no tienen nombre
  accesible.
- **[ci]**: el CI mide cobertura: backend `fail_under = 90` (`[tool.coverage.report]`), frontend `thresholds` en
  `vite.config.ts`. Se suben con la medida, nunca se bajan.
- **[backend]**: ruff C901 máximo 10; una función que lo supere se divide en fases (ver `users.py`, `transfer.py`).
- **[util_bbdd]**: con 9.0.1 no queda ningún hueco abierto en GAPS; la web solo usa `SyncDatabaseManager` con
  `use_pool=False`, así que los cambios de pools de util_bbdd 9.x no le afectan.
- **[release]**: `uv lock` con la uv de la imagen (`uvx --from uv==0.13.13 uv lock`) si la local es otra.
- **[tests]**: `tests/api/test_health.py` y `tests/api/test_runs.py` fijan la versión de util_bbdd: actualízalos al
  subirla.

## Veredicto final
Veredicto: CLOSED
Pendientes al cierre:
- Mermaid 13 (desde el 2026-12-30; verificar también el informe de comparación en la imagen, que copia
  `mermaid.min.js`).
- TypeScript 6/7 cuando openapi-typescript (y typescript-eslint para la 7) los admitan.
