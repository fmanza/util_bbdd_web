# Carga bulk

Inserta, actualiza o borra filas de una tabla a partir de un **CSV** o un **Excel**. Se hace en la pestaña *Carga* del
proyecto: primero una **vista previa** (no escribe), después la **carga**.

<a id="fichero"></a>

## Fichero y destino

Sube el fichero, elige la conexión destino, la tabla y la **operación** (insertar, actualizar o borrar). Asigna cada
columna del fichero a una de la tabla, o «(no cargar)». Para actualizar y borrar, la clave primaria debe venir en el
fichero.

<a id="opciones"></a>

## Opciones

Separador y codificación del CSV, hoja del Excel, qué hacer con las filas que el destino no admite, carga en paralelo
(más rápida pero no atómica) y, al insertar, que la base de datos asigne los ids o **desactivar los índices
secundarios** durante la carga (más rápido con tablas con índices; no se combina con la carga en paralelo).
**Comprobar el recuento del destino** (activado) cuenta la tabla antes y después para comprobar lo cargado; en tablas
de millones de filas cada recuento tarda segundos o minutos, y desactivarlo los evita.

<a id="resultado"></a>

## Cómo leer la vista previa

Filas del fichero, filas en la tabla, cuántas se insertarán, actualizarán o borrarán, el plan paralelo, avisos y una
muestra del **SQL** que se ejecutaría. `preview.json` guarda todo para revisarlo.

Los avisos de **rendimiento** no impiden cargar: SQL Server con `pymssql` es mucho más lento que con `pyodbc`, y si no
marcaste la carga en paralelo dicen cuántos hilos usaría. Al actualizar, avisan si irá **fila a fila** (falta un
privilegio para la tabla temporal, que puede conceder el administrador de la base de datos). Con los índices
desactivados, dicen cuántos y qué supone en ese motor: en PostgreSQL y SQL Server la tabla queda bloqueada mientras
dura; en Oracle, si la carga se corta por tiempo, `sql/reconstruir_indices.sql` los repara. Si contar la tabla destino
fue lento, lo dicen. Para ficheros grandes, mejor CSV que Excel, y un libro con solo la hoja que se carga: abrir un
Excel lee los textos de todas sus hojas.

<a id="cargar"></a>

## Cargar

El **propietario** con el permiso *Escribir datos* pulsa el botón de la operación, confirma, escribe el alias y el
número de filas afectadas y, si desactivas índices, acepta el cambio en la tabla. El resultado dice cuántas se aplicaron y cuántas se apartaron (`rechazos.csv`, con datos
de negocio). `carga.jsonl` es el registro de la carga: un evento JSON por línea.
