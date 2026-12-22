# REQUEST

## Session metadata
- id: 2026-12-22-security-parquet-paginas
- fecha: 2026-12-22
- rama: develop (solo lectura)
- skill: security_review
- fase solicitada: PLAN y AUDIT_PLAN, sin AUDIT_CODE ni mitigaciones

## Solicitud original saneada
Pendiente 4 de `util_bbdd/.ai/HANDOFF.md` § 3: `/security-review` de un Parquet manipulado, con tamaños de página
falsos, en la carga bulk. Contexto: `.ai/sessions/2026-12-21-w11-carga-gz-parquet/NOTAS.md` (riesgo residual sin
verificar de AUDIT_CODE de W-11). Planificar la revisión y las mitigaciones posibles.

## Objetivo operativo de esta sesión
- Delimitar la superficie: dónde se lee un Parquet, en qué proceso y con qué límites.
- Plan de verificación con ficheros manipulados (prueba de concepto medida, no supuesta).
- Mitigaciones posibles con decisiones D-n y una recomendación para cada una.

## Restricciones explícitas
- Solo lectura del código; solo se escriben los ficheros de esta sesión.
- Sin commit, push ni cambio de rama. La web nunca modifica util_bbdd.
- Las mitigaciones van en un cambio aparte (`security:`), tras aprobar este plan y medir la prueba de concepto.

## Resultado esperado
- `00_REQUEST.md` y `PLAN_AUDIT_PLAN.md` en esta carpeta.
