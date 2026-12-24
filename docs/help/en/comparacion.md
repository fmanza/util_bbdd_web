# Schema comparison

Compares two connections (or two schemas) and tells you which tables, views and routines are extra, missing or
changed. It only reads both connections; the SQL script is generated but **not executed**. It is launched from the
project's *Runs* tab → **Launch run**.

<a id="source"></a>

## Source (reference)

The connection and schema you take as the reference: what “should be”.

<a id="target"></a>

## Target (compared)

The connection and schema you compare with the source.

<a id="scope"></a>

## What is compared

Tables and columns, indexes, foreign keys, constraints, comments, views and routines. Unticking what does not matter reduces the
noise.

<a id="reports"></a>

## Reports

HTML, Excel, Word, Markdown and an **SQL script** that would transform the target to match the source, in the
dialect you choose. The script includes `DROP` statements for anything extra and leaves commented out, with a `⚠` note, whatever
it cannot carry over: review it before applying it manually.
**Language** chooses the reports' language (Spanish or English); in the SQL script it only changes the comments.

<a id="resultado"></a>

## How to read the result

**Schema differences**: counters of tables *only in source* (missing from the target), *only in target* (extra) and
*modified*; pressing one filters the three tabs. In **Tables**, **Views** and **Routines**, the list (with search and,
above 40 names, first letter) and
the detail of the chosen object: differing columns, indexes, keys and comments, or a view's or routine's definition
side by side with the differing lines highlighted.

**Items not compared**: what could not be compared and why. “No differences” does not cover it.

**Comparison reports**: the downloads in the header and the HTML report inside the page. **Compare with another run**
shows in one table which differences are new, resolved or persisting between two comparisons: the counters filter it, and
you can search, sort and download it as CSV.
