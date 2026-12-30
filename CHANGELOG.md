# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones según
[SemVer](https://semver.org/lang/es/). Hasta 1.0, una MINOR por fase del ROADMAP.

## [Unreleased]

### Added

- **Oracle en modo thick**: el contenedor avisa en el log al arrancar si `UBW_ORACLE_CLIENT_DIR` está definida y la imagen no tiene `libaio.so.1`.
- **Oracle en modo thick**: si el Instant Client no carga, la prueba de conexión y las ejecuciones lo dicen («El servidor no puede cargar el Oracle
  Instant Client…», código `oracle_client_failed`) en vez de «No se pudo conectar». Necesita util_bbdd 11.3.0; con la 11.2.7 el mensaje no cambia.
- **Administración → Imagen del servidor** (permiso *Administrar ejecuciones*; `GET /api/v1/admin/server-image`): qué variantes tiene la imagen
  instalada (Oracle thick, SQL Server por ODBC y HSQLDB) y qué pieza le falta a cada una.

### Removed

- Código interno sin uso, incluida una segunda copia de la regla de permiso para aplicar migraciones (la vigente es `check_apply`).

## [4.1.4] - 2026-12-30

### Fixed

- **Volcado hacia Oracle** (util_bbdd 11.2.7): una columna de números con coma flotante no se cargaba en una de **texto** si alguno no cabe en un
  `NUMBER` de Oracle, como `1.5e300` (`DPY-4003`).

## [4.1.3] - 2026-12-29

### Fixed

- **Volcado y carga hacia PostgreSQL** (util_bbdd 11.2.6): una columna de números con coma flotante no se cargaba en una **entera** aunque sus
  valores no tuvieran decimales (`invalid input syntax for type integer: "1.0"`). Un valor con decimales sigue dando el error: no se redondea.
- **Volcado y carga hacia SQLite** (util_bbdd 11.2.6): una columna decimal no se cargaba en una entera, `JSON`, `BLOB` o sin tipo.

## [4.1.2] - 2026-12-29

### Fixed

- **MariaDB** (util_bbdd 11.2.5): un entero que no cabe en 64 bits se podía guardar como **otro número**, sin error
  (`100000000000000000000` como `18446744073709551615`), por ejemplo al volcar un `NUMBER` de Oracle. Si era la clave, borrar por ella podía
  quitar la fila de ese otro número.
- **Volcado y carga hacia SQL Server** (util_bbdd 11.2.5): un `FLOAT` que va a una columna de **texto** se podía quedar en seis cifras, sin
  error (`1234567.891` como `1.23457e+006`). Ahora conserva todas.

**Lo guardado antes no se corrige solo**: revisa esas columnas o repite la carga.

## [4.1.1] - 2026-12-29

### Fixed

- **Volcado hacia SQL Server** (util_bbdd 11.2.4): los decimales que van a una columna de **texto** se guardan como en el origen. Antes,
  `1.5` podía quedar como `1.50` y, si entre la parte entera y la decimal sumaban más de 38 cifras, se perdían decimales, sin error. **Lo
  volcado antes no se corrige solo**: revisa esas columnas o repite el volcado.

## [4.1.0] - 2026-12-29

### Security

- **SQL libre**: se rechazan más consultas. Una que hoy funcione puede dejar de hacerlo:
    - **PostgreSQL**: las comprobaciones valen también con `standard_conforming_strings` desactivado.
    - **MySQL y MariaDB**: `INTO` y los comentarios ejecutables se detectan con cualquier `sql_mode` del servidor, y no se admite `LOAD_FILE`.
      Un texto que contenga `/*!` sí se admite ahora.
    - **SQL Server**: las funciones que leen ficheros del servidor o dicen cuáles hay, `NEXT VALUE FOR` y las tablas de servidores vinculados.
    - **Oracle**: `secuencia.NEXTVAL` y los enlaces a otra base (`tabla@enlace`). También en las queries nombradas que ya estén guardadas.

### Added

- **Carga masiva**: si la cabecera repite un nombre de columna, un aviso lo dice y nombra las columnas repetidas. En la API,
  `renamed_columns` en la información del fichero.
- **Migración**: textos en los dos idiomas para las columnas que pierden precisión, los autoincrementales que pasan a columnas normales
  y las restricciones que el origen tiene desactivadas.
- **Volcado**: aviso cuando el usuario de la conexión no ve todas las tablas de un destino MariaDB o MySQL que se va a vaciar.

### Changed

- **Aspecto**: azules, verdes, rojos y textos atenuados más oscuros en claro, y bordes y foco más visibles en los dos temas, para llegar al
  contraste de WCAG 2.2 AA.
- util_bbdd 11.2.2 (incluye de la 11.1.0 a la 11.2.1). Lo que más se nota:
    - **Volcado de MySQL o MariaDB**: un `TIME` hacia una columna de texto se guarda como `01:30:00`. **Lo cargado antes sigue como
      `P0DT1H30M0S`.**
    - **Carga masiva en PostgreSQL**: los lógicos hacia una columna de un carácter se guardan como `1` y `0`, no como `t` y `f`. **Una
      columna ya cargada puede tener las dos formas.**
    - **Comparación**: las claves foráneas de las tablas nuevas van al final del script SQL.
    - **Migración hacia SQL Server**: se omiten, con un aviso, las acciones en cascada que el servidor rechaza (error 1785).

### Fixed

- **Carga masiva en Oracle**: un lógico hacia una columna de texto daba error. Ahora se carga.
- **Comparación, informe HTML**: los textos llegan al contraste mínimo de WCAG 2.2 AA.
- **SQL libre en SQL Server**: se admite `OPTION (USE HINT ('…'))`.
- **Accesibilidad**:
    - **Teclado**: el foco vuelve a su sitio al cerrar un diálogo, al borrar una fila y tras un error de inicio de sesión. La sección
      «Administración» del menú se despliega con teclado y los contadores que filtran muestran el foco.
    - **Lectores de pantalla**: tienen nombre los botones de cerrar y de quitar un fichero, y se anuncian las cargas, las búsquedas sin
      resultados, «Copiado» y el fin de una subida.
- **Conexiones**: probar una con un nombre de host no válido daba un error interno. Ahora responde que no se pudo conectar.
- **Conexiones SQLite de solo lectura**: si el fichero no existe, la conexión falla. Antes se creaba vacío y la prueba salía bien.
- **Conexiones Oracle**: un DSN con dos `HOST` en la misma dirección se rechaza al guardar.
- **Carga masiva**: dos columnas que solo se diferenciaban en los espacios del nombre no se podían asignar por separado.
- **Volcado, restaurar constraints**: si la conexión apunta ahora a otra base de datos, se dice y se conserva lo pendiente. Antes se daba por
  restaurado sin hacer nada.

## [4.0.2] - 2026-12-27

### Security

- util_bbdd 11.0.2, en las comparaciones de esquemas:
    - **Script SQL de PostgreSQL**: el nombre de una función o un procedimiento con un paréntesis salía en parte sin citar en su `DROP`, y podía
      añadir sentencias al script. Ahora se cita entero. **Revisa los scripts generados con versiones anteriores antes de ejecutarlos.**
    - **Informe Markdown**: un comentario de la base de datos con llaves podía acabar como atributo HTML al publicarlo en un sitio web. Ahora
      las llaves se escapan.

## [4.0.1] - 2026-12-27

### Changed

- util_bbdd 11.0.1. Corrige fallos de las conexiones async, de escrituras en MariaDB y de Engine compartidos entre hilos, que la web no usa:
  sin cambios visibles.

## [4.0.0] - 2026-12-27

Sin cambios en la API. Es MAJOR porque una conexión con certificados TLS mal combinados deja de conectar, y una carga en SQLite puede
borrar también filas hijas.

### Changed

- util_bbdd 11.0.0.
- **Conexiones con certificados TLS**: un `tls_ca`, `tls_cert` o `tls_key` que el `tls_mode` elegido no usa es un error al guardar y al
  conectar, y el formulario señala el campo. **Una conexión guardada así deja de conectar hasta que la corrijas.** Antes conectaba sin
  validar el servidor.
- **Carga masiva en SQLite**: comprueba las claves foráneas. Rechaza las filas sin padre, y **borrar una fila con `ON DELETE CASCADE`
  borra también sus filas hijas**.
- **Volcado a SQLite**: apaga las claves durante la carga, las enciende al terminar y muestra las filas huérfanas en el resultado. Una
  tabla que se vacía y a la que apunta otra que no se vuelca queda en error, sin vaciarse.
- **Volcado, vistas previas guardadas**: hay que repetirlas. La comprobación cubre ahora también las columnas que se copian.

## [3.19.0] - 2026-12-27

### Added

- **Volcado, índices durante la carga**: el resultado avisa de los índices del destino que no se pudieron reconstruir, con su error.
  Antes solo salían en el log.

### Changed

- util_bbdd 10.8.0.
- **Migración, vistas**: una vista con una función que no existe o no da lo mismo en el destino se copia sin reescribir, con un aviso.
  Puede fallar al crearse: revisa esos avisos y pasa el modo seco antes de aplicar.
- **Migración, planes guardados**: conservan las vistas como las tradujo la versión anterior. Vuelve a planificar.
- **Migración, decimales por encima del máximo del destino**: se ajustan con un aviso, conservando primero las cifras enteras. Antes la
  tabla fallaba al crearse.
- **Migración, claves foráneas con el mismo nombre en dos tablas**: la segunda se renombra, con el aviso `FK_RENAMED`.
- **Oracle, columnas `INVISIBLE`**: se leen, se migran (como visibles) y se vuelcan si el destino las tiene. Repite las vistas previas
  guardadas de esas tablas.
- **Volcado**: un error no previsto en una tabla la deja en error y el volcado sigue con las demás. Las claves foráneas a otro schema
  pueden cambiar el orden de carga y obligar a repetir una vista previa guardada.
- **Comparación**: columnas, índices, claves, vistas y rutinas que solo difieren en mayúsculas, si no se sabe cuál corresponde a cuál,
  salen como elementos sin comparar.
- **Documentación**: la primera comparación con una generación anterior puede marcar cambios que no lo son, una sola vez.

### Fixed

- **Migración, vistas que devolvían otros datos sin avisar.** **Si has migrado vistas con una versión anterior, compáralas con el
  origen**, sobre todo si usan `AVG` de enteros, `GREATEST` o `LEAST` con `NULL`, textos `CHAR(n)`, `LIKE` con escapes o corchetes,
  `CAST(… AS CHAR)` de MySQL, o textos de otros alfabetos hacia SQL Server.
- **Migración desde MariaDB con un usuario que solo tiene `SELECT`**: conserva `ON DELETE` y `ON UPDATE`, que se perdían.
- **Migración**: ya se crean las vistas con columnas que se llaman como una palabra reservada, y las tablas de MySQL con la fecha actual
  por defecto en una columna `DATE`.
- **Script SQL de la comparación**: usa los nombres del destino si solo cambian en mayúsculas, y elimina las vistas antes que las tablas
  que usan.
- **Grafos y documentación**: una clave foránea a otro schema ya no se dibuja hacia la tabla local del mismo nombre.

## [3.18.11] - 2026-12-27

### Changed

- util_bbdd 10.7.0 (incluye los cambios de la 10.6.0).
- **Migración, vistas**: una vista con algo que no tiene equivalente comprobado en el destino se copia sin reescribir, con un aviso que
  dice el motivo. Antes se daba por reescrita aunque devolviera otros datos. La vista copiada puede fallar al crearse, y entonces se
  aplica lo elegido en *Si falla una sentencia* (por defecto en la pantalla, deshacer todo lo creado): **revisa esos avisos y pasa el
  modo seco antes de aplicar**.
- **Migración, planes guardados**: vuelve a planificar los hechos con una versión anterior. Algunos ya no se aceptan, y los demás
  conservan las vistas como se tradujeron entonces.
- **Migración desde MySQL o MariaDB**: una clave foránea hacia un índice no único impide aplicar el plan, salvo hacia MariaDB.
- **Comparación de esquemas**: pueden salir diferencias que antes no se veían, en claves foráneas a otro schema y en columnas `NUMBER`
  de Oracle frente a otro motor. En SQL Server, el script usa `CREATE OR ALTER` para las vistas y rutinas modificadas y necesita
  SQL Server 2016 SP1 o posterior.
- **Volcado y carga con columnas que solo difieren en mayúsculas**: si no se sabe a cuál va cada una, la operación falla antes de
  escribir nada.

### Fixed

- **Migración**: vistas que se creaban y devolvían otros datos sin avisar. **Si has migrado vistas con una versión anterior,
  compáralas con el origen**, sobre todo si tienen aritmética de fechas, `ROWNUM`, `TOP … PERCENT`, `WITH TIES`, conversiones de tipo,
  textos concatenados con números o fechas, o `NOT ILIKE` de PostgreSQL hacia SQL Server, que daba las filas contrarias.
- **Migración**: las tablas con una clave foránea hacia una clave `UNIQUE` ya se crean, y también las de MySQL y MariaDB cuyo
  `AUTO_INCREMENT` no es la primera columna de la clave primaria.
- **Script SQL de la comparación**: podía cambiar los textos que contienen el nombre del schema (`'dbo.example.com'`). **Si has
  aplicado un script a columnas con textos así, revisa sus valores por defecto y sus `CHECK`.** También corrige sentencias que
  fallaban en SQL Server, Oracle y MySQL.
- **Volcado y carga con columnas que solo difieren en mayúsculas**: cada valor va a su columna. Antes uno se podía perder.
- **Volcado de columnas `DOMAIN` de PostgreSQL**: ya no cambia los intervalos ni pierde dígitos en JSON.
- **Borrado por fichero con claves `UUID` binarias**: borra las filas pedidas. En MySQL y MariaDB no borraba ninguna, sin error.

## [3.18.10] - 2026-12-26

### Changed

- util_bbdd 10.5.0.
- **Comparación de esquemas con un usuario que no lo ve todo** (Oracle, SQL Server, MySQL y MariaDB): las tablas, vistas y rutinas que
  solo aparecen en un lado y que el usuario del otro quizá no puede ver salen en «elementos sin comparar», y no como diferencias. En
  Oracle le pasa a cualquier usuario con `SELECT` concedido tabla a tabla.

### Fixed

- **Script SQL de la comparación**: podía llevar el `DROP` de tablas, vistas, rutinas, columnas o claves foráneas que existen, si el
  usuario de la conexión de origen no tenía permiso para verlas. **Si has generado un script con un usuario limitado, revísalo antes
  de ejecutarlo.**
- **Comparación en MariaDB con un usuario que solo tiene `SELECT`**: las claves foráneas con `ON DELETE` u `ON UPDATE` ya no salen como
  modificadas.
- **Carga masiva en SQL Server con un usuario sin el permiso `VIEW DEFINITION`**: la vista previa ya no pide las columnas con valor por
  defecto, y la carga ya no falla si el fichero trae una columna calculada.

## [3.18.9] - 2026-12-25

### Changed

- util_bbdd 10.4.0.
- **Migración desde SQL Server**: las columnas `geography` y `geometry` se crean como `GEOMETRY` en PostgreSQL, MySQL y MariaDB, y
  como `CLOB` en Oracle, con un aviso. Antes eran texto. En PostgreSQL hace falta la extensión PostGIS; si no la tienes, elige otro
  tipo de destino para la columna.
- **SQL Server con un usuario sin el permiso `VIEW DEFINITION`**: los valores por defecto, las columnas calculadas, los `CHECK` y las
  condiciones de índice que no se pueden leer salen como `<expresión>` en el explorador y la documentación. Antes no aparecían.

### Fixed

- **Comparación de esquemas de SQL Server**: lo que un usuario no puede leer en alguno de los dos lados sale en «elementos sin
  comparar», y no como diferencia. El script SQL deja comentadas las sentencias que dependen de ello.
- **SQL libre y queries nombradas**: un campo de texto o binario largo que el motor no puede leer da un error. Antes la celda
  llegaba vacía.
- **Documentación en Markdown con rutinas sobrecargadas**: `catalog.json` guarda cada una con su firma.

## [3.18.8] - 2026-12-25

### Changed

- util_bbdd 10.3.0.

### Security

- **SQL libre y queries nombradas en PostgreSQL**: se rechazan más funciones que ejecutan SQL escrito en un texto, como `crosstab`
  y `connectby`.
- **SQL libre y queries nombradas en SQL Server**: se rechaza una segunda sentencia pegada a un número.

## [3.18.7] - 2026-12-25

### Changed

- util_bbdd 10.2.0.
- **Contraseñas de las conexiones**: se envían tal como se guardaron. Antes se quitaban los espacios del principio y del final. Si
  una conexión deja de entrar tras actualizar, vuelve a escribir su contraseña.
- **Documentación de SQLite**: muestra el nombre del fichero y no su ruta completa.

### Fixed

- **SQL libre y queries nombradas**: un texto con una comilla sin cerrar da un mensaje claro. Antes salía un error interno.
- **Queries nombradas**: un parámetro negativo detrás de un signo menos ya no convierte en comentario el resto de la línea.
- **Documentación y comparación en Excel**: un carácter de control en el nombre de una columna ya no impide generar el fichero.

### Security

- **SQL libre y queries nombradas en PostgreSQL, MySQL, MariaDB y Oracle**: la ejecución de solo lectura cierra casos en los que una
  sentencia podía escribir.
- **Conexiones de Oracle con `dsn` y `tls_mode` `verify-ca` o `verify-full`**: si el `dsn` no usa TCPS o desactiva la comprobación
  del nombre del servidor, la conexión se rechaza. Antes conectaba, incluso sin cifrar. Solución: un `dsn` con `tcps://`.
- **Documentos e informes de comparación**: un nombre preparado de tabla o columna ya no puede añadir enlaces, fórmulas ni
  sentencias a los ficheros HTML, Markdown, CSV y SQL.
- **Mensajes de error y auditoría**: ocultan más contraseñas y valores de filas.

## [3.18.6] - 2026-12-25

### Added

- **API**: `GET /api/v1/auth/me` da `password_min_length`, la longitud mínima vigente.

### Changed

- **Carga masiva**: «Paralelo» y «Desactivar los índices» se pueden combinar. Las vistas previas ya no ofrecen «Relanzar», que
  siempre fallaba.
- **Confirmaciones**: salir de un proyecto y cancelar una restauración de constraints la piden.
- **Títulos**: cada página tiene el suyo en el navegador (WCAG 2.4.2).

### Fixed

- **Confirmaciones escritas a mano**: se borran al cerrar el modal o cambiar de ejecución, y el campo de filas vacío ya no
  cuenta como 0.
- **Carga masiva**: un fichero recién subido ya no hereda la hoja, el separador ni la codificación del anterior.
- **Volcado**: el aviso de vaciado dice cuándo el recuento es una estimación.
- **Migración**: el plan ya no envía opciones del motor destino anterior y conserva los tipos elegidos al cambiar de pestaña.
- **Sesión**: si falla el cierre, se avisa de que sigue abierta; al entrar otro usuario en la misma pestaña ya no se ven los
  tokens ni los avisos del anterior; un fallo al refrescar el usuario ya no desmonta la aplicación.
- **Contraseñas**: el mínimo que pide la interfaz es el de la política vigente, no 12 fijo.
- **Errores del proxy** (413, 502, 503 y 504): explican qué ha pasado y qué hacer.
- **Listas**: borrar la última fila de la última página muestra la anterior; relanzar y purgar las refrescan.
- **SQL libre y queries nombradas**: el límite de filas se valida (de 1 a 10 000).
- **Carga masiva**: dos columnas del fichero hacia la misma columna de la tabla (por la correspondencia o por una cabecera
  repetida) son un error de la vista previa. Antes ganaba la última sin avisar.
- **Conexiones**: el propietario de una conexión ya compartida puede editarla aunque su rol no tenga «Compartir conexiones».
- **Proyectos y ejecuciones**: no se puede borrar un proyecto con constraints sin restaurar en el destino (se perdía el
  diario con el que se restauran), ni una ejecución de la que parte otra en cola o en curso.
- **Retención**: borrar las carpetas de las ejecuciones antiguas ya no bloquea la base de datos de la aplicación.
- **Copia de seguridad en caliente**: ya no falla si se borra una ejecución mientras se copia.
- **Explorador**: si la conexión cambia mientras se lee un esquema, no se guarda en la caché el de la base anterior.
- **API**: un identificador enorme responde 404 y no 500.
- **`UBW_RATE_LIMIT_ENABLED`** llega al contenedor: `docker-compose.yml` no la pasaba.

### Security

- **SQL libre y queries nombradas**: se rechazan los comentarios ejecutables de MySQL y MariaDB (`/*! … */`) y, en PostgreSQL,
  las funciones con efectos fuera de la transacción de solo lectura (`dblink`, ficheros del servidor, sesiones ajenas…).
- **Conexiones compartidas**: quien no es el propietario debe escribir la contraseña para llevarlas a otro servidor.
- **HSQLDB**: el usuario y la contraseña no se admiten dentro de `jdbc_url`, donde se guardaban sin cifrar.
- **Bloqueo de cuenta**: los intentos fallidos simultáneos cuentan todos.
- **Plantillas**: se rechazan las que tienen partes que no están en UTF-8.
- **`run.log`**: sin el texto de los avisos de las librerías, que podía llevar el servidor de una conexión privada. Los
  errores de la base de datos de la aplicación ya no incluyen los parámetros de la sentencia.

## [3.18.5] - 2026-12-25

### Changed

- util_bbdd 10.1.0.

### Fixed

- **Carga masiva, actualizar y borrar**: solo se toca la fila cuya clave coincide exactamente. Antes el motor podía recortar o
  redondear la clave y cambiar otra fila: en PostgreSQL, `abcdeXYZ` borraba `abcde` en un `VARCHAR(5)`.
- **Carga masiva, PostgreSQL**: las tablas con columnas `CHAR(n)` se pueden cargar y actualizar. Antes la carga fallaba.
- **Carga masiva, Oracle**: la vista previa cuenta también las claves más cortas que una columna `CHAR`. Antes contaba 0.
- **Volcado con vaciado previo**: si vaciar una tabla borraría o cambiaría filas de otra que no se vuelca, la tabla queda en
  error, sin vaciar ni cargar, y el mensaje nombra la otra. Solución: incluirla en el volcado.
- **Volcado**: si una tabla desaparece del origen después de la vista previa, la ejecución falla con el motivo y sin tocar el
  destino. Antes se vaciaba la del destino.

## [3.18.4] - 2026-12-25

### Fixed

- **Worker**: un bloqueo pasajero de la base de datos de la aplicación (`database is locked`) ya no lo detiene ni interrumpe
  las ejecuciones en curso; lo reintenta en la vuelta siguiente.
- **Ejecuciones que se quedaban «En curso» para siempre** si el worker se caía y volvía a arrancar en menos de 30 segundos:
  ahora se cierran solas en unos minutos y se pueden relanzar.
- **Progreso en vivo**: seguir una ejecución ya no ocupa una conexión a la base de datos de la aplicación mientras dura. Con
  unas 15 pestañas abiertas, la API dejaba de responder.
- **Administración, campos numéricos vacíos** (límites, almacenamiento, sesiones, límites de peticiones y cuota de un
  usuario): un campo vacío se marca como obligatorio y no deja guardar. Antes se guardaba el valor anterior, o el último
  número a medio borrar, sin avisar.

### Security

- **SQL libre y queries nombradas en SQL Server**: la comprobación de solo lectura es más estricta. Se rechazan `OPENROWSET`,
  `OPENQUERY` y `OPENDATASOURCE`, y las palabras reservadas usadas como nombre sin corchetes.
- **Conexiones de Oracle con `dsn`**: se comprueban todos los servidores del `dsn` contra los destinos permitidos. Una conexión
  con proxy (`https_proxy`) o con un protocolo distinto de TCP o TCPS deja de admitirse.
- **Plantillas `.dotx` y `.xltx`**: el tamaño descomprimido se comprueba antes de leer el fichero.

## [3.18.3] - 2026-12-25

### Fixed

- **Carga masiva, CSV**: un CSV cuyas filas tienen más campos que la cabecera (decimales con coma sin comillas, un separador
  de más al final) se rechaza con el motivo. Antes las columnas se desplazaban sin avisar: un borrado podía quitar filas
  distintas de las del fichero y darse por verificado.
- **Carga masiva, Parquet**: los enteros grandes de una columna con nulos conservan todas sus cifras, y las columnas que
  pandas guardó como índice ya aparecen (antes se cargaban como NULL). Los enteros con nulos escritos por pandas ya no
  hacen fallar la vista previa.
- **Carga masiva, números hacia columnas de texto**: un código postal guardado como número en un Excel o un Parquet se carga en
  un `VARCHAR` (`28001`). Antes fallaba la vista previa.
- **Carga masiva, Excel**: un libro con celdas muy alejadas de los datos ya no detiene el servidor al consultar sus columnas;
  se rechaza con el motivo.

## [3.18.2] - 2026-12-24

### Fixed

- **Móvil**: más tablas se desplazan dentro de su tarjeta, también con el teclado, en vez de perder columnas: el detalle de
  la comparación, la ficha del motor y la de la conexión, los ficheros y las columnas de la carga masiva, su resultado, y
  los historiales de la migración y del volcado.

## [3.18.1] - 2026-12-24

### Changed

- Dependencias al día con el corte 2026-12-10 (la regla de las dos semanas, sin excepción): FastAPI 0.167, sqlglot 30.40,
  idna 3.22 y ruff 0.17.7 en el backend; 77 paquetes transitivos de npm, entre ellos `d3` y `cytoscape` (diagramas).

### Fixed

- **Móvil**: en la vista previa de carga masiva, la tabla «Primeras filas» se desplaza dentro de la tarjeta, también con el
  teclado. Antes se perdían las columnas que no cabían.
- **Windows sin Docker**: dos ejecuciones simultáneas en un proyecto nuevo ya no fallan con `worker_crash`. La comprobación
  de rutas rechazaba una ruta correcta si otra ejecución creaba la carpeta a la vez.

### Security

- `semver` 6.3.2 (solo desarrollo) por GHSA-rfgr-cjwv-66j6.
- CI: `pip-audit` sin excepciones. La de `mariadb` 1.1.15 ya no hace falta; el riesgo sigue documentado en `ASVS_L2.md`.

## [3.18.0] - 2026-12-24

### Changed

- **Avisos en el idioma de la interfaz**: los del plan de migración y los de la vista previa del volcado, y los motivos de los
  informes de la migración, también en los planes ya hechos. Las vistas previas del volcado anteriores siguen en español.
  El idioma de los Excel se elige aparte.

## [3.17.1] - 2026-12-24

### Fixed

- **Móvil**: los avisos ya no cortan los nombres largos de tablas, columnas y ficheros: se parten en varias líneas. En la
  vista previa de carga masiva, tampoco se cortan el nombre del fichero ni las columnas que no se cargan.
- **SQL Server con «Apartar las filas»**: las filas con texto demasiado largo se apartan también con pyodbc y en bases con
  nivel de compatibilidad menor que 150. Antes la operación fallaba entera.

### Changed

- util_bbdd 10.0.1 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

## [3.17.0] - 2026-12-24

### Added

- **Informes Excel** del plan de migración, del modo seco, de la aplicación, de «borrar lo creado» y de la vista previa del
  volcado, con su botón en la cabecera del resultado. Si el libro no se puede escribir, la ejecución no cambia.
- *Idioma de los Excel* en el plan de migración (`locale`); los pasos siguientes usan el de su plan. API: campo `excel` en
  los informes del plan, de la migración y de la vista previa del volcado.

## [3.16.0] - 2026-12-24

### Added

- **Explorador**: con más de 40 tablas, vistas o rutinas, botones de letra inicial y páginas.
- **Resultado de consultas**: búsqueda, orden por columna, páginas y CSV. Los textos de más de 2 000 caracteres llegan
  cortados, también en el CSV, y la pantalla lo dice.
- **Letra inicial** en las listas de diferencias, tablas del plan de migración y grafos.
- **CSV** en los avisos de la vista previa del volcado, en la evolución de la comparación y en las listas del informe de
  migración: los fallos llevan la sentencia entera.

### Changed

- **Ninguna lista esconde elementos**: los avisos del volcado, lo no comparado, las claves foráneas que no encajan, las
  constraints del volcado, los tipos por columna, «Probar patrones», la frontera y los artefactos tienen búsqueda y
  páginas. También las del informe de migración: objetos que ya existen o que el destino rechaza, vistas y claves.
- La evolución de la comparación es una sola tabla, con contadores que filtran.
- El visor Markdown agrupa las letras como los índices de la documentación: sin tildes, *0-9* y *Otros*.
- Ordenar por una columna de texto es unas 10 veces más rápido con miles de filas.

### Fixed

- En móvil, una tabla dentro de un aviso ya no lo ensancha: antes se cortaban el texto y las páginas.
- Las listas se ordenan según el idioma de la aplicación, no el del navegador: en español, la ñ va tras la n.
- Las etiquetas del informe de migración (*Consecuencia de la N*, *Se queda*…) ya no se recortan.

## [3.15.0] - 2026-12-23

### Added

- **Migración: elegir la base de datos de destino**, no solo la conexión (MariaDB, MySQL, PostgreSQL y SQL Server), y
  **crearla** desde la propia pantalla con su charset y su collation.
- **Migración: qué hacer si falla una sentencia**: deshacer (elegido en la pantalla), continuar o parar. El informe lista
  todos los fallos con su causa y marca los que son consecuencia de otro.
- **Borrar lo creado** por una migración fallida o cancelada, también de versiones anteriores: enseña la lista, pide
  confirmación y no borra tablas con filas, cambiadas o referenciadas.
- **Claves a tablas que el destino no tiene**: el modo seco las lista y se puede aplicar sin ellas; su SQL queda en
  `pendientes.sql`.
- **Modo seco**: dice qué charset y collation llevarán las tablas y avisa de los que no existen, no son Unicode o no dejan
  sitio a una clave.
- *Collation* de las columnas de texto con destino PostgreSQL.
- API: `GET` y `POST /projects/{id}/connections/{alias}/databases`, `GET …/databases/options`, `GET /runs/{id}/undo-report`,
  operación `migrate_undo` y parámetros `target_database`, `on_error` y `skip_missing_references` de `migrate_apply`.

### Changed

- **Con destino MariaDB o MySQL, el charset vacío ya no es `utf8mb4`**: las tablas toman el charset y la collation de la base
  de datos. También al relanzar un plan anterior. Para seguir como antes, escribe `utf8mb4` en *Charset*.
- **Repite el modo seco** después de actualizar: los hechos con una versión anterior no sirven para aplicar.
- Una sola escritura por base real: en MySQL y MariaDB, un volcado o una carga hacia otro schema cuenta como esa base.
- util_bbdd 10.0.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

## [3.14.0] - 2026-12-23

### Added

- **Volcado con lectura consistente**: la opción «Lectura del origen» copia todas las tablas tal como estaban en un mismo
  momento, aunque otra aplicación escriba durante el volcado. Desactivada por defecto. La vista previa avisa de sus
  límites y falla, sin escribir nada, si el origen no la permite; el resultado confirma que se aplicó (G102).

### Changed

- util_bbdd 9.10.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

## [3.13.1] - 2026-12-23

### Fixed

- **Volcado en Oracle 11 sobre el mismo schema**: con vaciado previo dejaba las tablas vacías y la ejecución salía
  correcta. Ahora se rechaza ya en la vista previa, sin escribir nada, como en los demás motores (G101).

### Changed

- util_bbdd 9.9.1 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

## [3.13.0] - 2026-12-23

### Added

- **Documentación**: opciones «Restricciones CHECK», «Triggers», «Código de los triggers» (desmarcada) y «Secuencias».
- **Explorador**: el DDL de una tabla indica si lo da el motor o está reconstruido (`origin` en la API).

### Changed

- **Los documentos incluyen por defecto** restricciones `CHECK`, detalle de los índices, triggers, secuencias y «Qué no
  incluye este documento». También al relanzar una ejecución anterior.
- El sitio HTML abre antes «Todas las tablas y columnas» en schemas grandes.
- util_bbdd 9.9.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

### Fixed

- El DDL de MySQL y MariaDB lleva ya índices, claves foráneas y opciones de la tabla, y el de PostgreSQL y SQL Server se
  puede ejecutar.

## [3.12.0] - 2026-12-23

### Added

- **Más diferencias en la comparación de esquemas**: `CHECK`, orden de la clave primaria, columnas calculadas, `ON UPDATE`,
  acciones de las claves foráneas y definición completa de los índices, en el visor, los informes y la evolución.
- **Elementos sin comparar**: aviso con lo que no se ha podido comparar y por qué, en español e inglés.

### Changed

- **Dos esquemas que antes salían iguales pueden mostrar diferencias**, y frente a una comparación anterior a la 3.12.0
  aparecen como nuevas.
- Entre motores distintos, los tipos equivalentes ya no salen como diferencia.
- Origen y destino se leen a la vez.
- util_bbdd 9.8.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

### Fixed

- Con util_bbdd 9.8.0, el script SQL ya no pierde el valor por defecto, el comentario, la nulabilidad ni el
  autoincremental de las columnas que cambia, crea completas las tablas nuevas y deja comentado lo que no puede escribir
  para el motor destino.

## [3.11.0] - 2026-12-23

### Added

- **El modo seco de una migración comprueba todos los objetos**: en PostgreSQL y SQL Server crea tablas, índices y claves
  en una transacción que se deshace. En MySQL, MariaDB y Oracle revisa las reglas conocidas y avisa de que la comprobación
  es parcial. Si el destino rechaza algo, termina en `object_invalid` y el informe lo lista.
- **Avisos de lo que no se puede trasladar igual** (índices parciales, `CHECK`, columnas calculadas, valores por defecto,
  intercalaciones…): uno por tabla, con la lista de elementos, en español e inglés.

### Changed

- Con util_bbdd 9.7.0, un índice único parcial sin equivalente en el destino no se crea y un valor por defecto sin
  equivalente se omite, los dos con aviso. Los `CHECK` y las columnas calculadas sencillas se crean.
- **Vuelve a planificar** si aplicar un plan anterior termina en `plan_changed`.
- Planificar un schema con muchas vistas tarda menos.
- util_bbdd 9.7.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

### Fixed

- Con util_bbdd 9.7.0: `NUMBER(p,-s)` de Oracle conserva sus cifras, y `DEFAULT ''` y los valores por defecto con texto
  fuera de ASCII llegan bien al destino.

## [3.10.0] - 2026-12-23

### Added

- **Diferencia de filas** por tabla en el resultado de un volcado, con aviso y filtro «No cuadran»: las filas del destino
  no son las esperadas. La ejecución sigue siendo correcta.
- **Aviso de tablas hijas que no se vuelcan** en la vista previa cuando se va a vaciar el destino.
- **Copia en el servidor** del volcado, otra vez disponible y desactivada por defecto: solo se hace si se comprueba que
  los dos lados son el mismo servidor. El resultado dice si se aplicó en cada tabla o por qué no.

### Changed

- **Una tabla que no se puede vaciar** queda en error y no se carga; antes se cargaba encima de lo que había.
- Volcar una tabla sobre sí misma, o dos tablas a una sola, se rechaza en la vista previa con su propio mensaje.
- util_bbdd 9.6.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

### Fixed

- Con util_bbdd 9.6.0: `json`, `jsonb` e `interval` de PostgreSQL, `sql_variant` de SQL Server y `TIME` de MySQL/MariaDB
  llegan al destino sin perder datos, y las constraints que ya estaban desactivadas o sin validar vuelven a ese estado.

## [3.9.0] - 2026-12-23

### Added

- **Aviso de valores que no son del tipo de su columna** en la vista previa de una carga: por columna, cuántas filas
  llevan un número o una fecha mal escritos (`unconvertible`). No impide cargar.
- **Fechas con zona horaria**: aviso si la columna no la guarda (`timezone_dropped`) y opción «Guardar en UTC las fechas
  con zona» (`timezone_policy`). Por defecto, la hora que trae el fichero, como hasta ahora.

### Changed

- **Los valores de un CSV o un Excel toman el tipo de la tabla destino**, no el que dedujera el lector: `01234` ya no
  pierde el cero en una columna de texto, y `NA`, `null` o `None` se guardan tal cual en las de texto (en las demás son
  NULL). La celda vacía es NULL siempre.
- **Una sola escritura a la vez por base de datos**, también entre proyectos y conexiones distintas (motor, servidor,
  puerto y base). Antes se comparaba el alias dentro del proyecto. El aviso no dice de qué proyecto es la otra.
- El contador de la clave primaria solo avanza tras una carga.
- util_bbdd 9.5.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Sin migración de `config.db`.

### Fixed

- **«Copia en el servidor» del volcado, desactivada**: con origen y destino en bases distintas copiaba el destino sobre
  sí mismo y, con vaciado previo, lo dejaba sin filas. La API la rechaza y el formulario no la ofrece.
- La vista previa de una carga fallaba si un valor no era un número en una columna numérica.

### Security

- `es-toolkit` 1.53.2 (dependencia de `mermaid`) por GHSA-mc5p-3gj7-h877. `mermaid` no usa la función afectada.

## [3.8.1] - 2026-12-22

### Fixed

- Dos peticiones simultáneas que crean o renombran lo mismo ya no dan un 500: la segunda responde 409, con el aviso de
  duplicado de siempre. Afectaba a proyectos, conexiones, usuarios, roles, destinos permitidos, consultas con nombre,
  miembros y alias de conexión. Tampoco se crean ya a la vez dos nombres que solo difieren en las mayúsculas. En los
  ajustes de administración se guardan las dos y queda la última.
- La vista previa de una carga ya no avisa de que leerá el fichero entero en memoria en un INSERT con plan paralelo: va
  por bloques. El aviso queda para actualizar y borrar.

### Security

- Una cookie de sesión inventada cuenta para el límite de peticiones anónimas de su IP; antes, cada una tenía su propia
  cuenta (P-1 de `SECURITY_REVIEW_M4.md`).
- Los fallos con la contraseña actual en *Cambiar contraseña* cuentan con los del inicio de sesión para el límite de la
  IP: 429 al agotarlo (P-2).

## [3.8.0] - 2026-12-22

### Added

- **Tokens de API personales** (M4, ADR-003): un programa puede consultar y lanzar ejecuciones en nombre de un usuario con
  `Authorization: Bearer ubw_pat_…`. Permiso de rol nuevo `tokens.use` (solo «Administrador» lo tiene de entrada), dos
  ámbitos (`runs:read` y `runs:launch`), caducidad obligatoria de hasta 365 días y 10 vigentes por usuario. Crear uno pide
  la contraseña. No alcanzan conexiones, SQL, administración ni escrituras en una BD destino. *Mi cuenta › Tokens de
  API* y *Administración › Sesiones*; API `/api/v1/auth/me/tokens` y `/api/v1/admin/tokens`. Migración `0023`.

## [3.7.0] - 2026-12-22

### Added

- **Ejecuciones programadas** (M3): una ejecución guardada se puede lanzar sola cada día, semana o mes, a una hora de
  la zona horaria elegida (*Proyecto › Ejecuciones guardadas › Programar*, rol `editor`). La lanza el worker en nombre
  de quien guardó la programación, con sus permisos, su cuota y sus límites en ese momento. No se lanza si la anterior
  sigue en marcha ni con más de una hora de retraso; tras tres lanzamientos fallidos seguidos se desactiva y avisa en
  la campana. Las escrituras en una BD destino siguen sin poder programarse. API
  `/api/v1/projects/{id}/schedules`; las ejecuciones llevan `schedule_name`. Migración `0022`.

### Fixed

- La auditoría mostraba la clave en vez del texto en 13 acciones (roles, plantillas, ficheros subidos,
  almacenamiento, ejecuciones eliminadas y conversión de parámetros de conexión).
- Marcar notificaciones o guardar una ejecución con una petición incoherente responde con el motivo, en español o
  inglés, en vez de «Valor no válido».

### Changed

- util_bbdd 9.4.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Retira el motor de tipos anterior de la
  migración, que la web no usaba; según su CHANGELOG, el DDL, los avisos y la huella de los planes no cambian. Si
  `UTIL_BBDD_TYPE_ENGINE` está definida en el contenedor, ya no tiene efecto y queda un aviso en el log.

## [3.6.0] - 2026-12-22

### Added

- Más límites administrables desde la web, sin reiniciar (ADR-018). La variable `UBW_*` sigue siendo el valor por
  defecto y la web puede tener un rango más estrecho:
  - *Límites de las ejecuciones* (`runs.admin`), nuevas secciones **Capacidad** (ejecuciones simultáneas, de 1 a 16;
    ejecuciones por usuario; procesos `dot` por grafo; memoria máxima por ejecución) y **Explorador y conexiones**
    (tiempo y filas de una consulta, lectura de metadatos, prueba de conexión).
  - *Almacenamiento* (`storage.manage`): tamaño máximo de una plantilla y plantillas por catálogo.
  - *Sesiones* (`sessions.manage`): política de sesión y contraseñas (inactividad, duración máxima, intentos, bloqueo y
    longitud mínima, que desde la web no baja de 12). Se audita como `session.policy_update`.
- Memoria máxima por ejecución (`UBW_JOB_MEMORY_LIMIT_MB`, `0` = sin tope por defecto). El worker mide cada segundo,
  en `/proc`, la memoria de cada job y de sus procesos hijos y detiene el que pasa del tope (`job_memory_limit`; los
  ficheros generados se conservan). El log del worker registra el pico de cada job («Memoria del job»,
  `peak_rss_mb`). No sustituye a `UBW_WORKER_MEM_LIMIT`, que sigue siendo el tope duro del contenedor.
- Ejecuciones: código de error `out_of_memory`. Un job que el núcleo mata por superar el tope de memoria del worker
  (detectado con el contador `oom_kill` del cgroup) ya no sale como «terminó de forma inesperada (código -9)»; el
  mensaje dice que faltó memoria y qué hacer. Sin cgroup v2 sigue siendo `worker_crash`.
- Límites de peticiones administrables desde la web (*Sesiones*, `sessions.manage`; ADR-018): peticiones por minuto
  con y sin sesión, intentos y fallos de inicio de sesión y subidas por hora, con rangos que no dejan la aplicación en
  429 ni abren la fuerza bruta. Se aplican sin reiniciar, también a las sesiones abiertas; `UBW_RATE_LIMIT_ENABLED`
  sigue siendo solo de la variable. Se audita como `session.rate_limits_update`.
- Ejecuciones guardadas por proyecto: **Guardar ejecución** en el detalle de una ejecución guarda la operación y sus
  parámetros con un nombre, y la pestaña **Ejecuciones guardadas** del proyecto las lanza otra vez (editores; los
  lectores las ven). No se guardan las escrituras en una BD destino (aplicar migración, volcado, carga, restauración),
  que exigen su vista previa y su confirmación cada vez. Una ejecución guardada que deja de valer (alias retirado,
  parámetros de otra versión) se marca *No válida* con el motivo y no se lanza. Se audita como
  `project.preset_create`/`_update`/`_delete`, y `run.create` lleva `preset_id`.
- Notificaciones dentro de la aplicación: la campana de la cabecera avisa cuando termina una ejecución propia, con el
  recuento de no leídas (cada 30 s, solo con la pestaña visible) y un panel con las últimas. Preferencia por usuario:
  las de más de 1 minuto y los fallos (por defecto), todas o ninguna. Se purgan a los 90 días con la retención. El
  recuento no renueva la sesión, así que no impide el cierre por inactividad.
- API: `GET /api/v1/auth/me/notifications`, `GET …/notifications/count`, `POST …/notifications/read`;
  `notify_runs` en `/api/v1/auth/me` y en `PATCH /api/v1/auth/me/preferences`. Migración `0021`.
- API: `GET`/`POST /api/v1/projects/{id}/presets`, `PATCH`/`DELETE …/presets/{preset_id}` y
  `POST …/presets/{preset_id}/runs`. Migración `0020` (tabla `run_presets`).
- API: `GET`/`PATCH /api/v1/admin/rate-limits`; `GET`/`PATCH /api/v1/admin/session-policy`;
  `/api/v1/admin/run-limits` añade `capacity`, `explorer` y `memory_supported`; `/api/v1/admin/storage` añade
  `template_max_mb` y `templates_per_scope`.

### Changed

- Todos los routers de la API reciben los ajustes con los cambios de los admins (`SettingsDep`); antes solo los de
  almacenamiento y tiempos. El administrador creado con `app.cli create-admin` cumple la longitud mínima fijada en la
  web.
- Inglés: «Run time limits» pasa a «Run limits».
- La API arranca cada tarea aislada de util_bbdd (prueba de conexión, readiness, explorador de metadatos y SQL) con
  `forkserver` y util_bbdd ya importada, en vez de un intérprete nuevo (`spawn`). El arranque de cada tarea pasa de
  0,35 s a 0,023 s (mediana); en 200 tareas seguidas la memoria no crece. Dentro de los jobs se sigue con `spawn`.
  `UBW_ISOLATED_START_METHOD=spawn` vuelve al arranque anterior sin imagen nueva (ADR-002).

### Security

- Carga bulk, Parquet: un fichero de 20 KB con una página ZSTD de 600 MB de ceros y un pie que declaraba 24 bytes
  llevaba la validación de la subida, en la API, a 1,9 GB (o mataba el contenedor). El pie lo escribe quien hace el
  fichero; ahora, antes de descomprimir nada, se suma el tamaño que declara cada cabecera de página (que pyarrow sí
  hace cumplir) y se rechaza si pasa del tamaño descomprimido máximo. Se rechazan también los ficheros con más de
  1 000 000 de páginas o con cabeceras que no se pueden leer.
- Carga bulk, Parquet: lo anterior no bastaba (auditoría de código independiente). Se cierran tres formas de pasar el
  tamaño descomprimido máximo y una de pasar el límite de filas: cabeceras de página con un campo de tamaño repetido o
  de otro tipo (se rechazan), columnas de enteros u otros tipos de ancho fijo que ocupan poco en disco y mucho al leer
  (su tamaño se calcula antes de leer), ficheros de parquet-mr anteriores a 1.2.9, en los que pyarrow lee bytes de
  más tras cada columna (se rechazan), y un número de filas del pie que no cuadra con el de los grupos (se usa el
  mayor). Además, la subida valida el Parquet en un subproceso: si algo se escapara, muere ese proceso y no la API.
  Ningún Parquet legítimo cambia de resultado, salvo los de parquet-mr ≤ 1.2.8 (2013).
- Docker Compose: `web` tiene un tope de memoria de 2 GB (`UBW_WEB_MEM_LIMIT`): un pico mata y reinicia ese contenedor,
  no otros procesos del servidor. `worker` tiene 4 GB sin swap (`UBW_WORKER_MEM_LIMIT`, `0` = sin tope), medidos con
  los jobs más grandes que admiten los topes por defecto: el Excel al tope descomprimido llega a 1,2 GB y dos a la vez,
  a 2,3 GB. Si un job lo supera, el núcleo mata ese job y no el worker: cada job sube su `oom_score_adj` a 500, así
  que los demás jobs siguen. La fórmula para otra concurrencia está en *Despliegue › Ficheros grandes en la carga*.

## [3.5.0] - 2026-12-21

### Added

- Carga bulk: ficheros `.csv.gz` (CSV comprimido con gzip) y Parquet (W-11). Se guardan comprimidos y se leen por
  bloques. Con los 50 MB por defecto, un CSV de 1 000 000 de filas no cabía (77 MB con 8 columnas); en `.csv.gz` ocupa
  25 MB y en Parquet 38 MB. El tamaño descomprimido máximo (*Administración → Almacenamiento*, antes solo de Excel)
  vale para los dos. En Parquet se mide lo que ocupan las columnas leídas, no solo lo que dice el pie del fichero, y
  las filas se comprueban en la subida. Se rechazan las columnas anidadas de Parquet. Los tipos de Parquet llegan a la
  carga tal cual. Dependencia nueva: `pyarrow` (170 MB en la imagen, que pasa de 817 MB a 1,05 GB).
- Migración, destino MariaDB/MySQL: opción *Filas que no caben* (`mariadb_row_size`, util_bbdd 9.3.0) para las tablas
  cuya fila no cabe (65535 bytes o la página de InnoDB, error 1118). Por defecto, `fit`, pasa columnas de texto o
  binario a `TEXT`/`BLOB` hasta que quepa; `warn` deja los tipos y avisa.
- Migración, avisos del plan: `TYPE_ROW_SIZE_TEXT` (columna pasada a `TEXT`/`BLOB`) y `TABLE_ROW_TOO_LARGE` (tabla
  que no cabe; con `warn`, las columnas que `fit` pasaría) se muestran traducidos, como `ORACLE_LENGTH_EXCEEDED`.

### Changed

- util_bbdd 9.3.0 (ADR-006: wheel de la release con su hash en `uv.lock`). Revisa los tipos de migración entre todos
  los pares de motores, así que **cambia el DDL de algunos planes**: p. ej. `TINYBLOB` → `RAW(255)` hacia Oracle,
  `REAL`, `BIT(n)` y las tablas anchas hacia MariaDB/MySQL. Vuelve a planificar antes de aplicar un plan hecho con
  3.4.0 o anterior: el modo seco lo rechaza con `plan_changed`. Hay alternativas de tipo nuevas, p. ej. `CHAR(1)`
  (`'1'`/`'0'`) para `TINYINT(1)` de MariaDB/MySQL hacia Oracle. Carga bulk: en SQL Server, UPDATE y DELETE
  encuentran las filas con PK `DATETIME`/`SMALLDATETIME`; en Oracle 11, las tablas con LOB de más de 4000 ya no fallan
  con ORA-24816; en Oracle, el INSERT va como tuplas al driver (más rápido). El driver `mssql_python` de util_bbdd no
  se instala en la web.

- El worker arranca cada job con `forkserver` y los módulos de los jobs ya importados, en vez de un intérprete nuevo
  (`spawn`) (W-12). Con el worker real, un job corto pasa de 3,4 s a 0,16 s (mediana), y la memoria propia de cada
  job baja de 160 a 70 MB; en 200 jobs seguidos la memoria del worker no crece. `UBW_WORKER_START_METHOD=spawn` vuelve al arranque anterior sin imagen nueva
  (ADR-002).

## [3.4.0] - 2026-12-20

### Added

- Migración, tipos elegibles: cada alternativa dice si la carga convierte sus valores al copiar los datos (p. ej.
  `UUID (desde la 10.7) · convierte los valores: bytes → UUID`), en el selector por tipo y, desde ahora también con
  la versión mínima, en la pestaña «Tipos elegibles» del plan (W-1, `value_adapters` de util_bbdd 9.1.0).
- Migración: *NUMBER sin precisión* y *NUMERIC sin precisión* muestran el tipo que emite el motor destino elegido
  cuando no es el propio valor (p. ej. `NUMERIC → DECIMAL(65,30) en el destino` con MariaDB). Endpoint nuevo
  `GET /api/v1/engines/migration/fallback-choices?target=` (W-2, `number_fallback_choices`/`numeric_fallback_choices`
  de util_bbdd 9.1.0).
- Migración, tipos de datos hacia Oracle: el selector por tipo y «Tipos elegibles» solo ofrecen lo que cabe en el
  *MAX_STRING_SIZE* elegido (`VARCHAR2(32767 CHAR)` solo con `EXTENDED`). Al cambiar motores, versión o
  *MAX_STRING_SIZE*, las elecciones que dejan de valer se quitan con un aviso visible (antes en silencio). Contrato:
  query `oracle_max_string_size` en `GET /api/v1/engines/migration/type-choices` (W-4, util_bbdd 9.2.0).
- Migración, avisos del plan: `ORACLE_LENGTH_EXCEEDED` (texto o binario que no cabe en línea en Oracle) se muestra
  traducido con el tipo emitido y, si cabría con `MAX_STRING_SIZE=EXTENDED`, la alternativa (p. ej. «Con
  MAX_STRING_SIZE=EXTENDED (32767) sería VARCHAR2(5000 CHAR)»). El resumen agrupa por código los avisos que lo tienen
  (antes, una fila por mensaje: una por longitud) y «Ver» filtra por ese código (W-5, util_bbdd 9.2.0).
- Migración, tipos de datos de util_bbdd 9.2.0: `NVARCHAR`/`NCHAR` de SQL Server de más de 2000 caracteres hacia
  Oracle pueden elegir `VARCHAR2(n CHAR)` en lugar de `NCLOB`, y un `ENUM` de MariaDB/MySQL, texto con `CHECK` que solo
  admite sus valores. Sus motivos están traducidos y la etiqueta explica qué es `n` (la longitud de la columna o del
  valor más largo); el valor se envía tal cual. La ayuda de *MAX_STRING_SIZE* dice que con `EXTENDED` el binario va a
  `RAW` hasta 32767 bytes (W-6).

### Fixed

- Volcado, resultado: el estado de «Constraints que no se reactivaron» («Sin verificar», «Fallida») ya no sale
  recortado cuando el error de la fila es largo; tampoco la etiqueta «en ciclo» de la tabla de volcado (ADR-016,
  regla 6). Con util_bbdd 9.2.0, en MariaDB/MySQL una FK cuya comprobación pierde la conexión (`read_timeout`) ya no deja
  sin comprobar las siguientes, y su mensaje dice cómo resolverlo.

### Changed

- **backend**: util_bbdd 9.2.0 (antes 9.1.1). Solo cambia util-bbdd en `uv.lock` (hash = `.sha256` de la release).
  Hacia Oracle, `BINARY(n > 2000)` de SQL Server pasa a `BLOB` (antes `RAW(n)`, que fallaba) y con `EXTENDED` los
  binarios de hasta 32767 bytes van a `RAW(n)`: volver a planificar cambia la huella solo en esas columnas. Huecos
  G90-G93 resueltos (W-7).

## [3.3.1] - 2026-12-20

### Changed

- **backend**: util_bbdd 9.1.1 (antes 9.1.0). Solo cambia util-bbdd en `uv.lock` (hash = `.sha256` de la release).
  La migración hacia Oracle ya no genera `NVARCHAR2`, `NCHAR` ni `CHAR` más largos de lo que Oracle admite (antes
  ORA-00910): pasan al tipo que cabe con un aviso `WARNING` en el plan.

## [3.3.0] - 2026-12-19

### Added

- Volcado: opciones de rendimiento nuevas en *Opciones avanzadas* (W-04). «Índices durante la carga» admite también
  los únicos y PK/UNIQUE (`manage_indexes="all"`, solo con el destino vaciado y «Fallar la tabla»); «Rangos de PK en
  paralelo» (`parallel_pk_ranges`: no o automático) y «Confirmar cada N lotes» (`commit_every_n_chunks`). Las
  vistas previas guardadas siguen valiendo: las opciones nuevas toman su valor por defecto.
- Volcado: «Recuento de filas» exacto o estimado en *Rendimiento* (D-03, util_bbdd 9.1.0). Estimado, la vista previa
  toma las filas de las estadísticas del motor sin recorrer las tablas y solo cuenta las que no tienen; la tabla y el
  total las marcan con «≈». Contrato: `row_count` en la vista previa y `source_rows_estimated`/`target_rows_estimated`
  por tabla.
- Volcado: grupo *Datos y tipos* en *Opciones avanzadas* y escritura más rápida (W-B5, util_bbdd 9.1.0): comprobación de
  tipos (`type_check`), medir el texto del origen (`profile_data`), fechas con zona, cadenas vacías hacia Oracle, `NaN`,
  fechas cero, columnas de tipo no legible y `BFILE`; en *Rendimiento*, copia en el servidor (`server_side_copy`) y MiB
  máximos por lote (`max_chunk_mb`). La vista previa muestra los avisos de tipos del plan (contrato: `warnings` en
  `DumpPreviewOut`). Las opciones de un motor solo aparecen, y solo se envían, con ese motor (también *NUMBER sin
  precisión* y compañía en la migración). Error propio `jobs.dump.type_check_failed` con «fallar antes de escribir».

- Migración: opciones de util_bbdd 9.1.0 en el plan (W-B4). *Versión del destino* (`target_version`) limita los tipos
  elegibles a los que esa versión tiene; *NUMERIC sin precisión* (`numeric_fallback`, origen PostgreSQL) y `NUMERIC`
  en *NUMBER sin precisión*; en destino Oracle, *Longitud de VARCHAR2* (`CHAR`/`BYTE`) y *MAX_STRING_SIZE*
  (4000/32767). «Tipos de datos» muestra la versión mínima de cada alternativa. Contrato: `GET
  /engines/migration/type-choices?target_version=` y `min_version`/`value_adapters` en `TypeChoiceOut`. Errores
  propios para una alternativa que la versión no tiene y para `VARCHAR2(32767 CHAR)` sin `EXTENDED`.
- Migración: tipo destino por columna (W-B6, util_bbdd 9.1.0, TY-13 B5). Parámetro *Tipo por columna*
  (`column_overrides`: `TABLA.COLUMNA=TIPO` separados por «;»), que gana a *Tipos de datos*. El plan tiene la pestaña
  **Tipos elegibles**: las columnas con aviso `TYPE_CHOICE_AVAILABLE`, un selector con sus alternativas y
  **Replanificar** (rol editor), que lanza otro plan con los mismos parámetros y esos tipos. Contrato:
  `column_overrides` en `MigrationPlanOut`. Errores propios para una columna que no existe, una FK hacia otra tabla del
  plan y un tipo que no es alternativa de la columna.

### Changed

- **backend**: util_bbdd 9.1.0 (antes 9.0.1). Solo cambia util-bbdd en `uv.lock` (hash = `.sha256` de la release).
  Las novedades que usa la web van en las entradas de abajo; los cambios de comportamiento de util_bbdd (DDL de
  algunos tipos, más avisos `INFO` en los planes), en su CHANGELOG.

- **Cambio de comportamiento** (util_bbdd 9.1.0): el plan hacia Oracle emite `VARCHAR2(n CHAR)` (la longitud en
  caracteres, como el origen); *Longitud de VARCHAR2* = `BYTE` vuelve al `VARCHAR2(n)` de antes. Los planes ya
  guardados no cambian.
- Carga: el insert con «Paralelo» y un plan de varios hilos ya no junta el fichero en memoria: cada bloque va a su hilo
  y su transacción (`bulk_insert_from_chunks(parallel=…)`, util_bbdd 9.1.0, W-06), con como mucho el doble de bloques
  que hilos en memoria. «Desactivar índices» se puede combinar ahora con «Paralelo» (se desactivan una vez, antes de
  los hilos); desaparece el error `runs.bulk.disable_indexes_parallel`. Update y delete en paralelo siguen juntando el
  fichero para repartir por PK.
- **backend**: aplicar un volcado ya no repite los `COUNT(*)` de la vista previa en cada tabla de origen y destino:
  solo compara la huella de la estructura, que no depende de las filas (W-01).
- **backend**: aplicar un volcado tampoco vuelve a planificar para comprobar la huella: la vista previa guarda la de
  util_bbdd (`fingerprint`) y `DumpOrchestrator.run(expected_fingerprint=…)` la comprueba al planificar la carga, que
  lee el catálogo una sola vez (util_bbdd 9.1.0, W-02). Las vistas previas guardadas antes siguen el camino anterior.
- **backend**: la carga y el volcado ya no abren una conexión directa por base de datos que no usaban (cuatro de más
  al aplicar un volcado): crean solo el engine de util_bbdd (`integrations/util_bbdd/engine.py`) y lo cierran con
  `dispose()` (W-08).
- **backend**: la vista previa del volcado cuenta las filas de origen y destino en paralelo, con hasta 4 hilos por lado
  sobre el pool del engine (antes, una tabla tras otra) (W-03).
- **backend**: al cerrar una ejecución, el SHA-256 de cada artefacto se calcula una sola vez y antes de abrir la
  transacción de escritura de SQLite (antes, dos veces y la segunda con la transacción abierta) (W-10).

### Fixed

- **backend**: el plan de migración hacia Oracle con «IDENTITY» ya no falla. La web pasaba `identity` y util_bbdd solo
  acepta `identity_by_default_on_null`; el valor guardado en las ejecuciones no cambia (W-13).
- **backend**: aplicar un volcado (`dump_apply`) o una carga bulk (`bulk_apply`) tiene el límite de las operaciones
  largas, 6 h (antes, el general: 1 h). Escalan con el número de filas y cortarlas a mitad deja el destino a medias
  (ADR-017, W-05).

## [3.2.2] - 2026-12-17

### Changed

- **backend**: util_bbdd 9.0.1 (antes 8.1.0). La web no usa lo retirado en la 9.0.0 (`BulkCrud.get_columna_may_min`,
  `obtener_valor_max_columna`) ni los pools (conecta con `use_pool=False`). Con el G83 resuelto en util_bbdd, el
  catálogo publica tal cual el valor por defecto de `odbc_driver` (ninguno) y se retira el rodeo de la web.
- **backend**: ruff limita la complejidad ciclomática (C901) a 10 (antes 12); `update_user` y `transfer_user` se
  dividen en fases. Sin `# type: ignore` en `app/` (`cast` documentados y `files.parse_kind`).
- Suelo de cobertura en el CI: backend 90 % (`fail_under`), frontend 90/81/88/91 % (sentencias, ramas, funciones,
  líneas) con `npm run test:coverage`.
- **frontend**: la pestaña Carga se divide en `UploadCard`, `BulkOptions` y su reducer (exclusiones entre opciones en
  un solo sitio). Dependencias al día dentro de su versión mayor (corte 2026-12-10), con `@mantine/*` 9.9.1: las
  pruebas montan Mantine con `env="test"` (en jsdom el desplegable de un combobox esperaba sin fin a que floating-ui
  lo posicionara; en el navegador funciona igual que con la 9.9.0).

## [3.2.1] - 2026-12-17

### Fixed

- **frontend**: F1 en cada pestaña del proyecto abre su ayuda (ejecuciones, conexiones, miembros, plantillas, SQL,
  carga y ajustes); antes abría siempre «Miembros».
- Los avisos de permisos usan los nombres reales de los permisos del rol («Escribir datos», «Aplicar DDL»,
  «Ejecutar SQL libre») y una conexión compartida la modifica quien tenga «Compartir conexiones», no solo un
  administrador (ADR-014).
- **backend**: el formulario de SQL Server ya no muestra «ODBC Driver 17» como valor por defecto del driver ODBC:
  sin indicarlo se usa el más reciente instalado (rodeo de GAPS G83).

### Docs

- **Ayuda de la aplicación** (es y en): permisos por rol, estado *Purgada*, operación *Diagnóstico* y opciones que
  faltaban en carga, migración, volcado, comparación, grafo y explorador; términos del glosario en inglés.
- **Guías**: roles y permisos (ADR-014), TLS por motor, tipos de datos de la migración, filtro del grafo, variables de
  límites de los jobs y comprobación de versión al publicar; `architecture.md`, `ROADMAP.md` y `UTIL_BBDD_GAPS_PLAN.md`
  al día con util_bbdd 8.1.0.

## [3.2.0] - 2026-12-16

SemVer: MINOR. Parámetros de conexión nuevos, opcionales y sin efecto si no se indican; sin migraciones ni variables
nuevas; el contrato HTTP solo cambia de versión. La vuelta atrás es la imagen de la 3.1.2: las conexiones que ya usen
los parámetros nuevos darán error de validación con util_bbdd 8.0.1 hasta quitarlos. Sesiones
`2026-12-15-plan-pendientes` (B2–B4, B6) y `2026-12-16-b5-util-bbdd-8.1.0-web-3.2.0`.

### Added

- **MySQL y MariaDB**: `query_timeout` y `lock_timeout` en el formulario de conexión (grupo *Tiempos de espera*). El SQL
  libre del explorador corta ahora la consulta también en el servidor en estos motores, como en PostgreSQL.
- **Oracle**: `tls_ca` (modo thin) en el grupo *Cifrado*, con la CA del certificado del servidor en la carpeta de
  ficheros; en modo thick no se ofrece y la API lo rechaza (422).

### Changed

- **backend**: util_bbdd 8.1.0 (antes 8.0.1). Además de lo anterior, la vista previa y la carga UPDATE/DELETE de Oracle
  cuentan las coincidencias con PK simple un 97 % más rápido (G73) y el UPDATE paralelo de SQL Server se activa desde
  200 000 filas. G74 se cierra medido, sin cambio.
- **tests**: catálogo y API de los parámetros nuevos; `test_health` y el manifiesto de las ejecuciones esperan 8.1.0.

### Docs

- Guías de conexiones (notas de Oracle y de MySQL/MariaDB; en MariaDB `query_timeout` corta también las escrituras)
  y del explorador; `UTIL_BBDD_GAPS.md` con la versión fijada 8.1.0, G73 y G77.

## [3.1.2] - 2026-12-16

SemVer: PATCH. Sin migraciones ni variables nuevas; sin cambios de contrato. La vuelta atrás es la imagen de la 3.1.1.
Sesión `2026-12-15-plan-pendientes` (B1).

### Changed

- **backend**: util_bbdd 8.0.1 (antes 8.0.0). `migrate_conn_params` pone en `thick` los Oracle con
  `oracle_client_path` y sin modo, lo mismo que la migración `0019` de la web desde la 3.0.1: las conexiones guardadas
  no cambian.
- **tests**: la comparación con `migrate_conn_params` recorre la cadena de migraciones `0018` → `0019` y el corpus
  incluye la ruta del cliente de Oracle (antes no la combinaba con el modo y no habría visto la diferencia).
  `test_health` y el manifiesto de las ejecuciones esperan util_bbdd 8.0.1.

### Docs

- `UTIL_BBDD_GAPS.md`: G7 cerrado (decisión de ADR-003 de util_bbdd, no es deuda) y versión fijada 8.0.1.

## [3.1.1] - 2026-12-16

SemVer: PATCH. Sin migraciones ni variables nuevas; sin cambios de contrato. La vuelta atrás es la imagen de la 3.1.0.
Sesión `2026-12-15-plan-pendientes` (B0, verificación de la 3.1.0).

### Fixed

- **Carga bulk sin «Comprobar el recuento del destino»** (3.1.0): en un borrado, «Filas borradas» y el mensaje del
  resultado contaban también las claves que no existían en el destino (un fichero con las claves 2 y 98, con solo la 2
  en la tabla, daba 2 borradas). Ahora dan como mucho las coincidencias por clave primaria contadas justo antes de
  borrar. Inserción y actualización no cambian.

## [3.1.0] - 2026-12-15

SemVer: MINOR. Sin migraciones de Alembic ni variables nuevas; la vuelta atrás es la imagen de la 3.0.1. Sesión
`2026-12-15-rendimiento-excel-recuentos`. Caso real: un INSERT de 400 filas desde un Excel tardaba 55 s, con
0,23 s de INSERT. **Dependencia nueva**: `python-calamine` 0.10.0 (MIT). **Contrato**: `target_rows` (vista previa) y
`target_rows_before` (resultado) pueden ser `null`.

### Added

- **Opción «Comprobar el recuento del destino»** (`verify_counts`, activada por defecto) en la carga bulk.
  - Desactivada, no se hace el `COUNT(*)` de la tabla destino en la vista previa ni antes y después de la carga. Con
    23 M de filas en MariaDB, cada recuento tardaba de 9 a 30 s.
  - El resultado da lo que util_bbdd confirmó menos lo apartado, sin comprobarlo.
  - La vista previa avisa (`target_count_slow`) cuando su recuento tarda 5 s o más.

### Changed

- **backend**: los `.xlsx` se leen con calamine en lugar de openpyxl, con los mismos datos. Medido el 2026-12-15:
  - libro de 65 MB con 3 M de textos: 1 s por apertura (antes 14 s);
  - 100 000 filas: 1 s (antes 6 s).
- **backend**: un Excel se abre una sola vez por lectura (`describe` lo abría 3 veces y `read_frame` 2). Leer las
  columnas del fichero de 400 filas tardaba 47 s (3 aperturas de unos 15 s); ahora es una apertura (1 s con
  calamine).
- **docs**: guía y ayuda de la carga (rendimiento del Excel y de las tablas destino grandes), enmienda de ADR-010 y
  nota de D12-5 en G70.

### Security

- **backend**: un `.xlsx` con entidades XML en un DOCTYPE (*billion laughs*, entidad externa) se rechaza: calamine no
  las expande.

## [3.0.1] - 2026-12-15

SemVer: PATCH. Corrige la conversión de las conexiones Oracle de la 3.0.0. **Migración de Alembic `0019`**: al
arrancar, pone `oracle_client_mode = thick` en las conexiones Oracle con `oracle_client_path` que no lo tenían. La
bajada (`alembic downgrade 0018`) no cambia nada y la vuelta atrás es la imagen de la 3.0.0.

### Fixed

- **backend**: una conexión Oracle con `oracle_client_path` y sin `oracle_thick_mode` (o con `False`) usaba el cliente
  thick en util_bbdd 7.x: la ruta bastaba («modo legacy» de `OracleConnection.connect` y del pool). La migración `0018`
  de la 3.0.0 la dejaba sin modo o en `thin`, y con util_bbdd 8 pasaba a thin sin aviso, que no conecta con servidores
  que exigen el cliente thick (p. ej. Oracle 11g). La `0019` le pone `thick` y deja en *Auditoría* una entrada
  `connection.params_migrate` con el recuento. util_bbdd 8.0.1 corrige `migrate_conn_params` igual.

## [3.0.0] - 2026-12-15

SemVer: MAJOR. util_bbdd 8.0.0 (ola 14, entrega C; sesión `2026-12-15-util-bbdd-8`): parámetros de conexión con
nombres comunes entre motores, formulario por grupos con las reglas de util_bbdd y readiness en el idioma del usuario,
por categoría y propósito. **Migración de Alembic `0018`**: al arrancar, reescribe los parámetros de las conexiones
guardadas con los nombres nuevos (no toca las contraseñas) y lo deja en la auditoría (`connection.params_migrate`,
solo recuentos). Haz una copia antes (`app.cli backup`). La vuelta atrás es `alembic downgrade 0017` con la imagen
3.0.0 y después la imagen de la 2.15.0 ([despliegue](docs/guides/deployment.md#actualizar)); los parámetros retirados
no vuelven.

### Changed

- **backend, frontend** (incompatible): los parámetros de conexión usan el vocabulario de util_bbdd 8: `tls_mode` y
  `tls_ca`/`tls_cert`/`tls_key` en todos los motores, `connect_timeout`, `query_timeout`, `lock_timeout` (SQLite),
  `pool_recycle`, `database` (PostgreSQL y SQLite), `service_name` (Oracle), `oracle_client_mode`, `driver` y
  `odbc_driver` (SQL Server). La API rechaza los nombres antiguos con un `422` que nombra el nuevo
  (`connections.param_renamed`) o dice que se retiró (`connections.param_removed`), y los valores fuera de rango
  (`connections.param_range`). Tabla completa en la [guía de conexiones](docs/guides/conexiones.md) («Parámetros
  renombrados en la 3.0.0»).
- **backend** (incompatible): `GET /api/v1/engines` y `/engines/{db_type}` sirven el catálogo de
  `get_connection_spec` en el idioma de la petición: cada parámetro con `group`, `level`, `label`, `help`, `unit`,
  `min`, `max` y opciones con etiqueta (`description` desaparece), y el motor con `groups` y `rules`.
- **backend** (incompatible): en el readiness, `detail` es el motivo de «solo comprobaciones estáticas» en el idioma
  de la petición; el código estable pasa al nuevo `reason` (`READINESS_*`).
- **frontend**: el alta y la edición de conexiones se agrupan en bloques (Destino, Credenciales, Cifrado, Tiempos de
  espera, Controlador, Rendimiento, Avanzado) con los avanzados plegados en cada uno; Oracle elige servicio, SID o DSN
  y solo guarda el elegido; el formulario aplica `requires` (thick pide la ruta del cliente; MySQL `verify-full`, la
  CA) y `applies_when` (oculta campos y opciones que no aplican), y muestra las unidades.
- **backend**: util_bbdd 8.0.0.

### Added

- **backend, frontend**: el readiness de una conexión llega en el idioma del usuario, con cada hallazgo en su
  categoría (conexión, pool, servidor, sesión, privilegios, almacenamiento) y para qué usos importa; la interfaz lo
  agrupa por categoría y filtra con «Para qué la usas» (leer, escribir, cargar) sin volver a conectar.
- **backend, frontend**: «Preparar la base de datos» en la ficha de cada motor: qué revisa el readiness y por qué, el
  privilegio que necesita y si hace falta conexión (`GET /api/v1/engines/{db_type}/readiness-checks`, sin conectar).
- **docs**: guía de conexiones (bloques, reglas, parámetros renombrados, readiness, preparar la base de datos),
  despliegue (revisión `0018` y vuelta atrás), ayuda es/en y notas 3.0.0 en ADR-004; huecos G77-G82 resueltos.

## [2.15.0] - 2026-12-12

SemVer: MINOR. Carga bulk con util_bbdd 7.2.1: estrategia del UPDATE en la vista previa (W-15.1, G72) y opción de
desactivar los índices secundarios durante la carga (W-15.2, G71); sesión `2026-12-12-parametros-readiness`. Sin
migraciones de Alembic; basta con reconstruir la imagen. La vista previa y el resultado traen campos nuevos con valor
por defecto (`disable_indexes`, `index_results`) y la carga admite `accept_index_ddl`. La vuelta atrás es la imagen de
la 2.14.0, que lee las vistas previas y los resultados de la 2.15.0 (ignora los campos nuevos); una vista previa con
índices desactivados se cargaría en la 2.14.0 sin desactivarlos.

### Added

- **backend, frontend**: la vista previa de un UPDATE avisa si irá fila a fila (`update_row_by_row`: falta `TEMP` o
  `CREATE TEMPORARY TABLES`, de 2 a 12 veces más lento), si el privilegio no se pudo comprobar
  (`update_privilege_unverified`, MySQL/MariaDB con roles) o si SQL Server no tiene `OPENJSON`
  (`update_openjson_unavailable`, nivel de compatibilidad < 130). Lo lee de `BulkPreview.update_strategy`, sin
  escribir en el destino.
- **backend, frontend**: «Desactivar los índices secundarios» en la carga (solo insertar, sin plan paralelo; 422
  `runs.bulk.disable_indexes_insert_only` / `runs.bulk.disable_indexes_parallel`): util_bbdd desactiva los índices no
  únicos antes del primer bloque y los reconstruye al terminar, en la misma transacción. La vista previa avisa del
  coste por motor (`indexes_postgresql`, `indexes_sqlserver`, `indexes_oracle`, `indexes_no_effect` en InnoDB y
  SQLite, `indexes_none`); la carga exige además aceptar el DDL (`accept_index_ddl`, regla 6); el resultado lista cada
  índice (`index_results`) y avisa en rojo de los que no se restauraron. En Oracle, la carga escribe antes
  `sql/reconstruir_indices.sql` por si se corta por tiempo con los índices `UNUSABLE` (la web no lo ejecuta).
- **docs**: guía de la carga («Índices durante la carga», «Rendimiento por motor» al día), ayuda es/en, enmienda de
  ADR-010; huecos G77-G82 de util_bbdd (parámetros de conexión y readiness) y su ola 14 (8.0.0).

### Changed

- **backend**: util_bbdd 7.2.1 (W-15.0). Llegan sin cambios en la web: el recuento de coincidencias por PK con una
  consulta por motor (vista previa y carga UPDATE/DELETE; con PK compuesta, de 5 a 360 veces más rápido según el motor),
  el UPDATE de SQL Server por OPENJSON (con `pymssql`, de 1 300 a 36 000 filas/s), COPY también con «Conservar los valores IDENTITY del fichero»
  en PostgreSQL y el volcado hacia PostgreSQL de tablas con identity `GENERATED ALWAYS`, que antes quedaban en error
  sin cargar nada. Con `pymssql`, el UPDATE conserva ahora los microsegundos de las columnas `DATETIME2`.
- **backend, frontend**: el aviso `sqlserver_pymssql` de la vista previa de la carga solo sale en el INSERT: el UPDATE
  con `pymssql` ya va a la par que con `pyodbc`.

## [2.14.0] - 2026-12-11

SemVer: MINOR. Rendimiento de la carga bulk, medido por fases en los 5 motores del bench y SQLite (sesión
`2026-12-11-rendimiento-carga`). Sin migraciones de Alembic; basta con reconstruir la imagen. La vista previa trae un
campo nuevo con valor por defecto y el resultado de un insert deja `matches` en `null`, que el campo ya admitía. La
vuelta atrás es la imagen de la 2.13.2, que lee las vistas previas y los resultados de la 2.14.0 (ignora el campo
nuevo).

### Added

- **backend, frontend**: avisos de rendimiento en la vista previa de la carga (`performance_hints`, informativos):
  SQL Server con `pymssql`, el driver de la imagen por defecto (con 200 000 filas, 6 veces más lento que `pyodbc` al
  insertar y 18 al actualizar), y, sin «Paralelo», los hilos en que util_bbdd repartiría la carga.
- **docs**: «Rendimiento por motor» en la guía de la carga (filas/s por motor y operación, plan paralelo, Excel, PK
  compuesta, índices secundarios); notas en conexiones, despliegue y la ayuda; enmienda de ADR-010; huecos G71-G76 de
  util_bbdd y su ola 13 (7.2.0).

### Changed

- **backend**: un Excel se lee una vez por vista previa y por carga (antes 2 y 3 veces: el 92-94 % del tiempo con
  100 000 filas).
- **backend**: la carga INSERT ya no vuelve a contar las coincidencias por clave primaria (del 10 al 40 % de la
  carga): las contó la vista previa y solo deciden al actualizar o borrar.
- **backend**: con «Paralelo» y un plan de un hilo, o sin aceptar la carga no atómica, la carga va por bloques en vez
  de juntar el fichero en memoria (2,3 veces el tamaño del CSV, sin ganar tiempo). El aviso de memoria solo sale con
  un plan de más de un hilo.
- **backend**: el INSERT en SQL Server con `pymssql` prepara el lote siguiente mientras envía el actual
  (`prefetch_blocks`, −8 %); en los demás motores y drivers no ganaba.

### Fixed

- **frontend**: el test de cierre de sesión ya no depende del instante en que el menú de usuario es visible en jsdom.

## [2.13.2] - 2026-12-11

SemVer: PATCH. Solo frontend; sin migraciones ni cambios en los endpoints (vuelta atrás: 2.13.1).

### Fixed

- **frontend**: en la carga bulk, mientras se leían las columnas del fichero el botón «Vista previa» quedaba
  deshabilitado sin ningún aviso. Ahora se indica «Leyendo el fichero…» (y «Leyendo las columnas de la tabla…» al
  consultar el destino), y bajo el botón deshabilitado aparece lo que falta: fichero, columnas, conexión o tabla.

## [2.13.1] - 2026-12-11

SemVer: PATCH. Sin migraciones ni cambios en los endpoints; basta con reconstruir la imagen (vuelta atrás: 2.13.0).

### Fixed

- **backend**: en la carga bulk (y en los demás formularios que leen el catálogo), una conexión privada de otro
  usuario vinculada al proyecto daba «No se pudo leer el catálogo de la conexión»: los endpoints de schemas, árbol y
  tabla solo admitían conexiones propias o compartidas (404). Ahora también las de los proyectos de los que se es
  miembro (`get_readable`); DDL, queries nombradas, invalidar caché y SQL libre siguen exigiendo verla.

## [2.13.0] - 2026-12-11

SemVer: MINOR. util_bbdd 7.1.0, que asume lo que la web resolvía por su cuenta (G62-G68); sin migraciones de Alembic
ni cambios en los endpoints. Basta con reconstruir la imagen; la vuelta atrás es la imagen de la 2.12.0.

**Al actualizar**: las vistas previas de volcado y de carga bulk hechas con la 2.12 y sin aplicar tienen otra huella;
al aplicarlas se pide repetirlas (no se escribe nada).

### Changed

- **backend**: util_bbdd 7.1.0.
- **backend**: los fallos de Graphviz y de las plantillas Word y Excel se reconocen por el código de util_bbdd
  (`DOC_GRAPHVIZ_FAILED`, `DOC_WORD_TEMPLATE_*`, `DOC_EXCEL_TEMPLATE_*`), sin leer textos (G62, G64).
- **backend**: los errores se clasifican por la familia que da util_bbdd (`category`); lo demás, por su tipo, como
  antes (G63).
- **backend**: los mensajes de error del motor se sanean con `sanitize_error_message` de util_bbdd; el filtro de
  valores propio se mantiene como defensa (G68).
- **backend**: el guardián de SQL libre usa `validate_read_only` de util_bbdd, con los mismos mensajes; se mantiene
  la transacción de solo lectura (G65).
- **backend**: la vista previa de carga bulk usa `BulkCrud.preview` (mapeo, columnas obligatorias, clave primaria,
  identity) y las huellas de volcado y carga salen de los `fingerprint()` de util_bbdd (G66, G67).
- **docs**: huecos G62-G70 en `UTIL_BBDD_GAPS.md`; G69 y G70 siguen como defensas (D12-5).

## [2.12.0] - 2026-12-10

SemVer: MINOR. Node 26 en la imagen, FastAPI 0.166 y el resto de dependencias al día; sin migraciones de Alembic ni
cambios en los endpoints (solo `format: binary` en el contrato). Basta con reconstruir la imagen; la vuelta atrás es la
imagen de la 2.11.2.

Actualización a las últimas versiones del 2026-12-10. **Excepción única a la regla de las dos semanas**
(SHARED § Dependencias), decidida por el responsable: el corte `exclude-newer` y `npm --before` son el propio día.
En la próxima actualización vuelve a aplicarse la regla.

### Changed

- Imagen y CI: Node 26.15.0 (LTS activa; antes 24.21.0, ya en mantenimiento), Python 3.15.3 y uv 0.13.13
  (`setup-uv` v10). `engines.node` pasa a `>=26`.
- Backend: dependencias al día, entre ellas FastAPI 0.166 (antes 0.142), Starlette 1.10, Uvicorn 0.56,
  cryptography 51.0.1, pwdlib 0.4.2, SQLAlchemy 2.1.10, pandas 3.1.2, python-dateutil 4.0 (ya sin `six`) y
  Zensical 0.1.6. Mínimos nuevos: `fastapi>=0.166`, `uvicorn>=0.56`, `pwdlib>=0.4.2`, `cryptography>=51.0.1`
  (la 51.0.0 tenía dos regresiones en Fernet).
- Contrato: FastAPI marca los campos de fichero de los formularios con `format: binary` (`openapi.json` y
  `schema.d.ts`); sin cambios en los endpoints.
- Backend: util_bbdd 7.0.1 (antes 7.0.0): solo sube los mínimos de sus dependencias; la API no cambia (ADR-006).
- Frontend: dependencias npm al día (Mantine 9.9, Vite 8.4, DOMPurify 3.5.1, mermaid 12.4, marked 18.4, eslint
  10.16…). TypeScript sigue en 5.9.3: `openapi-typescript` 7.13 solo admite TypeScript 5 y `typescript-eslint`
  8.75, `<6.1`.

### Fixed

- Inicio de sesión: un hash de contraseña guardado mal formado o desconocido cuenta como contraseña no válida en vez
  de dar un error 500 (pwdlib 0.4 lanza `HashVerificationError`; `UnknownHashError` ya existía).

### Security

- Frontend (solo herramientas de desarrollo): `cross-spawn` 7.1.2 (inyección de comandos en Windows) y `minimatch`
  11.0.12.

## [2.11.2] - 2026-12-10

SemVer: PATCH. Dependencias del frontend y escaneo de la imagen; sin cambios en la API ni migraciones de Alembic.
Basta con reconstruir la imagen; la vuelta atrás es la imagen de la 2.11.1.

### Changed

- Frontend: 18 dependencias npm al día (PR #48), entre ellas Mantine 9.8.2, TanStack Query 5.108.4, react-router
  8.5.3, i18next 27.2.9, marked 18.3.0, eslint 10.15.0 y vitest 5.1.2. `@testing-library/jest-dom` 8 (MAJOR) solo
  quita el soporte de vitest anterior a la 5 y se usa únicamente en tests.
- Imagen: `.trivyignore` sin excepciones. CVE-2026-84782 (openssl) y CVE-2026-109518 (apt) ya no aparecen con la
  base 3.15.2 y los parches de Debian del día (Trivy sin el fichero: 0 hallazgos HIGH/CRITICAL).

## [2.11.1] - 2026-12-10

SemVer: PATCH. Solo cambia la versión de util_bbdd; sin cambios en la API ni migraciones de Alembic. Basta con
reconstruir la imagen; la vuelta atrás es la imagen de la 2.11.0.

### Changed

- Backend: util_bbdd 7.0.0 (antes 6.1.0). Solo sube el mínimo de Python a 3.15, que el backend ya usa desde la
  2.11.0; la API de util_bbdd no cambia (ADR-006).

## [2.11.0] - 2026-12-09

SemVer: MINOR. Python 3.15 en el backend y la imagen, sin cambios en la API ni migraciones de Alembic. Basta con
reconstruir la imagen (`docker compose up -d --build`); la vuelta atrás es la imagen de la 2.10.0.

### Security

- Frontend: DOMPurify 3.5.0 (antes 3.4.17) corrige dos bypass de `SAFE_FOR_TEMPLATES` (GHSA-qm7q-q8h9-jg8q y
  GHSA-hrxw-jjj6-2g2j), que hacían fallar el job `audit` del CI desde el 2026-12-07. Mermaid 12.3.0 usa la misma
  copia.
- Imagen: sin `pip` en el Python del sistema (ni su copia de `ensurepip`). La aplicación corre desde `/opt/venv` y no
  lo usa; sus dependencias internas (urllib3, msgpack, setuptools) daban 5 avisos HIGH en Trivy con la base 3.15.2.

### Changed

- Backend en **Python 3.15** (antes 3.12): `requires-python = ">=3.15,<3.16"`, imagen base
  `python:3.15.2-slim-bookworm`, CI en 3.15 y ruff (`py315`) y mypy apuntando a 3.15. Sin cambios en la API.
- `uv.lock`: corte `exclude-newer` al 2026-11-25 y subidas mínimas para tener wheels cp315: pydantic 2.14.4
  (pydantic-core 2.50.5), PyYAML 6.0.4, httptools 0.9.0, mariadb 1.1.15, pyodbc 5.5.0 y JPype1 1.8.1 (excepción
  `exclude-newer-package` justificada en `pyproject.toml`); ruff 0.17.6 (soporte estable de 3.15).
- Docs: la excepción `PYSEC-2026-217` de `pip-audit` cita mariadb 1.1.15, que sigue afectada (sin versión
  corregida); revisión el 2027-02-26.

## [2.10.0] - 2026-12-01

### Added

- Conexiones: *Duplicar* en el detalle (también de las compartidas) abre el alta rellena con el motor, la
  descripción y los parámetros de la original y un nombre libre («Ventas (copia)»). La contraseña no se copia nunca;
  la copia empieza privada y de solo lectura. Sin cambios en la API.

### Changed

- Docs: *Solución de problemas* recoge `DPI-1047 … libclntsh.so: file too short` (Instant Client de Oracle
  descomprimido en Windows, con los enlaces simbólicos rotos) y cómo rehacer los enlaces en el volumen sin volver a
  copiarlo.

## [2.9.1] - 2026-12-01

### Fixed

- Artefactos: la vista previa Markdown resalta los bloques de SQL, con los mismos colores que el visor de la
  documentación.
- Artefactos: un fichero de más de 2 MB (p. ej. `outputs/plan/migration_plan.json`) ya no muestra la alerta de
  error «El artefacto es demasiado grande para la vista previa»: dice cuánto ocupa y el límite, y no pide la vista
  previa.
- `.env.example`: `UBW_TAG` estaba en 2.7.0.

## [2.9.0] - 2026-11-30

### Changed

- util_bbdd 6.1.0.
- Los errores de la migración por par de motores no soportado o filtro sin tablas se reconocen por el `code` de
  util_bbdd (G58), no por su texto.
- Documentación (util_bbdd 6.1.0, G58): los errores del mapa de trazabilidad y de la documentación anterior se
  componen con el `code` y los `params` de util_bbdd, en el idioma de la interfaz (antes, el texto en español de
  util_bbdd); el mapa lista cada error por separado (hasta 10). Las plantillas Word y Excel rechazadas se reconocen
  por su código.

## [2.8.0] - 2026-11-30

### Added

- **Tipos de datos en el plan de migración** (E5, util_bbdd 6.0.0, GAPS G59): tarjeta «Tipos de datos» con un
  selector por cada tipo origen que tiene alternativas en el par de motores (`GET /api/v1/engines/migration/type-choices`);
  parámetro `type_overrides` de `migrate_plan` (`TIPO=TIPO DESTINO; …`). El plan lista los tipos elegidos y cada columna
  cambiada lleva su aviso `TYPE_OVERRIDDEN`.
- **Filtro de tablas en el grafo de relaciones** (E6, G60): «Incluir»/«Excluir» con «Probar patrones» cuando no hay
  tabla central; con tabla central, 422.
- `UBW_GRAPH_WORKERS` (2 por defecto): procesos de Graphviz simultáneos del grafo de todas las tablas, que util_bbdd
  6.0.0 genera por tandas en paralelo (G61), y de los diagramas de la documentación.

### Changed

- util_bbdd 6.0.0. Hacia Oracle, `DATETIME(n)` con fracciones de segundo se planifica como `TIMESTAMP(n)` y
  `DATETIME` de SQL Server como `TIMESTAMP(3)` (antes `DATE`): elige `DATE` en «Tipos de datos» para lo anterior.
- Los errores del filtro del grafo y de los tipos elegidos se reconocen por el `code` de util_bbdd (G58), no por su
  texto.

## [2.7.0] - 2026-11-30

### Added

- Ayuda de la aplicación (ADR-016, regla 10), en español e inglés:
  - botón **?** en la cabecera, **F1** y **?**: panel lateral con la ayuda de la pantalla actual (en el detalle de una
    ejecución, la de su operación);
  - **Cómo leer esta sección** en los resultados y un **?** en cada tarjeta de «Lanzar ejecución»;
  - **centro de ayuda** (`/help`, *Ayuda* en el menú del usuario): índice por grupos, buscador sin tildes, glosario,
    preguntas frecuentes y el asistente **¿Qué operación necesito?**;
  - tarjeta **Primeros pasos** en el inicio, que marca sola lo que ya está hecho.
- Contenido en `docs/help/{es,en}/` (15 páginas), publicado también en el sitio de documentación.

### Changed

- El texto del inicio explica qué hace la aplicación y remite a los primeros pasos y a la ayuda.

## [2.6.0] - 2026-11-30

### Added

- Plan de migración: pestaña **Resumen** con los avisos agrupados por severidad y categoría (cuántos, en cuántas
  tablas, un ejemplo y sus alternativas) y **Ver** para filtrar; **Avisos** paginados con búsqueda, filtros y CSV;
  **Tablas** en lista-detalle con los tipos y avisos de cada tabla; **Script** completo con resaltado.
- Volcado (vista previa y resultado): contadores que filtran (con incidencias, sin destino, en ciclo, con error, con
  rechazos…), «Con incidencias» de entrada con más de 50 tablas, lista paginada con búsqueda y orden, y **CSV** de
  lo filtrado o de todo (separador según el idioma y fórmulas neutralizadas).
- Grafos de relaciones: lista de tablas con búsqueda y visor de cada imagen ajustado al ancho, con zoom, 100 % y
  abrir en pestaña nueva; sin tabla central, «Lanzar ejecución» avisa del volumen.

### Changed

- Comparación: cada pestaña (tablas, vistas, rutinas) en lista-detalle con búsqueda; los contadores de estado filtran
  (sustituye el acordeón con «Mostrar más»).
- Los avisos del volcado nombran como mucho 10 tablas («… y N más»).
- Las listas de artefactos y de objetos se recorren con el teclado (eran enlaces sin destino).

### Fixed

- La *Severidad* («INFORMACIÓN») y los estados del volcado y de la comparación ya no se recortan en las tablas: la
  corrección de la 2.4.0 (celda sin partir) no bastaba con la etiqueta del badge de Mantine.
- Los JSON grandes (hasta 2 MB) se ven sangrados en la vista previa, aunque no se resalten.

### Security

- La imagen recoge cada día los parches de Debian aunque se construya con caché (`APT_REFRESH`, en el CI y en
  `docs/guides/publicar_version.md`): el CI de la 2.5.0 falló en Trivy por `zlib1g` y `libzstd1` con arreglo publicado.

## [2.5.0] - 2026-11-30

### Added

- Límite de tiempo por operación (ADR-017): 6 h para documentación, grafos y comparación (1 h el resto);
  «Lanzar ejecución» muestra el límite.
- *Administración → Límites de las ejecuciones* (permiso *Administrar ejecuciones*): tiempo máximo general, parada por
  inactividad y límite de cada operación, en minutos, sin reiniciar y auditado (`run.limits_update`);
  `GET`/`PATCH /api/v1/admin/run-limits`. Las variables `UBW_JOB_*` (también `UBW_JOB_TIMEOUT_OVERRIDES`, JSON por
  operación) son el valor por defecto.
- Grafo de relaciones: se detiene si pasa `UBW_JOB_IDLE_TIMEOUT_SECONDS` (30 min) sin avanzar (`job_idle_timeout`).
- `GET /operations`: `timeout_seconds` e `idle_timeout_seconds` por operación.

### Changed

- El motivo de una ejecución cortada por tiempo dice la duración legible, el último progreso, que los ficheros
  generados se conservan y qué hacer.
- `docker-compose.yml` pasa `UBW_JOB_TIMEOUT_SECONDS`, `UBW_JOB_TIMEOUT_OVERRIDES` y `UBW_JOB_IDLE_TIMEOUT_SECONDS` a
  web y worker (antes el límite no se podía cambiar sin editar el compose); ejemplo en `.env.example`.
- Huecos de util_bbdd G59 (elegir el tipo destino en la migración), G60 (filtro en los grafos) y G61 (grafos en
  paralelo) registrados.

## [2.4.0] - 2026-11-30

### Added

- Ejecuciones: vista previa resaltada de los JSON de resultados (`preview.json` y `result.json` de la carga y el
  volcado, el plan, el diff) y de la auditoría JSON Lines (`carga.jsonl`, `volcado.jsonl`, `migracion.jsonl`), y
  resaltado JSON de `run.log` y `run.json`, con **Copiar**.
- Grafos de relaciones: **Descargar ZIP** con todas las imágenes (`GET /runs/{id}/archive?format=graphs`); un clic en
  una imagen de la galería la abre en una pestaña nueva.
- Plan de migración: **Descargar script SQL** como botón principal; volcado: **Informe del volcado (Excel)** como
  botón principal de *Resultado del volcado*.
- ADR-016 y regla del proyecto para las pantallas de resultados (`frontend.instructions.md`, `resultRule.test.ts`).

### Changed

- Detalle de una ejecución: todos los resultados en secciones plegables comunes (título, resumen y descargas
  visibles plegadas); en la documentación, las tarjetas de formato y los cambios empiezan plegados (un enlace `?md=`
  abre la del Markdown), y Word o Excel con un solo fichero se descargan desde la cabecera.
- *Artefactos* ya no lista lo que está en una sección de resultados (Word y Excel de la documentación y la comparación,
  las imágenes de los grafos, el script del plan y `volcado.xlsx`): dice cuántos hay y dónde.
- Plan de migración: la *Severidad* de los avisos no se parte ni se recorta.
- Configuración de una ejecución sin diseño propio (p. ej. la vista previa de la carga): los parámetros ocupan todo el
  ancho en tres columnas.
- *Configuración* de la carga bulk (vista previa y carga), el volcado, la restauración de constraints y la aplicación de
  una migración: los parámetros se muestran con su nombre (antes, el técnico: `target_connection`, `on_error`…), y las
  operaciones y modos con su texto (*Insertar*, *Modo seco*…).
- Comparación: *Informes de la comparación* empieza plegada, con sus descargas en la cabecera; si hay script SQL se abre
  para que su aviso se lea antes de descargarlo.
- Visor de código: alto máximo en lugar de fijo (sin hueco en blanco con ficheros cortos).
- Guías de proyectos y ejecuciones, documentación, migración, volcado y carga actualizadas con lo anterior.

## [2.3.0] - 2026-11-27

### Added

- Menú lateral: se contrae entero a una barra de iconos (con su nombre al pasar por encima) y cada grupo se pliega;
  el navegador lo recuerda y el grupo de la página actual queda siempre abierto.
- Roles: los permisos se agrupan como el menú de *Administración* (más *Conexiones y bases de datos*), con una
  casilla *Todos* por grupo que solo marca los permisos que tienes.

### Changed

- Regla de formularios: la ayuda de los campos va debajo del campo, para alinear las filas de varias columnas; los
  botones de los formularios en línea se alinean con `InlineAction` (Destinos permitidos, conexiones y miembros de
  un proyecto, plantillas, carga bulk).
- Auditoría: *Fecha*, *Resultado*, *Quién* e *IP* no se parten, y *Detalles* muestra todos los campos, uno por
  línea, sin ensanchar la tabla.
- Destinos permitidos: el buscador dice «Buscar por destino o descripción».
- Motores: la tabla *Parámetros de conexión* usa todo el ancho; el parámetro (con sus etiquetas), el *Tipo* y
  *Por defecto* no se parten y la descripción ocupa el resto.

### Security

- Imagen: la etapa `runtime` aplica al construirse los parches de seguridad de Debian (`apt-get upgrade`); corrige
  CVE-2025-6020 (linux-pam, HIGH) de la imagen base.

## [2.2.1] - 2026-11-27

### Changed

- Frontend: 23 dependencias al día (PR de Dependabot #26), entre ellas Mantine 9.8, React 19.3.1, React Router 8.5,
  TanStack Query 5.107, i18next 27, react-i18next 18, Vite 8.3.8, Vitest 5.1, Playwright 1.65 y jsdom 31. Sin cambios
  visibles.
- CI: actions al día (Dependabot #32): `checkout` 7, `setup-uv` 7, `setup-node` 7, `setup-buildx-action` 4,
  `build-push-action` 7 y `upload-artifact` 7.

### Fixed

- Usuarios › Transferir: el destino elegido se lee sin suponer que Mantine siempre pasa la opción (tipos de Mantine
  9.8).
- Pruebas: con jsdom 31, que evalúa los `@media`, las clases `hiddenFrom`/`visibleFrom` de Mantine ocultaban los
  controles de móvil; los helpers de render las desactivan (`Providers` acepta `withGlobalClasses`, `true` por
  defecto).

## [2.2.0] - 2026-11-26

### Added

- CI: **escaneo de la imagen** runtime con Trivy 0.76.1 en el job `image` (paquetes de Debian y de Python): falla ante
  vulnerabilidades HIGH/CRITICAL con arreglo publicado. Excepciones en `.trivyignore`, con motivo y fecha de revisión en
  la guía de desarrolladores.
- CI: la E2E incluye la **migración real PostgreSQL → MySQL** y la prueba de conexión contra PostgreSQL, con un bench
  PostgreSQL 17.11 + MySQL 8.4.11 dentro del job (`docker/compose.e2e.yml`, contraseña de un solo uso).
- ruff vigila la complejidad (C901 con máximo 12 y PLR0915) en `backend/app`.

### Changed

- **Migración `0017`**: quita `users.role`, `can_run_sql`, `can_apply_ddl` y `can_write_data`, sin uso desde los roles
  (2.0.0). Recrea `users` sin tocar sus filas hijas (sesiones, conexiones, proyectos, auditoría). Para volver a una
  versión anterior, primero `alembic downgrade 0016` con la imagen 2.2.0 (ver *Despliegue › Actualizar*).
- Las migraciones de Alembic se ejecutan con `foreign_keys=OFF` y comprueban `foreign_key_check` al terminar: recrear
  una tabla ya no puede borrar en cascada.
- **Se retira la compatibilidad con ejecuciones anteriores a la 1.3.0**: un plan de migración sin
  `migration_plan.json` ya no se aplica (422 `runs.migrate.plan_too_old` al encolar: hay que volver a planificar) y un
  diff de comparación anterior a la 1.2.0 ya no se abre ni entra en la evolución. Con la retención por defecto (30 días)
  esas ejecuciones ya no existen.
- Imagen base `python:3.12.15-slim-bookworm` (antes 3.12.14): corrige 8 vulnerabilidades HIGH/CRITICAL de Debian.
- Backend (interno, sin cambios de comportamiento): las comprobaciones antes de escribir en una BD destino (permiso y
  propietario, vista previa reciente, destino escribible y del mismo motor, confirmación del alias, una escritura por
  destino) se comparten en `app/domain/runs/targets.py` en lugar de repetirse en la migración, el volcado, la
  restauración de constraints y la carga. Nuevas pruebas fijan el `code` de cada regla al encolar un volcado o una
  carga. `runs.service.enqueue` y `run_bulk` se dividen en fases.
- Pruebas: `TestClient` usa `httpx2` (dependencia de desarrollo, en lugar de `httpx`); la suite ya no muestra avisos.
  `scripts/load_test.py` también usa `httpx2`.

## [2.1.1] - 2026-11-26

### Added

- CI: job **`e2e`** con Playwright contra la imagen levantada con `docker compose` (admin E2E de un solo uso y BD
  SQLite de los fixtures; sin el bench de motores reales) y job **`audit`** con `pip-audit` y `npm audit`: fallan ante
  una vulnerabilidad en Python o en las dependencias de producción de npm; las de desarrollo solo avisan. Los dos se
  ejecutan también cada lunes. Excepciones con motivo y fecha de revisión en la guía de desarrolladores.
- `scripts/e2e_prepare.sh`: prepara un compose levantado para la E2E (CI y local).

### Fixed

- E2E (no se había ejecutado desde la 2.0.0): Playwright navega con `locale: 'es-ES'`, porque sin sesión la SPA sigue
  el idioma del navegador; `members.spec` escribe en el campo con sugerencias (un combobox desde la 1.22.0) y
  `documentation.spec` espera el detalle de la ejecución antes de buscar «Correcta». Sin cambios en la aplicación.

### Security

- Backend: `certifi` 2026.10.23 (PYSEC-2026-4320) y `opentelemetry-api` 1.45.2 (GHSA-mf5v-w3w3-f6cg).
- Frontend (solo pruebas): `undici` 8.12.4 por debajo de jsdom.

## [2.1.0] - 2026-11-26

### Added

- **Errores de la API en el idioma del usuario** ([ADR-015](docs/adr/ADR-015-idioma-de-los-mensajes-de-la-api.md)):
  título, detalle y errores por campo (también los de validación de Pydantic) según `Accept-Language` (`es`/`en`), con
  `Content-Language` y `Vary: Accept-Language`. Todo *problem details* y cada entrada de `errors` llevan un `code`
  estable (`runs.preview_expired`, `connection_not_found`…). El motivo del fallo de una ejecución se guarda como clave y
  parámetros (`runs.error_detail`, migración `0016`) y se muestra en el idioma de quien la consulta. Catálogo en
  `backend/app/i18n/catalog/`; una prueba exige las mismas claves y marcadores en los dos idiomas y que ningún error
  se construya con un texto.

### Changed

- Frontend: `ErrorAlert` muestra el título que envía la API cuando trae `code`; sin él (p. ej. una respuesta de un
  proxy), el de su estado HTTP traducido en el frontend, como en la 2.0.0.
- Con la interfaz en inglés siguen en español el progreso y el log de las ejecuciones, los avisos de la documentación,
  los textos que vienen de util_bbdd dentro de un mensaje (G58), el motivo del fallo de las ejecuciones anteriores a
  la 2.1.0 y los documentos generados (su idioma es el parámetro *Idioma* de cada ejecución).
- Migración `0016` (`runs.error_detail`, columna nueva sin datos). Sin variables `UBW_*` nuevas. La API solo se
  amplía (`code`, `errors[].code`, cabeceras): un cliente de la 2.0.0 sigue funcionando.

## [2.0.0] - 2026-11-26

### Added

- **Roles y permisos** ([ADR-014](docs/adr/ADR-014-roles-y-permisos.md)): *Administración → Roles* para crear roles con
  permisos de un catálogo de 13 (gestionar usuarios, roles, sesiones, plantillas globales, queries nombradas,
  destinos permitidos, almacenamiento y ejecuciones; ver la auditoría; compartir conexiones; SQL libre; aplicar DDL;
  escribir datos). Roles base «Administrador» (todos) y «Usuario» (ninguno). Nadie da ni quita un permiso que no
  tiene ni cambia su propio rol; quitar permisos o cambiar el rol cierra las sesiones; todo se audita (`role.*`). API
  `/api/v1/roles` y `/api/v1/roles/permissions`. El menú *Administración* y cada una de sus rutas siguen los permisos
  del rol.
- **Idioma de la interfaz** por usuario, español o inglés (británico), en el menú de usuario junto al tema: se guarda
  en la cuenta (`Me.language`, `PATCH /auth/me/preferences`), se aplica al momento sin recargar y decide también el
  formato de fechas y números (`en-GB`). Antes de iniciar sesión, el último idioma del navegador o su preferencia.
  Cabecera `Accept-Language` en todas las peticiones. Traducción completa en `frontend/src/i18n/en/`; una prueba exige
  las mismas claves y marcadores en los dos idiomas.

### Changed

- **API (incompatible)**: `Me` y `UserOut` sustituyen `role` (`admin`/`user`), `can_run_sql`, `can_apply_ddl` y
  `can_write_data` por `role` (`{id, name, builtin}`) y `permissions`; `UserCreate`/`UserUpdate` reciben `role_id`;
  `GET /users` filtra por `role_id`; el motivo de transferencia `target_not_admin` pasa a `target_cannot_share`.
  `PreferencesUpdate` acepta `color_scheme` y/o `language`.
- Migraciones `0014` (roles; cada usuario conserva sus permisos y los administradores ganan SQL libre, aplicar DDL y
  escribir datos) y `0015` (`users.language`), sin recrear `users`. `users.role` y `users.can_*` quedan sin uso,
  sincronizados con el rol para poder volver a la 1.24.0.
- Con la interfaz en inglés, el título de los errores de la API se traduce por estado HTTP; su detalle, los mensajes
  de las ejecuciones y los documentos generados siguen en español.

## [1.24.0] - 2026-11-25

### Added

- Idioma de los documentos e informes (util_bbdd 5.10.0): nuevo parámetro **Idioma** (*Español* por defecto o
  *English*) en la documentación (tarjeta *Formatos*), la comparación (*Informes*) y el volcado (*Carga y
  errores*; se aplica al informe Excel de `dump_apply`). Se pasa a util_bbdd como `locale`. No cambia la interfaz de
  la web ni los datos que muestra (diferencias, resultado del volcado). El visor de la documentación Markdown pone
  el `lang` de cada página según el idioma de la ejecución (`es` en las anteriores).

### Changed

- Backend: util_bbdd fijado en **5.10.0** (wheel de la release `v5.10.0`, hash en `uv.lock`; antes 5.9.1).
- Frontend (i18n): el error de red al subir un fichero y el título por defecto de los errores sin *problem details*
  salen de las traducciones (antes «No se pudo enviar el fichero» y «Error» fijos en el código). Las fechas y los
  números se formatean con la locale del idioma activo de i18next (`es-ES` para español, igual que antes). Se borra la
  clave sin uso `nav.phase`. Nueva prueba `i18n/literals.test.ts`: falla ante textos visibles escritos en el código
  (texto JSX, atributos como `aria-label` o `title`, títulos y mensajes, fallbacks) y ante claves `t()` que no existen,
  con una lista de términos técnicos permitidos por fichero.

## [1.23.0] - 2026-11-25

### Changed

- Detalle de una ejecución: los parámetros ya no se listan como una tabla de nombres internos. La sección
  **Configuración** (plegada al abrir) muestra las mismas tarjetas que *Lanzar ejecución*, en solo lectura y más
  compactas: interruptores como chips (activado/desactivado), opciones traducidas, conexiones con su nombre, plantillas
  por nombre y ejecuciones anteriores enlazadas. Indica cuántos parámetros difieren del valor por defecto actual y
  permite ver solo esos. Usuario, fecha, duración y tamaño pasan a una franja horizontal, y el título usa el nombre
  legible de la operación. Sin cambios en la API.

## [1.22.0] - 2026-11-24

### Added

- Usuarios: **eliminar** un usuario sin dependencias (`DELETE /api/v1/users/{id}`, ADR-013). No se puede si es tu
  cuenta, el único administrador activo, miembro o creador de algún proyecto, o dueño de conexiones compartidas o
  asociadas a proyectos; la ventana de confirmación lo explica con la lista de proyectos y conexiones
  (`GET /api/v1/users/{id}/deletion-check`; el `409` lleva el mismo detalle). Se audita como `user.delete`.
- Usuarios: el **alta** admite las mismas opciones que la edición (cuenta activa, SQL libre, aplicar DDL, escribir
  datos y cuota propia).
- Usuarios: filtros por **rol** y **estado** (`active`, `inactive`, `locked`), columna **Proyectos** ordenable
  (`project_count`) y marca *Único administrador* (`UserPage.active_admins`), cuyo rol y estado no se pueden cambiar.
- Usuarios: **desbloquear** la cuenta bloqueada por intentos fallidos (`POST /api/v1/users/{id}/unlock`, auditado como
  `user.unlock`).
- Proyectos: **sugerencias** de usuarios al añadir miembros (`GET /api/v1/projects/{id}/member-candidates`, solo
  propietarios; mínimo 2 caracteres, máximo 10 resultados, solo usuario y nombre visible de usuarios activos).
- Usuarios: **transferir** a otro usuario activo los proyectos que creó (su carpeta del workspace se mueve y se
  reescriben las rutas de ejecuciones, ficheros y plantillas), la propiedad de sus proyectos y sus conexiones
  compartidas o en uso, opcionalmente quitándolo de todos los proyectos (`GET /api/v1/users/{id}/transfer-preview`,
  `POST /api/v1/users/{id}/transfer`, auditado como `user.transfer`; enmiendas de ADR-013 y ADR-005). Nombres
  repetidos con « (de <usuario>)»; diario en `workspace/.transfers/` que el worker resuelve al arrancar si la
  transferencia se interrumpe. En la ventana de *Eliminar*, botón **Transferir…**.
- Ejecuciones: ordenar por **proyecto** (`sort=project` en `/api/v1/runs` y `/api/v1/projects/{id}/runs`).

### Changed

- Auditoría: cada evento guarda el nombre del actor (`audit_log.actor_name`, migración 0013, rellenada con los
  existentes), que se sigue mostrando si el usuario se borra.
- «Siempre un administrador activo»: tras escribir se vuelve a contar y, si no queda ninguno, se deshace la operación
  (dos peticiones simultáneas ya no pueden quitar los dos últimos).
- Dependencia de `util_bbdd` actualizada de 5.9.0 a 5.9.1, con el wheel de la release y su hash fijados mediante
  `backend/pyproject.toml` y `backend/uv.lock` (ADR-006).

## [1.21.1] - 2026-11-24

### Fixed

- Menú de usuario: el aviso «No se ha podido guardar el tema» se anuncia desde una región `alert` fuera del menú
  (un `menu` solo admite opciones, grupos y separadores); dentro, el texto visible describe el grupo *Tema*. El rótulo
  del grupo usa un identificador único (`useId`).
- Vista previa de Markdown en los resultados: al cambiar de tema el iframe se recarga una sola vez, con estilos y
  diagramas Mermaid del mismo tema (antes pasaba por un paso intermedio con los diagramas del tema anterior).
- Migraciones 0005, 0006, 0007 y 0010: en SQLite, el modo batch recreaba `users` y su `DROP TABLE` borraba en cascada
  las sesiones, conexiones y proyectos de cada usuario (y dejaba la auditoría sin autor). Afectaba al `upgrade` de la
  0005-0007 desde una base de la 0.4.x o anterior y a cualquier `downgrade` por debajo de la 0010. Ahora usan
  `ADD COLUMN` y `DROP COLUMN` nativos (SQLite ≥ 3.35); el esquema resultante no cambia.

### Documentation

- Despliegue: bajar por debajo de la revisión 0010 solo con una imagen 1.21.1 o posterior (aviso junto a la tabla de
  revisiones de `deployment.md`).
- API: descripción completa de `PATCH /api/v1/auth/me/preferences` (idempotente, sin auditoría, cabecera CSRF) y de
  `PreferencesUpdate.color_scheme` en el OpenAPI; sin cambios en el contrato.
- ADR-007, enmienda 1.21.0: el visor Markdown y las vistas previas siguen el tema (paletas AA, Mermaid en serie, sin
  cambios en `sandbox`, CSP ni puente). `architecture.md`: el tema y `public/color-scheme.js`.
- Guías: tema en el visor de la documentación y en el navegador de artefactos; en *Usuarios y sesiones*, el rol
  `user`, la accesibilidad del selector y la API del tema.
- Revisión completa de la documentación frente al código de la 1.21.0:
    - Guías de uso: ventana «Lanzar ejecución» por grupos (1.20.0), **Copiar SQL** en los scripts, rangos y valores
      por defecto, límites de la carga administrables, auditoría con sus filtros, roles, y textos que seguían
      diciendo «vigente en 1.0.0» o describían funciones ya implementadas como futuras.
    - Operación: versiones de ejemplo, tabla de revisiones de Alembic por versión, CSP real, tamaño de la imagen,
      problemas frecuentes nuevos y evidencias del ASVS revisadas (sin cambios de veredicto).
    - Técnica: `architecture.md` (util_bbdd 5.9.0, módulos reales, variables del *entrypoint*), `onboarding_dev.md`,
      índice con la API (OpenAPI), ROADMAP con 1.19.0–1.21.0 y enmiendas en ADR-003, 005, 006, 008 y 011.
    - API: docstrings en los endpoints que no tenían, códigos 403/404/409/413/415 alineados con el código y 403 CSRF
      documentado en cuatro rutas que lo omitían; solo cambian descripciones del OpenAPI.

## [1.21.0] - 2026-11-23

### Added

- **Tema claro, oscuro o del sistema, guardado en la cuenta**: menú con tu nombre → *Tema*. La elección acompaña al
  usuario en cualquier navegador; la página se pinta desde el primer momento con el último tema usado en ese
  navegador (`color-scheme.js`, sin destello). Las vistas previas de Markdown y los diagramas Mermaid siguen el tema.
  Cambiar el tema no se audita (preferencia estética, sin efecto en la seguridad).
- API: `Me.color_scheme` (`light` | `dark` | `auto`) en `GET /api/v1/auth/me` y `POST /api/v1/auth/login`, y
  `PATCH /api/v1/auth/me/preferences` (solo la propia cuenta; 422 con un valor o un campo desconocido).
- Migración **0012**: `users.color_scheme` (`auto` en las cuentas existentes) con `ALTER TABLE ... ADD COLUMN`, sin
  recrear `users`. El `downgrade` usa `DROP COLUMN` (SQLite ≥ 3.35).

### Changed

- Color de los enlaces en las vistas previas de Markdown en tema claro: `#1864ab` (el anterior, `#1c7ed6`, no
  llegaba al contraste AA sobre blanco).

## [1.20.0] - 2026-11-17

### Changed

- **Ventana «Lanzar ejecución» más ancha y reorganizada**: lista de operaciones agrupada por intención a la izquierda
  (al abrir se elige la documentación, no la prueba del motor) y formulario en tarjetas a la derecha, con *Origen* y
  *Destino* primero, opciones de cada formato junto a él, opciones avanzadas plegadas y pie fijo con un resumen de lo
  que hace la operación. Pantalla completa en el móvil.
  - Volcado: el filtro elige entre **Todas**, **Lista exacta** o **Patrones** (no se pueden combinar); los
    rechazos máximos solo aparecen al **apartar** filas, y un aviso en el pie si se vacía el destino.
- **Menú lateral agrupado y con iconos**: *Trabajo*, *Datos*, *Mi cuenta* y *Administración* (plegable, en
  *Acceso y seguridad*, *Contenido compartido* y *Operación*). «Ejecuciones de todos» pasa a llamarse
  **Todas las ejecuciones**. En el móvil, el menú se abre con un botón en la cabecera.
- API (`GET /api/v1/operations`, sin cambios de esquema): `requires` también en `tables_per_document` (`word`),
  `html_items_per_page` (`html`), `sql_dialect` (`sql`) e `indexes`/`foreign_keys`/`comments` (`tables`); el formulario
  las oculta y no las envía sin su interruptor, y el servidor aplica su valor por defecto.
- Dependencia nueva del frontend: `@tabler/icons-react` 3.50.0 (MIT).

## [1.19.0] - 2026-11-16

### Changed

- util_bbdd 5.9.0.

### Added

- **Filtro de tablas en el plan de migración DDL y en la vista previa del volcado** (util_bbdd 5.9.0, G56 y G57): el
  grupo «Filtro de tablas» de la documentación, con **Incluir**, **Excluir** y **Probar patrones**.
  - Plan de migración: filtra tablas y vistas (las rutinas no). Las FK hacia tablas de fuera van al final del script
    (aviso `FK_OUTSIDE_FILTER`). El detalle del plan muestra los patrones y la frontera.
  - Vista previa del volcado: filtra tablas. La **lista exacta** se mantiene, pasa al mismo grupo y no se combina con
    los patrones. El detalle muestra los patrones usados.
  - Si no casa nada, la ejecución termina con `invalid_params` y un mensaje claro.
- API: `MigrationPlanOut.filter`/`frontier` y `DumpPreviewOut.filter` (opcionales: los planes y vistas previas
  guardados antes se siguen leyendo).

## [1.18.0] - 2026-11-13

### Added

- **Mapa de trazabilidad validado al subirlo** (util_bbdd 5.7.0, G49): se comprueban también los campos, con todos
  los errores en el mensaje (con el nombre del fichero y sin rutas), y un mapa no válido no se guarda. Los mapas
  subidos antes se siguen comprobando al generar (`invalid_trace_map`).

### Changed

- **util_bbdd 5.8.0** (incluye 5.7.0):
  - En los diagramas Mermaid de la documentación Markdown cada columna lleva el **nombre antes que el tipo**
    (`cliente_id INTEGER FK`), como en los de Word y HTML. Las documentaciones anteriores no cambian.
  - SQL Server con `pyodbc` y sin `driver_name` usa el «ODBC Driver NN for SQL Server» más reciente instalado (antes,
    siempre el 17). En la imagen con `WITH_ODBC` es el 18, así que `driver_name` ya no hace falta. Con los dos
    instalados y sin `driver_name`, una conexión pasa del 17 al 18; para seguir con el 17, indícalo en la conexión.

## [1.17.0] - 2026-11-13

### Added

- **DDL con resaltado SQL** en el visor Markdown de la documentación y en el explorador (palabras clave, tipos,
  cadenas, números y comentarios en color; `highlight.js`, ya incluido). En el visor, cada bloque de código tiene
  un botón **Copiar** que copia su texto sin colores (dentro del iframe aislado; ADR-007, enmienda 1.17.0).
- **Vista previa de los scripts SQL** de las ejecuciones (comparación, migración, volcado, carga…) con el mismo
  resaltado y un botón **Copiar SQL**. Por encima de 200 000 caracteres se muestran sin resaltar, para no ralentizar
  la página.

### Changed

- **backend**: `exclude-newer` pasa a `2026-11-11` y se retiran todas las excepciones (`asyncpg`,
  `opentelemetry-api`, `zensical`, `zensical-ui`); el lock no cambia ninguna versión. El corte no cumple las 2
  semanas hasta el 2026-11-25 (decisión explícita): hasta entonces, nada de `uv lock --upgrade` sin revisión.
- **backend**: la cabecera `Content-Security-Policy` de la SPA autoriza el nuevo hash del puente del visor Markdown
  (`MARKDOWN_BRIDGE_SHA256`); sigue sin `'unsafe-inline'` en scripts.

### Fixed

- **E2E**: `security.spec` admite el hash del puente en `script-src` (sigue rechazando `'unsafe-inline'` y
  `'unsafe-eval'`) y `storage.spec` pulsa el «Guardar» de la tarjeta «Cuota y retención».

## [1.16.0] - 2026-11-13

### Changed

- **util_bbdd 5.6.0** (G55): la documentación Markdown trae `zensical.toml` en lugar de `mkdocs.yml`, con el mismo
  sitio, el Mermaid del servidor y sin fuentes externas. La tarjeta Markdown y el aviso del `README.md` nombran solo
  Zensical. Las ejecuciones anteriores conservan su `mkdocs.yml`.
- **docs**: el grupo `docs` pide `zensical>=0.1.1,<0.2`, con una excepción fechada de `exclude-newer` para
  `zensical` y `zensical-ui`.

## [1.15.0] - 2026-11-12

### Added

- **Filtro de tablas** en la documentación (util_bbdd 5.5.0, G52): grupo «Filtro de tablas» con **Incluir** y
  **Excluir** (patrones *glob* separados por comas, sin distinguir mayúsculas) y **Listar la frontera**; vale para
  todos los formatos. **Probar patrones** los aplica a las tablas y vistas del schema (catálogo del explorador) y
  dice cuáles se documentan antes de lanzar, con la misma semántica que util_bbdd (comprobada con 260 casos de
  `fnmatch`); **Cómo escribir los patrones** despliega la ayuda con ejemplos. La frontera sale en el mensaje final de
  la ejecución. API: `table_include`, `table_exclude` y `table_frontier` en los parámetros de `documentation`.
- **README de la documentación Markdown** (util_bbdd 5.5.0, G53): la tarjeta Markdown avisa de cómo verla fuera de
  la web y enlaza el `README.md`, que va en el ZIP.

### Changed

- **util_bbdd 5.5.0** (wheel de su release): «Referenciada por» en las fichas Markdown (G54) y resumen de los
  diagramas «Niveles por sentido».
- **Documentación a todo el ancho**: la página de una documentación ya no se limita a 1100 px; el visor Markdown da
  al árbol una columna estrecha y el resto a la página, y el visor y el sitio HTML ocupan casi todo el alto de la
  ventana.
- **Niveles de relación**: los campos «Profundidad» pasan a «Niveles de relación (por sentido)» y «Tope de niveles
  en Markdown», con una descripción de qué es un nivel (con 1 nivel y las dos direcciones, el diagrama de `B` en
  `A → B → C` muestra las tres tablas).

### Fixed

- **Enlaces del visor Markdown**: no hacían nada fuera de `vite dev`. El iframe `srcdoc` hereda la CSP de la SPA
  (`script-src 'self'`), que bloqueaba el script del puente con nonce. Ahora el puente es constante y se autoriza
  por su hash en la CSP del iframe y en la de la SPA (ADR-007 enmendado); un test vigila que los dos hashes
  coincidan. Comprobado en Chromium con la CSP real.

## [1.14.0] - 2026-11-07

### Added

- **Eliminar ejecuciones** (administradores): *Administración → Ejecuciones de todos* lista las de todos los
  proyectos (solo metadatos) y permite eliminar una (escribiendo `ELIMINAR`) o todas las terminadas de un proyecto
  (escribiendo su nombre, comprobado también en el servidor; omite las activas y los volcados con constraints sin
  restaurar y dice cuántas). Borra fila, artefactos y carpeta; queda en la auditoría (`run.delete`,
  `project.runs_delete`). API: `GET /admin/runs`, `DELETE /admin/runs/{id}`, `GET /admin/projects/{id}/runs/summary`
  y `POST /admin/projects/{id}/runs/delete`; `RunDetailOut.relaunched_from_exists`.
- **Listas con orden, 25 por página y búsqueda**: todas las listas de recursos. API: `sort` y `order` en usuarios,
  sesiones, auditoría, conexiones, proyectos, uso de almacenamiento y ejecuciones (columnas permitidas por endpoint);
  `q` nuevo en sesiones y auditoría.
- **Copiar DDL** en el explorador.

### Changed

- Búsquedas con `%`, `_` y `\` tratados como texto (antes, comodines de `LIKE`).
- «Mis ejecuciones» gana búsqueda; las tablas de ejecuciones, la columna *Tamaño*.

### Fixed

- **Explorador**: el DDL largo salía cortado a 480 px sin barra de desplazamiento. Ahora el árbol y la ficha ocupan
  el alto de la ventana y cada pestaña se desplaza dentro.

## [1.13.0] - 2026-11-06

### Changed

- **util_bbdd 5.4.0** (sin dependencias nuevas; ola 11 del plan de huecos).
- **Mermaid fuera de cada ejecución** (G50): una documentación Markdown ya no guarda su `mermaid.min.js` (unos 5,5 MB
  menos en la cuota por ejecución); el `mkdocs.yml` lo referencia y el ZIP completo y el Markdown lo añaden al
  descargar, así que la carpeta se sigue publicando sin Internet. Las ejecuciones anteriores conservan su copia. Si
  falta en el servidor, el ZIP sale sin él con la cabecera `X-UBW-Warning`. `run.json` anota `markdown_mermaid`.
- **Visor Markdown con nombres reales** (G51): el árbol sale del índice de páginas de `manifest.json` (util_bbdd
  5.4.0) con el nombre de cada objeto tal como está en la base de datos y secciones propias para trazabilidad y
  cambios; la búsqueda encuentra por nombre y por ruta. Las documentaciones anteriores siguen con el árbol deducido
  de las carpetas.

### Added

- API: `GET /runs/{id}/markdown-pages` (`MarkdownPagesOut`: `source` `manifest` o `paths` y las páginas con su
  `artifact_id`); cabecera `X-UBW-Warning` en `GET /runs/{id}/archive`.

## [1.12.0] - 2026-11-06

### Added

- **Una tarjeta por formato** en el detalle de una documentación (Word, Excel, HTML y Markdown): descripción, ficheros
  y tamaño, marca *Con plantilla*, sus avisos y **ZIP solo de ese formato**. Un formato pedido que no llegó a
  generarse se muestra «sin ficheros».
- **Visor de la documentación Markdown**: árbol por sección con paginación por letra, buscador de páginas, enlaces
  entre páginas y a columnas, historial propio (anterior/siguiente), página compartible en la URL (`?md=`) y enlaces
  externos con confirmación. Iframe con origen opaco, CSP con nonce y HTML limpiado con DOMPurify (enmienda de
  ADR-007).

### Changed

- API: `GET /runs/{id}/archive?format=word|excel|html|markdown` (opcional; 404 si la ejecución no tiene ese formato,
  422 si no es válido); `RunDetailOut.warnings_by_format` y `RunDetailOut.templates_applied`. `run.json` guarda
  `warnings_by_format` en las documentaciones.
- En una carpeta Markdown solo las páginas `.md` tienen vista previa: `mermaid.min.js`, `catalog.json`,
  `llms-full.txt`, `mkdocs.yml`… se descargan (también en ejecuciones anteriores, sin migración).
- *Artefactos* ya no lista la carpeta de la documentación Markdown (la cuenta y remite a su tarjeta).
- Frontend: `dompurify` pasa a dependencia directa, en la versión que ya instalaba Mermaid (3.4.17).

### Fixed

- La vista previa de un artefacto demasiado grande o sin vista previa muestra el mensaje de la API («descárgalo»)
  en lugar de «Se ha producido un error».

## [1.11.0] - 2026-11-06

### Added

- **Documentación Markdown** (util_bbdd 5.3.0): casilla *Markdown* en la documentación (desmarcada por defecto). Una
  carpeta en `outputs/markdown/documentacion/` con una página por tabla, vista y rutina, diagramas ER de Mermaid
  (**sin Graphviz**: una documentación solo Markdown no necesita `dot`), `catalog.json`, `llms.txt`,
  `llms-full.txt`, `mkdocs.yml` y `manifest.json`; en *Artefactos* y en el ZIP. Mermaid es el de `UBW_MERMAID_JS`
  (sin Internet, ADR-007); si falta, aviso. Opciones: título del sitio y profundidad máxima de los diagramas (1–3).
- **Mapas de trazabilidad**: tipo de plantilla `trace` (`.toml`/`.json`, ≤ 1 MB, con ejemplo descargable) que se
  elige al lanzar un Markdown. Si no es válido, la ejecución falla con `invalid_trace_map` y todos sus errores
  (enmienda de ADR-011; G49).
- **Comparar con la documentación anterior**: una documentación Markdown de la misma conexión y schema añade
  `docs/changes.md` y `docs/changes.json`, que se abren en el visor de diferencias del detalle.

### Changed

- **util_bbdd 5.3.0** (sin dependencias nuevas).
- API: `DocumentationParams` con `markdown`, `markdown_site_name`, `markdown_diagram_depth`, `trace_map` y
  `markdown_previous_run`; `OperationParamOut` con el tipo `run` y los campos `run_operation` y `requires`;
  `TemplateKind` con `trace`; `RunDetailOut.has_diff`; `GET /runs/{id}/diff` también para documentaciones con
  cambios. Códigos de error nuevos de la ejecución: `invalid_trace_map` e `invalid_previous`.

## [1.10.1] - 2026-10-31

### Security

- **Subidas rechazadas antes de recibirlas**: un `POST` de subida (carga y plantillas de documento) sin sesión (401),
  sin token CSRF (403), sin `Content-Length` (411, nuevo en el contrato) o que declara más del máximo (413) se
  rechaza solo con las cabeceras; antes la app escribía el fichero entero en disco y después respondía el error.
  Los ejemplos de nginx y Caddy de `deployment.md` solo admiten ficheros grandes en las rutas de subida (1 MB en el
  resto: el JSON se lee en memoria antes de autenticar).

### Changed

- **Administración → Almacenamiento en dos apartados**: *Cuota y retención* (antes «Ajustes», con **Aplicar ahora**,
  que pide al worker la retención y la purga) y *Carga de ficheros*, cada uno con su propio Guardar. Los límites de
  la carga ya no pasan por la vista previa de la purga ni bloquean «Aplicar ahora» mientras se editan.

### Fixed

- **Carga en MariaDB/MySQL con tablas grandes**: si el recuento de la tabla tras una carga ya confirmada superaba el
  `read_timeout` (30 s por defecto), la ejecución acababa en «util_bbdd falló (InterfaceError)»; ahora termina con la
  carga **sin verificar** y un aviso. API: `target_rows_after` del resultado de la carga admite `null`.

## [1.10.0] - 2026-10-30

### Added

- **Carga: ids propios**: en un insert, «Ajustar el contador de la clave primaria tras cargar» (activado; como en el
  volcado) lleva la secuencia, IDENTITY o AUTO_INCREMENT al máximo de la tabla, y el resultado muestra el ajuste por
  columna; con PostgreSQL, «Conservar los valores de columnas identity» inserta los ids del fichero en columnas
  `GENERATED ALWAYS AS IDENTITY` (sin activarlo, la vista previa lo da como error de validación, no como fallo de
  util_bbdd). **«Que la BD asigne los ids»** (`exclude_autoincrement_pk` de util_bbdd) no envía la PK autoincremental
  aunque venga en el fichero; el mapeo marca esa columna y avisa si se va a cargar, y la vista previa lo confirma
  (ADR-010 enmendado). API: `override_identity`, `sync_pk_sequences` y `exclude_autoincrement_pk` en la vista previa,
  `identity_always` y `autoincrement_pk` en su resultado y `pk_sync` en el de la carga (opcionales).
- **Límites de la carga administrables**: tamaño máximo de un fichero, tamaño descomprimido de un Excel y filas
  máximas, en *Administración → Almacenamiento → Carga de ficheros* y sin reiniciar (ADR-012 enmendado). La pantalla
  *Carga* muestra el máximo vigente y avisa antes de enviar un fichero que no cabe. API: tres campos más en
  `/admin/storage` y `upload_max_mb` en `/auth/me/storage`.
- **Ficheros grandes en la carga** (CSV de hasta 1 GB): el CSV se lee, se previsualiza y se carga por bloques
  (`bulk_*_from_chunks` de util_bbdd, una sola transacción) sin tenerlo entero en memoria. La vista previa genera el
  SQL de las primeras 1 000 filas (`sql_sample_rows`) y avisa si se pide el plan paralelo, que lo lee entero, con un
  fichero de más de 200 MB (`memory_warning`). La subida muestra su progreso y se puede cancelar, y se recibe en el
  volumen workspace (`TMPDIR`), no en el `/tmp` en memoria. Guía de despliegue: proxy, disco, memoria y tiempo (ADR-010
  enmendado).

### Fixed

- **Resultado de la carga**: decía «400 filas confirmadas, 400 filas apartadas» cuando no se había insertado ninguna
  (util_bbdd cuenta como confirmadas también las apartadas, G37). Ahora muestra las filas insertadas, actualizadas o
  borradas de verdad y avisa «No se cargó ninguna fila» cuando todas se apartan (p. ej. PK duplicada en un insert).
- **Insert sin la clave primaria**: con la columna de una PK autoincremental en «no cargar», la vista previa pasaba
  pero la carga fallaba con «None of [Index(['ID'])] are in the [columns]»; ahora la BD asigna los ids.
- **Carga desde Excel con hojas vacías**: al elegir una hoja sin datos (o que no se podía leer) desaparecía el selector
  de hoja y no se podía elegir otra; si la vacía era la primera, ni siquiera se veían las demás. Ahora el selector
  depende de que el fichero sea un Excel, la descripción de una hoja vacía trae la lista de hojas y se avisa «La hoja
  no tiene datos: elige otra» (la vista previa y la carga la siguen rechazando).

## [1.9.0] - 2026-10-30

util_bbdd 5.2.0 (ola 10 del plan de huecos: G45-G48 resueltos, ninguno abierto), Oracle en modo thick y schema y tabla
de la carga desde el catálogo. La API HTTP no cambia y no hay migraciones. Variables nuevas, opcionales:
`WITH_ORACLE_THICK` (al construir) y `UBW_ORACLE_CLIENT_DIR`; sin ellas todo sigue igual.

### Added

- **Oracle en modo thick**: variante de imagen `WITH_ORACLE_THICK=true` (`libaio1`) y `UBW_ORACLE_CLIENT_DIR`, que el
  *entrypoint* pone en `LD_LIBRARY_PATH` (el Instant Client 19 no encuentra `libnnz19.so` solo con `lib_dir`). Guía
  paso a paso para descomprimir el Instant Client en `UBW_FILES_DIR` y usarlo con `oracle_client_path` (relativa) y
  `oracle_thick_mode` (`deployment.md`, `conexiones.md`, `troubleshooting.md`). Verificado con el 19.32 y
  `oracledb` 26.0.1.
- **Carga: schema y tabla destino desde el catálogo**: al elegir la conexión destino se ofrecen sus schemas y las
  tablas del schema (también se pueden escribir, y a mano si el catálogo no se puede leer); ayuda en pantalla sobre
  cómo se detectan el separador y la codificación del CSV.

### Changed

- **util_bbdd 5.2.0** (ADR-006; W-10.0): Mermaid 12.2.0 por defecto en su informe HTML (G45), etiquetas e ids de
  Mermaid sin saltos de línea (G46), ciclos de FK en orden estable (G47) y fechas en texto en el SQL del modo seco de
  la carga (G48). Los rodeos de G46 y G47 se mantienen como defensa (D10-2).
- **Documentación**: con destino MariaDB/MySQL, el volcado necesita subir `read_timeout` y `write_timeout` (util_bbdd
  usa 30 y 60 s por defecto; un «Lost connection to server during query» lo delata) (`volcado.md`,
  `troubleshooting.md`).

### Fixed

- **Volcado con ciclos de FK de 3 o más tablas**: fallaba siempre con `preview_changed` («Las tablas o columnas
  cambiaron…») porque util_bbdd da esas tablas en un orden distinto en cada proceso (GAPS G47); la huella ordena los
  ciclos. Las vistas previas anteriores hay que repetirlas.
- **Plan de migración DDL**: «Motor destino» empieza en «Elige…» (antes mostraba MariaDB sin elegirlo: el formulario
  lo daba por vacío y elegir MariaDB no mostraba sus opciones); «NUMBER sin precisión» y «Ancho de INT» solo aparecen
  con origen Oracle, el único en que util_bbdd los usa.
- **Carga de un CSV con fechas**: la vista previa fallaba con «util_bbdd falló (CompileError)» en cuanto la tabla
  tenía columnas `DATE`, `DATETIME` o `TIME` (las fechas del CSV llegan como texto); util_bbdd 5.2.0 las escribe tal
  cual en el SQL (GAPS G48).

## [1.8.0] - 2026-10-30

Diagramas Mermaid 12 en los informes de comparación. La API HTTP no cambia y no hay migraciones; la imagen trae
`UBW_MERMAID_JS` (no hay que tocar `.env`).

### Added

- **Diagramas Mermaid en los informes de comparación**: el informe HTML lleva incrustado Mermaid 12.2.0 (del
  `package-lock.json` del frontend, `UBW_MERMAID_JS` en la imagen) y dibuja el diagrama de diferencias sin salir a
  Internet, también descargado; unos 5,5 MB más por informe. La vista previa de `comparacion.md` dibuja el diagrama
  en la SPA y lo muestra como SVG en su iframe sin scripts (ADR-007 enmendado). Petición a util_bbdd para subir su
  Mermaid por defecto: GAPS G45.

### Security

- **Diagramas del Markdown sin directivas**: antes de dibujar se quitan `%%{init: …}%%` y el frontmatter, que un
  nombre de tabla con saltos de línea podría colar (util_bbdd no los escapa, GAPS G46).
- **zod 4.6.7** (frontend): corrige GHSA-mrhx-c7xc-m3w5 (memoria agotada al validar colecciones enormes con
  restricciones); `npm audit` sin avisos.

### Fixed

- **Readiness de una conexión**: el nivel de cada hallazgo (`WARNING`, `ERROR`…) ya no sale recortado en la tabla.

## [1.7.1] - 2026-10-29

util_bbdd 5.1.0 y ola 9 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md) (G44). La API HTTP no cambia y no hay
migraciones.

### Changed

- **util_bbdd 5.1.0** (W-9.0): wheel de la release v5.1.0 (hash en `backend/uv.lock`).
- **`NUMBER` de Oracle desde util_bbdd** (W-9.1, GAPS G44): util_bbdd 5.1.0 da en la consola SQL los `NUMBER` sin
  pasar por `float` (`Decimal` con decimales, entero si lo es), así que la web retira su rodeo de la 1.7.0
  (`fetch_decimals` en el subproceso). En pantalla, `FLOAT` de Oracle vuelve a salir como número, como hasta la 1.6.0
  (en la 1.7.0 salía como texto).

## [1.7.0] - 2026-10-29

util_bbdd 5.0.0 (MAJOR, valores por defecto seguros) y ola 8 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md). La
API HTTP no cambia; al actualizar se aplica sola la migración `0011`.

### Changed

- **util_bbdd 5.0.0** (W-8.0): wheel de la release v5.0.0 (hash en `backend/uv.lock`). Sus nuevos valores por defecto
  (`truncate_target=False`, `bulk_*_from_df` ejecuta sin argumentos, sin ventana de agrupación en la documentación;
  GAPS G2, G30 y G35) no cambian nada en la web, que ya los pasaba explícitos y lo sigue haciendo (W-8.4).
- **Consola SQL con `execute_custom_result` de util_bbdd** (W-8.2, GAPS G42): cabeceras también sin filas y con
  columnas repetidas, transacción de solo lectura de util_bbdd y `statement_timeout` de PostgreSQL en el servidor. En
  pantalla: en Oracle las cabeceras salen en mayúsculas (los nombres reales del motor); un timeout de PostgreSQL llega
  como «tiempo agotado» y no como error del motor; un `:nombre` dentro del SQL ya no se toma como parámetro (antes una
  consulta con, p. ej., `'{"a":1}'` fallaba); SQL Server ejecuta dentro de una transacción que se deshace.
- **Versión del servidor desde util_bbdd** (W-8.3, GAPS G43): la prueba de conexión usa `get_server_version_info()`
  (completa en Oracle, sin sufijos de distribución) y ya no abre una conexión de SQLAlchemy; misma versión que antes en
  los 5 motores del bench.

### Fixed

- **Conexiones MariaDB con `encoding_errors`** (W-8.1): util_bbdd 5.0.0 retira ese parámetro, que nunca tuvo efecto.
  La migración `0011` lo quita de las conexiones guardadas: un cliente de la API que reenvíe los `params` ya no recibe
  422 y la ficha no muestra un parámetro inexistente.
- **Precisión de `NUMBER` en Oracle en la consola** (W-8.2, hueco nuevo G44): con la conexión del driver, oracledb
  devolvía `NUMBER` como `float` (`12345678901234567.891` → `1.2345678901234568e+16`). La consola pide `Decimal` en su
  subproceso y los enteros siguen siendo enteros.

### Security

- **SQL libre** (W-8.2): la transacción de solo lectura la abre util_bbdd con las mismas sentencias por motor que la
  web; el guardián `sqlglot`, la validación de parámetros y el timeout del subproceso se mantienen.

## [1.6.0] - 2026-10-29

util_bbdd 4.6.0 y ola 6 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md) (catálogo, conexiones y explorador), y
la guía para publicar versiones.

### Added

- **Operaciones que admite cada motor** (W-T1, GAPS G5): la ficha del motor muestra la matriz completa de util_bbdd
  (documentación, grafo, comparación, migración, volcado y si gestiona las constraints, carga, readiness y async).
  `CapabilitiesOut` gana `documentation`, `graphs`, `compare`, `dump`, `dump_constraints` y `bulk`. La tabla de
  motores no cambia.
- **Publicar una versión** (`docs/guides/publicar_version.md`, en «Operación»): de `develop` terminado al servidor,
  en Git Bash. Orden cuando cambian util_bbdd y la web, subir util_bbdd (uv de la imagen, el 401 de las releases y
  la comprobación del hash), comprobaciones, commit de versión con todos los sitios donde vive la versión, `main` por
  fast-forward y tag, despliegue con `UBW_TAG`, vuelta atrás, y ramas y Dependabot. «Puesta en marcha» y «Despliegue»
  remiten a ella; `sync.instructions.md` añade los ficheros derivados de la versión.

### Changed

- **util_bbdd 4.6.0** (W-6.0): wheel de la release v4.6.0 (hash en `backend/uv.lock`).
- **Ficha de motor desde util_bbdd** (W-T1, GAPS G8, G10 y G14): drivers y su estado (`get_driver_status`) y paquete,
  instalación y requisitos (`default_driver`) salen de util_bbdd; ningún valor de la ficha cambia en los 7 motores.
- **Clase de los parámetros de conexión desde util_bbdd** (W-T2, GAPS G12 y G15): `kind` sale de
  `connection_params.kinds`; coincide con la clasificación anterior, salvo que el puerto tiene ahora su clase (`port`,
  «puerto» en la ficha). Un parámetro sin clase se trata como bloqueado. Los parámetros de conexión los construye
  util_bbdd sin mezclarlos con los del usuario (misma salida en los 7 motores).
- **Prueba de conexión y schemas con la API del manager** (W-T3, GAPS G13 y G17): la prueba hace `ping()` y el
  explorador lista los schemas con `get_schema_names()` (mismos resultados en los 6 motores del bench; también sin
  SQLAlchemy). La versión del servidor sigue saliendo de SQLAlchemy, más precisa en Oracle (hueco nuevo G43).
- **Dependabot**: mensual en los cuatro ecosistemas, con un PR agrupado por ecosistema (antes `uv` y `npm` eran
  semanales y sin agrupar).
- **`docs/guides/deployment.md` › Actualizar**: `git checkout` de un tag en lugar de `git pull`, como en «Puesta en
  marcha».

### Fixed

- **`.env.example`**: `UBW_TAG` al día (seguía en 1.0.0); la guía lo incluye en cada commit de versión.

### Security

- **SQL libre** (W-T4, GAPS G18 a G20): util_bbdd 4.6.0 valida todos los parámetros de las queries nombradas y añade
  `read_only`/`max_rows` a `execute_custom_*`. La consola mantiene su ejecución propia (transacción de solo lectura por
  motor, `fetchmany`, guardián `sqlglot` y validación de parámetros) porque `execute_custom_*` no devuelve los nombres de
  las columnas (hueco nuevo G42); un test de contrato avisa cuando los dé.

## [1.5.0] - 2026-10-27

util_bbdd 4.5.0 y ola 5 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md) (carga bulk).

### Added

- **Progreso por lote y cancelación de la carga** (W-B3, GAPS G1; util_bbdd 4.5.0): el detalle muestra las filas
  enviadas («Filas: 5000 de 20000 (clientes)»). Una carga en curso ya se puede cancelar, tras confirmarlo: para entre
  lotes. Sin plan paralelo va en una sola transacción y **se deshace entera**; con plan paralelo, las particiones
  terminadas quedan confirmadas. El resultado lo dice (campo `cancelled`) y el run termina como cancelado. El worker
  nunca la corta a mitad de un lote; solo el tiempo máximo de las ejecuciones detiene el proceso. Con esto ninguna
  escritura en una BD destino queda sin cancelar en curso.

### Changed

- **util_bbdd 4.5.0** (W-5.0): wheel de la release v4.5.0 (hash en `backend/uv.lock`).
- **Filas confirmadas de util_bbdd** (W-B1, GAPS G37): el resultado de la carga muestra como cifra principal las filas
  que util_bbdd envió y confirmó (campo `committed`; incluyen las apartadas y, al actualizar o borrar, las claves que no
  existían). El recuento de la tabla antes y después se mantiene como comprobación (campo `verified`) y el resultado
  avisa si no cuadra.
- **Modo seco explícito** (W-B1, GAPS G35): la vista previa y la carga pasan `dry_run` a util_bbdd.
- **Atomicidad desde util_bbdd** (W-B2, GAPS G36): la vista previa guarda si la carga irá en una sola transacción
  (`parallel.atomic`) y solo entonces no pide aceptar la no atomicidad. Sin esa aceptación, la carga pide a util_bbdd un
  solo hilo aunque su plan cambie entre la vista previa y la carga (antes podía acabar en paralelo sin aceptarlo).

## [1.4.0] - 2026-10-27

util_bbdd 4.4.0 y ola 4 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md) (volcado de datos).

### Added

- **Avance por tabla y cancelación del volcado** (W-V2, GAPS G1 y G6; util_bbdd 4.4.0): el detalle muestra las
  tablas terminadas y las filas escritas de la tabla en curso («Cargando pedidos: 5000 de 20000 filas (3 de 12
  tablas)»). Un volcado en curso ya se puede cancelar, tras confirmarlo: para entre lotes, deshace la tabla en curso,
  reactiva las constraints y termina como cancelado; las tablas terminadas quedan cargadas y el resultado las lista
  (campos `cancelled` y `completed_tables`). El worker nunca lo corta a mitad de un lote; solo el tiempo máximo de las
  ejecuciones detiene el proceso. `volcado.jsonl` recibe el evento de cada tabla al terminarla.
- **Restaurar constraints tras un volcado interrumpido** (W-V3, GAPS G31): si el proceso de un volcado muere con las
  constraints desactivadas (SQL Server, PostgreSQL, Oracle), su resultado muestra **Constraints sin restaurar** y el
  propietario con «Puede escribir datos» las reactiva con **Restaurar constraints…** (operación `dump_restore`, mismos
  controles que el volcado y auditada). El worker la lanza solo cuando el proceso del volcado murió. Mientras queden
  pendientes no se vuelca otra vez en ese destino (409) ni se purga ese volcado (a mano, por retención ni por cuota).
  Endpoint nuevo `GET /api/v1/runs/{run_id}/dump-constraints`.

### Changed

- **util_bbdd 4.4.0** (W-4.0): wheel de la release v4.4.0 (hash en `backend/uv.lock`).
- **Vista previa del volcado con `DumpOrchestrator.plan()`** (W-V1, GAPS G29): orden de carga, ciclos y columnas salen
  de util_bbdd con la misma configuración que el volcado, en lugar de una réplica propia del orden. Las columnas
  obligatorias del destino ya no incluyen las de identidad ni las calculadas.
- La carga bulk sigue sin cancelarse en curso; el aviso de la UI ya solo habla de ella.

### Removed

- **Avisos `isolate_oracle` y `sqlite_dates` de la vista previa** (W-V4, GAPS G32 y G33): con util_bbdd 4.4.0
  «apartar» separa también la PK duplicada con destino Oracle (también en la carga bulk) y SQLite → SQLite carga las
  fechas guardadas como texto ISO. `DumpPreviewOut` pierde `warnings` y `date_columns`.

### Security

- **Mensajes del volcado** (W-V5, GAPS G34): util_bbdd entrega ya saneados los errores de tablas y constraints; la web
  mantiene su defensa (primera línea, sin SQL ni URL, valores enmascarados), necesaria para los errores de los
  contadores PK, y enmascara también el valor de `invalid input syntax …: "…"` de PostgreSQL.

## [1.3.0] - 2026-10-26

util_bbdd 4.3.0 y ola 3 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md) (migración DDL).

### Added

- **Progreso por sentencia y cancelación entre sentencias al aplicar una migración** (W-M4, GAPS G1; util_bbdd
  4.3.0): el detalle muestra «Sentencias: 3 de 12 (CREATE TABLE …)» con su porcentaje. Una aplicación en curso ya se
  puede cancelar, tras confirmarlo: para antes de la siguiente sentencia, las aplicadas quedan en el destino y el
  informe dice cuántas (campo `cancelled` del informe). El worker nunca corta una sentencia a medias; solo el tiempo
  máximo de las ejecuciones detiene el proceso.

### Changed

- **util_bbdd 4.3.0** (W-3.0): wheel de la release v4.3.0 (hash en `backend/uv.lock`). Sin cambios de código: la
  web no usaba el valor de retorno de `MigrationPlan.execute()` (ahora `ExecutionResult`) y la sentencia que falla
  sigue llegando como causa de la excepción (`MigrationStatementError`, subclase de la de antes).
- **Motores de migración desde util_bbdd** (W-M1, GAPS G4): el catálogo y la validación de `migrate_plan` leen
  `MigrationPlanner.supported_sources()`/`supported_targets()` en lugar de una copia de sus constantes privadas. La
  ficha de motores muestra lo mismo que antes.

- **Aplicar el plan revisado sin replanificar** (W-M3, GAPS G26 y G27): `migrate_plan` guarda también
  `outputs/plan/migration_plan.json` (`MigrationPlan.to_dict()`) y `migrate_apply` lo reconstruye y comprueba su hash
  contra el `plan.json` revisado, sin volver a leer el origen (ya no hace falta que la conexión origen siga en el
  proyecto). Los planes anteriores a la 1.3.0 se replanifican como antes. El destino se comprueba con
  `check_target()`: **las vistas que ya existen también son conflicto** (antes MySQL/MariaDB las sustituían). El modo
  seco y la doble confirmación no cambian.

### Fixed

- **FK con el tipo de la columna referenciada** (W-M2, GAPS G28): con util_bbdd 4.3.0, Oracle `INT` en PK y FK ya no
  deja FK entre tipos distintos (aviso `FK_TYPE_ALIGNED`), y Oracle → MariaDB/MySQL se puede aplicar. La comprobación
  propia (`fk_mismatches`, bloqueo con MariaDB/MySQL) se mantiene para los planes anteriores; su texto pide volver a
  planificar.

## [1.2.0] - 2026-10-26

util_bbdd 4.2.0 y ola 2 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md) (comparación de esquemas).

### Added

- **Progreso real y cancelación cooperativa de la comparación** (W-C4, GAPS G1; util_bbdd 4.2.0): el detalle muestra
  el avance («Leyendo el catálogo: 1 de 2 (destino)», «Tablas: 7 de 30 (pedidos)») con su porcentaje, y cancelar para
  la comparación al terminar la tabla en curso (el worker solo termina el proceso si no para en 60 s). Los informes,
  que se generan al final, no se interrumpen.

### Changed

- **util_bbdd 4.2.0** (W-2.0): wheel de la release v4.2.0 (hash en `backend/uv.lock`). Su informe HTML de comparación
  carga Mermaid con versión fija y SRI; el sustituto local de la web reconoce también esa etiqueta.
- **Etiquetas de la comparación desde util_bbdd** (W-C1, GAPS G23): la web pasa `alias (motor) [schema]` como
  `source_label`/`target_label` en lugar de reescribir el `SchemaDiff` después (`relabel`, retirado). El visor y los
  informes muestran lo mismo que antes.
- **Diff guardado con el formato de util_bbdd** (W-C2, GAPS G24): `outputs/diff/schema_diff.json` es
  `SchemaDiff.to_dict()` (`format="util_bbdd.schema_diff"`, `format_version=1`) y se relee con `from_dict()`. Los runs
  anteriores, con el formato 1 propio, se siguen leyendo, y la evolución funciona entre runs de las dos épocas. Un diff
  ilegible responde como «diff no disponible» en lugar de un error 500.

### Security

- **Informe HTML de comparación sin scripts externos** (W-C3, GAPS G25): se genera con `mermaid_src=None` (util_bbdd
  4.2.0) en lugar de reescribir la etiqueta de Mermaid del CDN por un sustituto local (`assets/mermaid-stub.js`,
  retirado). Pestañas, filtros y búsqueda funcionan; los diagramas siguen como texto.

## [1.1.0] - 2026-10-26

util_bbdd 4.1.0 y ola 1 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md) (documentación y grafos), más lo
pendiente desde la 1.0.0 (puesta en marcha, plantillas de documento, almacenamiento administrable).

### Added

- **Progreso real y cancelación cooperativa de la documentación y del grafo de relaciones** (W-D5 y W-G1, GAPS G1;
  util_bbdd 4.1.0): el detalle muestra el avance por formato y tabla («Word: 3 de 12 (clientes)», «Grafos: 5 de 40»)
  con su porcentaje, y cancelar para la generación al terminar la tabla en curso (el worker solo termina el proceso
  si no para en 60 s; ADR-002 enmendado).

- **«Relaciones en ángulo recto»** en la documentación y en el grafo de relaciones (W-D3, GAPS G39; util_bbdd 4.1.0):
  desmarcada, los diagramas usan curvas, para los grafos en los que el enrutado ortogonal de Graphviz falla. Desde
  4.1.0 un diagrama que hace fallar a `dot` deja un aviso en su lugar y la documentación sigue.

- **Puesta en marcha** local y en producción (`docs/guides/puesta_en_marcha.md`), **guía de usuario**, índice
  `docs/README.md` y `.env.example`; actualizar un despliegue local sin perder los datos.
- **Sitio de documentación con Zensical**: `zensical.toml` (navegación por perfiles, anclas con tildes como en GitHub),
  grupo de dependencias `docs` en `backend/pyproject.toml` y job `docs` del CI (`zensical build --strict`).
- **Columnas en los diagramas de la documentación**: `graph_columns` (por defecto, primero las de relación y luego el
  resto; antes solo las de relación, y una tabla sin FK salía «Sin columnas visibles»), `graph_max_columns` y
  `graph_data_types`. Con util_bbdd 4.1.0 las tablas sin relaciones también tienen diagrama en el sitio HTML (G38).
- **Grafo de relaciones**: opción de columnas «Primero las de relación, luego el resto» (`column_mode=relations_first`;
  el valor por defecto sigue siendo «Solo columnas de relación»).
- **Plantillas Word y Excel de la documentación** (ADR-011): catálogo global (*Administración → Plantillas*) y
  pestaña *Plantillas* en cada proyecto (editores), con plantillas base descargables. Al lanzar la documentación,
  «Plantilla Word» y «Plantilla Excel»; sin plantilla, el formato de siempre. Word con `plantilla_word` de util_bbdd
  (portada, encabezado, pie, estilos y estilo de tabla); Excel con `plantilla_excel` y `table_style_excel` de
  util_bbdd 4.1.0 (tema, colores y fuentes, encabezado y pie, página y estilo de tabla predefinido; sin portada,
  GAPS G40). Si una plantilla no se puede aplicar, la
  documentación sale con el formato por defecto y la ejecución termina con un aviso (`warnings` en el detalle y en
  `run.json`, que registra además las plantillas usadas). Nuevas variables `UBW_TEMPLATE_MAX_MB` (10) y
  `UBW_TEMPLATES_PER_SCOPE` (20); migración `0009`. La web exige al subir los estilos que usa la documentación y
  util_bbdd 4.1.0 los valida antes de leer la base de datos (G41).

- **Almacenamiento administrable** (ADR-012): *Administración → Almacenamiento* cambia sin reiniciar la cuota por usuario y la retención de ejecuciones y ficheros (las variables `UBW_*` pasan a ser el valor por defecto), con vista previa de lo que se purgará y «Aplicar ahora»; cuota propia por usuario en su ficha; **purga por cuota** opcional (`UBW_QUOTA_PURGE`, desactivada por defecto): al llegar a la cuota se purgan las ejecuciones más antiguas del usuario hasta el `UBW_QUOTA_PURGE_TARGET_PCT` (80 %), nunca las de la última hora ni las que use una ejecución en curso; **Mi espacio** en el menú de usuario. Migración `0010`.

### Security

- Las plantillas se comprueban por contenido antes de distribuirlas: sin macros, objetos incrustados (OLE, ActiveX),
  vínculos a otros libros, relaciones externas que no sean hipervínculos (p. ej. plantilla adjunta remota), campos
  DDE/INCLUDE/LINK ni DTD; tamaño descomprimido acotado. Comparten el rate limit de subidas de la carga bulk.

### Changed

- **Plantilla Excel aplicada por util_bbdd** (W-D4, GAPS G40; util_bbdd 4.1.0): `plantilla_excel` y
  `table_style_excel` sustituyen al retoque del libro que hacía la web, con el mismo resultado (tema, colores y fuentes
  del tema, encabezado, pie y página, estilo de tabla). Si una plantilla Word o Excel no se puede usar, la
  documentación se genera de nuevo sin esa plantilla y la ejecución termina con aviso, como hasta ahora.

- **Documentación y grafo de relaciones con el schema pedido** (W-D1, GAPS G21 y G22): el schema llega a util_bbdd
  como argumento (`schema=`) en lugar de fijarse en los `conn_params` según el motor. En Oracle se puede documentar o
  dibujar otro owner que el usuario de la conexión (si tiene permiso de lectura); desaparecen el rechazo
  `invalid_params` y el aviso del formulario.

- **util_bbdd 4.1.0** (ola 1 del [plan de huecos](docs/plan/UTIL_BBDD_GAPS_PLAN.md), W-1.0): wheel de la release
  `v4.1.0` con hash en `uv.lock`. SQL Server (pymssql) y SQLite async (aiosqlite) llegan con los extras `sqlserver` y
  `sqlite-async` en lugar de dependencias propias (G3 resuelto). util_bbdd valida la plantilla Word al construir la
  documentación; la web la reconoce y sigue documentando sin plantilla con un aviso, como hasta ahora.

- Markdown de `docs/` compatible con GitHub y con Python-Markdown: anidado a 4 espacios, línea en blanco antes de
  listas y enlaces fuera de `docs/` como URL absoluta (reglas en `docs.instructions.md`).
- La lista de comprobación de SHARED ya no trata `zensical` como término heredado de util_bbdd.

### Fixed

- **Sitio HTML de la documentación**: el panel de detalle (iframe del índice) salía bloqueado en la SPA y en «Abrir en
  pestaña nueva». CSP con `frame-src 'self'` y `frame-ancestors 'self'` solo en el índice raíz (enmienda de ADR-007).
- **Documentación que fallaba por un diagrama**: Graphviz 2.43 aborta con aristas ortogonales en algunos grafos y
  util_bbdd 4.0 perdía la ejecución entera (GAPS G39). La imagen instala un envoltorio de `dot` que repite ese diagrama
  con aristas poligonales, y con util_bbdd 4.1.0 un diagrama que aun así falla deja un aviso en su lugar y el
  documento sigue (ver «Relaciones en ángulo recto»); `graphviz_failed` (antes `unknown`) queda para el caso raro de
  que fallen todos.
- **Pestañas que abre el sitio HTML** (tarjetas de resumen y enlaces de las colecciones): salían bloqueadas
  (`ERR_BLOCKED_BY_RESPONSE`). El sitio responde con `Cross-Origin-Opener-Policy: unsafe-none` (enmienda de
  ADR-007).

## [1.0.0] - 2026-10-23

Fase 10 — Endurecimiento y release 1.0.

### Added

- **Revisión OWASP ASVS 4.0.3 nivel 2** con su remediación: [docs/security/ASVS_L2.md](docs/security/ASVS_L2.md)
  (capítulo por capítulo, evidencias y riesgos aceptados).
- **Cabeceras de seguridad** en toda respuesta (middleware ASGI propio): CSP de la SPA (`script-src 'self'`,
  `frame-ancestors 'none'`), `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP, `Cache-Control: no-store`
  en `/api` y HSTS en producción con HTTPS; las CSP propias del sitio HTML y las vistas previas se respetan.
- **Rate limiting** en memoria (sin dependencias): por sesión, por IP sin sesión, intentos y fallos de login por IP y
  subidas; 429 *problem details* con `Retry-After` (`UBW_RATE_LIMIT_*`).
- **`request_id`**: cabecera `X-Request-ID` (aceptada si es válida o ULID nuevo), en cada log de la petición, en los
  *problem details* y como «Referencia» en los errores de la SPA; línea de acceso JSON propia con ruta plantilla.
- **Métricas Prometheus** en `/metrics` (`prometheus-client`), solo con el secret `ubw_metrics_token` y *bearer*:
  peticiones y latencia por ruta plantilla, 429 por regla, ejecuciones por estado y operación, latido del worker.
- **Copias de seguridad**: `python -m app.cli backup | verify-backup | restore` (instantánea en caliente de
  `config.db`, workspace y ficheros, manifiesto con SHA-256; restauración validada antes de tocar nada).
- **Guía de despliegue** tras proxy TLS (nginx y Caddy, `FORWARDED_ALLOW_IPS`, `/metrics` restringido, copias,
  variantes, prueba de carga y actualización a 1.0).
- **Prueba de carga** `scripts/load_test.py` (httpx + asyncio) con umbrales.
- **E2E**: miembros y roles, cabeceras y cookies, bloqueo de cuenta con auditoría, y vigilancia de violaciones de CSP
  en todos los specs (`e2e/fixtures.ts`).
- **Tests**: 32 nuevos (550; cabeceras, límites, métricas, copias y restauración, cookies, contraseñas comunes) en backend y 3 nuevos (105) en Vitest.

### Changed

- **util_bbdd** se instala desde la release `v4.0.0` de GitHub (mismo wheel, SHA-256 fijado en `uv.lock`); se retira
  `vendor/` (ADR-006 revisado).
- Cookies `__Host-ubw_session` y `__Host-ubw_csrf` con TLS (ASVS 3.4.4): los usuarios vuelven a iniciar sesión una vez.
- Las contraseñas nuevas se comprueban contra 45 578 contraseñas comunes (lista del NCSC, local; ASVS 2.1.7).
- `/api/openapi.json` ya no se publica en producción.
- uvicorn sin access log propio (la API escribe el suyo); `FORWARDED_ALLOW_IPS` configurable en el compose.

### Fixed

- `docs/guides/deployment.md`: el ejemplo de `printf '%s\n'` estaba partido en dos líneas.
- `frontend/src/test/api.ts` mal formateado desde la 0.10.0.

### Security

- opentelemetry-api 1.45.1 (CVE-2026-114603, ReDoS en `tracestate`) y Vite 8.3.4 (avisos del servidor de desarrollo).
- Riesgo aceptado: `mariadb` 1.1.14 (PYSEC-2026-217, sin versión corregida; no aplica con parámetros enlazados y
  `utf8mb4`).

## [0.10.0] - 2026-10-23

Fase 9 — Carga bulk.

### Added

- **Subidas** de CSV y Excel por proyecto (`POST/GET/DELETE /api/v1/projects/{id}/uploads`, `multipart/form-data`,
  migración `0008`): copia en streaming con límite de tamaño (`UBW_UPLOAD_MAX_MB`) y cuota, comprobación del contenido
  real (CSV sin NUL; `.xlsx` sin macros y con tamaño descomprimido acotado), auditoría y purga a los
  `UBW_UPLOAD_RETENTION_DAYS`. `GET …/uploads/{id}/info` devuelve columnas, muestra y hojas o separador detectado.
- **Vista previa** (`bulk_preview`, modo seco): mapeo de columnas (explícito o por nombre), validaciones (columnas
  inexistentes u obligatorias, clave primaria en update/delete), filas afectadas por PK, plan paralelo, muestra y
  **SQL generado** como artefacto (`generar_sql=True`, G35).
- **Carga** (`bulk_apply`, ADR-010): insert, update y delete con `BulkCrud`; permiso «Puede escribir datos» + owner,
  vista previa sin errores de menos de 60 min con el mismo fichero, conexión y estructura, confirmación del alias y,
  en update/delete, de las **filas afectadas** (el worker las vuelve a contar antes de escribir); plan paralelo con
  aceptación expresa de que no es atómico (G36); rechazos en `rechazos.csv`, auditoría `carga.jsonl` y filas antes y
  después (G37).
- **API**: `GET /api/v1/runs/{id}/bulk-preview` y `GET /api/v1/runs/{id}/bulk-result`.
- **Frontend**: pestaña *Carga* del proyecto (subida, asistente con mapeo y vista previa), visor de la vista previa
  con SQL y modal de confirmación, y resultado con particiones.
- **Tests**: 30 nuevos en backend (518; cargas reales SQLite en el CI), 10 de integración escribiendo en los 5
  motores del bench, 12 en Vitest (102) y E2E de subida → insertar → borrar con confirmación.
- **Documentación**: guía [Carga bulk](docs/guides/carga.md), ADR-010, huecos G35–G37, nota de proxy
  (`client_max_body_size`).

### Changed

- El permiso `can_write_data` se muestra como **«Puede escribir datos»** (antes *Puede volcar datos*): cubre volcado y
  carga.
- La cuota de usuario cuenta también los ficheros subidos.
- Migración, volcado y carga comparten la regla de una escritura por destino y la de no cancelar en curso.
- `migrate.spec.ts` se omite en las copias de `--repeat-each` (escribe en un destino compartido del bench).

### Security

- Ficheros guardados con nombre propio (`<ulid>.<ext>`), acceso por proyecto (otro proyecto → 404) y rol editor para
  subir o borrar; un fichero en uso por una carga no se borra.
- Errores de la carga con la primera línea del motor y los valores enmascarados (G34).
- `audit_log` registra en cada carga la vista previa, el fichero, el destino, la tabla, la operación y las filas
  confirmadas.

## [0.9.0] - 2026-10-23

Fase 8 — Volcado de datos.

### Added

- **Vista previa** (`dump_preview`, modo seco, solo lectura): orden de carga por FK y ciclos (el mismo que util_bbdd,
  G29), filas en origen y destino, columnas omitidas u obligatorias sin origen, FK fuera del volcado y avisos (destino
  con filas, tablas sin destino, motor sin gestión de constraints, Oracle con «apartar» G32, SQLite con fechas G33).
- **Volcado** (`dump_apply`, ADR-009): `DumpOrchestrator` con los parámetros de la vista previa; permiso
  **`can_write_data`** (migración `0007`) + owner, vista previa de menos de 60 min y con la misma estructura, destino
  no `read_only`, confirmación con el alias y «VACIAR» si se vacía el destino; sin dos volcados a la vez, sin relanzar
  ni cancelar en curso; rechazos aislados en `rechazos.csv`, informe Excel, `result.json` y auditoría.
- **API**: `GET /api/v1/runs/{id}/dump-preview` y `GET /api/v1/runs/{id}/dump-result`.
- **Frontend**: visor de la vista previa con panel de volcado y doble confirmación, resultado por tabla con constraints
  y rechazos, interruptor *Puede volcar datos*.
- **Tests**: 32 nuevos en backend (488; volcados reales SQLite → SQLite en el CI), 13 de integración escribiendo en
  los bench (69: PostgreSQL → MySQL/MariaDB, MySQL → PostgreSQL, Oracle → SQL Server y MariaDB → Oracle, con
  constraints reactivadas, rechazos y errores enmascarados), 11 en Vitest (90) y E2E de vista previa → vaciar y
  volcar → añadir.
- **Documentación**: guía [Volcado de datos](docs/guides/volcado.md), ADR-009, huecos G29–G34.

### Changed

- **Bundle**: React y el router en `vendor-react`, i18next y TanStack Query en `vendor-app`, y las traducciones de las
  pantallas (`src/i18n/es/features.json`) en un chunk que se carga con la primera ruta lazy; el chunk principal pasa
  de 492 kB a 132 kB (sin aviso de Vite). `src/i18n/es.json` se divide en `es/core.json` y `es/features.json`.
- Las escrituras en curso en la BD destino (migración y volcado) comparten la regla de no cancelación.

### Security

- Los mensajes de error del volcado se guardan sin los parámetros de SQLAlchemy (que traen filas del origen) y con
  los valores de clave enmascarados (MySQL/MariaDB, SQL Server; G34).
- Auditoría de código previa al cierre: la vista previa guarda el id de las conexiones y un alias reasignado no
  vale; migración y volcado no pueden escribir a la vez en el mismo destino; `audit_log` detalla cada volcado;
  `work/` se borra aunque util_bbdd falle; el patrón de tablas ya no admite `schema.tabla`; un test estático
  impide usar claves de pantallas fuera de las rutas lazy.

## [0.8.0] - 2026-10-22

Fase 7 — Migración DDL.

### Added

- **Plan de migración** (`migrate_plan`): `MigrationPlanner` de util_bbdd entre Oracle, MariaDB, MySQL, SQL Server y
  PostgreSQL (origen ≠ destino), con las opciones del planner por motor destino; guarda `plan.json` (tablas, tipos,
  avisos, sentencias y su SHA-256) y el script SQL. Solo lee el origen.
- **Aplicar** (`migrate_apply`, ADR-008): modo seco obligatorio (mismo hash del plan, conflictos con tablas y vistas
  del destino, validación de vistas, FK entre tipos distintos) y aplicación con `MigrationPlan.execute` y auditoría
  por sentencia (`outputs/audit/migracion.jsonl`); informe con la sentencia fallida y las aplicadas.
- Permiso **`can_apply_ddl`** (migración `0006`, administración de usuarios, `Me`) + rol owner; destino no
  `read_only` y del motor del plan; modo seco de menos de 60 min; confirmación con el alias; sin dos aplicaciones a
  la vez sobre el mismo destino; `migrate_apply` no se relanza ni sale en el formulario genérico (`form=false`).
- **API**: `GET /api/v1/runs/{id}/plan` y `GET /api/v1/runs/{id}/migration-report`; `OperationOut.form`.
- **Frontend**: visor del plan (avisos por severidad, mapeo de tipos, sentencias con `highlight.js` 11.12.0 cargado
  bajo demanda), panel *Aplicar* con modo seco, historial y modal de doble confirmación; informe de la aplicación;
  formulario con solo las opciones del motor destino; interruptor *Puede aplicar DDL*.
- **Tests**: 28 nuevos en backend (456), 13 de integración **escribiendo** en los bench (56: aplicación real en cuatro
  combinaciones, hash, conflictos también en `pg_schema`, fallo a medias real, las 20 combinaciones planificables),
  11 en Vitest (79) y E2E de plan → modo seco → aplicar contra el bench.
- **Documentación**: guía [Migración DDL](docs/guides/migracion.md), ADR-008, huecos G26–G28.

### Security

- Toda escritura en BD destino exige permiso + owner, conexión no `read_only`, modo seco y confirmación, y se vuelve
  a comprobar en el worker; errores del motor recortados y sin URL de conexión.
- Las FK entre tipos distintos que MariaDB/MySQL rechazarían bloquean la aplicación (G28).
- Auditoría de código previa al cierre: los conflictos se buscan en `pg_schema` con destino PostgreSQL; una
  aplicación en curso no se cancela (409); el worker vuelve a comprobar también rol owner y motor del destino; los
  errores de validación de vistas se recortan como los del motor; el error al aplicar se ve dentro del modal.

## [0.7.0] - 2026-10-22

Fase 6 — Comparación de esquemas.

### Added

- **Comparación** (`compare`): `SchemaComparator` de util_bbdd entre dos conexiones del proyecto (o dos schemas),
  con selección de tablas, índices, FK, comentarios, vistas y rutinas; schema comprobado por lado (también en Oracle,
  donde SQLAlchemy normaliza los nombres) y errores que indican el lado (origen/destino).
- Diff guardado como artefacto (`outputs/diff/schema_diff.json`, tipo `diff`) e informes HTML, Excel, Word, Markdown y
  SQL con `SchemaDiffReporter` (dialecto automático según el destino). El script SQL solo se genera.
- **API**: `GET /api/v1/runs/{id}/diff` (diff tipado; 413 por encima de 20 MB) y
  `GET /api/v1/runs/{id}/diff/evolution?baseline=` (diferencias nuevas, resueltas y persistentes entre dos
  comparaciones, con aviso si origen o destino difieren).
- **Frontend**: visor del diff (resumen, pestañas, filtros por nombre y estado, detalle de tablas, definiciones de
  vistas y rutinas lado a lado con `diff` 9.0.0 cargado bajo demanda), panel *Comparar con otra ejecución*, tarjeta
  de informes con el HTML aislado y aviso del script SQL.
- **Tests**: 28 nuevos en backend (428; dos SQLite reales, sin rutas del servidor en ningún artefacto), 6 de
  integración contra los bench (43; los 5 motores y PostgreSQL contra MySQL), 5 en Vitest (68) y E2E de comparación
  y evolución.
- **Documentación**: guía [Comparación de esquemas](docs/guides/comparacion.md), huecos G23–G25.

### Security

- Las etiquetas de util_bbdd (host, usuario, ruta del SQLite) se sustituyen por `alias (motor) [schema]` en el diff y
  en todos los informes (G23).
- El informe HTML no carga Mermaid del CDN: se sustituye por un `mermaid` vacío local para que su script funcione
  bajo la CSP aislada (G25).

## [0.6.0] - 2026-10-22

Fase 5 — Documentación y grafos.

### Added

- **Documentación** (`documentation`): ejecución de `DatabaseDocumentation` de util_bbdd en Word, Excel y/o sitio
  HTML, con las secciones de `imprimir` agrupadas en el formulario (tablas, vistas, rutinas, información adicional,
  diagramas y presentación) y schema por motor (GAPS G22). Oracle solo admite el schema del usuario de la conexión
  (G21, con aviso en el formulario).
- **Grafo de relaciones** (`relationship_graph`): `GraphvizRelationshipGraphExt` sobre una tabla (paginado) o sobre
  todas las tablas con relaciones; profundidad, dirección, columnas, tipos y SVG/PNG.
- **Sitio HTML aislado** (ADR-007): `GET /api/v1/runs/{id}/site/{token}/{ruta}` con URL firmada y temporal
  (`site_url` en el detalle), CSP `sandbox allow-scripts` sin `allow-same-origin`, `connect-src 'none'` y solo
  artefactos `html` registrados.
- Catálogo de operaciones: los parámetros incluyen `options` (desplegables) y `group` (secciones del formulario).
- `schema` y `table` solo admiten nombres de objeto (letras, dígitos, `_ $ # . -` y espacios): util_bbdd puede
  usarlos en el SQL de sus consultas de catálogo.
- **Frontend**: formulario por secciones con desplegables; tarjeta *Documentación* (sitio en `iframe` con scripts y
  origen opaco, abrir en pestaña nueva, descargas de Word y Excel); galería de grafos; Markdown renderizado con
  `marked` 18.1.0 (cargado bajo demanda) en un `iframe` sin permisos; los ficheros del sitio no se listan.
- Graphviz en el job de backend del CI y en la imagen `backend-dev`.
- **Tests**: 43 nuevos en backend (400; util_bbdd real sobre SQLite: los 3 formatos, grafos, URL firmada, tokens
  caducados o ajenos, *traversal*), 11 de integración contra los bench (37), 3 en Vitest (63) y E2E de documentación
  (aislamiento del sitio comprobado en Chromium) y grafo.
- **Documentación**: guía [Documentación y grafos](docs/guides/documentacion.md), ADR-007, huecos G21–G22.

### Fixed

- La vista previa de un PNG de `outputs/graphs/` se servía como `text/html`; ahora usa su tipo MIME.

### Changed

- Los selectores de operación y de conexión del formulario de lanzamiento son `select` nativos.

## [0.5.0] - 2026-10-22

Fase 4 — Explorador de metadatos.

### Added

- **Explorador** (`/api/v1/connections/{id}/metadata/…`) para cualquier conexión visible: schemas (con los del
  sistema marcados), árbol de tablas, vistas y rutinas desde `get_schema_metadata`, detalle de tabla (columnas, PK,
  únicas, checks, índices, FK salientes y entrantes) y DDL con `util_bbdd.metadata.ddl`; snapshot cacheado y comprimido
  por conexión y schema (`metadata_cache`) con refresco manual e invalidación al editar la conexión.
- **Queries nombradas**: CRUD de administradores (`/api/v1/admin/queries`, plantillas `{param}` de util_bbdd validadas
  como de solo lectura) y ejecución desde el explorador con `resolve_query` de util_bbdd; los parámetros solo admiten
  identificadores o números (GAPS G18).
- **SQL libre** (`/api/v1/projects/{id}/connections/{alias}/sql`): permiso por usuario `can_run_sql` (lo activa un
  admin), rol editor, conexión `read_only`, guardián `sqlglot` (una única consulta de lectura, sin DML/DDL/`INTO`/
  bloqueos/comandos en ningún nodo), transacción de solo lectura del motor (PostgreSQL, MySQL, MariaDB, Oracle,
  SQLite; SQL Server con aviso), `ROLLBACK`, límite de filas y timeout; mensaje del motor recortado; auditoría con el
  texto de la consulta.
- Ejecutor genérico de tareas de util_bbdd en subproceso con timeout (`isolated.py`); la prueba de conexión lo usa.
- **Frontend**: explorador (`/connections/:id/explore`) con árbol filtrable, detalle por pestañas y queries
  nombradas; pestaña *SQL* del proyecto; administración de queries; interruptor del permiso en *Usuarios*.
- **Tests**: 161 nuevos en backend (357; guardián con 147 casos), 15 de integración contra los bench (26), 8 en Vitest
  (60) y E2E del explorador, queries y SQL libre sobre SQLite.
- **Documentación**: guía [Explorador y SQL](docs/guides/explorador.md); usuarios de BD de solo lectura en
  despliegue; huecos G17–G20.

### Fixed

- Detalle de ejecución: si el evento SSE `run` terminal llegaba antes que `end`, la fuente se cerraba y los artefactos
  no aparecían hasta recargar (la detectó el E2E con carga).
- E2E de la Fase 2: la entrada `host.docker.internal` de la allowlist ya no se quita al terminar (copias en paralelo).

### Changed

- `Me` y `UserOut` incluyen `can_run_sql`; migración `0005` con `server_default` para los usuarios existentes.

### Dependencias

- Python: `sqlglot` como dependencia directa (30.21.0, ya presente como transitiva de util_bbdd).

## [0.4.0] - 2026-10-22

Fase 3 — Proyectos y motor de ejecuciones.

### Added

- **Proyectos** (`/api/v1/projects`): miembros con rol `owner`/`editor`/`viewer` (siempre al menos un owner; se
  puede salir), conexiones asociadas por alias (solo propias o compartidas; los miembros las usan sin ver el
  secreto). Quien no es miembro recibe 404.
- **Motor de ejecuciones** (ADR-002): cola propia sobre `runs` con reclamación atómica `UPDATE … RETURNING`, worker
  (`python -m app.jobs.worker`) con un subproceso *spawn* por job, latidos, cancelación (termina el subproceso),
  timeout, detección de hijos caídos, recuperación de huérfanos y parada limpia con SIGTERM.
- **API de ejecuciones**: lanzar (202), historial agrupado por ejecución con filtros y búsqueda, `GET /runs` de mis
  proyectos, progreso en vivo por SSE (`/runs/{id}/events`), cancelar, relanzar, purgar, descarga y vista previa de
  artefactos (CSP `sandbox`), ZIP en *streaming*; catálogo `GET /operations`.
- **Workspace** (ADR-005): carpeta por ejecución con `run.json`, `logs/run.log` y `outputs/<formato>/`, rutas solo con
  IDs, artefactos con SHA-256, retención por días y por proyecto, cuota por usuario y límite de cola.
- `RunAuditSink` (implementa `util_bbdd.audit.AuditSink`, sin `message`) para las fases 7–9.
- Job `noop` con pasos, fallo simulado, prueba de una conexión del proyecto y artefactos de ejemplo.
- `/api/health` informa `worker: ok|stale|absent`.
- **Frontend**: proyectos (lista, alta, detalle con pestañas de ejecuciones, conexiones, miembros y ajustes según el
  rol), lanzamiento con formulario generado desde la operación, detalle de ejecución con progreso en vivo
  (`aria-live`, sondeo de reserva), cancelar, relanzar, purgar, navegador de artefactos con vista previa en
  `iframe sandbox` y descarga del ZIP; sección *Ejecuciones*.
- **Tests**: 45 nuevos en backend (196 en total; el worker se prueba con subprocesos reales en el CI), 13 nuevos en
  Vitest (52) y E2E de proyecto → ejecución → artefactos → ZIP → relanzar, y de cancelación.
- **Documentación**: guía [Proyectos y ejecuciones](docs/guides/proyectos_y_ejecuciones.md); notas de
  implementación en ADR-002 y ADR-005; variables nuevas en arquitectura; solución de problemas.

### Changed

- `docker compose up` arranca también el `worker` (ya no es un perfil) con `stop_grace_period: 30s`; el CI espera a
  `"worker": "ok"`.
- El worker usa `signal.signal` (multiplataforma) en lugar de `signal.sigwait`: `mypy` pasa también en Windows.
- Test de arquitectura ampliado a las dependencias entre capas (`workspace`, `domain`, `api`, `integrations`).
- Vitest: `asyncUtilTimeout` de Testing Library a 3 s (suite completa en paralelo).

### Dependencias

- Ninguna nueva (SSE nativo de FastAPI 0.142, ULID propio, `zipfile`).

## [0.3.0] - 2026-10-20

Fase 2 — Catálogo de motores y conexiones.

### Added

- **Catálogo de motores** (`GET /api/v1/engines`, `GET /engines/{db_type}`): los 7 motores de util_bbdd con
  versiones, puerto, drivers (y si están instalados en el servidor), características, parámetros de conexión
  clasificados (secreto, destino, ruta, bloqueado) y matriz de capacidades verificadas: async, migración origen y
  destino, readiness (GAPS G4/G5).
- **Conexiones** (`/api/v1/connections`): CRUD con visibilidad privada o compartida (solo admin), `read_only` por
  defecto, contraseña cifrada con MultiFernet (ADR-004) que nunca se devuelve; validación de parámetros contra el
  catálogo y con `build_conn_params` de util_bbdd; rutas confinadas en `UBW_FILES_DIR`; `init_command` bloqueado.
- **Prueba de conexión y readiness** (`POST /connections/{id}/test`, `GET /connections/{id}/readiness`) en un
  subproceso con timeout (`UBW_CONNECTION_TEST_TIMEOUT`), máximo 4 simultáneas (429), errores saneados con código
  estable; `last_test_*` en la conexión.
- **Allowlist anti-SSRF** (`/api/v1/admin/allowlist`): deniega por defecto; CIDR, IP, host o `*.dominio`;
  link-local, multicast y reservadas siempre denegadas; loopback solo con red explícita.
- **CLI** `python -m app.cli rotate-secrets`.
- **Frontend**: catálogo con matriz y ficha, lista y detalle de conexiones (prueba, readiness, borrado con
  confirmación), formulario dinámico generado desde la ficha del motor con React Hook Form + Zod (*resolver* propio),
  administración de destinos permitidos; secciones *Motores* y *Conexiones* habilitadas.
- **Tests**: 78 nuevos en backend (151 en total) más 11 de integración contra los contenedores bench de util_bbdd
  (PostgreSQL, MySQL, MariaDB, SQL Server, Oracle; `-m integration`); 20 nuevos en Vitest (39); E2E de catálogo,
  conexiones, allowlist y prueba real contra el bench PostgreSQL desde el contenedor.
- **Documentación**: guía [Motores y conexiones](docs/guides/conexiones.md); destinos y ficheros en despliegue;
  notas de implementación en ADR-004; huecos G10–G16 en `UTIL_BBDD_GAPS.md`.

### Changed

- La API no arranca en producción sin `ubw_fernet_keys` (además de `ubw_app_secret_key`).
- La imagen fija `UBW_FILES_DIR=/data/files` y el *entrypoint* crea la carpeta.
- Los *problem details* de errores de dominio pueden llevar `errors` por campo (como los 422 de validación).

### Dependencias

- Python: `cryptography` como dependencia directa (50.0.2, ya presente como transitiva).
- npm: `react-hook-form` 7.89.0 y `zod` 4.6.5 (este ya estaba como transitiva de desarrollo), publicadas antes del
  corte de 2026-10-05.

## [0.2.0] - 2026-10-20

Fase 1 — Identidad y multiusuario.

### Added

- **Backend**: modelos `users`, `sessions` y `audit_log` con migración Alembic `0002` (con `downgrade`);
  contraseñas Argon2id (`pwdlib`) con política mínima; sesión de servidor en cookie `ubw_session`
  (`HttpOnly; Secure; SameSite=Lax`) con rotación al iniciar sesión y caducidad por inactividad y absoluta; en BD solo
  el SHA-256 del token; CSRF de doble envío firmado (`ubw_csrf` + `X-CSRF-Token`, HMAC ligado a la sesión) en todo
  método no seguro de `/api/v1`; bloqueo temporal tras intentos fallidos; auditoría de autenticación y
  administración; CLI `python -m app.cli create-admin`.
- **API**: `GET /api/v1/auth/csrf`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/password`;
  `/api/v1/users` (listar, crear, ver, editar, desactivar/reactivar, restablecer contraseña); `GET` y `DELETE`
  `/api/v1/sessions`; `GET /api/v1/audit`. Solo `admin` en usuarios, sesiones y auditoría (`403` para `user`).
- **Frontend**: pantalla de login, guardas de ruta (`RequireAuth`, `RequireAdmin`), menú de usuario, cambio de
  contraseña, administración de usuarios, sesiones (revocación con confirmación) y auditoría con filtro; páginas de
  administración con carga diferida; cabecera CSRF automática en el cliente.
- **Ajustes**: `UBW_SESSION_IDLE_MINUTES`, `UBW_SESSION_ABSOLUTE_HOURS`, `UBW_LOGIN_MAX_ATTEMPTS`,
  `UBW_LOGIN_LOCKOUT_MINUTES`, `UBW_PASSWORD_MIN_LENGTH`.
- **Tests**: 61 nuevos en backend (73 en total), 16 nuevos en Vitest (19), E2E de login y administración con
  Playwright.
- **Documentación**: guía [Usuarios, sesiones y auditoría](docs/guides/usuarios_y_sesiones.md); primer
  administrador en despliegue, incorporación y README; notas de implementación en ADR-003.

### Changed

- La SPA exige sesión: `/` redirige a `/login` sin ella; `/api/health` sigue siendo público.
- `ubw_app_secret_key` es obligatorio en producción: sin él la API no arranca.
- `alembic.ini` declara `path_separator = os` (aviso de deprecación de Alembic).

### Dependencias

- Python: `pwdlib[argon2]` 0.3.1 (con `argon2-cffi`).

## [0.1.0] - 2026-10-19

Fase 0 — Fundaciones.

### Added

- **Backend**: FastAPI con fábrica `create_app`, `/api/health` (estado de `config.db` y versiones), errores
  `application/problem+json` (RFC 9457), logging JSON, ajustes `UBW_*` y Docker secrets, SQLite con WAL y
  `foreign_keys`, Alembic (revisión vacía `0001`), capa anticorrupción `integrations/util_bbdd` con test de
  arquitectura, worker esqueleto, export de OpenAPI con `--check`.
- **Frontend**: Vite + React + TypeScript estricto, Mantine, TanStack Query, React Router, i18n en español,
  cliente tipado generado desde OpenAPI, layout con navegación por fases, página de inicio con el estado del
  servicio, 404 de la SPA, tests con Vitest y E2E de humo con Playwright.
- **Docker**: imagen multi-stage (`runtime`, `backend-dev`), variantes `WITH_HSQLDB` / `WITH_ODBC`, compose con
  `web` y `worker` (perfil), volúmenes `data` y `workspace`, secretos, usuario no root, `read_only`, `cap_drop`.
- **CI**: backend (ruff, mypy, pytest, contrato OpenAPI), frontend (prettier, eslint, tsc, vitest, cliente al día,
  build) e imagen con arranque y `/api/health`; Dependabot con *cooldown* de 14 días.
- **Documentación**: ROADMAP de 11 fases, `UTIL_BBDD_GAPS.md` (G1–G9), ADR-001…006, arquitectura, guías de
  incorporación, despliegue y solución de problemas.
- **Configuración IA**: `SHARED_INSTRUCTIONS.md`, `CLAUDE.md`, `copilot-instructions.md`, 8 instrucciones por ruta,
  11 agentes (nuevo: Frontend Reviewer), 9 prompts (nuevo: `phase_implementation`), 9 slash commands (nuevo:
  `/phase`), hooks de Claude Code.

### Dependencias

- util_bbdd 4.0.0 vendorizado; Python resuelto con `exclude-newer = 2026-10-05` (excepción: asyncpg);
  npm instalado con `--before=2026-10-05`.
