# Milestones after M6: draft map for HOW (for the Human)

Draft, 2026-11-27, from the Human's direction of 22:07–22:15 PT. Nothing here is recorded in `docs/HOW.md` yet. The sizes are the Agent's guesses, unchecked. Each milestone is meant to be about two days of work.

## The Human's direction
- Regroup the remaining work into sets of related features that each take a couple of days, including features with no milestone yet.
- Chromium runs in parallel in `mako-browser`, catching up to what WebKit has built.
- Markdown gets an editor too: a lane split into editor and preview, like Overleaf.
- A table viewer laid out like Excel: a grid, with a query bar where Excel's formula bar is. The queries are run by Arrow Flight / Flight SQL and GlueSQL, or similar.

## WebKit track (`browser`)

| # | Claim | Evidence | Depends on | Gates |
|---|---|---|---|---|
| W0 | M6 is closed: its doc review is recorded and `m6/merge` is merged to `main` | The review documents; the full suite on the merge | M6 | — |
| W1 | Terminal: drops onto it, checked like pastes; the middle-click route guarded; a terminal's link opens in a page; shell and font settings | Scenarios; Mac steps | W0 | G20, G22 |
| W2 | Sidebar and address field: where new lanes go; the queue; bookmarks as ruled; searching from the address field with autofill (D215) | Unit tests; scenarios | W0 | D43 to revisit, G31, G26 |
| W3 | Local files: frames judged as ruled; what local pages may reach; local search | Scenarios | W0 | G17 |
| W4 | Markdown viewer: a `.md` file opens as a rendered page | Scenarios; screenshots | W3 | Q-md-render |
| W5 | Markdown editor: an editor page and a live preview side by side in one lane, saving to the file | Scenarios: an edit shows in the preview; a save round-trips | W4 | Q-write (write access) |
| W6 | Table viewer: a new page kind with a grid like Excel's (column letters, row numbers, a selected cell) and a query bar where the formula bar is; it opens a local CSV, Parquet or JSON file, with Arrow in Rust and rows sent to the page as they are scrolled to | Unit tests of reading; scenarios: open, scroll, select a cell | W3 | Q-table-engine |
| W7 | Table queries: SQL typed in the query bar runs over the open tables (GlueSQL or similar) and fills the grid; errors show in the bar | Unit tests of queries; scenarios | W6 | — |
| W8 | Flight SQL: connect to an Arrow Flight SQL server, query it from the bar, show the results in the grid | A test server in the suite; scenarios | W7 | Q-flight-trust; C4 for credentials? |
| W9 | Branching history (D50) | Unit tests; scenarios | W2 | — |
| W10 | Signing: Developer ID and notarization; passkey sign-in works | A signed build passes Gatekeeper; the passkey step | — | The Human's Apple developer account |

Windows (today's M10) stays outside v1.

## Chromium track (`mako-browser`)

| # | Claim | Evidence | Depends on | Gates |
|---|---|---|---|---|
| C1 | A CEF (Alloy) window with our bar and one page, on the Mac | Build; a scenario or a Mac step | — | — |
| C2 | Lanes, the Sidebar and the split view, behaving as `browser`'s do | `browser`'s checks for them, used as the oracle | C1 | — |
| C3 | Trust, blocking and downloads | Scenarios | C2 | Q-cef-blocking |
| C4 | Dialogs, permission prompts (as ruled: ask every time while untrusted, remember per site while trusted) and saved passwords (G19) | Scenarios; Mac steps | C2 | G19 |
| C5 and on | Catch up with each W milestone as it lands | That milestone's checks in `browser`, used as the oracle | — | — |

## Open questions (gates), in the order needed
- **Q-share, closed (the Human, 2026-11-27 22:19 PT):** `browser` keeps progressing as it has been. `mako-browser` uses `browser` as an oracle: it reuses what it can where that's appropriate, but isn't bound to it. Rejected: one shared crate (A), copy then port by hand (B), one repo with the engine picked at build time (C).
- **Q-write:** the Markdown editor's write access. Which files may be written, and whether it saves as you type or on Save. Gates W5.
- **Q-md-render:** where Markdown is rendered (Rust or the page) and which flavour. Gates W4.
- **Q-table-engine:** where the table engine runs (Rust, rows sent to the page; or in the page). Gates W6–W8.
- **Q-flight-trust:** Flight SQL is a network connection outside a page (gRPC): which servers, local network or not, and where credentials live. Gates W8.
- **Q-cef-blocking:** CEF has no content blocker of its own, so how blocking works there. Gates C3.
- **G17, G20, G22, G31, G26:** existing gates, unchanged.

## A load concern
Two tracks double the review load. Grok writes both; Claude reviews both, narrowly. When tokens run low, one track waits.
