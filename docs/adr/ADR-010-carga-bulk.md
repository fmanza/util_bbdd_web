# ADR-010 — Carga bulk desde fichero

- **Estado**: Aceptado
- **Fecha**: 2026-10-23
- **Modificado por**: [ADR-014](ADR-014-roles-y-permisos.md) (`can_write_data` pasa a ser el permiso `data.write` del
  rol)

## Contexto

La Fase 9 inserta, actualiza o borra filas de **una tabla** destino a partir de un fichero CSV o Excel que sube el
usuario, con `BulkCrud` de util_bbdd. Comparado con el volcado (ADR-009):

- la entrada es un **fichero no confiable** (tamaño, tipo real, bombas zip, macros, codificaciones);
- update y delete afectan a filas **ya existentes**, identificadas por la clave primaria del fichero;
- `bulk_*_from_df(..., generar_sql=True)` es el **valor por defecto** y escribe el SQL sin ejecutarlo (G35);
- con plan paralelo cada partición es **una transacción**: la carga deja de ser atómica (G36);
- los contadores `rows_committed`/`last_operation_rows_committed` no son fiables (G37).

## Decisión

1. **Subidas** (`POST /api/v1/projects/{id}/uploads`, `multipart/form-data` con `python-multipart`; editores): solo
   `.csv` y `.xlsx`, copia en streaming a un temporal con límite de tamaño (`UBW_UPLOAD_MAX_MB`) y de cuota, y
   comprobación del **contenido real**: CSV sin bytes NUL; xlsx como zip con `xl/workbook.xml`, sin `vbaProject.bin`
   y con tamaño descomprimido acotado (`UBW_UPLOAD_MAX_UNCOMPRESSED_MB`). Se guardan en
   `users/{owner}/projects/{id}/uploads/<ulid>.<ext>` (nunca con el nombre del usuario), cuentan para la cuota, se
   auditan y se borran a los `UBW_UPLOAD_RETENTION_DAYS` salvo que una carga los use. Las filas leídas se limitan a
   `UBW_BULK_MAX_ROWS`.
2. **`bulk_preview`** (editor, `form=false`, lanzado desde la pestaña *Carga*) es el **modo seco**: lee el fichero en
   la web, refleja la tabla (`reflect_table`), resuelve el mapeo (explícito o por nombre sin distinguir mayúsculas) y
   valida: columnas inexistentes, obligatorias ausentes en insert, PK ausente o sin columnas que actualizar en
   update/delete. Cuenta las filas **distintas** del destino que coinciden por PK (lotes de 500, o 200 con PK
   compuesta) y genera el SQL con `generar_sql=True` como artefacto `sql/carga_<op>.sql`. Guarda la huella de
   estructura (operación, tabla, columnas, PK y mapeo), el id de la conexión y el SHA-256 del fichero. No sale en el
   formulario genérico de ejecuciones porque este solo pinta campos `string`, `integer`, `float`, `boolean`,
   `connection` y `template` (plantillas de documento, ADR-011): la vista previa necesita elegir un fichero subido
   (`upload`) y un mapeo de columnas cuyas opciones salen de reflejar la tabla destino. La pestaña *Carga* reúne la
   subida, el mapeo y el lanzamiento.
3. **`bulk_apply`** (`form=false`) solo referencia la vista previa y exige, como ADR-009: permiso **«Puede escribir
   datos»** (`can_write_data`, el mismo del volcado) y rol owner; vista previa correcta, **sin errores** y de menos de
   60 minutos; mismo fichero y misma conexión; destino no `read_only` y del mismo motor; `confirm` = alias. Además:

    - update y delete: `confirm_rows` = **filas afectadas** de la vista previa; el worker las vuelve a contar antes de
      escribir y aborta con `preview_changed` si ya no coinciden;
    - plan paralelo de más de un hilo: `accept_non_atomic`.

    Una sola escritura (migración, volcado o carga) por destino; en curso no se cancela ni se relanza. El worker
    comprueba todo de nuevo, refleja la tabla y exige la misma huella. Se ejecuta siempre con `generar_sql=False`.

