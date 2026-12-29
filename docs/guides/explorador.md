# Explorador de metadatos, queries nombradas y SQL

Guía de uso del explorador. Disponible desde la versión 0.5.0 (Fase 4); vigente en 3.2.0.

## Explorar una conexión

En el detalle de una conexión, **Explorar** abre el explorador. Puede usarlo cualquiera que vea la conexión
(propia o compartida): solo lee el catálogo.

- **Schema**: por defecto, el de la conexión. Los del sistema (`information_schema`, `pg_catalog`, `SYS`…) se ocultan;
  *Mostrar schemas del sistema* los incluye.
- **Árbol**: tablas, vistas y rutinas del schema, con un filtro por nombre.
- **Caché**: la primera lectura de un schema puede tardar (hasta 2 minutos en schemas muy grandes); después se
  guarda y se muestra la fecha de lectura. **Refrescar** vuelve a leer el catálogo. Editar la conexión borra su
  caché.

Al elegir una **tabla** se ven sus pestañas:

| Pestaña | Contenido |
|---|---|
| Columnas | Orden, nombre, tipo, nulos, valor por defecto, comentario; `PK` e identidad marcadas |
| Claves | Clave primaria, únicas y checks |
| Índices | Nombre, columnas y si es único |
| Relaciones | Claves foráneas que salen de la tabla y las que llegan a ella (pulsa la tabla para abrirla) |
| DDL | `CREATE TABLE` de la tabla. Desde la 3.13.0, encima del texto se dice de dónde sale |

De dónde sale el DDL de una tabla (3.13.0):

| Motor | Origen |
|---|---|
| MySQL, MariaDB, Oracle, SQLite | El que da el motor. En MySQL y MariaDB, sin el valor actual de `AUTO_INCREMENT` |
| PostgreSQL, SQL Server | Reconstruido desde el catálogo con columnas, claves, `CHECK` e índices: el motor no da el texto original |
| HSQLDB | Reconstruido solo con columnas y clave primaria |

Las **vistas** y **rutinas** muestran su DDL. Si el motor no lo devuelve (permisos, objetos cifrados), se indica.

Con más de 40 nombres, cada grupo del árbol tiene botones de **letra inicial** y páginas de 30; **Filtrar objetos** busca
en los tres a la vez.

Desde la 1.14.0, en una pantalla ancha el árbol y la ficha ocupan el **alto de la ventana**, y cada pestaña se
desplaza **dentro** de la ficha (vertical y horizontal), con la cabecera de las tablas fija: un DDL largo o una tabla
de cientos de columnas se ven enteros sin desplazar la página. Desde la 1.17.0 el DDL se muestra con **resaltado
SQL** (palabras clave, tipos, cadenas, números y comentarios en colores que siguen el tema claro u oscuro). **Copiar
DDL** (el icono sobre el DDL) lo copia al portapapeles como texto, sin colores. En el móvil, árbol y ficha van uno
debajo del otro y la ficha se desplaza dentro.

## Queries nombradas

Pestaña *Queries nombradas* del explorador: consultas preparadas por un administrador para el motor de la
conexión. Elige una, rellena sus parámetros y pulsa **Ejecutar**.

- Los parámetros **solo admiten identificadores** (letras, números, `_`, `$`, `#`) **o números**: no se pueden
  escribir textos con espacios, comillas ni operadores. Es la protección frente a inyección SQL, porque util_bbdd
  sustituye los parámetros en el texto de la consulta.
- *Máx. filas* limita el resultado (por defecto y como máximo, 1000). Si hay más filas, se avisa de que el resultado
  está recortado.
- El resultado tiene búsqueda, orden por columna, páginas de 25 filas y **CSV**. Los textos de más de 2 000 caracteres
  llegan cortados y terminan en «…», también en el CSV.

### Para administradores: crear queries

*Administración → Queries nombradas → Nueva query* (permiso *Gestionar queries nombradas*):

- **Motor** (no se puede cambiar después), **nombre** (letras, números, `.`, `-`, `_`) y descripción.
- **Plantilla SQL**: una única consulta de lectura (`SELECT`, `WITH`, `UNION`). Los parámetros se escriben
  `{nombre}`, igual que en util_bbdd. Se rechazan las plantillas que no sean de lectura.

Ejemplo (PostgreSQL):

```sql
SELECT relname AS tabla, n_live_tup AS filas
FROM pg_stat_user_tables
WHERE schemaname = '{schema}'
ORDER BY n_live_tup DESC
```

## SQL libre

Pestaña **SQL** de un proyecto. Requisitos, todos a la vez:

1. Ser **editor o propietario** del proyecto.
2. Tener el permiso **«Ejecutar SQL libre»**, del rol (*Administración → Roles*, [roles y permisos](usuarios_y_sesiones.md#roles-y-permisos)).
3. Usar una conexión del proyecto marcada como **Solo lectura**.

Solo se admite **una consulta de lectura** (`SELECT`, `WITH … SELECT`, `UNION`). Se rechazan `INSERT`, `UPDATE`,
`DELETE`, `CREATE`, `DROP`, `SELECT … INTO`, `FOR UPDATE`, `EXEC`, varias sentencias separadas por `;`, etc.
Además, la consulta se ejecuta dentro de una **transacción de solo lectura** del motor y siempre se deshace al
terminar. Ctrl+Enter ejecuta.

- Si la consulta falla, se muestra el mensaje del motor (recortado), para poder corregirla.
- Tiempo máximo: 30 s; filas: hasta 1000 (configurable por el administrador del servidor); *Máx. filas* pide menos.
  Si se agota el tiempo, «La base de datos no respondió a tiempo». En PostgreSQL, MySQL y MariaDB el límite lo aplica
  también el servidor, que corta la consulta y no la deja ejecutándose (MySQL y MariaDB desde la 3.2.0).
- Todas las ejecuciones quedan en la **auditoría** con el texto de la consulta.
- Las cabeceras son los nombres que da el motor: en Oracle, en mayúsculas salvo que el alias vaya entre comillas
  (`SELECT nombre AS "nombre" …`).

> En **SQL Server** tampoco se admiten `OPENROWSET`, `OPENQUERY` ni `OPENDATASOURCE` (leen de otros servidores o de
> ficheros), las funciones que leen ficheros del servidor o dicen cuáles hay, `NEXT VALUE FOR` ni los nombres de cuatro
> partes en el `FROM`, que son tablas de un servidor vinculado (como columna, `base.esquema.tabla.columna` sí se admite).
> Un nombre que coincida con una palabra reservada (`exec`, `open`…) va entre corchetes: `[open]`.
>
> En **Oracle** no se admite `secuencia.NEXTVAL`: la secuencia avanzaría aunque la consulta sea de lectura. Tampoco los
> enlaces a otra base (`tabla@enlace`): crea una conexión a esa base. Una vista o un sinónimo que use un enlace sí se puede consultar;
> para impedirlo, quita ese permiso al usuario de la conexión.
>
> En **MySQL y MariaDB** no se admiten `INTO`, `LOAD_FILE` ni los comentarios ejecutables (`/*! … */`); una columna que se
> llame `into` va entre acentos graves. En **PostgreSQL**, las funciones que abren
> otra conexión (`dblink`), usan ficheros del servidor, actúan sobre otras sesiones o ejecutan SQL desde un texto.
>
> **SQL Server** no tiene transacciones de solo lectura: la consulta va en una transacción que se deshace al
> terminar, y la protección principal es el análisis de la consulta. La pantalla lo avisa. En cualquier motor, lo
> más seguro es que la conexión use un **usuario de BD con solo permisos `SELECT`**.

HSQLDB no admite SQL libre.
