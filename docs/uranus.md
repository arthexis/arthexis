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

Save explicitly to sessionStorage and recover after reloading the same tab. Export before closing. The .ipynb file uses
nbformat 4.4 with code, Markdown, outputs and per-cell input metadata.
Do not enter secrets. Export does not install a kernel, save a compiled
binary. Open accepts Uranus nbformat 4 JSON with string sources up to 4 MiB, 128 cells, 65536 bytes per source and 16384 bytes per input. All limits use UTF-8 bytes. Export offers a source-only copy if outputs push the serialized file over the limit. Saving in the tab omits outputs. It validates before replacement and ignores outputs and executable metadata. Nothing runs on import.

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
