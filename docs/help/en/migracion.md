# DDL migration plan

Translates a schema's structure (tables, views, sequences…) to **another engine** and generates the script, the
warnings and a viewer. The plan **does not write** to any database: it is applied later from its detail. It is
launched from the project's *Runs* tab → **Launch run**.

<a id="source"></a>

## Source

Connection (Oracle, MariaDB, MySQL, SQL Server or PostgreSQL) and schema.

<a id="target"></a>

## Target

The **target engine** (different from the source) and its options:

- MariaDB/MySQL: *Charset* (`CHARACTER SET`) and *Collation* (`COLLATE`) of the tables; empty = the database's. You can
  set only one of them. *Storage engine* (`InnoDB` by default) and *INT display width* (the width of `INT` columns when
  coming from Oracle; 11 by default, 0 = no width).
- SQL Server: per-column *Collation* (empty = the database's).
- PostgreSQL: *Target schema* (the script starts with `SET search_path`) and *Collation* of the text columns (empty =
  the database's).
- Oracle: *Auto-increment columns* (sequence and trigger or `IDENTITY`), *VARCHAR2 length* (in characters, like the
  source, or in bytes as up to util_bbdd 9.0) and the target database *MAX_STRING_SIZE* (with `EXTENDED`, 32767, long
  text can be chosen as `VARCHAR2(32767 CHAR)` instead of `CLOB`, and binary goes to `RAW` up to 32767 bytes instead
  of `BLOB`; with `STANDARD`, `RAW` holds 2000). *Data types* only offers what fits in the chosen value.

*Target version* (optional, e.g. `10.11`, `23`, `16.0`): the data types offer only what that version has (MariaDB
`UUID` since 10.7, Oracle `BOOLEAN` since 23). Empty, all of them are offered with their minimum version.

<a id="general"></a>

## General

*Views*: what to do with their SQL. *Automatic (target engine)* (the default) rewrites it in the target dialect if the
server can (it has `sqlglot`) and, otherwise, copies it as it is; *Rewrite (requires sqlglot)* requires being able to
rewrite it; *Copy unchanged* leaves it untouched. A view that cannot be rewritten reliably is copied without
rewriting, with a warning. *NUMBER without precision*: the target type for Oracle `NUMBER` columns without precision;
*NUMERIC without precision*, the one for PostgreSQL `NUMERIC` columns without precision. `NUMERIC` in both is the
widest exact decimal of the target.

*Excel language*: that of the plan's workbook and of the ones that come after it (dry run, application and drop). On
screen, warnings are shown in the interface language.

<a id="filter"></a>

## Table filter

**Include** and **Exclude** with patterns to migrate a module; foreign keys to tables left out go at the end of the
script.

<a id="types"></a>

## Data types

For some types there is no single correct translation between the two engines: for example, MariaDB or MySQL
`DATETIME` to Oracle can be `DATE` (no fractions of a second) or `TIMESTAMP`, and Oracle `DATE` to MariaDB, `DATETIME`
or `DATE`. The card shows a selector for each type with alternatives for the chosen pair of engines (it changes when
you change the source connection or the target engine); empty = the default type. The choice applies to every column
of that type, and each changed column gets an **INFO** warning in the plan, which also lists the chosen types. Since
util_bbdd 6.0.0, `DATETIME(n)` with fractions of a second goes to Oracle as `TIMESTAMP(n)` without choosing anything.
An alternative marked "(since N)" requires that version of the target; if its reason says the values must be converted
(an Oracle `RAW(16)` as `UUID`), the data dump does it by itself. If a choice stops being valid when you change the
target engine, its version or *MAX_STRING_SIZE*, it is removed and a notice says which one.

In an alternative, `n` is a length taken from each column: `VARCHAR2(n CHAR)` for a SQL Server `NVARCHAR` of more than
2000 characters to Oracle (inline instead of `NCLOB`; with multibyte characters it may not fit) and, for a MariaDB or
MySQL `ENUM`, text as long as the longest value with a `CHECK` that only accepts the `ENUM` values (by default, text
without restriction).

**Type per column** chooses the type of specific columns (`TABLE.COLUMN=TYPE`, separated by ";") and wins over the
choice per type. The easiest way is from the plan: the **Selectable types** tab lists the columns that accept another
type, each with a selector, and **Replan** launches another plan with the same parameters and those types (the current
plan does not change; the editor role is required). A FK to another table of the plan cannot be chosen: it takes the
type of the column it references.

<a id="resultado"></a>

## How to read the plan

- Counters of tables, statements and warnings by severity. **ERROR** prevents applying; **WARNING** and **INFO** warn
  (approximate types, shortened names…).
- **Summary**: the warnings grouped by conversion (or by code, like the length one towards Oracle, which says the type
  it would have with `MAX_STRING_SIZE=EXTENDED`), with how many there are, in how many tables and their alternatives.
  **View** opens *Warnings* filtered by that group.
- What cannot be carried over as is (partial indexes, `CHECK`, computed columns, default values with functions…) has one
  warning per table with the list of elements. A **unique partial index** with no equivalent is not created, and a
  **default value** with no equivalent is omitted.
- **Warnings**: table with search, filters by severity and category, and **CSV**.
- **Tables**: list with search and first letter; choosing one shows each column's type in source and target and its warnings.
- **Selectable types** (if any): the columns that accept another target type and their selector, to replan. Your
  choices are kept when you search or change page.
- **Script**: the full script, also downloadable with **Download SQL script**.

**Plan (Excel)**, in the header, downloads the plan as a workbook with filters: summary, tables, columns, warnings, views
and routines. It has every warning and does not include the script. If the workbook could not be generated, the screen
says so and the plan is still valid. Plans from before 3.17.0 do not have it.

<a id="aplicar"></a>

## Apply to a target database

1. Choose the **target connection** (of the plan's engine and not read-only) and the **database**. The connection's one
   is selected; in Oracle it is not chosen, because the target is the user. If it does not exist, **Create database…**
   creates it empty and leaves it selected: it asks for the name, the charset and the collation, with the server's lists.
2. Launch the **dry run**. It checks, leaving no changes, that the target does not have those tables and that it accepts
   the tables, indexes, keys and views. In MySQL, MariaDB and Oracle the **check is partial**: only the known rules are
   checked.
3. With a successful dry run from the last hour **on that same database**, the **owner** with the *Apply DDL* permission
   presses **Apply**, chooses what to do if something fails, confirms and types the target: the alias, or
   `alias/database` if the database is not the connection's.

The dry run also says:

- which charset and collation the tables will get and where they come from, and whether that charset is not Unicode;
- which keys point to **tables the target does not have**. When applying, **Do not create…** leaves them out and keeps
  their SQL in `pendientes.sql`, to run it once they exist;
- which text keys and indexes do not fit with that charset.

With more than 10 items, each list in the report has search, sorting, pages and **CSV**.

**Check (Excel)** downloads what the dry run found, and **Result (Excel)**, what happened when applying. Both are also
available if the run fails or is cancelled, as long as there is something to tell.

<a id="fallos"></a>

### If a statement fails

Statements are applied one by one and it is not atomic. You choose when applying:

| Option | What it does |
|---|---|
| **Undo** (selected when opening) | Goes on to the end to list every failure and then drops what that run created |
| **Continue** | Goes on with the rest and lists every failure. What was created stays |
| **Stop** | Stops at the first failure. What came before stays |

The report lists each failure with its cause. **Consequence of N** marks those that come from another one: fix that one
first. The table cuts long statements; the **CSV** has them in full.

<a id="borrar"></a>

## Drop what was created

A failed or cancelled application that left something in the target offers **Check what would be dropped**. It shows the
list without touching anything; from it, for one hour, **Drop…** asks you to type the target and drops.

- Only what that run created is dropped. The database is never dropped.
- A table with rows, one that is no longer as the plan created it or one another table points to **stays**, with its
  reason.
- Cancelling an application does not drop anything by itself.
- **Report (Excel)** downloads the list of what is dropped and what stays, with its reason.
