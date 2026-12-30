"""Mensajes de las áreas ``jobs`` (fallos de las ejecuciones que guarda el worker) e ``integrations`` (motivos que la
capa de integración con util_bbdd da al usuario) (ADR-015).

Los marcadores ``{reason}`` llevan texto de util_bbdd o del motor ya saneado (sin rutas ni secretos): no se traduce.
"""

from __future__ import annotations

from typing import Final

ES: Final[dict[str, str]] = {
    # Worker y runner
    "jobs.unexpected": "Error inesperado ({exc_type}).",
    "jobs.interrupted": "El worker se detuvo durante la ejecución.",
    "jobs.worker_crash": "El proceso del job terminó de forma inesperada (código {exitcode}).",
    "jobs.out_of_memory": (
        "El job superó la memoria del worker y el sistema lo detuvo. Prueba con menos datos (un fichero más pequeño, "
        "CSV en lugar de Excel, menos tablas o formatos) o pide a un administrador que suba el tope de memoria del "
        "worker (UBW_WORKER_MEM_LIMIT)."
    ),
    "jobs.cancelled_by_user": "Cancelada por un usuario.",
    "jobs.timeout": "Superó el tiempo máximo ({limit} s).",
    "jobs.timeout_after": (
        "Superó el tiempo máximo de esta operación ({duration}). Último progreso: {progress}. Los ficheros generados "
        "hasta entonces se conservan. Reduce el alcance (una tabla o un filtro) o pide al administrador que amplíe el "
        "límite."
    ),
    "jobs.idle_timeout": (
        "Se detuvo tras {duration} sin progreso. Último progreso: {progress}. Los ficheros generados hasta entonces "
        "se conservan."
    ),
    "jobs.memory_limit": (
        "Superó la memoria máxima por ejecución ({limit_mb} MB; usaba {used_mb} MB). Último progreso: {progress}. Los "
        "ficheros generados hasta entonces se conservan. Reduce el alcance (una tabla o un filtro) o pide al "
        "administrador que amplíe el límite."
    ),
    # Fallos de util_bbdd o del driver por código (nunca su texto)
    "jobs.connection_failed": "No se pudo conectar con la base de datos.",
    "jobs.driver_missing": "El driver del motor no está instalado en el servidor.",
    "jobs.oracle_client_failed": (
        "El servidor no puede cargar el Oracle Instant Client (modo thick): falta libaio en la imagen o la carpeta del "
        "cliente no es correcta. Pide a un administrador que lo revise."
    ),
    "jobs.timeout_db": "La base de datos no respondió a tiempo.",
    "jobs.invalid_config": "Parámetros no válidos para util_bbdd.",
    "jobs.library_failed": "util_bbdd falló ({exc_type}).",
    # Comprobaciones comunes en el worker
    "jobs.project_gone": "El proyecto ya no existe.",
    "jobs.run_gone": "La ejecución ya no existe.",
    "jobs.connection_alias_missing": "El proyecto no tiene la conexión «{alias}».",
    "jobs.connection_alias_gone": "El proyecto ya no tiene la conexión «{alias}».",
    "jobs.no_permission_for": "El usuario ya no tiene permiso para {action}.",
    "jobs.owner_only_for": "Solo el propietario del proyecto puede {action}.",
    "jobs.not_member": "El usuario ya no es miembro del proyecto.",
    "jobs.action.write_data": "escribir datos",
    "jobs.action.bulk": "cargar datos",
    "jobs.action.dump": "volcar datos",
    "jobs.action.restore": "restaurar constraints",
    "jobs.action.migrate": "aplicar migraciones",
    "jobs.preview_gone": "La vista previa ya no existe.",
    "jobs.preview_unavailable": "La vista previa ya no está disponible (¿purgada?).",
    "jobs.target_read_only": "La conexión destino es de solo lectura.",
    "jobs.target_engine_changed": "La conexión destino ya no es {engine}.",
    "jobs.cancelled_before_write": "Cancelada por un usuario antes de escribir en el destino.",
    "jobs.list.1": "{a}",
    "jobs.list.2": "{a}; {b}",
    "jobs.list.3": "{a}; {b}; {c}",
    "jobs.noop_failed": "Fallo simulado (fail = true).",
    # Documentación y grafos
    "jobs.doc.graphviz_failed": (
        "Graphviz no pudo dibujar un diagrama de relaciones. Reduce la profundidad o desactiva los diagramas."
    ),
    "jobs.doc.trace_map_gone": "El mapa de trazabilidad ya no está disponible.",
    "jobs.doc.previous_invalid": "La documentación anterior no es válida.",
    "jobs.doc.previous_missing": "La documentación anterior no existe en el proyecto.",
    "jobs.doc.no_relations": "No hay relaciones que dibujar con esos parámetros.",
    "jobs.graph.no_matching_tables": "Ninguna tabla del schema casa con el filtro de tablas.",
    # Comparación
    "jobs.compare.side.source": "Origen: {reason}",
    "jobs.compare.side.target": "Destino: {reason}",
    # Volcado
    "jobs.dump.no_matching_tables": "Ninguna tabla del origen casa con el filtro de tablas.",
    "jobs.dump.unknown_tables": "Tablas que no existen en el origen: {tables}",
    "jobs.dump.structure_changed": "Las tablas o columnas cambiaron desde la vista previa: repítela.",
    "jobs.dump.same_source_and_target": (
        "El origen y el destino son las mismas tablas: revisa la conexión o el schema de destino. No se ha escrito nada."
    ),
    "jobs.dump.target_collision": (
        "Las tablas {tables} del origen van a la misma tabla del destino ({target}): sus nombres solo cambian en "
        "mayúsculas. No se ha escrito nada."
    ),
    "jobs.dump.type_check_failed": (
        "Comprobación estricta de tipos: {warnings} avisos de tipos (los de la vista previa); no se ha escrito nada."
    ),
    "jobs.dump.consistent_read.snapshot_isolation_off": (
        "La base de datos de origen no permite la lectura consistente: su administrador debe activar "
        "ALLOW_SNAPSHOT_ISOLATION. No se ha escrito nada."
    ),
    "jobs.dump.consistent_read.sys_user": (
        "Oracle no permite la lectura consistente con el usuario SYS: usa otro usuario en la conexión origen. No se ha "
        "escrito nada."
    ),
    "jobs.dump.consistent_read.pool_too_small": (
        "La lectura consistente necesita más conexiones en el origen: sube pool_size en esa conexión. No se ha escrito "
        "nada."
    ),
    "jobs.dump.consistent_read.same_file": (
        "La lectura consistente no es posible si el origen y el destino son el mismo fichero SQLite. No se ha escrito "
        "nada."
    ),
    "jobs.dump.consistent_read.in_memory": (
        "La lectura consistente no es posible con una base SQLite en memoria. No se ha escrito nada."
    ),
    "jobs.dump.consistent_read.other": (
        "No se puede leer el origen ({engine}) en un mismo momento: quita la lectura consistente o revisa los permisos "
        "de la conexión. No se ha escrito nada."
    ),
    "jobs.dump.cancelled": "Cancelada por un usuario: {loaded} de {total} tablas cargadas; la tabla en curso se deshizo.",
    "jobs.dump.cancelled_pending": (
        "Cancelada por un usuario: {loaded} de {total} tablas cargadas; la tabla en curso se deshizo; quedan "
        "constraints sin restaurar: restáuralas desde el resultado."
    ),
    "jobs.dump.partial": "Volcado incompleto; {details}.",
    "jobs.dump.failed_tables": "tablas con error: {tables}",
    "jobs.dump.broken_constraints": "constraints que no se pudieron reactivar: {constraints}",
    "jobs.dump.pending_constraints": "quedan constraints sin restaurar: restáuralas desde el resultado",
    "jobs.dump.confirm_mismatch": "La confirmación no es el alias de la conexión destino.",
    "jobs.dump.journal_invalid": "El diario de constraints no es válido para este destino.",
    "jobs.dump.journal_other_database": (
        "La conexión apunta ahora a otra base de datos, distinta de la del volcado. No se ha cambiado nada: haz que la "
        "conexión vuelva a apuntar a la base del volcado y restaura de nuevo."
    ),
    "jobs.dump.restore_partial": (
        "No se pudieron reactivar todas las constraints; corrige los datos y vuelve a restaurar."
    ),
    "jobs.dump.restore_partial_list": (
        "No se pudieron reactivar todas las constraints: {constraints}; corrige los datos y vuelve a restaurar."
    ),
    # Migración DDL
    "jobs.migrate.engines_unsupported": "Combinación de motores no soportada por util_bbdd.",
    "jobs.migrate.no_matching_tables": "Ninguna tabla ni vista del schema casa con el filtro de tablas.",
    "jobs.migrate.type_override_invalid": "Tipos de datos: {target_type} no es una alternativa de {source_type} para ese par de motores.",
    "jobs.migrate.type_override_unavailable": "Tipos de datos: {target_type} para {source_type} no existe en esa versión del motor destino (desde {version}).",
    "jobs.migrate.type_override_needs_extended": "Tipos de datos: VARCHAR2(32767 CHAR) exige MAX_STRING_SIZE=EXTENDED (32767) en la BD Oracle destino.",
    "jobs.migrate.column_override_unknown": "Tipo por columna: {key} no es una columna del schema origen (o hay varias con ese nombre).",
    "jobs.migrate.column_override_fk": "Tipo por columna: {key} es una FK hacia otra tabla del plan y toma el tipo de la columna referenciada; elige el tipo de esa.",
    "jobs.migrate.column_override_no_choices": "Tipo por columna: {key} ({source_type}) no tiene tipos destino elegibles para ese par de motores.",
    "jobs.migrate.column_override_invalid": "Tipo por columna: {target_type} no es una alternativa de {key} ({source_type}).",
    "jobs.migrate.plan_gone": "El plan ya no existe.",
    "jobs.migrate.plan_unavailable": "El plan ya no está disponible (¿purgado?).",
    "jobs.migrate.plan_outdated": (
        "El plan se generó con otra versión de util_bbdd o está dañado: vuelve a planificar."
    ),
    "jobs.migrate.plan_too_old": "El plan es anterior a la 1.3.0 y ya no se puede aplicar: vuelve a planificar.",
    "jobs.migrate.plan_not_reviewed": "El plan guardado no es el revisado: vuelve a planificar.",
    "jobs.migrate.plan_blocked": "El plan tiene avisos de severidad ERROR.",
    "jobs.migrate.fk_type_mismatch": "El plan tiene claves foráneas entre tipos distintos.",
    "jobs.migrate.target_conflict": "El destino ya tiene tablas o vistas del plan: {tables}.",
    "jobs.migrate.fk_blocking": "Claves foráneas entre tipos distintos (el destino las rechazará): {pairs}.",
    "jobs.migrate.object_invalid": (
        "El destino rechaza {count} sentencia(s) del plan. La primera: {statement} — {error}"
    ),
    "jobs.migrate.view_invalid": "Vistas que no se pueden crear en el destino: {views}.",
    "jobs.migrate.cancelled": (
        "Cancelada entre sentencias: quedaron aplicadas {applied} de {statements} en el destino."
    ),
    "jobs.migrate.apply_partial": (
        "Falló la sentencia {position}/{statements}; quedaron aplicadas {applied}. Motor: {error}"
    ),
    "jobs.migrate.apply_failures": (
        "Fallaron {failed} de {statements} sentencias; quedaron aplicadas {applied}. La primera: {error}"
    ),
    "jobs.migrate.apply_undone": (
        "Fallaron {failed} de {statements} sentencias y se borró todo lo creado. La primera: {error}"
    ),
    "jobs.migrate.apply_undone_partly": (
        "Fallaron {failed} de {statements} sentencias. Se borraron {undone} objetos creados y se quedan {kept}: mira "
        "el motivo en el informe. La primera: {error}"
    ),
    "jobs.migrate.apply_undo_cancelled": (
        "Fallaron {failed} de {statements} sentencias y se canceló al borrar lo creado: se borraron {undone} objetos."
    ),
    "jobs.migrate.apply_undo_failed": (
        "Fallaron {failed} de {statements} sentencias; quedaron aplicadas {applied} y no se pudo borrar lo creado: "
        "{undo_error}"
    ),
    "jobs.migrate.undo_cancelled": "Cancelada: se borraron {undone} objetos.",
    "jobs.migrate.undo_failed": "No se pudo borrar lo creado: {error}",
    "jobs.migrate.apply_gone": "La aplicación ya no existe.",
    "jobs.migrate.dry_run_gone": "El modo seco ya no está disponible: repítelo.",
    "jobs.migrate.target_changed": "El destino ya no es la base de datos comprobada: repite el modo seco.",
    "jobs.migrate.target_text_changed": (
        "El charset o la collation de la base de datos cambió desde el modo seco: repítelo."
    ),
    "jobs.migrate.collation_missing": "El servidor destino no tiene {names}: vuelve a planificar con otros valores.",
    "jobs.migrate.key_too_long": (
        "Claves más largas de lo que admite el destino ({limit} bytes) con el charset de las tablas: {keys}."
    ),
    # Carga bulk
    "jobs.bulk.upload_gone": "El fichero ya no existe en el proyecto.",
    "jobs.bulk.target_gone": "El proyecto ya no tiene la conexión destino.",
    "jobs.bulk.structure_changed": "La tabla o el mapeo cambiaron desde la vista previa: repítela.",
    "jobs.bulk.matches_changed": (
        "Ahora coinciden {matches} filas, no las {confirmed} confirmadas: repite la vista previa."
    ),
    "jobs.bulk.cancelled_kept": (
        "Cancelada por un usuario: quedan confirmadas {committed} filas de las particiones terminadas."
    ),
    "jobs.bulk.cancelled_rolled_back": "Cancelada por un usuario: la carga se deshizo entera; no se escribió nada.",
    "jobs.bulk.failed": "La carga falló: {error}",
    "jobs.bulk.partial": "Fallaron {partitions} particiones; las demás quedaron confirmadas.",
    # Capa de integración con util_bbdd
    "integrations.schema_not_found.source": "El schema «{schema}» no existe en el origen.",
    "integrations.schema_not_found.target": "El schema «{schema}» no existe en el destino.",
    "integrations.invalid_conn_params": "{reason}",
    "integrations.graphviz_missing": "Graphviz (dot) no está instalado en el servidor.",
    "integrations.doc.table_not_found": "La tabla «{table}» no existe en el schema.",
    "integrations.doc.invalid_trace_map": "{reason}",
    "integrations.doc.invalid_previous": "{reason}",
    "integrations.doc.join": "{first}; {rest}",
    "integrations.doc.code.DOC_TRACE_MAP_EXTENSION": "El mapa de trazabilidad «{name}» debe ser .toml o .json.",
    "integrations.doc.code.DOC_TRACE_MAP_TOO_LARGE": "El mapa de trazabilidad «{name}» supera {max_bytes} bytes.",
    "integrations.doc.code.DOC_TRACE_MAP_UNREADABLE": "El mapa de trazabilidad «{name}» no se puede leer: {error}",
    "integrations.doc.code.DOC_TRACE_MAP_INVALID": "El mapa de trazabilidad «{name}» no es válido: {issues}.",
    "integrations.doc.trace_issue.TRACE_MAP_ROOT_NOT_TABLE": "la raíz debe ser una tabla",
    "integrations.doc.trace_issue.TRACE_MAP_VERSION_UNSUPPORTED": "versión {version} no admitida (solo 1)",
    "integrations.doc.trace_issue.TRACE_MAP_UNKNOWN_SECTIONS": "secciones desconocidas: {sections} (admitidas: {allowed})",
    "integrations.doc.trace_issue.TRACE_MAP_NOT_TABLE": "{where}: debe ser una tabla",
    "integrations.doc.trace_issue.TRACE_MAP_UNKNOWN_FIELDS": "{where}: campos desconocidos {fields} (admitidos: {allowed})",
    "integrations.doc.trace_issue.TRACE_MAP_NOT_STRING_LIST": "{where}: debe ser una lista de textos",
    "integrations.doc.trace_issue.TRACE_MAP_NOT_STRING": "{where}: debe ser un texto",
    "integrations.doc.trace_issue.more": "y {count} errores más",
    "integrations.doc.trace_issue.unknown": "contenido no válido",
    "integrations.doc.code.DOC_PREVIOUS_NOT_FOUND": "La documentación anterior «{name}» no tiene catalog.json.",
    "integrations.doc.code.DOC_PREVIOUS_TOO_LARGE": "El catálogo de la documentación anterior «{name}» supera {max_bytes} bytes.",
    "integrations.doc.code.DOC_PREVIOUS_UNREADABLE": "El catálogo de la documentación anterior «{name}» no se puede leer: {error}",
    "integrations.doc.code.DOC_PREVIOUS_NOT_A_CATALOG": "La documentación anterior «{name}» no es un catálogo de util_bbdd.",
    "integrations.doc.code.DOC_PREVIOUS_VERSION_UNSUPPORTED": "El catálogo de la documentación anterior «{name}» es de una versión ({found}) que no se puede leer (se admite la {supported}).",
    "integrations.doc.code.DOC_PREVIOUS_ENGINE_MISMATCH": "La documentación anterior «{name}» es de otro motor ({previous}; ahora {current}): solo se comparan generaciones del mismo motor.",
    "integrations.bulk.table_not_found": "La tabla «{table}» no existe en el destino.",
    "integrations.bulk.file_invalid": "{reason}",
    "integrations.sql.engine_unsupported": "El SQL libre no está disponible para {db_type}.",
    "integrations.sql.parse_error": "No se ha podido analizar el SQL; revisa la sintaxis.",
    "integrations.sql.single_statement": "Escribe una única sentencia (sin «;» entre varias).",
    "integrations.sql.select_only": "Solo se admiten consultas SELECT (también con WITH o UNION).",
    "integrations.sql.forbidden_node": "La consulta contiene una operación no permitida ({node}).",
    "integrations.sql.linked_server": "No se admiten tablas de otro servidor (nombres de cuatro partes).",
    "integrations.sql.database_link": "No se admiten enlaces a otra base de datos («@»).",
    "integrations.sql.invalid_template_param": "Parámetro no válido en la plantilla: «{{{field}}}»",
    "integrations.sql.engine_error": "{reason}",
    "integrations.sql.invalid_query_params": "Parámetros no válidos para la query ({exc_type}).",
}

