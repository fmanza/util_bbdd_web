# Carga bulk desde fichero

Guía de uso de la carga bulk (desde la 0.10.0, Fase 9). **Inserta, actualiza o borra** filas de una tabla a partir
de un fichero CSV o Excel, con `BulkCrud` de util_bbdd. La tabla destino debe existir. Diseño de seguridad:
[ADR-010](../adr/ADR-010-carga-bulk.md).

## 1. Subir el fichero

En el proyecto, pestaña **Carga** (rol editor) → *Ficheros*: elige un `.csv`, `.csv.gz` (CSV comprimido con gzip), `.xlsx` o `.parquet` y **Subir**.

- Tamaño máximo por fichero: el que se ve junto al selector (50 MB por defecto; un administrador lo cambia en
  *Administración → Almacenamiento → Carga de ficheros*, hasta 2048 MB, sin reiniciar). En el mismo apartado se
  fijan el tamaño máximo descomprimido de un Excel, un `.csv.gz` o un Parquet (300 MB por defecto) y las filas máximas de un fichero (1 000 000
  por defecto). Cuentan para la cuota del propietario del proyecto. Un fichero mayor que el máximo se avisa antes de
  enviarlo.
- La subida muestra su **progreso** y se puede **cancelar**. Al terminar de enviarse se comprueba el contenido, que en
  un fichero grande lleva unos segundos.
