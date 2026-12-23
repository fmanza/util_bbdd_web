# Documentación de la base de datos

Genera el diccionario de datos de un schema en **Word**, **Excel**, **HTML** y/o **Markdown**: tablas, columnas,
claves, índices, vistas, rutinas y diagramas. Solo lee la conexión. Se lanza desde la pestaña
*Ejecuciones* del proyecto → **Lanzar ejecución**.

<a id="source"></a>

## Origen

La **conexión** (por su alias) y el **schema**; vacío = el de la conexión (en Oracle, el del usuario).

<a id="formats"></a>

## Formatos

Marca los que quieras. Word y Excel son documentos para leer o entregar; HTML es un sitio navegable con buscador;
Markdown es una carpeta con una página por objeto, publicable como sitio y pensada también para herramientas de IA.
**Idioma** elige el de los documentos (español o inglés).

<a id="extra"></a>

## Información adicional

Secciones extra sobre la base de datos: datos generales, almacenamiento, condiciones propias del motor y juego de
caracteres.

<a id="content"></a>

## Contenido

Qué secciones entran: tablas (columnas, claves, índices, restricciones CHECK, DDL), vistas, rutinas, triggers y
secuencias. Desmarcar lo que no necesitas acorta documentos y tiempo.

**Código de los triggers** está desmarcado porque puede contener lógica o valores sensibles. El documento termina con
**Qué no incluye este documento**, que cuenta los objetos del schema que no se detallan.

<a id="graphs"></a>

## Diagramas

Diagramas de relaciones dentro de los documentos: profundidad, dirección, qué columnas se dibujan y si con tipos.
Con «Relaciones en ángulo recto» desmarcado se dibujan curvas (útil si Graphviz falla).

<a id="word"></a>

## Word

Plantilla (del proyecto o global) y tablas por documento: con un schema grande, varios documentos más manejables.

<a id="excel"></a>

## Excel

Plantilla del libro (tema, encabezado y pie).

<a id="html"></a>

## HTML

Elementos por página de los índices del sitio.

<a id="markdown"></a>

## Markdown

Título del sitio, tope de niveles de los diagramas, mapa de trazabilidad y una documentación anterior con la que
comparar (genera una página de cambios).

<a id="filter"></a>

## Filtro de tablas

**Incluir** y **Excluir** con patrones (`MVG_*`, `TMP_*`…) para documentar un módulo. **Probar patrones** enseña qué
tablas entran antes de lanzar. La «frontera» son las tablas de fuera a las que apuntan claves foráneas.

<a id="resultado"></a>

## Cómo leer el resultado

Una **sección por formato**, plegadas al entrar: en su cabecera se ve cuántos ficheros hay, si se aplicó la plantilla,
un distintivo si tiene avisos y **Descargar ZIP** (y la descarga directa si hay un solo fichero). Al desplegar:

- **HTML**: el sitio dentro de la página; **Abrir en pestaña nueva** para verlo entero.
- **Markdown**: un visor con árbol de páginas, buscador, letra inicial y páginas; los enlaces entre páginas funcionan.
- **Word** y **Excel**: sus ficheros para descargar.
