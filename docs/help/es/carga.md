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
(más rápida pero no atómica) y, al insertar, que la base de datos asigne los ids.

<a id="resultado"></a>

## Cómo leer la vista previa

Filas del fichero, filas en la tabla, cuántas se insertarán, actualizarán o borrarán, el plan paralelo, avisos y una
muestra del **SQL** que se ejecutaría. `preview.json` guarda todo para revisarlo.

Los avisos de **rendimiento** no impiden cargar: SQL Server con `pymssql` es mucho más lento que con `pyodbc`, y si no
marcaste la carga en paralelo dicen cuántos hilos usaría. Para ficheros grandes, mejor CSV que Excel.

<a id="cargar"></a>

## Cargar

El **propietario** con el permiso *Escribir datos* pulsa el botón de la operación, confirma, escribe el alias y el
número de filas afectadas. El resultado dice cuántas se aplicaron y cuántas se apartaron (`rechazos.csv`, con datos
de negocio). `carga.jsonl` es el registro de la carga: un evento JSON por línea.
