# Milestone plan C2a: the Sidebar and lanes on Chromium

**Approved by the Human, 2026-11-28 09:43, with CD3 (a).** His rule for the track: the Sidebar looks and feels unchanged, and the app carries no code it doesn't use (task 2 follows CD4 in `claude/plans/C2b.md` once ruled).

Draft, 2026-11-28. This is the Chromium track, in `mako-browser`, branched from `main` once C1 and the port removal are merged. `browser` is the oracle (D213): reuse what fits, not bound to it.

**Milestone C2a:** the Chromium app has the Sidebar beside the page area, with its Open tab. The bar's Sidebar button shows and hides it. Lanes are listed as `browser` lists them, and the user can make a new lane, select a lane and close one. Only the selected lane is shown. Each page has its own Chromium view, and hidden lanes keep running. The lanes, the Sidebar's state and the window's frame are kept in `navigator.toml` over a restart, and a launch starts at the launcher with nothing loaded (D201). Split view, dividers, drags and sections are C2b.

## Decisions
- **Closed:**
  - D213 (the oracle);
  - CD1 (CEF Views owns the window);
  - CD2 (the message router for our pages);
  - D201 (launch at the launcher);
  - the debug-build principle (tests drive the app from outside).
- **CD3, closed (the Human, 2026-11-28 09:43): (a).** The Chromium app keeps its files in its own folder, `~/Library/Application Support/org.makobrowser.mako.chromium`, in the oracle's formats.

| Option | User | Developer |
|---|---|---|
| (a) **Its own data folder** (`Mako (Chromium)` beside `browser`'s), with the same file formats | The two apps never overwrite each other's lanes | The oracle's readers and writers are copied unchanged, so a later import is a file copy |
| (b) The same folder and files as `browser` | One set of lanes for both | Both apps would write the same files; a crash in one corrupts the other's; formats must stay in lockstep |
| (c) Its own folder and its own formats | — | Two formats to maintain; nothing reused |

**Recommend (a).** It keeps the apps apart while they develop at different speeds, and reuses the oracle's code and tests.

## Tasks
| # | Claim | Evidence | Depends on |
|---|---|---|---|
| 1 | **The model.** `browser`'s `Navigator` (lanes, pages, ids) and `navigator.toml` v5 reading and writing, with its unit tests, copied into `src/ui.rs`. Damaged files are kept aside as in the oracle. | The copied unit tests pass | CD3 |
| 2 | **The Sidebar view.** `browser`'s pane page (`assets/pane/`, Open tab only; History and Favorites drawn but inert), served on `app://`, in its own in-memory context, under the same rules as the bar (no devtools, own URL only, the message router, the closed message set, with the main-frame check C1's review asked for). | Unit tests of the pane messages; a launch log | 1 |
| 3 | **The layout.** The bar on top, the Sidebar on the left at 300 px (shown or hidden by the bar's button), the page area filling the rest. The minimum window size is 600 by 320. | A launch log of the views' bounds at two window sizes; a screenshot | 2 |
| 4 | **Lanes.** New makes a launcher lane at the top (D217). Selecting a lane shows its first page in the page area, with one Chromium view per page, created when first selected and kept running when hidden. Close Lane closes the selected lane. The bar follows the shown page. | A scripted check driven from outside (macOS accessibility: clicks and keys), plus the launch log's `load_end` lines | 3 |
| 5 | **Restart.** Lanes, the Sidebar's state and the window's frame are restored. Launch starts at the launcher, with nothing selected or loaded. | Two launches from a script; the file's contents; the log | 4 |
| 6 | **The C2a check:** the Human on the laptop. | His check | 1–5 |

**Not in C2a:** split view, dividers, drags, sections (C2b); trust and downloads (C3); the menus beyond what New, Close Lane and Quit need.

**Estimate (judgement, unchecked):** about two days.

## Accounting
- **Task 1** in its build (Grok, `c2a/t1-model`, loop job 55): copied lean (only what C2a uses, Clippy with dead code denied), new lanes at the top (D217), v5 without sections, zoom or older versions.
- **Task 1 earned** (`c2a/t1-model`): 22 unit tests, Clippy clean, a lean API.
- **Tasks 2–3 earned** (`c2a/t23-sidebar` `ff8af1f`, 42 turns after a resume): 26 tests, Clippy clean. The Sidebar's CSS and markup are byte-identical to the oracle's `assets/chrome/pane.html` (13,765 and 3,426 characters; the Agent's comparison); the script is trimmed from 2,110 lines to about 330. Queries are taken only from our own views' main frames. Launch (job 59): layout lines at 900×600 (bar 900×44; Sidebar 300 wide; page 600×528) and at the screen's largest; a screenshot shows the bar, the Sidebar's three tabs and "+ Section", and the page; ⌘Q gives an orderly shutdown.
- **Task 4 earned** (`c2a/t4-lanes`, 134 turns, 28 tests, Clippy clean). Launch (job 61, the data folder set aside and restored): ⌘T twice gives two launcher lanes, `lane new e2`, `lane new e4`, each `view created` once; a typed address navigates the selected lane's page (`load_end https://example.com/ 200`); ⌘W closes e3 and selects e2 again **without** creating its view again (kept alive); an orderly quit; `navigator.toml` v5 written. Not exercised: selecting by clicking a pill (task 5's check does it).
- **Task 5** queued (job 63, `c2a/t5-restart`), after the grokjob fix (job 62).
- **Task 5 earned** on the Mac mini (Apple Silicon): `c2a/t5b-pane` 2c20055 + `c2a/t5c-hidden` 03e2a4f (the check, written by Grok). Unit tests 29/0, Clippy clean (job 1). restart_check: lanes restored with nothing loaded until a pill is clicked (job 2); hidden Sidebar → `pane = false` → hidden after restart, 3 PASS (job 6). Next: task 6, the Human's check.
