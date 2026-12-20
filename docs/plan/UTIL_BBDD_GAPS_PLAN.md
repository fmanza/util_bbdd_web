# Plan de resolución de huecos de util_bbdd

Plan para cerrar los huecos de [UTIL_BBDD_GAPS.md](UTIL_BBDD_GAPS.md) **en util_bbdd** y retirar después los rodeos
de la capa anticorrupción de la web. Va agrupado por tipo de ejecución (incluida la **Carga** bulk). Cada grupo
tiene sus fases, y **cada fase es un commit** en un solo repositorio.

- **Estado**: PLAN + AUDIT_PLAN emitidos (2026-10-25); decisiones D1-D5 resueltas el mismo día (§4). Ola 1 y W-1
  hechas (util_bbdd 4.1.0, web 1.1.0). Ola 2 y W-2 hechas (util_bbdd 4.2.0, web 1.2.0; registro en §6).
  Ola 3 y W-3 hechas (util_bbdd 4.3.0, web 1.3.0; registro en §6). Ola 4 y W-4 hechas (util_bbdd 4.4.0, web
  1.4.0; registro en §6). Ola 5 y W-5 hechas (util_bbdd 4.5.0, web 1.5.0; registro en §6). Ola 6
  y W-6 hechas (util_bbdd 4.6.0, web 1.6.0; registro en §6). Ola 8 (util_bbdd 5.0.0, Grupo 8) planificada el
  2026-10-29 con las decisiones D8-1 a D8-8 aprobadas el mismo día (§4) y hecha en util_bbdd el mismo día (5.0.0, sin
  publicar entonces; registro en §6). Ola 8 y W-8 hechas (util_bbdd 5.0.0, web 1.7.0; registro en §6). Ola 9
  (util_bbdd 5.1.0, Grupo 9: G44) planificada el 2026-10-29 con las decisiones D9-1 a D9-4 aprobadas el mismo día
  (§4) y hecha en util_bbdd el mismo día (5.1.0, publicada antes de W-9.0; registro en §6). Ola 9 y W-9 hechas
  (util_bbdd 5.1.0, web 1.7.1; registro en §6). Ola 10 y W-10 hechas (util_bbdd 5.2.0, web 1.9.0). Ola 11 (G50, G51)
  planificada el 2026-11-06 con D11-1 a D11-8 y hecha el mismo día (util_bbdd 5.4.0, web 1.13.0; registro en §6).
  W-12 y W-13 hechas (util_bbdd 5.6.0 y 5.8.0, web 1.16.0 y 1.18.0). Ola 12 y W-14 hechas (util_bbdd 7.1.0, web
  2.13.0). Ola 13 y W-15 hechas (util_bbdd 7.2.0 y 7.2.1, web 2.14.0 y 2.15.0). Ola 14 y W-16 hechas (util_bbdd
  8.0.0, web 3.0.0). Ola 15 (Grupo 15, sesión `.ai/sessions/2026-12-15-plan-pendientes/`) hecha: util_bbdd 8.0.1
  → web 3.1.2 y util_bbdd 8.1.0 → web 3.2.0 (registro en §6). Con 8.1.0 solo queda abierto G83 (con rodeo en la
  web, 2026-12-17): G16, G69 y G70 son informativos. La 9.0.1 de util_bbdd resuelve G83 (web 3.2.2). Ola 16 (sesión
  `.ai/sessions/2026-12-18-ola15-rendimiento-tipos/` de util_bbdd) hecha: util_bbdd 9.1.0 → web 3.3.0, G84-G89
  (registro en §6). Ola 16 de util_bbdd (sesión `.ai/sessions/2026-12-19-ola16-plan-migracion-tipos/`) hecha:
  util_bbdd 9.2.0 → web 3.4.0, G90-G93 (registro en §6).
- **Base**: util_bbdd `4.0.1` (rama de trabajo) · util_bbdd_web `1.0.0` + cambios sin publicar, que fija
  util_bbdd `4.0.0` (wheel de GitHub Releases, ADR-006).
- **Sesión**: `.ai/sessions/2026-10-25-plan-gaps/`.
  En util_bbdd: `.ai/sessions/2026-10-25-web-gaps-plan/`.

---

## 1. Reglas del plan

1. **La web no parchea util_bbdd** (regla 1 de SHARED). Cada hueco se arregla en util_bbdd, se publica una release
   y solo entonces la web retira su rodeo.
2. **Una fase = un commit = un repositorio.** Prefijos: `U-` para util_bbdd y `W-` para util_bbdd_web. Cada commit
   deja en verde los «Comandos de desarrollo» de su repositorio (en util_bbdd: ruff, mypy, pytest y
   `zensical build --strict` si se toca `docs/`; en la web: backend, contrato OpenAPI y frontend).
3. **Una release de util_bbdd por ola** (MINOR `4.x.0`, con el wheel adjunto en GitHub Releases). La web sube de
   versión **en un commit propio** (`W-x.0`), sin mezclarlo con cambios de código.
4. **SemVer en util_bbdd.** En 4.x solo hay parámetros nuevos opcionales, correcciones y avisos. Los cambios de
   valor por defecto (G30, G35) llevan antes un `FutureWarning` y se cambian en una MAJOR aparte (ola 8, Grupo 8).
   Excepción aprobada: G2 cambia en la 5.0.0 sin aviso previo, porque no es destructivo (D8-1).
5. **Rodeo retirado o mantenido.** Cada fase `W-` dice si el rodeo **se retira** o **se mantiene como defensa en
   profundidad** (los guardianes de seguridad de la web se quedan aunque util_bbdd arregle el hueco).
6. **Compatibilidad con lo ya guardado.** Lo que la web haya escrito con el rodeo (p. ej. `diff.json` formato 1,
   `plan.json` de ADR-008) se sigue leyendo después del cambio.
7. Al cerrar cada fase `W-`, la fila del hueco en `UTIL_BBDD_GAPS.md` pasa a **Resuelto en util_bbdd 4.x.0**.

### Huecos sin trabajo

| # | Motivo |
|---|---|
| G16 | Informativo: `init_command` sigue bloqueado en la web por diseño (`kind=blocked`) |
| G7 | Cerrado (2026-12-16): no es deuda (ADR-003 de util_bbdd); U-C5 descartada. Antes: deuda interna de util_bbdd, fase opcional `U-C5`, sin fase `W-` |

G9 (excepción de `exclude-newer` para asyncpg) se resolvió en la web 1.17.0: el corte de `exclude-newer` lo cubre y
se retiró la excepción.

---

## 2. Grupos y fases

Convención de cada fase: **id** · tipo de commit (Conventional Commits) · huecos · cambio · ficheros principales ·
tests mínimos.

### Grupo 0 — Transversal base (antes que todos los grupos)

Contrato común de progreso y cancelación (G1), que después conecta cada tipo de ejecución, y extras de drivers (G3).

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-0.1 | `feat(progress): contrato de progreso y cancelación cooperativa` | G1 | Paquete público nuevo `util_bbdd.progress` (capa 2, Foundation: solo importa `_core`): `ProgressEvent` (operación, fase, actual, total, mensaje), `ProgressCallback` y `CancellationToken` (`is_cancelled()`); excepción `OperationCancelledError` en la jerarquía. Solo el contrato: nadie lo usa todavía. Se añade a `LAYER` del script de capas y se regenera la figura | `progress/__init__.py` (nuevo), `_core/exceptions.py`, `exceptions.py`, `scripts/gen_arquitectura_capas.py`, `docs/architecture.md`, `docs/api/` + `mkdocs.yml`, `.github/SHARED_INSTRUCTIONS.md` (árbol y submódulos públicos), `docs/guides/api_1_0_migration.md` | Unitarios del token y del evento; `test_protocol_conformance`; `gen_arquitectura_capas.py` sin errores |
| U-0.2 | `chore(deps): extras sqlserver, hsqldb y sqlite-async` | G3 | Extras `sqlserver = ["pymssql>=2.4"]`, `hsqldb = ["jaydebeapi…"]` y `sqlite-async = ["aiosqlite…"]`, con las mismas cotas que ya usa la web | `pyproject.toml`, `docs/` (instalación) | `pip install -e ".[sqlserver,hsqldb,sqlite-async]"` en el CI |

Decisión D1 (aprobada): paquete nuevo `util_bbdd.progress`, separado de `audit` (el progreso no es auditoría). Va en
la capa 2 para que lo puedan importar `analysis`, `comparar`, `migrate`, `bulk` (capa 6), `doc` y `dump` (capa 7) sin
romper la Regla #6. Al ser un submódulo público nuevo, entra en la lista de submódulos con SemVer.

### Grupo D — Documentación (`documentation`)

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-D1 | `fix(doc): ventana de nombre de salida por instancia` | G2 | El caché `_LAST_AUTO_OUTPUT_BY_KEY` pasa de atributo de clase a estado de la instancia (o la clave incluye `directorio_salida`): dos instancias no comparten carpeta. La ventana por defecto se mantiene | `doc/infrastructure/runtime/output_runtime.py`, `doc/database_documentation.py` | Dos instancias en la misma ventana → dos carpetas |
| U-D2 | `fix(doc): un diagrama que falla no aborta el formato` | G39 (a) | Los renderers HTML y Word capturan también `graphviz.CalledProcessError` y `graphviz.ExecutableNotFound` por diagrama: aviso en el resultado y el resto sigue | `doc/infrastructure/renderers/html_generator.py`, `word_generator.py` | Doble de `graphviz` que lanza `CalledProcessError` → documento completo + aviso |
| U-D3 | `feat(analysis): opción orthogonal_edges en los diagramas` | G39 (b) | `orthogonal_edges: bool = True` en `GraphvizRelationshipGraphExt` y en `imprimir` (`splines=ortho` o `polyline`) | `analysis/graphviz_ext.py`, `doc/infrastructure/renderers/shared/print_config_manager.py` | DOT generado con cada valor |
| U-D4 | `fix(doc): validar los estilos de plantilla_word` | G41 | `settings()` comprueba `Title`, `Heading 1`-`3` y `No Spacing` en la plantilla y lanza `DocumentationConfigError` con los que faltan, antes de generar nada | `doc/infrastructure/renderers/shared/print_config_manager.py`, `word_generator.py` | Plantilla sin `Heading 1` → `DocumentationConfigError` y ningún fichero |
| U-D5 | `fix(doc): diagrama de tabla sin relaciones en HTML` | G38 | `pipe_level_graphs_ext` dibuja la tabla sola (como Word) en lugar de descartar el nivel vacío | `analysis/graphviz_ext.py`, `doc/infrastructure/renderers/html_generator.py` | 3 tablas sin FK → 3 diagramas en HTML |
| U-D6 | `fix(metadata): schema explícito en Oracle` | G21 | `MetadataContextResolver` respeta el `schema` pedido en Oracle (`ALL_*` filtrado por `OWNER`, nombre desnormalizado) en lugar de usar siempre el usuario | `managers/_metadata_context.py`, `metadata/oracle/` | Unitarios del resolver; integración Oracle (`-m integration`) |
| U-D7 | `feat(doc,analysis): argumento schema explícito` | G22 | `DatabaseDocumentation(..., schema=None)` y `GraphvizRelationshipGraphExt(..., schema=None)`; si es `None` se mantiene la lectura de `conn_params` | `doc/database_documentation.py`, `analysis/graphviz_ext.py` | SQLite y dobles de manager: el schema llega al `SchemaSnapshot` |
| U-D8 | `feat(doc): plantilla_excel y colores del tema` | G40 | `imprimir["plantilla_excel"]` (libro base, con hoja de portada opcional), colores del tema en lugar de los RGB fijos y `table_style_excel` separado de `table_style` | `doc/infrastructure/renderers/excel_generator.py`, `print_config_manager.py` | Ningún RGB fijo en el libro; la plantilla aporta tema, fuentes y página |
| U-D9 | `feat(doc): progreso y cancelación en generate()` | G1 | `DatabaseDocumentation(..., on_progress=None, cancel_token=None)`: eventos por formato y por tabla; cancelación entre tablas | `doc/database_documentation.py`, `doc/application/use_cases/documentation_orchestrator.py` | Secuencia de eventos; cancelar → `OperationCancelledError` sin ficheros a medias |

| Id | Commit | Huecos | Cambio en la web | Rodeo |
|---|---|---|---|---|
| W-D1 | `fix(backend): documentación con el schema pedido en todos los motores` | G21, G22 | Quitar `with_schema` y el rechazo `invalid_params` de Oracle; pasar `schema=`. El aviso del formulario desaparece | Se retira |
| W-D2 | `docs: plantilla Word validada por util_bbdd 4.1.0` | G41 | **Cambio al ejecutar (2026-10-26)**: se **mantiene** el «regenerar sin plantilla con aviso» (ADR-011, decisión 7). util_bbdd 4.1.0 falla al construir, antes de leer la BD, así que el reintento ya no cuesta una segunda lectura; quitarlo haría fallar ejecuciones que hoy terminan con aviso. W-1.0 ya reconoce el error nuevo. Solo documentación (ADR-011, GAPS) | Se mantiene |
| W-D3 | `fix(backend,frontend): diagramas fallidos sin perder la documentación` | G39 | Quitar el error fatal `graphviz_failed`; mostrar los avisos por diagrama del resultado. Opción «Aristas ortogonales» en el formulario (`orthogonal_edges`) | `docker/dot-wrapper.sh` **se mantiene**: reintenta en polyline en lugar de omitir el diagrama |
| W-D4 | `refactor(backend): plantilla Excel nativa de util_bbdd` | G40 | `excel_template.py` deja de retocar el libro y pasa `plantilla_excel` + `table_style_excel`. Enmienda de ADR-011. El test «ningún color fijo» se queda | Se retira |
| W-D5 | `feat(backend,frontend): progreso real y cancelación de la documentación` | G1 | `on_progress` → eventos SSE del run; cancelar pone el token y, si no termina en N s, se mata el subproceso (ADR-002 enmendado) | Kill del subproceso: se mantiene como último recurso |
| W-D6 | `docs: documentación sin rodeos G2, G38` | G2, G38 | Quitar el aviso de G38 de la guía; `batch_window_seconds=0` y `fichero_salida` explícito **se mantienen** (no cuestan nada). Actualizar GAPS | — |

### Grupo G — Grafo de relaciones (`relationship_graph`)

Reutiliza U-D3 (aristas ortogonales), U-D6/U-D7 (schema) y U-D5 (tabla sola), que salen en la misma release.

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-G1 | `feat(analysis): progreso y cancelación en los grafos` | G1 | `on_progress` / `cancel_token` en `generate_all_tables_graphs_ext` y `generate_graphviz_graph_paginated_ext` (evento por tabla o página) | `analysis/graphviz_ext.py` | Eventos por tabla; cancelación entre tablas |
| W-G1 | `feat(backend,frontend): grafo con schema, aristas ortogonales y progreso` | G1, G21, G22, G39 | Mismo cambio que W-D1/W-D3/W-D5 aplicado a la operación de grafo | Se retira `with_schema` del grafo |

### Grupo C — Comparación de esquemas (`compare`)

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-C1 | `security(comparar): etiquetas configurables sin datos de conexión` | G23 | `compare(..., source_label=None, target_label=None)`. Sin etiqueta, `_build_label` usa `motor [schema]` (sin host, puerto, usuario ni ruta). Los nombres de fichero de los reporters no llevan datos de conexión | `comparar/comparator.py`, `comparar/reporters/` | Ninguna etiqueta ni nombre de fichero contiene host, usuario ni ruta |
| U-C2 | `feat(comparar): SchemaDiff.to_dict/from_dict versionado` | G24 | Serialización estable con `format_version` y *round-trip* exacto | `comparar/models.py` | *Round-trip*; versión desconocida → error claro |
| U-C3 | `security(comparar): Mermaid sin CDN flotante` | G25 | Versión exacta con SRI y `mermaid_src` configurable (URL o fichero local); el script del informe funciona sin Mermaid (pestañas, filtros y búsqueda), con los diagramas como texto | `comparar/reporters/templates/diff_report.html.j2`, reporter HTML | HTML sin red: los controles funcionan; la etiqueta lleva `integrity` |
| U-C4 | `feat(comparar): progreso y cancelación` | G1 | `on_progress` / `cancel_token` en `compare()` (por tipo de objeto y tabla) | `comparar/comparator.py` | Eventos; cancelación |
| U-C5 *(opcional)* | `refactor(comparar): aceptar SchemaSnapshot` | G7 | `compare()` acepta también `SchemaSnapshot` (ADR-003 de util_bbdd) sin quitar `Inspector` | `comparar/comparator.py` | Mismo `SchemaDiff` con `Inspector` y con `SchemaSnapshot` |

| Id | Commit | Huecos | Cambio en la web | Rodeo |
|---|---|---|---|---|
| W-C1 | `refactor(backend): etiquetas de comparación desde util_bbdd` | G23 | Pasar `source_label`/`target_label` = `alias (motor) [schema]`; `relabel` se reduce a nada o se borra | Se retira. Se mantiene el test «ningún host en visor ni informes» |
| W-C2 | `refactor(backend): diff serializado por util_bbdd` | G24 | `SchemaDiff.to_dict()` para escribir; la lectura acepta el formato 1 propio (runs antiguos) y el de util_bbdd. La evolución entre ejecuciones sigue funcionando con runs mezclados | Escritura retirada; lector del formato 1 **se mantiene** |
| W-C3 | `security(backend): Mermaid empaquetado en el informe HTML` | G25 | Pasar `mermaid_src` a un asset propio servido con la CSP del visor (o seguir sin Mermaid). Quitar la sustitución por `mermaid-stub.js` | Se retira el stub |
| W-C4 | `feat(backend,frontend): progreso real de la comparación` | G1 | Como W-D5 | Kill: último recurso |

