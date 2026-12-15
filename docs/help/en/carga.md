# Bulk load

Inserts, updates or deletes rows in a table from a **CSV** or **Excel** file. It is done in the project's *Load* tab:
first a **preview** (writes nothing), then the **load**.

<a id="fichero"></a>

## File and target

Upload the file, choose the target connection, the table and the **operation** (insert, update or delete). Map each
file column to a table column, or “(do not load)”. To update and delete, the primary key must be in the file.

<a id="opciones"></a>

## Options

CSV delimiter and encoding, Excel sheet, what to do with rows the target rejects, parallel load (faster but not
atomic) and, when inserting, letting the database assign the ids or **disabling secondary indexes** during the load
(faster on tables with indexes; it cannot be combined with the parallel load). **Check the target row count** (on)
counts the table before and after to check what was loaded; on tables with millions of rows each count takes seconds
or minutes, and turning it off avoids them.

<a id="resultado"></a>

## How to read the preview

File rows, rows in the table, how many will be inserted, updated or deleted, the parallel plan, warnings and a sample
of the **SQL** that would run. `preview.json` keeps everything for review.

The **performance** warnings do not block the load: SQL Server with `pymssql` is much slower than with `pyodbc`, and
if you did not tick the parallel load they say how many threads it would use. When updating, they warn if it will go
**row by row** (a privilege for the temporary table is missing, which the database administrator can grant). With
indexes disabled, they say how many and what it means on that engine: on PostgreSQL and SQL Server the table stays
locked while it runs; on Oracle, if the load is cut off by time, `sql/reconstruir_indices.sql` repairs them. If
counting the target table was slow, they say so. For large files, CSV is better than Excel, and a workbook with only
the sheet you load: opening an Excel file reads the text of all its sheets.

<a id="cargar"></a>

## Load

The **owner** with the *Write data* permission presses the operation's button, confirms, types the alias and the
number of affected rows and, if you disable indexes, accepts the change to the table. The result says how many were applied and how many were set aside (`rechazos.csv`, with
business data). `carga.jsonl` is the load log: one JSON event per line.
