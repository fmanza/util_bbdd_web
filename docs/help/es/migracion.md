# Plan de migración DDL

Traduce la estructura de un schema (tablas, vistas, secuencias…) a **otro motor** y genera el script, los avisos y un
visor. El plan **no escribe** en ninguna base de datos: se aplica después desde su detalle. Se lanza desde la pestaña
*Ejecuciones* del proyecto → **Lanzar ejecución**.

<a id="source"></a>

## Origen

Conexión (Oracle, MariaDB, MySQL, SQL Server o PostgreSQL) y schema.

<a id="target"></a>

## Destino

El **motor destino** (distinto del origen) y sus opciones:

- MariaDB/MySQL: *Charset* (`CHARACTER SET`) y *Collation* (`COLLATE`) de las tablas; vacíos = los de la base de datos.
  Se puede indicar solo uno. *Motor de almacenamiento* (por defecto `InnoDB`) y *Ancho de INT* (el ancho de los `INT` al
  venir de Oracle; por defecto 11, 0 = sin ancho).
- SQL Server: *Collation* por columna (vacío = la de la base de datos).
- PostgreSQL: *Schema destino* (el script empieza con `SET search_path`) y *Collation* de las columnas de texto (vacío =
  la de la base de datos).
- Oracle: *Autoincrementales* (secuencia y trigger o `IDENTITY`), *Longitud de VARCHAR2* (en caracteres, como el
  origen, o en bytes como hasta util_bbdd 9.0) y *MAX_STRING_SIZE* de la base de datos destino (con `EXTENDED`, 32767,
  el texto largo puede elegirse como `VARCHAR2(32767 CHAR)` en lugar de `CLOB`, y el binario va a `RAW` hasta 32767
  bytes en lugar de `BLOB`; con `STANDARD`, `RAW` admite 2000). *Tipos de datos* solo ofrece lo que cabe en el valor
  elegido.

*Versión del destino* (opcional, p. ej. `10.11`, `23`, `16.0`): los tipos de datos ofrecen solo lo que esa versión tiene
(el `UUID` de MariaDB desde la 10.7, el `BOOLEAN` de Oracle desde la 23). Vacía, se ofrecen todos con su versión mínima.

<a id="general"></a>

## General

*Vistas*: qué hacer con su SQL. *Automático (motor destino)* (por defecto) lo reescribe al dialecto destino si el
servidor puede (tiene `sqlglot`) y, si no, lo copia tal cual; *Reescribir (exige sqlglot)* exige poder reescribirlo;
*Copiar sin cambios* no lo toca. Una vista que no se puede reescribir de forma fiable se copia sin reescribir, con
aviso. *NUMBER sin precisión*: el tipo destino para los `NUMBER` de Oracle sin precisión; *NUMERIC sin precisión*, el
de los `NUMERIC` de PostgreSQL sin precisión. `NUMERIC` en los dos es el decimal exacto más amplio del destino.

*Idioma de los Excel*: el del libro del plan y el de los que salgan después de él (modo seco, aplicación y borrado). En
pantalla, los avisos salen en el idioma de la interfaz.

<a id="filter"></a>

## Filtro de tablas

**Incluir** y **Excluir** con patrones para migrar un módulo; las claves foráneas hacia tablas que quedan fuera van al
final del script.

<a id="types"></a>

## Tipos de datos

Para algunos tipos no hay una única traducción correcta entre los dos motores: por ejemplo, `DATETIME` de MariaDB o
MySQL a Oracle puede ser `DATE` (sin fracciones de segundo) o `TIMESTAMP`, y `DATE` de Oracle a MariaDB, `DATETIME` o
`DATE`. La tarjeta muestra un selector por cada tipo con alternativas en el par de motores elegido (cambia al cambiar
la conexión origen o el motor destino); vacío = el tipo por defecto. La elección vale para todas las columnas de ese
tipo, y cada columna cambiada lleva un aviso **INFO** en el plan, que además lista los tipos elegidos. Desde
util_bbdd 6.0.0, `DATETIME(n)` con fracciones de segundo va a Oracle como `TIMESTAMP(n)` sin elegir nada. Una
alternativa con «(desde la N)» exige esa versión del destino; si su motivo dice que hay que convertir los valores (un
`RAW(16)` de Oracle como `UUID`), el volcado de datos lo hace solo. Si al cambiar el motor destino, su versión o
*MAX_STRING_SIZE* una elección deja de valer, se quita y un aviso dice cuál.

En una alternativa, `n` es una longitud que se toma de cada columna: `VARCHAR2(n CHAR)` para un `NVARCHAR` de SQL
Server de más de 2000 caracteres hacia Oracle (en línea en lugar de `NCLOB`; con caracteres de varios bytes puede no
caber) y, para un `ENUM` de MariaDB o MySQL, el texto del largo del valor más largo con `CHECK`, que solo admite los
valores del `ENUM` (por defecto, texto sin restricción).