### Grupo M — Migración DDL (`migrate_plan` / `migrate_apply`)

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-M1 | `feat(migrate): consulta pública de motores de migración` | G4 | `MigrationPlanner.supported_sources()` / `supported_targets()` (o `get_migration_engines()` en `migrate/__init__.py`) que devuelve las constantes | `migrate/planner.py`, `migrate/__init__.py` | Coincide con las constantes privadas |
| U-M2 | `fix(migrate): la FK recibe el tipo de la columna referenciada` | G28 | Después de transformar, cada columna FK toma el tipo destino de la columna que referencia. Si no puede, aviso de nivel `ERROR` | `migrate/transformers/oracle_to_*.py` (o un paso común en `migrate/ir/`) | Oracle `INT` PK + FK → mismo tipo en MariaDB, MySQL, SQL Server y PostgreSQL |
| U-M3 | `feat(migrate): MigrationPlan serializable` | G26 | `MigrationPlan.to_dict()/from_dict()` con `format_version` y `statements_sha256`; `execute()` sobre un plan reconstruido | `migrate/ir/models.py` | *Round-trip*; mismo `emit_statements()` |
| U-M4 | `feat(migrate): check_target y modo seco` | G27 | `MigrationPlan.check_target(connection)` → conflictos (tablas y vistas existentes, vistas inválidas); `execute(..., dry_run=False, stop_on_error=True)` informa de la sentencia que falla (índice y SQL). La atomicidad no es posible en DDL de MySQL/Oracle: se documenta | `migrate/ir/models.py`, `migrate/_audit_events.py` | SQLite/dobles: conflicto detectado; `dry_run` no escribe; fallo → índice |
| U-M5 | `feat(migrate): progreso y cancelación en execute()` | G1 | Evento por sentencia; cancelación entre sentencias | `migrate/ir/models.py` | Eventos; cancelación |

| Id | Commit | Huecos | Cambio en la web | Rodeo |
|---|---|---|---|---|
| W-M1 | `refactor(backend): motores de migración desde la API pública` | G4 | `MIGRATE_SOURCE/TARGET` salen de U-M1; borrar el test que lee las constantes privadas | Se retira |
| W-M2 | `fix(backend): FK con tipos coherentes` | G28 | `fk_mismatches` se queda como comprobación (debería devolver vacío); el bloqueo `fk_blocking` se mantiene para planes antiguos | Se mantiene como defensa |
| W-M3 | `refactor(backend): aplicar el plan revisado sin replanificar` | G26, G27 | Guardar `plan.to_dict()`; al aplicar, `from_dict()` + comprobación del hash (ADR-008 enmendado) y `check_target()` en lugar del conflicto propio. El modo seco obligatorio y la doble confirmación **no cambian**. Los `plan.json` antiguos se replanifican como hasta ahora | Se retira la replanificación; el control de ADR-008 se mantiene |
| W-M4 | `feat(backend,frontend): progreso por sentencia en migrate_apply` | G1 | Como W-D5. La cancelación de la aplicación sigue **desactivada** (DDL a medias) salvo entre sentencias con confirmación | — |

### Grupo V — Volcado de datos (`dump`)

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-V1 | `feat(dump): DumpOrchestrator.plan()` | G29 | `plan()` → `DumpPlan` (`load_order`, `cycles`, tablas sin destino, avisos) sin escribir, con el mismo `topological_sort` que `run()` | `dump/orchestrator.py`, `dump/_fk_graph.py`, `dump/_models.py` | `plan().load_order == run().load_order` |
| U-V2 | `feat(dump): eventos de auditoría durante el volcado` | G6 | `audit_sink` recibe el evento de cada tabla al terminar esa tabla (no todos al final); el evento de cierre se mantiene | `dump/orchestrator.py`, `dump/_audit_events.py` | El sink recibe eventos antes del cierre |
| U-V3 | `fix(dump): registro y restauración de constraints` | G31 | Diario `constraints_journal.json` en `output_dir` antes de desactivar; `restore_constraints(journal)` público e idempotente | `dump/_constraints.py`, `dump/orchestrator.py` | Proceso interrumpido simulado → `restore_constraints` deja todo activo |
| U-V4 | `fix(dump): isolate aparta ORA-00001 en Oracle` | G32 | `on_error="isolate"` trata `ORA-00001` como el resto de duplicados | `dump/orchestrator.py`, `dump/_sql_utils.py` | Unitario con error simulado; integración Oracle |
| U-V5 | `fix(dump): fechas ISO de SQLite al leer` | G33 | Lectura desde SQLite: texto ISO en columnas `DATE`/`DATETIME` → `date`/`datetime` | `dump/_source_reader.py` | SQLite → SQLite con fechas en texto: vuelca |
| U-V6 | `security(dump): mensajes de error sin datos de negocio` | G34 | `error_msg` sin parámetros de SQLAlchemy ni valores de clave (primera línea + enmascarado) | `dump/_models.py`, `dump/orchestrator.py`, `dump/_constraints.py` | Errores simulados de MySQL, MariaDB y SQL Server sin valores |
| U-V7 | `feat(dump): aviso si truncate_target no es explícito` | G30 | `FutureWarning` cuando se construye `DumpConfig` sin `truncate_target` explícito; el cambio de valor por defecto se deja para la 5.0 (ola 8, D4) | `dump/_models.py` | Aviso con el valor por defecto; sin aviso si es explícito |
| U-V8 | `feat(dump): progreso y cancelación cooperativa` | G1 | Evento por tabla y por lote; cancelar entre lotes **restaura constraints e índices** antes de salir | `dump/orchestrator.py` | Cancelar → constraints restauradas y `OperationCancelledError` |

| Id | Commit | Huecos | Cambio en la web | Rodeo |
|---|---|---|---|---|
| W-V1 | `refactor(backend): vista previa del volcado con plan()` | G29 | `build_preview` usa `DumpOrchestrator.plan()`; el test que comparaba el orden replicado se cambia por uno de contrato | Se retira la réplica del orden |
| W-V2 | `feat(backend,frontend): avance por tabla y cancelación del volcado` | G1, G6 | Avance por tabla en vivo; el volcado **pasa a ser cancelable** (cooperativo, con restauración) | Se retira «volcado no cancelable» |
| W-V3 | `fix(backend): restaurar constraints tras un volcado interrumpido` | G31 | Si el run muere (timeout o kill), el worker llama a `restore_constraints(journal)` al detectar el run huérfano; acción manual «Restaurar constraints» para owner | Nuevo control; se quita el aviso de la guía |
| W-V4 | `fix(backend,frontend): quitar los avisos isolate_oracle y sqlite_dates` | G32, G33 | Fuera los avisos de la vista previa; los tests que reproducían los fallos pasan a comprobar que se vuelca | Se retira |
| W-V5 | `security(backend): mensajes del volcado` | G34 | `redact_values` **se mantiene** como defensa; `_engine_message` se simplifica | Se mantiene |

G30: la web ya pasa `truncate_target` explícito y con confirmación «VACIAR». No hace falta fase `W-`.

### Grupo B — Carga bulk (`bulk`)

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-B1 | `fix(bulk): contadores de filas fiables` | G37 | `rows_committed` / `last_operation_rows_committed` = suma de `rowcount` confirmado por lote (insert, update y delete, secuencial y paralelo) | `bulk/_execution/executors.py`, `session.py`, `parallel_loader.py`, `bulk/crud.py` | SQLite: contador == filas reales en las 3 operaciones, con lotes y con paralelo |
| U-B2 | `feat(bulk): ParallelPlan.atomic` | G36 | `ParallelPlan.atomic: bool` (False si hay más de un hilo) documentado; `parallel=ParallelOptions(require_atomic=True)` opcional fuerza un hilo | `bulk/_execution/parallel_planner.py`, `bulk/options.py` | Plan de 1 y de N hilos |
| U-B3 | `feat(bulk): dry_run explícito y aviso de generar_sql` | G35 | `dry_run: bool \| None = None` en `bulk_*_from_df` / `_from_chunks` (equivalente explícito de `generar_sql=True`); `FutureWarning` si no se pasa ninguno de los dos. El cambio de valor por defecto, en la 5.0 | `bulk/crud.py` | Aviso sin argumentos; `dry_run=True` no escribe |
| U-B4 | `feat(bulk): progreso y cancelación por lote` | G1 | Evento por lote; cancelar entre lotes (con rollback del lote en curso en modo secuencial) | `bulk/crud.py`, `bulk/_execution/` | Eventos; cancelación sin filas del lote cancelado |

| Id | Commit | Huecos | Cambio en la web | Rodeo |
|---|---|---|---|---|
| W-B1 | `refactor(backend): resultado de la carga con los contadores de util_bbdd` | G37 | Los contadores son la cifra principal; el recuento antes/después del destino **se mantiene** como verificación (aviso si no coinciden) | Se mantiene como defensa |
| W-B2 | `refactor(backend): atomicidad desde ParallelPlan.atomic` | G36 | `accept_non_atomic` se pide solo si `plan.atomic is False` | Se retira la deducción propia |
| W-B3 | `feat(backend,frontend): progreso por lote y cancelación de la carga` | G1 | Como W-D5 | Kill: último recurso |

G35: la web pasa `generar_sql` explícito (y pasará `dry_run`). No hace falta fase `W-` propia: entra en W-B1.

### Grupo T — Transversal: catálogo, conexiones y explorador

No son tipos de ejecución, pero quedan huecos abiertos en GAPS. Van al final porque no bloquean ninguna operación.

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-T1 | `feat(core): matriz de capacidades y estado de drivers` | G5, G10 | `get_engine_capabilities(db_type)` (async, migración origen/destino, readiness, grafos, volcado, bulk) y `get_driver_status(db_type)` (instalado / ausente por driver) | `core/capabilities.py`, `_drivers/` | Todos los motores; driver ausente simulado |
| U-T2 | `fix(data): drivers obsoletos y driver_info homogéneo` | G8, G14 | Fuera `cx_Oracle`; `driver_info` homogéneo **sin romper**: se añade `default_driver` en todos los motores y la lista de SQL Server se conserva | `data/database_types.json`, `_drivers/_config_loader.py` | Esquema del JSON |
| U-T3 | `feat(data): kind por parámetro de conexión` | G12 | `kind`: `secret`, `path`, `host`, `port`, `plain`, `blocked` en cada `connection_params` | `data/database_types.json`, `connection/params.py` | Todos los parámetros tienen `kind` |
| U-T4 | `fix(connection): conservar los opcionales declarados` | G15 | `build_conn_params` conserva los opcionales declarados en `connection_params` (p. ej. `sslmode`) | `connection/builder.py` | `sslmode` en PostgreSQL sobrevive |
| U-T5 | `security(managers): get_database_info sin secretos` | G11 | `connection_params` con secretos enmascarados (`***`) según `kind` (U-T3) | `managers/sync_mgr.py`, `managers/async_mgr.py` | Ningún secreto en la salida |
| U-T6 | `feat(managers): ping, versión del servidor y schemas` | G13, G17 | `ping()`, `get_server_version()` y `get_schema_names()` (Oracle desnormalizado) en los dos managers | `managers/` | SQLite; dobles para Oracle |
| U-T7 | `security(query): validar todos los parámetros de las queries` | G18 | Todos los parámetros interpolados se validan como identificador o número; opción de *bind* para valores | `query/resolver.py`, `validators/` | Valor con `;` o comillas → rechazo |
| U-T8 | `feat(managers): read_only y max_rows en execute_custom_*` | G19, G20 | `execute_custom_many/one(..., read_only=False, max_rows=None)` con transacción de solo lectura por motor y `fetchmany` | `managers/sync_mgr.py`, `managers/async_mgr.py`, `executors/` | SQLite `PRAGMA query_only`; `max_rows` corta |

| Id | Commit | Huecos | Cambio en la web | Rodeo |
|---|---|---|---|---|
| W-T1 | `refactor(backend): ficha de motor desde get_engine_capabilities` | G5, G8, G10, G14 | `EngineCapabilities`, `OBSOLETE_DRIVERS`, `find_spec` y la elección de la primera opción, desde la API | Se retiran |
| W-T2 | `refactor(backend): clasificación de parámetros desde util_bbdd` | G12, G15 | `param_kind` lee `kind`; `KNOWN_PARAMS` y su test se quedan como alarma de parámetros nuevos; `build_params` sin la mezcla | Se retira la mezcla; la alarma se mantiene |
| W-T3 | `refactor(backend): prueba de conexión y schemas con la API del manager` | G13, G17 | `probe.py` y `metadata.py` usan `ping()`, `get_server_version()` y `get_schema_names()` | Se retira |
| W-T4 | `security(backend): SQL libre con read_only y max_rows` | G18, G19, G20 | Pasar `read_only=True` y `max_rows`. El guardián `sqlglot`, la transacción propia y la validación de parámetros **se mantienen** | Se mantienen como defensa |

G11: la web no usa `get_database_info()`; no hace falta fase `W-`.

### Grupo 8 — util_bbdd 5.0.0: valores por defecto seguros (ola 8)

MAJOR con los cambios de valor por defecto anunciados en 4.x (G30, G35) y G2. Se aprovecha para retirar lo obsoleto
(U-8.6, D8-8) y cerrar los dos huecos abiertos en la ola 6 (G42, G43), que son aditivos. Planificada el 2026-10-29
sobre las firmas de util_bbdd 4.6.0 (`27798df`), leídas en el repositorio origen:

| Hueco | util_bbdd 4.6.0 | Web 1.6.0 |
|---|---|---|
| G30 | `DumpConfig.truncate_target` es el descriptor `_TruncateTargetField`, con `_ImplicitTrue` como valor por defecto. Sin el argumento lanza `FutureWarning` en `__post_init__`; `manage_indexes="all"` exige `truncate_target=True` (`dump/_models.py`) | Lo pasa siempre (`integrations/util_bbdd/dump.py`) |
| G35 | `bulk_{insert,update,delete}_from_df(..., generar_sql=None, ..., dry_run=None)`: `_resolve_generar_sql` da `True` con `FutureWarning` si falta uno de los dos, y `ValueError` si se contradicen. `_from_chunks` siempre ejecuta | `dry_run=True/False` explícito (`bulk.py`) |
| G2 | `_AUTO_OUTPUT_BATCH_WINDOW_SECONDS = 90` y la caché `_LAST_AUTO_OUTPUT_BY_KEY` es de clase (`doc/database_documentation.py`). Sin `FutureWarning`. El nombre tiene resolución de segundos (`%Y%m%d_%H%M%S`) | `fichero_salida` explícito + `batch_window_seconds=0` (`documentation.py`) |
| G42 | `execute_custom_many(sql, params=None, timeout=None, *, read_only=False, max_rows=None) -> list[tuple]`, en el manager síncrono y en el asíncrono. `timeout` es un plazo comprobado en el cliente: no corta la consulta en el servidor | Ejecución propia: `keys()`, `fetchmany(limit + 1)` y `SET LOCAL statement_timeout` en PostgreSQL (`sql.py`) |
| G43 | `get_server_version()` → `metadata_source.server_version()` → `server_version_sql()`. En Oracle, `version` de `product_component_version`, la **misma** SQL con la que `_resolve_dialect` elige `Oracle11Catalog` (`metadata/source.py`, `metadata/oracle/catalog.py`) | `server_version_info` de SQLAlchemy; la de util_bbdd solo sin SQLAlchemy (`probe.py`) |
| U-8.6 | Setter `AuditManager.columnas_auditoria` con `DeprecationWarning` («se retirará en la próxima versión menor», `bulk/audit.py`). `encoding_errors` de MariaDB sin efecto y con `FutureWarning` (`connection/config.py`, `data/database_types.json`, clase `plain`) | `encoding_errors` en `KNOWN_PARAMS`. `validate_params` rechaza un parámetro que el motor no declare (`domain/connections/params.py`) |

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-8.1 | `feat(dump)!: truncate_target=False por defecto` | G30 | `truncate_target: bool = False`; se retiran `_TruncateTargetField`, `_ImplicitTrue` y el `FutureWarning`. Se crea la guía de migración a 5.0 con el antes/después, incluido que `manage_indexes="all"` sin `truncate_target=True` pasa a fallar | `dump/_models.py`, `dump/orchestrator.py` (docstring), `docs/guides/dump_guide.md`, `docs/guides/api_5_0_migration.md` (nuevo) + navegación, `CHANGELOG.md` | `DumpConfig()` sin aviso y con `truncate_target is False`; `run()` sin el argumento no vacía el destino (SQLite → SQLite con filas previas); `manage_indexes="all"` sin `truncate_target=True` → `ValueError` |
| U-8.2 | `feat(bulk)!: bulk_*_from_df ejecuta por defecto` | G35 | Sin `generar_sql` ni `dry_run`, ejecuta y no avisa. `dry_run` es el nombre preferido; `generar_sql` se queda como alias sin aviso (D8-2) y se mantiene el `ValueError` si se contradicen | `bulk/crud.py`, guía de bulk, `api_5_0_migration.md`, `CHANGELOG.md` | Sin argumentos inserta, actualiza y borra (SQLite) sin `FutureWarning`; `dry_run=True` escribe el SQL en `path_sql` y no toca la BD; `generar_sql=True, dry_run=False` → `ValueError` |
| U-8.3 | `feat(doc)!: sin ventana de agrupación por defecto` | G2 | Ventana por defecto `0`. Con ventana `0` no se consulta la caché y el nombre automático es único aunque dos generaciones caigan en el mismo segundo (sufijo). Con una ventana explícita, todo sigue igual | `doc/database_documentation.py`, `doc/infrastructure/runtime/output_runtime.py`, `api_5_0_migration.md`, `CHANGELOG.md` | Dos generaciones sin `fichero_salida` en el mismo segundo (`current_time` inyectado) → dos carpetas; `batch_window_seconds=90` explícito → una |
| U-8.4 | `feat(managers): columnas y timeout en servidor en el SQL personalizado` | G42 | Método nuevo `execute_custom_result(sql, params=None, timeout=None, *, read_only=False, max_rows=None) -> CustomQueryResult` (dataclass congelada: `columns: tuple[str, ...]`, `rows: Rows`), en el manager síncrono y en el asíncrono (D8-3; nombre definitivo en la fase). Con `read_only=True` y `timeout`, PostgreSQL aplica `SET LOCAL statement_timeout` (D8-4). `execute_custom_many/one` no cambian | `managers/sync_mgr.py`, `managers/async_mgr.py`, `executors/sync_query_executor.py`, `executors/async_query_executor.py`, `results/` (tipo nuevo), `__init__.py` (exportación), `CHANGELOG.md` | Cabeceras con 0 filas; `SELECT 1 AS a, 2 AS a` → `("a", "a")`; `max_rows` corta; `read_only=True` bloquea un `DELETE` (SQLite); `statement_timeout` corta en el servidor (`-m integration`, PostgreSQL) |
| U-8.5 | `fix(managers): versión completa del servidor` | G43 | En Oracle, `get_server_version()` lee `VERSION_FULL` y, si la columna no existe, `VERSION`, con una SQL **distinta** de la que usa `_resolve_dialect`. Método nuevo `get_server_version_info() -> tuple[int, ...] \| None`, con los números del principio y sin sufijos de distribución, en los dos managers (D8-6) | `metadata/contracts.py`, `metadata/oracle/catalog.py`, `metadata/source.py`, `managers/sync_mgr.py`, `managers/async_mgr.py`, `CHANGELOG.md` | Doble de Oracle 23ai → versión completa; doble de 11g sin `VERSION_FULL` → `VERSION`, sin dejar de elegir `Oracle11Catalog`; `"11.4.2-MariaDB-…"` → `(11, 4, 2)`; banco: igual que `server_version_info` de SQLAlchemy en los 6 motores |
| U-8.6 | `feat(bulk,connection)!: retirar lo obsoleto` | — (D8-8) | Fuera el setter `AuditManager.columnas_auditoria` y el parámetro `encoding_errors` de MariaDB (campo de `MariaDBConnectionConfig`, validación, `FutureWarning`, entrada y clase de `database_types.json`) | `bulk/audit.py`, `connection/config.py`, `data/database_types.json`, `api_5_0_migration.md`, `CHANGELOG.md` | Asignar `columnas_auditoria` → `AttributeError`; `build_conn_params("mariadb", {…, "encoding_errors": "replace"})` sin la clave y sin aviso; esquema del JSON y `param_kinds` sin `encoding_errors` |

