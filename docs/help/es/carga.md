# Carga bulk

Inserta, actualiza o borra filas de una tabla a partir de un **CSV** o un **Excel**. Se hace en la pestaña *Carga* del
proyecto: primero una **vista previa** (no escribe), después la **carga**.

<a id="fichero"></a>

## Fichero y destino

Sube el fichero, elige la conexión destino, la tabla y la **operación** (insertar, actualizar o borrar). Asigna cada
columna del fichero a una de la tabla, o «(no cargar)». Para actualizar y borrar, la clave primaria debe venir en el
fichero.

Si la cabecera repite un nombre, las columnas repetidas llevan un número (`nombre`, `nombre.1`) y un aviso lo dice:
comprueba qué columna de la tabla recibe cada una.

<a id="opciones"></a>

## Opciones

Separador y codificación del CSV, hoja del Excel, qué hacer con las filas que el destino no admite, carga en paralelo
(más rápida pero no atómica) y, al insertar, que la base de datos asigne los ids o **desactivar los índices
secundarios** durante la carga (más rápido con tablas con índices; también con la carga en paralelo).
**Comprobar el recuento del destino** (activado) cuenta la tabla antes y después para comprobar lo cargado; en tablas
de millones de filas cada recuento tarda segundos o minutos, y desactivarlo los evita.

**Guardar en UTC las fechas con zona** cambia lo que se guarda en una columna sin zona horaria: `10:00+02:00` pasa a ser
08:00 en vez de 10:00.

El tipo lo decide la columna de la tabla: en una de texto, `01234` y `NA` se guardan tal cual; en una numérica o de fecha,
`NA` es NULL. La celda vacía siempre es NULL. Escribe las fechas como `AAAA-MM-DD` y los decimales con punto.

Al insertar hay además:

- **Ajustar el contador de la clave primaria tras cargar** (activado): lleva la secuencia, `IDENTITY` o
  `AUTO_INCREMENT` al máximo de la tabla. Sin ello, si cargas ids propios, el siguiente alta puede repetir uno.
- **Conservar los valores de columnas identity** (solo PostgreSQL): inserta los valores del fichero en columnas
  `GENERATED ALWAYS AS IDENTITY`; sin esta opción, la vista previa lo da como error. No se combina con que la base de
  datos asigne los ids.

<a id="resultado"></a>

## Cómo leer la vista previa

Filas del fichero, filas en la tabla, cuántas se insertarán, actualizarán o borrarán, el plan paralelo, avisos y una
muestra del **SQL** que se ejecutaría. `preview.json` guarda todo para revisarlo.

Si hay **valores que no son del tipo de su columna**, la vista previa dice en qué columnas y en cuántas filas. Puedes
cargar, pero lo normal es que el destino los rechace.

Los avisos de **rendimiento** no impiden cargar: SQL Server con `pymssql` es mucho más lento que con `pyodbc`, y si no
marcaste la carga en paralelo dicen cuántos hilos usaría. Al actualizar, avisan si irá **fila a fila** (falta un
privilegio para la tabla temporal, que puede conceder el administrador de la base de datos). Con los índices
desactivados, dicen cuántos y qué supone en ese motor: en PostgreSQL y SQL Server la tabla queda bloqueada mientras
dura; en Oracle, si la carga se corta por tiempo, `sql/reconstruir_indices.sql` los repara. Si contar la tabla destino
fue lento, lo dicen. Para ficheros grandes, mejor CSV que Excel, y un libro con solo la hoja que se carga: abrir un
Excel lee los textos de todas sus hojas.

<a id="cargar"></a>

## Cargar

El **propietario** con el permiso *Escribir datos* pulsa el botón de la operación y, en la confirmación:

- marca «He revisado la vista previa y el SQL generado»;
- si la carga va en paralelo con varios hilos, marca que entiende que **no es atómica** (si una partición falla, las
  demás quedan);
- si desactivas índices, acepta el cambio en la tabla (DDL; la tabla puede quedar bloqueada mientras dura);
- escribe el alias de la conexión y, al actualizar o borrar, el número de filas afectadas.

El resultado dice cuántas se aplicaron y cuántas se apartaron (`rechazos.csv`, con datos de negocio). `carga.jsonl` es
el registro de la carga: un evento JSON por línea.
