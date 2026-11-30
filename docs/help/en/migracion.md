# DDL migration plan

Translates a schema's structure (tables, views, sequences…) to **another engine** and generates the script, the
warnings and a viewer. The plan **does not write** to any database: it is applied later from its detail. It is launched from the project's *Runs* tab → **Launch run**.

<a id="source"></a>

## Source

Connection (Oracle, MariaDB, MySQL, SQL Server or PostgreSQL) and schema.

<a id="target"></a>

## Target

The **target engine** (different from the source) and its options: character set in MariaDB/MySQL, collation in SQL
Server, schema in PostgreSQL, auto-increments in Oracle (sequence and trigger or `IDENTITY`).

<a id="general"></a>

## General

What to do with views (rewrite them in the target dialect or copy them as they are) and the type for Oracle `NUMBER`
without precision.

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

<a id="resultado"></a>

## How to read the plan

- Counters of tables, statements and warnings by severity. **ERROR** prevents applying; **WARNING** and **INFO** warn
  (approximate types, shortened names…).
- **Summary**: the warnings grouped by conversion, with how many there are, in how many tables and their alternatives.
  **View** opens *Warnings* filtered by that group.
- **Warnings**: table with search, filters by severity and category, and **CSV**.
- **Tables**: list with search; choosing one shows each column's type in source and target and its warnings.
- **Script**: the full script, also downloadable with **Download SQL script**.

<a id="aplicar"></a>

## Apply to a target database

1. Choose the target connection (of the plan's engine and not read-only) and launch the **dry run**: it checks that
   the target does not have those tables and validates the views, leaving no changes.
2. With a successful dry run from the last hour, the **owner** with the *Apply DDL* permission presses **Apply**,
   confirms and types the target alias.

Statements are applied one by one; if one fails, it stops and the report says which. It is not atomic: what was
applied stays.