| Id | Commit | Huecos | Cambio en la web | Rodeo | Tests |
|---|---|---|---|---|---|
| W-8.0 | `chore(backend): util_bbdd 5.0.0` | G2, G30, G35 | Fija la versión 5.0.0 y el lock (ADR-006, paso 4); `test_health` espera 5.0.0. Sin cambios de código | Los valores explícitos (`truncate_target`, `dry_run`, `fichero_salida`, `batch_window_seconds=0`) **se mantienen**: no cuestan nada | Suite completa con `-W error::FutureWarning -W error::DeprecationWarning` |
| W-8.1 | `fix(backend): conexiones MariaDB sin encoding_errors` | — (U-8.6) | Migración Alembic que quita `encoding_errors` de los `params` guardados de las conexiones MariaDB (nunca tuvo efecto); fuera de `KNOWN_PARAMS` | — | Migración sobre una BD con una conexión MariaDB que lo tiene: desaparece y la conexión se edita sin `ConnectionParamsError`; `downgrade` sin error |
| W-8.2 | `refactor(backend): consola SQL con execute_custom_result` | G42 | `_run_read_only` pasa a `execute_custom_result(read_only=True, max_rows=limit + 1, timeout=)`; fuera `_READ_ONLY_STATEMENTS` y la transacción propia (D8-5). El mensaje de error sale de `__cause__` con el mismo `_engine_message`. Contrato HTTP sin cambios | Se retira la transacción propia. **Se mantienen** el guardián `sqlglot`, `PARAM_VALUE` y el timeout del subproceso | El test de contrato G42 se invierte (columnas, también con 0 filas y repetidas); banco del explorador: mismas columnas y filas que antes en los 6 motores, y la escritura la bloquea el motor con el guardián desactivado en el test |
| W-8.3 | `refactor(backend): versión del servidor desde util_bbdd` | G43 | `_server_version` usa `get_server_version_info()` en todos los motores, también HSQLDB; fuera `_sqlalchemy_version`. `MAX_SERVER_VERSION` se mantiene. Contrato HTTP sin cambios | Se retira | Unitario con dobles; banco: Oracle `23.26.3.0.0`, y MariaDB y PostgreSQL con la misma versión que en la 1.6.0 |
| W-8.4 | `docs: valores por defecto seguros de util_bbdd 5.0` | G2, G30, G35 | Docstrings de `dump.py`, `bulk.py` y `documentation.py` (ya no son «`True` por defecto»); GAPS G2, G30 y G35 **resueltos en util_bbdd 5.0.0** | — | `zensical build --strict` |

Orden: U-8.1, U-8.2, U-8.3 y U-8.6 son independientes; U-8.4 va antes que U-8.5 porque tocan los mismos managers.
W-8.1 va justo después de W-8.0, porque el cambio de versión deja sin editar las conexiones MariaDB con
`encoding_errors`, y no hay release de la web entre las dos.

### Grupo 9 — util_bbdd 5.1.0: `NUMBER` de Oracle sin pasar por `float` (ola 9)

G44 lo destapó W-8.2: `execute_custom_*` usa la conexión del driver y oracledb devuelve un `NUMBER` con escala (o sin
restricción y no entero) como `float`. Planificada el 2026-10-29 sobre util_bbdd 5.0.0 (`f495b21`, repo origen) y
oracledb 26.0.1 (wheel de la web):

| Pieza | Estado verificado |
|---|---|
| util_bbdd 5.0.0 | Ningún `outputtypehandler` ni `fetch_decimals`. Los cursores de las consultas salen de dos sitios en `executors/sync_query_executor.py` (queries nombradas y `_execute_custom`) y de uno en `executors/async_query_executor.py` (`_get_cursor`). El ejecutor no siempre sabe el motor (`db_type` solo llega con `read_only`), pero detecta el driver por el módulo de la conexión (`_is_mariadb_connection`) |
| oracledb 26.0.1 | `Cursor.outputtypehandler` y `FetchInfo.precision`/`scale` |
| Banco (Oracle 23ai) | Con un `outputtypehandler` en el cursor: `NUMBER(38,3)` → `Decimal('12345678901234567.891')` (hoy `1.2345678901234568e+16`); `1.5` y `-0.5` (precisión 0, escala -127) → `Decimal`; `7`, `NUMBER(10)`, `INTEGER`, `COUNT(*)`, `1e30` y un entero de 30 dígitos → `int`; `FLOAT` (126, -127) y `BINARY_DOUBLE` → `float`; `NULL` → `None`. Es lo que daba la consola con SQLAlchemy en la web 1.6.0 |

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-9.1 | `fix(executors): NUMBER de Oracle sin pasar por float` | G44 | Módulo privado `executors/_oracle_numbers.py` con `oracle_output_type_handler(cursor, metadata)`: para `DB_TYPE_NUMBER`, con escala > 0 se lee como texto y se convierte a `Decimal`; sin restricción (precisión 0 y escala 0 o -127, también `None`), `int` si es entero y `Decimal` si no. `FLOAT`, `BINARY_*` y el resto no cambian. Se pone **solo en los cursores** de las consultas personalizadas y nombradas cuando la conexión es de oracledb; ni la conexión ni `oracledb.defaults` cambian, así que el catálogo no se ve afectado. Asíncrono solo si `AsyncCursor` lo admite (D9-2) | `executors/_oracle_numbers.py` (nuevo), `executors/sync_query_executor.py`, `executors/async_query_executor.py`, `CHANGELOG.md` (nota del cambio de tipo, D9-1), `docs/guides/api_5_0_migration.md` y la guía de consultas | Unitario del conversor con `FetchInfo` simulados (escala > 0, sin restricción entero y no entero, `FLOAT`, binario, `NULL`); doble de conexión oracledb: el cursor recibe el conversor y con otro driver no; integración Oracle síncrona **y asíncrona**: la tabla de arriba con `execute_custom_result`, `execute_custom_many` y `execute_query_many`; el snapshot de Oracle no cambia |

| Id | Commit | Huecos | Cambio en la web | Rodeo | Tests |
|---|---|---|---|---|---|
| W-9.0 | `chore(backend): util_bbdd 5.1.0` | — | Pin 5.1.0 y lock con uv 0.12.22; tests de versión. Sin cambios de código | — | Suite completa |
| W-9.1 | `refactor(backend): NUMBER de Oracle desde util_bbdd` | G44 | Fuera `_prepare_driver` (`fetch_decimals`) y `_oracle_number` de `sql.py`, sus llamadas y su unitario; docstring y guía del explorador. GAPS: G44 **resuelto en util_bbdd 5.1.0**. Contrato HTTP sin cambios | Se retira | `test_free_select_oracle_numbers_keep_precision` del banco sin cambios, más `FLOAT` → número (hoy sale como texto); test de que la web ya no toca `oracledb.defaults` |

Orden: W-9.1 justo después de W-9.0, sin release de la web entre las dos (con las dos conversiones a la vez el
resultado es el mismo: R9-6).

### Grupo 10 — util_bbdd 5.2.0: huecos abiertos tras la web 1.8.0 (ola 10)

G45 y G46 salieron con Mermaid 12 en la web 1.8.0; G47 y G48, con volcados y cargas reales (Oracle → MariaDB con un
ciclo de 8 tablas; CSV con `DATETIME` en MariaDB). Planificada el 2026-10-30 sobre util_bbdd 5.1.0 (`d7972dc`, repo
origen):

| Hueco | Estado verificado |
|---|---|
| G45 | `comparar/reporters/html_reporter.py:30-34`: `MERMAID_VERSION = "10.9.8"`, URL de jsDelivr y SRI. La plantilla `diff_report.html.j2` usa `mermaid.initialize({startOnLoad: false})` y `mermaid.run({nodes, suppressErrors})` |
| G46 | `comparar/reporters/_base.py:105`: `escape_mermaid_label` solo sustituye `"`, `[` y `]`. El Markdown construye además los ids de nodo con el mismo escape (`markdown_reporter.py:116-132`) |
| G47 | `dump/_fk_graph.py:155`: `bfs_component` recorre `adj[node]` (un `set`); reproducido con un grafo en estrella de 4 tablas y `PYTHONHASHSEED` 1-6 (órdenes distintos) |
| G48 | `bulk/_support/sql_helpers.py`: `_LiteralTemplate` decide el renderizador **por columna** (`String()` solo para JSON, P-20). `literal(str, Date/DateTime/Time)` con `literal_binds` da `CompileError` en SQLite, PostgreSQL, SQL Server, Oracle y MySQL/MariaDB |

| Id | Commit | Huecos | Cambio | Ficheros | Tests |
|---|---|---|---|---|---|
| U-10.1 | `fix(bulk): fechas en texto en el SQL del modo seco` | G48 | Un valor `str` en una columna `Date`/`DateTime`/`Time` se escribe como literal `String()`, **decidido por valor**, en VALUES, SET y WHERE, tanto en `_LiteralTemplate` como en el camino anterior. Los objetos fecha, igual que hoy. Ni se convierte ni se interpreta el formato: el SQL lleva el texto que la BD recibiría al ejecutar | `bulk/_support/sql_helpers.py`, `CHANGELOG.md` | Por dialecto (SQLite, PostgreSQL, SQL Server, Oracle, MySQL/MariaDB): insert, update y delete con fecha en texto y con objeto fecha en `dry_run`; la ejecución (`dry_run=False`) no cambia |
| U-10.2 | `fix(dump): ciclos de FK en orden estable` | G47 | `bfs_component` recorre `sorted(adj[node])` | `dump/_fk_graph.py`, `CHANGELOG.md` | Estrella de 4 tablas en subprocesos con varias `PYTHONHASHSEED`: el mismo `cycles`; los tests de `plan()`/`run()` sin cambios |
| U-10.3 | `fix(comparar): etiquetas e ids de Mermaid sin saltos de línea` | G46 | `escape_mermaid_label`: `\r`, `\n` y caracteres de control → espacio, y `%%` neutralizado. Ids de nodo del Markdown solo `[A-Za-z0-9_]` (el resto `_`, con sufijo si dos coinciden) | `comparar/reporters/_base.py`, `comparar/reporters/markdown_reporter.py`, `CHANGELOG.md` | Nombres con `\n%%{init: …}%%`, `-->` y `;`: el diagrama no gana sentencias ni directivas; snapshot del HTML y del Markdown |
| U-10.4 | `chore(comparar): Mermaid 12 por defecto` | G45 | `MERMAID_VERSION` 12.x y su SRI calculado sobre `dist/mermaid.min.js` del tarball de npm; plantilla comprobada con 12 (`initialize`, `run`). Si no es compatible, la fase sale de la ola (D10-4) | `comparar/reporters/html_reporter.py`, plantilla si hace falta, `CHANGELOG.md` | Constante y SRI contra el fichero; prueba manual del HTML con red |

| Id | Commit | Huecos | Cambio en la web | Rodeo | Tests |
|---|---|---|---|---|---|
| W-10.0 | `chore(backend): util_bbdd 5.2.0` | — | Pin 5.2.0, URL del wheel y lock; excepción justificada de `exclude-newer` para util_bbdd si la release tiene menos de 2 semanas. Sin cambios de código | — | Suite completa |
| W-10.1 | `test(backend): carga con fechas en texto` | G48 | Test: la vista previa de un CSV con `DATETIME` y `DATE` en texto (SQLite) genera `carga_insert.sql` con los valores; nota en `carga.md` (en Oracle, el literal depende de `NLS_DATE_FORMAT`, R10-2). GAPS: G48 **resuelto en util_bbdd 5.2.0** | No hay (D10-3) | El test nuevo; suite de carga |
| W-10.2 | `docs: G45-G47 resueltos en util_bbdd 5.2.0` | G45, G46, G47 | GAPS y comentarios de `dump.py` (`structure_hash`) y de `mermaid.ts` | **Se mantienen** (D10-2): `stripMermaidConfig` y los ciclos ordenados en la huella | `zensical build --strict` |

Orden: las fases `U-10.x` son independientes. W-10.1 y W-10.2 van después de W-10.0, en cualquier orden; luego
`release: v1.9.0` (D10-5).

---

### Grupo 11 — util_bbdd 5.4.0: salida Markdown para la web 1.12.0 (ola 11)

G50 y G51 salieron con las tarjetas por formato y el visor Markdown de la web 1.12.0. Planificada el 2026-11-06 sobre
util_bbdd 5.3.0 (`2841111d`, repo origen) y la web 1.12.0 (`39cf285`); detalle, estado verificado y contrato HTTP en
la sesión `.ai/sessions/2026-11-06-gaps-g50-g51/` (`PLAN.md` y `AUDIT_PLAN.md`).

| Id | Commit | Huecos | Cambio | Tests |
|---|---|---|---|---|
| U-11.1 | `feat(doc): Mermaid del sitio Markdown referenciado sin copiarlo` | G50 | `imprimir["markdown"]["mermaid_js_ref"]`: ruta relativa a `docs/` (sin `..` ni raíz) o URL `https://`, escrita en `extra_javascript` sin copiar; con ruta relativa, `theme.font: false`. Excluyente con `mermaid_js` | `mkdocs.yml`, nada copiado ni en `files`, rechazos de rutas y esquemas; `zensical build --strict` con y sin el fichero (AUDIT T3, T4) |
| U-11.2 | `feat(doc): índice de páginas en manifest.json` | G51 | `manifest.json` `format_version` 2 con `pages`: `path`, `title` (texto plano), `section`, `role`, `letter`, `id`/`kind` del catálogo; determinista; se sigue leyendo un v1 | `pages` ↔ `.md` escritos, títulos sin escapes, ids = `catalog.json`, determinismo, limpieza sobre un v1 |

| Id | Commit | Huecos | Cambio en la web | Rodeo | Tests |
|---|---|---|---|---|---|
| W-11.0 | `chore(backend): util_bbdd 5.4.0` | — | Pin, URL del wheel y lock | — | Suite completa |
| W-11.1 | `feat(backend): Mermaid de la documentación Markdown fuera de cada ejecución` | G50 | El job pasa `mermaid_js_ref` y anota `markdown_mermaid` en `run.json`; `zip_stream` con entradas extra; el ZIP Markdown y el completo añaden `UBW_MERMAID_JS` (sin duplicar la copia de ejecuciones antiguas; si falta, `X-UBW-Warning`) | Se retira la copia (D11-4: las antiguas se quedan) | ZIP con el fichero, sin duplicados, fichero ausente, tamaño del run |
| W-11.2 | `feat(backend,frontend): árbol del visor Markdown desde el índice de páginas` | G51 | `GET /runs/{id}/markdown-pages` (`source` `manifest` o `paths`); árbol con títulos y búsqueda por nombre real | La deducción por rutas **se mantiene** para ejecuciones 5.3.0 (D11-8) | Índice v2, v1, corrupto, rutas no registradas, permisos; contrato `pages` ↔ ficheros |
| W-11.3 | `docs: G50 y G51 resueltos en util_bbdd 5.4.0` | G50, G51 | GAPS, guía, ADR-007, ROADMAP | — | `zensical build --strict` |

Orden: U-11.1 y U-11.2 independientes → `release: v5.4.0`. En la web, W-11.0 → (W-11.1, W-11.2) → W-11.3 →
`release: v1.13.0` (D11-7).

### Grupo 13 — util_bbdd 7.2.0: rendimiento de la carga bulk (ola 13)