**Tipo por columna** elige el tipo de columnas concretas (`TABLA.COLUMNA=TIPO`, separadas por «;») y gana a la
elección por tipo. Lo más cómodo es hacerlo desde el plan: la pestaña **Tipos elegibles** lista las columnas que
admiten otro tipo, con un selector cada una, y **Replanificar** lanza otro plan con los mismos parámetros y esos tipos
(el plan actual no cambia; hace falta el rol editor). Una FK hacia otra tabla del plan no se elige: toma el tipo de la
columna que referencia.

<a id="resultado"></a>

## Cómo leer el plan

- Contadores de tablas, sentencias y avisos por severidad. **ERROR** impide aplicar; **WARNING** e **INFO** avisan
  (tipos aproximados, nombres acortados…).
- **Resumen**: los avisos agrupados por conversión (o por código, como el de longitud hacia Oracle, que dice el tipo
  que tendría con `MAX_STRING_SIZE=EXTENDED`), con cuántos son, en cuántas tablas y sus alternativas. **Ver**
  abre *Avisos* filtrado por ese grupo.
- Lo que no se puede trasladar igual (índices parciales, `CHECK`, columnas calculadas, valores por defecto con
  funciones…) lleva un aviso por tabla con la lista de elementos. Un **índice único parcial** sin equivalente no se
  crea, y un **valor por defecto** sin equivalente se omite.
- **Avisos**: tabla con búsqueda, filtros por severidad y categoría y **CSV**.
- **Tablas**: lista con búsqueda y letra inicial; al elegir una, el tipo de cada columna en origen y destino y sus avisos.
- **Tipos elegibles** (si los hay): las columnas que admiten otro tipo destino y su selector, para replanificar. Lo
  elegido se conserva al buscar o pasar de página.
- **Script**: el script completo, que también se descarga con **Descargar script SQL**.

**Plan (Excel)**, en la cabecera, descarga el plan en un libro con filtros: resumen, tablas, columnas, avisos, vistas y
rutinas. Lleva todos los avisos y no lleva el script. Si el libro no se pudo generar, la pantalla lo dice y el plan vale
igual. Los planes anteriores a la 3.17.0 no lo tienen.

<a id="aplicar"></a>

## Aplicar en una base de datos destino

1. Elige la **conexión destino** (del motor del plan y no de solo lectura) y la **base de datos**. Sale la de la
   conexión; en Oracle no se elige, porque el destino es el usuario. Si no existe, **Crear base de datos…** la crea vacía
   y la deja elegida: pide el nombre, el charset y la collation, con las listas del servidor.
2. Lanza el **modo seco**. Comprueba, sin dejar cambios, que el destino no tiene esas tablas y que admite las tablas, los
   índices, las claves y las vistas. En MySQL, MariaDB y Oracle la **comprobación es parcial**: solo se revisan las reglas
   conocidas.
3. Con un modo seco correcto de la última hora **sobre esa misma base**, el **propietario** con el permiso *Aplicar DDL*
   pulsa **Aplicar**, elige qué hacer si algo falla, confirma y escribe el destino: el alias, o `alias/base` si la base
   no es la de la conexión.

El modo seco también dice:

- qué charset y collation llevarán las tablas y de dónde salen, y si ese charset no es Unicode;
- qué claves apuntan a **tablas que el destino no tiene**. Al aplicar, **No crear…** las deja fuera y guarda su SQL en
  `pendientes.sql`, para lanzarlo cuando existan;
- qué claves e índices de texto no caben con ese charset.

Con más de 10 elementos, cada lista del informe tiene búsqueda, orden, páginas y **CSV**.

**Comprobación (Excel)** descarga lo que encontró el modo seco, y **Resultado (Excel)**, lo que pasó al aplicar. Los dos
salen también si la ejecución falla o se cancela, siempre que haya algo que contar.

<a id="fallos"></a>

### Si falla una sentencia

Las sentencias se aplican una a una y no es atómico. Se elige al aplicar:

| Opción | Qué hace |
|---|---|
| **Deshacer** (elegida al abrir) | Sigue hasta el final para listar todos los fallos y después borra lo que creó esa ejecución |
| **Continuar** | Sigue con las demás y lista todos los fallos. Lo creado queda |
| **Parar** | Se detiene en el primer fallo. Lo anterior queda |

El informe lista cada fallo con su causa. **Consecuencia de la N** marca los que vienen de otro: arregla primero ese.
La tabla corta las sentencias largas; el **CSV** las lleva enteras.

<a id="borrar"></a>

## Borrar lo creado

Una aplicación fallida o cancelada que dejó algo en el destino ofrece **Comprobar qué se borraría**. Enseña la lista sin
tocar nada; desde ella, durante una hora, **Borrar…** pide escribir el destino y borra.

- Solo se borra lo que creó esa ejecución. La base de datos no se borra nunca.
- **Se queda**, con su motivo, una tabla con filas, una que ya no es como la creó el plan o una a la que apunta otra tabla.
- Cancelar una aplicación no borra nada por su cuenta.
- **Informe (Excel)** descarga la lista de lo que se borra y de lo que se queda, con su motivo.
