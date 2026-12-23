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

- MariaDB/MySQL: *Charset* (`CHARACTER SET`), *Collation* (`COLLATE`), *Storage engine* (`InnoDB` by default) and
  *INT display width* (the width of `INT` columns when coming from Oracle; 11 by default, 0 = no width).
- SQL Server: per-column *Collation* (empty = the database's).
- PostgreSQL: *Target schema* (the script starts with `SET search_path`).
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

<a id="aplicar"></a>

## Apply to a target database

1. Choose the target connection (of the plan's engine and not read-only) and launch the **dry run**: it checks that
   the target does not have those tables and that it accepts the tables, indexes, keys and views, leaving no changes.
   In MySQL, MariaDB and Oracle the **check is partial**: only the known rules are checked.
2. With a successful dry run from the last hour, the **owner** with the *Apply DDL* permission presses **Apply**,
   confirms and types the target alias.

Statements are applied one by one; if one fails, it stops and the report says which. It is not atomic: what was
applied stays.