Salió de medir por fases la carga de la web 2.13.2 con util_bbdd 7.1.0 en los 5 motores del bench (sesión
`.ai/sessions/2026-12-11-rendimiento-carga/`, `PLAN.md`). La web 2.14.0 ya hizo lo que no necesita la librería.
MINOR: solo parámetros opcionales y mejoras internas. Las fases «a medir» solo se hacen si el banco de util_bbdd
(`scripts/bench_bulk.py`, 1M filas) da al menos un 15 %. Hecha: util_bbdd 7.2.0 y 7.2.1, web 2.14.0 y 2.15.0
(W-15.0 a W-15.2); U-13.4 cerrada sin cambio (abajo).

| Id | Commit | Huecos | Cambio | Tests |
|---|---|---|---|---|
| U-13.1 | `perf(bulk): recuento de coincidencias por PK con una consulta por motor` | G73 | `count_matches` por bloques con `= ANY`/`unnest`, OPENJSON o `IN` de filas; el resto como ahora | Mismo recuento que hoy en los 7 motores (PK simple y compuesta, nulos, claves repetidas); banco antes/después |
| U-13.2 | `feat(bulk): estrategia del UPDATE en la vista previa` | G72 | `BulkPreview.update_strategy` y su motivo, comprobando los privilegios sin escribir | Con y sin `TEMP` / `CREATE TEMPORARY TABLES`; motores sin tabla temporal |
| U-13.3 | `feat(bulk): índices secundarios desactivados en la carga por bloques` | G71 | `bulk_insert_from_chunks(disable_indexes=…)` y resultado por índice | Índices restaurados tras éxito, error y cancelación; Oracle `UNUSABLE` reconstruido; banco |
| U-13.4 | `perf(bulk): UPDATE y DELETE por conjuntos en Oracle` | G74 | Tabla temporal global + `MERGE` / `DELETE … IN (SELECT …)`. **Cerrada (2026-12-16), medida sin cambio**: ninguna variante llega al 30 % de mejora (B2 del Grupo 15) | Mismos resultados y rechazos; banco con y sin índices |
| U-13.5 | `perf(bulk): COPY con override_identity en PostgreSQL` | G75 | COPY también con columnas identity | Identity `ALWAYS` y `BY DEFAULT`; banco |
| U-13.6 | `perf(bulk): UPDATE de SQL Server con tabla temporal` | G76 | `#tmp` + `UPDATE … FROM` | Mismos resultados con pymssql y pyodbc; banco |

| Id | Commit | Huecos | Cambio en la web | Rodeo | Tests |
|---|---|---|---|---|---|
| W-15.0 | `chore(backend): util_bbdd 7.2.1` | G76 | Pin, URL del wheel y lock (7.2.1: 7.2.0 + volcado a PostgreSQL con identity `GENERATED ALWAYS`); el aviso `sqlserver_pymssql` solo en el INSERT | — | Suite completa |
| W-15.1 | `feat: aviso de UPDATE fila a fila en la vista previa de la carga` | G72 | Código `update_row_by_row` en `performance_hints` | — | Vista previa con y sin el privilegio (bench) |
| W-15.2 | `feat: desactivar los índices secundarios durante la carga` | G71 | Opción de INSERT con aviso por motor en la vista previa (bloqueo de la tabla; en Oracle, DDL que confirma e índices `UNUSABLE` si se mata el subproceso) y resultado por índice; enmienda de ADR-010 (regla 6) | — | Bench en los 5 motores; cancelación |

G73-G76 no cambian la web: llegan con W-15.0. Orden: U-13.1 a U-13.3, después las «a medir» → `release: v7.2.0`.
W-15.0 → W-15.1 → W-15.2 con su propio AUDIT_PLAN (DDL en el destino).

### Grupo 14 — util_bbdd 8.0.0: parámetros de conexión y readiness (ola 14)

Sesión `.ai/sessions/2026-12-12-parametros-readiness/` (`PLAN.md`, decisiones D16-1 a D16-8 aprobadas el 2026-12-12).
MAJOR: nombres de parámetros nuevos, sin alias en tiempo de ejecución (`CONNECTION_PARAM_RENAMED` y
`migrate_conn_params`). util_bbdd 8.0.0 publicada (2026-12-15); en la web, W-16.0 a W-16.4 hechas en
`feat/util-bbdd-8` (sesión `2026-12-15-util-bbdd-8`) y publicadas en la web 3.0.0.

| Id | Commit | Huecos | Cambio |
|---|---|---|---|
| U-14.1 | `feat(connection)!: catálogo tipado de parámetros por motor` | G78 | `get_connection_spec(db_type, locale)`: grupos, etiquetas y ayuda es/en, unidades, rangos, reglas y `validate()` |
| U-14.2 | `feat(connection)!: vocabulario común de parámetros y migrate_conn_params` | G77, G79 | Nombres canónicos, retirada de alias y parámetros sin efecto, `migrate_conn_params` |
| U-14.3 | `feat(connection): readiness en el idioma pedido y error_code` | G80 | `locale` en `get_engine_readiness`/`assess`; `error_code` |
| U-14.4 | `feat(connection): categorías, propósitos y comprobaciones de escritura del readiness` | G81 | `category`, `purposes` y comprobaciones de solo lectura por motor |
| U-14.5 | `feat(connection): readiness_catalog` | G82 | Catálogo estático de comprobaciones |
| U-14.6 | `docs: guía de migración a 8.0.0 (parámetros de conexión)` | — | Guía, CHANGELOG, `zensical.toml` |

| Id | Commit | Huecos | Cambio en la web |
|---|---|---|---|
| W-16.0 | `chore(backend)!: util_bbdd 8.0.0` | — | Pin, wheel, lock; `catalog.py` sobre `get_connection_spec` |
| W-16.1 | `feat(backend)!: parámetros de conexión con el vocabulario de util_bbdd 8` | G77–G79 | Migración Alembic de `connections.params` (mapa congelado, comparado con `migrate_conn_params`); `/engines` con grupos, etiquetas y reglas |
| W-16.2 | `feat(frontend): formulario de conexión por grupos` | G78 | Grupos, `one_of`, `applies_when`, unidades |
| W-16.3 | `feat: readiness en el idioma del usuario, por categorías y propósito` | G80–G82 | Readiness localizado y filtrado; «Preparar la base de datos» en la ficha del motor |
| W-16.4 | `docs: conexiones y preparación de la base de datos por motor` | — | Guías, ayuda es/en, ADR-004 |

Orden: U-14.1 → U-14.2 → (U-14.3, U-14.4) → U-14.5 → U-14.6 → `release: v8.0.0`. En la web, W-16.0 a W-16.4 →
`release: v3.0.0` (API HTTP incompatible).

### Grupo 15 — util_bbdd 8.0.1 y 8.1.0: pendientes tras la web 3.1.0 (ola 15)

Sesión `.ai/sessions/2026-12-15-plan-pendientes/` (PLAN + AUDIT_PLAN, GO_CONDICIONAL; D-P1 a D-P9). Bloques:

| Bloque | Repositorio | Huecos | Resultado |
|---|---|---|---|
| B0 | web | — | 3.1.0 verificada; corrección de las filas borradas sin recuento → web 3.1.1 |
| B1 | web | G7 | util_bbdd 8.0.1 (`migrate_conn_params` pone `thick` con `oracle_client_path` y sin modo) y G7 cerrado → web 3.1.2 |
| B2 | util_bbdd | G73, G74 | Spike de Oracle: recuento con PK simple por colección `SYS.ODCI*LIST` (−97 % en Oracle 23, −94 % en 11); G74 cerrado medido, sin cambio |
| B3 | util_bbdd | — | UPDATE paralelo de SQL Server con OPENJSON desde 200 000 filas (antes 1 000 000) |
| B4 | util_bbdd | G77 | Banco completo (MariaDB con CA propia, HSQLDB, Oracle TCPS) y `tls_ca` de Oracle en modo thin (D14-8) |
| B6 | util_bbdd | G77 | `query_timeout` y `lock_timeout` en MySQL y MariaDB (D-P5; revoca D14-4) |
| B5 | los dos | G73, G77 | util_bbdd 8.1.0 publicada y web 3.2.0 con 8.1.0 fijada (sesión `.ai/sessions/2026-12-16-b5-util-bbdd-8.1.0-web-3.2.0/`) |

Orden: B0 y B1 en la web; en util_bbdd, B6 → B2 → B3 → B4 → `release: v8.1.0`; después, web 3.2.0. En la web,
3.2.0 añade `query_timeout` y `lock_timeout` de MySQL/MariaDB (grupo *Tiempos de espera*; el SQL libre del explorador
corta también en el servidor) y `tls_ca` de Oracle (grupo *Cifrado*, solo en modo thin; en thick la API lo rechaza con
422). El recuento de Oracle de G73 y el UPDATE paralelo de SQL Server llegan sin cambios en la web.

## 3. Orden de ejecución simultáneo

Los dos repositorios avanzan **en tubería**: mientras la web adapta la ola *n* (ya publicada), util_bbdd implementa
la ola *n+1*. El único punto de sincronización es la release (tag + wheel) de util_bbdd.

```mermaid
flowchart LR
    subgraph U["util_bbdd"]
        direction LR
        U1["Ola 1<br/>U-0 + U-D + U-G"] --> R1(["v4.1.0"])
        R1 --> U2["Ola 2<br/>U-C"] --> R2(["v4.2.0"])
        R2 --> U3["Ola 3<br/>U-M"] --> R3(["v4.3.0"])
        R3 --> U4["Ola 4<br/>U-V"] --> R4(["v4.4.0"])
        R4 --> U5["Ola 5<br/>U-B"] --> R5(["v4.5.0"])
        R5 --> U6["Ola 6<br/>U-T"] --> R6(["v4.6.0"])
        R6 --> U8["Ola 8<br/>U-8"] --> R8(["v5.0.0"])
        R8 --> U9["Ola 9<br/>U-9"] --> R9(["v5.1.0"])
        R9 --> U10["Ola 10<br/>U-10"] --> R10(["v5.2.0"])
        R10 -.-> U11["Ola 11<br/>U-11"] --> R11(["v5.4.0"])
    end
    subgraph W["util_bbdd_web"]
        direction LR
        W1["W-1.0 + W-D + W-G"] --> W2["W-2.0 + W-C"] --> W3["W-3.0 + W-M"]
        W3 --> W4["W-4.0 + W-V"] --> W5["W-5.0 + W-B"] --> W6["W-6.0 + W-T"]
        W6 --> W8["W-8.0 + W-8"] --> W9["W-9.0 + W-9"] --> W10["W-10.0 + W-10"]
        W10 -.-> W11["W-11.0 + W-11"]
    end
    R1 -.wheel.-> W1
    R2 -.wheel.-> W2
    R3 -.wheel.-> W3
    R4 -.wheel.-> W4
    R5 -.wheel.-> W5
    R6 -.wheel.-> W6
    R8 -.wheel.-> W8
    R9 -.wheel.-> W9
    R10 -.wheel.-> W10
    R11 -.wheel.-> W11
```

| Paso | util_bbdd (commits en orden) | util_bbdd_web (commits en orden) | Sincronización |
|---|---|---|---|
| 0 | — | `docs(plan)`: este plan (commit de esta sesión) | — |
| 1 ✅ | U-0.1 → U-0.2 → U-D1 → U-D2 → U-D3 → U-D4 → U-D5 → U-D6 → U-D7 → U-D8 → U-D9 → U-G1 → **`release: v4.1.0`** (`4b67b05`) | (libre: se puede publicar la 1.1.0 de la web con lo que tiene sin publicar) | Tag `v4.1.0` + wheel y `.sha256` en la release |
| 2 (web ✅) | U-C1 → U-C2 → U-C3 → U-C4 → (U-C5) → **`release: v4.2.0`** | **W-1.0** `chore(backend): util_bbdd 4.1.0` (incluye retirar los drivers propios de G3 si se pasan a extras) → W-D1 → W-D2 → W-D3 → W-D4 → W-D5 → W-G1 → W-D6 → **`release: v1.1.0`** | La web arranca cuando existe el wheel 4.1.0 |
| 3 | U-M1 → U-M2 → U-M3 → U-M4 → U-M5 → **`release: v4.3.0`** | **W-2.0** `chore(backend): util_bbdd 4.2.0` → W-C1 → W-C2 → W-C3 → W-C4 → **`release: v1.2.0`** | Wheel 4.2.0 |
| 4 (web ✅) | U-V1 → U-V2 → U-V3 → U-V4 → U-V5 → U-V6 → U-V7 → U-V8 → **`release: v4.4.0`** | **W-3.0** `chore(backend): util_bbdd 4.3.0` → W-M1 → W-M2 → W-M3 → W-M4 → **`release: v1.3.0`** | Wheel 4.3.0 |
| 5 (web ✅) | U-B1 → U-B2 → U-B3 → U-B4 → **`release: v4.5.0`** | **W-4.0** `chore(backend): util_bbdd 4.4.0` → W-V1 → W-V2 → W-V3 → W-V4 → W-V5 → **`release: v1.4.0`** | Wheel 4.4.0 |
| 6 (web ✅) | U-T1 → U-T2 → U-T3 → U-T4 → U-T5 → U-T6 → U-T7 → U-T8 → **`release: v4.6.0`** | **W-5.0** `chore(backend): util_bbdd 4.5.0` → W-B1 → W-B2 → W-B3 → **`release: v1.5.0`** | Wheel 4.5.0 |
| 7 (web ✅) | — | **W-6.0** `chore(backend): util_bbdd 4.6.0` → W-T1 → W-T2 → W-T3 → W-T4 → **`release: v1.6.0`** | Wheel 4.6.0 |
| 8 (web ✅) | U-8.1 ✅ `d7a8f51` → U-8.2 ✅ `152d6a4` → U-8.3 ✅ `9e25d84` → U-8.4 ✅ `11648d4` → U-8.5 ✅ `7f28ed9` → U-8.6 ✅ `251e51a` → **`release: v5.0.0`** ✅ `f495b21` (guía `api_5_0_migration.md` completa) | **W-8.0** ✅ `e6d6f1e` `chore(backend): util_bbdd 5.0.0` → W-8.1 ✅ `7327e42` → W-8.2 ✅ `314f42e` → W-8.3 ✅ `dbeb07e` → W-8.4 ✅ `55bcf2b` → **`release: v1.7.0`** ✅ (D8-7) | Wheel 5.0.0 |
| 9 (web ✅) | U-9.1 ✅ `6ccca9c` → **`release: v5.1.0`** ✅ `d7972dc` | **W-9.0** ✅ `1bd3801` `chore(backend): util_bbdd 5.1.0` → W-9.1 ✅ `fa13622` → **`release: v1.7.1`** ✅ (D9-3) | Wheel 5.1.0 |
| 10 (web ✅) | U-10.1 ✅ `87e5386` → U-10.2 ✅ `f1c0737` → U-10.3 ✅ `ad9fe85` → U-10.4 ✅ `c3a1d55` → **`release: v5.2.0`** ✅ `30e47bf` | **W-10.0** ✅ `a7d6e1e` `chore(backend): util_bbdd 5.2.0` → W-10.1 ✅ `f86056a` → W-10.2 ✅ `ddbaecc` → **`release: v1.9.0`** ✅ (D10-5) | Wheel 5.2.0 |
| 11 (web ✅) | U-11.1 ✅ `a3025d3c` → U-11.2 ✅ `5b443659` → **`release: v5.4.0`** ✅ `35321259` | **W-11.0** ✅ `9f7e57e` `chore(backend): util_bbdd 5.4.0` → W-11.1 ✅ `ded2592` → W-11.2 ✅ `a56e54c` → W-11.3 ✅ `c9c247a` → **`release: v1.13.0`** ✅ (D11-7) | Wheel 5.4.0 |

Reglas de la tubería:

- **Orden dentro de una ola**: el de la tabla. Las fases `U-` de una ola son independientes salvo U-0.1 (las de
  progreso dependen de ella), U-D3 → U-D5 (mismo fichero), U-D6 → U-D7, U-T3 → U-T5, U-V3 → U-V8 y U-8.4 → U-8.5
  (mismos managers).
- **La web nunca va por delante**: una fase `W-` solo se empieza con su release publicada. Si una release se
  retrasa, la web sigue con la ola anterior o se queda parada; no se adelantan rodeos.
- **Versiones de la web** (D5): cada ola de la web termina con su commit `release: v1.x.0` (`/version-closure`):
  1.1.0 tras W-1 (incluye lo que hoy está «Sin publicar»), 1.2.0 tras W-2 … 1.6.0 tras W-6 y 1.7.0 tras W-8
  (D8-7: util_bbdd sube de MAJOR, pero la API HTTP de la web no cambia), 1.7.1 tras W-9 (D9-3: PATCH, solo
  retira un rodeo) y 1.9.0 tras W-10 (D10-5: MINOR, `[Unreleased]` ya trae funcionalidad nueva).
- **Si una fase `U-` cambia de alcance** al implementarla, se ajusta su `W-` antes de empezarla y se anota aquí.

---

## 4. AUDIT_PLAN

### Riesgos funcionales

| # | Riesgo | Mitigación en el plan |
|---|---|---|
| F1 | Lo guardado con el rodeo (`diff.json` formato 1, `plan.json` de ADR-008) deja de leerse | Regla 6: W-C2 y W-M3 mantienen el lector antiguo; test con un fichero de cada formato |
| F2 | La web aún fija **4.0.0**: la 4.1.0 trae también los cambios de la 4.0.1 | W-1.0 ejecuta la suite completa y el bench de integración antes de las fases de código |
| F3 | Los tests de la web que reproducen fallos de util_bbdd (G33, G4, réplica de G29) fallan al subir de versión | Cada `W-x.0` solo sube la versión: si esos tests se rompen, se marcan en ese commit como `xfail(strict=True)` con el hueco, y la fase `W-` que retira el rodeo los convierte en el test nuevo. Ningún test se borra sin sustituto |
| F4 | Cancelar el volcado o la migración deja el destino a medias | U-V8 restaura constraints antes de salir; W-M4 mantiene la aplicación de DDL no cancelable salvo entre sentencias |
| F5 | El progreso real cambia el formato de los eventos SSE | Se añaden campos (`current`, `total`); los existentes no cambian. Contrato OpenAPI regenerado en cada W- de progreso |

