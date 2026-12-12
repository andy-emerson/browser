# HOW

## Milestone map

An arrow from X to Y means Y depends on X. Dashed arrows are open decisions gating a milestone.

```mermaid
flowchart LR
  M1["M1 Foundation<br/>earned on Linux"] --> M2["M2 Terminal, menu pane and navigator<br/>earned on Linux"]
  M2 --> M3["M3 Lanes, split view and page isolation<br/>Working, earned on Linux"]
  M3 --> S["Simplify<br/>earned on Linux"]
  S --> M4["M4 Everyday: wrapper<br/>earned on Linux and macOS"]
  M4 --> M5["M5 Everyday: UI<br/>earned"]
  M5 --> M55["M5.5 Chromium probe<br/>answered"]
  M5 --> M6["M6 Everyday: Sidebar, favorites, Settings<br/>earned"]
  M6 --> W0["W0 Close M6<br/>done"]
  W0 --> W1["W1 Terminal<br/>earned"]
  W0 --> W2["W2 Sidebar and address field<br/>earned"]
  W0 --> W3["W3 Local files"]
  W0 --> W4["W4 Markdown viewer<br/>earned"]
  W4 --> W5["W5 Markdown editor<br/>earned"]
  W0 --> W6["W6 Table viewer<br/>earned"]
  W6 --> W7["W7 Sort and filter"]
  W7 --> TE["Table editing<br/>later"]
  W5 --> EXT["Extensions"]
  W2 --> W9["W9 Branching history"]
  W10["W10 Signing"]
  W0 --> W11["W11 Developer tools"]
  M4 --> M10["M10 Windows<br/>not v1"]

```

The Chromium track lives in `mako-browser`, with its own plans (C1 first). It uses this repository as its oracle (D213), so its milestones aren't on this map.

**Where things stand.**
- **Earned.** M1, M2, M3, Simplify and M4 are earned on Linux, ruled by the Human: M1 and M2 on 2026-11-08, M3 on 2026-11-09, Simplify on 2026-11-10 and M4 on 2026-11-19. M4 is also earned on macOS (2026-11-22), M5 on 2026-11-24, M6 on 2026-11-27, W2 on 2026-12-04 (delegated), W4 and W6 on 2026-12-05 (delegated), W5 on 2026-12-07, and W1 on 2026-12-11.
- **Next** (the Human, 2026-12-07 and 10). The demo, from `demo/w1-w7`, which combines W1 and W7; W7's review; Extensions alongside; W3 if time permits; W9–W11 after, in the Human's order. After the demo: G43; G44, how a web page's `file:` link question is shown; which local navigations ask (D262's reopen trigger); and the solve-loudly survey (Open work). The Chromium track runs in parallel.
- **The branch.** GitHub's `main` holds W5 (`ea88980`) and W1's and W7's planned decisions, D249–D259 (`09ae029`). W1 is on `w1/merge` with its documents, not merged; its code is `f85c465`'s. The demo build is `demo/w1-w7` (`a328700`). W7 is on its task branches.

**Working** is M3 (D55). The critical path is M1 → M2 → M3. After it come two tracks (D213; the Human, 2026-11-27): this repository's milestones, each about two days of work, grouped by related features; and the Chromium track, catching up.

