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
- Pantallas V1 a V3 y V5 a V10. Solo frontend, sin cambios de API ni dependencias.
- Pruebas `bigLists.test.tsx` (0, 1, 40, 41 y 600 elementos), en rojo antes de implementar, y E2E `bigLists.ts`.
- Enmienda «Listados» de ADR-016 con las medidas. Ayuda es/en y guías.

## Directrices para Futuras IAs
- **[listados]**: qué pieza usar en cada caso está en la enmienda «Listados» de ADR-016. `resultRule.test.ts` falla si
  un visor recorta una lista sin estar en sus excepciones.
- **[letras]**: `components/letters.ts` copia la regla de `index_letter` de util_bbdd (`_slugs.py`). Si cambia allí,
  cambia aquí.
- **[Mantine]**: `Alert` recorta lo que sobra (`overflow: hidden`) y su cuerpo crece con el contenido. Que un botón esté
  «en pantalla» no prueba que se vea: Playwright desplaza ese recorte. Mide `scrollWidth - clientWidth`.
- **[E2E]**: la suite con `--workers=2` hace 30 inicios de sesión en un minuto, justo `UBW_RATE_LIMIT_LOGIN_PER_MINUTE`.
  Una spec con otro inicio hace fallar a la que toque, con 429. Por eso `bigLists.ts` usa la sesión de `explorer.spec.ts`.
- **[E2E en local]**: cada pasada deja 7 inicios fallidos y el límite es 10 en 15 minutos: reinicia `web` entre pasadas.
- **[E2E en local]**: `npm run build` compila también `e2e/`; una spec temporal con errores de tipos rompe la imagen.
- **[tests]**: con un proceso por núcleo (32), Vitest supera a veces los 5 s en los formularios de lanzar. Con
  `--maxWorkers=8` pasa entera.

## Veredicto final
Veredicto: GO_CONDICIONAL
Pendientes al cierre:
- V4: `MigrationReportView.tsx` sigue pintando enteros los conflictos, los objetos rechazados y las vistas.
- Versión y publicación (3.16.0), sin hacer.
