# Runs

A **run** is an operation launched in a project. It runs in the background on the server.

<a id="lanzar"></a>

## Launch

In the project, *Runs → Launch run*. On the left you choose the operation (grouped by purpose); on the right, the form
in cards. The less common options are under **Advanced options**. The form footer summarises what it will do (for
example, “Only reads the connection”) and warns if something is sensitive. Its **maximum time** is shown below the
title.

The *Diagnostics* category has the *Prueba del motor de ejecuciones* operation (run engine test; operation names are
shown in Spanish): a simulated run that checks that the server processes runs. It does a number of *Steps* with a wait
(*Seconds per step*), can *Fail on purpose* to see how an error is shown and, if you choose a *Connection to test*,
tests it from the server. It generates sample artefacts (Markdown, HTML, SQL and SVG) and does not write to any
database.

<a id="estados"></a>

## States

| State | Means |
|---|---|
| Queued | Waiting for a free slot on the server |
| Running | Working: the bar and the message show the progress |
| Succeeded | Finished correctly |
| Failed | Finished with an error: the message explains why |
| Cancelled | Someone cancelled it |
| Purged | Its files were deleted (manually, by retention or by quota); the summary stays in the history |

<a id="detalle"></a>

## The run detail

From top to bottom: header with the actions, state and progress, who launched it and when, **Configuration** (folded:
the parameters it was launched with; “Only those differing from the current default” shows what is not the
default), the operation's **results** in foldable sections and the **artefacts**.

- **Relaunch** creates a new run with the same parameters.
- **Cancel** stops it; writes only stop between steps and you confirm first.
- **Download ZIP** downloads every file.
- **Purge** deletes the files to free space; the summary stays in the history.

<a id="artefactos"></a>

## Artefacts

The list shows the files with their type and size, and the preview of the chosen one: SQL and JSON with highlighting
and **Copy**, Markdown formatted, images and HTML in an isolated frame. What is already shown in a results section
(Word and Excel reports, graph images, the plan script, the dump report) is not repeated: it says how many there are
and where. `run.json` summarises the run and `run.log` is its log.

<a id="limites"></a>

## Maximum time

Each operation has a maximum time (documentation, graphs, comparison, data dump and bulk load, 6 h; the rest, 1 h, unless an administrator
changes it). If it is exceeded, the run stops, **keeps the generated files** and the message gives the last progress.
Narrow the scope (one table, a filter) or ask the administrator to raise the limit.
