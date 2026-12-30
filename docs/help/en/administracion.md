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

Then, the **API tokens** of all users, with their permissions, last use and expiry; you can revoke them. To let someone
create them, give them a role with the *Use API tokens* permission. Deactivating them, changing their role or removing the
permission from the role also revokes them, and giving it back does not restore them. Resetting
their password does **not** revoke them: if their account is compromised, revoke them here.

Below, the **session and password policy**: sign-out after inactivity, maximum session duration, attempts before the
account is locked, lockout duration and minimum password length (never below 12). Inactivity applies to every session;
the maximum duration, to sessions started afterwards; the length, to new or changed passwords.

And the **request limits**: requests per minute with and without a session, sign-in attempts per minute, failed
sign-ins in 15 minutes and file uploads per hour. They apply without a restart, also to open sessions. Each one has a
minimum so the application does not lock itself out and the sign-in ones a maximum so they still curb brute force. If
rate limiting is turned off on the server, the card says so.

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

## Run limits

General maximum time, the graph's idle stop and each operation's limit, in minutes; **capacity** (simultaneous runs,
runs per user, drawing processes per graph and maximum memory per run) and the **explorer and connection** limits
(query time and rows, metadata reads and connection test). They apply without a restart; the server's `UBW_*`
variables are the default value.

A run that goes over the maximum memory is stopped ("Exceeded the maximum memory per run") and keeps the files it
already generated. Memory is measured every second, so the server's memory limit is still the final one.

<a id="almacenamiento"></a>

## Storage

Quota per user, run retention (by days and per project), purge when the quota is reached, and limits for load files
and document templates (size and number per catalogue).
Saving first shows what would be purged; **Apply now** asks the server for a pass.

<a id="imagen"></a>

## Server image

Which optional engines the installed image supports: **Oracle in thick mode** (Oracle 11g), **SQL Server over ODBC** and
**HSQLDB**. Each variant lists its parts and says which one is missing. It does not connect to any database. To add a
variant, build the image with the argument shown and recreate the containers.