### Riesgos técnicos

| # | Riesgo | Mitigación |
|---|---|---|
| T1 | Cambios de valor por defecto rompen a otros consumidores de util_bbdd (SemVer) | Regla 4: `FutureWarning` en 4.x, cambio solo en 5.0.0 (ola 8, Grupo 8) |
| T2 | G11 (enmascarar `get_database_info`) cambia una salida pública | Se trata como corrección de seguridad (`security:`) en MINOR, con nota en CHANGELOG. **Decisión D2** abajo |
| T3 | G21 y U-M2/U-V4 necesitan Oracle real para verificarse | Unitarios con dobles en el CI + `pytest -m integration` contra el bench antes de la release de la ola |
| T4 | G25: empaquetar Mermaid suma unos 3 MB al wheel | **Decisión D3**: versión fija + SRI + `mermaid_src` configurable (sin empaquetar) |
| T5 | U-D8 (plantilla Excel) es la fase más grande y toca el mismo libro que retoca la web | Va al final de su ola; W-D4 mantiene el test «sin colores fijos» como contrato |
| T6 | El wheel de la release no se adjunta (ADR-006, paso 4) | El paso de sincronización exige wheel + `.sha256` antes de `uv lock` |
| T7 | Cada fase de progreso toca el `runner` de jobs de la web | El adaptador de `on_progress` → eventos se escribe una vez en W-D5 (`backend/app/jobs/context.py`) y las demás lo reutilizan |

### Riesgos de seguridad

| # | Riesgo | Mitigación |
|---|---|---|
| S1 | Retirar un guardián de la web porque util_bbdd «ya lo hace» | Regla 5: G18, G19, G20, G23 (test), G28, G34 y G37 mantienen su control en la web |
| S2 | `restore_constraints` (W-V3) es una acción de escritura nueva | Mismo control que el volcado (ADR-009): `can_write_data` + owner, conexión no `read_only`, auditoría |
| S3 | El diario de constraints (U-V3) contiene nombres de objetos | Se escribe en el `output_dir` del run (workspace, ADR-005), no en `/tmp` |
| S4 | `mermaid_src` (U-C3) abre otra vía de carga de scripts | En la web apunta a un asset propio con la CSP actual; nunca a una URL elegida por el usuario |

### Simplificaciones aplicadas

- G2, G30 y G35 **no tienen fase `W-` de código**: la web ya pasa los valores explícitos y es la opción más segura.
- G7 queda como fase opcional (U-C5) sin efecto en la web. Cerrado (2026-12-16): no es deuda; U-C5 descartada.
- Las fases de progreso de la web reutilizan un único adaptador (T7).
- G14 se resuelve **sin romper** la forma de SQL Server (`default_driver` añadido).

### Decisiones (aprobadas el 2026-10-25)

| # | Decisión | Propuesta |
|---|---|---|
| D1 | Dónde vive el contrato de progreso | **Paquete nuevo `util_bbdd.progress`** (capa 2). Propuesta original: `util_bbdd.audit.progress`; se eligió el paquete propio por separación de responsabilidades, a cambio de regenerar el diagrama de capas en U-0.1 |
| D2 | G11 en MINOR o en MAJOR | **MINOR como `security:`** (4.6.0, nota en CHANGELOG) |
| D3 | Mermaid empaquetado o fijado con SRI | **Versión fija + SRI + `mermaid_src` configurable** |
| D4 | Ola 8 (5.0.0 con defaults seguros) | **Fuera de este plan**: se planifica en otra sesión tras la 4.6.0. Planificada el 2026-10-29 (Grupo 8, decisiones D8-x abajo) |
| D5 | Una release de la web por ola o una al final | **Una MINOR de la web por ola** (1.1.0 … 1.6.0) |

### Veredicto

**GO_CONDICIONAL** — condiciones:

1. ~~Aprobar D1-D5~~ — hecho (2026-10-25).
2. Bench de integración (Oracle, MariaDB, MySQL, PostgreSQL, SQL Server) disponible antes de las releases 4.1.0
   (G21), 4.3.0 (G28) y 4.4.0 (G32).
3. Una release de util_bbdd **no se publica** sin el wheel y su `.sha256` (ADR-006).

### Ola 8 (AUDIT_PLAN del 2026-10-29)

Riesgos propios de la ola 8; los de arriba siguen valiendo (sobre todo T1, S1 y F3).

| # | Riesgo | Mitigación |
|---|---|---|
| F8-1 | Otros consumidores de util_bbdd dependen de `truncate_target=True` o `generar_sql=True` implícitos | MAJOR, `FutureWarning` desde 4.4.0 (G30) y 4.5.0 (G35), y guía `api_5_0_migration.md` con el antes/después |
| F8-2 | Con `truncate_target=False` por defecto, `DumpConfig(manage_indexes="all")` sin el argumento pasa a fallar | En la guía de migración y en el test de U-8.1; el mensaje del `ValueError` no cambia |
| F8-3 | G2 no tuvo `FutureWarning`: es una excepción a la regla 4 | D8-1: no es destructivo (más carpetas, ninguna mezclada); va en la guía de migración |
| F8-4 | Con ventana `0`, dos generaciones en el mismo segundo tendrían el mismo nombre (`%Y%m%d_%H%M%S`) y la misma carpeta, que es el propio G2 | U-8.3 hace el nombre único con ventana `0`. La web no se ve afectada (`fichero_salida`) |
| F8-5 | Las conexiones MariaDB guardadas con `encoding_errors`: un cliente de la API que reenvíe los `params` del GET recibe 422 (`validate_params` rechaza lo no declarado) y la ficha muestra un parámetro que ya no existe. **Corregido al ejecutar W-8.1**: la UI sí las edita, porque el formulario solo envía los parámetros declarados y la clave se pierde al guardar | W-8.1, justo después de W-8.0: migración Alembic que quita la clave (nunca tuvo efecto) |
| T8-1 | Si `server_version_sql` de Oracle pasa a `VERSION_FULL`, se rompe la elección de `Oracle11Catalog` (11g no tiene la columna) | U-8.5 usa otra SQL, con respaldo a `VERSION`; test con 11g simulado |
| T8-2 | Que `VERSION_FULL` exista desde Oracle 18c | **PENDIENTE DE VERIFICAR** en el banco (Oracle 23ai) en U-8.5; el respaldo cubre cualquier versión |
| S8-1 | W-8.2 sustituye la capa 2 de la consola (transacción de solo lectura propia) por la de util_bbdd | Mismas sentencias por motor (`execute_custom_many` 4.6.0). El banco comprueba que el motor bloquea la escritura con el guardián desactivado. `sqlglot`, `PARAM_VALUE` y el timeout del subproceso se quedan (regla 5) |
| S8-2 | Sin `statement_timeout`, una consulta de PostgreSQL sigue en el servidor aunque se mate el subproceso | D8-4: U-8.4 lo aplica. Si U-8.4 no lo trae, W-8.2 no se hace y la web sigue con su ejecución |

Decisiones (aprobadas el 2026-10-29):

| # | Decisión | Aprobado |
|---|---|---|
| D8-1 | G2 sin `FutureWarning` previo | **Cambio directo en 5.0.0** (no es destructivo; guía de migración). Descartada una 4.7.0 con aviso |
| D8-2 | `generar_sql` en 5.0 | **Alias sin aviso**; `dry_run` como nombre preferido. Retirarlo exigiría cambiar `dump/orchestrator.py` y `parallel_loader.py` |
| D8-3 | Forma de G42 | **Método nuevo** `execute_custom_result` → `CustomQueryResult(columns, rows)`, tipado y sin cambiar `execute_custom_many/one` |
| D8-4 | Timeout en el servidor | **Dentro de G42 (U-8.4)**: amplía la petición de G42 en GAPS |
| D8-5 | Transacción propia de la consola | **Se retira en W-8.2**; el guardián, `PARAM_VALUE` y el timeout del subproceso se mantienen |
| D8-6 | G43 | **`VERSION_FULL` con respaldo + `get_server_version_info()`** numérico |
| D8-7 | Versión de la web tras la ola 8 | **1.7.0** (MINOR: sin cambios en la API HTTP) |
| D8-8 | Otras retiradas de la MAJOR | **Dentro del plan, como U-8.6** (setter `columnas_auditoria` y `encoding_errors`), con W-8.1 en la web. Propuesta original: dejarlas a la sesión de util_bbdd |

Veredicto de la ola 8: **GO_CONDICIONAL**. Condiciones:

1. ~~Aprobar D8-1 a D8-8~~ — hecho (2026-10-29).
2. Banco con Oracle 23ai y 11g simulado antes de `v5.0.0` (T8-1, T8-2), y banco del explorador antes de W-8.2 (S8-1).
3. Si U-8.4 sale sin el timeout en el servidor, W-8.2 se queda fuera de la ola (S8-2).

### Ola 9 (AUDIT_PLAN del 2026-10-29)

| # | Riesgo | Mitigación |
|---|---|---|
| R9-1 | Cambia el tipo devuelto para otros consumidores de util_bbdd (`float` → `Decimal` en Oracle): código que lo mezcle con `float` fallaría con `TypeError` | D9-1: corrección de pérdida de datos que deja Oracle como PostgreSQL y MySQL (ya dan `Decimal`); nota en el CHANGELOG y en `api_5_0_migration.md` |
| R9-2 | El conversor podría alcanzar consultas internas que esperan `int`/`float` (catálogo, `server_version`, readiness) | Solo en los cursores de las consultas personalizadas y nombradas, nunca en la conexión; test: el snapshot de Oracle no cambia |
| R9-3 | Que `AsyncCursor` de oracledb admita `outputtypehandler` | **Verificado** en el banco (Oracle 23ai, oracledb 26.0.1) en U-9.1: lo admite, mismo resultado que el síncrono; D9-2 no se aplica |
| R9-4 | Coste de leer `NUMBER` como texto y convertirlo en Python | Solo en columnas con escala o sin restricción y en consultas personalizadas o nombradas; el mismo coste que ya asumía SQLAlchemy |
| R9-5 | Detectar oracledb por el módulo de la conexión | Mismo patrón que `_is_mariadb_connection` (las conexiones de un pool son del mismo módulo); test con un doble |
| R9-6 | Entre W-9.0 y W-9.1 conviven el conversor de util_bbdd y el `fetch_decimals` de la web | Con `fetch_decimals` el conversor recibe el mismo texto y da el mismo `Decimal`; `_oracle_number` deja los enteros como `int`. W-9.1 va justo después, sin release entre medias |

Decisiones (aprobadas el 2026-10-29):

| # | Decisión | Aprobado |
|---|---|---|
| D9-1 | Versión de util_bbdd | **5.1.0 como `fix`**, con nota del cambio de tipo. Descartada una opción `exact_numbers=True` hasta la 6.0 |
| D9-2 | Si el cursor asíncrono no admite el conversor | **Solo síncrono en 5.1.0** y limitación documentada (la web solo usa el síncrono) |
| D9-3 | Versión de la web tras la ola 9 | **1.7.1 (PATCH)**: retira un rodeo; lo visible es que `FLOAT` vuelve a salir como número |
| D9-4 | Documentación | **Grupo 9 en este plan** y fila 9 en §3, en un commit `docs(plan)` |

Veredicto de la ola 9: **GO_CONDICIONAL**. Condiciones:

1. ~~Aprobar D9-1 a D9-4~~ — hecho (2026-10-29).
2. ~~Comprobar R9-3 (cursor asíncrono) en el banco durante U-9.1~~ — hecho (2026-10-29): `AsyncCursor` admite el
   conversor; D9-2 no se aplica.

### Ola 10 (AUDIT_PLAN del 2026-10-30)

| # | Riesgo | Mitigación |
|---|---|---|
| R10-1 | G48: un texto no ISO genera SQL en el modo seco que la BD rechazaría al ejecutar | Es lo mismo que pasa al ejecutar; la vista previa muestra lo que se enviará, no valida los valores |
| R10-2 | G48 en Oracle: `'2026-10-18'` en una columna `DATE` depende de `NLS_DATE_FORMAT`; el SQL descargado puede no servir tal cual en otra sesión | Igual que al ejecutar con parámetros de texto; nota en el docstring de util_bbdd y en `carga.md` |
| R10-3 | G47: cambia el orden visible de los ciclos | Solo presentación; la web ya ordena para la huella, así que no invalida vistas previas |
| R10-4 | G46: ids de nodo nuevos en el Markdown para nombres raros | Solo nombres fuera de `[A-Za-z0-9_ ]`; nota en el CHANGELOG |
| R10-5 | G45: Mermaid 12 puede cambiar la API de la plantilla o el dibujo | U-10.4 lo comprueba antes de cambiar la constante; si falla, D10-4. La web incrusta su Mermaid 12.2.0 y no se ve afectada |
| R10-6 | `exclude-newer` impide fijar una versión de menos de 2 semanas | Excepción justificada en `exclude-newer-package`, como en olas anteriores |

Seguridad: G46 cierra la inyección de directivas (`%%{init}`) en los diagramas de origen (hoy contenida en la web por
`stripMermaidConfig` y el sandbox del informe); G45 deja de cargar por defecto un Mermaid antiguo; G48 no cambia qué
se ejecuta, solo cómo se escribe el SQL del modo seco.

Decisiones (aprobadas el 2026-10-30):

| # | Decisión | Aprobado |
|---|---|---|
| D10-1 | Versión de util_bbdd | **5.2.0 (MINOR)**: G45 cambia la dependencia por defecto del informe; el resto son correcciones sin cambio de API |
| D10-2 | Rodeos de G46 (`stripMermaidConfig`) y G47 (ciclos ordenados en `structure_hash`) | **Se mantienen** como defensa: cubren informes y vistas previas de versiones anteriores |
| D10-3 | Rodeo temporal de G48 en la web (texto ISO → fecha) hasta la 5.2.0 | **No**; rodeo manual: el fichero como Excel con celdas de fecha |
| D10-4 | Si Mermaid 12 no es compatible con la plantilla | U-10.4 sale de la ola y G45 sigue abierto; no se retrasa el resto |
| D10-5 | Versión de la web tras la ola | **1.9.0 (MINOR)**: `[Unreleased]` trae Oracle thick y schema/tabla de la carga desde el catálogo |

Veredicto de la ola 10: **GO_CONDICIONAL**. Condiciones:

1. ~~Aprobar D10-1 a D10-5~~ — hecho (2026-10-30).
2. Las fases `U-10.x` se ejecutan en una sesión de util_bbdd (§5.1); desde la web no se modifica util_bbdd.

---

### Ola 11 (AUDIT_PLAN del 2026-11-06)

Detalle en `.ai/sessions/2026-11-06-gaps-g50-g51/AUDIT_PLAN.md`. Riesgos principales:
el Mermaid del ZIP es el de la imagen al descargar (T1); comportamiento de `zensical`/Material con el fichero
ausente, **pendiente de verificar** en U-11.1 (T3, T4); títulos del índice en texto plano (T5) y no confiables en la
SPA (S3).

| # | Decisión | Estado |
|---|---|---|
| D11-1 | G50: referenciar sin copiar + Mermaid añadido al ZIP por la web | Aprobada (2026-11-06) |
| D11-2 | G51: `pages` en `manifest.json` (`format_version` 2) | Aprobada (2026-11-06) |
| D11-3 | Web: `GET /runs/{id}/markdown-pages` y árbol con títulos; ejecuciones antiguas por rutas | Aprobada (2026-11-06) |
| D11-4 | Copias de `mermaid.min.js` ya guardadas: se dejan | Aprobada (2026-11-06) |
| D11-5 | Sin aviso si el Mermaid del ZIP difiere del de la generación (solo `sha256` en `run.json`) | Aprobada (2026-11-06) |
| D11-6 | util_bbdd 5.4.0 (MINOR) | Aprobada (2026-11-06) |
| D11-7 | Web **1.13.0** (MINOR). Se movió a 1.14.0 por D6 de la sesión `2026-11-06-explorer-runs-lists` y vuelve a 1.13.0 el 2026-11-06: util_bbdd 5.4.0 ya publicada, la ola 11 va primero; esa sesión pasa a 1.14.0 | Aprobada (2026-11-06) |
| D11-8 | Deducción por rutas se mantiene para 5.3.0; la copia de Mermaid se retira | Aprobada (2026-11-06) |

Veredicto de la ola 11: **GO_CONDICIONAL**. Condiciones: ~~aprobar D11-5 a D11-8~~ (hecho, 2026-11-06); U-11.1 resuelve
T3/T4; U-11.2 cumple T5; las fases `U-11.x` en una sesión de util_bbdd; W-11 solo con la release 5.4.0 publicada.

---

## 5. Instrucciones de ejecución

### 5.1 util_bbdd (cada ola)

Desde la raíz de util_bbdd, una sesión por ola, con el prompt `new_feature` (o `hotfix`/`security_review` según el
tipo del commit). Ejemplo de la ola 1:

```text
/new-feature

Objetivo: ola 1 de docs/plan/UTIL_BBDD_GAPS_PLAN.md de util_bbdd_web (fases U-0.1 … U-G1), un commit por fase
Rutas: las de cada fase en el plan
Restricciones: solo parámetros opcionales nuevos; sin cambios de valor por defecto; SemVer MINOR 4.1.0
Fase: IMPLEMENT por fases, con AUDIT_CODE después de cada una
```

Por cada fase:

```bash
python -m ruff format src tests
python -m ruff check src tests
python -m mypy src tests/unit/test_protocol_conformance.py
python -m pytest > build/logs/<fase>_pytest.txt
git add <ficheros de la fase>          # nunca git add -A
git commit -m "<commit de la fase>"
```

Al cerrar la ola:

```bash
python -m pytest -m integration > build/logs/ola<n>_integration.txt   # con el bench levantado
zensical build --strict
python scripts/gen_arquitectura_capas.py      # solo si la ola cambia imports entre paquetes
/version-closure                               # CHANGELOG, pyproject (4.x.0), release: v4.x.0
python -m build
git tag v4.x.0 && git push origin v4.x.0
gh release create v4.x.0 dist/util_bbdd-4.x.0-py3-none-any.whl dist/util_bbdd-4.x.0-py3-none-any.whl.sha256
```

Al terminar cada fase, la fila del hueco en util_bbdd se apunta en su `CHANGELOG.md` con la referencia «util_bbdd_web
GAPS Gnn».

### 5.2 util_bbdd_web (cada ola, cuando el wheel existe)

1. **W-x.0: subir la versión** (ADR-006, paso 4). En `backend/pyproject.toml`, `util_bbdd[...]==4.x.0` y la URL del
   wheel en `[tool.uv.sources]`. Después:

   ```bash
   cd backend
   uv lock --upgrade-package util_bbdd
   uv sync --frozen
   uv run --frozen ruff check . && uv run --frozen mypy && uv run --frozen pytest
   uv run --frozen python scripts/export_openapi.py --check
   git add pyproject.toml uv.lock && git commit -m "chore(backend): util_bbdd 4.x.0"
   ```

2. **Fases W- de la ola**, en orden, con `/new-feature` (o `/refactor` cuando la fase no cambia comportamiento):

   ```text
   /new-feature

   Objetivo: fase W-D1 de docs/plan/UTIL_BBDD_GAPS_PLAN.md
   Rutas: backend/app/integrations/util_bbdd/documentation.py, … (las de la fase)
   Contrato HTTP: <sin cambios | campos nuevos>
   util_bbdd: <firma de 4.x.0 verificada en el wheel>
   Restricciones: un commit; rodeo <se retira | se mantiene> según el plan
   ```

   Antes de cada commit, los «Comandos de desarrollo» completos de SHARED (backend, contrato OpenAPI +
   `npm run gen:api` si cambia la API, y frontend). En el mismo commit se actualizan la fila de `UTIL_BBDD_GAPS.md`
   (**Resuelto en util_bbdd 4.x.0**) y la guía de usuario si cambia lo que se ve.

3. **Cierre de ola** (D5): E2E (`npm run e2e` contra `docker compose up`) y `/version-closure` → `release: v1.x.0`.

### 5.3 Seguimiento

- Marca en la tabla del paso 3 de este documento la fase terminada (✅ y hash corto del commit).
- Cada sesión deja su `TRACEABILITY.md` en `.ai/sessions/` del repositorio donde trabaja, con la sección
  `## Directrices para Futuras IAs`.

---

## 6. Registro de ejecución

### Ola 1 — util_bbdd 4.1.0 (2026-10-26, rama `claude/practical-ride-44fot0`)

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-0.1 | `fb23060` | Contrato en el paquete público `util_bbdd.progress` (D1): `ProgressEvent`, `ProgressCallback`, `CancellationToken`, `ProgressReporter`; `util_bbdd.exceptions.OperationCancelledError` (`cancelled_operation`, `phase`) |
| U-0.2 | `22aaba0` | Extras `sqlserver` (pymssql), `sqlserver-odbc` (pyodbc + aioodbc), `hsqldb`, `sqlite-async`: W-1.0 puede quitar `pymssql` y `aiosqlite` propios de `backend/pyproject.toml` |
| U-D1 | `d8aeaf9` | **Cambio de alcance**: la agrupación de nombres entre instancias es una función documentada; se corrigió la clave (motor, host, puerto, BD) en lugar de pasarla a estado por instancia. La web sigue con `fichero_salida` y `batch_window_seconds=0` (sin cambios) |
| U-D2 | `6c68c69` | `CalledProcessError` de `dot` → `RuntimeError` por diagrama: el documento sigue con un aviso en el lugar del diagrama |
| U-D3 | `0b09bee` | `imprimir["grafo"]["orthogonal_edges"]`; con `False` las aristas son curvas (`splines=true`), no polilíneas. `GraphvizRelationshipGraphExt(orthogonal_edges=)` ya existía |
| U-D4 | `532521c` | `DocumentationConfigError` al construir si faltan `Title`, `Heading 1`-`3` o `No Spacing` |
| U-D5 | `776c749` | `pipe_level_graphs_ext(...)["isolated"]` y grupo «Sin relaciones» en el HTML |
| U-D6 | `6a543fa` | Oracle admite `schema` en `conn_params` (owner de metadatos; no va al driver ni cambia `CURRENT_SCHEMA`). Sin verificar contra un Oracle real |
| U-D7 | `c81d291` | `DatabaseDocumentation(schema=)` y `GraphvizRelationshipGraphExt(schema=)`: W-D1/W-G1 pasan `schema` y quitan `with_schema` |
| U-D8 | `1e0588f` | `imprimir["plantilla_excel"]` + `imprimir["table_style_excel"]`; sin portada (openpyxl no copia hojas entre libros) |
| U-D9 | `6ae2637` | `DatabaseDocumentation(on_progress=, cancel_token=)`: fase `metadata` y, por formato (`word`, `excel`, `html`), `0/N` y un evento por tabla |
| U-G1 | `eb14fb1` | `generate_all_tables_graphs_ext(on_progress=, cancel_token=)`: operación `graph`, fase `tables` |
| release | `4b67b05` | pytest 6452 passed, 596 skipped, 1 fallo previo de pandas 3.1.0 ajeno a la ola; mypy, ruff y `zensical build --strict` limpios; wheel construido y probado en un venv limpio |

Release `v4.1.0` publicada el 2026-10-26 (tag, wheel y `.sha256` comprobados: SHA-256 `706ad06f…3fa1`).

### W-1 — util_bbdd_web con util_bbdd 4.1.0 (2026-10-26, rama `claude/practical-ride-44fot0`)

| Fase | Commit | Notas |
|---|---|---|
| W-1.0 | `60ae275` | Pin 4.1.0 (lock con uv 0.12.22, el de la imagen); `pymssql`/`aiosqlite` por los extras; `word_template_failed` reconoce los mensajes nuevos de la plantilla Word |
| W-D1 | `fec28c6` | `schema=` en documentación **y grafo** (incluye la parte de schema de W-G1); fuera `with_schema` y el aviso de Oracle |
| W-D2 | `8cfd07f` | **Cambio**: se mantiene el reintento sin plantilla (ya no relee la BD); solo documentación |
| W-D3 | `2f31d20` | «Relaciones en ángulo recto» en los dos formularios; `graphviz_failed` y `dot-wrapper.sh` se mantienen como defensa |
| W-D4 | `473890d` | `plantilla_excel`/`table_style_excel`; el reintento sin plantilla cubre Word y Excel |
| W-D5 | `254abff` | `RunProgress` (puente común, T7), cancelación cooperativa y margen de 60 s en el worker (ADR-002 enmendado) |
| W-G1 | `d6cf670` | Progreso y cancelación del grafo de todas las tablas |
| W-D6 | `8bfdce6` | Guía (G38), GAPS G2 y G38 resueltos |
| release | este commit | util_bbdd_web **1.1.0** (D5). Sin `docker compose build` ni `/api/health` (sin Docker en la sesión) |

### Ola 2 — util_bbdd 4.2.0 (2026-10-26, rama `claude/practical-ride-44fot0`)

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-C1 | `22c0282` | Etiqueta por defecto `motor [schema]` sin host, puerto, usuario ni ruta; `compare(source_label=, target_label=)`, que también nombran los ficheros de informe. W-C1 pasa `alias (motor) [schema]` y retira `relabel` |
| U-C2 | `8edbf8e` | `SchemaDiff.to_dict()` (`format="util_bbdd.schema_diff"`, `format_version=1`) y `from_dict()` con `SchemaDiffValidationError`. W-C2 escribe con `to_dict()` y mantiene el lector del formato 1 propio |
| U-C3 | `3bbd60e` | `mermaid@10.9.8` con SRI; el script del informe funciona sin Mermaid; `mermaid_src` (URL http(s)/relativa, `Path` incrustado o `None`). **Afecta a W-2.0**: la etiqueta lleva `integrity`/`crossorigin` y la regex del sustituto de la web dejó de reconocerla |
| U-C4 | `60e3c5f` | `compare(on_progress=, cancel_token=)`: operación `compare`, fases `metadata` (0-2 de 2), `tables` (por tabla), `views`, `routines` |
| U-C5 | — | Opcional (G7); no se hace en esta ola. Cerrado (2026-12-16): no es deuda; U-C5 descartada |
| release | `5f7e0c1` | pytest 6478 passed, 596 skipped; mypy, ruff y `zensical build --strict` limpios; wheel probado en un venv limpio |

Release `v4.2.0` publicada el 2026-10-26 (tag, wheel y `.sha256` comprobados: SHA-256 `5357688d…529f`).

### W-2 — util_bbdd_web con util_bbdd 4.2.0 (2026-10-26, rama `claude/practical-ride-44fot0`)

| Fase | Commit | Notas |
|---|---|---|
| W-2.0 | `aed4164` | Pin 4.2.0 (lock con uv 0.12.22). La regex del sustituto de Mermaid admite `integrity`/`crossorigin` (U-C3) |
| W-C1 | `b62d66a` | `source_label`/`target_label` = `alias (motor) [schema]`; `relabel` retirado; test de rutas del servidor mantenido |
| W-C2 | `a43129b` | Escritura con `SchemaDiff.to_dict()`; `read_diff` con `from_dict()` y lector del formato 1 propio; evolución entre runs de las dos épocas |
| W-C3 | `c39ac14` | **Cambio**: `mermaid_src=None` en lugar de un asset propio (dependencia nueva, ~3 MB por informe); stub retirado; diagramas como texto |
| W-C4 | `51ad8de` | `RunProgress` en la comparación; `compare` en `COOPERATIVE_OPERATIONS`; los informes no se interrumpen |
| release | este commit | util_bbdd_web **1.2.0** (D5). Sin `docker compose build`, `/api/health` ni E2E (sin Docker en la sesión) |

### Ola 3 — util_bbdd 4.3.0 (2026-10-26)

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-M1 | `3b06e7d` | `MigrationPlanner.supported_sources()` / `supported_targets()` (estáticos, tuplas en orden alfabético). Las constantes privadas siguen existiendo |
| U-M2 | `c2a5bd3` | La FK toma el tipo destino de la columna referenciada (aviso `FK_TYPE_ALIGNED`, INFO); si no puede, `FK_TYPE_UNRESOLVED` (ERROR, bloquea `execute()`). Verificado en el banco: Oracle `INT` → MariaDB, MySQL, SQL Server y PostgreSQL |
| U-M3 | `de9127b` | `MigrationPlan.to_dict()` (`format="util_bbdd.migration_plan"`, `format_version=1`), `from_dict()` (vuelve a emitir y exige el mismo `statements_sha256`; si no, `MigrationPlanValidationError`) y `statements_sha256()`: mismo algoritmo que el `statements_hash` de la web (sentencias unidas con NUL) |
| U-M4 | `ee5ef17` | `check_target(conn, *, schema=None, validate_views=False) -> TargetCheck` (tablas **y vistas** existentes; `schema=None` = `pg_schema` con destino PostgreSQL). `execute(..., dry_run=False, stop_on_error=True) -> ExecutionResult`; el fallo lanza `MigrationStatementError` (`position`, `total`, `statement`, `result`) `from` el error del driver |
| U-M5 | `e8c564e` | `execute(on_progress=, cancel_token=)`: operación `migrate`, fase `statements` (`0` de N y un evento por sentencia enviada); cancelación antes de cada sentencia con `OperationCancelledError` (las anteriores quedan) |
| release | `0b6d3da` | Release `v4.3.0` con wheel y `.sha256` (SHA-256 `3af894d5…70be`, comprobado contra `uv.lock`) |

### W-3 — util_bbdd_web con util_bbdd 4.3.0 (2026-10-26, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-3.0 | `ac04574` | Pin 4.3.0 (lock con uv 0.12.22, el de la imagen). Sin cambios de código; solo los tests de versión |
| W-M1 | `de05b61` | `migration_engines()` (catálogo) desde `MigrationPlanner.supported_sources/targets()`; el dominio la usa al validar el origen. El test de las constantes privadas pasa a ser de contrato: el `Literal` `MigrationEngine` debe coincidir con `supported_targets()` |
| W-M2 | `38fd027` | `fk_mismatches`/`fk_blocking` se mantienen (planes antiguos); test con un plan real de 4.3.0 (Oracle `INT` → 4 destinos) sin desajustes; el bench aplica Oracle → MariaDB. Guía, i18n y ADR-008 (enmienda) |
| W-M3 | `69e3eaa` | `migration_plan.json` (`to_dict()`) junto a `plan.json`; `restore_plan` (`from_dict()` + hash del `plan.json` revisado) y `replan` solo para planes anteriores a la 1.3.0 (sin conexión origen en los nuevos). `check_target` sustituye al `Inspector` (conflictos también de vistas); el recuento sale de `execute(dry_run=True)`; el fallo, de `MigrationStatementError` |
| W-M4 | `de8bc33` | `RunProgress` (fase `statements`) en `execute()`; `migrate_apply` cancelable en curso **solo entre sentencias** (confirmación en la UI, informe con `cancelled` y aplicadas); el worker no la mata al cancelar (`CANCEL_BETWEEN_STEPS_ONLY`), solo por timeout. Campo `cancelled` en el informe (OpenAPI) |
| E2E | `5e9fc9c` | Los specs buscan al usuario antes de «Editar» (la lista pagina de 50 y los usuarios de E2E anteriores los empujaban a la página 2) |
| release | este commit | util_bbdd_web **1.3.0** (D5). `docker compose up --build` + `/api/health` 200, bench de integración (80 passed; SQL Server en el puerto 51833) y E2E (23 specs) en verde |

### Ola 4 — util_bbdd 4.4.0 (2026-10-27)

Reconstruida en la web desde los commits y el `CHANGELOG.md` de util_bbdd (la sesión de util_bbdd no la registró aquí).

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-V1 | `26414f0` | `DumpOrchestrator.plan() -> DumpPlan` (`load_order`, `cycles`, `missing_target`, `tables: DumpPlanTable`, `warnings: DumpPlanWarning(code, message, table)`, `constraints_managed`). No cuenta filas; posición `-1` sin destino; las columnas obligatorias excluyen identidad y calculadas |
| U-V2 | `d2eb4cc` | El evento `table` de `audit_sink` se escribe al terminar cada tabla; los de constraints, índices, contadores PK y el `run` de cierre siguen al final |
| U-V3 | `4887fb1` | `restore_constraints(engine, journal)` (idempotente; sin diario devuelve `[]`). `constraints_journal.json` en `output_dir` solo con destino SQL Server, PostgreSQL u Oracle; `run()` no arranca con un diario pendiente en su `output_dir`; `DumpResult.constraints_journal` si queda pendiente |
| U-V4 | `9e9a24f` | `isolate` aparta también la fila única de un lote en Oracle (`ORA-00001`); verificado en el banco |
| U-V5 | `38bcd6d` | Origen SQLite: texto ISO en `DATE`/`DATETIME`/`TIME` → `date`/`datetime`/`time` si el destino es de fecha; aviso `SQLITE_SOURCE` en `plan()` |
| U-V6 | `28eed78` | `error_msg` de tablas y constraints y `constraint_reactivation_error`: primera línea, sin sentencia ni URL, valores enmascarados |
| U-V7 | `71b72e8` | `FutureWarning` si `DumpConfig` no recibe `truncate_target` (la web lo pasa siempre) |
| U-V8 | `c75a699` | `run(on_progress=, cancel_token=)`: fases `tables` (una por tabla terminada, `message` = tabla) y `rows` (una por lote). Cancelar sale con `OperationCancelledError` **después** de reactivar constraints e índices y sin `DumpResult` |
| release | `97a1fd9` | Release `v4.4.0` con wheel y `.sha256` (SHA-256 `2c46c8ad…25e2`, comprobado contra `uv.lock`); sin cambios de dependencias |