4. El resultado lo calcula la web: filas del destino **antes y después**, coincidencias por PK, `rows_rejected`
   (fiable) y particiones. Errores con la primera línea del motor y los valores enmascarados (`redact_values`, G34).
   Artefactos: `result.json`, `carga.jsonl` (auditoría de util_bbdd) y `rechazos.csv` con «apartar».
5. `audit_log` registra en cada carga la vista previa, el fichero, el destino, la tabla, la operación, las filas
   confirmadas, el modo de errores y si es paralela.

## Consecuencias

- El SQL generado y `rechazos.csv` contienen **datos de negocio** del fichero, visibles para los miembros del
  proyecto como el resto de artefactos; los ficheros subidos también.
- Un proxy inverso debe admitir cuerpos de `UBW_UPLOAD_MAX_MB` (nginx: `client_max_body_size`).
- Una carga paralela que falla a medias deja confirmadas las particiones correctas (`bulk_partial`).
- Con «apartar» en Oracle valen las limitaciones de G32.

## Alternativas descartadas

- **Permiso propio para la carga**: volcado y carga escriben filas con el mismo riesgo; se reutiliza
  `can_write_data` («Puede escribir datos»).
- **Subida en JSON/base64**: un tercio más de tamaño y todo el fichero en memoria; `multipart` permite streaming.
- **Leer el fichero en la capa de integración**: la validación de entrada es del dominio; la integración recibe un
  `DataFrame` y no importa `app.domain` (test de arquitectura).
- **`bulk_preview` en el formulario genérico** (como `dump_preview`): habría que añadirle tipos de campo para ficheros
  subidos y para un mapeo que depende de la tabla, y la subida tendría que vivir en otra pantalla de todas formas.
- **Confiar en `rows_committed`**: verificado incorrecto en la sonda de la fase (G37).

## Enmienda (2026-10-27): util_bbdd 4.4.0

util_bbdd corrige G32 también en `BulkCrud`: con destino Oracle, «apartar» separa la fila con PK duplicada aunque el
lote tenga una sola fila. La consecuencia «con apartar en Oracle valen las limitaciones de G32» deja de aplicarse.

## Enmienda (2026-10-27): util_bbdd 4.5.0

- **Contadores de util_bbdd (G37, W-B1)**: el resultado toma `last_operation_rows_committed` como cifra principal
  («filas confirmadas»). Son filas **enviadas** y confirmadas (incluyen las apartadas y, en update o delete, las claves
  que no existen), no las que la BD modificó. El recuento del destino antes y después se mantiene como **verificación**
  (`verified`): sin rechazos, error ni particiones fallidas, insert crece en las confirmadas, delete decrece en las
  coincidencias por PK y update no cambia el número de filas; si no cuadra, la carga termina bien con un aviso. La
  alternativa descartada «confiar en `rows_committed`» deja de aplicarse como estaba escrita.
- **Modo seco explícito (G35, W-B1)**: la vista previa llama con `dry_run=True` y la carga con `dry_run=False`.
- **Atomicidad desde util_bbdd (G36, W-B2)**: la vista previa guarda `ParallelPlan.atomic` y `accept_non_atomic` se
  exige solo si es `False` (en las vistas previas anteriores a la 1.5.0, con más de un hilo). Sin esa aceptación la
  carga pide `ParallelOptions(require_atomic=True)`: util_bbdd garantiza un hilo y una transacción aunque su plan haya
  cambiado entre la vista previa y la carga (antes la web no lo controlaba).
- **Progreso por lote y cancelación entre lotes (G1, W-B3)**: `on_progress`/`cancel_token` con el puente `RunProgress`
  (fase `rows`, ADR-002). La decisión «en curso no se cancela» **cambia**: una carga en curso se puede cancelar, con
  confirmación en la UI. util_bbdd para antes del siguiente lote y deshace la transacción en curso: sin plan paralelo
  eso es **toda la carga** (no queda nada); con plan paralelo, las particiones terminadas quedan confirmadas
  (`committed`). `result.json` lleva `cancelled` y el run termina `cancelled`. El worker no termina nunca el subproceso
  de un `bulk_apply` por una cancelación (`CANCEL_BETWEEN_STEPS_ONLY`); el `job_timeout` sí. Con esto ninguna escritura
  queda «no cancelable en curso» (`NOT_CANCELLABLE_RUNNING` retirado).

