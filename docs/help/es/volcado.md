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
**apartarlas** a `rechazos.csv`) y el idioma del informe Excel. Al apartarlas aparece **Rechazos máximos por tabla**:
cuántas filas puede apartar una tabla antes de que su carga falle; vacío = sin límite.

<a id="performance"></a>

## Rendimiento

Filas por lote, tablas en paralelo e índices durante la carga: desactivar los secundarios no únicos o también los
únicos y la PK (solo con el destino vaciado y «Fallar la tabla»: la unicidad no se comprueba hasta reconstruirlos).
«Rangos de PK en paralelo» en automático parte las tablas grandes hacia SQL Server; «Confirmar cada N lotes» acota la
transacción de cada tabla, que deja de ser atómica. «Recuento de filas» estimado toma las filas de la vista previa de
las estadísticas del motor, sin recorrer las tablas: la tabla las muestra con «≈» y pueden estar desfasadas; las tablas
sin estadísticas se cuentan igualmente.

<a id="resultado"></a>

## Cómo leer la vista previa

Contadores que filtran la lista: **Con incidencias**, **Sin tabla destino**, **En ciclo** y **Con filas en destino**
(con más de 50 tablas la lista empieza en *Con incidencias*). La lista (búsqueda, orden, 25 por página) enseña el orden
de carga, las filas en origen y destino y las notas de cada tabla: columnas que no se copian, columnas obligatorias
del destino sin dato en el origen (su carga fallará) y claves foráneas hacia tablas fuera del volcado. **CSV de lo
filtrado** y **CSV de todo** descargan el informe.

<a id="volcar"></a>

## Volcar

Con una vista previa correcta de la última hora, el **propietario** con el permiso *Escribir datos* pulsa **Volcar**,
confirma, escribe el alias del destino y, si vacía las tablas, «VACIAR». El **resultado** enseña por tabla el estado,
las filas antes y después, las apartadas y el error, con los mismos filtros y CSV, y el **Informe del volcado
(Excel)**. Si un volcado interrumpido dejó constraints desactivadas, el detalle ofrece **Restaurar constraints**.