### W-4 — util_bbdd_web con util_bbdd 4.4.0 (2026-10-27, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-4.0 | `c7c0db9` | Pin 4.4.0 (lock con uv 0.12.22). El test que reproducía G33 pasa a `xfail(strict=True)` (F3): SQLite → SQLite ya vuelca; W-V4 lo reescribe. Excepción de `asyncpg` en `exclude-newer` revisada: se mantiene (util_bbdd 4.4.0 sigue exigiendo `asyncpg>=0.32`) |
| W-V1 | `48150f1` | `build_preview` sobre `DumpOrchestrator.plan()` con un `DumpConfig` común (`_config`) para la vista previa y el volcado; fuera `load_order`, `_components` y `_required`. Sin cambio de API: la posición sigue siendo el índice en `load_order` (util_bbdd da `-1` sin destino) y la huella no cambia. Tests de contrato `plan` = `run` y de columnas con util_bbdd real (también con `isolate`: `DumpConfig` exige `rejects_csv_path` aunque `plan()` no lo escriba). Las columnas obligatorias ya excluyen identidad y calculadas (más preciso que la réplica) |
| W-V2 | `e1ea62a` | `DumpProgress` (subclase de `RunProgress`): porcentaje por tablas terminadas más la parte escrita de la tabla del último lote y mensaje con la tabla. `dump_apply` sale de `NOT_CANCELLABLE_RUNNING` y entra en `CANCEL_BETWEEN_STEPS_ONLY`; cancelar antes de escribir no llama a util_bbdd; cancelado entre lotes, `result.json` con `cancelled` y `completed_tables` (util_bbdd no devuelve `DumpResult`) y run `cancelled`. UI: confirmación al cancelar, aviso en el resultado y texto del modal del volcado. OpenAPI + `gen:api`. G6: sin código propio; `volcado.jsonl` recibe los eventos durante la carga |
| W-V3 | `f1cbffd` | Diario en `work/` del run (se conserva si queda) + `work/target.json` (alias e id de la conexión destino). Operación `dump_restore` (`form=false`, en `WRITE_OPERATIONS`): mismos controles que el volcado al encolar y en el job, auditada; el worker la encola sola al cerrar un volcado cuyo proceso murió (timeout, caída, huérfano, parada). Con diario pendiente: 409 al volcar en ese destino y el volcado no se purga (a mano, retención ni cuota). `GET /runs/{id}/dump-constraints` y aviso «Constraints sin restaurar» con «Restaurar constraints…». El cancelado y el `dump_partial` avisan si queda diario. Bench: restauración real en PostgreSQL, SQL Server y Oracle. OpenAPI + `gen:api` |
| W-V4 | `4e26982` | Fuera `_warnings`, `date_columns` y el campo `warnings` de la vista previa (D5; OpenAPI + `gen:api`) y sus textos. El test G33 deja de ser `xfail` y comprueba que SQLite → SQLite vuelca fechas en texto; el de bench de G32 comprueba que Oracle aparta la PK duplicada (16 passed contra el bench). ADR-010 enmendado: G32 también resuelto en `BulkCrud` |
| W-V5 | `6718ebb` | `redact_values` se mantiene (suma PostgreSQL `invalid input syntax …: "…"`, que util_bbdd sí enmascara); `_clean` deja de envolver el texto en un `RuntimeError` para reutilizar `_engine_message` y sanea la cadena directamente (primera línea, sin `[SQL: …]` ni URL, recortada). Sigue siendo necesaria: el `error_msg` de los contadores PK viene de `bulk` y util_bbdd no lo sanea. Tests: idempotente con lo ya saneado y mensaje crudo de PK |
| release | este commit | util_bbdd_web **1.4.0** (D5). `docker compose up --build` + `/api/health` 200 (util_bbdd 4.4.0), bench de integración (83 passed; SQL Server en el puerto 51833) y E2E (23 specs, `--workers=1`) en verde |

### Ola 5 — util_bbdd 4.5.0 (2026-10-27)

Reconstruida en la web desde los commits y el `CHANGELOG.md` de util_bbdd.

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-B1 | `1498169` | `rows_committed` / `last_operation_rows_committed` cuentan en todos los modos (antes, 0 en modo atómico y sin las cargas paralelas). Son **filas enviadas confirmadas** (`len(df)`, también las apartadas), no las que la BD modificó: un UPDATE o DELETE de una clave inexistente cuenta. Una carga atómica que falla suma 0 |
| U-B2 | `b000e06` | `ParallelPlan.atomic` (`True` con un hilo, una partición y sin `commit_every_n_chunks`) y `ParallelOptions(require_atomic=True)`, que fuerza un hilo en `BulkCrud` |
| U-B3 | `b15a879` | `dry_run: bool \| None` (solo palabra clave) en `bulk_*_from_df`, equivalente explícito de `generar_sql`; `FutureWarning` si no se pasa ninguno de los dos; `ValueError` si discrepan |
| U-B4 | `316dbfd` | `on_progress`/`cancel_token` en los seis métodos de carga: operación `bulk`, fase `rows`, un evento al empezar y uno por lote (`total=len(df)`; en paralelo `current` suma los hilos, desde varios hilos). Cancelar sale con `OperationCancelledError` **después** de deshacer: en una carga de una sola transacción, **la operación entera**; en paralelo, las particiones terminadas quedan (`last_parallel_result`) |
| release | `7115364` | Release `v4.5.0` con wheel y `.sha256` (SHA-256 `64a90d10…0ce5`, comprobado contra `uv.lock`); sin cambios de dependencias |

### W-5 — util_bbdd_web con util_bbdd 4.5.0 (2026-10-27, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-5.0 | `2506adf` | Pin 4.5.0 (lock con uv 0.12.22; se descarta del lock la retirada de una rueda `armv7l` de zensical, ajena a la fase). Sin cambios de código: la suite pasa con `-W error::FutureWarning` (la web ya pasa `generar_sql` explícito) |
| W-B1 | `a326ac5` | `committed` (`last_operation_rows_committed`) como cifra principal y `verified` (`verify`: insert crece en `committed`, delete decrece en `matches`, update sin cambio; `null` con rechazos, error o particiones fallidas). G35: `dry_run` explícito en la vista previa y la carga. UI: «Filas confirmadas», explicación y aviso si no cuadra. OpenAPI + `gen:api`. Bench: contadores verificados en los 5 motores |
| W-B2 | `6be0e3a` | `parallel.atomic` en la vista previa y el resultado; `plan_atomic` (backend y UI; vistas previas antiguas: `workers <= 1`) decide si se pide `accept_non_atomic`. Sin aceptarla, la carga pide `require_atomic=True`: cierra el hueco de un plan que cambie entre la vista previa y la carga. OpenAPI + `gen:api` |
| W-B3 | `eed7da9` | `RunProgress` (fase `rows`) en `run_bulk`; `bulk_apply` en `CANCEL_BETWEEN_STEPS_ONLY` y `NOT_CANCELLABLE_RUNNING` retirado (backend y UI: ya no hay escrituras no cancelables). Cancelar antes de escribir no llama a util_bbdd; entre lotes, `cancelled` en `result.json` y run `cancelled`, con mensaje según quede algo (`committed`). Test real con SQLite: una carga atómica cancelada tras el primer lote no deja filas. UI: confirmación, aviso en el resultado y texto del modal de la carga. OpenAPI + `gen:api` |
| release | este commit | util_bbdd_web **1.5.0** (D5). `docker compose up --build` + `/api/health` 200 (1.5.0 / util_bbdd 4.5.0), bench de integración (83 passed; SQL Server en el puerto 51833) y E2E (23 specs, `--workers=1`) en verde |

### Ola 6 — util_bbdd 4.6.0 (2026-10-27)

Reconstruida en la web desde los commits y el `CHANGELOG.md` de util_bbdd (que ya dice, entrada a entrada, qué necesita
cada fase `W-`).

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-T1 | `8c7c0b6` | `get_engine_capabilities(db_type)` (10 capacidades: async, origen y destino de migración, readiness, documentación, grafos, comparación, volcado, constraints del volcado y bulk) y `get_driver_status(db_type)`, en `util_bbdd.connection` |
| U-T2 | `500731d` | Fuera `cx_Oracle`; `default_driver` con la misma forma en todos los motores (en SQL Server, la opción `"default": true`); `driver_info` no cambia |
| U-T3 | `bdc9724` | `connection_params.kinds` y `ConnectionParamsManager.param_kind(s)`: `secret`, `host`, `port`, `path`, `blocked`, `plain` (la web no tenía `port`); `param_kind` lanza `ValueError` con un parámetro que no existe |
| U-T4 | `191e5ed` | `build_conn_params` conserva los opcionales declarados (`sslmode`…); los no declarados y los `None`, fuera; en Oracle con `dsn`, el destino por partes también |
| U-T5 | `328d1d9` | `get_database_info()` enmascara los secretos (`redact_secrets`); la web no lo usa |
| U-T6 | `5a6438d` | `ping()` (segundos), `get_server_version()` (texto del servidor) y `get_schema_names()` (nombres del catálogo) en los dos managers, también HSQLDB; verificado en el banco |
| U-T7 | `7624315` | `QueryResolver.resolve` valida todos los parámetros interpolados con `{nombre}` (identificador o número): la misma regla que ya aplica la web |
| U-T8 | `2deb0a2` | `execute_custom_many/one(..., read_only=, max_rows=)` con transacción de solo lectura por motor (SQL Server: transacción que se deshace). Devuelve **tuplas sin nombres de columna** |
| release | `27798df` | Release `v4.6.0` con wheel y `.sha256` (SHA-256 `f22e18f3…4a57`, comprobado contra `uv.lock`); sin cambios de dependencias |

### W-6 — util_bbdd_web con util_bbdd 4.6.0 (2026-10-29, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-6.0 | `9cb8827` | Pin 4.6.0 según `publicar_version.md` (lock con uv 0.12.22; otra vez se descarta la retirada ajena de la rueda `armv7l` de zensical). Sin cambios de código; suite con `-W error::FutureWarning`. G11 resuelto sin fase `W-` (la web no usa `get_database_info()`) |
| W-T1 | `b33e6ad` | Capacidades desde `get_engine_capabilities` (el tipo propio `EngineCapabilities` gana las 6 nuevas; test de contrato con la matriz de util_bbdd), drivers desde `get_driver_status` y paquete, instalación y requisitos desde `default_driver`. Fuera `OBSOLETE_DRIVERS`, `_driver_installed`, `_driver_info` y `_readiness_supported`; `migration_engines()` se queda (API pública de `MigrationPlanner`, la usa el dominio). Comparada la ficha de los 7 motores antes/después: solo se añaden capacidades. UI (D1): tabla de motores igual; la ficha muestra «Operaciones que admite». OpenAPI + `gen:api` |
| W-T2 | `9b3f8d8` | `param_kind` desde `ConnectionParamsManager.param_kinds` (cacheado); clase sin conocer o ausente → `blocked`. Las clases `secret`, `host`, `path` y `blocked` coinciden con la clasificación propia anterior en los 7 motores; `port` es nueva en la API (badge «puerto» en la ficha). `KNOWN_PARAMS` y su test se mantienen. `build_params` sin la mezcla: con todos los parámetros declarados, la misma salida en los 7 motores. Test de contrato de las clases. OpenAPI + `gen:api` |
| W-T3 | `6dbd129` | La prueba de conexión hace `ping()`; los schemas salen de `get_schema_names()` y el por defecto de `metadata_source.current_schema()` (fuera el `Inspector` y `denormalize_name`). Comparado contra el bench: mismos schemas y mismo por defecto en los 6 motores, y misma clasificación de fallos (clave errónea y puerto cerrado → `connection_failed`). **Cambio respecto a D3**: la versión sigue saliendo de `server_version_info` de SQLAlchemy porque `get_server_version()` da `23.0.0.0.0` en Oracle 23ai (frente a `23.26.3.0.0`) y sufijos en MariaDB y PostgreSQL; solo sin SQLAlchemy (HSQLDB) se usa la de util_bbdd, recortada. Hueco nuevo G43. Bench de conexiones y explorador: 26 passed |
| W-T4 | `fe0e49c` | **Cambio respecto al plan (D4)**: la consola no pasa a `execute_custom_many(read_only=True, max_rows=)` porque devuelve tuplas sin nombres de columna (hueco nuevo G42): perdería las cabeceras (también con 0 filas), mezclaría columnas repetidas y quitaría el `statement_timeout` de PostgreSQL. Se mantiene la ejecución propia (misma transacción de solo lectura por motor), el guardián `sqlglot` y `PARAM_VALUE`. Test de contrato: `read_only` y `max_rows` funcionan en SQLite y las filas siguen sin nombres (avisa cuando util_bbdd los dé). G18, G19 y G20 resueltos en util_bbdd |
| release | este commit | util_bbdd_web **1.6.0** (D5), con la guía de publicación y Dependabot (`9f0e2d5`, `abcb828`). `docker compose up --build` + `/api/health` 200 (1.6.0 / util_bbdd 4.6.0), bench de integración (83 passed; SQL Server en el puerto 51833) y E2E (23 specs, `--workers=1`) en verde |

### Ola 8 — util_bbdd 5.0.0 (2026-10-29, rama `develop`)

Sesión de util_bbdd: `.ai/sessions/2026-10-29-web-gaps-ola8/`. Un commit por fase, con AUDIT_CODE después de cada una.
Tag `v5.0.0`, wheel y `.sha256` (`f25a81c3…14ee2d0`, probado en un venv limpio), publicados por el propietario
antes de W-8.0.

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-8.1 | `d7a8f51` | `DumpConfig.truncate_target: bool = False`, sin `FutureWarning`; `manage_indexes="all"` sin `truncate_target=True` → `ValueError`. Guía `api_5_0_migration.md` creada |
| U-8.2 | `152d6a4` | `bulk_*_from_df` sin `generar_sql` ni `dry_run` ejecuta, sin aviso; `generar_sql` alias de `dry_run` (D8-2) |
| U-8.3 | `9e25d84` | Ventana por defecto 0; con ventana 0 el nombre automático lleva `-2`, `-3`… si coincide el segundo o la carpeta existe. Con ventana explícita, igual que antes |
| U-8.4 | `11648d4` | `execute_custom_result(sql, params=None, timeout=None, *, read_only=False, max_rows=None) -> CustomQueryResult(columns, rows)`, sync y async. **Se importa de `util_bbdd.results`** (no de la raíz). Con `read_only=True` y `timeout`, PostgreSQL aplica `SET LOCAL statement_timeout` (D8-4) y el corte llega como **`QueryTimeoutError`** (mensaje del motor en `__cause__`). Oracle da los nombres de columna en mayúsculas. Sin conjunto de resultados → `CustomQueryResult()`. Banco: PostgreSQL (psycopg y asyncpg) corta en el servidor; columnas con 0 filas y repetidas en MySQL, MariaDB, SQL Server y Oracle. Condición S8-2 cumplida: W-8.2 entra en la ola |
| U-8.5 | `7f28ed9` | **Cambio de forma, mismo resultado**: se lee `VERSION` y solo en Oracle 18c+ `VERSION_FULL` (no «`VERSION_FULL` y, si falla, `VERSION`»), porque una consulta de catálogo que falla hace `rollback()` de la conexión. `get_server_version_info()` en los dos managers. Banco: igual que `server_version_info` de SQLAlchemy en PostgreSQL, MySQL, MariaDB, SQL Server y Oracle 23ai (`23.26.3.0.0`); T8-2 verificado. HSQLDB y 11g real sin probar (11g, con un doble) |
| U-8.6 | `251e51a` | Fuera el setter `columnas_auditoria` y `encoding_errors` (campo, validación, aviso, `optional` y `kinds` del JSON); si se pasa, se descarta sin aviso. W-8.1 sigue haciendo falta: `validate_params` de la web rechazará la clave |
| test | `39c0083` | La integración con el banco destapó 12 fallos de `test_dump_engines.py` por U-8.1 (helper sin `truncate_target`); corregidos. Integración completa: 673 passed, 0 failed |
| release | `f495b21` | Release `v5.0.0` (MAJOR). Suite 6835 passed, 616 skipped; mypy, ruff y `zensical build --strict` limpios |


### W-8 — util_bbdd_web con util_bbdd 5.0.0 (2026-10-29, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-8.0 | `e6d6f1e` | Pin 5.0.0 (lock con uv 0.12.22; hash `f25a81c3…14ee2d0` igual al `.sha256` de la release; otra vez se descarta la retirada ajena de la rueda `armv7l` de zensical). Sin cambios de código; suite con `-W error::FutureWarning -W error::DeprecationWarning`. `test_health` y el manifiesto de `test_runs` esperan 5.0.0. Excepción de `asyncpg` en `exclude-newer` mantenida |
| W-8.1 | `7327e42` | Migración `0011`: fuera `encoding_errors` de las conexiones MariaDB guardadas; `downgrade` sin cambios. **Corrección de F8-5**: la UI sí editaba esas conexiones (el formulario solo envía los parámetros declarados); fallaban los clientes de la API que reenvían los `params` y la ficha mostraba la clave. `test_backup` espera la `0011` |
| W-8.2 | `314f42e` | `_run_read_only` sobre `execute_custom_result(read_only=True, max_rows=limit + 1, timeout=)`; fuera `_READ_ONLY_STATEMENTS` y la transacción propia (D8-5). **Hueco nuevo G44**: con la conexión del driver, oracledb da `NUMBER` como `float` (`12345678901234567.891` → `1.2345678901234568e+16`); rodeo: `fetch_decimals` en el subproceso de la tarea y `Decimal` sin decimales → `int`. El riesgo de los LOB **no** se confirmó (CLOB → `str`, BLOB → `bytes`). Comparado contra el bench antes/después: mismas celdas en PostgreSQL, MySQL, MariaDB y SQL Server. **Cambios visibles**: en Oracle, los nombres de columna salen en mayúsculas (los del driver); el `statement_timeout` de PostgreSQL llega como `timeout` en lugar de `query_error`; un `:nombre` dentro del SQL ya no se toma como parámetro (antes, `text()` de SQLAlchemy fallaba con «A value is required for bind parameter»); SQL Server ejecuta dentro de una transacción que se deshace. Bench del explorador: 21 passed |
| W-8.3 | `dbeb07e` | `_server_version` desde `get_server_version_info()` en todos los motores; si no da números (o `None`), el texto de `get_server_version()`, recortado. Fuera `_sqlalchemy_version`: la prueba ya no abre el engine de SQLAlchemy. Comparado contra el bench antes/después: la misma versión en Oracle (`23.26.3.0.0`), PostgreSQL (`17.11`), MySQL (`8.4.11`), MariaDB (`11.4.13`) y SQL Server (`16.0.4295.3`). HSQLDB, sin bench en la web: cubierto por el unitario (texto si no hay números). `test_bench_connection` exige una versión numérica sin sufijos. Bench de motores y explorador: 32 passed |
| W-8.4 | `55bcf2b` | Docstrings de `dump.py`, `bulk.py` y `documentation.py` con los valores por defecto de 5.0.0; GAPS G2, G30 y G35 resueltos en util_bbdd 5.0.0. Los valores explícitos de la web se mantienen |
| release | este commit | util_bbdd_web **1.7.0** (D8-7). Ver el commit para las comprobaciones |

### Ola 9 — util_bbdd 5.1.0 (2026-10-29, rama `develop`)