**Ungated:** W3, W7, W9, W10, W11 and Table editing (W10 needs the Human's Apple developer account). Extensions waits on its design decisions, which come to the Human first; G42 gates only its full SQL engine part.

v1 is the version ready for public release: M4–M6, W1–W10 and Extensions (D83 as regrouped 2026-11-27; Extensions added by the Human, 2026-12-07: the ability to take optional parts is v1, each part added later once approved).

## Milestones

| ID | Claim | Evidence | Depends on | Gates | Status |
|---|---|---|---|---|---|
| M1 | One window shows a trusted chrome view and an untrusted content view.<br/>• **Navigation:** back, forward and reload/stop work. The address field shows the URL the engine reports, with the domain emphasized.<br/>• **Policy:** navigation and requests follow the request policy (D20), and the content rules are never looser than it (D60).<br/>• **Isolation:** the content view has no bridge. The chrome view refuses navigation away from its bundled page and ignores drops.<br/>• **Stores:** site data persists across relaunch in the platform's default store (D28; replaced at M3 by D46). The chrome view's store is never written to disk and shares nothing with the content view. | Unit tests of the request policy, content rules, navigation state, address display and message validator. A source check and a runtime probe that no content view has a bridge. Integration checks against a local test server, with stand-in public hosts. `docs/manual-check.md` (which replaced the per-milestone checks) on macOS and Linux. | — | — | **Earned on Linux.** macOS: not built or run at the time. Plan and accounting: `docs/archive/plans/M1.md`. |
| M2 | The terminal and the navigator.<br/>• **Terminal:** it runs the user's default shell in a PTY. Input, output, resizing and full-screen programs work.<br/>• **Pastes:** a paste never runs anything (D11, D36 as first recorded).<br/>• **Ending a terminal:** it behaves like closing a desktop terminal window (D53). A shell that ends by itself closes its entry, and an error end shows a notice.<br/>• **Pane:** the menu pane shows the page navigator. Entries run out of sight, close and delete as D29–D33 describe, and `navigator.toml` (D31) survives relaunch. A damaged file is set aside. | Unit tests of the paste check, the PTY, layout, the entry lifecycle and `navigator.toml`. Integration checks in bash and zsh. `docs/manual-check.md` on macOS and Linux. | M1 | — | **Earned on Linux.** macOS: not built or run at the time. Plan and accounting: `docs/archive/plans/M2.md`. |
| M3 | The claim in `docs/archive/plans/M3.md`:<br/>• **Navigator:** lanes of one or two pages, a selected lane, a focused view, dragging, closing and New (D37–D45).<br/>• **Stores:** a site-data store per page, in memory (D46).<br/>• **Saving:** `navigator.toml` version 2 (D44).<br/>• **Launch:** the empty view at launch (D54).<br/>• **Working:** the later milestones can be built on this model without rework. | The task evidence in the plan, the manual check on Linux and macOS, and a fresh reviewer's verdict on Working. | M2 | — | **Earned on Linux** (the Human, 2026-11-09). macOS: built and through the manual check, 2026-11-13 to 15. [Human to rule: earned on macOS, with the gaps listed?] |
| Simplify | The claim in `docs/archive/plans/Simplify.md`: the security code that repeats WebKit is gone (D20, D60); the local-network guard, plain HTTP on the local network, typed addresses and full screen work as D9 and D20 say; the code is in four parts (D62) in D63's style; the tangler's tests trimmed; D64, D65 and B12 done. | The milestone check in the plan. | M3 | — | **Earned on Linux**, ruled by the Human 2026-11-10 (at the milestone: suite 764/764, `cargo test` 199/199). Qualification: the rule "no platform code outside the wrapper" is reworded to cover `#[cfg(unix)]` (D49); the Unix-only terminal code sits in `src/wrapper/unix.md` (D71). macOS: built and through the manual check, 2026-11-13 to 15. [Human to rule: earned on macOS, with the gaps listed?] |
| M4 | **Everyday features, wrapper side**:<br/>• downloads, the Downloads button and its list;<br/>• the clipboard during the user's own action;<br/>• new pages as the link decides, and dialogs as the engine shows them;<br/>• drops and uploads;<br/>• New opens the launcher;<br/>• the trust switch;<br/>• ad and tracker blocking, self-updating;<br/>• pointer anchoring and the click guard;<br/>• on macOS, the link menu's download items.<br/>(The claim in `docs/archive/plans/M4.md`.) | The milestone check in `docs/archive/plans/M4.md`; M4's remaining Mac steps in M5's T11. | Simplify | — | **Earned on Linux** (2026-11-19: at `52746a6` the full suite 1,390 passed, 0 failed; `cargo test` 261). **Earned on macOS** (the Human, 2026-11-22): T11 ran steps 77a, 77b, 81, 111–112 (sleep) and 115, 116 and 129 on a Mac, all passing (`docs/archive/plans/M5-mac-sessions.md`). DX-P9 ruled: drop the third check. |
| M5 | **Everyday features, UI side**, in two parts, each approved as the boundary of consent (`docs/archive/plans/M5.md`, 2026-11-19; `docs/archive/plans/M5-part2.md`, 2026-11-22).<br/>**Part 1:**<br/>• the M4 code review's proposals;<br/>• our own anchoring (D158);<br/>• our own converter (D110);<br/>• notices out of the field (D141, D190);<br/>• New on the bar;<br/>• the macOS menu bar;<br/>• the link drop on the bar (D194);<br/>• pastes as D36 now reads;<br/>• our dialogs on Linux (D114);<br/>• the error pages (D174);<br/>• the rename to Mako (D165);<br/>• the known bugs (T19, T20, T22, T25);<br/>• M4's macOS checks.<br/>**Part 2:**<br/>• the active viewer shown (D176);<br/>• lanes of up to three (D177–D179), with the drag rebuilt on the pointer's events (D185);<br/>• the bar's layout and Home (D171, D169);<br/>• the downloads panel (D172);<br/>• the keys and opening behind (D166);<br/>• find, zoom and printing (D139);<br/>• trusted mode's store and history (D167, D168);<br/>• favicons (D170);<br/>• menus and settings on both systems (D180, D188).<br/>**From M5's code review:** R1 (D182), R2 (D183), R3 (D184), and the review's broken, vestigial and redundant findings.<br/>**From the Mac sessions of 2026-11-22 to 24:** full screen refused by taking the page out (D77, amended); a page's full screen in one stage on macOS (B67). | M5's check (`M5-part2.md`):<br/>• the full Linux suite passes;<br/>• `cargo test`, the source checks and Clippy pass;<br/>• the macOS build and `cargo test` pass on the Mac, and the manual check's new steps pass there;<br/>• a fresh reviewer finds nothing broken, unused or redundant that isn't recorded;<br/>• then this review phase. | M4 | — (G16, G28, G30 closed by D166, D167/D168, D173) | **Earned** (the Human, 2026-11-24). The macOS hand checks carried into M6 passed there (the Human, 2026-11-25 and 26). |
| M5.5 | **A probe of Chromium (CEF) as a second engine** (D187): P1–P8 answered with measurements on Linux and the Mac, judged by the criteria set in advance in `docs/archive/plans/M5.5-draft.md`. A second step, parity, only on a pass and the Human's go. | The probe report, `docs/archive/reviews/M5.5-probe.md`, and the probe's branch. | M5 | G32 (step 2 only) | **Answered.** The verdict is D213: Chromium on a track of its own. Not part of v1. |
| M6 | **Everyday features: the Sidebar, favorites and Settings** (`claude/plans/M6.md` and its two amendments, approved by the Human 2026-11-24 to 26): sections and `navigator.toml` v5 (D199, D200); launch at the launcher (D201); the way out of a terminal (D202); lane and Sidebar (D203); favorites, pages and lanes, in sections, `favorites.toml` v3 (D204); the launcher's cards (D205); Settings as a window, with Appearance and Trust settings (D206, D208); the Sidebar's History and Favorites tabs and Clear History (D207); Safari's user agent (D209); anchoring under floating boxes (D210); select on press and the drop preview (D211); the refused port's error page (D212). | The full Linux suite; `cargo test` and Clippy on Linux and the Mac; the Human's checks on the Mac. | M5 | — | **Earned** (the Human, 2026-11-27 23:20). Linux full suite at `8b7889b`: 3,977 passed, 11 failed, all in `keys-way-out`, which passed 4/4 alone (B71). Each later fix passed its touched scenarios: T46 684/0; T47 and T47b `launcher-pair` and `favorites` 49/0; T48 and T48b the same, 51/0. Mac (Intel, macOS 15.7): `cargo test` 594/0, Clippy clean. The Human's checks on the Mac passed, 2026-11-25 to 27. **Moved out:** T12–T14 (the refactor D186, permission prompts, saved passwords) to the Chromium track (D213). |
| W0 | **Close M6:** README updated; `m6/merge` merged to `main`. | README reviewed; the merge. | M6 | — | **Done** (2026-11-28: README approved; merged at the Human's request, `7c4573b`). |
| W1 | **Terminal** (`claude/plans/W1-W7-plans.md`, approved 2026-12-07): the Shell, Font and Font size settings, `settings.toml` version 4, an older file's missing required keys asked about (D250–D252, D267); drops onto a terminal, a file as its quoted path, a link as one quoted word, text through the paste check, a file or link refused for a shell Mako can't quote for (D221, D265, D266); middle-click paste through the paste check on Linux (D222); links in a terminal, OSC 8 and URLs in its text, ⌘/Ctrl-click to a new selected lane, the hover showing the real target, and a link to a file, this machine or the local network asking first (D249, D260, D261). Amended in build (the Human, 2026-12-08 and 09): a web page's `file:` link the user clicks, or opens behind, asks, Open opening it, remembered per site and file while trusted (D262–D264). | Unit tests; the scenarios `terminal-settings`, `launcher-shell`, `older-settings`, `terminal-drops`, `terminal-drops-sh`, `middle-click-paste`, `terminal-links` and `page-file-links` (with `-behind`, `-cases`, `-modifiers`, `-more`); the full Linux suite; Mac build, tests and Clippy (both builds); the Mac steps (`docs/manual-check.md`, 266–274). | W0 | — | **Earned** (the Human, 2026-12-11, once the drop step passed). Linux: full suite at f85c465: 4868 passed, 16 failed, in anchoring, load-failures, trust-switch-loads and notice-merge, each passing alone twice (B45), and drop-preview, failing on `main` too (B120); `cargo test` and Clippy: the writer's run at da1f524 (f85c465's code) passed in both builds, Clippy clean in both; the last recorded counts, a fresh reviewer's at ba6deee: 871 passed in both builds. Mac: job 94 at f85c465 builds, tests and Clippy (both) clean. By hand on the Mac: the Agent at 7934902 (2026-12-09), a terminal's OSC 8 hover, the local-network question and Dismiss, a public link opening, Shell and Font size; the Agent on the demo build (`demo/w1-w7` at a328700, Mac job 97 clean, 2026-12-11), the hover of an `https` and a `file:` link, ⌘-click opening the `https` one, ⌘-click on the `file:` one asking and Open opening it, and a web page's `file:` link asking and Open opening it, its question only in the right pane (B118, G44); the Human (2026-12-11 20:40), a file dropped onto a terminal becoming its quoted path (step 270). Unchecked on a Mac by hand: the rest of step 270 (text, a link, tcsh), modified clicks on a page's `file:` link, the Font list's families. |
| W2 | **The address field and new lanes:** searching with Brave from the address field (D215); the list under the field filtering what's saved, best fit first, with inline completion (D216); new lanes at the top (D217); lanes added without visiting, loading only when selected (D218); trust at launch as a setting, defaulting to as it was at quit (D227). Grown in build: the notice pane and bell (D229); settings v3 and its migration (D230); the address field's password, space and port-and-path rules, with a password typed before a host a member of the trust switch (D215 as refined). | Unit tests (the address-or-search rule, the ranking); scenarios (the list's keys, nothing sent out while typing, unloaded lanes); Mac steps (`docs/manual-check.md`, steps 247 on). | W0 | — | **Earned** (the Human, 2026-12-04, delegated). Linux: full suite at 5091ba0: 4114 passed, 12 failed, every failure in drop-preview and address-suggest, each passing alone twice (49/0, 21/0); cargo test 656 passed, Clippy clean with and without test-hooks. Mac: at a866b2e builds, tests and Clippy (both) pass (Apple Silicon, Rust 1.100); hands-on Mac steps for search, suggestions, ports, the notice pane and refusals checked by the Agent on 4efa3bc (before the password member); steps 258–260 unchecked by hand. |
| W3 | **Local files:** frames judged by their own address (D223); what local file pages may reach, kept (D88), with the Linux check D88 never had. Local search waits on G39. | Scenarios. | W0 | — | **Not started.** About two days (the Agent's estimate). |
| W4 | **Markdown viewer:** a `.md` file opens as a rendered page (D47), in GitHub's and comrak's forms (D225 as narrowed); the launcher gains a drop card, "Drop a file here to open it", outlined while a file is dragged over it, and opening the file picker when clicked. Grown in build: the viewer's own scheme, reach and one reader per view (D231); raw HTML cleaned to GitHub's kind of list (D225 as changed 2026-12-04); a lane made from a link checked again after a restart, `navigator.toml` version 6 (D231); a Markdown page's bar, its `file:` address with Reload. | Unit tests (`markdown.tests.md`; its timing tests run by hand); scenarios (W4's in `run.py`); Mac steps (`docs/manual-check.md`, 222–231 and 261–262). | W0 | — | **Earned** (the Human, 2026-12-05, delegated). Linux: full suite at 86420af: 4212 passed, 19 failed, every failure in downloads-panel, attacks, divider and reorder, each passing alone twice (64/0, 13/0, 41/0, 20/0); cargo test 732 passed, Clippy clean with and without test-hooks. Mac: at 86420af builds, tests and Clippy (both) pass (Apple Silicon, Rust 1.100), installed in Mako Debug.app; hands-on steps 222–229 checked by the Agent and the look (230) by the Human on 4efa3bc, before the raw-HTML allowlist and the bar fix; steps 231 (VoiceOver), 261 and 262 unchecked by hand. |
| W5 | **Markdown editor** (D226, D233–D241): a Markdown page's bar with Edit · Preview, Split and Download; a split with the editor left and a live preview right (D234, D238); one text per file, held in Rust (D236); files in as a Markdown page opens, out by download under their own name, the original never changed; closing, Reload, leaving and quitting with unsaved edits ask Download, Discard or Cancel (D240, D245–D248); New Markdown on the launcher opens an empty "Untitled" document. Amended in build (the Human, 2026-12-05): Settings in tabs (D242); Linux's ☰ menu as submenus (D243); the right pane, Notices and Downloads, with one bell (D244); Mako's own Quit on the Mac and Quit, Ctrl+Q, on Linux (D245, D246); leaving asks (D247). | The full Linux suite; Mac build, tests and Clippy (both builds); the Human's look; per task, the scenarios its change touches (plan: `claude/plans/W5.md`). | W4 | — | **Earned** (the Human, 2026-12-07). Linux: full suite at d26ab33: 4693 passed, 2 failed, both in `ui` and `keys` (they compared the bar's Navigate message as whole text), fixed in 2c70219 (those scenarios 37/0); at 40d633c, 4694 passed, 2 failed in `outside-drops` (B45). The full suite was not re-run at 8eb3217; after 2c70219 the code changed only in the Mac question box's wrapped heading (2f374c5), with a new Linux scenario, `markdown-unsaved-long-name`. Mac (Apple Silicon): build, tests and Clippy (both) pass at d26ab33 and at c8c13bf, installed in Mako Debug. The Human approved the look from the Agent's Mac screenshots (2026-12-07); the wrapped heading was seen on the Mac by hand with an 80-character name. No W5 steps are in `docs/manual-check.md`; unchecked on a Mac by hand: B115. |
| W6 | **Table viewer** (D228 as changed, D232): a page kind with a grid like a spreadsheet's and a query bar where the formula bar is, showing the selected cell's value; it opens a local CSV, Parquet or Arrow IPC file, read in Rust with Apache Arrow's readers, rows sent to the page only as it scrolls. JSON opens as text, with Open as Table for newline-delimited JSON. Grown in build: the Table card on the launcher; a lane made from a link to a table checked again when it opens, also after a restart (D231's marks); a local file page with no title titled by its file name; local pages' links as D88 now reads (a Markdown or table file anywhere; on macOS the click reported by the anchoring script through `makoGuard`, D184 as changed), opening behind as a click opens, and Markdown pages' links to `.md` and table files anywhere (D231, D232); refusal notices that say why. | Task 1's size measurement (`tests/measure/polars.sh`, `w6/t1-polars` `36f40c8`); unit tests (`table.tests.md`, `grid.tests.md`; the timing test run by hand); scenarios (W6's in `run.py`); Mac steps (`docs/manual-check.md`, 232–246 and 263–265). | W0 | — | **Earned** (the Human, 2026-12-05, delegated). Linux: full suite at 05aadb3: 4323 passed, 20 failed in load-failures, menu, pane-folders, drop-preview and reorder, each passing alone (drop-preview once 45/7 alone, then 50/0 four times; a flake seen in W2's suite too); cargo test 791 passed, Clippy clean with and without test-hooks; the later fixes (36627c9, cce972f) re-ran their scenarios (202/2 with open-behind's control clean alone 20/0; 83/0), not the full suite. Mac: at af24b80 builds, tests and Clippy (both) pass (Apple Silicon, Rust 1.100); the Agent's hands-on of steps 222–229 and 232–246 was on 4efa3bc, before the link rulings; the click report, behind-path checks and steps 263–265 are unchecked on a Mac. |
| W7 | **Sort and filter** (the Human, 2026-12-07; `claude/plans/W1-W7-plans.md`): sorting from the column headers, several headers making a multi-sort, and a filter typed in the query bar in SQL's WHERE syntax; a whole table read into memory when it fits, refused with a notice when it doesn't; the selected cell's row and column highlighted and a long value shown whole; saved queries. The query engine is a SQL subset of our own (`sqlparser` and Arrow's kernels), closing D228's reopen for the core. Not in W7: SELECT, joins, editing, a query kept over a restart. | A rerunnable measure script (sizes, memory per format); unit tests (the read, each type's sort, each filter form and its errors, `queries.toml`); scenarios (one header's three states, a two-column sort, filters, saved queries); the Human's look; Mac build, tests and Clippy, and the Mac steps. | W6 | — (task 6, saved queries' design, is a named stop) | **Planned** (the plan approved by the Human, 2026-12-07). Its decisions go to `WHY.md` in their own pass. |
| W9 | **Branching history** (D50). | Unit tests; scenarios. | W2 | — | **Not started.** About two days (the Agent's estimate). |
| W10 | **Signing:** Developer ID and notarization; passkey sign-in works. | A signed build passes Gatekeeper; the passkey step. | — | the Human's Apple developer account | **Not started.** About two days (the Agent's estimate). |
| W11 | **Developer tools** (D220): a Develop menu hidden until turned on in Settings; Inspect opens the engine's tools for web pages only, never Mako's own; then what a page stored against the trust switch, what the blocker stopped, per-lane disable cache and offline. | Scenarios (the menu hidden by default; Inspect refused on our pages); Mac steps. | W0 | — | **Not started.** |
| Extensions | **Optional parts** (a lean core): what an optional part of Mako is; the Extensions tab in Settings (D242) and its layout; adding, verifying, turning on and removing a part, with no part in it yet. Only parts the project has approved can be added (the Human, 2026-12-07); how a part is approved and checked is among its design decisions. Its later parts: full Pandoc (D225), a full SQL engine for the table viewer (G42) and drawing Mermaid (D225). | To be planned. | W5 (Settings' tabs) | its design decisions, to be put to the Human; G42 for the SQL engine part only | **Not started.** A milestone of its own (the Human, 2026-12-07), built alongside W1 and W7. |
| Table editing | **Editing a table:** UPDATE, INSERT and DELETE on an in-memory copy of the table, downloaded (the original never changed, as D226); then typing in cells. | To be planned. | W7 | — | **Later** (the Human, 2026-12-07). |
| M10 | **Windows:** what the window research doesn't fold into M4; Windows. | To be planned. | M4 | — | **Not started.** Not part of v1 (D89). |

## Earlier milestone numbers

Until 2026-11-10 the plan used other numbers after M3. The Human renumbered them (the plans and the reviews before that date use the old ones):

| Old | What it was | Now |
|---|---|---|
| M4 | Secrets manager | Passwords in M6 |
| M5 | App essentials | M4 (downloads, upload, clipboard, drag and drop); permission prompts in M6 |
| M6 | History | Removed (D50); trusted history built in M5 (D168) |
| M7 | Pop-up prompts | M4 (the view); the banner dropped (D109) |
| M8 | Collapsible navigation bar | Dropped (D16) |
| M9 | Navigator folders | M8 |
| M10 | Keyboard shortcuts | M5 |

On 2026-11-27 the Human regrouped the milestones after M6: M7 (terminal) is W1, M8 (navigator) is W2, M9 (local content) is W3–W5, and the table viewer (W6–W8) is new; the Chromium work is its own track in `mako-browser` (D213).

## Open decisions (gates)

| ID | Question | Gates | Source |
|---|---|---|---|
| G40 | Databases in the table viewer: through ADBC, with a driver downloaded the first time a kind of database is used (not shipped), sign-ins kept with saved passwords, and results as one more table in the same grid. The Human is fine with the idea; revisit now the table viewer is built (2026-11-28 11:19). To check then: licences, signing of downloaded drivers, sizes (`claude/research/polars-databases.md`). | A databases milestone, after W7 | W6–W7 planning |
| G41 | Charts in the table viewer: a Chart toggle beside the grid drawing the current table or query result as a bar, line, scatter or histogram chart. Options: a small chart script in our own grid page (uPlot); drawn in Rust as SVG (`plotters`); a full charting library. The Human likes the idea and isn't ready to decide (2026-11-28 11:42). | A charts milestone after W7 | W6 planning |
| G42 | The full SQL engine as an optional part: DataFusion or Polars. Measured on `main` 529e22e, stripped release: DataFusion 56 with only `sql` +108.0 MB; Polars at its minimum +63.7 MB (W6). The Human decides after a comparison (2026-12-07). | Extensions' SQL engine part (not the Extensions feature) | W7 planning |
| G43 | An older Mako reading a newer `settings.toml` (a version it doesn't know). Options: (a) as now, every setting at its default, launching untrusted, the file set aside at the next change; (b) read the keys it knows, never write the file, and say in a notice that a newer Mako made it [the Agent's recommendation]; (c) read the keys it knows, and keep the unknown ones when it writes. Deferred by the Human until after the demo (2026-12-09 22:44); the demo's combined build doesn't meet it. | Nothing before the demo; any build that adds a settings version, once a person may run it beside an older one | W1 review |
| G44 | How a web page's `file:` link question is shown. Options: (a) in the right pane only, the bell counting it, as now; (b) a box in the page with no Open, its "Review…" button going to the question in the pane [the Agent's recommendation]; (c) a box in the page with a hardened Open (its rules re-armed when the box is revealed or moved, real pointer motion only). A box with Open was built and taken out before merging (the Human, 2026-12-11 ~22:55: "Remove the pop up and revisit after the demo"): three review rounds found a page could get Open answered, by Return or a key's repeat, by pacing the user with a page's alert, or by moving or revealing the box under a resting pointer. Revisit after the demo. | B118 | W1 review |
| G39 | Local search: what it means (file names and contents from the address field, Spotlight on the Mac; search within opened local folders; or nothing beyond D216's filter). Deferred by the Human until D216 is built and the options reconsidered (2026-11-28 09:21). | Local search (not yet in a milestone) | W3's planning |

**Closed gates:**
- **Closed for W6 and W7:** G37 (the table engine) by D228, 2026-11-28, changed 2026-12-01 (Arrow's readers; the SQL engine is W7's), and for W7 by the Human, 2026-12-07 (a SQL subset of our own in the core; a full engine later as an optional part, G42); G38 dropped with W8 (Flight SQL), which waits until databases are wanted.
- **Closed for W4 and W5:** G35 (Markdown) by D225 and G36 (the editor) by D226, 2026-11-28.
- **Closed for W1–W3:** G20 (drops onto the terminal) by D221, G22 (middle-click into the terminal) by D222, G17 (frames) by D223 and G31 (bookmarks) by D219, 2026-11-28.
- **Closed in M6:** G15 (folders) by D199; G33 (a way out of a terminal) by D202; G32 (Chromium) by D213; G19 (passwords) moved to the Chromium track by D213; G26 folded into G31 and G27 (lean on wry) closed as overtaken by D213 (the Human, 2026-11-27); G34 (Settings on the bar) by D198, 2026-11-24, with the window's minimum width 600 px.
- **Closed in M5:**
  - G16 (which keys) by D166, 2026-11-22;
  - G28 (what the trust switch governs) by D167, D168 and D182, 2026-11-22 and 23;
  - G30 (no system bus) by D173, 2026-11-22;
  - G25 (the licence) by D161, 2026-11-21, with the binary's licence notices left as open work below;
  - G29 (the name) by D165, 2026-11-22, with the trademark check left as open work below.
- **Closed earlier:**
  - G23 by D157;
  - G24 (the engine) by D93;
  - G2 by D96, G9 by D94 and G13 by D95;
  - G6 by D55, G18 by D56 and G21 by D66.
- **Withdrawn:** G14 (clearing a site's data) no longer applies under D46. [Human to rule: confirm G14 is withdrawn.] Clear Browsing Data… (D180) now covers trusted pages.

## Assumptions

| ID | Assumption | Status |
|---|---|---|
| A1 | wry can host several child web views in one window, each positioned and resized independently. | Holds on both, with platform code (lanes of three on Linux; on the Mac, checked by hand 2026-11-23). |
| A3 | Our own views can use a store never written to disk, and every untrusted content view its own in-memory store. | Linux: holds (the `bridge-stores`, `page-stores` and `untrusted-store-freed` scenarios; wry makes a new ephemeral context per incognito view, read in its source). macOS: step 51 found no site data on disk (2026-11-21). Whether WebKit frees an untrusted store at once is unchecked (B79). |
| A4 | A paste can be inspected and changed before any text reaches the PTY. | Linux: holds (the page catches the paste event first). macOS: steps 75–78 pass (2026-11-21). Linux's middle-click selection goes through the paste check (D222; the `middle-click-paste` scenario, under Xvfb). Input-method composition, and the middle-click on a real desktop, are unchecked. |
| A5 | wry and WebKit show the system file picker for a page's file input. | Holds on both (the `upload` scenario; Mac step 157, 2026-11-22). |
| A6 | wry's new-window handler reports the requested URL and lets the browser block it. | Holds on both (Mac step 70, 2026-11-21; step 69, after F1's fix, 2026-11-22). |
| A7 | A window-level shortcut can be caught before a focused content or terminal view receives it. | Linux: holds (the `keys`, `keys-terminal` and `keys-click-terminal` scenarios). macOS: by design the menu takes every ⌘ command key first. That is built and tested in `cargo test`, but unchecked on screen (steps 208–219). |
| A9 | wry's download hooks let Rust choose where each download is saved. | Holds on both (the `downloads` scenarios; Mac steps 91–98). |
| A10 | Refusing subresources needs WebKit content-blocking rules, which wry doesn't expose. | Holds: platform code compiles the rules, checked on both (Mac steps 182–192). |

## Bugs and known risks

Open entries only. The closed line follows the table.

| ID | Bug or risk | Found |
|---|---|---|
| B1 | A public page framed inside a local app is judged as part of that app, so it can reach the local machine, and since Simplify the whole local network. Accepted for now; decision G17. | M1 build; widened in Simplify |
| B2 | A page that navigates many times a second can cancel the user's own navigation inside WebKit. Nothing disallowed is reached. | M1 build |
| B3 | macOS judges navigations without redirect information, so a public frame in a local app might block that app's links until its next page loads. From reading the code. Not seen at Mac step 58 (2026-11-21). [Human to rule: close as not seen, or keep as a risk by reading.] | M1 build |
| B4 | Known risk (D20): a public name that points at a local address isn't treated as local, because the local-network guard judges addresses by their form. Accepted (2026-11-19). | M1 build |
| B5 | The paste guard uses a list of characters, so unassigned code points aren't caught (they are now removed, not refused, D36). | M2 build |
| B6 | A program that ignores hangup keeps the terminal's waiting thread and file open until it ends. | M2 build |
| B8 | If WebKit never answers the content-rule compile, the launch waits forever with an empty window (accepted by D57). | Review |
| B9 | On macOS there's no failed-load hook for the user mark, so it lasts until commit, stop or use. If the engine never commits a navigation the user started, the next commit counts as theirs: at most one extra save per user action. [to confirm: macOS now reports failed loads to the front piece (`report_failure`); whether the mark uses it is unchecked.] | Review |
| B10 | A crash, or a signal before `main` runs, loses page-made changes since the last save; a visit waiting for its title is lost too. | Review |
| B13 | macOS: the terminal's wait uses `select`, limited to 1,024 file descriptors (`unix.md`). Step 86 not yet run. | Review |
| B20 | Known risk (D20, D66): in full screen a page can draw a fake address bar. Accepted (2026-11-19). | Planning |
| B24 | Seen once in three runs: in `fullscreen` keep mode, the browser didn't exit in time. T19 part A changed the harness's exit to a key; whether the cause was found is [to confirm]. | Simplify cleanup |
| B27 | Flake, seen once: `shell-end` failed 4 checks, then passed. Not investigated, and not seen since in the records read. | Simplify cleanup |
| B29 | Race, unverified: if the user selects another lane while a page's full-screen request is granted but not yet handled, the window can be full screen with that page off screen. It stays open (WebKit's own full-screen state when interrupted; the work in progress is kept, 2026-11-21). | Simplify cleanup |
| B30 | Likely, unverified: closing a page that is full screen calls `set_fullscreen(None)` on the main window, which on macOS may take the main window out of a full screen the user chose. Step 66 not run. | Documentation pass |
| B31 | macOS: Tab doesn't leave the focused page in the check, but nothing of ours holds it there (step 35). | Documentation pass |
| B32 | The library doesn't compile for Windows: `viewer::Pty` holds `PtyClosing`, which exists only under `#[cfg(unix)]`. No Windows compile is run (D49). | Simplify |
| B34 | Linux: WebKitGTK leaves full screen on `f` or `F` before the page sees the key. Accepted as the engine's way (the Human, 2026-11-19). | Documentation pass |
| B35 | Test gap, unverified since: changing `rsplit_once('@')` to `split_once('@')` in `typed_host` isn't caught by any unit test. | Simplify |
| B45 | Flaky under load, the family of load flakes. Most races found were fixed in M5 (T19 parts A and C, T22). The parallel runner shows load still matters: at 4 workers on a 2-core machine, 3 of 4 subset runs failed checks that pass serially, and at 2 none did. Seen failing in W2's full runs: `reorder`, `address-suggest`, `outside-drops` (drag controls, the iframe order), `downloads-panel` (full screen before the panel), `load-failures` (a bad certificate reported as cancelled), `drag-ends` (cancel, as B90), `terminal-ready-panel`. In the full run at `763cfc3`, every failure was in `downloads-panel`, `reorder` and `address-suggest`, each of which passed alone twice. Recurring in W6's parallel runs: `address-suggest`, `plain-http` and `markdown-table-links`. Seen under `--jobs 2` in W5's runs: `outside-drops` (the only failure in the full run at 40d633c), `markdown-doc-pruned` (in its setup), `markdown-unsaved-leave-more` (its second run), `drop-preview` and `typed-password`. In W1's full run at f85c465: `anchoring` (the 10,000-paragraph timing, B91), `load-failures` (a bad certificate), `trust-switch-loads` (B97) and `notice-merge`, each passing alone twice. Recorded at W6's review (approved by the Human) as a bug to fix, not to keep re-running. | M4 build; W2; W6; W5; W1 |
| B48 | Known gap in scroll anchoring, in simulation only: a deliberately hostile page can leave the user's wheel or key turn open by cancelling its scroll after the script has looked, then later scroll something under the still pointer and have it learned. Accepted for M4 (the Human). | M4 T15 review |
| B50 | macOS: a paused or interrupted download can't be resumed after a trust flip, because WebKit resumes through a view and a flip ends every web page's view. Its entry is then never freed. Accepted (the Human, 2026-11-17). | M4 T17 review |
| B60 | macOS, unchecked: NTLM and Negotiate sign-ins may get no box. Step 137 unchecked (no server at hand). | Code review part 3 |
| B62 | macOS, low: a page's own `window.open` racing the menu's Download item could have its request taken as the download (judged by D20 first). Accepted as a known limit (Q28). | Review of D160's code |
| B64 | macOS, not seen: a resumed download might be listed "Failed" if WebKit counts its bytes from a different start. It can't be forced by hand. | Review of `807f4f0` |
| B70 | Linux, under Xvfb: the ☰ menu draws only its top strip over a web page. Unchecked on a real display. | M5 review fixes, 2026-11-23 |
| B71 | Flake: `keys-way-out` failed 11 checks in one full suite run (`8b7889b`, `--jobs 2`) and passed 4/4 alone. Not investigated. | M5 review fixes, 2026-11-23; named in M6 |
| B72 | macOS (Q33): after a trust flip a page ends only when its view is freed (about 60 ms on the Mac). How many of its requests leave in that moment isn't counted. | M5 T19C, Mac 2026-11-22 |
| B73 | macOS: the widget guard (D184) isn't built (`guard_presses` is empty). So a page that calls `document.open()` and at once adds its own listener can see a still click before the script's guard is back. | M5 T3 review (Q37) |
| B74 | Converter, low: a `$document` block also blocks the site inside other pages' frames, wider than the filter means (no `load-context`). Unprobed; to fix or to record as a decision. | M5 code review |
| B75 | Linux, unverified: a pop-up's `makoGuard` messages may reach its opener's guard, as WebKitGTK routes a pop-up's rules through its opener. One probe settles it (D184's reopen trigger). | M5 code review |
| B76 | macOS (O11): the page under a dialog isn't redrawn at a new size until the dialog is answered. Likely WebKit's (the page's process waits on the dialog); unchecked against Safari. | Mac step 112, 2026-11-22 |
| B78 | Linux: after Clear cookies, WebKitGTK's own session copy of a trusted HTTP sign-in lasts until quit, because there is no public call to clear it. Trusted views made after the clear are still answered (the `clear-data` scenario checks it as it is). Ruled: follow the engine (D188, option C). | M5 T6 review |
| B79 | macOS, unchecked: whether WebKit frees an untrusted website-data store when its last view closes, or keeps it a while, so that a kept untrusted sign-in stays answerable to a view on it (D182). | M5 review fixes |
| B80 | Terminal, unruled: just after a shell turns bracketed paste off, a paste's markers can reach a program (D36's reopen trigger). | M5 T23 |
| B81 | Engine behaviour: a FIFO typed or dropped as a `file:` address hangs in WebKit's network process. Stop ends the load. Followed as the engine's (2026-11-21). | M5 Q10 review |
| B82 | macOS input, seen only by computer use: F2, the first pointer event after entering a page from outside isn't learned, so the first click is held (the harness can check one synthetic move); O10, the first click on an inactive window doesn't focus the field. (O12, two launchers from one click on New, was not reproduced on 2026-11-22 night.) | Mac sessions 2026-11-21 and 22 |
| B84 | Pane drag on the Mac: the Human's report of a left move going wrong. Its cause, possibly the drag image's offset, was not shown. The pointer-event rebuild (D185) replaced the code (`8f3f08b`); it builds on the Mac (request 74) and is unchecked there by hand. | Mac 2026-11-23 |
| B85 | Find: three things aren't checked by any test, only by manual-check steps 204–207: that Next and Previous move the page's selection (WebKit puts the old caret back under load), the other matches' highlights (they don't draw under Xvfb), and the two print guards. Unexplained, not reproduced in 20 later runs: one parallel run where the bar never said "3 matches". | M5 T5 |
| B86 | macOS (T9a's limits): the popup's ended web process isn't heard (wry's delegate), and a popup page that never answers stays off the window until a press outside. | M5 T9a |
| B87 | Converter, low: `$match-case` page exceptions' top-page case isn't written (WebKit has `top-url-filter-is-case-sensitive`). Adblock Plus's order-dependent `$~type,type` isn't handled. IPv6 site names are dropped (EasyPrivacy's `~[::1]`). A `$document` page exception holds only until the next load and doesn't undo the page's own requests. The regex self-test checks matches, not coverage. | M5 T21, T24 |
| B88 | Harness: the integration harness has machine-bound defaults (`CERT_DIR`, the slot paths under `/home/claude`). The browser's logs are deleted even on a failed run, so a rare failure can't be diagnosed afterwards [to confirm against `--jobs`' artifacts]. | M5 code review; T5 |
| B89 | A trusted page opened offline loses its kept icon. | M5 T8 |
| B90 | Flake: a pane drag's end can be taken as a cancel under load. | M6 |
| B91 | Our own anchoring's timing check is unreliable under load. | M6 |
| B92 | macOS: "+ Section" in the Favorites tab may leave the filter's old text in place. | M6 second review |
| B93 | A lane favorite can't be removed from the star while an error page covers one of its pages. | M6 second review |
| B94 | Test gap: the History filter's " x " test is weak. | M6 second review |
| B95 | macOS: Google's passkey sign-in fails (Google falls back to a phone); most likely it needs a Developer ID signature (W10). | The Human, 2026-11-25 |
| B96 | Prose: `ui.md` ("The menus") says the pane has no menu of its own, but right-clicking a lane opens one. | M6 doc review |
| B97 | `trust-switch-loads` failed in 2 of 3 W2 full runs on 2026-12-01, and again in W1's full run at f85c465, passing alone twice. Cause unknown; recorded and watched. | W2; W1 |
| B98 | macOS, unchecked: a page's dialog under the notice pane stays covered where they overlap, since it is drawn inside the page's view (`wrapper/macos.md`, `raise_dialogs`). | W2 |
| B99 | macOS: WebKit reports a link a local page's own script clicks (`a.click()`) as a user's click, so such a script can open a `.md` or a table file of the page's folder or below in the viewer or the grid. Out of the folder it can't: only a trusted click is reported there (B107). | W4; W6 |
| B100 | Linux: WebKitGTK doesn't say which frame a link is for, so a link the user clicks inside a local frame counts as the page's own, and opens a Markdown or table file in the page's place. | W4 |
| B101 | **Known bug** (the Human's ruling of 2026-12-05 06:22, (a)): on Linux a local page's link the user clicks, or opens behind, to a file that is neither Markdown nor a table, outside the page's folder (an HTML page among them), opens: WebKitGTK follows it itself, as before W6. On macOS it is refused with its notice. Closing it is one of D88's reopen triggers. | W6 |
| B102 | Tab-separated files (`.tsv`) aren't read by the table viewer. | W6 |
| B103 | A long value cut for showing can split another script's vowel sign from its letter (the cut keeps accents and joined emoji whole only). | W6 |
| B104 | The grid's inert marks (␇, ⟨U+202E⟩) aren't styled quieter than the text around them. | W6 |
| B105 | A file swapped between a judged lane's re-check and its open (a Markdown or table page made from a link) shows "couldn't be read", with no refusal notice. | W4; W6 |
| B106 | macOS, unchecked: the anchoring script's report of a local page's link out of its folder, and its judging in the sending view, are recorded in `wrapper/macos.md` ("A local page's links out of its folder") as not yet built or run on a Mac. Steps 237 and 265 check them. | W6 |
| B107 | macOS, the limits of the click report (D88): Return on a focused link is reported only if WebKit makes its click a trusted event, and ⌘-Return only if that click carries ⌘; a page's own listener that prevents the click's default runs after the script's, so such a link is followed anyway; a link in a frame, one naming another window, and a `file://host/…` link are left to WebKit, which drops them out of the folder with no word. | W6 |
| B108 | Seen once, not reproduced: the find bar's field showed "appsle" with its cursor misplaced. | W5 review |
| B109 | Low: a stale leave record can briefly hold the other half of a split during an unrelated Reload question. | W5 review |
| B110 | Low, not reachable today: a leave's view generation is read before its question exists. | W5 review |
| B111 | macOS: a mouse selection's direction "none" comes back as forward, so the selection given back to the address field on Cancel (D247) may face the other way. | W5 review |
| B112 | Low: a malformed selection sent by the bar with an address drops the navigation. | W5 review |
| B113 | macOS: `centre` doesn't fit a dialog to a window smaller than the box, so such a window still clips the box, the wrapped heading included. | W5 review |
| B114 | Test gap: `markdown-unsaved-long-name` (the wrapped heading) runs on Linux only, and doesn't check that the heading and the words under it don't overlap. | W5 review |
| B116 | Linux, a known limit that fails closed: a web page's `file:` link report is heard only if it names the page the view shows (`wrapper/linux.md`, `ShownAddress`). An address change while the view loads after a navigation was marked, and before a commit or the load's end, is never kept, though no navigation commits: Back or Forward to a `pushState` or fragment entry asked while the page still loads, a marked navigation the engine never starts, and a page's navigation that becomes a download. Until the next address change or commit, which may never come, the page's `file:` links do nothing, with no question. | W1 review |
| B117 | Engine (WebKitGTK), not Mako's: on a page still loading, WebKitGTK may hold the button events of a press until the next press (about 30 s in the harness); Mako passes them on at once. Not seen on the Mac. | W1 review |
| B118 | A web page's `file:` link question shows only in the right pane: the bell counts it, and nothing in the page shows it, so it is easy to miss (the Agent, Mac, 2026-12-11). How to show it is G44, open until after the demo. | W1, Mac |
| B119 | Low: a `file://` link naming this machine's host, dropped on a terminal, is typed as a quoted link, not as its path (only no host or `localhost` is a path). A terminal's Ctrl/⌘-click reads the same host as this machine (D249). | W1 review |
| B120 | Harness: `drop-preview` fails 7 checks in W1's full run and alone, and on `main` too (2 of 9 runs). With no window manager the X focus is PointerRoot, GTK's focus flickers at the press, and the window's lost-focus handler ends the drag. With `xdotool windowfocus --sync` in `held_drops`, 10 of 10 pass. Proposed: that harness fix, narrow in `held_drops` or at every window's appearance (the Human's call). | W1 |
| B121 | Flakes seen once each, passing after: `terminal-links`' double click timed 0.255 s against its 0.25 s; `clear-data`; `table-filter-typing` (W7's branch, 3 checks); the unit test `dropping_signals_nothing_outside_the_session` (test-hooks build). | W1; W7 |
| B115 | macOS, unchecked by hand: Mako's own Quit item, its ⌘Q, its questions and Cancel keeping the browser (`wrapper/macos.md`, "The menu bar"); a Markdown download's exclusive rename (`renamex_np`, `wrapper/mod.md`); the editor's page refusing a drop from outside. They build and their unit tests pass on the Mac. | W5 |

**Closed in W1:** B7 (links in terminal output open: D249, the `terminal-links` scenario).

**Closed in W2:** the bar's last button carrying both systems' menu icons: each system's bar now carries only its own (`78db67a`, `9511bb5`).

**Closed in M6:** B68 (VoiceOver reads the bar: the Human, 2026-11-25); B69 (no "Search with…" in our views, `f983a0e`; searching itself comes with D215); B77 (a refused port shows our error page, D212). **Moved to the Chromium track** (D213): B21 (permission grants) and B59 (the dialogs' VoiceOver), both bound to WebKit's wrapper.

**Closed in M5**, with evidence:
- **Linux, test, harness and engine items:**
  - B22 and B41 (`mac-url`, merged in M4);
  - B23 (`focused-page` waits on events, T19 part A, `7cc7526`);
  - B25 (a scenario for a failed save, `0bf55eb`; the PID-reuse test fixed, `9784e5f`);
  - B26 (the display's host ends at a backslash, `c0d3f0d`);
  - B28 (`test_hooks` reads its own copy of the binary, `912e522`);
  - B33 (closed by D155, macOS 13 the minimum: before macOS 13 there is no `fullscreenState`, so nothing reports full screen and nothing refuses an unfocused page's request);
  - B36 (a `file:` pill says "Local file", `864f671`);
  - B37 (zsh's own line editor; bracketed paste, D36; Mac step 78: zsh within 2 s; bash 3.2, which has no bracketed paste, about 2 minutes, the shell's);
  - B38 (Linux: the PID-reuse test, `9784e5f`; not seen again on the Mac [to confirm]);
  - B39 (the reload and stop icons checked, `1d5dd01`);
  - B46 (not reproduced; the `launcher-pair` scenario, `1d57915`);
  - B47 (by D148);
  - B51 (complete lines only, `4d5684c`);
  - B61 (WebKitGTK's own menu downloads judged by the request policy, `0761b7e`).
- **macOS, through T20 and T25, checked at the 2026-11-21 and 22 sessions:**
  - B40 (menus, T10; step 162: ⌘A, ⌘C, ⌘V, ⌘X, ⌘Z; 164: Quit);
  - B52 (no Inspect Element; `no_devtools`; step 48);
  - B53 (superseded by D196);
  - B54 (by D193; step 68);
  - B55 (by D192; step 88);
  - B56 (greys; step 167, dark mode; light mode not looked at);
  - B57 and B58 (step 124);
  - B63 (not reproduced; steps 91 and 106);
  - B65 (WebKit's own suggested name, documented at step 98);
  - B66 (step 97, no crash).
- **M5's own Mac finds, closed:**
  - F1, F4, F5, F8 and F9 (T25; passing 2026-11-22);
  - B67 (F11: `m5/f11`, merged `2f3841d`; `fix_insets` in `949c361` sets the full-screen view's top obscured inset to 0). On the Human's screen, 2026-11-24 (request 78's build): one stage, flush after Esc, the same on a second entry; the debug log shows `obscured_top` 0 at every event of both entries, and the main window back at the same frame after each exit. Unchecked on macOS 13, 14 and 15;
  - F10 (checked 2026-11-23);
  - B83 (O16: the ready handoff, `a6366ec`, `882548b`; checked on the Mac by the Agent, before request 73);
  - F14 (T1, `37beb66`);
  - F16 (`8d9a540`, checked by the Human);
  - O17 (the engine's);
  - O18 (not reproduced);
  - F15 [to confirm: a Linux check was added (`e852842`); unchecked on the Mac].
- **Earlier:** B11, B12, B14, B19. [Human to rule: B15–B18 have no closure record; B18 is likely superseded by D76.]

## Open work

- **The content scripts' channel** (D184): revisit after its test, as the Human asked. The first step is B75's probe.
- **The Mac's dialog-cap measurement** (D164). The smaller figure of the two systems sets the cap.
- **D145's notice** isn't built. A list set that outgrows WebKit's cap is kept silently (`main.md`, "Block lists").
- **Redundant code** from M5's review, not yet merged:
  - `Ui::default_zoom` and `Ui::settings.zoom` are two copies of one value;
  - three copies of "set a damaged file aside";
  - the list download's answer handling, written twice;
  - `drop-preview`, `reorder` and `rows-drops` may overlap `pane-drag`.
- **"Row" in the code:** the user and the durable documents say "lane" (D203); identifiers, message names, `navigator.toml` keys and the code's prose still say "row". A rename is open work, not a milestone.
- **"Menu pane" in the code's prose** (renamed Sidebar): still in 11 places in `src`, `assets` and `tests` (a grep at `8f3f08b`).
- **Before the first release:**
  - a trademark check of "Mako" (D165);
  - the licence notices a binary must carry for its packages (G25's remainder);
  - the code-signing certificate (the Human, 2026-11-22: wait until ship).
- **Mutation testing** keeps running in the background (D74), and its misses are recorded here as test gaps. Converter mutants left from T14: 329:68, 1059:80, 1097:29, 1101:29 (these are the old converter's lines, so to re-run on the new one).
- **WHY.md gaps:**
  - options considered aren't recorded for D2, D7–D9, D12, D14, D15, D37, D38, D40 and D44;
  - reasons aren't recorded for D9, D12 and D14;
  - most decisions before D16 have no reopen trigger.
- **Restructuring WHY.md:** collecting the reopen triggers in one section is still to do.
- **Form and function,** a principle pair for what we design ourselves: "Do the job well, and look good doing it." To be built into a schematic once there are examples to judge.
- **The solve-loudly survey**, a milestone after the demo (the Human, 2026-12-09 21:19 and 2026-12-11 21:32): fix the 31 places, ranked, where Mako refuses or guesses without a way forward (kept in the Project's research notes, `solve-loudly-survey.md`, 2026-12-09), among them the failed Markdown download's notice, below; so work out Solve loudly in practice, then add it to README's "What it values".
- **xterm.js's web-links add-on** (vendored in W1, under the trust model's "xterm.js and its add-ons"): explain it to the Human after the demo (the Human, 2026-12-11 21:01).
- **Ideas from W5's review** (the Human's): a notice for a failed Markdown download, with a button to reopen the question and try again (the survey's item 3); where the caret goes after a chosen suggestion is given back on Cancel (left at the end today). Also from the review: the ☰ submenus switch at once, with no slide (D243); the Human accepted it as built, to revisit.
- **Ideas for after v1** (2026-11-15): Wasmtime compute workers; a shared model cache; added engines; built-in AI; agent search; Lua. [Human to rule: a persistent store per trusted app is now largely D167's saved store; drop the item?]
- **Not yet ruled:** the test review's test gaps (2026-11-10 07:52).
- **Test gaps** named by reviewers: duplicate keys; `view_key` unit tests; the widget guard in a pop-up (B75); the `PressSeen` count on a real Mac.

**Process lesson** (kept from the earlier open work): when a review loop keeps finding new cases, the Agent stops after the second round and brings the cost to the Human. M5 ran under the Human's later rule (2026-11-22 22:25) that further rounds go ahead by default. [Human to rule: drop the lesson as replaced by that rule, or keep it.]

**Process** (the Human, ruled in W2): the full suite runs before every milestone review, scheduled for when the Human is away.

**Process finding** (AGENTS.md, review step 3), W1: the build ran on the Human's rulings made mid-build (D260–D264): the plan's link task, "through the typed-address path", left the decision tree incomplete, so the milestone grew a task (a web page's `file:` links) and four decisions in build. "Done but not planned" recurs (M5, M6, W5, W1).

**Process finding** (AGENTS.md, review step 3), W5: integration and review follow-ups ran as unplanned tasks (W6 merged into the demo build, `navigator.toml` v7 with W6's marks, old-design tests updated, the review's follow-ups), so a plan names an integration task and a review-fix task. Twice a task's scenarios were picked from memory and a scenario its change touched broke, so a task's checks come from what its change touches. "Done but not planned" recurs (M5, M6, W5): the plans are still looser than the work.

**Process finding** (AGENTS.md, review step 3), M6: many items were done but not planned at first (two amendments, N1–N4, the Sidebar's tabs, Appearance, the trust settings). Each was approved, but the plan was loose. From W1 on, each milestone is about two days of work (the Human, 2026-11-27). Since 2026-11-26 Grok writes the code and Claude reviews it.

**Process finding** (AGENTS.md, review step 3), M5 had several items "done but not planned" (two pane-drag rebuilds, the parallel runner, the T9 split). Each was approved or logged as it happened, but the plans were looser than the work. [For the Human.]

## Latest check results

Linux (Xvfb, WebKitGTK 2.52.6) unless a row says otherwise.

| Check | Result |
|---|---|
| `tests/integration/run.py`, all scenarios (W2) | full suite at 5091ba0: 4114 passed, 12 failed, every failure in drop-preview and address-suggest, each passing alone twice (49/0, 21/0); cargo test 656 passed, Clippy clean with and without test-hooks |
| macOS (W2) | Mac: at a866b2e builds, tests and Clippy (both) pass (Apple Silicon, Rust 1.100); hands-on Mac steps for search, suggestions, ports, the notice pane and refusals checked by the Agent on 4efa3bc (before the password member); steps 258–260 unchecked by hand |
| `tests/integration/run.py`, all scenarios (W4) | full suite at 86420af: 4212 passed, 19 failed, every failure in downloads-panel, attacks, divider and reorder, each passing alone twice (64/0, 13/0, 41/0, 20/0); cargo test 732 passed, Clippy clean with and without test-hooks |
| macOS (W4) | Mac: at 86420af builds, tests and Clippy (both) pass (Apple Silicon, Rust 1.100), installed in Mako Debug.app; hands-on steps 222–229 checked by the Agent and the look (230) by the Human on 4efa3bc, before the raw-HTML allowlist and the bar fix; steps 231 (VoiceOver), 261 and 262 unchecked by hand |
| `tests/integration/run.py`, all scenarios (W6) | full suite at 05aadb3: 4323 passed, 20 failed in load-failures, menu, pane-folders, drop-preview and reorder, each passing alone (drop-preview once 45/7 alone, then 50/0 four times; a flake seen in W2's suite too); cargo test 791 passed, Clippy clean with and without test-hooks; the later fixes (36627c9, cce972f) re-ran their scenarios (202/2 with open-behind's control clean alone 20/0; 83/0), not the full suite |
| macOS (W6) | Mac: at af24b80 builds, tests and Clippy (both) pass (Apple Silicon, Rust 1.100); the Agent's hands-on of steps 222–229 and 232–246 was on 4efa3bc, before the link rulings; the click report, behind-path checks and steps 263–265 are unchecked on a Mac |
| `tests/integration/run.py`, all scenarios (W5) | full suite at d26ab33: 4693 passed, 2 failed in `ui` and `keys`, fixed in 2c70219 (37/0); at 40d633c: 4694 passed, 2 failed in `outside-drops` (B45); not re-run at 8eb3217 (since 2c70219 only the Mac box's wrap changed, with `markdown-unsaved-long-name` added) |
| macOS (W5) | Mac (Apple Silicon): build, tests and Clippy (both) pass at d26ab33 and c8c13bf, installed in Mako Debug; the look approved by the Human from screenshots, 2026-12-07; the wrapped heading seen by hand; B115 unchecked |
| `tests/integration/run.py`, all scenarios (W1) | full suite at f85c465: 4868 passed, 16 failed: anchoring, load-failures, trust-switch-loads and notice-merge, each passing alone twice (B45); drop-preview, failing alone and on `main` too (B120) |
| `cargo test` and Clippy (W1) | the writer's run at da1f524 (f85c465's code): passed in both builds, Clippy clean in both; counts last recorded at ba6deee, a fresh reviewer's run: 871 passed in both builds |
| macOS (W1) | job 94 at f85c465: build, tests and Clippy (both) clean (Apple Silicon); the demo build, `demo/w1-w7` at a328700: job 97 clean; by hand, the Agent at 7934902 (2026-12-09) and on the demo build (2026-12-11), and the Human's drop onto a terminal (2026-12-11 20:40), as W1's row says; the rest of step 270, modified clicks on a page's `file:` link and the Font list unchecked by hand |
| The Markdown timing tests (`cargo test --lib -- --ignored megabyte`, in release: the `:::` guard and the raw-HTML cleaning on a hostile megabyte) | Not run by the suite. Last recorded in `src/markdown.tests.md`, one-off runs: each at most 1.3 s in release. |
| Manual checks, macOS | M6's features: the Human's checks passed, 2026-11-25 to 27 (the decisions log, `claude/reviews/M6-agent-decisions.md`). W2's steps (247–260), W4's (222–231, 261–262) and W6's (232–246, 263–265): in the macOS rows above. W5 has no steps in `docs/manual-check.md`. W1's steps (266–274) were written at its review, after the Agent's hands-on runs above; of them, step 270's file drop was checked by the Human (2026-12-11 20:40). |
| Mutation testing (`tests/mutants.sh`) | Not re-run since M4 (`docs/archive/reviews/M4-mutation-testing.md`) |

## Reports for third-party projects

Bugs found in packages we don't own, for the Human to report from their own account. Each is fixed or guarded on our side meanwhile.

| Project | Bug | Found | Our side |
|---|---|---|---|
| Brave adblock-rust 0.13.5 | A `$domain=` value IDNA refuses panics the content-blocking conversion (`content_blocking.rs:477`, an `unwrap`). One line: `\|\|ads.example^$domain=a\u{FFFD}.com` | M4 T7 | Our own converter (D110) |
| Brave adblock-rust 0.13.5 | `\|ws://$~websocket` panics (`unreachable!` in `url_filter`) | M4 T7 | Our own converter |
| Brave adblock-rust 0.13.5 | A filter that can match nothing (`$third-party,~third-party`) becomes a rule blocking every load | M4 T7 | Skipped (D119) |
| Brave adblock-rust 0.13.5 | Site names WebKit can't compile pass through, and WebKit then refuses the whole rule set | M4 T7 | Refused (D120) |
| Brave adblock-rust 0.13.5 | Patterns that reduce to nothing (`^$image`, `*^`, `^*`) give an empty url-filter, and WebKit refuses the whole rule set | M4 T7 | "Any address" (D125) |
| Brave adblock-rust 0.13.5 | A `^` separator in the middle of a pattern is kept as a literal caret, so those filters never match | M4 T10 | A separator (D146) |
| WebKit (WebKitGTK 2.52.6, `ContentExtensionParser.cpp` `getDomainList`) | The escape table lists `[` twice and `]` never, so a `[` in a content-blocker domain becomes a live regex class | M4 T7 review | Refused in our converter (D120) |
| WebKit (WebKitGTK 2.52.6) | A NUL character in a url-filter or domain cuts the pattern off and refuses the whole rule set | M4 T7 review | Skipped (D129) |
| WebKitGTK | No public way for a host to take down WebKit's own script-dialog box (`webkit_script_dialog_close` answers but leaves it), and none closes on a navigation | M5 T17 (Q20) | Our own dialogs (D114) |
| WebKitGTK | No public call clears a session's HTTP credentials | M5 T6 | Known limit (B78) |
| wry 0.57.1 (Linux) | A suggested download name of `..` saves the file in the folder above Downloads | M4 T2 | Guarded (D123) |
| wry 0.57.1 (macOS) | wry is the web view's only delegate and doesn't pass on `webViewDidClose:` or a download's progress, pause, resume and cancel | M4 T2, T3 | Our front piece (D124) |
| wry 0.57.1 (macOS) | With no permission handler set, its UI delegate grants camera and microphone (`wry_web_view_ui_delegate.rs:162`) | Simplify T15; M5 review | B21, open until step 221 |
| wry 0.57.1 (macOS) | A retain cycle through its navigation delegate kept every WKWebView alive (ours to break: F8) | M5 Mac session | Delegates cleared at the view's end (T25) |
