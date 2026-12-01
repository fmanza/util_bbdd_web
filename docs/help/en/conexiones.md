# Connections and engines

A **connection** stores the details to connect to a database. The password is encrypted when saved and is never shown
to anyone again, administrators included.

<a id="crear"></a>

## Create a connection

1. *Connections → New connection*.
2. Choose the **engine**: the form changes and asks for its parameters (server, port, database or service, user…).
   Each field explains below what it expects.
3. Type the **password** if the engine uses one.
4. Tick **Read-only** if it must never be written to (recommended for production).
5. **Create connection**.

For SQLite and other file-based engines, the file has to be in the server's files folder: ask the administrator.

<a id="duplicar"></a>

## Duplicate a connection

On a connection's detail page (shared ones too), **Duplicate** opens the creation form filled in with its engine,
description and parameters, and a name such as “Sales (copy)”. Change what you need (e.g. the server or the
database) and click **Create connection**. The **password is never copied**: type it. The copy is yours, private and
read-only; the original does not change.

<a id="probar"></a>

## Test and check

- **Test connection** opens a test connection and tells you whether it works and which engine version it is.
- **Readiness** checks what the engine needs on the server (drivers, libraries) and recommends what is missing.

If it fails with “target not allowed”, the server is not in *Allowed targets*: an administrator must add it.

<a id="solo-lectura"></a>

## Read-only

A **Read-only** connection can be explored, documented, compared and used as a **source**, but never as the target of
a migration, a dump or a load. The explorer's free SQL is only allowed on read-only connections.

<a id="compartidas"></a>

## Shared connections

Users with the *Share connections* permission can create **shared** connections: other users associate them with
their projects and use them without seeing the password. Personal ones are visible only to you.

<a id="motores"></a>

## Engines

*Engines* shows each engine with its versions, drivers (and whether they are installed on the server), capabilities
and the connection parameters it accepts, with their type and default value.
