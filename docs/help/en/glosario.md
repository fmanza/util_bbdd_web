# Glossary

| Term | Meaning |
|---|---|
| Alias | Short name a project uses for a connection (`origen`, `destino`). |
| Artefact | File left behind by a run. |
| FK cycle | Tables that point to each other with foreign keys; they are loaded last. |
| Constraint | A database rule (primary, foreign, unique key…). |
| CSV | Text file with separated values; Excel opens it. |
| DDL | Statements that create or change the structure (`CREATE TABLE`…). |
| Allowed target | Server the application may connect to. |
| Dialect | Each engine's variant of SQL. |
| Frontier | Tables outside a filter that foreign keys of the included ones point to. |
| JSON Lines | File with one JSON object per line (`.jsonl`). |
| Dry run | A test that checks without writing. |
| Engine | Type of database (Oracle, PostgreSQL…). |
| Purge | Delete a run's files and keep its summary. |
| Rejects | Rows the target did not accept, set aside in `rechazos.csv`. |
| Schema | A group of tables within a database. |
| Read-only | Connection that is never written to. |
| Preview | First step of a dump or a load: shows what will happen without writing. |
