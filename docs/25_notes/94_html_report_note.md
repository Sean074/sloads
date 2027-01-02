# Design note 94: the technical report rendered as HTML, a reading copy (#545, tier L)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status:** AGREED 2027-01-02 by the owner, in chat: Q1 SVG, Q2 line styles and colours both, Q3 to Q5 as recommended, Q6 not in the book.

## Scope

The technical report exists only as LaTeX: `report.tex` in the issue package, compiled to
`report.pdf` by #544. This note adds a second rendering of the same document, one HTML file a
browser opens, searches and links through, as the sloads book and sprelim's reports are read. It is
a **reading copy**: the issued document stays the PDF compiled from the manifest-hashed
`report.tex`, and the HTML says so on its first line.

The report is already split for it. `oracle_sections.py` builds every section as neutral
`Section`, `Table`, `Figure` and `PlotData` objects (`content.py`) and writes no LaTeX;
`latex.py`, `plots_tex.py` and `oracle_latex.py` render them, and `app_shell/plots.py` is already a
peer renderer of `PlotData` (design note 60 D-60.1). The HTML is a third peer over the same
`OracleDocument`.

Assumptions of the existing code and which stop holding:

| Assumption | Holds? |
|---|---|
| A section's content is decided once, in `oracle_sections.py`, and a renderer only lays it out | Holds; the parity gate makes it hold for the HTML |
| The package's tables are `\input` from `data/*.tex` fragments (OR-23) | Holds for the PDF; the HTML renders the same `Table` rows directly, so the fragments are not read |
| The package is deterministic and exactly its manifest (G-OR-14, G-OR-16) | Holds; `report.html` is deterministic, so it gets a hashed row |
| Column widths and landscape pages are measured for A4 (`latex.py`) | Stops holding for the HTML, which reflows; a wide table scrolls within its frame |

Out of scope: any change to what the report says; the issue package's data files; an HTML form of
the sloads book (zensical builds it); sprelim adopting the stylesheet (its own repository); a
shared renderer library across the tool chain (the tools are linked by files only).

## Theory and conventions

No equation is added. Conventions relied on: `ORACLE_REPORT.md` §1 (the package), §2 (the
manifest), §5 (provenance), §6 (units and determinism); `SUMMARY_REPORT.md` §4.3 (a figure's line
style carries its meaning, so it survives greyscale); `CONVENTIONS.md` for units and signs, which the
document model already states and the renderer copies.

## Decisions

