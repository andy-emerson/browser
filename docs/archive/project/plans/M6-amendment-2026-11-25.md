# M6 plan: amendment of 2026-11-25

Approved by the Human, 2026-11-25 10:52 ("Agree on adding all of that to M6, including a different keyboard shortcut"). Adds to `claude/plans/M6.md`; the first half's other tasks are merged on `m6/merge` (see `claude/reviews/M6-agent-decisions.md`).

| # | Claim | Evidence | Depends on |
|---|---|---|---|
| T33 | On the Mac, ⇧⌘] and ⇧⌘[ are Next and Previous lane, from anywhere including a terminal (menu keys reach the menu bar first); ⌃Tab unchanged | Mac key table test (`tests/mac_keys.rs`); Linux unchanged; a Mac step from a terminal | — |
| T34 | An Appearance setting: Light, Dark or follow the system; every page of ours follows it | Unit tests; scenarios per value; Mac step | — |
| T35 | Settings grouped under headings (General, Terminal, Trust, Block lists, Appearance) | Scenarios; a screenshot for the Human | T34 |
| T36 | Show History: History › Show History (⌘Y on the Mac; ☰ menu and Ctrl+H on Linux) opens a page of ours in a lane: visits by day, search by title and address, open, remove one or all | Unit tests; scenarios; Mac step | — |
| T37 | The launcher's lists stay short: Favorites and a Recent row each show a few items with "Show all" | Scenarios; screenshots | T36, the design question below |

**Open (the Human):** how the launcher keeps Favorites and Recent short, and whether Favorites gets a menu and a page of its own (asked 2026-11-25 10:52).

**Deferred by the Human:** the user agent fix (Gmail's "unsupported browser"), likely moot on Chromium.
