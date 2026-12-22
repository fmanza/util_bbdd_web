# REQUEST

## Session metadata
- id: 2026-12-22-mejoras-opcionales
- fecha: 2026-12-22
- rama: develop
- skill: new_feature
- fase solicitada: PLAN y AUDIT_PLAN (sin IMPLEMENT)

## Solicitud original saneada

«Mejoras opcionales del ROADMAP, ninguna planificada todavía (PLAN y AUDIT_PLAN):

- Sitio Markdown construido con Zensical y servido por URL firmada.
- Plantillas de ejecución por proyecto.
- Ejecuciones programadas.
- Tokens de API personales.
- Notificaciones al terminar una ejecución.
- `RATE_LIMIT_*` administrable (D-5).»

## Objetivo operativo de esta sesión
- Verificar contra el código de `develop` (2026-12-22) qué existe y qué falta para cada mejora.
- Un PLAN por mejora (objetivo, rutas, contrato HTTP, pantallas, permisos, modelo de datos, util_bbdd, riesgos).
- AUDIT_PLAN conjunto: riesgos, simplificaciones, dependencias entre mejoras, orden propuesto y decisiones D-n.

## Restricciones explícitas
- Solo PLAN y AUDIT_PLAN; detenerse y esperar aprobación.
- Queda fuera la migración de `config.db` a PostgreSQL (no pedida).
- Los cambios sin commit de la sesión `2026-12-22-ajustes-web` (en curso) no se tocan; `RATE_LIMIT_*` se apoya en
  su mecanismo de grupos de ajustes (ADR-018 en preparación).

## Resultado esperado
- `PLAN_AUDIT_PLAN.md` en esta carpeta con decisiones D-n y veredicto.
