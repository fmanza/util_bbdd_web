# TRACEABILITY

## Session metadata
- id: 2026-12-24-avisos-en-idioma
- fecha: 2026-12-24
- rama: `feature/avisos-en-idioma`, desde `develop` (3.17.0)
- skill: new_feature
- fase: IMPLEMENT + AUDIT_CODE

## AI output summary
- La API traduce al responder los avisos del plan de migración, los motivos de sus informes y los avisos de la vista previa
  del volcado (`integrations/util_bbdd/localized.py`, ADR-015). Los ficheros guardados siguen en español.
- `preview.json` guarda `key` y `params` de cada aviso. Sin migración de `config.db` ni cambios en util_bbdd.
- SPA: el idioma forma parte de la clave de esas cuatro consultas.
- Coste medido: 17 ms con 1.258 avisos y 0,14 s con 10.000.

## Directrices para Futuras IAs
- **[i18n]**: el idioma de pantalla es el de `Accept-Language`; el `locale` de la ejecución es solo el de los Excel.
- **[i18n]**: `load_plan` y `load_report` devuelven lo guardado, en español: los usan los jobs. Se traduce solo en `api/v1/runs.py`.
- **[migrate]**: las `proposals` de `TYPE_CHOICE_AVAILABLE` no se traducen: la pantalla las busca en el catálogo de tipos.
- **[migrate]**: util_bbdd solo publica la traducción de textos sueltos a través de `MigrationWarning.translated`.
- **[dump]**: una vista previa sin `key`, o con una clave que la librería ya no tiene, sale en español.

## Validación
- Backend: 1450 en verde (4 saltadas: solo en Linux). Frontend: 585 en verde. Tipos, lint, formato, build y contrato, bien.
- `zensical build --strict` sin avisos.
- Motores reales (migración, volcado y carga, cinco motores, util_bbdd 10.0.1): 64 en verde y 2 que no aplican. E2E: en el CI.

## Veredicto final
Veredicto: GO
Pendientes al cierre:
- Ninguno. Publicación de la 3.18.0 autorizada el 2026-12-24.
