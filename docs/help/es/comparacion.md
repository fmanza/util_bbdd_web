# Comparación de esquemas

Compara dos conexiones (o dos schemas) y dice qué tablas, vistas y rutinas sobran, faltan o cambian. Solo lee las dos
conexiones; el script SQL se genera pero **no se ejecuta**. Se lanza desde la pestaña *Ejecuciones* del proyecto →
**Lanzar ejecución**.

<a id="source"></a>

## Origen (referencia)

La conexión y el schema que tomas como referencia: lo que «debería ser».

<a id="target"></a>

## Destino (se compara)

La conexión y el schema que comparas con el origen.

<a id="scope"></a>

## Qué se compara

Tablas y columnas, índices, claves foráneas, restricciones, comentarios, vistas y rutinas. Desmarcar lo que no interesa reduce el
ruido.

<a id="reports"></a>

## Informes

HTML, Excel, Word, Markdown y un **script SQL** que transformaría el destino para igualarlo al origen, en el dialecto
que elijas. El script incluye `DROP` de lo que sobra y deja comentado, con un aviso `⚠`, lo que no puede trasladar:
revísalo antes de aplicarlo a mano. **Idioma** elige el de los
informes (español o inglés); en el script SQL solo cambia el de los comentarios.

<a id="resultado"></a>

## Cómo leer el resultado

**Diferencias de esquema**: contadores de tablas *solo en origen* (faltan en el destino), *solo en destino* (sobran)
y *modificadas*; al pulsar uno se filtran las tres pestañas. En **Tablas**, **Vistas** y **Rutinas**, la lista (con
búsqueda y, con más de 40 nombres, letra inicial) y el detalle del objeto elegido: columnas, índices, claves y comentarios distintos, o la definición de una
vista o rutina lado a lado con las líneas distintas resaltadas.

**Elementos sin comparar**: lo que no se ha podido comparar y por qué. «Sin diferencias» no lo incluye.

**Informes de la comparación**: las descargas en la cabecera y el informe HTML dentro de la página. **Comparar con
otra ejecución** enseña en una tabla qué diferencias son nuevas, están resueltas o siguen entre dos comparaciones: los
contadores la filtran, y se puede buscar, ordenar y descargar en CSV.
