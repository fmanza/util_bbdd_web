# Relationship graph

Draws with Graphviz the foreign keys around **one table** or, if you do not give one, **around every table with
relationships** (one graph per table). It only reads the connection. It is launched from the project's *Runs* tab → **Launch run**.

<a id="source"></a>

## Source

Connection, schema and **central table**. Empty = one graph per table with relationships: a large schema can mean
thousands of images and hours (the form warns you). To go faster, enter a table.

<a id="reach"></a>

## Reach

**Levels** of relationships followed, **direction** (tables it points to, tables pointing to it, or both) and **tables
per image**: if there are more, the graph is split into several pages.

<a id="appearance"></a>

## Appearance

Which columns are drawn (all, only those in relationships…), how many at most, whether with types, right angles and
the format (SVG, recommended, or PNG).

<a id="resultado"></a>

## How to read the result

The **Graphs** section lists the tables with a graph (search by name, 20 per page). Choosing one shows its images, one
per page, fitted to the width: **Zoom in**, **Zoom out** and **100 %** change the size and you scroll within the
frame; **Open in a new tab** shows it on its own. **Download ZIP** downloads them all.

If the run was cut short by time, the images generated until then are still here. The graph of every table also stops
if it goes 30 minutes without progress.
