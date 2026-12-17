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

- MariaDB/MySQL: *Charset* (`CHARACTER SET`), *Collation* (`COLLATE`), *Motor de almacenamiento* (por defecto
  `InnoDB`) y *Ancho de INT* (el ancho de los `INT` al venir de Oracle; por defecto 11, 0 = sin ancho).
- SQL Server: *Collation* por columna (vacío = la de la base de datos).
- PostgreSQL: *Schema destino* (el script empieza con `SET search_path`).
- Oracle: *Autoincrementales* (secuencia y trigger o `IDENTITY`).

<a id="general"></a>

## General

*Vistas*: qué hacer con su SQL. *Automático (motor destino)* (por defecto) lo reescribe al dialecto destino si el
servidor puede (tiene `sqlglot`) y, si no, lo copia tal cual; *Reescribir (exige sqlglot)* exige poder reescribirlo;
*Copiar sin cambios* no lo toca. Una vista que no se puede reescribir de forma fiable se copia sin reescribir, con
aviso. *NUMBER sin precisión*: el tipo destino para los `NUMBER` de Oracle sin precisión.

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
util_bbdd 6.0.0, `DATETIME(n)` con fracciones de segundo va a Oracle como `TIMESTAMP(n)` sin elegir nada.

<a id="resultado"></a>

## Cómo leer el plan

- Contadores de tablas, sentencias y avisos por severidad. **ERROR** impide aplicar; **WARNING** e **INFO** avisan
  (tipos aproximados, nombres acortados…).
- **Resumen**: los avisos agrupados por conversión, con cuántos son, en cuántas tablas y sus alternativas. **Ver**
  abre *Avisos* filtrado por ese grupo.
- **Avisos**: tabla con búsqueda, filtros por severidad y categoría y **CSV**.
- **Tablas**: lista con búsqueda; al elegir una, el tipo de cada columna en origen y destino y sus avisos.
- **Script**: el script completo, que también se descarga con **Descargar script SQL**.

<a id="aplicar"></a>

## Aplicar en una base de datos destino

1. Elige la conexión destino (del motor del plan y no de solo lectura) y lanza el **modo seco**: comprueba que el
   destino no tiene esas tablas y valida las vistas, sin dejar cambios.
2. Con un modo seco correcto de la última hora, el **propietario** con el permiso *Aplicar DDL* pulsa **Aplicar**,
   confirma y escribe el alias del destino.

Las sentencias se aplican una a una; si una falla, se para y el informe dice cuál. No es atómico: lo aplicado queda.
