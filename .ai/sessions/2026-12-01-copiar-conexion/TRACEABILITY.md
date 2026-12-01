# TRACEABILITY

## Session metadata
- id: 2026-12-01-copiar-conexion
- fecha: 2026-12-01
- rama: `feat/copiar-conexion` (PR #44), `docs/oracle-thick-ia` (PR #45), `release/v2.10.0`
- skill: new_feature + audit_code + version_closure
- fase: PLAN + AUDIT_PLAN + IMPLEMENT + AUDIT_CODE + VERSION (fuera de ROADMAP)

## Prompt issued
Actualizar el contenedor local; comprobar y preparar Oracle thick (Instant Client 19.32); documentarlo para IAs.
«Se requiere PLAN para poder permitir crear conexiones como copia de otra conexión, dame recomendaciones y qué se
debería llevar a la nueva copia». Decisiones: la contraseña no se copia nunca; un usuario normal puede copiar una
compartida; formulario de alta relleno; basta con auditar `CONNECTION_CREATE`.

## Context supplied
- `CLAUDE.md`, `.github/SHARED_INSTRUCTIONS.md`, prompts `new_feature`, `audit_code`, `version_closure`
- `backend/app/db/models.py` (`Connection`), `backend/app/domain/connections/service.py`, `backend/app/api/v1/schemas.py`
- `frontend/src/features/connections/`, `docs/guides/deployment.md`, `docs/guides/troubleshooting.md`

## AI output summary
- Contenedor local: 2.3.0 → 2.9.0 → 2.9.1 con `docker build --build-arg WITH_ORACLE_THICK=true` + `compose up --no-build`
  (puerto 8081); `.env` local creado desde `.env.example`.
- Oracle thick: IC 19.32 copiado al volumen `data`; los enlaces simbólicos venían rotos de Windows
  (`DPI-1047 … file too short`) y se rehicieron; `chown 10001`. `oracledb.clientversion()` → `(19, 32, 0, 0, 0)`.
- PR #45 (`docs(ia)`): fila de troubleshooting, regla en `docker.instructions.md`, sección de contenedor local en
  `.ai/runtime.md`. `zensical build --strict` OK.
- PLAN/AUDIT_PLAN de «Duplicar conexión»: el AUDIT_PLAN eliminó el endpoint `POST /connections/{id}/copy` (sin
  contraseña no aporta nada; `ConnectionOut` ya expone `params`) → solo frontend, sin cambio de contrato.
- IMPLEMENT: `copyConnection.ts` (`copyName`), `CopyConnectionPage` en `ConnectionFormPage.tsx`, botón en
  `ConnectionDetailPage.tsx`, i18n es/en, docs de guía y ayuda, CHANGELOG.
- AUDIT_CODE: APROBADO CON CONDICIONES (copy_from no válido cargaba sin fin; lista de nombres con `placeholderData`
  de otra búsqueda; aviso con `role="alert"` de Mantine). Corregido: `useConnections(…, enabled)`, espera a
  `!isPlaceholderData`, `role="status"`, 3 tests nuevos.
- PR #44 y #45: CI 6/6 en verde; merge en `develop`; ramas borradas.
- VERSION: 2.10.0 (MINOR: funcionalidad compatible) en los 4 sitios + `uv.lock`, `openapi.json`, `.env.example`.

## Artefactos generados

| Artefacto | Ruta | Estado |
|---|---|---|
| IMPLEMENT | `frontend/src/features/connections/` · `frontend/src/i18n/` | completado (PR #44) |
| Docs | `docs/guides/conexiones.md` · `docs/help/{es,en}/conexiones.md` | completado (PR #44) |
| Docs IA | `docs/guides/troubleshooting.md` · `.github/instructions/docker.instructions.md` · `.ai/runtime.md` | completado (PR #45) |
| VERSION | `CHANGELOG.md` y campos de versión | 2.10.0 |

## Directrices para Futuras IAs
- **[conexiones]**: duplicar es solo frontend (`/connections/new?copy_from=<id>`) y se guarda con `POST /connections`;
  la contraseña no se copia nunca por decisión del usuario (evita llevar una credencial a otro destino). No añadir un
  endpoint de copia salvo que se quiera reutilizar el secreto o auditar el origen.
- **[frontend]**: `useConnections` usa `placeholderData: keepPreviousData`; si se depende de la respuesta de una
  búsqueda concreta, esperar a `!isPlaceholderData` (o pasar `enabled`), no solo a `!isPending`.
- **[frontend]**: el `Alert` de Mantine pone `role="alert"` por defecto; para avisos informativos, `role="status"`.
- **[docker]**: el Instant Client descomprimido en Windows trae los `.so` enlazados como ficheros de texto
  (`DPI-1047 … file too short`); instalarlo con `unzip` en un contenedor (deployment.md, paso 2).
- **[docker]**: `docker exec` no hereda el `LD_LIBRARY_PATH` que pone el entrypoint; para probar thick a mano,
  `docker exec -e LD_LIBRARY_PATH=/data/files/instantclient_19_32 …`.
- **[tests]**: en este equipo `npm test` con el paralelismo por defecto da decenas de timeouts falsos;
  `npx vitest run --maxWorkers=2` pasa entero.

## Veredicto final
Veredicto: CLOSED
Pendientes al cierre:
- Commit `release: v2.10.0`, PR a `develop`, tag y release `v2.10.0` (no ejecutados).
