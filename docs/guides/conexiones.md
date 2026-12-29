# Motores y conexiones

Guía de uso del catálogo de motores y de las conexiones. Disponible desde la versión 0.3.0 (Fase 2); vigente con
util_bbdd 9.1.1 (desde la 3.0.0, parámetros con nombres comunes entre motores, formulario por grupos y
readiness por categoría).

## Catálogo de motores

*Motores* muestra los motores que soporta util_bbdd (MariaDB, MySQL, Oracle, PostgreSQL, HSQLDB, SQL Server y
SQLite) en una matriz:

| Columna | Significado |
|---|---|
| Versiones / Puerto | Rango de versiones soportado y puerto por defecto |
| Drivers | En azul, instalados en el servidor; en gris («no instalado»), los que faltan en esta imagen |
| Async | El motor admite ejecución asíncrona en util_bbdd |
| Migración (origen / destino) | Puede usarse como origen o destino de la migración DDL |
| Readiness | util_bbdd tiene comprobaciones de condiciones del motor |

Al pulsar un motor se abre su **ficha**: descripción, **operaciones que admite** (documentación, grafo, comparación,
migración, volcado y si gestiona las constraints, carga, readiness y async; la matriz es de util_bbdd), requisitos del
sistema, comando de instalación del driver, características, la tabla de **parámetros de conexión** (nombre, tipo,
valor por defecto, etiqueta y ayuda, en el idioma del usuario) y
[«Preparar la base de datos»](#preparar-la-base-de-datos). *Nueva conexión con este motor* abre el formulario ya con
el motor elegido.

## Crear una conexión

*Conexiones → Nueva conexión*:

1. Elige el **motor**: el formulario se genera con sus parámetros, en bloques: *Destino*, *Credenciales*,
   *Cifrado*, *Tiempos de espera*, *Controlador*, *Rendimiento (carga y volcado en paralelo)* y *Avanzado* (según el
   motor). Cada campo lleva la etiqueta y la ayuda de util_bbdd, la unidad (segundos, conexiones…) y su nombre
   técnico entre paréntesis.
2. Rellena el **nombre** (único entre tus conexiones) y los parámetros obligatorios (marcados con `*`). Los menos
   habituales de cada bloque están plegados en *Opciones avanzadas*. Si dejas un campo vacío, se usa el valor por
   defecto de util_bbdd.
3. Escribe la **contraseña**: se guarda **cifrada** y **nunca se vuelve a mostrar**, ni siquiera a ti. Al editar,
   déjala vacía para conservar la guardada.
4. **Solo lectura** (activado por defecto): impide las operaciones que escriben en esa base de datos (migración
   aplicada, volcado, carga bulk). El [SQL libre](explorador.md#sql-libre) solo se permite sobre conexiones así.

El formulario aplica las **reglas** de util_bbdd antes de guardar (el servidor las vuelve a validar):

| Regla | Ejemplo |
|---|---|
| Uno de varios | Oracle: un selector elige *Nombre de servicio*, *SID* o *DSN*; solo se pide y se guarda el elegido |
| Obligatorio si… | Oracle con `oracle_client_mode = thick` exige `oracle_client_path`; MySQL con `tls_mode = verify-full`, `tls_ca` |
| Solo aplica si… | Un campo que no aplica se oculta y no se guarda; Oracle en modo thick no ofrece `tls_mode = verify-ca` ni `tls_ca` |
| Rango | Un valor fuera de su mínimo o máximo (p. ej. un tiempo negativo) se rechaza con el rango permitido |

Notas por motor:

- **SQLite**: `database` es la ruta del fichero **dentro de la carpeta de ficheros del servidor** (por ejemplo,
  `ventas.db`). El administrador copia ahí los ficheros
  ([despliegue](deployment.md#destinos-y-ficheros-de-las-conexiones)).
  Con la conexión en **Solo lectura**, si el fichero no existe la prueba falla. Con permiso de escritura se crea vacío:
  sirve para preparar una base de destino.
- **Oracle**: elige el destino con el selector: `service_name` (con `host` y `port`), `sid` o `dsn`
  (`host:puerto/servicio`, un descriptor o un alias de `tnsnames.ora`). Si el `dsn` tiene varios servidores, **todos**
  deben estar en los destinos permitidos; no se admiten proxies (`https_proxy`) ni protocolos distintos de TCP y TCPS.
  Para Oracle 11g, `oracle_client_mode = thick` y `oracle_client_path` con la carpeta del
  Instant Client **dentro de la carpeta de ficheros** (p. ej. `instantclient_19_32`, la misma que
  `UBW_ORACLE_CLIENT_DIR`). El administrador prepara la imagen y copia el cliente
  ([despliegue](deployment.md#oracle-en-modo-thick-instant-client)). Con TLS (`tls_mode` `verify-ca` o
  `verify-full`), `tls_ca` (desde la 3.2.0, solo en modo thin) es la CA que firmó el certificado del servidor; sin
  ella, se usa el almacén del sistema. Con `verify-full`, `host` debe ser el nombre que figura en el certificado: el
  driver no acepta una IP aunque el certificado la incluya.
- **HSQLDB** necesita la imagen con Java (`WITH_HSQLDB=true`) y el JAR en la carpeta de ficheros.
- **SQL Server** usa `pymssql` por defecto (`driver`); `pyodbc` requiere la imagen `WITH_ODBC=true`. Con `pyodbc`
  y sin `odbc_driver` se usa el «ODBC Driver NN for SQL Server» más reciente instalado (en esa imagen, el 18), así
  que `odbc_driver` solo hace falta para elegir otro. Para la **carga bulk**, `pyodbc` es mucho más rápido:
  6 veces al insertar y 18 al actualizar ([rendimiento de la carga](carga.md#rendimiento-por-motor)).
- El cifrado se configura con los mismos nombres en todos los motores: `tls_mode` (`disable`, `prefer`, `require`,
  `verify-ca`, `verify-full`, según el motor) y los certificados `tls_ca`, `tls_cert` y `tls_key`, que deben estar en
  la carpeta de ficheros. Cada motor admite estos (SQLite y HSQLDB no tienen cifrado):

    | Motor | `tls_mode` (por defecto) | Certificados |
    |---|---|---|
    | PostgreSQL, MySQL | `disable`, `prefer`, `require`, `verify-ca`, `verify-full` (`prefer`) | `tls_ca`, `tls_cert`, `tls_key` |
    | MariaDB | `disable`, `require`, `verify-ca`, `verify-full` (`disable`) | `tls_ca`, `tls_cert`, `tls_key` |
    | SQL Server | `disable`, `prefer`, `require`, `verify-full` (`prefer`) | Ninguno: solo `tls_mode` |
    | Oracle | `disable`, `verify-ca`, `verify-full` (`disable`) | Solo `tls_ca`, y solo en modo thin |

    Desde la 4.0.0 (util_bbdd 11.0.0), un certificado que el `tls_mode` elegido no usa es un **error** al guardar y al
    conectar: `tls_ca` pide `verify-ca` o `verify-full` (en PostgreSQL vale también `require`), y `tls_key` necesita
    `tls_cert`. Antes la conexión seguía sin validar el servidor, con solo un aviso en el log. Una conexión guardada así
    no conecta hasta que la corrijas.

- **MySQL y MariaDB** (desde la 3.2.0): `query_timeout` y `lock_timeout`, en segundos (0, sin límite), en el grupo
  *Tiempos de espera*. En MariaDB `query_timeout` corta **cualquier** sentencia, también las escrituras, igual que en
  PostgreSQL: en una conexión que sea destino de un volcado o una carga, déjalo en 0 o pon un valor holgado. En MySQL
  solo corta las consultas de lectura. `lock_timeout` limita la espera por bloqueos de filas y de tablas.
- `init_command` (MariaDB) no se admite: ejecutaría SQL arbitrario al conectar.

### Parámetros renombrados en la 3.0.0

util_bbdd 8.0.0 usa los mismos nombres en todos los motores. Al actualizar a la 3.0.0, la migración de base de datos
`0018` reescribe los parámetros guardados de cada conexión (sin tocar la contraseña) y deja en *Auditoría* una
entrada `connection.params_migrate` con los recuentos. No hay que hacer nada a mano.

| Motor | Antes | Ahora |
|---|---|---|
| PostgreSQL | `dbname`, `sslmode` | `database`, `tls_mode` |
| MySQL | `ssl_ca`, `ssl_cert`, `ssl_key`, `ssl_verify_cert`, `ssl_verify_identity` | `tls_ca`, `tls_cert`, `tls_key`, `tls_mode` |
| MariaDB | `ssl`, `ssl_ca`, `ssl_cert`, `ssl_key`, `ssl_verify_cert` | `tls_mode`, `tls_ca`, `tls_cert`, `tls_key` |
| SQL Server | `login_timeout`, `timeout`, `sql_server_driver`, `driver_name`, `encryption`, `trust_cert` | `connect_timeout`, `query_timeout`, `driver`, `odbc_driver`, `tls_mode` |
| Oracle | `database`, `protocol`, `oracle_thick_mode`, `max_lifetime` | `service_name`, `tls_mode`, `oracle_client_mode`, `pool_recycle` |
| SQLite | `timeout`, `filepath` | `lock_timeout`, `database` |

Se retiran (no tenían efecto o no se pueden ofrecer con seguridad): en PostgreSQL `options`,
`fallback_application_name`, `tcp_keepalives_*` y `target_session_attrs`; en MariaDB `pool_name`; en SQL Server
`as_dict`; en Oracle `encoding`; en SQLite `check_same_thread`, `cached_statements` y `pool_size`.

Oracle con `oracle_client_path`: en util_bbdd 7.x la ruta bastaba para usar el cliente thick, aunque
`oracle_thick_mode` no estuviera o fuera `False`. util_bbdd 8 solo lo usa con `oracle_client_mode = thick`. La 3.0.0
dejaba esas conexiones sin modo o en `thin` y pasaban a thin sin aviso; desde la 3.0.1 la migración `0019` les pone
`thick`, como funcionaban antes.

Quien use la API con los nombres antiguos recibe un `422` que nombra el nuevo (««sslmode» ahora se llama
«tls_mode» (util_bbdd 8)») o dice que el parámetro ya no existe.

### Duplicar una conexión

*Duplicar*, en el detalle de cualquier conexión visible (propia o compartida), abre el alta
(`/connections/new?copy_from=<id>`) rellena con el motor, la descripción y los parámetros de la original, y un nombre
libre entre las tuyas («`<nombre> (copia)`», «`(copia 2)`»…). Se guarda con el alta normal, que lo valida todo de
nuevo (allowlist, carpeta de ficheros, nombre único) y se audita como `connection.create`. Nunca se copian:

- la **contraseña**: hay que escribirla (tampoco al propietario ni a un admin; así una credencial nunca acaba en un
  destino distinto);
- la **visibilidad** y **solo lectura**: la copia empieza privada y de solo lectura;
- el resultado de la última prueba, ni los alias en proyectos.

## Probar la conexión y readiness

En el detalle de una conexión:

- **Probar conexión** conecta (con un límite de 15 s) y muestra la versión del servidor y el tiempo. Si falla, el
  mensaje indica la causa sin datos internos:

    | Mensaje | Qué hacer |
    |---|---|
    | El destino no está en la lista de destinos permitidos | Pide a un administrador que añada el host o su red |
    | No se pudo conectar | Revisa host, puerto, usuario, contraseña y nombre de la BD |
    | La conexión no respondió a tiempo | Servidor inaccesible o cortafuegos |
    | El driver del motor no está instalado | Ver la ficha del motor; hace falta otra variante de la imagen |
    | Los parámetros de conexión no son válidos | Revisa la combinación de parámetros (p. ej. Oracle sin servicio) |

- **Readiness** ejecuta las comprobaciones de util_bbdd sobre el motor y muestra los hallazgos en una tabla por
  **categoría** (Conexión, Pool de conexiones, Servidor, Sesión, Privilegios, Almacenamiento) con su nivel
  (`CRITICAL`, `WARNING`, `INFO`, `OK`) y la recomendación, en el idioma del usuario. **Para qué la usas** (*Todo*,
  *Leer*, *Escribir*, *Cargar*) deja solo lo que importa para ese uso, sin volver a conectar: *Leer* es documentar,
  comparar o explorar; *Escribir*, aplicar una migración; *Cargar*, la carga bulk y el volcado. Si no puede conectar,
  muestra solo las comprobaciones estáticas y explica por qué (solo el tipo de error, nunca datos del servidor).

La lista de conexiones indica el resultado de la última prueba. Cambiar los parámetros o la contraseña lo borra.

### Preparar la base de datos

En la ficha de cada motor con readiness, **Preparar la base de datos** lista, sin conectar, qué comprueba el
readiness y por qué, agrupado por categoría: el privilegio que necesita (p. ej. `TEMP` en PostgreSQL para la carga),
si necesita conexión, la versión mínima del servidor y para qué usos importa. Sirve para que el DBA deje el servidor
y el usuario listos antes de crear la conexión; el readiness de la conexión dice después cómo están de verdad.

En la API: `GET /api/v1/engines/{db_type}/readiness-checks` (textos según `Accept-Language`).

## Conexiones compartidas

Quien tiene el permiso *Compartir conexiones* en su rol
([roles y permisos](usuarios_y_sesiones.md#roles-y-permisos)) puede crear conexiones **compartidas** (campo
*Visibilidad*). Todos los usuarios las ven y pueden probarlas, pero **no ven la contraseña** ni pueden editarlas o
borrarlas: solo quien tiene ese permiso.

Las conexiones **privadas** solo las ve su propietario; ni siquiera los administradores ven las privadas de otros.

Quien edita una conexión compartida de otro usuario debe escribir la contraseña si cambia el servidor (host, puerto, `dsn`,
`jdbc_url` o los ficheros de TLS): la guardada solo se usa con el servidor para el que se puso.

## Destinos permitidos (administradores)

*Administración → Destinos permitidos* controla a qué servidores pueden conectar las conexiones (protección
anti-SSRF). **Con la lista vacía, ninguna conexión de red funciona.**

| Patrón | Permite |
|---|---|
| `10.0.0.0/8` | Cualquier IP de esa red |
| `10.1.2.3` | Esa IP |
| `db.empresa.local` | Ese nombre de host |
| `*.empresa.local` | Cualquier subdominio (no `empresa.local` en sí) |
| `*` | Cualquier nombre de host (salvo los bloqueos siguientes) |

Siempre bloqueados: las IP de metadatos cloud (`169.254.0.0/16`), multicast y reservadas. **Loopback**
(`127.0.0.1`, `localhost`) solo se permite con una red explícita, por ejemplo `127.0.0.1/32`. Si un nombre resuelve
a varias IP, todas deben estar permitidas.

Todas las acciones (altas, ediciones, borrados, pruebas y cambios de la lista) quedan en *Auditoría*, sin
contraseñas.
