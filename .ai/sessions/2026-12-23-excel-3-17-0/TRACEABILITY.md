# TRACEABILITY

## Session metadata
- id: 2026-12-23-excel-3-17-0
- fecha: 2026-12-23
- rama: `feature/excel-3.17.0`, desde `feature/migraciones-3.15.0`
- skill: new_feature
- fase: IMPLEMENT + AUDIT_CODE de E7, E8 y E9 (Excel de la migración y de la vista previa del volcado)

## AI output summary
- E7: `integrations/util_bbdd/excel_reports.py` llama a `write_plan_excel`, `write_target_excel` y `write_dump_plan_excel`
  (util_bbdd 10.0.0). Campo `excel` en los cuatro informes. Sin migración de `config.db`.
- E8: botón en la cabecera de cada resultado (`results/ExcelBook.tsx`) y regla en `promotedArtifacts.ts`.
- E9: `locale` en `migrate_plan`; modo seco, aplicación y borrado usan el de su plan. Ayuda es/en, guías y ADR-016.

## Coste medido (600 tablas)
| Libro | Tiempo | Pico de memoria | Generarlo siempre |
|---|---|---|---|
| Plan (medido en util_bbdd) | 2,2 s | +100 MB | Aprobado |
| Vista previa del volcado | 0,3 s | +2 MB | Aprobado |
| Modo seco, peor caso: 600 conflictos y 600 claves largas | 2,0 a 2,7 s | +79 MB | Aprobado |
| Aplicar con «Deshacer», peor caso: 600 fallos y 600 tablas borradas | 2,1 a 3,0 s | +79 MB | Aprobado |

Los de la web, con otras tareas en el equipo (51 % de CPU). Sin conflictos ni fallos, el libro del destino solo lleva el resumen
y cabeceras.

## Directrices para Futuras IAs
- **[excel]**: `excel_reports.py` es el único punto que escribe estos libros. Un fallo queda en `run.log` y en `excel: false`:
  nunca cambia el resultado de la ejecución ni pierde el informe JSON.
- **[excel]**: `excel` vale `null` si no hay nada que contar o si la ejecución es anterior a la 3.17.0.
- **[migrate]**: `_write_report` guarda `report.json` antes del libro y otra vez después, con `excel`.
- **[migrate]**: `ApplyReport.raw` y `UndoReport.raw` llevan los objetos de util_bbdd para el libro; no van a `report.json`.
- **[migrate]**: el plan se escribe después de `emit_ddl()`: algunos avisos solo aparecen entonces.
- **[migrate]**: el libro de la aplicación no lleva la comprobación previa, que es parcial; la completa está en el del modo
  seco. Si la aplicación se para por conflictos, el libro sí la lleva.
- **[UI]**: un libro nuevo en `outputs/excel/` necesita su regla en `promotedArtifacts.ts` y su `ExcelBook` en la cabecera.
- **[tests]**: `test_excel_reports.py` mira dentro del `.xlsx` que no salgan contraseñas ni valores de filas.

## Validación
- Backend: 1444 pruebas en verde. Contrato al día. Frontend: todo en verde; una prueba de `runs.test.tsx` pasó de 5 s con el
  equipo cargado y, sola, pasa.
- Motores reales (migración y volcado, cinco motores): 44 en verde.
- E2E en instancia propia: 26 en verde, con la descarga de los cinco libros. Tres fallaron en la primera vuelta y pasaron al
  repetirlas: dos por el selector de la prueba nueva y una por el límite de inicios de sesión de la instancia.
- `zensical build --strict` sin avisos.

Tras unir la 3.16.0 (`origin/develop`, 2026-12-24):
- Backend: 1444 en verde. Frontend: 584 en verde; también en Linux con el idioma en inglés (582; las otras dos leen un fichero
  del backend que la imagen no lleva).
- Motores reales: 44 en verde. E2E: 26 en verde; la de carga y la de documentación agotaron 5 s con el equipo cargado y
  pasaron al repetirlas.
- Choques: `INDEX.md`, `CHANGELOG.md`, la ayuda de migración (es/en), `DumpPreviewViewer.tsx` y `UndoView.tsx`. Se conserva lo
  de los dos lados.

## Veredicto final
Veredicto: GO
Pendientes al cierre:
- Ninguno. Publicación de la 3.17.0 autorizada el 2026-12-24.
