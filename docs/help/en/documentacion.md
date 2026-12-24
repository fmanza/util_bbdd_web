# Database documentation

Generates the data dictionary of a schema in **Word**, **Excel**, **HTML** and/or **Markdown**: tables, columns, keys,
indexes, views, routines and diagrams. It only reads the connection. It is launched from the project's
*Runs* tab → **Launch run**.

<a id="source"></a>

## Source

The **connection** (by its alias) and the **schema**; empty = the connection's own (in Oracle, the user's).

<a id="formats"></a>

## Formats

Tick the ones you want. Word and Excel are documents to read or hand over; HTML is a browsable site with search;
Markdown is a folder with one page per object, publishable as a site and also designed for AI tools. **Language**
chooses the documents' language (Spanish or English).

<a id="extra"></a>

## Additional information

Extra sections about the database: general details, storage, engine-specific conditions and character set.

<a id="content"></a>

## Content

Which sections are included: tables (columns, keys, indexes, CHECK constraints, DDL), views, routines, triggers and
sequences. Unticking what you do not need shortens documents and time.

**Trigger code** is unticked because it can contain logic or sensitive values. The document ends with **What this document
does not include**, which counts the schema objects that are not detailed.

<a id="graphs"></a>

## Diagrams

Relationship diagrams inside the documents: depth, direction, which columns are drawn and whether with types. With
“Right-angled relationships” unticked, curves are drawn (useful if Graphviz fails).

<a id="word"></a>

## Word

Template (project or global) and tables per document: with a large schema, several more manageable documents.

<a id="excel"></a>

## Excel

Workbook template (theme, header and footer).

<a id="html"></a>

## HTML

Items per page in the site's indexes.

<a id="markdown"></a>

## Markdown

Site title, maximum diagram depth, traceability map and a previous documentation to compare with (it generates a
changes page).

<a id="filter"></a>

## Table filter

**Include** and **Exclude** with patterns (`MVG_*`, `TMP_*`…) to document a module. **Try patterns** shows which
tables are included before launching. The “boundary” is the tables outside the filter that foreign keys point to.

<a id="resultado"></a>

## How to read the result

One **section per format**, folded on entry: its header shows how many files there are, whether the template was
applied, a badge if it has warnings and **Download ZIP** (and the direct download if there is a single file). When
unfolded:

- **HTML**: the site inside the page; **Open in a new tab** to see it in full.
- **Markdown**: a viewer with a page tree, search, first letter and pages; links between pages work.
- **Word** and **Excel**: their files to download.