- **Ficheros grandes: `.csv.gz` o Parquet.** Un CSV (también comprimido) o un Parquet se leen y se cargan por
  bloques, sin tenerlos enteros en memoria. Con 50 MB por fichero, un CSV de 1 000 000 de filas no suele caber (77 MB
  con 8 columnas); comprimido con gzip ocupa 25 MB y en Parquet 38 MB. Un `.csv.gz` se descomprime en cada lectura
  (unos 0,5 s más por cada millón de filas y lectura); un Parquet es el más rápido de leer y conserva sus tipos (enteros,
  decimales, fechas), sin separador ni codificación que elegir. Un Excel se lee
  entero, una vez en la vista previa y otra en la carga. Desde la 3.1.0 lo lee calamine y el libro se abre una sola
  vez por lectura: con 100 000 filas, 1 s (antes, 6 s) ([rendimiento](#rendimiento-por-motor)).
- **Un libro, una hoja.** Abrir un Excel obliga a leer los textos de **todas** sus hojas (Excel los guarda juntos),
  aunque se cargue una sola: una hoja de 400 filas en un libro con otra de 1 000 000 tarda lo que el libro entero. Sube
  un libro con solo la hoja que vas a cargar, o un CSV.
- Se comprueba el **contenido real**: un `.xlsx` con macros, un fichero binario con extensión `.csv`, un zip que no
  es Excel, un `.csv.gz` que no es gzip o está dañado, un Parquet con columnas anidadas (`struct`, `list`, `map`) o
  con más filas de las permitidas se rechazan. Un `.csv.gz` o un Parquet que leídos pasan del tamaño descomprimido
  máximo, también.
- Los ficheros se borran a los **7 días** (`UBW_UPLOAD_RETENTION_DAYS`) salvo que una carga los use. Contienen datos
  de negocio: los ven los miembros del proyecto.

## 2. Vista previa (modo seco)

En *Nueva carga*:

| Campo | Efecto |
|---|---|
| Fichero, operación | **Insertar**, **Actualizar** (por clave primaria) o **Borrar** (por clave primaria) |
| Conexión, schema y tabla destino | Dónde se escribe. Al elegir la conexión se ofrecen sus schemas (sin los del sistema) y las tablas del schema elegido o, vacío, del de la conexión; también se pueden escribir. Si el catálogo no se puede leer (p. ej. conexión privada de otro miembro), se escriben a mano |
| Hoja / separador y codificación | Excel: hoja (la primera por defecto). CSV: el separador se detecta entre coma, punto y coma, tabulador y barra vertical (coma si no se reconoce) y la codificación probando UTF-8, Windows-1252 y Latin-1; se pueden fijar si las columnas salen juntas o hay caracteres raros (habitual: CSV de Excel en español, con `;`) |
| Columnas | Columna de la tabla para cada columna del fichero, o «no cargar». Si se puede leer la tabla, se ofrecen sus columnas y se propone la del mismo nombre. Si la cabecera repite un nombre, las repetidas llevan un número (`nombre.1`) y se avisa |
| Apartar filas | Las que el destino no admita van a `rechazos.csv` en vez de hacer fallar la carga. En SQL Server, un número o una fecha mal escritos detienen la carga igualmente: el servidor deshace la transacción entera. La vista previa los cuenta antes |
| Guardar en UTC las fechas con zona (3.9.0) | Desactivado: en una columna que no guarda la zona horaria, `2026-10-18T10:00:00+02:00` se guarda como `10:00`. Activado, como `08:00`. Las columnas con zona guardan el instante |
| Plan paralelo | util_bbdd reparte las filas en hilos si compensa; con más de un hilo **deja de ser atómica** |
| Comprobar el recuento del destino (3.1.0) | Activado: cuenta las filas de la tabla (`COUNT(*)`) en la vista previa y antes y después de cargar, para comprobar lo que util_bbdd confirmó y detectar escrituras de otros procesos. Recorre la tabla entera: con millones de filas cada recuento tarda segundos o minutos (23 M de filas en MariaDB: de 9 a 30 s). Desactivado, no se cuenta: ver [resultado](#4-resultado) |
| Desactivar los índices secundarios (solo insertar, 2.15.0) | Los índices **no únicos** de la tabla se desactivan antes de insertar y se reconstruyen al terminar, en la misma transacción. Más rápido con índices (en util_bbdd: Oracle −85 %, PostgreSQL −25 %, SQL Server −21 %), pero es **DDL en el destino**: ver [índices durante la carga](#indices-durante-la-carga). Con el plan paralelo, se desactivan una vez, antes de repartir las filas |
| Ids (solo insertar) | **Ajustar el contador de la clave primaria** (activado): tras cargar, lleva la secuencia, IDENTITY o AUTO_INCREMENT al máximo de la tabla, para que el siguiente alta no repita un id cargado. Desde la 3.9.0 solo avanza: si ya va por delante, no se toca. **Conservar los valores de columnas identity** (solo PostgreSQL): inserta los valores del fichero en columnas `GENERATED ALWAYS AS IDENTITY`; sin activarlo, la vista previa lo da como error. **Que la BD asigne los ids**: no envía las columnas de la clave primaria autoincrementales (AUTO_INCREMENT, SERIAL, IDENTITY) aunque vengan en el fichero (también vale ponerlas en «(no cargar)»); es incompatible con conservar los valores. El mapeo marca la clave primaria que asigna la BD y avisa si se va a cargar; la vista previa lo confirma (en SQLite, util_bbdd no la considera autoincremental y no la excluye) |

**Vista previa** lanza una ejecución que no escribe nada. Su detalle muestra las filas del fichero y de la tabla, las
**filas afectadas** (las que ya existen por clave primaria: en insert, posibles duplicados), las primeras filas tal
como se cargarán, las columnas ignoradas, el plan paralelo y el **SQL** que se ejecutaría (completo en Artefactos,
`carga_insert.sql`, `carga_update.sql` o `carga_delete.sql`, con vista previa resaltada y **Copiar SQL** desde la
1.17.0). Con más de 1 000 filas el SQL es **de muestra**: las primeras 1 000, y la cabecera del fichero lo dice. Las
validaciones, las filas y las filas afectadas cubren el fichero entero. En un fichero grande, las filas afectadas se
cuentan por bloques de 50 000 filas: una clave repetida en bloques distintos del fichero cuenta dos veces.

Desde la 2.14.0 la vista previa da también **avisos de rendimiento**, que no impiden cargar: SQL Server con el driver
`pymssql` (mucho más lento que `pyodbc` al insertar) y, sin plan paralelo, cuántos hilos usaría util_bbdd si lo marcas
([rendimiento por motor](#rendimiento-por-motor)). Desde la 2.15.0, al **actualizar**, avisa también si el UPDATE irá
**fila a fila** (de 2 a 12 veces más lento): al usuario de la conexión le falta el privilegio `TEMP` (PostgreSQL) o
`CREATE TEMPORARY TABLES` (MySQL/MariaDB) para la tabla temporal, no se pudo comprobar porque lo recibe por un rol
(MySQL/MariaDB), o la base de SQL Server tiene un nivel de compatibilidad inferior a 130 (sin `OPENJSON`). Con
«Desactivar los índices», dice cuántos se desactivarán y qué supone en ese motor. Desde la 3.1.0, si contar la tabla
destino tardó 5 s o más, lo avisa: la carga la contará dos veces más, salvo que repitas la vista previa sin «Comprobar
el recuento del destino». Sin esa opción, «Filas en la tabla» sale «sin contar».

Errores que impiden cargar: columnas que no existen en la tabla, columnas obligatorias sin valor en un insert, tabla
sin clave primaria o fichero sin ella en update/delete, o un update sin columnas además de la clave.

### Qué valor se guarda

Desde la 3.9.0 el tipo lo decide la **columna de la tabla**, no el contenido del fichero:

| En el fichero | Columna de texto | Columna numérica, lógica o de fecha |
|---|---|---|
| Celda vacía | NULL | NULL |
| `NA`, `null`, `None`, `N/A`… | Tal cual | NULL |
| `01234` | `01234` | `1234` |
| `2026-10-18` | `2026-10-18` | La fecha |
| `18/10/2026`, `1,5`, `uno` | Tal cual | Se envía como está y lo normal es que el motor lo rechace |

Escribe las fechas en formato ISO (`AAAA-MM-DD` y `AAAA-MM-DD HH:MM:SS`) y los decimales con punto. La vista previa avisa
de las columnas con valores que no son de su tipo y en **cuántas filas**, en todo el fichero; no impide cargar, porque
algún motor puede aceptar otro formato. También avisa si se perderá la zona horaria de alguna fecha.

Un número de un Excel o un Parquet que va a una columna de texto se guarda sin `.0` ni notación científica: `28001`, `10.5`.
Las fechas y los lógicos de un Excel hacia una columna de texto no se admiten: la vista previa falla. Da a esas
celdas formato de texto.

En un Excel, una celda con formato de número ya perdió los ceros de la izquierda en el propio libro: dale formato de texto.

## 3. Cargar

Requisitos (si falta alguno, el panel *Ejecutar la carga* explica cuál): permiso **«Escribir datos»** del
rol ([roles y permisos](usuarios_y_sesiones.md#roles-y-permisos)), ser **propietario** del proyecto, conexión destino **no** de solo lectura,
vista previa **sin errores** y de **menos de 60 minutos**.

La confirmación pide marcar que has revisado la vista previa y escribir el alias del destino; en **actualizar y
borrar**, también el **número de filas afectadas**; si el plan no es atómico (más de un hilo), aceptarlo. Si no
lo aceptas, util_bbdd carga en un solo hilo y en una sola transacción aunque el plan cambie al ejecutar. Si la vista
previa desactiva índices, también hay que aceptar el DDL sobre la tabla destino.

<a id="indices-durante-la-carga"></a>

### Claves foráneas en SQLite

Desde la 4.0.0 (util_bbdd 11.0.0), la carga comprueba las claves foráneas de SQLite, como en los demás motores:

- insertar una fila cuyo padre no existe la rechaza: carga antes las tablas referenciadas;
- **borrar una fila con `ON DELETE CASCADE` borra también sus filas hijas**. Antes quedaban huérfanas.

### Índices durante la carga

Con «Desactivar los índices secundarios», util_bbdd (`bulk_insert_from_chunks(disable_indexes="secondary")`) trata
solo los índices **no únicos**; la clave primaria y los únicos se mantienen. Lo que pasa en cada motor:

| Motor | Qué hace | Mientras dura | Si falla o se cancela |
|---|---|---|---|
| PostgreSQL | Borra los índices y los vuelve a crear desde su DDL | Tabla bloqueada (`ACCESS EXCLUSIVE`): ni lecturas de otras sesiones | Se deshace con la transacción: los índices vuelven como estaban |
| SQL Server | `DISABLE` y `REBUILD` | Tabla bloqueada (`Sch-M`) | Igual que PostgreSQL |
| Oracle | `UNUSABLE` y `REBUILD` | El DDL **confirma** la transacción antes de cargar y al reconstruir | util_bbdd los reconstruye; si la ejecución se **corta por el límite de tiempo**, quedan `UNUSABLE`: ejecuta `sql/reconstruir_indices.sql` (en Artefactos, escrito antes de cargar) |
| MySQL, MariaDB (InnoDB) | Nada: borrar un índice confirmaría la transacción y la carga de la web es atómica | — | — |
| SQLite | Nada (no lo admite) | — | — |

El resultado lista cada índice y cómo quedó (reconstruido, vuelto a crear, no se pudo restaurar, no se desactivó). Si
alguno **no se pudo restaurar**, las filas están cargadas pero las consultas que usan ese índice irán lentas o
fallarán hasta reconstruirlo: el resultado lo avisa en rojo.

Sin plan paralelo, la carga lee el fichero por bloques y lo envía en **una sola transacción** (con «Apartar filas»
incluido). Con un plan paralelo de más de un hilo, si aceptas que no sea atómica, insertar reparte los bloques entre los
hilos, y actualizar o borrar junta el fichero en memoria para repartirlo: la vista previa avisa si es grande (más de
200 MB). Desde la 2.14.0, si el plan es de un hilo o no lo
aceptas, va por bloques como sin plan paralelo.

La carga usa el fichero y los parámetros de la vista previa. Antes de escribir comprueba de nuevo el fichero, la
conexión, la estructura de la tabla y, en actualizar y borrar, que las filas afectadas sigan siendo las confirmadas:
si algo cambió, falla con `preview_changed` sin tocar nada. Al insertar no las vuelve a contar (desde la 2.14.0): ya
las contó la vista previa y no deciden nada; `result.json` las deja en `null`. No se puede cargar mientras haya otra
escritura (migración, volcado o carga) sobre la misma base de datos, también desde otro proyecto o con otra conexión
(3.9.0). Se comparan los datos de la conexión: una IP y el nombre del mismo servidor cuentan como distintos.

Mientras carga, el detalle muestra las filas enviadas («Filas: 5000 de 20000 (clientes)»).

> Una carga **en curso se puede cancelar** (con confirmación): para **entre lotes**. Sin plan paralelo va en una sola
> transacción y **se deshace entera**: no queda nada en el destino. Con plan paralelo, las particiones ya terminadas
> quedan confirmadas y el resultado dice cuántas filas. Si se agota el tiempo máximo (6 h por defecto, ajustable en
> *Administración → Límites de las ejecuciones*), el proceso se termina a mitad: la transacción en curso la deshace el motor.

## 4. Resultado

Filas del fichero, **filas insertadas, actualizadas o borradas**, filas de la tabla antes y después, filas apartadas,
el error (solo la primera línea del motor, sin valores) y, si fue paralela, cada partición. Insertadas y borradas son
lo que cambió el recuento de la tabla; actualizadas, las filas enviadas sin rechazo (incluyen las claves que no
existían). Si **todas** las filas se apartan (p. ej. un insert con claves primarias que ya existen), el resultado avisa
de que no se cargó ninguna: mira el motivo en `rechazos.csv` y, para sobrescribirlas, usa **Actualizar**.

El recuento de la tabla sirve también de comprobación frente a las filas que util_bbdd dice haber confirmado (las
enviadas, incluidas las apartadas): si no cuadra (otro proceso escribió a la vez, un disparador…), el resultado lo
avisa. Artefactos: `result.json`, la auditoría de util_bbdd `carga.jsonl` y, si se apartaron filas, `rechazos.csv`
(datos de negocio). `preview.json`, `result.json` y `carga.jsonl` tienen vista previa resaltada (2.4.0); la extensión
`.jsonl` es de **JSON Lines**: un registro JSON por línea, un evento de la carga en cada una.

Sin «Comprobar el recuento del destino» (3.1.0) no se cuenta la tabla: «Filas antes» y «Filas después» salen «sin
contar», no hay comprobación y las filas aplicadas son las que util_bbdd confirmó, menos las apartadas; en un borrado,
como mucho las que coincidían por clave primaria justo antes de borrar (una clave que no existe no borra nada). El
resultado lo indica, y `result.json` lleva `"verify_counts": false`.

> **Destino MariaDB o MySQL con tablas grandes**: util_bbdd usa por defecto `read_timeout = 30` (segundos). Si el
> recuento de la tabla tras la carga tarda más, la carga sigue confirmada pero el resultado sale **sin verificar**:
> «Filas después» en «—», las filas aplicadas son las que util_bbdd confirmó y un aviso pide comprobar el destino. No
> repitas la carga sin contarlo. Para tablas de millones de filas, sube `read_timeout` (p. ej. `600`) en la conexión
> destino. Desde la 3.2.0, en MariaDB `query_timeout` corta también las escrituras: en la conexión destino déjalo en 0
> o con un valor holgado ([conexiones](conexiones.md#crear-una-conexión)).

## Rendimiento por motor

Medido el 2026-12-11 (2.13.2, util_bbdd 7.1.0) con la vista previa y la carga de la web: un CSV de 200 000 filas,
tabla de 10 columnas con 2 índices secundarios, contenedores Docker locales y una repetición. Sirve para comparar
motores y opciones; tu servidor, la red y la tabla cambian las cifras. Filas por segundo escritas en el destino:

| Motor (driver) | Insertar | Actualizar | Borrar |
|---|---|---|---|
| PostgreSQL (psycopg) | 118 000 | 44 000 | 476 000 |
| MySQL (PyMySQL) | 49 000 | 29 000 | 83 000 |
| MariaDB | 66 000 | 36 000 | 87 000 |
| SQL Server con `pymssql` (imagen por defecto) | 5 700 | 1 250 | 83 000 |
| SQL Server con `pyodbc` (imagen `WITH_ODBC=true`) | 42 000 | 26 000 | 142 000 |
| Oracle 23 Free | 27 000 | 8 700 | 8 100 |
| SQLite | 100 000 | 48 000 | 92 000 |

A eso se suman la lectura del fichero y las comprobaciones: en la 2.13.2, de 0,5 a 1,5 s por cada 200 000 filas
(4 s al actualizar o borrar en Oracle); la 2.14.0 quita casi todo al insertar.

- **SQL Server**: con `pymssql` la carga es 6 veces más lenta que con `pyodbc` al insertar y lo era 18 al actualizar
  (161 s frente a 9 s); desde util_bbdd 7.2.0 (web 2.15.0) el UPDATE va por `OPENJSON` con los dos drivers (pymssql
  −96 %) si el nivel de compatibilidad de la base es 130 o más. Para cargas grandes, construye la imagen con `WITH_ODBC=true`
  ([variantes de imagen](deployment.md#variantes-de-imagen)) y elige `pyodbc` en la conexión
  ([conexiones](conexiones.md)). La vista previa lo avisa.
- **Plan paralelo**: al insertar, util_bbdd reparte en 4 hilos en MySQL (1,35 veces más rápido), MariaDB (2),
  SQL Server con `pyodbc` (1,7) y con `pymssql` (2,4); en PostgreSQL, Oracle y SQLite deja un hilo. Al actualizar
  200 000 filas deja un hilo en todos (medido con util_bbdd 7.1.0); desde util_bbdd 8.1.0 (web 3.2.0), en SQL Server
  el UPDATE paralelo se activa a partir de 200 000 filas. Si no lo marcas, la vista previa avisa cuando util_bbdd lo repartiría. Con más
  de un hilo **no es atómico**.
- **Excel**: desde la 3.1.0 lo lee calamine. Medido el 2026-12-15: 100 000 filas en 1 s (openpyxl, 6 s) y 1 000 000
  en 11 s (47 s), con los mismos datos. Abrir el libro lee los textos de todas sus hojas: con un libro de 65 MB y
  3 M de textos distintos, 1 s por apertura (openpyxl, 14 s) aunque la hoja cargada tenga 400 filas. Para ficheros
  grandes, mejor CSV.
- **Tablas destino grandes**: «Comprobar el recuento del destino» hace un `COUNT(*)` en la vista previa y dos en la
  carga, que recorren la tabla. Medido el 2026-12-15 en MariaDB con 23 M de filas y 128 MB de `innodb_buffer_pool_size`:
  de 9 s (en caché) a unos 30 s cada uno, frente a 0,23 s del INSERT de 400 filas. Si no necesitas la comprobación,
  desactívala; la vista previa avisa cuando su recuento tarda 5 s o más.
- **Clave primaria compuesta**: contar las filas afectadas cuesta de 7 a 11 veces más por clave que con una simple
  (en PostgreSQL, unos 45 s por millón de claves). Lo hace la vista previa y, al actualizar o borrar, también la carga.
- **Oracle**: actualizar y borrar ejecutan una sentencia por fila (`executemany`); la tabla mide util_bbdd 7.1.0, y
  en 8.1.0 sigue igual (G74 se cerró medido, sin cambio). Desde util_bbdd 8.1.0 (web 3.2.0, G73), la vista previa y la
  carga UPDATE/DELETE cuentan las coincidencias con clave primaria simple en mucho menos tiempo: −97 % en Oracle 23 y
  −94 % en Oracle 11.
- **Índices secundarios**: cada índice encarece insertar. Desde la 2.15.0 (util_bbdd 7.2.0, G71) se pueden
  desactivar durante la carga ([índices durante la carga](#indices-durante-la-carga)); util_bbdd midió −85 % en
  Oracle, −25 % en PostgreSQL y −21 % en SQL Server, y ningún cambio en InnoDB.
- **UPDATE fila a fila**: sin el privilegio de la tabla temporal (`TEMP` en PostgreSQL, `CREATE TEMPORARY TABLES` en
  MySQL/MariaDB) el UPDATE va fila a fila, de 2 a 12 veces más lento; la vista previa lo avisa desde la 2.15.0.

## Errores frecuentes

| Código | Causa | Qué hacer |
|---|---|---|
| 413 al subir | Fichero mayor que el límite (o el proxy lo corta antes) | Divide el fichero; en el proxy, `client_max_body_size` |
| 415 / 422 al subir | Extensión no admitida, contenido que no corresponde o Excel con macros | Guarda como `.csv` o `.xlsx` sin macros |
| «El CSV tiene filas con más campos que la cabecera» | Un separador de más al final de cada fila, o decimales con coma sin comillas en un CSV separado por comas | Quita el separador, entrecomilla los decimales o exporta con `;` y punto decimal |
| «El libro de Excel no cabe en memoria al leerlo» | Celdas sueltas muy alejadas de los datos: se reserva todo el rectángulo | Bórralas o copia los datos a un libro nuevo |
| `invalid_file` | No se pudo leer (codificación, separador, hoja) o supera `UBW_BULK_MAX_ROWS` | Fija separador y codificación, o divide el fichero |
| 403 al cargar | Sin «Escribir datos» o sin ser propietario | Pídelo a un administrador o al propietario |
| 409 al cargar | La vista previa tiene errores u otra escritura en curso sobre el destino | Corrige y repite la vista previa, o espera |
| 422 «número de filas» | `confirm_rows` distinto de las filas afectadas | Escribe el número que muestra la vista previa |
| `preview_changed` | Cambiaron la tabla, el mapeo o las filas afectadas | Repite la vista previa |
| `bulk_failed` | El motor rechazó la operación (todo o nada sin paralelo) | Lee el error; prueba con «Apartar filas» |
| `bulk_partial` | Falló alguna partición de una carga paralela; las demás quedaron | Revisa las particiones y corrige el destino |
