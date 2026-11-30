# Getting started

util_bbdd_web brings the **util_bbdd** operations to the browser for MariaDB, MySQL, Oracle, PostgreSQL, SQLite, SQL
Server and HSQLDB databases: document them, draw their relationships, compare them, migrate their structure to another
engine, copy their data and load files.

<a id="conceptos"></a>

## How it is organised

| Concept | What it is |
|---|---|
| **Connection** | The details to connect to a specific database. The password is stored encrypted and nobody sees it. |
| **Project** | Your workspace: it has members, connections associated with an **alias** (`origen`, `destino`…) and the run history. |
| **Run** | An operation launched in a project. It runs in the background, shows its progress and keeps its results. |
| **Artefact** | Each file a run leaves behind: reports, SQL scripts, images, logs… |

Everything that takes time (documenting, comparing, migrating, dumping, loading) is a **run**: you can close the browser
and come back later; the result stays in the project history.

<a id="pasos"></a>

## The five steps

1. **Create a connection** in *Connections → New connection*: choose the engine, fill in its details and press **Test
   connection**. If the server is not allowed, ask an administrator to add it to *Allowed targets*
   ([Connections](conexiones.md)).
2. **Explore** the connection (**Explore** button on its page) to see schemas, tables, columns and DDL
   ([Explorer](explorador.md)).
3. **Create a project** in *Projects → New project* and, in its *Connections* tab, associate the connection with an
   alias ([Projects](proyectos.md)).
4. **Launch a run** from the project's *Runs* tab → **Launch run**: choose the operation on the left and fill in the
   form ([Runs](ejecuciones.md)).
5. **Review the result** in the run detail: each operation has its own viewer, and the files can be downloaded one by
   one or as a ZIP.

The **Getting started** card on the home page ticks off what you have already done.

<a id="operaciones"></a>

## Which operation do I need

| You want to… | Operation |
|---|---|
| See tables, columns, indexes and their DDL; query | [Explorer](explorador.md) (not a run) |
| A document with the whole data dictionary | [Database documentation](documentacion.md) |
| See how the tables are related | [Relationship graph](grafo.md) |
| Find out what changed between two schemas | [Schema comparison](comparacion.md) |
| Create the structure on another engine | [DDL migration plan](migracion.md) |
| Copy rows from one database to another | [Data dump](volcado.md) |
| Insert, update or delete rows from a CSV or Excel file | [Bulk load](carga.md) |

The **help centre** also has an assistant that asks you these questions.

<a id="escritura"></a>

## Writing to a database

Applying a migration, dumping or loading data is **always done in two steps**: first a **preview** (or dry run) that
writes nothing and shows what will happen; then, from it, the **write**, which only the project owner with the
corresponding permission can launch, typing the target alias to confirm. No operation writes to a connection marked
**Read-only**.

<a id="ayuda"></a>

## How to use the help

- The **?** button in the header (or the **F1** key) opens the help for the screen you are on.
- In the results, **How to read this section** explains each part; in “Launch run”, the **?** icon on each card
  explains its options.
- The **help centre** (*Help* in the menu with your name) gathers every page, a search box, the
  [glossary](glosario.md) and the [FAQ](preguntas.md).
