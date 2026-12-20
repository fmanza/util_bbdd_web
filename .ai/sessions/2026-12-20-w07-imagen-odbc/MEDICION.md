# B-1 · W-07: ¿imagen por defecto con ODBC? Medición (2026-12-20)

Plan: `util_bbdd/.ai/sessions/2026-12-20-ola16-pendientes/PLAN_AUDIT_PLAN.md` § 4 (B-1). Condición de entrada: banco de
SQL Server disponible (cumplida). Puerta de salida: decisión del usuario con la medición.

## Qué se midió

- `scripts/bench_bulk.py` de util_bbdd (`develop`, 9.2.0 + docs), variante `baseline` (`BulkCrud` por defecto), solo
  INSERT, 200K y 1M filas, tabla del banco (PK simple, sin índices secundarios).
- SQL Server 2022 (16.0.4335.5) del banco local (`util_bbdd_bench_mssql`); cliente Windows 11, Python 3.15.3, pandas
  3.1.2, SQLAlchemy 2.1.10.
- **pymssql 2.4.8** (la imagen por defecto de la web): INSERT por `OPENJSON` (P-02, util_bbdd 9.1.0).
- **pyodbc 5.5.0 + ODBC Driver 18** (la variante `WITH_ODBC=true`): `fast_executemany`.
- A/B alternado: 3 rondas `pymssql, pyodbc`, una repetición por ronda. Datos crudos: `util_bbdd/build/bench/b1_w07/`
  (sin versionar).

## Resultados (segundos)

| Filas | pymssql r1 / r2 / r3 | pyodbc r1 / r2 / r3 | Mediana pymssql | Mediana pyodbc | pyodbc frente a pymssql |
|---|---|---|---|---|---|
| 200K | 5,85 / 5,41 / 4,97 | 7,25 / 5,02 / 4,91 | 5,41 | 5,02 | −7 % |
| 1M | 26,14 / 24,50 / 26,58 | 25,88 / 22,51 / 21,77 | 26,14 | 22,51 | −14 % |

## Lectura

- Antes de OPENJSON, pymssql era unas **6,2 veces** más lento que pyodbc en INSERT (motivo de W-07). Con util_bbdd
  9.1.0 o posterior la diferencia baja a **7–14 %**, dentro del ruido en 200K (la primera ronda de pyodbc fue la más
  lenta de todas).
- El banco es local (sin latencia de red). Con un servidor remoto, OPENJSON envía un parámetro por lote y
  `fast_executemany` también agrupa: no se espera que la diferencia crezca, pero no está medido.

## Recomendación

Mantener D13-6: **la imagen por defecto sigue sin ODBC** (sin EULA de msodbcsql18 ni el tamaño extra). La variante
`--build-arg WITH_ODBC=true` sigue disponible para quien necesite pyodbc (p. ej. autenticación de Windows o
`tls_mode="verify-full"`, que pymssql no admite). W-07 se cierra sin cambios en la imagen, salvo que el usuario decida
otra cosa.