EN: Final[dict[str, str]] = {
    "jobs.unexpected": "Unexpected error ({exc_type}).",
    "jobs.interrupted": "The worker stopped during the run.",
    "jobs.worker_crash": "The job process ended unexpectedly (code {exitcode}).",
    "jobs.out_of_memory": (
        "The job exceeded the worker's memory and the system stopped it. Try with less data (a smaller file, CSV "
        "instead of Excel, fewer tables or formats) or ask an administrator to raise the worker's memory limit "
        "(UBW_WORKER_MEM_LIMIT)."
    ),
    "jobs.cancelled_by_user": "Cancelled by a user.",
    "jobs.timeout": "Exceeded the maximum time ({limit} s).",
    "jobs.timeout_after": (
        "Exceeded this operation's maximum time ({duration}). Last progress: {progress}. The files generated until "
        "then are kept. Narrow the scope (one table or a filter) or ask the administrator to raise the limit."
    ),
    "jobs.idle_timeout": (
        "Stopped after {duration} without progress. Last progress: {progress}. The files generated until then are kept."
    ),
    "jobs.memory_limit": (
        "Exceeded the maximum memory per run ({limit_mb} MB; it was using {used_mb} MB). Last progress: {progress}. The "
        "files generated until then are kept. Narrow the scope (one table or a filter) or ask the administrator to "
        "raise the limit."
    ),
    "jobs.connection_failed": "Could not connect to the database.",
    "jobs.driver_missing": "The engine driver is not installed on the server.",
    "jobs.oracle_client_failed": (
        "The server cannot load the Oracle Instant Client (thick mode): libaio is missing from the image or the client "
        "folder is not correct. Ask an administrator to check it."
    ),
    "jobs.timeout_db": "The database did not respond in time.",
    "jobs.invalid_config": "Invalid parameters for util_bbdd.",
    "jobs.library_failed": "util_bbdd failed ({exc_type}).",
    "jobs.project_gone": "The project no longer exists.",
    "jobs.run_gone": "The run no longer exists.",
    "jobs.connection_alias_missing": "The project has no connection “{alias}”.",
    "jobs.connection_alias_gone": "The project no longer has the connection “{alias}”.",
    "jobs.no_permission_for": "The user no longer has permission to {action}.",
    "jobs.owner_only_for": "Only the project owner can {action}.",
    "jobs.not_member": "The user is no longer a member of the project.",
    "jobs.action.write_data": "write data",
    "jobs.action.bulk": "load data",
    "jobs.action.dump": "dump data",
    "jobs.action.restore": "restore constraints",
    "jobs.action.migrate": "apply migrations",
    "jobs.preview_gone": "The preview no longer exists.",
    "jobs.preview_unavailable": "The preview is no longer available (purged?).",
    "jobs.target_read_only": "The target connection is read-only.",
    "jobs.target_engine_changed": "The target connection is no longer {engine}.",
    "jobs.cancelled_before_write": "Cancelled by a user before writing to the target.",
    "jobs.list.1": "{a}",
    "jobs.list.2": "{a}; {b}",
    "jobs.list.3": "{a}; {b}; {c}",
    "jobs.noop_failed": "Simulated failure (fail = true).",
    "jobs.doc.graphviz_failed": (
        "Graphviz could not draw a relationship diagram. Reduce the depth or turn off the diagrams."
    ),
    "jobs.doc.trace_map_gone": "The traceability map is no longer available.",
    "jobs.doc.previous_invalid": "The previous documentation is not valid.",
    "jobs.doc.previous_missing": "The previous documentation does not exist in the project.",
    "jobs.doc.no_relations": "There are no relationships to draw with those parameters.",
    "jobs.graph.no_matching_tables": "No table in the schema matches the table filter.",
    "jobs.compare.side.source": "Source: {reason}",
    "jobs.compare.side.target": "Target: {reason}",
    "jobs.dump.no_matching_tables": "No source table matches the table filter.",
    "jobs.dump.unknown_tables": "Tables that do not exist in the source: {tables}",
    "jobs.dump.structure_changed": "The tables or columns changed since the preview: run it again.",
    "jobs.dump.same_source_and_target": (
        "The source and the target are the same tables: check the target connection or schema. Nothing has been written."
    ),
    "jobs.dump.target_collision": (
        "The source tables {tables} go to the same target table ({target}): their names only differ in case. Nothing "
        "has been written."
    ),
    "jobs.dump.type_check_failed": (
        "Strict type check: {warnings} type warnings (those in the preview); nothing has been written."
    ),
    "jobs.dump.consistent_read.snapshot_isolation_off": (
        "The source database does not allow a consistent read: its administrator must enable "
        "ALLOW_SNAPSHOT_ISOLATION. Nothing has been written."
    ),
    "jobs.dump.consistent_read.sys_user": (
        "Oracle does not allow a consistent read with the SYS user: use another user in the source connection. Nothing "
        "has been written."
    ),
    "jobs.dump.consistent_read.pool_too_small": (
        "A consistent read needs more source connections: raise pool_size in that connection. Nothing has been written."
    ),
    "jobs.dump.consistent_read.same_file": (
        "A consistent read is not possible when the source and the target are the same SQLite file. Nothing has been "
        "written."
    ),
    "jobs.dump.consistent_read.in_memory": (
        "A consistent read is not possible with an in-memory SQLite database. Nothing has been written."
    ),
    "jobs.dump.consistent_read.other": (
        "The source ({engine}) cannot be read at a single point in time: turn off the consistent read or check the "
        "connection's permissions. Nothing has been written."
    ),
    "jobs.dump.cancelled": "Cancelled by a user: {loaded} of {total} tables loaded; the table in progress was rolled back.",
    "jobs.dump.cancelled_pending": (
        "Cancelled by a user: {loaded} of {total} tables loaded; the table in progress was rolled back; some "
        "constraints were not restored: restore them from the result."
    ),
    "jobs.dump.partial": "Incomplete dump; {details}.",
    "jobs.dump.failed_tables": "tables with errors: {tables}",
    "jobs.dump.broken_constraints": "constraints that could not be re-enabled: {constraints}",
    "jobs.dump.pending_constraints": "some constraints were not restored: restore them from the result",
    "jobs.dump.confirm_mismatch": "The confirmation is not the alias of the target connection.",
    "jobs.dump.journal_invalid": "The constraint journal is not valid for this target.",
    "jobs.dump.journal_other_database": (
        "The connection now points to a different database from the one in the dump. Nothing has been changed: point the "
        "connection back to the database of the dump and restore again."
    ),
    "jobs.dump.restore_partial": "Not all constraints could be re-enabled; fix the data and restore again.",
    "jobs.dump.restore_partial_list": (
        "Not all constraints could be re-enabled: {constraints}; fix the data and restore again."
    ),
    "jobs.migrate.engines_unsupported": "Engine combination not supported by util_bbdd.",
    "jobs.migrate.no_matching_tables": "No table or view in the schema matches the table filter.",
    "jobs.migrate.type_override_invalid": "Data types: {target_type} is not an alternative for {source_type} for that pair of engines.",
    "jobs.migrate.type_override_unavailable": "Data types: {target_type} for {source_type} does not exist in that version of the target engine (since {version}).",
    "jobs.migrate.type_override_needs_extended": "Data types: VARCHAR2(32767 CHAR) requires MAX_STRING_SIZE=EXTENDED (32767) in the target Oracle database.",
    "jobs.migrate.column_override_unknown": "Type per column: {key} is not a column of the source schema (or several have that name).",
    "jobs.migrate.column_override_fk": "Type per column: {key} is a FK to another table of the plan and takes the type of the referenced column; choose that one's type.",
    "jobs.migrate.column_override_no_choices": "Type per column: {key} ({source_type}) has no selectable target types for that pair of engines.",
    "jobs.migrate.column_override_invalid": "Type per column: {target_type} is not an alternative for {key} ({source_type}).",
    "jobs.migrate.plan_gone": "The plan no longer exists.",
    "jobs.migrate.plan_unavailable": "The plan is no longer available (purged?).",
    "jobs.migrate.plan_outdated": "The plan was generated with another version of util_bbdd or is damaged: plan again.",
    "jobs.migrate.plan_too_old": "The plan predates 1.3.0 and can no longer be applied: plan again.",
    "jobs.migrate.plan_not_reviewed": "The stored plan is not the reviewed one: plan again.",
    "jobs.migrate.plan_blocked": "The plan has ERROR severity warnings.",
    "jobs.migrate.fk_type_mismatch": "The plan has foreign keys between different types.",
    "jobs.migrate.target_conflict": "The target already has tables or views from the plan: {tables}.",
    "jobs.migrate.fk_blocking": "Foreign keys between different types (the target will reject them): {pairs}.",
    "jobs.migrate.object_invalid": (
        "The target rejects {count} statement(s) of the plan. The first one: {statement} — {error}"
    ),
    "jobs.migrate.view_invalid": "Views that cannot be created in the target: {views}.",
    "jobs.migrate.cancelled": "Cancelled between statements: {applied} of {statements} were applied to the target.",
    "jobs.migrate.apply_partial": "Statement {position}/{statements} failed; {applied} were applied. Engine: {error}",
    "jobs.migrate.apply_failures": (
        "{failed} of {statements} statements failed; {applied} were applied. The first one: {error}"
    ),
    "jobs.migrate.apply_undone": (
        "{failed} of {statements} statements failed and everything created was dropped. The first one: {error}"
    ),
    "jobs.migrate.apply_undone_partly": (
        "{failed} of {statements} statements failed. {undone} created objects were dropped and {kept} remain: see the "
        "reason in the report. The first one: {error}"
    ),
    "jobs.migrate.apply_undo_cancelled": (
        "{failed} of {statements} statements failed and dropping what was created was cancelled: {undone} objects were "
        "dropped."
    ),
    "jobs.migrate.apply_undo_failed": (
        "{failed} of {statements} statements failed; {applied} were applied and could not be dropped: {undo_error}"
    ),
    "jobs.migrate.undo_cancelled": "Cancelled: {undone} objects were dropped.",
    "jobs.migrate.undo_failed": "What was created could not be dropped: {error}",
    "jobs.migrate.apply_gone": "The apply run no longer exists.",
    "jobs.migrate.dry_run_gone": "The dry run is no longer available: run it again.",
    "jobs.migrate.target_changed": "The target is no longer the database that was checked: run the dry run again.",
    "jobs.migrate.target_text_changed": (
        "The charset or collation of the database changed since the dry run: run it again."
    ),
    "jobs.migrate.collation_missing": "The target server does not have {names}: plan again with other values.",
    "jobs.migrate.key_too_long": (
        "Keys longer than the target allows ({limit} bytes) with the charset of the tables: {keys}."
    ),
    "jobs.bulk.upload_gone": "The file no longer exists in the project.",
    "jobs.bulk.target_gone": "The project no longer has the target connection.",
    "jobs.bulk.structure_changed": "The table or the mapping changed since the preview: run it again.",
    "jobs.bulk.matches_changed": "{matches} rows match now, not the {confirmed} confirmed: run the preview again.",
    "jobs.bulk.cancelled_kept": "Cancelled by a user: {committed} rows from the finished partitions remain committed.",
    "jobs.bulk.cancelled_rolled_back": "Cancelled by a user: the whole load was rolled back; nothing was written.",
    "jobs.bulk.failed": "The load failed: {error}",
    "jobs.bulk.partial": "{partitions} partitions failed; the others remain committed.",
    "integrations.schema_not_found.source": "The schema “{schema}” does not exist in the source.",
    "integrations.schema_not_found.target": "The schema “{schema}” does not exist in the target.",
    "integrations.invalid_conn_params": "{reason}",
    "integrations.graphviz_missing": "Graphviz (dot) is not installed on the server.",
    "integrations.doc.table_not_found": "The table “{table}” does not exist in the schema.",
    "integrations.doc.invalid_trace_map": "{reason}",
    "integrations.doc.invalid_previous": "{reason}",
    "integrations.doc.join": "{first}; {rest}",
    "integrations.doc.code.DOC_TRACE_MAP_EXTENSION": "The traceability map “{name}” must be .toml or .json.",
    "integrations.doc.code.DOC_TRACE_MAP_TOO_LARGE": "The traceability map “{name}” is larger than {max_bytes} bytes.",
    "integrations.doc.code.DOC_TRACE_MAP_UNREADABLE": "The traceability map “{name}” cannot be read: {error}",
    "integrations.doc.code.DOC_TRACE_MAP_INVALID": "The traceability map “{name}” is not valid: {issues}.",
    "integrations.doc.trace_issue.TRACE_MAP_ROOT_NOT_TABLE": "the root must be a table",
    "integrations.doc.trace_issue.TRACE_MAP_VERSION_UNSUPPORTED": "version {version} not supported (only 1)",
    "integrations.doc.trace_issue.TRACE_MAP_UNKNOWN_SECTIONS": "unknown sections: {sections} (allowed: {allowed})",
    "integrations.doc.trace_issue.TRACE_MAP_NOT_TABLE": "{where}: must be a table",
    "integrations.doc.trace_issue.TRACE_MAP_UNKNOWN_FIELDS": "{where}: unknown fields {fields} (allowed: {allowed})",
    "integrations.doc.trace_issue.TRACE_MAP_NOT_STRING_LIST": "{where}: must be a list of strings",
    "integrations.doc.trace_issue.TRACE_MAP_NOT_STRING": "{where}: must be a string",
    "integrations.doc.trace_issue.more": "and {count} more errors",
    "integrations.doc.trace_issue.unknown": "invalid content",
    "integrations.doc.code.DOC_PREVIOUS_NOT_FOUND": "The previous documentation “{name}” has no catalog.json.",
    "integrations.doc.code.DOC_PREVIOUS_TOO_LARGE": "The catalog of the previous documentation “{name}” is larger than {max_bytes} bytes.",
    "integrations.doc.code.DOC_PREVIOUS_UNREADABLE": "The catalog of the previous documentation “{name}” cannot be read: {error}",
    "integrations.doc.code.DOC_PREVIOUS_NOT_A_CATALOG": "The previous documentation “{name}” is not a util_bbdd catalog.",
    "integrations.doc.code.DOC_PREVIOUS_VERSION_UNSUPPORTED": "The catalog of the previous documentation “{name}” is from a version ({found}) that cannot be read ({supported} is supported).",
    "integrations.doc.code.DOC_PREVIOUS_ENGINE_MISMATCH": "The previous documentation “{name}” is from another engine ({previous}; now {current}): only generations of the same engine are compared.",
    "integrations.bulk.table_not_found": "The table “{table}” does not exist in the target.",
    "integrations.bulk.file_invalid": "{reason}",
    "integrations.sql.engine_unsupported": "Free SQL is not available for {db_type}.",
    "integrations.sql.parse_error": "The SQL could not be parsed; check the syntax.",
    "integrations.sql.single_statement": "Write a single statement (no “;” between several).",
    "integrations.sql.select_only": "Only SELECT queries are allowed (also with WITH or UNION).",
    "integrations.sql.forbidden_node": "The query contains an operation that is not allowed ({node}).",
    "integrations.sql.linked_server": "Tables from another server (four-part names) are not allowed.",
    "integrations.sql.database_link": "Links to another database (“@”) are not allowed.",
    "integrations.sql.invalid_template_param": "Invalid parameter in the template: “{{{field}}}”",
    "integrations.sql.engine_error": "{reason}",
    "integrations.sql.invalid_query_params": "Invalid parameters for the query ({exc_type}).",
}
