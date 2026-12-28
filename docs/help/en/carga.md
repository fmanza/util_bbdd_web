# Bulk load

Inserts, updates or deletes rows in a table from a **CSV** or **Excel** file. It is done in the project's *Bulk load*
tab: first a **preview** (writes nothing), then the **load**.

<a id="fichero"></a>

## File and target

Upload the file, choose the target connection, the table and the **operation** (insert, update or delete). Map each
file column to a table column, or “(do not load)”. To update and delete, the primary key must be in the file.

If the header repeats a name, the repeated columns have a number (`name`, `name.1`) and a warning says so: check which
table column each one goes to.

<a id="opciones"></a>

## Options

CSV delimiter and encoding, Excel sheet, what to do with rows the target rejects, parallel load (faster but not
atomic) and, when inserting, letting the database assign the ids or **disabling secondary indexes** during the load
(faster on tables with indexes; also with the parallel load). **Check the target row count** (on)
counts the table before and after to check what was loaded; on tables with millions of rows each count takes seconds
or minutes, and turning it off avoids them.

**Store dates with a time zone in UTC** changes what is stored in a column without a time zone: `10:00+02:00` becomes
08:00 instead of 10:00.

The table column decides the type: in a text column, `01234` and `NA` are stored as they are; in a numeric or date
column, `NA` is NULL. An empty cell is always NULL. Write dates as `YYYY-MM-DD` and decimals with a point.

When inserting there are also:

- **Sync the primary key counter after loading** (on): moves the sequence, `IDENTITY` or `AUTO_INCREMENT` up to the
  table's maximum. Otherwise, if you load your own ids, the next insert may reuse one.
- **Keep the values of identity columns** (PostgreSQL only): inserts the file's values into
  `GENERATED ALWAYS AS IDENTITY` columns; without this option, the preview reports it as an error. It cannot be
  combined with letting the database assign the ids.

<a id="resultado"></a>

## How to read the preview

File rows, rows in the table, how many will be inserted, updated or deleted, the parallel plan, warnings and a sample
of the **SQL** that would run. `preview.json` keeps everything for review.

If some **values do not match their column type**, the preview says in which columns and in how many rows. You can still
load, but the target will most likely reject them.

The **performance** warnings do not block the load: SQL Server with `pymssql` is much slower than with `pyodbc`, and
if you did not tick the parallel load they say how many threads it would use. When updating, they warn if it will go
**row by row** (a privilege for the temporary table is missing, which the database administrator can grant). With
indexes disabled, they say how many and what it means on that engine: on PostgreSQL and SQL Server the table stays
locked while it runs; on Oracle, if the load is cut off by time, `sql/reconstruir_indices.sql` repairs them. If
counting the target table was slow, they say so. For large files, CSV is better than Excel, and a workbook with only
the sheet you load: opening an Excel file reads the text of all its sheets.

<a id="cargar"></a>

## Load

The **owner** with the *Write data* permission presses the operation's button and, in the confirmation:

- ticks “I have reviewed the preview and the generated SQL”;
- if the load runs in parallel with several threads, ticks that they understand it is **not atomic** (if one
  partition fails, the others remain);
- if you disable indexes, accepts the change to the table (DDL; the table may stay locked while it runs);
- types the connection alias and, when updating or deleting, the number of affected rows.

The result says how many were applied and how many were set aside (`rechazos.csv`, with business data).
`carga.jsonl` is the load log: one JSON event per line.