Sesión de util_bbdd: `.ai/sessions/2026-10-29-web-gaps-ola9/`. Tag `v5.1.0`, wheel y `.sha256`
(`52783997…1d1b86`, probado en un venv limpio), publicados por el propietario antes de W-9.0.

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-9.1 | `6ccca9c` | `executors/_oracle_numbers.py`: `NUMBER` con escala → `Decimal`; sin restricción (precisión 0) → `int` si es entero y `Decimal` si no; `FLOAT` (precisión 126, escala -127: también es `DB_TYPE_NUMBER`), `BINARY_*` y `NUMBER(p)` como los da el driver. Solo en el cursor de las consultas personalizadas y nombradas, **sync y async** (R9-3 verificado). **Si la conexión ya tiene un `outputtypehandler` propio, se respeta** (decisión de IMPLEMENT). Ni la conexión ni `oracledb.defaults` cambian; test de integración: la conexión del pool sigue sin conversor y el snapshot no cambia. Nota del cambio de tipo en el CHANGELOG y en `api_5_0_migration.md` § 7 |
| release | `d7972dc` | Release `v5.1.0` (MINOR como corrección, D9-1). Suite 6873 passed, 618 skipped; integración de Oracle 110 passed; mypy, ruff y `zensical build --strict` limpios |

### W-9 — util_bbdd_web con util_bbdd 5.1.0 (2026-10-29, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-9.0 | `1bd3801` | Pin 5.1.0 (lock con uv 0.12.22; hash `52783997…1d1b86` igual al `.sha256` de la release; se descarta otra vez la retirada ajena de la rueda `armv7l` de zensical). Sin cambios de código; suite con `-W error::FutureWarning -W error::DeprecationWarning`. Bench del explorador: el rodeo de la web y el conversor de 5.1.0 juntos dan el mismo resultado (R9-6). Excepción de `asyncpg` mantenida |
| W-9.1 | `fa13622` | Fuera `_prepare_driver` (`fetch_decimals`) y `_oracle_number` de `sql.py`; `_run_read_only` ya no recibe `db_type`. Verificado antes en el bench sin el rodeo: `NUMBER(38,3)` exacto, enteros `int`, `BINARY_DOUBLE` y `FLOAT` `float`. **Cambio visible**: `FLOAT` de Oracle vuelve a salir como número (con el rodeo salía como texto). Test unitario: `free_sql_task` no toca `oracledb.defaults`; test del bench con `NUMBER(38,3)` sin cambios y `FLOAT` → `1.25`. Bench del explorador: 21 passed. G44 resuelto |
| release | este commit | util_bbdd_web **1.7.1** (D9-3). Ver el commit para las comprobaciones |

### Ola 10 — util_bbdd 5.2.0 (2026-10-30, rama `develop`)

Sesión de util_bbdd: `.ai/sessions/2026-10-30-web-gaps-ola10/`. Tag `v5.2.0`; el wheel y su `.sha256`
(`592f76c0…63e5b4`) se subieron a la release después de crearla (al principio solo tenía el zip de documentación).

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-10.1 | `87e5386` | Valor `str` en columna `Date`/`DateTime`/`Time` → literal `String()`, por valor, en VALUES, SET y WHERE; ejecutado en los 5 motores del banco |
| U-10.2 | `f1c0737` | `bfs_component` recorre `sorted(adj[node])` |
| U-10.3 | `ad9fe85` | Saltos de línea y caracteres de control → espacio; `%%` → `% %`; ids de nodo del Markdown con `_mermaid_node_id` (únicos) |
| U-10.4 | `c3a1d55` | `MERMAID_VERSION = "12.2.0"` con su SRI; plantilla comprobada en Chromium (D10-4 no se aplicó) |
| release | `30e47bf` | Release `v5.2.0` (MINOR, D10-1). Sin cambios de dependencias respecto a 5.1.0 |

### W-10 — util_bbdd_web con util_bbdd 5.2.0 (2026-10-30, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-10.0 | `a7d6e1e` | Pin 5.2.0; en el lock solo cambia util_bbdd, con el hash del `.sha256` de la release. Sin excepción de `exclude-newer`: las dependencias de util_bbdd no cambian. Suite con `-W error::FutureWarning -W error::DeprecationWarning`: 704 passed, 2 skipped |
| W-10.1 | `f86056a` | Test de la vista previa de un CSV con `DATETIME` y `DATE` en texto (insert y update, SQLite): con 5.1.0 da el `CompileError` del caso real, con 5.2.0 genera el SQL. Nota de formato ISO y `NLS_DATE_FORMAT` en `carga.md`. G48 resuelto |
| W-10.2 | `ddbaecc` | G45-G47 resueltos en GAPS; los rodeos de G46 (`stripMermaidConfig`) y G47 (ciclos ordenados en `structure_hash`) se mantienen como defensa (D10-2). Ningún hueco abierto |
| release | este commit | util_bbdd_web **1.9.0** (D10-5). Ver el commit para las comprobaciones |

### Ola 11 — util_bbdd 5.4.0 (2026-11-06, rama `develop`)

Sesión de util_bbdd: `.ai/sessions/2026-11-06-gaps-g50-g51/`. Tag `v5.4.0`, publicada el 2026-11-06 con el wheel, su
`.sha256` y el zip de documentación.

| Fase | Commit | Notas para la fase `W-` |
|---|---|---|
| U-11.1 | `a3025d3c` | `imprimir["markdown"]["mermaid_js_ref"]`: ruta relativa a `docs/` o `https://`; excluyente con `mermaid_js`; no comprueba que el fichero exista. T3/T4 verificados: sin el fichero, `zensical build --strict` y `mkdocs build --strict` no avisan y Material carga Mermaid 11 de unpkg (con Internet) |
| U-11.2 | `5b443659` | `manifest.json` `format_version` 2 con `pages` (`path`, `title` en texto plano, `section`, `role`, `letter` solo en `letter` — `a`, `0-9`, `otros` —, `id` + `kind` solo en `object`); claves ausentes cuando no aplican; enmienda de ADR-006. T5 con test de `_`, `\|`, `*`, `<`, `&` |
| release | `35321259` | Release `v5.4.0` (MINOR, D11-6) |

### W-11 — util_bbdd_web con util_bbdd 5.4.0 (2026-11-06, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-11.0 | `9f7e57e` | Pin 5.4.0; en el lock solo cambia util_bbdd, con el hash del `.sha256` de la release (`3c494bb8…94022`). Sin excepción de `exclude-newer`. Suite 778 passed, 2 skipped (un fallo aislado de `test_previous_documentation_is_checked_on_launch` bajo carga, no repetido en dos ejecuciones) |
| W-11.1 | `ded2592` | El job pasa `mermaid_js_ref`; `run.json` → `markdown_mermaid` (`mode`, `path`, `sha256`); `zip_stream` con entradas extra; el ZIP completo y el Markdown añaden `UBW_MERMAID_JS` sin duplicar la copia de ejecuciones anteriores; `X-UBW-Warning` si falta. Rodeo (copia por ejecución) **retirado** |
| W-11.2 | `a56e54c` | `GET /runs/{id}/markdown-pages` (`source` `manifest` o `paths`); sin índice v2, `paths` con la lista vacía y el frontend deduce el árbol de las rutas (ajuste respecto del PLAN: la deducción no se duplica en el backend). Deducción por rutas **se mantiene** para ejecuciones 5.3.0 (D11-8) |
| W-11.3 | `c9c247a` | GAPS G50 y G51 resueltos; guía, ADR-007 (enmienda), ROADMAP y CHANGELOG |
| release | este commit | util_bbdd_web **1.13.0** (D11-7). F1 comprobado: documentación Markdown con util_bbdd 5.4.0 por la integración de la web, Mermaid añadido como el ZIP y `zensical build --strict` sin avisos (11 páginas, `mermaid.min.js` local) |


### W-12 — util_bbdd_web con util_bbdd 5.6.0 (2026-11-13, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-12.0 | `d21f80b` | Pin 5.6.0; en el lock solo cambia util_bbdd, con el hash del `.sha256` de la release (`6a42e09e…f81d5`), lock con uv 0.12.22. Sin excepción de `exclude-newer` para util_bbdd (wheel por URL). Los 3 tests que esperaban `mkdocs.yml` se adaptan en este commit (ajuste respecto del PLAN, para no dejar la suite en rojo): esperan `zensical.toml` y que no haya `mkdocs.yml` |
| W-12.1 | `52f29cd` | Textos de la tarjeta Markdown y del aviso del README, `documentation.test.tsx`, comentarios y descripción del parámetro `markdown` (no está en OpenAPI). Grupo `docs`: `zensical>=0.1.1,<0.2`, con excepción fechada de `exclude-newer` para `zensical` y `zensical-ui` (2026-11-10); retiradas el mismo día al adelantar `exclude-newer` a 2026-11-11 (decisión explícita). La web no pasa `markdown.mkdocs_yml` |
| W-12.2 | `1d5d0f3` | G55 resuelto; guía, ADR-007 (enmienda) y CHANGELOG. Comprobado: documentación Markdown generada en la web (instancia local aislada), ZIP con `zensical build --strict` (Zensical 0.1.1) sin avisos y abierta en Chromium sin red externa con los diagramas dibujados y ninguna petición fuera de 127.0.0.1 |

### W-13 — util_bbdd_web con util_bbdd 5.8.0 (2026-11-13, rama `develop`)

| Fase | Commit | Notas |
|---|---|---|
| W-13.0 | `919603b` | Pin 5.8.0 (incluye 5.7.0); en el lock solo cambian util_bbdd y los metadatos de su extra `dev-full`, con el hash del `.sha256` de la release (`fb236ab7…c75f70`), lock con uv 0.12.22. Suite 801 passed, 2 skipped |
| W-13.1 | `9931145` | G49: `trace_map_error` (capa anticorrupción) llama a `validate_trace_map` al subir un mapa; un mapa no válido da 422 con todos los errores, el nombre del usuario y sin rutas, y no se guarda. El job conserva `invalid_trace_map` para los mapas subidos antes. `markdown_input_error` se mantiene |
| W-13.2 | `4ea423f` | G49 resuelto en GAPS; guía de documentación (validación al subir) y de despliegue (`driver_name` opcional con pyodbc, util_bbdd 5.7.0); CHANGELOG |

### Ola 12 — util_bbdd 7.1.0 (2026-12-11, PR fmanza/util_bbdd#30)

G62-G68 en la librería, un commit por fase (U-12.1 a U-12.7) y el cierre `release: v7.1.0`. Decisiones D12-1 a D12-4
como se propusieron: categorías `driver`, `timeout`, `config`, `connection` y `other`; `validate_read_only` en
`validators/` con el extra `migrate`; huellas estables entre versiones menores; un solo release. U-12.2 (G64) solo
añadió tests: la librería ya cumplía.

### W-14 — util_bbdd_web con util_bbdd 7.1.0 (2026-12-11, rama `feat/w14-util-bbdd-7-1`)

| Fase | Commit | Notas |
|---|---|---|
| W-14.0 | `c05d6b3` | Pin 7.1.0 (wheel por URL, hash en `uv.lock`) |
| W-14.1 | `45b5adc` | G62, G64: Graphviz y plantillas por código en la cadena de causas |
| W-14.2 | `6d1e853` | G63: `classify` por `category`; respaldo por tipo para el resto (mismos códigos que antes) |
| W-14.3 | `1c619ad` | G68: `clean_message` con `sanitize_error_message`; `redact_values` se mantiene (patrones más amplios) |
| W-14.4 | `5dad774` | G65: `check_read_only` delega en `validate_read_only`; se mantiene la transacción de solo lectura |
| W-14.5 | `a7b73dd` | G66, G67: huellas de la librería; las vistas previas de la 2.12 sin aplicar hay que repetirlas |
| W-14.6 | — | D12-5 cambiada (2026-12-11, decisión del usuario): G69 y G70 se mantienen. Retirar G69 era un cambio de contrato (API y frontend) y G70 también detecta escrituras concurrentes |

### Ola 13 — util_bbdd 7.2.0 y 7.2.1

U-13.1 a U-13.3, U-13.5 y U-13.6 resueltas en 7.2.0 (G71, G72, G73, G75 y G76; cifras en `UTIL_BBDD_GAPS.md`); 7.2.1
añade el volcado hacia PostgreSQL de tablas con identity `GENERATED ALWAYS`. U-13.4 (G74) se midió sin llegar a la
puerta y se cerró el 2026-12-16 con el spike B2 del Grupo 15.

### W-15 — util_bbdd_web con util_bbdd 7.2.1 (2026-12-12, ramas `chore/util-bbdd-7.2.1` y `feat/carga-w15`)

| Fase | Commit | Notas |
|---|---|---|
| W-15.0 | `54d076f`, `d1f9518` | Pin 7.2.1; el aviso `sqlserver_pymssql` de la vista previa solo en el INSERT (PR #61) |
| W-15.1 | `6f2003b` | G72: aviso `update_row_by_row` en la vista previa de la carga |
| W-15.2 | `21f3fd5`, `3643e94`, `7517f90` | G71: «Desactivar los índices secundarios» (solo insertar), docs y banco en los 5 motores (PR #62) |
| release | `2bc7ede` | util_bbdd_web **2.15.0** |

### Ola 14 — util_bbdd 8.0.0 (2026-12-15)

U-14.1 a U-14.6 (G77–G82) publicadas en util_bbdd 8.0.0; 8.0.1 corrige `migrate_conn_params` para Oracle con
`oracle_client_path` y sin modo (bloque B1 del Grupo 15).

### W-16 — util_bbdd_web con util_bbdd 8.0.0 (2026-12-15, rama `feat/util-bbdd-8`)

| Fase | Commit | Notas |
|---|---|---|
| W-16.0 | `c700a2d` | Pin 8.0.0; `catalog.py` sobre `get_connection_spec` |
| W-16.1 | `3d4ed6c` | G77–G79: migración `0018` de `connections.params`; `/engines` con grupos, etiquetas y reglas |
| W-16.2 | `1c911f7` | G78: formulario de conexión por grupos |
| W-16.3 | `9628895` | G80–G82: readiness en el idioma del usuario, por categorías y propósito; «Preparar la base de datos» |
| W-16.4 | `deba82f` | Guías, ayuda es/en y ADR-004 |
| release | `b7f5dd7` | util_bbdd_web **3.0.0** (PR #63). La migración `0019` (3.0.1, `5794b29`) pone `thick` en los Oracle con la ruta del cliente |

### Ola 15 — util_bbdd 8.1.0 (2026-12-16)

B6 (PR #36), B2 (PR #37), B3 (PR #38) y B4 en `develop` de util_bbdd; `fix(connection)` de la regla `applies_when`
de `tls_ca` (`5200726`) y `release: v8.1.0` (`0f5d55a`), PR #40 a `main`, tag `v8.1.0` y wheel con su `.sha256`.

### Web 3.1.2 y 3.2.0 — util_bbdd 8.0.1 y 8.1.0 (2026-12-16, ramas `chore/util-bbdd-8.0.1` y `feat/util-bbdd-8.1.0`)

| Fase | Commit | Notas |
|---|---|---|
| B1 | `6fa752f` | Pin 8.0.1 (solo cambia util-bbdd en el lock); G7 cerrado |
| release | `4ba11e1` | util_bbdd_web **3.1.2** (PR #67) |
| B5 | `730110f` | Pin 8.1.0; `query_timeout`/`lock_timeout` de MySQL/MariaDB y `tls_ca` de Oracle en el formulario; guías y GAPS (G73, G77) |
| release | `fb2da19` | util_bbdd_web **3.2.0** (PR #68) |

### Ola 16 — util_bbdd 9.1.0 (2026-12-18)

Rendimiento de `bulk` y `dump` y selección de tipos entre motores (propuestas de
`.ai/sessions/2026-12-17-propuestas-rendimiento-bulk-dump/` de util_bbdd), un commit por historia en la rama
`feat/ola15-rendimiento-tipos` y una sola versión: **9.1.0**.

### Web 3.3.0 — util_bbdd 9.1.0 (2026-12-18, rama `feat/ola15-rendimiento-tipos`)

Parte A (sin cambio de pin): W-A1 a W-A7. Parte B, desarrollada contra la librería local y llevada a la rama tras
fijar 9.1.0 (los commits se anotan al llevarlos):

| Fase | Hueco | Notas |
|---|---|---|
| W-B0 | — | Pin util_bbdd 9.1.0 |
| W-B1 | G84 | Aplicar el volcado no replanifica ni recuenta: huella de util_bbdd en la vista previa |
| W-B2 | G85 | «Recuento de filas» exacto o estimado |
| W-B3 | G86 | Insert en paralelo por bloques sin juntar el fichero; «Desactivar índices» con «Paralelo» |
| W-B4 | G87 | Versión del destino, versión mínima por alternativa y opciones de texto y `NUMERIC` del planner |
| W-B5 | G88 | Grupo «Datos y tipos», copia en el servidor, MiB por lote y avisos de tipos en la vista previa |
| W-B6 | G89 | Tipo destino por columna: «Tipos elegibles» y «Replanificar» |
| W-B7 | — | GAPS G84-G89 y este registro |

### Web 3.4.0 — util_bbdd 9.2.0 (2026-12-20, rama `feat/ola16-plan-migracion-tipos`)

Plan: `.ai/sessions/2026-12-19-ola16-plan-migracion-tipos/PLAN.md` (y el plan maestro de util_bbdd). W-1 y W-2 con
util_bbdd 9.1.1; W-4 a W-6 validadas contra la librería local y llevadas a la rama tras fijar 9.2.0:

| Fase | Hueco | Notas |
|---|---|---|
| W-1 | — | Conversión de valores y versión mínima en «Tipos elegibles» |
| W-2 | — | Tipo real de *NUMBER/NUMERIC sin precisión* |
| W-3 | — | Pin util_bbdd 9.2.0 |
| W-4 | G90 | Tipos elegibles según *MAX_STRING_SIZE* de Oracle, con aviso al quitar una elección |
| W-5 | G90 | `ORACLE_LENGTH_EXCEEDED` traducido con la alternativa EXTENDED; resumen por código |
| W-6 | G91-G93 | Motivos nuevos, «n» explicado y ayuda de `RAW` |
| W-7 | — | GAPS G90-G93 y este registro |
