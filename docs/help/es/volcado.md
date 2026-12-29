# Volcado de datos

Copia las **filas** de una conexión a otra con las tablas ya creadas en el destino, en el orden que exigen las claves
foráneas. Primero una **vista previa** (no escribe); desde ella, el **volcado**. Se lanza desde la pestaña
*Ejecuciones* del proyecto → **Lanzar ejecución**.

<a id="source"></a>

## Origen

Conexión y schema de donde se leen las filas.

<a id="target"></a>

## Destino

Conexión y schema donde se escriben (no puede ser de solo lectura para volcar).

<a id="filter"></a>

## Filtro de tablas

**Todas**, una **lista exacta** o **patrones** (Incluir/Excluir) con **Probar patrones**.

<a id="loadErrors"></a>

## Carga y errores

**Vaciar el destino antes de cargar** (si no, las filas se **añaden** y pueden duplicarse claves), ajustar las
secuencias de las claves primarias, qué hacer con las filas que el destino no admite (fallar la tabla o
**apartarlas** a `rechazos.csv`) y el idioma de los informes Excel (en pantalla, los avisos salen en el de la interfaz).
Al apartarlas aparece **Rechazos máximos por tabla**:
cuántas filas puede apartar una tabla antes de que su carga falle; vacío = sin límite.

**Lectura del origen** decide si las tablas se copian tal como estaban en un mismo momento:

- **Cada tabla en su momento** (por defecto): si otra aplicación escribe durante el volcado, una tabla puede llegar con
  datos más nuevos que otra, por ejemplo pedidos cuyo cliente no se copió.
- **Todas las tablas en el mismo momento** (lectura consistente): lo que se escriba después de empezar no se copia. No
  bloquea a quien escribe filas en el origen.

La lectura consistente tiene límites. Salvo en PostgreSQL, las tablas se leen de una en una, aunque pidas paralelo. No se
usa la copia en el servidor. En MySQL y MariaDB, las tablas que no son InnoDB quedan fuera y la vista previa las nombra.
En SQL Server, el administrador debe activar antes `ALLOW_SNAPSHOT_ISOLATION` en la base de origen. Si no se puede
garantizar, la vista previa falla y dice por qué, sin escribir nada. Si se pierde la conexión a mitad, las tablas que
faltan quedan en error.

<a id="performance"></a>

## Rendimiento

Filas por lote, tablas en paralelo e índices durante la carga: desactivar los secundarios no únicos o también los
únicos y la PK (solo con el destino vaciado y «Fallar la tabla»: la unicidad no se comprueba hasta reconstruirlos).
«Rangos de PK en paralelo» en automático parte las tablas grandes hacia SQL Server; «Confirmar cada N lotes» acota la
transacción de cada tabla, que deja de ser atómica. «Recuento de filas» estimado toma las filas de la vista previa de
las estadísticas del motor, sin recorrer las tablas: la tabla las muestra con «≈» y pueden estar desfasadas; las tablas
sin estadísticas se cuentan igualmente. «Copia en el servidor» en automático copia cada tabla con un `INSERT … SELECT`
dentro del servidor si se comprueba que origen y destino son el mismo (solo con «Fallar la tabla»; si no puede, carga
como siempre y el resultado dice por qué). Por defecto, desactivada; solo aparece con el mismo motor en los dos lados.
«MiB máximos por lote» reduce las filas de cada lote en tablas con LOB grandes para acotar la memoria.

<a id="data"></a>

## Datos y tipos

Opciones avanzadas sobre los valores. **Comprobar tipos**: *avisar en la vista previa* (por defecto) lista las
columnas que pueden no caber o perder datos; *fallar antes de escribir* hace fallar la vista previa y el volcado; *no
comprobar* no mira. **Medir el texto del origen** consulta la longitud real del texto de las columnas avisadas y quita
el aviso si caben. **Fechas con zona horaria**: como hasta ahora, en UTC o como texto ISO con desfase. **Cadenas
vacías** (solo destino Oracle, que las guarda como NULL): NULL, un espacio o fallar la tabla. **NaN en números**:
NULL, fallar la tabla o escribir NaN (PostgreSQL, Oracle `BINARY_DOUBLE`). **Fechas cero** (solo origen
MariaDB/MySQL): las rechaza el destino (como hasta ahora) o NULL. **Columnas de tipo no legible**: intentar leerlas
(como hasta ahora), omitirlas o leerlas como texto. **Columnas BFILE** (solo origen Oracle): la ruta como texto, el
contenido del fichero u omitirlas. Las opciones que no aplican a los motores elegidos no se muestran ni se envían.

<a id="resultado"></a>

## Cómo leer la vista previa

Contadores que filtran la lista: **Con incidencias**, **Sin tabla destino**, **En ciclo** y **Con filas en destino**
(con más de 50 tablas la lista empieza en *Con incidencias*). La lista (búsqueda, orden, 25 por página) enseña el orden
de carga, las filas en origen y destino y las notas de cada tabla: columnas que no se copian, columnas obligatorias
del destino sin dato en el origen (su carga fallará) y claves foráneas hacia tablas fuera del volcado. **CSV de lo
filtrado** y **CSV de todo** descargan el informe. El aviso **Tipos y datos** reúne lo que util_bbdd detecta al
planificar: columnas que pueden no caber, LOB que pasan a texto, zonas horarias que se pierden, tipos que no sabe leer
y cadenas vacías hacia Oracle (con más de 10 avisos, una tabla con búsqueda, filtro por tipo
de aviso y CSV). Si vas a vaciar el destino, **El
vaciado afecta a tablas que no se vuelcan** nombra las tablas hijas que quedan fuera: en MariaDB y MySQL sus filas
quedan huérfanas; en los demás motores el vaciado puede fallar. En MariaDB y MySQL, **El vaciado puede afectar a tablas
que no se ven** avisa de que el usuario de la conexión no ve todas las tablas del destino. Con la lectura consistente, el aviso **Lectura
consistente** dice si se pierde el paralelo y qué tablas quedan fuera; el resultado confirma que se aplicó.

**Vista previa (Excel)** descarga un libro con el resumen, el orden de carga, los avisos y las columnas sin
correspondencia. La hoja de avisos los lleva todos, también los que la pantalla enseña aparte. No lleva datos de las filas.

<a id="volcar"></a>

## Volcar

Con una vista previa correcta de la última hora, el **propietario** con el permiso *Escribir datos* pulsa **Volcar**,
confirma, escribe el alias del destino y, si vacía las tablas, «VACIAR». El **resultado** enseña por tabla el estado,
las filas antes y después, las apartadas, la **diferencia** con lo esperado y el error, con los mismos filtros y CSV, y el **Informe del volcado
(Excel)**. Una tabla que no se pudo vaciar queda en error y no se carga. Si la diferencia no es cero, los
datos están cargados, pero compáralos: otra aplicación pudo escribir a la vez. Si un volcado interrumpido dejó constraints desactivadas, el detalle ofrece **Restaurar constraints**.
