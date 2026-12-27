# Comparación de esquemas

Guía de uso de la comparación de esquemas (desde la 0.7.0, Fase 6). Se lanza desde la pestaña *Ejecuciones* de un
proyecto (rol editor) con dos conexiones del proyecto, o con la misma conexión y dos schemas distintos.

## Lanzar una comparación

**Lanzar ejecución → Comparación de esquemas** (grupo *Comparar* de la lista de operaciones) compara el **destino**
con el **origen** usando `SchemaComparator` de util_bbdd. Solo lee las dos conexiones.

| Tarjeta | Opciones |
|---|---|
| Origen (referencia) y Destino (se compara) | Conexión y schema de cada lado, una tarjeta junto a otra; schema vacío = el de la conexión |
| Qué comparar | Tablas y columnas (con ellas, índices, claves foráneas y comentarios, que solo aparecen con *Tablas* marcado), vistas y rutinas (las rutinas no se comparan en HSQLDB ni SQLite) |
| Informes | HTML, Excel, Word, Markdown y script SQL; con el script (y solo con él), su dialecto (*Automático* = el del motor destino). **Idioma** de los informes (desde la 1.24.0): *Español* (por defecto) o *English*; en el script, solo sus comentarios. Las diferencias que muestra la web no cambian |

**Schema**: se escribe como aparece en el explorador (en MySQL y MariaDB es la base de datos; en Oracle, el usuario
dueño de las tablas). No distingue mayúsculas si solo hay un schema con ese nombre. Si no existe, la ejecución falla
con «El schema «x» no existe en el origen/destino» en lugar de dar un diff vacío.

Se pueden comparar motores distintos (p. ej. PostgreSQL con MySQL). Desde la 3.12.0 los tipos se comparan por familia,
longitud y precisión, y de los `CHECK`, las columnas calculadas y los índices con expresiones solo se mira si existen. Los
valores por defecto se comparan como los escribe cada motor: algunos saldrán distintos aunque sean el mismo valor.

## Leer el diff

El detalle de la ejecución muestra **Diferencias de esquema**:

- Contadores de tablas *solo en origen*, *solo en destino* y *modificadas*, y el total de diferencias.
- Pestañas **Tablas**, **Vistas** y **Rutinas**, cada una con una lista de objetos (búsqueda por nombre, 50 por
  página, estado de cada uno) y el detalle del elegido a la derecha (2.6.0). Los contadores de estado de arriba y el
  selector *Estado* filtran las tres pestañas.
- El detalle de una tabla modificada muestra sus diferencias de columnas (tipo, nulos, clave primaria, valor por
  defecto, existencia), índices, claves foráneas y comentarios. Desde la 3.12.0, también las restricciones (`CHECK` y
  orden de la clave primaria), las columnas calculadas, `ON UPDATE`, las acciones de las claves foráneas y la sentencia
  completa de los índices con expresiones o condición.
- Las vistas y rutinas muestran su definición en origen y destino **lado a lado**, con las líneas distintas
  resaltadas y marcadas con − / +.

| Estado | Significado |
|---|---|
| Solo en origen | Existe en el origen y falta en el destino |
| Solo en destino | Existe en el destino y no en el origen |
| Modificado | Existe en los dos con diferencias |

**Elementos sin comparar** (3.12.0): un aviso encima de los contadores dice qué no se ha podido comparar y por qué, por
ejemplo un tipo sin equivalencia en el otro motor o unas rutinas que el usuario no puede leer. «Sin diferencias» no lo
incluye. La lista sale también en los informes y en la cabecera del script. La tabla completa de lo que se compara y lo que
no está en la documentación de util_bbdd.

> Con la 3.12.0, dos esquemas que antes salían iguales pueden mostrar diferencias: antes no se miraban.

Si los esquemas son iguales en lo comparado, la ejecución termina **Correcta** con «Sin diferencias».

### Permisos para compararlo todo

Un catálogo no da error por lo que el usuario no puede ver: no lo enseña. Desde la 3.18.10, lo que solo está en un lado cuenta como
diferencia si el usuario de la otra conexión puede verlo todo; si no, sale en «elementos sin comparar». Hasta la 3.18.9 salía
como eliminado y el script podía llevar su `DROP`: **revisa los scripts generados antes con un usuario limitado**.