## Enmienda (2026-10-30): ids propios en la carga

- **Columnas identity (`override_identity`)**: un insert en PostgreSQL con columnas `GENERATED ALWAYS AS IDENTITY` en
  el fichero se puede cargar con sus valores (`bulk_insert_from_df(override_identity=True)`, `OVERRIDING SYSTEM
  VALUE`). Sin la opción, la validación de la web lo da como error (util_bbdd lo rechaza también en el modo seco) y
  ofrece la salida: activarla o poner esas columnas en «(no cargar)». SQL Server no lo necesita (util_bbdd pone
  `IDENTITY_INSERT`); en el resto de motores no aplica.
- **Ajuste del contador de la PK (`sync_pk_sequences`)**: tras un insert terminado (sin error ni cancelación) la web
  llama a `BulkCrud.sync_pk_sequences([tabla])`, activado por defecto como «Ajustar secuencias de PK» del volcado
  (D-1). Escribe en el destino (`setval`, `DBCC CHECKIDENT`, `AUTO_INCREMENT`, `ALTER SEQUENCE`) dentro del mismo
  flujo protegido de esta ADR; sus errores no hacen fallar la carga: quedan en `result.json` (`pk_sync`) y en el
  mensaje final.
- **Ids asignados por la BD (`exclude_autoincrement_pk`)**: con la opción, util_bbdd quita del INSERT las columnas de
  PK autoincrementales (`is_identity_pk`: `autoincrement is True` o con `identity`), aunque vengan en el fichero; es
  incompatible con `override_identity`. La web replica ese criterio (la función es privada) para avisar: la vista
  previa devuelve `autoincrement_pk` y el formulario marca la PK en el mapeo con el catálogo del explorador. Con la PK
  excluida no se cuentan coincidencias. SQLite refleja la PK con `autoincrement="auto"`: util_bbdd no la excluye y la
  vista previa lo avisa. Poner la PK en «(no cargar)» sigue siendo equivalente.

## Enmienda (2026-10-30): ficheros grandes

Para cargar CSV de hasta 1 GB sin tenerlos enteros en memoria:

- **Lectura por bloques** (`domain/uploads/files.py`, `iter_frames`): `pandas.read_csv(chunksize=50 000)`. La
  codificación se comprueba decodificando el fichero por bloques; antes se leía y decodificaba entero (varias veces su
  tamaño en memoria) incluso para describir 5 filas. Un Excel sigue leyéndose entero.
- **Vista previa**: el mapeo se valida con el primer bloque; las filas y las coincidencias por PK se cuentan
  recorriendo el fichero (claves deduplicadas por bloque, no entre bloques). El SQL del modo seco se genera solo con
  las **primeras 1 000 filas** (`sql_sample_rows` en la vista previa y una cabecera en `carga_<op>.sql`): con
  millones de filas el SQL completo era inmanejable.
- **Carga**: sin plan paralelo, `bulk_insert|update|delete_from_chunks` de util_bbdd (5.2.0). Consume los bloques de
  forma perezosa en una sola `bulk_session` (atómica), con `on_progress`/`cancel_token` y con los rechazos de
  `on_error="isolate"` (`RejectOptions`), igual que `*_from_df`. util_bbdd no conoce el total (`total=None`): el
  progreso usa las filas contadas en la vista previa (mismo fichero, SHA-256). Con plan paralelo (`*_from_chunks` no
  reparte en hilos), los bloques se juntan en un `DataFrame` y se usa `*_from_df`; la vista previa avisa
  (`memory_warning`) si el fichero pasa de 200 MB.
- **Subida**: el multipart se recibe en `TMPDIR` del volumen workspace (el *entrypoint* lo crea) en vez del `tmpfs`
  `/tmp`, y la pantalla lo envía con `XMLHttpRequest` para mostrar el progreso y poder cancelarlo.

Sin huecos nuevos en util_bbdd. Pendiente: la subida por partes reanudable, si la subida HTTP de 1 GB falla en redes
inestables.

## Enmienda (2026-10-31): rechazo temprano de las subidas

