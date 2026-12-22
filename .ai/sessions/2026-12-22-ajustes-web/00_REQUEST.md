# REQUEST

## Session metadata
- id: 2026-12-22-ajustes-web
- fecha: 2026-12-22
- rama: develop
- skill: new_feature
- fase solicitada: PLAN y AUDIT_PLAN (sin IMPLEMENT)

## Solicitud original saneada

«Cualquier variable del tipo UBW_WORKER_MEM_LIMIT tiene que ser parametrizable desde la web; revisa que esto es así.»
Tras la revisión (solo 12 de las variables `UBW_*` son administrables y los topes de memoria de Compose no pueden
serlo): «Sí, prepara el PLAN» para llevar más límites a la web y un tope de memoria por job.

## Objetivo operativo de esta sesión
- Clasificar todas las variables `UBW_*`: administrable hoy, candidata o excluida (con motivo verificable).
- Diseñar cómo se administran las candidatas con el mecanismo de `app_settings` (ADR-012/ADR-017).
- Diseñar un tope de memoria por job administrable que sustituya en la web a `UBW_WORKER_MEM_LIMIT`.

## Restricciones explícitas
- Solo PLAN y AUDIT_PLAN; detenerse y esperar aprobación.
- No usar `resource.setrlimit` (S-4 de `2026-12-22-security-parquet-paginas`).
- Los cambios sin commit de la sesión `2026-12-22-security-parquet-cabeceras` no se tocan.

## Resultado esperado
- `PLAN_AUDIT_PLAN.md` en esta carpeta con decisiones D-n y veredicto.
