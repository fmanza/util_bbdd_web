# Migración DDL

Guía de uso de la migración DDL (desde la 0.8.0, Fase 7). Traduce las tablas, vistas y rutinas de un schema a **otro
motor** con `MigrationPlanner` de util_bbdd y, si se quiere, las **crea en una base de datos destino**. Diseño de
seguridad: [ADR-008](../adr/ADR-008-aplicar-migraciones.md).

Motores: origen y destino Oracle, MariaDB, MySQL, SQL Server y PostgreSQL, siempre distintos. Solo migra la
estructura (DDL), no los datos.

## 1. Planificar

En la pestaña *Ejecuciones* del proyecto (rol editor), **Lanzar ejecución → Plan de migración DDL** (grupo *Mover a
otra base de datos* de la lista de operaciones):

| Campo | Efecto |
|---|---|
| Origen: conexión y schema | Lo que se migra; schema vacío = el de la conexión (Oracle: el usuario) |
| Destino: motor | Motor para el que se genera el DDL (empieza en «Elige…»); en la misma tarjeta, las opciones de ese motor (charset, collation, schema destino, autoincrementales…), solo las del motor elegido. «Ancho de INT» (destino MariaDB/MySQL) solo aparece con origen Oracle |
| Conversión | Vistas (reescribirlas al dialecto destino o copiarlas) y, solo con origen Oracle, tipo para `NUMBER` sin precisión |
| Filtro de tablas | Desde la 1.19.0: **Incluir** y **Excluir** (patrones) y **Probar patrones**, como en la [documentación](documentacion.md#filtro-de-tablas); se aplica a tablas y vistas, no a rutinas |
| Tipos de datos | Desde la 2.8.0: un selector por cada tipo origen con varias traducciones posibles en el par de motores (las alternativas salen de `GET /api/v1/engines/migration/type-choices`); vacío = el tipo por defecto. Se guarda en el parámetro `type_overrides`, vale para todas las columnas de ese tipo y cada columna cambiada lleva el aviso `TYPE_OVERRIDDEN` (`INFO`). Desde la 3.3.0 (util_bbdd 9.1.0) cada alternativa trae su versión mínima del destino (`min_version`) y su conversión de valores (`value_adapters`); con *Versión del destino* (`target_version`) la API solo devuelve las que esa versión tiene |
| Opciones de 3.3.0 | Con util_bbdd 9.1.0: *Versión del destino* (`target_version`), *NUMERIC sin precisión* de PostgreSQL (`numeric_fallback`), `NUMERIC` también en *NUMBER sin precisión*, y en destino Oracle *Longitud de VARCHAR2* (`oracle_length_semantics`: `CHAR` por defecto, `BYTE` como hasta 9.0) y *MAX_STRING_SIZE* (`oracle_max_string_size`: 4000 o 32767). **Cambio**: hacia Oracle el texto va ahora a `VARCHAR2(n CHAR)`; con `BYTE` se vuelve a `VARCHAR2(n)` |
| Charset y collation | Desde la 3.15.0 (util_bbdd 10.0.0), **vacío = los de la base de datos** de destino, en todos los motores. **Cambio**: en MariaDB y MySQL vacío era `utf8mb4`; también cambia al relanzar un plan anterior. Se puede indicar solo el charset (la collation es la que el servidor tenga por defecto para él) o solo la collation. En PostgreSQL, *Collation* (`pg_collation`) se aplica a las columnas de texto. Los campos ofrecen valores habituales y admiten otros: el modo seco comprueba que existan |
| Tipo por columna | Desde la 3.3.0 (util_bbdd 9.1.0, `column_overrides`): `TABLA.COLUMNA=TIPO` (o `ESQUEMA.TABLA.COLUMNA=TIPO`) separados por «;», con las alternativas del tipo origen de esa columna; gana a *Tipos de datos*. La clave se busca tal cual y, si no casa, sin distinguir mayúsculas. No admite una FK hacia otra tabla del plan (toma el tipo de la referenciada) |
| Longitudes hacia Oracle | Desde la 3.3.1 (util_bbdd 9.1.1): `NVARCHAR` de más de 2000 caracteres, `NCHAR` de más de 1000 y `CHAR` de más de 2000 (y `CHARACTER`/`BIT` de PostgreSQL) ya no generan un tipo que Oracle rechaza (ORA-00910): pasan a `NVARCHAR2`, `VARCHAR2(n CHAR)`, `NCLOB` o `CLOB` según quepan, con un aviso `WARNING`. **Vuelve a planificar** los planes hacia Oracle con esas columnas hechos con una versión anterior: su DDL fallaba al aplicarse |
| Tipos con util_bbdd 9.2.0 | Desde la 3.4.0. Cada alternativa dice su versión mínima y si la carga convierte los valores, también en **Tipos elegibles** (`value_adapters`). *NUMBER sin precisión* y *NUMERIC sin precisión* muestran el tipo que emite el destino (`GET /api/v1/engines/migration/fallback-choices?target=`: con MariaDB, `NUMERIC → DECIMAL(65,30)`). Hacia Oracle, `type-choices` recibe `oracle_max_string_size`: con `4000` no ofrece `VARCHAR2(32767 CHAR)` y con `32767` no ofrece las claves de texto desbordado; una elección que deja de valer al cambiar motor, versión o *MAX_STRING_SIZE* se quita con un aviso visible. Alternativas con longitud por columna: `NVARCHAR(>2000)`/`NCHAR(>2000)` de SQL Server a `VARCHAR2(n CHAR)` (en lugar de `NCLOB`, `TYPE_CHOICE_INLINE_TEXT_MAY_NOT_FIT`) y `ENUM` de MariaDB/MySQL a texto del valor más largo con `CHECK (columna IN (...))` (`TYPE_CHOICE_ENUM_CHECK`; `VARCHAR2(n CHAR) CHECK`, `VARCHAR(n) CHECK` o `NVARCHAR(n) CHECK`). El valor se envía tal cual, con `n`; la etiqueta explica qué es. Hacia Oracle el binario va a `RAW` hasta 2000 bytes con `STANDARD` y hasta 32767 con `EXTENDED` (antes `RAW(n)` sin límite para el `BINARY` de SQL Server) |
| Tipos con util_bbdd 9.3.0 | Desde la 3.5.0. util_bbdd revisa los tipos de todos los pares de motores (motor de tipos nuevo), así que algún DDL cambia: p. ej. `TINYBLOB` → `RAW(255)` hacia Oracle, `REAL`, `BIT(n)` y las tablas anchas hacia MariaDB/MySQL. **Vuelve a planificar** antes de aplicar un plan hecho con una versión anterior: el modo seco lo rechaza con `plan_changed`. Destino MariaDB/MySQL: *Filas que no caben* (`mariadb_row_size`) decide qué hacer con una tabla cuya fila no cabe (65535 bytes o la página de InnoDB, error 1118). Por defecto, `fit`, pasa columnas de texto o binario a `TEXT`/`BLOB` hasta que quepa, cada una con el aviso `TYPE_ROW_SIZE_TEXT`; `warn` deja los tipos y avisa con `TABLE_ROW_TOO_LARGE`, que lista las columnas que `fit` pasaría |

El plan **no escribe en ninguna base de datos**. Su detalle muestra:

- contadores de tablas, sentencias y avisos por severidad;
- **Resumen** (pestaña inicial, 2.6.0): los avisos agrupados por severidad y categoría, con cuántos son, en cuántas
  tablas, un ejemplo y sus alternativas (p. ej. «TIME → VARCHAR2(15) | INTERVAL DAY TO SECOND»). **Ver** abre
  *Avisos* filtrado por ese grupo: con 1 258 avisos, unas pocas filas;
  desde la 3.4.0, los avisos con código (`ORACLE_LENGTH_EXCEEDED`, `TYPE_CHOICE_AVAILABLE`…) se agrupan por código y
  **Ver** filtra por él. `ORACLE_LENGTH_EXCEEDED` (util_bbdd 9.2.0: texto o binario que no cabe en línea en Oracle) se
  muestra traducido, con el tipo emitido y, si lo hay en `proposals`, el que tendría con `MAX_STRING_SIZE=EXTENDED`.
  Desde la 3.5.0 también se traducen `TYPE_ROW_SIZE_TEXT` y `TABLE_ROW_TOO_LARGE` (util_bbdd 9.3.0, fila de
  MariaDB/MySQL que no cabe); los bytes de la fila y el límite siguen en el mensaje de util_bbdd, en `plan.json`.
  Desde la 3.11.0 (util_bbdd 9.7.0) también avisa de lo que la migración no puede trasladar igual, una vez por tabla y
  con la lista de elementos: [Elementos que cambian](#elementos-que-cambian);
- **Avisos**: tabla paginada (25 por página) con búsqueda por objeto, categoría o mensaje, filtros por severidad y
  categoría, orden por columna y **CSV** de lo filtrado o de todo. `ERROR` impide aplicar; `WARNING` e `INFO` informan
  (tipos aproximados, nombres acortados, autoincrementales…);
- **Tablas**: lista con búsqueda (20 por página) y, al elegir una, sus columnas con el tipo en origen y destino y sus
  avisos; la lista marca con un número los errores y avisos de cada tabla;
- **Tipos elegibles** (3.3.0, util_bbdd 9.1.0): cada columna con alternativas lleva el aviso `INFO`
  `TYPE_CHOICE_AVAILABLE` con ellas en `proposals`; la pestaña las lista con un selector («Sin elegir», el tipo por
  defecto y las alternativas) y **Replanificar** (rol editor) lanza otro `migrate_plan` con los mismos parámetros y
  `column_overrides`. Las elecciones del plan que no casan con ninguna columna listada (p. ej. con schema) se
  conservan. El detalle lista los tipos elegidos por columna;
- **Script**: el script completo (`migracion_<motor>.sql`) con resaltado (hasta 200 000 caracteres) y **Copiar**; se
  descarga también con **Descargar script SQL**, el botón principal de la cabecera de *Plan de migración*.

La *Severidad* de los avisos no se parte ni se recorta. `plan.json` y el resto de JSON del plan tienen vista previa
resaltada en *Artefactos*.

**Filtro de tablas** (1.19.0, util_bbdd 5.9.0): el plan lleva solo las tablas y vistas que casan con los patrones.
Una FK de una tabla del plan hacia una tabla que queda fuera se añade al final del script (aviso `FK_OUTSIDE_FILTER`):
esa tabla **debe existir ya en el destino**; si no, desde la 3.15.0 se puede [aplicar sin esa clave](#claves-a-tablas-que-faltan). El detalle del plan muestra los patrones y la **frontera**, las tablas de
fuera unidas por FK a las del plan. Una vista del plan que lea una tabla de fuera falla en el modo seco si esa tabla no
existe en el destino. Si no casa ninguna tabla ni vista, el plan termina con `invalid_params`.

**Claves foráneas**: cada columna FK recibe el tipo destino de la columna que referencia (aviso `INFO`
`FK_TYPE_ALIGNED`; p. ej. Oracle `INT` en PK y FK pasa a `INT(11)` en las dos). Si no se puede (columna referenciada
inexistente u omitida), el aviso `FK_TYPE_UNRESOLVED` es `ERROR` e impide aplicar. Los planes generados antes de la
versión 1.3.0 pueden tener FK entre tipos distintos: el plan lo avisa y, con destino MariaDB o MySQL, que siempre
rechazan esas FK, **no se puede aplicar** hasta volver a planificar.

Desde la 3.18.11 (util_bbdd 10.7.0), una clave foránea de MySQL o MariaDB hacia un índice que no es único lleva el aviso
`FK_TARGET_NOT_UNIQUE`, `ERROR`, que impide aplicar el plan salvo hacia MariaDB. Añade la clave única en el origen o quita la clave
foránea, y vuelve a planificar.

Desde la 3.19.0 (util_bbdd 10.8.0), si dos tablas tienen una clave foránea con el mismo nombre y el destino no lo admite, la segunda
se renombra a `<tabla>_<nombre>`, con el aviso `FK_RENAMED`. Vale dentro de un plan: si divides el schema en varios, los nombres se
pueden repetir.

### Elementos que cambian

Desde la 3.11.0 (util_bbdd 9.7.0). Lo que el destino admite se traduce; lo demás lleva un aviso, que no impide aplicar:

| Elemento | Qué hace el plan |
|---|---|
| Índice parcial (`WHERE`) | Se traduce entre PostgreSQL y SQL Server si la condición es sencilla. Si no, un índice **único no se crea** (queda comentado en el script) y uno normal cubre toda la tabla |
| `CHECK` y columnas calculadas | Se crean si la expresión es sencilla. Si no, el `CHECK` no se crea y la columna pasa a ser normal |
| Valores por defecto | UUID nuevo y hora UTC usan la función del destino. Los que no tienen equivalente se **omiten** |
| Decimales por encima del máximo del destino | Desde la 3.19.0, se ajustan con un aviso, conservando primero las cifras enteras: `DECIMAL(65,30)` pasa a `NUMBER(38,3)` en Oracle. Revisa si pierdes decimales |
| Autoincrementales | Conservan inicio e incremento; en MySQL y MariaDB, solo el inicio |
| Índices `DESC` e `INCLUDE` | `DESC`, siempre; `INCLUDE`, en PostgreSQL y SQL Server |
| `FULLTEXT`, `GIN`, prefijos `c(10)`… | Índice normal sobre la columna entera |
| Intercalación de una columna | Toma la del destino |
| Vistas | Desde la 3.18.11 (util_bbdd 10.7.0), si algo no tiene equivalente comprobado en el destino, la vista se copia **sin reescribir**, con el motivo en el aviso. Puede fallar al crearse: pasa antes el modo seco |

**Vuelve a planificar** los planes con vistas hechos con una versión anterior a la 3.19.0, y compara con el origen las vistas ya
migradas: algunas podían devolver otros datos.

Tabla completa y códigos: guía de migración DDL de util_bbdd.

### Informes Excel

Desde la 3.17.0 (util_bbdd 10.0.0), cada paso guarda un libro en `outputs/excel/` y lo ofrece en la cabecera de su
resultado:

| Paso | Botón | Fichero | Hojas |
|---|---|---|---|
| Plan | **Plan (Excel)** | `plan_migracion.xlsx` | Resumen, tablas, columnas, avisos, vistas y rutinas |
| Modo seco | **Comprobación (Excel)** | `resultado_migracion.xlsx` | Resumen, conflictos, objetos rechazados, vistas y claves |
| Aplicar | **Resultado (Excel)** | `resultado_migracion.xlsx` | Resumen, sentencias con error, claves omitidas y, si se deshizo, lo borrado |
| Borrar lo creado | **Informe (Excel)** | `resultado_migracion.xlsx` | Resumen, lo que se borra y lo que se queda |

- El idioma se elige al planificar (*Idioma de los Excel*, `locale`); los demás pasos usan el de su plan. Con un plan
  anterior a la 3.17.0 salen en español. En pantalla, los avisos y los motivos salen en el idioma de la interfaz (desde la
  3.18.0, también con los planes ya hechos); los errores del motor, como los da el servidor.
- También se guarda si la ejecución falla, se cancela o se deshace, siempre que haya algo que contar.
- Si el libro no se puede escribir, la ejecución no cambia: queda un aviso en `run.log`, `excel` vale `false` en la API y
  la pantalla lo dice. Las ejecuciones anteriores a la 3.17.0 no lo tienen.
- No llevan el script ni contraseñas.

## 2. Modo seco

Requisitos (si no se cumplen, el panel *Aplicar en una base de datos destino* explica por qué):

- el permiso **«Aplicar DDL»**, del rol ([roles y permisos](usuarios_y_sesiones.md#roles-y-permisos));
- ser **propietario** del proyecto;
- una conexión del proyecto del motor destino que **no** sea de solo lectura.

Elige la conexión destino, la **base de datos** y pulsa **Modo seco**. Sin dejar cambios, comprueba que:

- el plan que se aplicará es **exactamente el revisado**: desde la versión 1.3.0 se guarda completo y se aplica sin
  volver a leer el origen (los planes anteriores se vuelven a planificar y, si el origen cambió, hay que planificar
  de nuevo);
- el destino **no tiene ya** tablas o vistas con los nombres de las tablas o vistas del plan;
- las **vistas** se pueden crear (en PostgreSQL y SQL Server, creándolas en una transacción que se deshace; en el
  resto, comprobando la sintaxis);
- no hay FK entre tipos distintos que el destino rechace;
- desde la 3.11.0, el destino admite las **tablas, índices y claves**. En PostgreSQL y SQL Server se crean todos en una
  transacción que se deshace. En MySQL, MariaDB y Oracle el DDL no se puede deshacer: solo se revisan las reglas
  conocidas (tipos largos en claves e índices, tamaño de la fila) y el informe muestra **Comprobación parcial**;
- desde la 3.15.0, existen el **charset y la collation** que llevarán las tablas y caben en ellos las claves de texto. El
  informe dice cuáles son y de dónde salen, y avisa si el charset no es Unicode;
- desde la 3.15.0, existen las **tablas a las que apuntan las claves** del plan. Que falten no impide aplicar.

### Base de datos de destino

Desde la 3.15.0, con MariaDB, MySQL, PostgreSQL y SQL Server, el desplegable **Base de datos** lista las del servidor. Sale
la de la conexión; las del sistema no aparecen. Si la lista no se puede leer, se escribe a mano. En Oracle no se elige: el
destino es el usuario de la conexión.

El modo seco vale solo para la base en la que se hizo. Si la conexión pasa a apuntar a otra, o si cambian el charset o la
collation de la base, hay que repetirlo (`target_changed`).

**Crear base de datos…** la crea vacía y la deja elegida. La pueden crear los mismos que aplican, si el usuario de la
conexión tiene permiso en el servidor. Propone el charset y la collation del plan; si no fija ninguno, `utf8mb4` en MariaDB
y MySQL, `UTF8` en PostgreSQL y la collation del servidor. En SQL Server el charset va dentro de la collation (las `_UTF8`
guardan UTF-8). La creación queda en la auditoría (`database.create`), también si el servidor la rechaza.

### Claves a tablas que faltan

El modo seco lista las claves que apuntan a una tabla o columna que el destino no tiene, con el schema del origen. En
MariaDB, MySQL y SQL Server avisa también si el tipo o la collation no coinciden. Al aplicar, **No crear…** (marcada) las
deja fuera y guarda su SQL en `outputs/sql/pendientes.sql`. Sin marcar, esas sentencias fallan.

## 3. Aplicar

Con un modo seco **correcto de la última hora** sobre esa conexión y esa base, **Aplicar…** abre la confirmación: elige
qué hacer si falla una sentencia, marca que entiendes que **no es atómico** y escribe el destino (el alias, o
`alias/base` si la base no es la de la conexión).

| Si falla una sentencia | `on_error` | Qué hace |
|---|---|---|
| Deshacer (elegida en la pantalla) | `undo` | Sigue con las demás, lista todos los fallos y después borra lo que creó esa ejecución |
| Continuar | `continue` | Sigue con las demás y lista todos los fallos. Lo creado queda |
| Parar (por defecto en la API) | `stop` | Se detiene. Lo anterior queda |

Con algún fallo la ejecución termina **fallida** en los tres casos. El informe lista cada sentencia que falló con el mensaje
del motor y, en MariaDB y MySQL, la causa que el servidor guarda aparte (`SHOW WARNINGS`). Las que fallan porque falló otra
llevan **Consecuencia de la N**. Si no falla nada, o si se cancela, **Deshacer** no borra nada.

El detalle de la aplicación tiene el informe y el rastro de auditoría (`outputs/audit/migracion.jsonl`: una línea por
sentencia con su duración y resultado). Las aplicaciones no se relanzan: para repetir, lanza un modo seco nuevo
desde el plan. No se puede escribir dos veces a la vez en la misma base, tampoco desde un volcado o una carga.

Mientras se aplica, el detalle muestra el avance por sentencia («Sentencias: 3 de 12 (CREATE TABLE …)»). Una
aplicación **en curso se puede cancelar, pero solo entre sentencias**: tras confirmarlo, termina la sentencia en
curso y se detiene antes de la siguiente. Las ya aplicadas **quedan en el destino** y el informe dice cuántas; después
se puede [borrar lo creado](#4-borrar-lo-creado). La web nunca corta una sentencia a medias; solo el tiempo máximo de las ejecuciones
(`UBW_JOB_TIMEOUT_SECONDS`) detiene el proceso igualmente: lo aplicado hasta entonces está en `migracion.jsonl`.

Con destino PostgreSQL y **Schema destino**, los conflictos se buscan en ese schema, que es donde el script crea las
tablas.

## 4. Borrar lo creado

Desde la 3.15.0, una aplicación **fallida o cancelada** que dejó algo en el destino ofrece **Comprobar qué se borraría**.
También las anteriores a la 3.15.0 y las que murieron sin escribir el informe: entonces lo aplicado se lee de
`migracion.jsonl`. Hacen falta el permiso «Aplicar DDL», ser propietario y que la conexión no sea de solo lectura.

1. La comprobación (`migrate_undo` en modo seco) lista lo que se borraría y lo que se queda, sin tocar nada.
2. Desde ella, durante una hora, **Borrar…** pide escribir el destino y borra. Antes de cada tabla se vuelve a mirar que
   siga vacía.

Reglas, iguales que en **Deshacer**:

- solo se borra lo que creó esa ejecución: vistas, tablas y, en Oracle, secuencias. Nunca con `CASCADE`;
- la base de datos **no se borra nunca**, aunque se creara desde aquí;
- lo que se queda lleva su motivo:

| Motivo | Significa |
|---|---|
| `has_rows` | La tabla tiene filas |
| `changed` | Sus columnas ya no son las del plan: alguien la cambió o la recreó |
| `referenced` | Otra tabla que no se borra apunta a ella |
| `missing` | Ya no existe |
| `table_not_created` | Un índice o una clave sobre una tabla que no creó esta ejecución |
| `in_use`, `unsupported`, `error` | La usa algo que se queda, no se sabe deshacer o el motor no dejó borrarla |

No se ofrece borrar una aplicación si **otra posterior** creó las mismas tablas en esa base, ni si la conexión ya apunta a
otra (en las anteriores a la 3.15.0, si se asoció al proyecto después).

## Errores frecuentes

| Código | Causa | Qué hacer |
|---|---|---|
| 403 al lanzar | Sin el permiso «Aplicar DDL» o sin ser propietario | Pídelo a un administrador o al propietario |
| `plan_changed` | El plan guardado no es el revisado, se generó con otra versión de util_bbdd o (planes anteriores a la 1.3.0) el origen cambió | Planifica de nuevo y revisa |
| `target_conflict` | El destino ya tiene tablas o vistas con esos nombres | Bórralas o usa otro schema/BD destino |
| `fk_type_mismatch` | FK entre tipos distintos con destino MariaDB/MySQL (planes anteriores a la 1.3.0) | Planifica de nuevo |
| `view_invalid` | Una vista no se puede crear en el destino | Revisa su SQL (o usa *Copiar sin cambios*) |
| `object_invalid` | El destino rechaza una tabla, un índice o una clave; el informe los lista | Suele ser un texto largo en una clave: elige un tipo con longitud en **Tipos elegibles** y replanifica |
| `apply_partial` | Falló alguna sentencia al aplicar | Lee la causa en el informe. Usa [Borrar lo creado](#4-borrar-lo-creado), corrige y vuelve a aplicar |
| `apply_undone` | Falló alguna sentencia con **Deshacer** | El informe dice qué falló, qué se borró y qué se quedó |
| `target_changed` | La conexión, la base, su charset o su collation ya no son los del modo seco | Repite el modo seco |
| `collation_missing` | El servidor no tiene ese charset o esa collation, o no van juntos | Planifica con valores que tenga |
| `key_too_long` | Una clave de texto no cabe con ese charset (3 072 bytes en InnoDB) | Acorta la columna, usa otro charset o elige otro tipo |
| `undo_failed` | No se pudo borrar todo | El informe dice qué queda y por qué |
| `invalid_params` «Ninguna tabla ni vista … casa con el filtro» | Los patrones no dejan nada del schema | Usa **Probar patrones** antes de lanzar |
| `TABLE_ROW_TOO_LARGE` en el plan, error 1118 al aplicar | La fila de la tabla no cabe en MariaDB/MySQL. Es `ERROR` si supera los 65535 bytes, aunque se haya elegido `warn`; si solo supera la página de InnoDB, `warn` lo deja en `WARNING` | Planifica con *Filas que no caben* = `fit`, pasa columnas a `TEXT`/`BLOB` en *Tipo por columna* o quita columnas de índices y claves |
| `invalid_params` «Tipo por columna: …» | La columna no existe (o hay varias con ese nombre), es una FK hacia otra tabla del plan o el tipo no es una alternativa suya | Elige el tipo desde **Tipos elegibles** del plan |
