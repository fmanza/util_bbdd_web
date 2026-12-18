# Data dump

Copies the **rows** from one connection to another whose tables already exist, in the order the foreign keys require.
First a **preview** (writes nothing); from it, the **dump**. It is launched from the project's *Runs* tab →
**Launch run**.

<a id="source"></a>

## Source

Connection and schema the rows are read from.

<a id="target"></a>

## Target

Connection and schema they are written to (it cannot be read-only to dump).

<a id="filter"></a>

## Table filter

**All**, an **exact list** or **patterns** (Include/Exclude) with **Try patterns**.

<a id="loadErrors"></a>

## Loading and errors

**Empty the target before loading** (otherwise rows are **added** and keys may be duplicated), sync the primary key
sequences, what to do with rows the target rejects (fail the table or **set them aside** in `rechazos.csv`) and the
language of the Excel report. When setting them aside, **Maximum rejects per table** appears: how many rows a table
can set aside before its load fails; empty = no limit.

<a id="performance"></a>

## Performance

Rows per batch, tables in parallel and indexes during the load: disable the non-unique secondary ones, or also the
unique ones and the PK (only with the target emptied and "Fail the table": uniqueness is not checked until they are
rebuilt). "PK ranges in parallel" set to automatic splits large tables loaded into SQL Server; "Commit every N
batches" bounds each table's transaction, which then stops being atomic. An estimated "Row count" takes the preview
rows from the engine statistics without scanning the tables: the table shows them with "≈" and they may be out of date;
tables without statistics are still counted.

<a id="resultado"></a>

## How to read the preview

Counters that filter the list: **With issues**, **No target table**, **In a cycle** and **With rows in the target**
(with more than 50 tables the list starts on *With issues*). The list (search, sorting, 25 per page) shows the load
order, the rows in source and target and each table's notes: columns that are not copied, target columns that are
required but missing from the source (their load will fail) and foreign keys to tables outside the dump. **CSV of the
filtered rows** and **CSV of everything** download the report.

<a id="volcar"></a>

## Dump

With a successful preview from the last hour, the **owner** with the *Write data* permission presses **Dump**,
confirms, types the target alias and, if it empties the tables, “VACIAR”. The **result** shows per table the
state, the rows before and after, the ones set aside and the error, with the same filters and CSV, plus the **Data
dump report (Excel)**. If an interrupted dump left constraints disabled, the detail offers **Restore constraints**.
