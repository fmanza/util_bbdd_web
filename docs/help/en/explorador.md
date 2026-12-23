# Explorer and SQL

The **explorer** (**Explore** button on a connection's page) browses the database without launching runs.

<a id="navegar"></a>

## Browse

- Choose the **schema** and the list shows its tables, views and routines, with search. System schemas are hidden
  unless you tick **Show system schemas**.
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

<a id="sql"></a>

## Free SQL

With the *Run free SQL* permission, being an editor of the project and on a **Read-only** connection, the project's
*SQL* tab runs read queries. They have a maximum time and a maximum number of rows.
