# HOW.md: M6's changes (draft for the Human)

Draft, 2026-11-24, against `docs/HOW.md` at `81ada17`. Line numbers are that file's. D-numbers D199–D206 and the C-numbers are the WHY draft's.

---

## Milestone map (lines 7–31)
- 15 → `M5 --> M6["M6 Everyday: viewer<br/>first half built"]`
- 13 → `M4 --> M5["M5 Everyday: UI<br/>earned"]` (the row already says earned; the map didn't)
- **Remove** the edges for closed gates: `G33 -.-> M6` (24) and `G15 -.-> M8` (30).
- **Keep** `G19 -.-> M6` (22) and relabel it `G19{{"G19 Passwords' gates (deferred to the probe's verdict)"}}`. Keep `G31 -.-> M6` (23) unless the Human rules that favorites close it.
- **Add** M6's open gates: `S3{{"S3 Select a lane on press"}} -.-> M6`, `S4{{"S4 The drag's preview"}} -.-> M6`, `G35{{"G35 A refused port's page"}} -.-> M6`, `G36{{"G36 The pill over an error page"}} -.-> M6`. G35 and G36 are proposed numbers. **[Fill in S3's and S4's questions from the plan; this draft has their names only.]**

## Where things stand (lines 35–46)
- 37 → `- **M5** is earned (the Human, 2026-11-24), with the Mac hand checks listed in its row carried into M6.`
- 38–41 → `- **M6** is in its build. Its first half is built and merged on \`m6/merge\` (\`81ada17\`). What's left of it waits on the Human (M6's row). Its second half waits on the CEF probe's verdict (M5.5).`
- 42 → `- **The branch.** \`m6/merge\` holds M6's first half. GitHub's \`main\` holds M5 (\`78e296a\`). **[confirm: main at M5's merge]**`
- 46 → `**Ungated:** M5.5's probe, M9 and M10. M6's remaining work waits on S3, S4, G35, G36 and the probe's verdict, and its second half on G19 and G31. M7 waits on G20 and G22; M7–M9 on G17. M8 has no gate of its own now (G15 closed by D199).`

## Milestones table

**M6 (line 61), replace the row:**

| ID | Claim | Evidence | Depends on | Gates | Status |
|---|---|---|---|---|---|
| M6 | **Everyday features, viewer side**, in two halves (plan approved by the Human, 2026-11-24).<br/>**First half** (what carries over to any engine):<br/>• sections in the sidebar: made, renamed, deleted, collapsed, with lanes dragged in and out (D199);<br/>• `navigator.toml` version 5 (D200);<br/>• nothing changes over a restart but the pages reloading (D201);<br/>• Ctrl+PageUp/PageDown leave a Linux terminal (D202);<br/>• Settings as a bar button with a panel, the settings page gone, the minimum width 600 px (D198);<br/>• favorites: the star, `favorites.toml`, the launcher's list (D204);<br/>• the launcher as cards under Start and Favorites (D205);<br/>• "lane" and "Sidebar" in the UI (D203);<br/>• the panels drawn in stacking order (T18);<br/>• the title and download findings (T11);<br/>• M5's carried Mac checks (T1) and VoiceOver (B68, T10).<br/>**Second half**, after the CEF probe's verdict: the refactor (D186), permission prompts (D206) and saved passwords (G19). | M6's check: the full Linux suite passes, with every changed expectation traced to a ruling; `cargo test`, the source checks and Clippy pass on Linux and the Mac; the manual check's new and carried steps pass on the Mac; a fresh reviewer finds nothing broken, unused or redundant that isn't recorded. | M5 | S3, S4, G35, G36; G19, G31 (second half) | **First half built**, merged at `81ada17`. None of M6's check is run in full. Built and merged, each with a review and its own runs (latest checks), by branch: `m6/t1-format`, `t5-pagekeys`, `t16-favorites`, `t4-sections-pane`, `t3-restore`, `t8-settings`, `t17-launcher`, `t11-findings` (two of three findings), `t18-panelclip`, `t15-lanes`. (Branch names and the log's task numbers differ: the format is the log's T2, the Page keys its T7.) **Not done, waiting on the Human:** T1 (the carried Mac checks); T10 (VoiceOver, B68); S3 and S4; the port ruling (G35; `c278d40` reverted at `9d09bd1`); the pill over an error page (G36). **Second half:** not started, waiting on the probe's verdict. |

**M8 (line 63):** claim → `**Niche, navigator:** where new lanes go (D43); the queue. Sections were built in M6 (D199); leaving a lane by dragging in M5 (D179).` Gates → `G17`.

## Open decisions (lines 117–128)
- **Remove** G15 (119) and G33 (128). They move to the closed list.
- **G19** (121) → `| G19 | The password work's gates: D7 changes for saving and filling passwords; address matching; prompts; managing saved passwords; no keychain available; the claim. WebKitGTK has no password store, and WKWebView's AutoFill isn't offered to apps like ours (to verify). Trusted saves and untrusted doesn't (G28's ruling). **Deferred** by the Human, 2026-11-24, to M6's second half: its named stop is the CEF probe's verdict. | M6, second half | Planning M3; deferred at M6's planning |`
- **G31** (126): add `Favorites (D204) are built; whether they close this is the Human's to rule.`
- **Add:**

| ID | Question | Gates | Source |
|---|---|---|---|
| S3 | Select a lane on press, not on release, as Chrome's tabs do (the Human, 2026-11-24). | M6 | M6 build |
| S4 | While dragging, show the drop in the viewers too, not only the sidebar; the catch: a lane not yet running would have to start, so a drag would visit a site (the Human, 2026-11-24). | M6 | M6 build |
| G35 | A refused port (`localhost:9`): WebKit shows `about:blank` and reports no failure (B77). Options: keep our own blocked-port list (`c278d40`, against D122's "no list of our own"; the old page kept and an error page shown; the list can go stale silently); detect WebKit's swap to `about:blank` and show an error page over it (no list; the old page lost); leave it as the engine's. | M6 | M6 T11 (C12) |
| G36 | Over an error page, the pill shows the page under it. Options: the failed address's host as the title (Chrome); the error page's heading, with the host as detail; as now. | M6 | M6 T11 (C14) |
| G37 | **Principle conflicts from the build**, to close as principles: starring while untrusted (C9); a restored lane loading untrusted at launch (C21). | The WHY entries for D204 and D201 | M6 build |

- **Closed gates** (130–131) → `- **Closed in M6:** G15 (folders) by D199, sections, 2026-11-24; G33 (a way out of a Linux terminal) by D202, 2026-11-24; G34 (Settings on the bar) by D198, built in M6. S1 by D200, S2 by D201, P1 by D206 (not built).`

## Bugs (lines 162–212, and the closed list)
**Found and fixed in M6** (add to the closed list as `**Closed in M6**`):
- **Panels drawn cut short** in a window under about 500 px tall (Settings and Downloads; at 600×400 the last two settings unseen). GTK draws a `GtkFixed`'s children in the order they were put, and the page went in after the panels. Fixed in T18 (`45015bf`). The new on-screen checks fail without the fix (141 passed, 4 failed) and pass with it.
- **macOS launch panic:** the menu key table had no D. Fixed in T16 (`1734182`), with `tests/mac_keys.rs`, a Linux-run source check that fails without it.
- **Sections in the sidebar** (T4 review, `173e95f`): a redraw mid-rename wiped the typing; a lost release froze the pane; a double-click left a section collapsed. Each was fixed with a pane-drag run.
- **Restore** (T3 review, `b7a3002`): a restored terminal started twice or didn't take keys; a bad `[window]` broke the frame; `MAKO_START_URL` reused a lane. Fixed.
- **Settings** (T8 review, `ad90e66`): a half-typed Home survived a click-away. Fixed, with a check.
- **Seen on the Mac, 2026-11-24** (T11, `47b88ac`): an untitled page kept its old title in the pill (fixed: `untitled-after-titled`); a download to a new folder was named `file (20).bin` (fixed: numbered against its own folder); each page's zoom was lost over a relaunch (fixed by D201, T3). The title fix's review found two gaps, fixed in `0147631`: a failed load settles the title, and the old title is held only within a site (bank.com → evil.com).

**Still open, changed:**
- **B77** (201): add `The fix is held for the Human's ruling (G35).`
- **B70** (194), the ☰ menu drawing only its top strip over a web page under Xvfb, may share T18's cause (stacking order). **[unchecked: re-run its check at `81ada17` before closing]**

**New, open:**
- **B90.** A download whose site names it `notes (3).txt` while `(1)` and `(2)` exist in the system's Downloads saves as `notes.txt` in a chosen folder (a free name, but not the site's). A known ambiguity of C15. | M6 T11

## Open work (lines 253–283)
- 255 → `- **Carried from M5, in M6 (T1):** the Mac's hand checks the M5 row lists, 214 first. Each is earned by its manual-check step passing on a Mac.`
- 256: **remove** ("Seen on the Mac, 2026-11-24, to diagnose in M6"). Three are fixed, listed above. The port is G35.
- **Add:** `- **"Row" in the code:** the user sees "lane" (D203). Identifiers, message and command names, \`navigator.toml\` keys and the literate prose still say "row", and 11 places still say "menu pane". A rename is open work, to plan after M6's first half (C7).`
- **Add:** `- **The post-merge re-runs aren't recorded.** Each M6 merge message names the scenarios re-run after merging "(below)", but no results follow. They are unchecked until re-run.`
- **Add:** `- **The full Linux suite** hasn't been run on \`m6/merge\`. It is part of M6's check.`
- **Add:** `- **The sidebar's deferred bits** (C16, C18): no menu item for New Section; no drag to reorder favorites; a selected lane inside a collapsed section isn't drawn.`
- **Process finding** (283): `M6 again had work done but not planned: favorites and the launcher were added to the plan by the Human, and T18 (an M5-era bug) became a task. The first two were rulings, and the third was logged when it happened (C20).` **[For the Human.]**

## Latest check results (lines 289–297)
Replace the M5 rows with M6's, and keep M5's final suite row as the latest full run:

| Check | Result |
|---|---|
| `tests/integration/run.py`, all scenarios | Not run on `m6/merge`. The latest full run is M5's: `d8fa018`, 3,447 passed, 0 failed (2026-11-24). |
| Per merge on `m6/merge` (each merge's message, from its branch's review) | **t1-format** (`c256527`): `cargo test` 535; navigator-writes relaunch-rows pane-folders rows-dividers divider 93/0. **t5-pagekeys** (`748c77c`): `cargo test` 526; keys-way-out shortcuts keys-terminal 41/0; trial merge `cargo test --lib` 455. **t16-favorites** (`1734182`): the review's findings fixed with tests. **t4-sections-pane** (`6eebaba`): pane-drag runs per bug. **t3-restore** (`934276e`): no functional bug, six findings fixed. **t8-settings** (`39b839a`): 321 passed, 2 failed; both failures were the 600×400 on-screen check, fixed by T18. **t17-launcher** (`47e7872`): `cargo test` 556; launcher-pair favorites new-page outside-drops 162/0. **t11-findings** (`47b88ac`): two reviews. **t18-panelclip** (`45015bf`): 141/4 without the fix, passing with it; dialogs, find, divider, popups and full screen 416 + 94 passed. **t15-lanes** (`81ada17`, from its branch commit `1881989`): `cargo test` 474 lib tests; Clippy clean with and without `test-hooks`; menu shortcuts popup-menu pane-ui pane-sections keys-way-out launcher-pair favorites bar-order 244/0. |
| Post-merge re-runs | Named in each merge message, with **no results recorded** (open work above). |
| macOS: `cargo build`, `cargo test`, Clippy (`81ada17`, request 81, 2026-11-24) | Both apps build; `cargo test` 544 passed; Clippy passes. |
| Manual check, macOS | M6's new steps (222 on, in the manual-check draft) not run. M5's carried steps not run (T1). |
| Mutation testing | Unchanged (M4's summary). |

The rows for `1886189`, `7f6d863`, M5's per-merge `cargo test` and request 78 go. They are M5's, and the commit log keeps them. The `d8fa018` run stays as the latest full suite.

## M5's review section (lines 67–99)
That section is the evidence for M5's ruling, which is now made. The agreement keeps chronology in the commit log, so reduce it to one line: `M5 was ruled earned on 2026-11-24 from the evidence in its row; the review's detail is in git history (\`docs/HOW.md\` at \`78e296a\`).` That removal pairs with this draft's additions.

## The re-runs after each merge (filled in by the Agent from its runs, 2026-11-24)

The merge messages say "Re-run after merging: … (below)"; the results are these (Linux, on the merge commit, before pushing):

| Merge | cargo test | Scenarios |
|---|---|---|
| `748c77c` t1-format + t5-pagekeys | 537 passed, 0 failed | — (the writers' and the review's runs) |
| `1734182` t16-favorites | 549 passed | favorites launcher-pair shortcuts keys-terminal keys-way-out: 80 passed, 0 failed |
| `6eebaba` t4-sections-pane | 550 passed | pane-sections pane-drag rows-drops relaunch-rows navigator-writes favorites: 555 passed, 0 failed |
| `934276e` t3-restore | 555 passed (a first run, with another job running, had 3 failures that didn't recur) | relaunch-restores favorites divider relaunch-rows: 101 passed, 0 failed |
| `39b839a` t8-settings | 556 passed | settings downloads-panel favorites relaunch-restores: 189 passed, 2 failed (the 600×400 on-screen checks, fixed by t18) |
| `47e7872` t17-launcher | 557 passed | launcher-pair favorites new-page: 75 passed, 0 failed |
| `47b88ac` t11-findings | 560 passed | untitled-after-titled history load-failures downloads favorites: 161 passed, 0 failed |
| `45015bf` t18-panelclip | 560 passed | settings downloads-panel dialogs: 200 passed, 0 failed |
| `81ada17` t15-lanes | 560 passed | menu bar-order: 55 passed, 0 failed |

The full Linux suite hasn't run on `m6/merge`; it runs once at M6's end.

## The full Linux suite on M6's first half

- At `81ada17`, `--jobs 2`: 3,643 passed, 15 failed. None was a product bug: 12 checks were out of date with the day's rulings (restore saving and loading at launch, D54 as changed; the notice icon's place after the Settings button, D198; the sections' `MoveTo` message), and 3 were flakes under load (`drop-preview`'s state read racing the release, fixed; `outside-drops`' second link drop, not found, to watch). Fixed test-only in `m6/t19-suite`, merged `c6eeff5`.
- After the merge, the six affected scenarios, `--jobs 2`: 163 passed, 0 failed.
- The full suite hasn't run again since; it runs once more at M6's end.
