# W6 doc review drafts (approved by the Human 2026-12-04 21:01; amended by the rulings in ruling-changes-2026-12-04.md)

## WHY.md

1. **D228, rewritten in place: the table viewer reads with Apache Arrow (G37)**
   - **Question:** where does the table viewer's reading run, and on what?
   - **Decision** (the Human, 2026-11-28; changed 2026-12-01 19:20): files only (CSV, Parquet, JSON lines, Arrow IPC), read in Rust with Apache Arrow's readers (arrow-csv, -json, -ipc, parquet). Rows go to the page only as it scrolls; the data stays in Rust. The SQL engine for the query bar (W7) is an optional part, chosen when W7 is planned.
   - **Why:** W6's task 1 measured Polars at 91.5 MB added (63.7 MB at its minimum) against the 30 MB line the Human set; Arrow's readers add 15.0 MB with first screens in milliseconds (`tests/measure/polars.sh`, `w6/t1-polars` 36f40c8).
   - **Rejected:** Polars in the core (size); GlueSQL and DuckDB (embedded databases, not wanted); DuckDB as WebAssembly in the page (data through the page).
   - **Principles:** a lean core; Trust (data stays in Rust); One thing well.
   - **Reopen trigger:** W7's planning, for the SQL engine.

2. **New D232: which files open as a table, and how**
   - **Question:** which files open in the grid by themselves, and how does JSON get there?
   - **Decision** (the Human, 2026-12-04 08:01–08:09, option c): CSV, Parquet and Arrow open in the grid by every way in (typed `file:` address, drop on the launcher or address field, the drop card's picker, the Table card's picker, a local page's link). JSON is not opened as a table by itself: it opens as text, and **Open as Table** is in the View/☰ menu and the right-click menu, offered only on a local JSON page. The Table card's picker lists CSV, Parquet and Arrow, in any letter case.
   - **Not remembered over a restart** (the Human, 2026-12-04 20:15): a JSON page opened as a table reopens as text. Rejected: a saved `view` field (a format change) and an address marker.
   - **Why:** most JSON isn't a table (only JSON lines is); opening it in the grid showed an error where the browser used to show text.
   - **Rejected:** JSON opening in the grid by itself (as task 3 first built it).
   - **Principle:** Familiarity (a JSON file looks as it does in other browsers).

3. **D231 (from W4) gains:** a lane made from a link to a table file is checked again when it opens, as a Markdown lane is (also after a restart and when reopened, via the same marks); if its address can't be placed, it doesn't open.

## WHAT.md
- **A new section, "The table viewer":** the readers (Arrow), the 64 MB budget per read, rows read in windows of ≤10,000, an offset index every 1,024 rows; the grid page (`assets/table/table.html`): column letters with header names, row numbers, a selected cell, the query bar showing its value, virtual scrolling; closed messages `ready`, `rows`, `cell`; the file fixed from the page's own address; a reader thread per grid; shown inertly: control and bidi characters; bad bytes as U+FFFD in their field only; long values cut with a mark; the ways in, Open as Table for JSON, and the link re-check (what it catches: a name that now leads elsewhere; what it doesn't: a copy or hard link put under the same name).
- **The launcher:** add the Table card.
- **Maps:** mark "Table viewer" built (W6). The query bar's queries (W7) stay intended.
- **Crates table:** add arrow-csv, arrow-json, arrow-ipc, parquet (Apache-2.0).

## HOW.md
- **W6's row:** "Earned (the Human, 2026-12-05, delegated)" with "full suite at <SHA>: <SUITE>" and "Mac: <MAC>" placeholders.
- **Its claim:** "Arrow's readers" in place of "Polars"; JSON per D232.
- **Bugs and limits:** `.tsv` isn't read; other scripts' vowel signs can split where a long value is cut; inert marks (␇, ⟨U+202E⟩) aren't styled quieter than text; a swap between the link re-check and the open shows "couldn't be read", with no refusal notice (shared with Markdown); recurring flaky tests under the parallel suite (address-suggest, plain-http, markdown-table-links): a bug to fix, not to keep re-running.

## README.md
- **New bullet:** "**Look through data files.** Open a CSV, Parquet or Arrow file and Mako shows it as a grid you can scroll to the end of, however long it is. A JSON file opens as text, with Open as Table one click away."
- **The status line:** stages count +1.

## manual-check.md
- Steps 232–246 are in the branch.
