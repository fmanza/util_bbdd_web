# Explorer and SQL

The **explorer** (**Explore** button on a connection's page) browses the database without launching runs.

<a id="navegar"></a>

## Browse

- Choose the **schema** and the list shows its tables, views and routines. System schemas are hidden unless you tick
  **Show system schemas**.
- **Filter objects** searches the three groups at once. Without a search, a group with more than 40 names has **first
  letter** buttons (accents do not count; numbers go in *0-9* and the rest in *Other*). The pages are below.
- The schema's metadata is read once and kept; below the list you see when (“Read: …”). **Refresh** reads it again
  from the database (for example, after creating tables); editing the connection also discards it.
- Choosing a table, its tabs show the **Columns**, the **Keys** (primary, unique and checks), the **Indexes**, the
  **Relationships** (foreign keys in both directions: *References* and *Referenced by*) and its **DDL** with
  highlighting and **Copy DDL**. For a view or routine you see its DDL. Above a table's DDL you see
  whether the engine returned it or it was rebuilt from the catalog.

<a id="queries"></a>

## Named queries

Queries prepared by an administrator for each engine. They run with their parameters (identifiers or numbers only)
and return at most the configured number of rows.

<a id="resultado"></a>

## Reading a query's result

**Search the result** looks in every column, each column header sorts, and rows come 25 per page. **CSV of everything**
downloads the rows received. If the result is cut at the maximum number of rows, so is the CSV. Text longer than 2,000
characters arrives cut and ends in "…", in the CSV too.

<a id="sql"></a>

## Free SQL

With the *Run free SQL* permission, being an editor of the project and on a **Read-only** connection, the project's
*SQL* tab runs read queries. They have a maximum time and a maximum number of rows.

Queries that read files on the server, advance a sequence or read from another server (SQL Server linked servers and Oracle `table@link` links) are not allowed.
