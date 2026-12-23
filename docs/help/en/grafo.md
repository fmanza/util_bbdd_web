# Relationship graph

Draws with Graphviz the foreign keys around **one table** or, if you do not give one, **around every table with
relationships** (one graph per table). It only reads the connection. It is launched from the project's *Runs* tab →
**Launch run**.

<a id="source"></a>

## Source

Connection, schema and **central table**. Empty = one graph per table with relationships: a large schema can mean
thousands of images and hours (the form warns you). To go faster, enter a table or filter the tables.

<a id="reach"></a>

## Reach

**Levels** of relationships followed, **direction** (tables it points to, tables pointing to it, or both) and **tables
per image**: if there are more, the graph is split into several pages.

<a id="filter"></a>

## Table filter

Without a central table, **Include** and **Exclude** choose with patterns which tables get a graph (`MVG_*` for a
module; `*_BAK, TMP_*` to leave out copies and temporary tables), as in documentation, migration and data dump.
Related tables left out are still drawn in the graphs of the matching ones, but do not get a graph of their own.
**Try patterns** counts the matching tables before launching: that is the maximum number of graphs, because tables
without relationships get none. It cannot be combined with a central table.

<a id="appearance"></a>

## Appearance

Which columns are drawn (all, only those in relationships…), how many at most, whether with types, right angles and
the format (SVG, recommended, or PNG).

<a id="resultado"></a>

## How to read the result

The **Graphs** section lists the tables with a graph (search by name, first letter, 20 per page). Choosing one shows its images, one
per page, fitted to the width: **Zoom in**, **Zoom out** and **100 %** change the size and you scroll within the
frame, and **Fit** fits it to the width again; **Open in a new tab** shows it on its own. **Download ZIP** downloads
them all.

If the run was cut short by time, the images generated until then are still here. The graph of every table also stops
if it goes 30 minutes without progress.
