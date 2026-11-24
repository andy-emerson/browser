# Milestone plan: M5, part 2 

**Approved** by the Human, 2026-11-22, with D177–D179 added. This part is the boundary of consent for its build, as part 1 (`M5.md`) was for its own.

## The milestone

**M5's claim** (HOW.md): the everyday features on the UI side. Part 1 earned the M4 review's proposals, our own anchoring, the converter, notices out of the field, New on the bar, menus on macOS, the link drop and M4's macOS checks. This part earns the rest:

- **Which viewer has the keyboard is obvious** (D176).
- **The keys** (D166): browser keys in web and PDF viewers and the launcher, the terminal's own keys in the terminal, the reserved set for pages, middle-click and ⌘/Ctrl-click opening in the background.
- **Find in page, zoom and printing**, WebKit's own, on their keys (D139).
- **The bar as decided** (D171): the shield and Downloads right of the field; the downloads list as a small panel from its button (D172).
- **Trusted mode keeps what it should** (D167, D168): trusted pages' cookies in WebKit's saved store; untrusted cookies cleared at row close, quit or a flip to trusted; history recorded while trusted, as appended TOML.
- **Home** (D169).
- **Favicons in pills** (D170): WebKitGTK's database on Linux; macOS by WebKit's public download call, after its probe; untrusted icons in memory only.
- **Menus and settings on all three systems**, from the table the Human settles (a named stop, below).

**This part's check (M5's):**
- the full Linux suite passes;
- `cargo test`, the source checks and Clippy pass;
- the macOS build and `cargo test` pass on the Mac, and the manual check's new steps pass there;
- a fresh reviewer finds nothing broken, unused or redundant that isn't recorded;
- then M5's review phase, with the documentation review for all of M5.

## Decisions

