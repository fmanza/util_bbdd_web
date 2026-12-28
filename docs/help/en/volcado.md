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
language of the Excel reports (on screen, warnings are shown in the interface language).
When setting them aside, **Maximum rejects per table** appears: how many rows a table
can set aside before its load fails; empty = no limit.

**Source read** decides whether the tables are copied as they were at a single point in time:

- **Each table at its own time** (default): if another application writes during the dump, one table may arrive with
  newer data than another, such as orders whose customer was not copied.
- **All tables at the same time** (consistent read): anything written after it starts is not copied. It does not block
  whoever writes rows to the source.

A consistent read has limits. Except in PostgreSQL, tables are read one by one, even if you ask for parallel tables. The
server-side copy is not used. In MySQL and MariaDB, tables that are not InnoDB are left out and the preview names them.
In SQL Server, the administrator must first enable `ALLOW_SNAPSHOT_ISOLATION` in the source database. If it cannot be
guaranteed, the preview fails and says why, without writing anything. If the connection is lost halfway, the remaining
tables end in error.

<a id="performance"></a>

## Performance

Rows per batch, tables in parallel and indexes during the load: disable the non-unique secondary ones, or also the
unique ones and the PK (only with the target emptied and "Fail the table": uniqueness is not checked until they are
rebuilt). "PK ranges in parallel" set to automatic splits large tables loaded into SQL Server; "Commit every N
batches" bounds each table's transaction, which then stops being atomic. An estimated "Row count" takes the preview
rows from the engine statistics without scanning the tables: the table shows them with "≈" and they may be out of date;
tables without statistics are still counted. "Server-side copy" set to automatic copies each table with an
`INSERT … SELECT` inside the server if source and target are confirmed to be the same one (only with "Fail the table";
otherwise it loads as usual and the result says why). Off by default; it only appears with the same engine on both sides.
"Maximum MiB per batch" lowers the rows of each batch in tables with large LOBs to bound memory.

<a id="data"></a>

## Data and types

Advanced options on the values. **Check types**: *warn in the preview* (default) lists the columns that may not fit
or may lose data; *fail before writing* fails the preview and the dump; *do not check* skips it. **Measure the source
text** queries the real text length of the flagged columns and drops the warning when they fit. **Dates with time
zone**: as before, in UTC or as ISO text with offset. **Empty strings** (Oracle target only, which stores them as
NULL): NULL, a space or fail the table. **NaN in numbers**: NULL, fail the table or write NaN (PostgreSQL, Oracle
`BINARY_DOUBLE`). **Zero dates** (MariaDB/MySQL source only): the target rejects them (as before) or NULL. **Columns
of an unreadable type**: try to read them (as before), skip them or read them as text. **BFILE columns** (Oracle
source only): the path as text, the file content or skip them. Options that do not apply to the chosen engines are
neither shown nor sent.

<a id="resultado"></a>

## How to read the preview

Counters that filter the list: **With issues**, **No target table**, **In a cycle** and **With rows in the target**
(with more than 50 tables the list starts on *With issues*). The list (search, sorting, 25 per page) shows the load
order, the rows in source and target and each table's notes: columns that are not copied, target columns that are
required but missing from the source (their load will fail) and foreign keys to tables outside the dump. **CSV of the
filtered rows** and **CSV of everything** download the report. The **Types and data** warning gathers what util_bbdd
detects while planning: columns that may not fit, LOBs turned into text, lost time zones, types it cannot read and
empty strings into Oracle (with more than 10 warnings, a table with search, a filter by
kind of warning and CSV). If you are going to empty the target,
**Emptying affects tables that are not dumped** names the child tables left out: in MariaDB and MySQL their rows become
orphans; in the other engines emptying may fail. In MariaDB and MySQL, **Emptying the target may affect tables that are
not visible** warns that the connection user cannot see every table in the target. With a consistent read, the **Consistent read** warning says whether
parallelism is lost and which tables are left out; the result confirms that it was applied.

**Preview (Excel)** downloads a workbook with the summary, the load order, the warnings and the columns with no match.
The warnings sheet has all of them, including those the screen shows separately. It contains no row data.

<a id="volcar"></a>

## Dump

With a successful preview from the last hour, the **owner** with the *Write data* permission presses **Dump**,
confirms, types the target alias and, if it empties the tables, “VACIAR”. The **result** shows per table the
state, the rows before and after, the ones set aside, the **difference** from what was expected and the error, with
the same filters and CSV, plus the **Data dump report (Excel)**. A table that could not be emptied fails and is not
loaded. If the difference is not zero the data is loaded, but compare it: another application may have written meanwhile. If an interrupted dump left constraints disabled, the detail offers **Restore constraints**.