| Motor | Tablas y vistas | Rutinas |
|---|---|---|
| Oracle | Ser el dueño del schema o tener `SELECT ANY TABLE` | Ser el dueño del schema o tener `EXECUTE ANY PROCEDURE` |
| MySQL y MariaDB | `SELECT` sobre toda la base (hasta la 3.18.11, en MariaDB también `REFERENCES`) | `EXECUTE` sobre toda la base |
| SQL Server | `SELECT` sobre el schema | `VIEW DEFINITION` sobre el schema |
| PostgreSQL y SQLite | Ninguno especial | Ninguno especial |

En Oracle no basta un `SELECT` concedido tabla a tabla, aunque sea sobre todas. En SQL Server, si el usuario entra por un grupo de
Windows con un `DENY VIEW DEFINITION`, no se detecta que no lo ve todo y aún puede salir un `DROP` de más.

## Informes

La tarjeta **Informes de la comparación** tiene las descargas (Excel, Word, Markdown y SQL) y el **informe HTML**
navegable, aislado como el sitio de documentación ([ADR-007](../adr/ADR-007-sitio-html-aislado.md)). El diagrama de
diferencias se dibuja con Mermaid 12, que va dentro del propio informe (unos 5,5 MB): no sale a Internet y también se
ve al abrir el informe descargado sin conexión. La vista previa de `comparacion.md` dibuja el mismo diagrama.

Los informes de ejecuciones anteriores a la 1.8.0 muestran el diagrama como texto (se generaron sin Mermaid); el
resto del informe funciona igual.

> **El script SQL no se ejecuta.** Transforma el destino para igualarlo al origen e incluye `DROP` de lo que solo
> existe en el destino. Revísalo antes de aplicarlo a mano: la web no lo ejecuta (la [migración DDL](migracion.md)
> crea un schema en otro motor, no aplica este script).

Desde la 3.12.0, el script conserva lo que no cambia de cada columna, y lo que no se puede escribir entero para el motor
destino queda comentado con un aviso `⚠`. Ejecútalo con el cliente del motor (usa `GO`, `DELIMITER` o `/`) y con el schema
destino como schema por defecto.

Desde la 3.18.11 (util_bbdd 10.7.0), en SQL Server las vistas y rutinas modificadas usan `CREATE OR ALTER`: hace falta SQL Server
2016 SP1 o posterior.

Desde la 3.19.0 (util_bbdd 10.8.0), si un nombre cambia solo en mayúsculas entre los dos lados, el script usa el del destino.
Dentro de las vistas y las rutinas no se cambia: revísalas si el destino distingue mayúsculas.

Desde la 1.17.0, el script se ve en *Artefactos* con resaltado SQL y un botón **Copiar SQL** (por encima de 200 000
caracteres, sin resaltar).

Las etiquetas de origen y destino de los informes son `alias (motor) [schema]`: nunca llevan el servidor, el
usuario ni la ruta de los ficheros.

## Comparar con otra ejecución

En **Comparar con otra ejecución** elige una comparación anterior del mismo proyecto. La web muestra:

- **Nuevas**: diferencias que no estaban en la anterior.
- **Resueltas**: diferencias de la anterior que ya no aparecen.
- **Siguen**: diferencias presentes en las dos (con los valores actuales).

Una diferencia es la misma en las dos fechas si coinciden su tipo, la tabla, el objeto y el atributo (aunque cambien
los valores). Una comparación hecha antes de la 3.12.0 no tiene restricciones ni acciones de claves foráneas: frente a una
nueva, saldrán como **Nuevas**. Si las dos comparaciones no tienen el mismo origen y destino, se avisa: la evolución puede no tener
sentido.

## Errores frecuentes

| Código | Causa | Qué hacer |
|---|---|---|
| `invalid_params` | El schema no existe en ese lado | Revisa el nombre en el explorador |
| `connection_failed` | El origen o el destino no responde (el mensaje dice cuál) | Prueba la conexión desde su ficha |
| 413 en el visor | El diff supera 20 MB | Usa los informes descargables |
