# TRAZABILIDAD

## Metadatos de la sesión
- id: 2026-12-20-w07-imagen-odbc
- fecha: 2026-12-20
- rama: develop
- skill: medición (Fase B, B-1 del plan `util_bbdd/.ai/sessions/2026-12-20-ola16-pendientes/`)
- fase: medición → decisión

## Solicitud recibida
1. «Sí, súbelo y sigue con R-0, B-1 y B-2» (2026-12-20).
2. «De acuerdo, cierra W-07 sin cambios en la imagen» (2026-12-20).

## Resumen de lo ejecutado por la IA
- INSERT 200K y 1M en SQL Server del banco, pymssql + OPENJSON frente a pyodbc, A/B alternado en 3 rondas
  (`MEDICION.md`).
- Resultado: pyodbc −7 % (200K) y −14 % (1M); antes de OPENJSON la diferencia era 6,2×.

## Artefactos generados
| Artefacto | Ruta | Estado |
|---|---|---|
| Medición | `.ai/sessions/2026-12-20-w07-imagen-odbc/MEDICION.md` | emitido |

## Veredicto final
Veredicto: **W-07 cerrado sin cambios** (decisión del usuario, 2026-12-20): la imagen por defecto sigue sin ODBC (D13-6);
la variante `--build-arg WITH_ODBC=true` sigue disponible.

## Directrices para Futuras IAs
- **[docker/ODBC]**: la variante ODBC ya existe (`--build-arg WITH_ODBC=true`, `docker/Dockerfile:27`); W-07 solo era
  si debía ser la imagen por defecto.
- **[rendimiento SQL Server]**: desde util_bbdd 9.1.0 (OPENJSON con pymssql), pymssql queda a 7–14 % de pyodbc en
  INSERT; no basar decisiones en la cifra antigua de 6,2×.