**Closed and used here:** D177, D178, D179, D166 (G16), D167 (G28's cookies), D168 (history), D169 (Home), D170 (favicons), D171 (the bar), D172 (the downloads panel), D173 (G30), D176 (the active viewer); with D139, D154, D126, D160, D46 (changed), D50 (changed).

**Named stops:**
- **The menus and settings table:** closed by the Human, 2026-11-22 (D180). Bookmarks stay open as a new gate, in M6.
- **The favicon probe on the Mac** (T0, run first, at the next Mac session): if WebKit's download of the icon escapes the block lists or the trust switch, stop: B1 or C goes to the Human, well before T8 is built.

## Tasks

| # | Task | Claim | Evidence | Depends on |
|---|---|---|---|---|
| T0 | The favicon probe (D170) | On macOS, WebKit's public icon download from a page's own view is blocked by that view's block lists and kept out of the saved store when untrusted, or it isn't. Probe only: nothing built. | A throwaway probe run on the Mac: a blocked icon address, an allowed one, untrusted and trusted; result recorded in the Mac sessions file. | — |
| T0b | Rows of up to three pages (D177, D178, D179) | A row holds one, two or three pages, looking and working as now with three places; dividers between neighbours, equal shares to start; a pill dragged sideways within its row moves there; a dropped pill makes a new row between rows unless it lands in a row's inner area and that row has room, when it joins there; a line or a highlight shows which while dragging; the unpair button is gone; `navigator.toml` version 4, versions 1–3 converted. | Tests first: each drop (gap, edge band, inner area of a row with room, of a full row), reordering in rows of two and three, leaving a row, the dividers, the file's conversion (integration and unit). Mac: the manual check's pane steps again. | — |
| T1 | The active viewer shown (D176) | A grey outline around the active viewer; the bar's field shows its kind (page or terminal icon); the pane marks the active row or half; a live caret only in the active viewer (the terminal's block hollow when inactive). No dimming of others. Both systems. | Tests first: the outline, the bar's kind and the pane's mark follow focus through clicks, keys and pairs (integration). Mac: the manual check's new steps. | T0b |
| T2 | The bar's layout (D171) | The shield and Downloads right of the field, the shield first; New, back, forward and reload left. The shield out of the field. | Tests first: the bar's order; the shield works from its new place (trust-switch scenarios). Mac. | — |
| T3 | The downloads panel (D172) | The list drops from its button as a panel about 380 px wide over the page; the page isn't pushed down; the button never goes away; Pause, Resume and Cancel as now. | Tests first: the panel's place and size, the page's area unchanged while it is open, closing it. Mac: steps 90–95 again. | T2 |
| T4 | The keys (D166) | Browser keys in web and PDF viewers and the launcher (⌘ on macOS, Ctrl on Linux): new, close, next and previous row, reopen closed row, reload, back, forward, the address field, find, zoom, print. Pages may take any key but the reserved set (as Chrome and Safari reserve, checked when built). The terminal gets every key while active, the reserved ones included. Option on macOS keeps the terminal's convention. Middle-click and ⌘/Ctrl-click on a link open it in a new row in the background (D126: it waits until shown). | Tests first: each key in a page, a terminal and the launcher; a page's handler can't take a reserved key; a background-opened row waits. Mac: each key in each viewer. | T1 |
| T5 | Find, zoom and printing (D139) | WebKit's own find in page (next, previous, a count where the engine gives one), zoom (in, out, reset, per row) and printing (the system's dialog), on T4's keys and in the menu. | Tests first: find highlights and moves; zoom changes and resets; print opens the dialog (by hook on Linux). Mac. | T4 |
| T6 | Trusted mode's cookies and history (D167, D168) | Trusted pages use WebKit's saved website-data store; untrusted pages keep D46's in-memory store, and their new cookies are cleared at the first of row close, quit and a flip to trusted. Trusted visits are appended to a TOML history as `[[visit]]` tables; untrusted visits never are. Clear cookies and Clear history in the menu. | Tests first: a trusted login survives a restart, an untrusted one doesn't; each of the three clearing events; history gets trusted visits only, appended; the clear items. | — |
| T7 | Home (D169) | A Home button turns the active viewer into home; home is the launcher unless set to a valid address in settings. | Tests first: Home from a page, a terminal and a pair half; a set home address; an invalid one refused. | T9 for the setting |
| T8 | Favicons (D170) | Pills show the page's icon. Linux: WebKitGTK's favicon database, kept out of untrusted pages. macOS: a hidden view per trust mode with the page's store and block lists loads the icon as an image, and its snapshot is the icon (D170, B3); the icon's address from the page's `<link rel=icon>`, else `/favicon.ico`. Untrusted icons in memory only, cleared with untrusted cookies. | Tests first: icons appear; an untrusted icon never reaches disk; a blocked icon isn't fetched. | T0 |
| T9 | Menus and settings (D180) | macOS: the menu bar as D180 lists it; Linux: a ☰ menu at the bar's right end with the same items, and the rows-pane button's icon a sidebar; every Mako key has its item, greyed where it doesn't apply; Settings… with D180's settings in `settings.toml`; Clear Browsing Data… (history, cookies, cache); block lists' Check for updates now; a Keyboard Shortcuts window. | Tests first per item (Linux scenarios; the menu bar on the Mac). | T4, T5, T6 |
| T10 | Known bugs found on the way | O11 if it's ours (the page under a dialog not redrawn on resize: check Safari first); O12 (one click on New opening two launchers, if it reproduces). | A probe each; a test where it's ours. | — |

## How each task is run

As part 1: tests first, written by a test writer and shown to fail; a task's evidence is its own tests and the scenarios its change touches (the full suite is M5's own check, run once at the end; the Human, 2026-11-22); a separate reviewer per diff who sees only the claim and the diff and asks "symptom or cause?" (D86); two review rounds at most, then the cost comes to the Human; follow the engine; no timers; macOS built and checked on the Human's Mac (the tarball checked on the Mac before each build).

## Progress

