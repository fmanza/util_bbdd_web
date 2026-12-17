# Projects

A **project** brings together the people, connections and runs of a piece of work.

<a id="crear"></a>

## Create a project

*Projects → New project*: name and description. Whoever creates it is its **owner**.

<a id="miembros"></a>

## Members and roles

| Can… | Viewer | Editor | Owner |
|---|:-:|:-:|:-:|
| See the project, its history and download results | ✓ | ✓ | ✓ |
| Launch, cancel, relaunch and purge runs | | ✓ | ✓ |
| Attach connections and upload templates | | ✓ | ✓ |
| Manage members and settings, delete the project | | | ✓ |
| Write to a target database | | | ✓ and their role's *Write data* (dump, load) or *Apply DDL* (migration) permission |

In *Members*, type at least two letters of the user to see suggestions.

<a id="conexiones"></a>

## Project connections

In the *Connections* tab you attach connections with an **alias** (`origen`, `destino`, `production`…). The
operation forms use the alias, so the same project keeps working even if the connection behind it changes.

<a id="plantillas"></a>

## Templates

Word and Excel templates and traceability maps for the documentation. The project's ones are only used by its
members; global ones are uploaded by an administrator.

<a id="ajustes"></a>

## Settings

Change the name and description or delete the project (owner only). Deleting it also removes its runs.
