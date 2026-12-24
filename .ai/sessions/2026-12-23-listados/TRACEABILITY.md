# TRACEABILITY

## Session metadata
- id: 2026-12-23-listados
- fecha: 2026-12-23
- rama: `claude/listados-3-16-0-96940f`
- skill: new_feature
- fase: IMPLEMENT + AUDIT_CODE. PLAN y AUDIT_PLAN, en util_bbdd:
  `.ai/sessions/2026-12-23-plan-ficheros-consistencia-listados-excel/03_LISTADOS.md` (L1 a L8)

## AI output summary
- Piezas: `NameList`, `LetterBar`, `ListPagination`, `letters.ts` y `ExpandableNames`; `letters`, `initialKey` y
  `footer` en `MasterDetail`; `sortValue` en `DataTable`.
- Pantallas V1 a V10; V4, sobre el informe de la 3.15.0, con `ReportTable`. Solo frontend, sin cambios de API ni dependencias.
- Pruebas `bigLists.test.tsx` (0, 1, 40, 41 y 600 elementos), en rojo antes de implementar, y E2E `bigLists.ts`.
- Enmienda «Listados» de ADR-016 con las medidas. Ayuda es/en y guías.

## Directrices para Futuras IAs
- **[listados]**: qué pieza usar en cada caso está en la enmienda «Listados» de ADR-016. `resultRule.test.ts` falla si
  un visor recorta una lista sin estar en sus excepciones.
- **[letras]**: `components/letters.ts` copia la regla de `index_letter` de util_bbdd (`_slugs.py`). Si cambia allí,
  cambia aquí.
- **[Mantine]**: `Alert` recorta lo que sobra (`overflow: hidden`) y su cuerpo crece con el contenido. Que un botón esté
  «en pantalla» no prueba que se vea: Playwright desplaza ese recorte. Mide `scrollWidth - clientWidth`.
- **[E2E en local]**: arranca el compose con los límites altos de `docs/guides/onboarding_dev.md`, como el CI. Con los
  de por defecto, la suite roza los 30 inicios de sesión por minuto y pasa de 10 fallidos al repetirla (429).
- **[E2E en local]**: `npm run build` compila también `e2e/`; una spec temporal con errores de tipos rompe la imagen.
- **[tests]**: con un proceso por núcleo (32), los formularios de lanzar rozan el límite de 5 s de Vitest y a veces lo
  superan. Ya pasaba en la 3.14.0 (1 fallo en 4 pasadas); con las pruebas de listados, más (7 en 4). Aisladas tardan
  1 s en las dos versiones. Resuelto con `testTimeout` de 15 s y `asyncUtilTimeout` de 10 s: 10 pasadas seguidas en
  verde. Si vuelve a fallar una espera, no es la carga: busca un fallo real.
- **[migración]**: `fk_mismatches` solo sale de planes guardados con util_bbdd anterior a 4.3.0. V7, V8 (FK) y V9 se
  comprobaron con un plan real PostgreSQL → MySQL de 60 tablas; las FK, alterando un plan guardado.
- **[badges]**: `NO_CLIP_BADGE` se expande (`{...NO_CLIP_BADGE}`). Con `style={NO_CLIP_BADGE}` compila y no hace nada;
  lo comprueba `resultRule.test.ts`.
- **[changelog]**: al fusionar una versión publicada, git puede meter lo de `[Unreleased]` dentro de esa versión sin
  marcar conflicto.

## Veredicto final
Veredicto: GO
Pendientes al cierre:
- Ninguno. Publicación de la 3.16.0 autorizada el 2026-12-24.
