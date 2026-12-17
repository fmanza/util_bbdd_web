# Administration

Each section only appears if your role has its permission.

<a id="usuarios"></a>

## Users

Create, edit, role, own quota, deactivate, unlock, reset the password, delete (if it has no dependencies) and
transfer their projects and connections to another user. A user's permissions are those of their role; changing the
role closes their sessions. There is always at least one active administrator.

<a id="roles"></a>

## Roles

A role is a name and a list of permissions, grouped like the menu. *Administrator* has all of them and *User* none;
they cannot be changed or deleted. You can only grant permissions you have.

<a id="sesiones"></a>

## Sessions

Open sessions with their user, IP and last activity; they can be closed.

<a id="destinos"></a>

## Allowed targets

Servers and networks that can be connected to (name, IP, network or wildcard). Without an entry, connections to that
server fail with “target not allowed”.

<a id="auditoria"></a>

## Audit

Sign-ins, configuration changes and writes to databases, with who, when, from where and the detail. It can be
filtered by type and searched.

<a id="plantillas"></a>

## Templates

Global Word and Excel templates and traceability maps, available in every project.

<a id="queries"></a>

## Named queries

Reusable explorer queries, per engine, with parameters.

<a id="ejecuciones"></a>

## All runs

The runs of every project. Deleting one (or all of a project's) removes rows and files and cannot be undone; it is
recorded in the audit.

<a id="limites"></a>

## Run time limits

General maximum time, the graph's idle stop and each operation's limit, in minutes. They apply without a restart; the
server's `UBW_JOB_*` variables are the default value.

<a id="almacenamiento"></a>

## Storage

Quota per user, run retention (by days and per project), purge when the quota is reached and limits for load files.
Saving first shows what would be purged; **Apply now** asks the server for a pass.
