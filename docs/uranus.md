# Uranus at /uranus

The notebook and /intercal share one [audited release mount](intercal.md)
and one browser runtime. There is no server kernel, account or program
upload. Each code cell is a complete program. One runs at a time in the same tab-local session as other cells.
The pinned engine and fixed plain profile scope one exact-source module slot.
Cell position and stdin do not affect compilation. Every invocation gets a
fresh WASI instance, input and output. Only the active cell receives the result.
Each successful run displays total time and reuse below the output. These
metrics stay out of exports. Errors, stop, timeout, pagehide and two idle
minutes discard the worker. Run all still stops on the first failure.
Editing code or input clears that cell's output. Markdown supports two
heading levels, bold and inline code. HTML is literal text.

## Programs and portable files

Code cells share IDs with the file list in both INTERCAL editors. The
built-in notebook links Romanos.i, Hola.i and Criba.i in lesson order.
New programs join the end of the notebook. Removing a cell detaches it
without deleting the local file. A notebook export includes its current
cells only. A file with unresolved physical edits is read-only in Uranus
and blocks batch execution until corrected in 1967.

The browser saves program names, code, unresolved rows, Markdown and cell
order together in intercal.programs.v1. The active ID is tab-local.
Legacy return drafts and saved uranus.v1 books are migrated on first use
when they do not conflict with a current document. A storage failure
shows a warning. Download before leaving. Do not enter secrets on a shared
device. Input, worker state and results are not autosaved. Export before
leaving to retain standard input. Borrar datos asks for confirmation and
clears only the editor records. A reset generation prevents stale tabs
from writing an earlier notebook back.

The canonical .uranus file is UTF-8 JSON with format "uranus", version 1
and ordered cells. Each cell has cell_type (markdown or code) and source
as a string. Code cells use a stable id, canonical .i name, optional
metadata.uranus.stdin and optional inert execution records. An unresolved
cell carries r80.base and r80.rows with empty source. Its base supplies
the layout for recovery and must never run as a fallback. Opening validates
before confirmation, replaces the shared document and ignores execution
results. Zero code cells is valid. No sample programs are inserted.

The previous Uranus nbformat 4 INTERCAL JSON with string sources is
accepted under .ipynb and .painb. No separate PAINB schema was found.
Missing identifiers and names are assigned on import. Limits are 4 MiB
per document, 128 cells, 64 KiB per source and 16 KiB per input, measured
in UTF-8. Oversized outputs can be omitted after confirmation. Test against
a local pair with scripts/check_programs.py and scripts/check_uranus.py.

Move cells with the up and down buttons. Run all uses visual order and stops on cancellation or the first failure. Ctrl or Command + Enter runs in place. Shift + Enter advances when a following cell exists. Interaction reference [Colab features](https://colab.research.google.com/notebooks/basic_features_overview.ipynb).

## Text and code

The opening is an abridged Spanish adaptation of the INTERCAL-72 branch
of chapter 1 of [The INTERCAL Programming Language Reference Manual](https://github.com/arthexis/c-intercal/blob/7b133f0c1918ff55163b91d327ccfc0d2398e60d/doc/intercal.mm).
That file identifies the edition distributed with C-INTERCAL 0.18, retains
the original 1973 Woods and Lyon copyright, and includes later Howell and
Raymond revisions. Its own header grants GPL-2.0-or-later. This grant is
specific to intercal.mm. The source in the paired kit has SHA-256
3b617e97ca52943079190d3223992f367ff43b41908517c209c3273e170c38d0.
The opening omits later conditional additions. Bold exercise prompts and
the three example programs are new. The editable adaptation, dated change
notice and source links are in uranus.js and the page footer.

Use the editor's local setup and run python scripts/check_uranus.py to
exercise the notebook in Chromium without requests outside loopback.

## Recover a deleted cell

Use **Deshacer eliminación** to restore the last deleted cell at its previous index, including stdin, output and diagnostics. Restoration never runs code. The page keeps one detached cell in memory until undo, another deletion, notebook replacement or reload. At 128 cells, insertion and undo are disabled. Export before closing the tab.