| # | Decision | Rationale |
|---|---|---|
| D-94.1 | `sloads/report/html.py` renders `Section`, `Table`, `Figure` and prose; `sloads/report/oracle_html.py` renders the title block, document control, signatures, provenance, limitations and the lists of tables and figures, one function for each of `oracle_latex.py`'s. Neither decides content. | A third peer over one model is D-60.1's pattern; a renderer that chooses content is a second owner. |
| D-94.2 | One self-contained file: the stylesheet and every figure inline, no script, no resource fetched. An `<a href>` goes only to an anchor in the same file; a URL the references list prints is text. | It opens offline, years later, from an archive, as the package does. |
| D-94.3 | Figures are inline SVG drawn from `PlotData` by a new `sloads/report/plots_svg.py`, honouring each series' line style, marker, closed region and equal-axis rule as `plots_tex.py` does. | Small, printable, and the same picture as the PDF; Plotly would add about 3.5 MB of script to every file (Q1). |
| D-94.4 | Tables render every row of the `Table` object, numeric columns right-aligned, the caption and note as the PDF has them. A table wider than the page scrolls inside its frame; no table is rotated. | The same rows the `.tex` fragments hold, with no second source. |
| D-94.5 | Section numbers, appendix letters and cross-references come from the numbering owner (`section_number`, `appendix_letter`, `section_ref`, `appendix_ref`); each heading gets an anchor id derived from its number, and each reference becomes a link. A contents list opens the file. | Links cannot disagree with the numbers when both come from one place. |
| D-94.6 | The first line is a banner: *Reading copy. The issued document is `report.pdf`, compiled from `report.tex`, whose SHA-256 is in `MANIFEST.txt`.* The analysis basis prints the input fingerprint and the build stamp exactly as the PDF does (#544), and the DRAFT mark and the signature block as the spec states them. | A reader holding either copy can match it to `build.json`; the HTML never claims to be the issue. |
| D-94.7 | **Build issue package** writes `report.html` beside `report.tex`, with its own hashed manifest row; the Report page offers it as a download. No separate button. | It is deterministic, so unlike the PDF it can be a manifest member with a hash (Q4). |
| D-94.8 | The stylesheet is one file, `sloads/report/report.css`, inlined at build. Light and dark by `prefers-color-scheme`; print rules hide the contents list and keep tables whole where they fit. Figures draw in `currentColor`, so a line style reads in both schemes. | One file is what a shared style can later replace (Q3). |
| D-94.9 | Units, escaping and number formatting are the document model's: the renderer escapes every string it is given with `html.escape` and formats nothing itself. | The strings are already formatted for the PDF; formatting twice is two owners. |

## Gates

No gate here asserts a physical effect: the note moves no load. The independent check (rule 2) is
the document model itself, which the PDF renders and the tests already hold to Reference 1.

| Gate | Statement | Expected numbers (tolerance) |
|---|---|---|
| G-94.1 | Structure parity: the sequence of section numbers and titles, table titles, figure titles and appendix letters in the HTML equals the `OracleDocument`'s, on `ga6_normal` and `atr42_300` | Equal sequences, none extra, none missing (exact) |
| G-94.2 | Cell parity: every table's cells, in order, equal the `Table` object's strings | Exact |
| G-94.3 | Figure geometry: a `PlotData` with one series from (0, 0) to (10, 5) on axes 0–10 and 0–5 maps to the SVG frame's corners; a closed series closes; an equal-axis figure keeps its aspect | Coordinates to 0.01 px |
| G-94.4 | Figure parity: each SVG carries its `PlotData`'s series count and legend labels | Exact |
| G-94.5 | Escaping: a project named `A<b> & "c"` renders as that text, and no tag is injected | Exact |
| G-94.6 | Determinism: two builds of one project and spec give byte-identical `report.html` (extends G-OR-16) | Byte-identical |
| G-94.7 | Self-contained: no `<script>`, no `<link>`, no `src=` to anything outside a `data:` URI, and every `href` starts with `#` | Zero violations |
| G-94.8 | Provenance: the banner is present; the printed fingerprint and build stamp equal `build.json`'s | Exact |
| G-94.9 | Manifest: `report.html` is listed with its SHA-256, and the both-ways rule (G-OR-14) holds | Exact |

## Questions

| # | Question | Recommendation |
|---|---|---|
| Q1 | Figures as static SVG, or Plotly (interactive, reusing the GUI's trace code, about 3.5 MB of script per file)? | SVG (D-94.3). |
| Q2 | Line styles only, as the PDF; or line styles plus the GUI's colours? | Both, as the GUI does: colour is added, never a substitute for the style. **Ruled: both.** |
| Q3 | Whose stylesheet? | sloads' own file now, with the sprelim palette and table style as its starting point; a companion sstandards issue (sstandards #23) proposes it as a vendored report style, so sprelim and the book can take the same file. |
| Q4 | `report.html` in the package with a hashed manifest row, or a download only? | In the package (D-94.7). |
| Q5 | Show the HTML inside the Report page as well as offering the download? | Download only in 0.13.1; an inline preview is a later convenience. |
| Q6 | Publish a rendered `ga6_normal` report in the book as the worked example? | Not in 0.13.1: the book is the guide and theory (P1 §10.6); a separate issue if wanted. **Ruled: not in the book.** |
