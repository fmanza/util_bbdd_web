# Prompt: documentation (aplicación web)

Documentación funcional o técnica de lo **ya implementado**. Agentes: Documentation Generator (PLAN → IMPLEMENT →
AUDIT_CODE) → Version Closer (VERSION).

## Inputs requeridos
- **Objetivo**: qué se documenta (funcionalidad, pantalla, operación o decisión)
- **Tipo**: guía de uso, guía de operación, técnica, ayuda de la aplicación (`docs/help/`) o ADR
- **Alcance**: ficheros de `docs/` afectados o «inventario completo»

Si falta alguno, detente y aclara antes de emitir PLAN.

## Devuelve en este orden

### PLAN
- inventario de lo implementado (código, `openapi/openapi.json`, `docs/plan/ROADMAP.md`) y de la documentación existente
- páginas a crear o actualizar y su ubicación según `.github/instructions/docs.instructions.md`

### AUDIT_PLAN
- riesgos: documentar algo no implementado, enlaces o anclas rotos, divergencia entre `docs/help/es/` y `docs/help/en/`
- **Veredicto:** `GO | GO_CONDICIONAL | NO_GO`. Detente y espera aprobación.

### IMPLEMENT
- cambios por fichero; una página nueva va al índice `docs/README.md` y al `nav` de `zensical.toml`
- ayuda de la aplicación: misma página y ancla en `docs/help/es/` y `docs/help/en/`; un tema nuevo necesita su entrada
  en `frontend/src/help/helpMap.ts` (lo comprueba `help/helpMap.test.ts`)

### AUDIT_CODE
- `zensical build --strict` sin avisos (comando en SHARED › «Comandos de desarrollo»)
- endpoints, pantallas y opciones verificados contra el código; lo previsto, marcado «Fase N (pendiente)»
- **Veredicto:** `APROBADO | APROBADO CON CONDICIONES | RECHAZADO`

### VERSION
- commit message (`docs: <descripción>`), changelog si cambia la ayuda de la aplicación, rollback

## Reglas
- Markdown, nombres y ubicación: `.github/instructions/docs.instructions.md`.
- Sin credenciales reales en ejemplos.