| Task | State | Evidence |
| --- | --- | --- |
| T0 | **Done** (2026-11-22) | Probe on the Human's Mac: B2 fails (a blocked icon fetched; the page's own image blocked by the same rule; a file always written); B3 passes. The Human chose B3. Record: `M5-mac-sessions.md`. |
| T0b | **Earned on Linux** (merge 64400bc) | Its tests and the pane scenarios pass; held-drag marker checks recorded as a test-setup limit (Xvfb input lag, the Human). Mac: the Human checked the rows of three and the live reorder by hand (2026-11-23). |
| T2 | **Earned on Linux** (merge 98fc179) | The bar's order and trust-switch scenarios pass. Mac: the Human saw the new order (2026-11-22). |
| T6 | **Earned on Linux** (merge 5be15d9) | Its tests and the trust and history scenarios pass; three review rounds. Mac: builds, `cargo test` and Clippy clean. |
| T1 | **Earned on Linux** (merge 9e450d5) | Its tests and the focus and pane scenarios pass; four review rounds. Mac: builds clean; the adaptive outline and live drag preview seen in the log and by the Human. Waiting: on-screen check of the merged build (O16). |
| T3 | **Earned on Linux** (merge 2ae149f) | Its tests and the downloads scenarios pass; four review rounds. Mac: not yet built after the merge. |
| T4 | **Earned on Linux** (merge 0159aca) | Round 3's evidence re-run: the chord unit test passes; `keys`, `keys-terminal`, `keys-click-terminal` and `open-behind`: 58 passed, 1 failed (the known `test_hooks` check under line-tables-only debug info, not T4's); `cargo test` 398 + 30. Mac: not yet built. One question for the Human (keyboard way out of a terminal on Linux). |
| T10 (part) | F10 fixed (merge 068e343), checked on the Mac; O18 not reproduced; O17 engine behaviour, manual steps 143–144 corrected. | F11 (B67): fixed, row "F11" below. F12 (B68): partly fixed in the review's macOS fixes, moved to M6. O19 (B69): removed in code (`f983a0e`, in the review's macOS fixes), built on the Mac, unchecked on screen. The click after re-show: earned, its row below. |
| T8 | **Earned on Linux** (merge a1875e9) | Three review rounds; on the merge, `cargo test` 405 + 31, Clippy clean; `favicons`, `keys`, `open-behind`, `downloads-panel`: 118 passed, 1 failed (the known `test_hooks` check under line-tables-only). Mac: round 2 built clean (request 65); round 3 unbuilt; icons not yet seen on screen since round 2. Known limit: a trusted page opened offline loses its kept icon. |
| T7 | **Earned on Linux** (merge b69928c; the setting is T9's) | Two review rounds; `cargo test` 408 + 31, Clippy clean on the merge; `home`, `bar-order`, `keys`: 70 passed, 1 failed (the known `test_hooks` check). No macOS code of its own (T4's menu item). The address branch of `home_address` untested until T9. |
| T10 (click after re-show) | **Earned on Linux** (merge 267e7ce) | Three review rounds; on the merge, `anchor-sim`, `reshow-click`, `anchoring`, `own-anchoring`, `favicons`: 699 passed, 1 failed (the known `test_hooks` check). No Rust changed; the shared page script applies on the Mac, unrun there. Before the fix (`1a15153`), `reshow-click`'s still case had its click stopped in 4 of 6 runs on 2aca227 (the other 2 had no crossing). |
| T5 | **Earned on Linux** (merge 5e4da66) | Three review rounds; `cargo test` 414 + 31 and the source checks pass on the merge; `find`, `find-follows`, `print`, `zoom` pass serially and under `--jobs 2` (the known `test_hooks` check aside). Not checked by any test: that Next/Previous move the page's selection (WebKit puts the old caret back under load, so it's printed, not checked), the other matches' highlights, and the two print guards: manual-check steps 204–207. Mac: unbuilt. |
| T9b (settings) | **Earned on Linux** (merge cc17df7) | Five review rounds; on the merge `cargo test` 430 + 32 and the source checks pass; `settings`, `settings-lists`, `downloads`, `home`, `zoom` pass under `--jobs 2` (the known `test_hooks` check aside). Mac: unbuilt (the folder chooser's sheet, the app menu's Settings…). |
| T9a (menus) | **Earned on Linux** (merge ab99c55) | Five review rounds; on the merge `cargo test` 439 + 32 and the source checks pass, Clippy clean; `menu`, `clear-browsing-data`, `shortcuts`, `keys`, `bar-order`, `downloads-panel` pass (the known `test_hooks` check aside). Limits stated: on macOS the popup's ended process isn't heard (wry's delegate); a popup page that never answers stays off the window until a press outside. Mac: unbuilt (menus, Help/Window registration, window tabbing off). |
| Pane drag rebuilt (not planned; the Human approved, 2026-11-23, after his Mac report) | **Earned on Linux** (merge 48d3837) | Diagnosis: the live preview moved rows while the drop used the drag-start layout. Rebuilt from a spec (nothing moves up or down; the release does what's shown; drops numbered and answered); five review rounds; tests aim at what's shown (they failed on the old pane: 35 checks); `cargo test` 440 + 32 on the merge; pane scenarios 470 passed (the known `test_hooks` check aside). Mac: to be checked by the Human (the left-move report's cause, possibly the drag image's offset, is not shown fixed). |
| The review's fixes (M5's code review) | **Merged** (`208a19f`, the shared and Linux fixes, two review rounds; `ad5626d`, the macOS fixes: R2, F11's first change, F12 in part, O19, the outline's order, three review rounds) | Their runs are in their commits. Mac: built, `cargo test` and Clippy pass (requests 74 and 78); on screen, F11's first change (`7813e89`) didn't remove B67 (request 76). |
| Pane drag on pointer events (D185; not planned; the Human, 2026-11-23 21:11) | **Earned on Linux** (merge `ecb5aef`, four review rounds; the portion rule, the fitted copy and the scroll bar's room, merge `8f3f08b`) | On `m5/panedrag7`: `pane-drag`, `pane-ui-refresh`, `rows-drops`, `reorder`, `pane-ui` under `--jobs 2`: 483 passed, 0 failed; `no_timers`, `no_colour`, `one_name_once` pass. Mac: builds (requests 74 and 78); unchecked by hand there (B84). |
| D77's amendment (not planned; the Human, 2026-11-23 22:50 and 23:28) | **Earned on Linux** (merge `1886189`, four review rounds) | On `m5/fsfix2`: `fullscreen-focus`, `fullscreen`, `fullscreen-restore`, `menu-full-screen`, `popups`, `fullscreen-refused-keyboard` under `--jobs 2`: 128 passed, 0 failed; `cargo test` 524 passed; Clippy clean. Mac (requests 76, 78): steps 64 and 65 pass; 59–63, 66 and 105 not run with it. |
| F11 (B67; T10) | **Fixed and checked on the Mac** (merge `2f3841d`; `fix_insets`, `949c361`) | The Human's screen, 2026-11-24 (request 78's build): one stage, flush after Esc, the same on a second entry; the debug log: `obscured_top` 0 at every event of both entries, the main window back at the same frame after each exit. Unchecked on macOS 14 and 15. |
| F12 (B68; T10) | **Moved to M6** (the Human) | Partly fixed in code (`c97445b`, `bc6dbb9`), unchecked on screen. |
| The final suite's test fixes (not planned) | **Merged** (`7f6d863`, test-only) | The suite at `1886189`: 3,443 passed, 4 failed, all four tests (two out of date with the design, two racing). With the fixes, the six scenarios they touch: 145 passed, 0 failed; `cargo test` 524 passed; Clippy clean. The full run on the final head: running (2026-11-24). |