FastAPI lee el multipart entero (a `TMPDIR`) **antes** de resolver las dependencias del endpoint: sin sesión, sin
CSRF o con un tamaño excesivo, el 401/403/413 llegaba con el fichero ya escrito en disco. El middleware ASGI
`UploadGuard` (`app/api/upload_guard.py`, por dentro de `HttpMiddleware`) decide con las cabeceras, sin leer el
cuerpo, en los `POST` de subida (carga y plantillas de documento): sesión válida (401), CSRF (403), `Content-Length`
presente (411) y no mayor que `upload_max_mb` efectivo o `template_max_mb` más 64 KB (413). El endpoint mantiene sus
comprobaciones (membresía, rol, cuota, tamaño real y contenido). Al responder sin leer el cuerpo, uvicorn cierra la
conexión: un navegador que siga enviando puede ver un error de red en lugar del *problem details*; la pantalla ya
avisa del tamaño antes de subir.

## Enmienda (2026-12-11): rendimiento de la carga

Medición por fases de la vista previa y la carga reales en los 5 motores del bench y SQLite (200 000 filas, tabla con
2 índices secundarios; sesión `2026-12-11-rendimiento-carga`, cifras en
[la guía](../guides/carga.md#rendimiento-por-motor)). Cambios de la 2.14.0, sin cambiar la atomicidad ni las
comprobaciones de esta ADR:

- **Excel leído una vez**: el job (`jobs/operations/bulk.py`, `_frames`) lee el `.xlsx` en la primera pasada y las
  siguientes reutilizan el `DataFrame` (la vista previa lo leía 2 veces y la carga 3: el 92-94 % del tiempo). El CSV
  sigue por bloques en cada pasada.
- **La carga INSERT no vuelve a contar** las coincidencias por PK (del 10 al 40 % de la carga): solo deciden en
  update/delete (`MatchesChangedError`, `verify`). `result.json` las deja en `null` en un insert.
- **Plan de un hilo, por bloques**: la carga junta el fichero en un `DataFrame` solo si el plan paralelo para las filas
  de la vista previa es de más de un hilo; con «Paralelo» y un plan de un hilo, o con `require_atomic`, usa
  `*_from_chunks` como sin paralelo (mismo resultado y transacción, sin 2,3 veces el CSV en memoria).
  `memory_warning` solo con un plan de más de un hilo y, desde que el INSERT paralelo va por bloques (3.3.0), solo en
  update y delete.
- **Prefetch de bloques** (`BatchOptions(prefetch_blocks=True)`) solo en el INSERT de SQL Server con `pymssql`: con 3
  repeticiones alternas es el único caso que gana al menos un 5 % (−8 %); en MySQL, MariaDB, `pyodbc` y los UPDATE
  queda en el ruido (de −4 a +7 %).
- **Avisos de rendimiento** en la vista previa (`performance_hints`, informativos): `sqlserver_pymssql` (INSERT 6 veces
  más lento que `pyodbc`; desde util_bbdd 7.2.0 el UPDATE va por OPENJSON y ya no avisa) y `parallel_available` (sin «Paralelo», el plan de
  `ParallelOptions(mode="auto")` da más de un hilo).

Descartado por la medición: cachear la detección de codificación del CSV (0,1 s por millón de filas) y quitar los
recuentos del destino (D12-5). Lo que necesita util_bbdd (desactivar índices en la carga por bloques, decir si el
UPDATE irá fila a fila, recuento de coincidencias por motor, UPDATE/DELETE por conjuntos en Oracle) queda como G71-G76
en [huecos de util_bbdd](../plan/UTIL_BBDD_GAPS.md), Ola 13.

## Enmienda (2026-12-12): estrategia del UPDATE e índices desactivados (util_bbdd 7.2.x)

Sesión `2026-12-12-parametros-readiness` (W-15.1 y W-15.2, G71 y G72; web 2.15.0).

- **Estrategia del UPDATE en la vista previa** (G72): la vista previa lee `BulkPreview.update_strategy` (sin escribir
  en el destino; también con `count_matches=False`) y añade a `performance_hints` `update_row_by_row` (falta `TEMP` o
  `CREATE TEMPORARY TABLES`: de 2 a 12 veces más lento), `update_privilege_unverified` (MySQL/MariaDB con roles) o
  `update_openjson_unavailable` (SQL Server con nivel de compatibilidad < 130). Informativos; no cambian la carga.
- **Desactivar los índices secundarios** (G71), opción `disable_indexes` de la vista previa:
  - Solo **insert** (422 `runs.bulk.disable_indexes_insert_only`): util_bbdd la aplica en
    `bulk_insert_from_chunks(disable_indexes="secondary")`, dentro de la misma sesión atómica; los índices únicos y la PK
    no se tocan. Desde la 3.3.0 (util_bbdd 9.1.0, W-06) también con el plan paralelo: el insert paralelo va por bloques
    (`bulk_insert_from_chunks(parallel=…)`, sin juntar el fichero) y los índices se desactivan una vez antes de los
    hilos (hasta la 3.2.x, 422 `runs.bulk.disable_indexes_parallel`).
  - Es **DDL en el destino**, así que la regla 6 gana una confirmación: con una vista previa que la pide, la carga
    exige `accept_index_ddl` además del alias (422 `runs.bulk.accept_index_ddl`). La vista previa explica el coste de
    cada motor: PostgreSQL bloquea la tabla (`ACCESS EXCLUSIVE`) y SQL Server (`Sch-M`) mientras dura; Oracle confirma
    con el DDL antes y después; en MySQL/MariaDB InnoDB (carga atómica) y SQLite no cambia nada.
  - Ante un error o una cancelación entre lotes util_bbdd restaura los índices antes de deshacer la sesión. Si el
    worker **mata** el subproceso (límite de tiempo), PostgreSQL y SQL Server deshacen el DDL con la transacción, pero
    en Oracle los índices quedan `UNUSABLE`: por eso la carga escribe **antes** `outputs/sql/reconstruir_indices.sql`
    con su `ALTER INDEX … REBUILD`. La web no ejecuta la reparación (D16-8).
  - `result.json` lleva `index_results` (índice, acción y error saneado); un índice `failed` deja la ejecución
    terminada con aviso (las filas están cargadas).

## Enmienda (2026-12-15): Excel con calamine y recuento del destino opcional

Sesión `2026-12-15-rendimiento-excel-recuentos` (web 3.1.0). Caso real: un INSERT de 400 filas tardaba 55 s, la vista
previa 63 s y la lectura del fichero 47 s, con 0,23 s de INSERT. Las causas eran un Excel de 65 MB con una hoja de 1 M de
filas que no se cargaba y una tabla destino de 23 M de filas en MariaDB.

- **El Excel se abre una vez por lectura** (`domain/uploads/files.py`, `pd.ExcelFile`): `describe` lo abría 3 veces y
  `read_frame` 2. Abrir un `.xlsx` lee entera la tabla de cadenas común del libro, también la de las hojas que no se
  leen.
- **Lector calamine** (`XLSX_ENGINE`, `python-calamine`). Medido con el libro real (65 MB, 3 M de cadenas): 14 s con
  openpyxl y 1 s con calamine por apertura. Con 100 000 filas, 6 s y 1 s. Los DataFrame salen idénticos (columnas,
  dtypes y valores). calamine no expande entidades XML: un libro con DOCTYPE de entidades se rechaza
  (`UploadContentError`).
- **«Comprobar el recuento del destino»** (`verify_counts`, activado por defecto). La defensa de D12-5 se mantiene por
  defecto: `COUNT(*)` en la vista previa y antes y después de la carga, con `verify`.
  - Ahora se puede desactivar por ejecución: el `COUNT(*)` exacto recorre la tabla (de 9 a 30 s con 23 M de filas).
  - Sin la opción, `target_rows`, `target_rows_before` y `target_rows_after` son `null` y `verified` también. Las
    filas aplicadas son `committed − rejected`, fiable desde util_bbdd 4.5.0 (G37).
  - Se pierde la detección de escrituras concurrentes, y la decisión queda en `runs.params`.
  - En update y delete se siguen contando las coincidencias por PK (`MatchesChangedError`).
  - La vista previa avisa con `target_count_slow` cuando su recuento tarda 5 s o más.
  - La regla 6 no cambia.

Descartado: estimar las filas desde el catálogo. util_bbdd no lo ofrece y no sirve para `verified`, que necesita un
recuento exacto.

## Enmienda (2026-12-21): `.csv.gz` y Parquet

Sesión `2026-12-21-w11-carga-gz-parquet` (W-11). Con los límites por defecto (50 MB por fichero y 1 000 000 de filas),
un CSV de 1M de filas no cabía: 77 MB con 8 columnas. Comprimido con gzip ocupa 25 MB; en Parquet, 38 MB.

- **Tipos nuevos**: `csv.gz` (doble extensión; un `.gz` cualquiera se rechaza con 415) y `parquet`. `Upload.kind`
  guarda el tipo (cabe en `String(8)`, sin migración), y el fichero se guarda tal como llega (`<id>.csv.gz`,
  `<id>.parquet`): la cuota cuenta lo subido.
- **Tope descomprimido** (`upload_max_uncompressed_mb`, el mismo de `.xlsx`; administrable, ADR-012):
  - un `.csv.gz` se descomprime entero por bloques en la subida, sin escribir nada, y se corta al pasar el tope;
  - un Parquet se comprueba en dos pasos. El pie da filas y tamaño sin comprimir (`total_byte_size`), pero ese
    tamaño es el de los datos codificados: un texto con diccionario se repite en cada fila al leerlo (60 KB en disco,
    2 MB leídos). Si el pie cabe, se recorre el fichero con los textos como diccionario y se suma lo que ocuparían
    leídos, sin crearlos.
- **Filas**: en Parquet, `bulk_max_rows` se comprueba en la subida (el pie las da). En `.csv.gz`, al leer, como en un CSV.
- **Columnas anidadas** de Parquet (`struct`, `list`, `map`): se rechazan, no tienen equivalente en una columna de
  tabla.
- **Lectura**: las dos por bloques de 50 000 filas, en cada pasada (columnas, recuento, carga). Descomprimir un
  `.csv.gz` añade unos 0,5 s por pasada de 1M de filas (1,6 s frente a 1,1 s); Parquet se lee en 0,2-0,3 s. Los tipos de Parquet llegan a
  util_bbdd tal cual (enteros, decimales, fechas), sin inferirlos desde texto.
- **Límites por defecto**: no cambian. La interfaz explica que 1M de filas caben en 50 MB comprimidos.
- Dependencia nueva: `pyarrow` (lector de Parquet; wheels para Python 3.15 desde la 26.0.1). Ocupa 170 MB en la
  imagen, que pasa de 817 MB a 1,05 GB.

## Enmienda (2026-12-22): cabeceras de página de Parquet

La revisión de seguridad `.ai/sessions/2026-12-22-security-parquet-paginas` encontró que el pie no frena una bomba de
descompresión: lo escribe quien hace el fichero y pyarrow no lo contrasta con las páginas. Una página ZSTD de 600 MB de
ceros ocupa 20 KB; con un pie que declara 24 bytes, la suma de `_parquet_decoded_bytes` la descomprimía entera y la
validación, en el proceso de la API, llegaba a 1,9 GB (S-1, HIGH). Lo que sí se cumple es la cabecera de cada página:
si una página descomprime más de su `uncompressed_page_size`, pyarrow la rechaza sin reservar memoria (medido con
pyarrow 26.0.1).

- **Decisión**: entre el pie y la lectura, `uploads/parquet_pages.py` recorre las cabeceras de página de cada fragmento
  de columna (Thrift *compact*, sin descomprimir nada) y suma su tamaño descomprimido; si pasa del tope, se rechaza con
  el mismo mensaje. Una cabecera que no se puede leer o que se sale de su fragmento, o más de 1 000 000 de páginas, es
  un Parquet ilegible. El recorrido lee 4 KB por página: un Parquet de 1M de filas (50 MB, 490 páginas) se recorre en
  6 ms en el disco del contenedor, frente a los 0,5 s de toda la validación.
- **Alternativa descartada**: validar en un subproceso con tope de memoria (`setrlimit`). Con `RLIMIT_AS` o
  `RLIMIT_DATA` de 768 MB a 1 GB, OpenBLAS aborta al importar numpy; con 2 GB, un Parquet legítimo de 1M de filas
  acaba en *segfault*.
- **Defensa en profundidad**: tope de memoria del contenedor `web` en Compose (`UBW_WEB_MEM_LIMIT`, 2 GB; la
  validación de un Parquet legítimo de 1M de filas llega a 435 MB). `worker`, 4 GB tras medir los jobs grandes
  (sesión `2026-12-22-worker-mem-limit`, ADR-002).

## Enmienda (2026-12-22): lo que la suma de las cabeceras no cubría

El AUDIT_CODE independiente de la enmienda anterior (`.ai/sessions/2026-12-22-security-parquet-paginas/AUDIT_CODE.md`)
encontró tres formas de pasar el tope y una de pasar el límite de filas, medidas con pyarrow 26.0.1. Remediación en
`.ai/sessions/2026-12-22-correcciones-auditoria`:

- **Campos de la cabecera con otro tipo (S-5, HIGH)**: el Thrift C++ de pyarrow solo asigna `uncompressed_page_size`
  si llega como `i32`, y salta el resto. Un segundo campo 2 de tipo `i64` con un valor pequeño engañaba a la suma
  (declaraba 10 bytes de una página de 50 MB). Ahora los campos 1 a 3 tienen que ser `i32` y aparecer una vez; si no,
  el Parquet es ilegible.
- **Expansión de columnas de ancho fijo (S-6, HIGH)**: los enteros con diccionario o RLE declaran muy poco en sus
  páginas y se expanden a filas × columnas × ancho al leer (485 KB en disco, 541 MB leídos, sin manipular nada). Antes
  de leer, se calcula lo que ocuparán las columnas de ancho fijo y los índices de los textos (filas × bits por fila) y
  se rechaza si pasa del tope. Un tipo sin ancho conocido es ilegible.
- **Relleno PARQUET-816 (S-7, MEDIUM)**: con un `created_by` de parquet-mr anterior a 1.2.9 (o sin versión legible),
  pyarrow lee hasta 100 bytes tras cada fragmento de columna, donde cabe una página que la suma no veía. Esos ficheros
  (de 2013 o anteriores) se rechazan como ilegibles.
- **Filas del pie (S-11, MEDIUM)**: el `num_rows` del fichero lo escribe quien lo hace; pyarrow lee las filas de cada
  grupo. El límite de filas usa la suma de los grupos (o el pie, si es mayor).
- **Validación en un subproceso (S-8)**: la subida valida el Parquet con `run_isolated` (con `forkserver` en la API, y
  `pyarrow` precargado), sin `setrlimit`. Si un fichero encontrara otra forma de pasar los topes, el núcleo mataría al
  hijo (el proceso más grande del contenedor `web`) y no a la API; un hijo que muere o no responde en 120 s deja el
  fichero como ilegible.

## Enmienda (2026-12-24): lo que se carga es lo que dice el fichero

Hotfix de cuatro defectos de la auditoría del 2026-12-24 (sesión `2026-12-24-hotfix-carga`), reproducidos en SQLite:

- **CSV con más campos que la cabecera**: pandas usa las primeras columnas como índice y desplaza el resto. Un borrado de los
  ids 1 y 2 quitó el 10 y el 11, con `verified`. Se rechaza si el índice leído no es un `RangeIndex`. Descartado
  `index_col=False`: pandas quita el campo de más en silencio (G105).
- **Parquet**: `to_pandas(ignore_metadata=True, integer_object_nulls=True)`. Los metadatos de pandas sacaban del
  `DataFrame` las columnas que eran su índice, y un entero con nulos pasaba a `float` (2^53 + 1 perdía la última cifra).
  Un índice con nombre de enteros equiespaciados solo está en los metadatos: se reconstruye si cuadra con las filas. El
  índice sin nombre se sigue quitando.
- **Números hacia columnas de texto**: los convierte la capa anticorrupción, sin `.0` ni notación científica, en la vista
  previa, el recuento y la carga (G104).
- **Excel con celdas muy alejadas**: calamine reserva el rectángulo entre la primera y la última celda, y si no cabe aborta el
  proceso. `GET …/uploads/{id}/info` lo lee ahora en un subproceso (`run_isolated`, como la validación de Parquet, S-8).
  No hay un tope de celdas: un libro así aún puede agotar la memoria del subproceso de un job, que termina con error.
