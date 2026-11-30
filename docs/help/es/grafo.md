# Grafo de relaciones

Dibuja con Graphviz las claves foráneas alrededor de **una tabla** o, si no indicas ninguna, **de todas las tablas con
relaciones** (un grafo por tabla). Solo lee la conexión. Se lanza desde la pestaña *Ejecuciones* del proyecto → **Lanzar ejecución**.

<a id="source"></a>

## Origen

Conexión, schema y **tabla central**. Vacía = un grafo por cada tabla con relaciones: en un schema grande pueden ser
miles de imágenes y horas (el formulario lo avisa). Para ir más rápido, indica una tabla.

<a id="reach"></a>

## Alcance

**Niveles** de relación que se siguen, **dirección** (tablas a las que apunta, que apuntan a ella, o ambas) y **tablas
por imagen**: si hay más, el grafo se reparte en varias páginas.

<a id="appearance"></a>

## Aspecto

Qué columnas se dibujan (todas, solo las de las relaciones…), cuántas como mucho, si con tipos, ángulos rectos y el
formato (SVG, recomendado, o PNG).

<a id="resultado"></a>

## Cómo leer el resultado

La sección **Grafos** lista las tablas con grafo (búsqueda por nombre, 20 por página). Al elegir una se ven sus
imágenes, una por página, ajustadas al ancho: **Acercar**, **Alejar** y **100 %** cambian el tamaño y se desplaza
dentro del marco; **Abrir en pestaña nueva** la enseña sola. **Descargar ZIP** baja todas.

Si la ejecución se cortó por tiempo, las imágenes generadas hasta entonces siguen aquí. El grafo de todas las tablas
se detiene además si pasa 30 minutos sin avanzar.
