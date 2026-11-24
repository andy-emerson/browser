# M5 review: the delta against the plan (draft for the Human)

Drawn from `docs/plans/M5.md` (part 1), `docs/plans/M5-part2.md` (part 2), `docs/plans/M5-mac-sessions.md`, `docs/reviews/M5-agent-decisions.md`, `docs/reviews/M5-code-review.md`, `docs/HOW.md`, `docs/WHY.md` (D161–D197), `docs/manual-check.md`, the Mac record outside the repository (`/home/claude/m5/mac-results.md`, cited by HOW.md), and `git log --first-parent` on `m5/merge` up to `7f6d863`. The classification is the Agent's. The Human corrects it.

Two classification rules:
- Part 1's T1–T18, and part 2's T0–T10, are counted as planned. Part 1's T17 and T18 were added on the day the plan was approved.
- Tasks added to part 1 during its build (T19–T27, and the named extra pieces in its Progress table) count as done but not planned, as M4's delta counted T15–T17. Each was approved when it was added.

## 1. Planned and done

**Part 1** (`M5.md`, Progress)

| Task | Evidence |
|---|---|
| T1 Baseline | `25a5faf`: suite 1,390/0. |
| T2 The converter (as ruled) | Linux: earned (`503abd9`). `tests/blocklists.sh` passes. Later replaced by T24's converter (section 4). |
| T3 Our own anchoring | Linux: earned in 6 rounds, merged `78c076c`. 628/0 on its scenarios. Mac: step 196 passes (2026-11-22, after F9's fix). |
| T4 Viewer and pane | Linux: earned (`89b8f75`). The Q2 case was deferred to G15. |
| T5 UI and bar (UB-P1–P8) | Linux: earned. UB-P1 earned after Q3 (`4aae0fd`). |
| T6 Main | Linux: earned (`8ebc8e4`). |
| T7 Linux and shared wrapper | Linux: earned (`e692889`). |
| T8 macOS wrapper | Merged in the macOS batch (`2ffc6b1`). Mac: builds and `cargo test` pass from request 25 on. Dialog and download steps pass (91–98, 109–129, `M5-mac-sessions.md`). |
| T9 Notices out of the field (D141, D190) | Linux: earned, merged `292768f`. The look was the Human's pick at its named stop (Q19). |
| T10 Native menus on macOS (muda) | Trust review written (`m5/muda-trust-review.md`, D191). Mac: steps 159, 162 and 164 pass. ⌘Q needed a system-keys grant, so Quit was checked through the menu. |
| T11 M4's macOS checks | Earned. M4 ruled earned on macOS (the Human, 2026-11-22). DX-P9 ruled. |
| T12 A link dropped on the field | Linux: earned (`4598737`). Mac: step 144 passes for web, data and blob links. |
| T13 New on the bar | Linux: earned (`4598737`). |
| T14 Mutation tooling | Earned (`51f6a39`). |
| T15 The manual check | Earned on Linux (`9915aec`, 202 steps). Steps 204–219 were added later for part 2. |
| T17 Dialogs end on navigation (D159) | Linux: through our own dialogs (Q20). `dialog-reload` passes from `69ac73f` on. Mac: step 127 passes, all variants (2026-11-22). |
| T18 A sign-in password lasts until quit | Mac: steps 119–123 pass. The claim was reworded twice (section 4). |

**Part 2** (`M5-part2.md`, Progress)

| Task | Evidence |
|---|---|
| T0 Favicon probe | Done (2026-11-22). B2 fails, B3 passes, and the Human chose B3 (D170). |
| T0b Rows of up to three (D177–D179) | Linux: earned (`64400bc`). Mac: the Human checked by hand (2026-11-23). |
| T1 The active viewer shown (D176) | Linux: earned (`9e450d5`). Mac: the adaptive outline was seen in the log (request 48). Step 208 has not been run. |
| T2 The bar's layout (D171) | Linux: earned (`98fc179`). Mac: step 211 passes (request 73). |
| T3 The downloads panel (D172) | Linux: earned (`2ae149f`). Mac: steps 90–95 have not been re-run with the panel (unchecked). |
| T4 The keys (D166) | Linux: earned (`0159aca`). Mac: step 209 passes in part (menu routes only). Steps 210 and 219 not run. |
| T5 Find, zoom, printing (D139) | Linux: earned (`5e4da66`). Manual steps 204–207 cover what tests can't see (B85). HOW.md says the Mac's find, zoom and print "passed at earlier requests", but no step-by-step record of that is in the repo. |
| T6 Trusted cookies and history (D167, D168) | Linux: earned (`5be15d9`). Mac: builds and `cargo test` pass. Step 214 (real sign-ins) not run. |
| T7 Home (D169) | Linux: earned (`6b54988`). Mac: Home's address passes as part of step 212 (request 73). |
| T8 Favicons (D170, B3) | Linux: earned (`a1875e9`). Mac: step 213 passes (request 73). |
| T9 Menus and settings (D180) | Linux: earned, as T9a `ab99c55` and T9b `cc17df7` (section 4). Mac: 216 passes; 212 and 215 pass in part (request 73). |
| T10 Known bugs on the way | F10 fixed and checked on the Mac. O18 not reproduced. O17 is the engine's. The click after re-show earned (`267e7ce`). |

**M5's fresh review** (part 2's check, item 4): four reviewers read `640cda9` (`M5-code-review.md`). R1–R3 are ruled and built (D182–D184). Broken items 1–6 and the lower list are fixed (`208a19f`, `ad5626d`, `ed85ef8`). The vestigial prose is fixed (`a4e7fd6`, `2441b0f`).

## 2. Planned and not done

| Item | Why / where it stands |
|---|---|
| **Part 1's own check (T16)** | Never recorded on its own. It was folded into M5's check (HOW.md). |
| **Mac manual-check steps for part 2:** 208, 210, 214, 219; the rest of 209, 212 and 215 | Not run. They need a person at the Mac: ⌘-click, real sign-ins, typing in a terminal. |
| **Step 64 on the amended build** (an unfocused page refused full screen), and the rest of D77's own list | Steps 59–63, 65, 66 and 105 are to be run with the amendment (HOW.md, Open work). Only step 65 is recorded on `1886189` (request 76, passes). Whether a refused page flashes is unchecked. |
| **Keyboard after a refused full screen** | The open question in the decisions log: does the address field stay closed? It was to be decided after a Mac check, but no record of that check exists. Unchecked and undecided. |
| **On-screen checks of B69 and B84** | B69 is "Search with…" removed from our views' menu (step 151). B84 is the pane drag's left move (step 41). Both are built on the Mac (request 74) and unchecked on screen. Request 75's "looks good, works well" is not itemised by step. |
| **Part 1 Mac steps never run** (HOW.md's list) | 50, 62 (the ⌘` part), 66, 86, 125, 132 (first half), 133, 134 (no Force Touch trackpad), 137 (no NTLM server), 150, 168, 169, 171, 188, 196 (items 4 and 5), 202. The coordinator's list left these out. |
| **The Mac's dialog-cap measurement** (D164) | Not measured. The smaller of the two systems' figures sets the cap. |
| **B68, VoiceOver names the bar's buttons** | Partly fixed (`c97445b`, `bc6dbb9`) and unchecked on screen. The Human moved it to M6 (not yet recorded, section 6). |
| **G34, a Settings button on the bar; the 600 px minimum width** | Closed for M6 by the Human (not yet recorded, section 6). M5 ships Settings in the menus only, with a 500 px minimum (D181). |
| **R4 / B21** (camera and microphone on macOS) | Still to rule. |
| **T10's O11** ("check Safari first") | Not checked against Safari. Recorded as B76, likely WebKit's. |
| **The macOS widget guard** (T3, Q37) | Not built (`guard_presses` empty, B73). |
| **Mutation testing of our own converter** | Not re-run since T24 replaced the converter. The four surviving mutants are on old lines. |
| **The redundant code from M5's review** | Still open: two zoom copies, three set-aside copies, the download answer written twice, overlapping pane scenarios (HOW.md, Open work). |
| **T19–T22 leftovers** | B29 (a full-screen race) and B24's cause are unconfirmed. B13, B30 and B31 wait on Mac steps 86, 66 and 35. B60 is unchecked (step 137). B64 can't be forced. |

## 3. Done but not planned

**Part 1: tasks added during the build** (each with the Human's yes)

| Item | Evidence |
|---|---|
| T19 Known bugs, Linux (parts A–C) | Earned (`595b93f`, `c4b86ce`). B37 was closed by T23 instead (section 4). |
| T20 Known bugs, macOS (B52–B66) | Merged `2ffc6b1`. Mac steps are listed in HOW.md's closed bugs. |
| T21 The block lists as they mean them (parts A–C) | Earned (`b75a1af`, `1929dc4`, `2761c09`). |
| T22 HOW.md's known bugs | Linux half merged (`004d674`). B29 is still open. |
| T23 Pastes as D36 now reads (moved from M7) | Earned (`6173906`). Mac: step 78 passes. |
| T24 Our own converter (D110 reopened) | Earned (`28f46d7`). MPL gone from `LICENSE`. |
| T25 The Mac session's failures (F1, F4, F5, F8, F9) | Earned (`5b143c5`). Mac steps 69, 115, 116, 129, 190 and 196 pass (2026-11-22). |
| T26 Clean-up; T27 the rename to Mako (D165) | Earned (`4f8995b`). Mac builds as Mako (requests 28–30). Step 203 passes. |
| Our own dialogs on Linux (Q20 b, changes D114) | Earned (`197cab3`). The first full suite with no failures: `69ac73f`, 1,741/0. |
| Dialog text (D164) | Earned on Linux (`fb3b4d4`). |
| O7 error pages (D174); F6 (D175) | Earned on Linux (`3ec00c3`). Mac: checked in part. |
| The rulings batches (Q6, Q10, Q17, Q18, Q27, Q30, Q34/Q38) | Merged. |

**Part 2 and the end of the build**

| Item | Evidence |
|---|---|
| **The pane drag rebuilt, three times, then the portion rule** | HTML rebuild `48d3837`, after the Human's Mac report. Pointer-event rebuild `ecb5aef` (D185, the Human 21:11). Portion of the row, the fitted copy and the scroll bar's room: `8f3f08b`, with `pane-drag`, `pane-ui-refresh`, `rows-drops`, `reorder` and `pane-ui` at 483/0. Mac: B84 unchecked on screen. |
| **Full screen: D77 amended** | Element full screen on for every page. A page that isn't shown and focused is taken straight out, and the keyboard goes back where it was. Merged `1886189`: 6 full-screen scenarios 128/0, `cargo test` 524, Clippy clean, four review rounds. Mac: built (request 76). Step 65 passes there. Step 64 is unrecorded. |
| **F11 / B67, the full-screen jump on macOS** | First fix `7813e89` (in `ad5626d`): still seen on the Mac (request 76). Cause from request 77's frames log: WKWebView's automatic top obscured inset of 32 pt until NSWindowDidEnterFullScreen. Second fix on `m5/f11` (`949c361`, prose `3378706`): set `obscuredContentInsets`. Compiled on the Mac (request 78) and reviewed. **Not merged; unchecked on screen.** |
| **F16, dividers on macOS** | `8d9a540`. The Human checked it by hand. |
| **M5's code-review fixes** | `208a19f`, `ad5626d`, `ed85ef8`, `43afbbe`, `d15353e`. Needed by the check's reviewer item, though not planned as tasks. |
| **The parallel runner (`--jobs`)** | `8db5e77`. The default is min(4, cores); `--jobs 2` on this box. |
| **`one_name_once` source check** | `b920aa1`, after a merge let favicons' `near` replace anchoring's. |
| **Harness fixes** | Logs kept on failure (`c774ab4`). OCR at both sizes (`3df36dc`). History and load-failure waits (`56552e2`). |
| **`m5/finalfix`: four test-only fixes for the final suite's four failures** (merged `7f6d863`; only `tests/integration/run.py` and `tests/support/server.py` changed) | Two tests out of date with the design: `shortcuts` lacked Home among the launcher's keys after `d097dd6` (`e93971a`), and `drop-preview`'s no-change drop fell past a boundary under the portion rule (`5fa4eb1`). Two races: `fullscreen-focus` read `/fs-delayed` reports in arrival order, not the page's (`fd5da74`), and `clear-data` read the history before the last visit was written (`5e8027f`). |
| **The docs copied into the repo; the licence (D161); the M5.5 draft (D187)** | `8a4893c`, `82c750b`, `fff19f1`. |

## 4. Done differently from the plan

| Planned | Built | Record |
|---|---|---|
| D77: the engine's full-screen setting off for every page but the focused one | The setting on for every page. A refused page is taken straight out after entry, on both systems. Neither engine has a public refusal before entry: WebKitGTK emits `enter-fullscreen` after the page is in, and on macOS the request shows only as `fullscreenState` leaves 0. A page sees full screen begin and end; a brief flash on macOS is possible (unchecked). | D77 (amended, the Human 2026-11-23) |
| T2's converter (Brave-derived, MPL) | Our own converter (T24, D110 reopened) | D110, T24 |
| T3: D158's engine part | Our own script, with pointer and scroll anchoring | T3 (Q1) |
| T17 on Linux: end WebKit's dialogs | Our own dialogs on Linux (Q20 b; D114 changed). A dialog shown after a navigation starts stays (Q21 reverted, D197). | D114, D197 |
| T18: a password kept until quit, not lost on a flip | Kept apart by trust (Q24). Within one view WebKit sends it to the folder and below (F5, B). Untrusted sign-ins go as cookies do (R1, D182), so "until quit" now holds for trusted only. | T18, D182 |
| T19's B37: fixed at its cause | Closed by D36's bracketed paste (T23). The cause is zsh's line editor. | B37 |
| D179: drop by inner area and edge band, with a line or highlight | A floating copy and a moving placeholder. Up and down by a crossing rule with hysteresis (path-dependent). Sideways by the portion of the row. | D185 (D179's wording changed) |
| T5: "WebKit's own find" | WebKit finds, in Mako's own find bar on both systems. macOS has no count. Linux shows a count, not "n of m". | D189 |
| T8 macOS: a hidden view per trust mode | A hidden view per page, released after its snapshot | decisions log 2026-11-23 |
| T9: one task | Split into menus (T9a) and settings (T9b). Settings is a page in a row; Keyboard Shortcuts and Clear Browsing Data are panels. | D188 |
| T4 / D166: pages take any key but the reserved set | macOS menus take every ⌘ command key first. On Linux, Back, Forward and Home go to the browser first. | decisions log; approved 23:35 |
| D175 (F6): a default-store sweep | Old stores deleted by hand once. No sweep. | D175 |
| Window minimum width 480 px | 500 px (D181) | approved 23:35 |
| How tasks run: a separate test writer; two review rounds at most | Part 2: one writer for tests and code, then a separate reviewer. Rounds beyond two went ahead under the Human's standing rule (2026-11-22 22:25). Per-task evidence is the task's own tests and touched scenarios, with the full suite once at the end (`f86fcac`). | decisions log; `M5-part2.md` |

## 5. M5's own check, item by item

| Item | State | Evidence |
|---|---|---|
| The full Linux suite passes | **Passes in two parts, not as one run on one tree.** `1886189`: 3,443 passed, 4 failed. All 4 were fixed on `m5/finalfix` with test-only changes. On `7f6d863`, the six affected scenarios (`fullscreen-focus`, `shortcuts`, `drop-preview`, `clear-data`, `menu-full-screen`, `downloads-panel`) ran under `--jobs 2`: 145 passed, 0 failed. The product code at `7f6d863` is the same as at `1886189`. No full run has been made on `7f6d863`. | Commit messages of `7f6d863` and its four commits; the coordinator's runs. Neither count is in HOW.md yet. |
| `cargo test`, source checks, Clippy | **Pass on Linux.** `cargo test` 524 passed on `1886189` and on the finalfix commits; Clippy `-D warnings` clean with and without test-hooks. | `7f6d863`, `1886189` Evidence lines |
| macOS build and `cargo test` | **Last recorded pass: `8f3f08b`** (request 74: builds, `cargo test`, Clippy). `1886189` was built and run on the Mac (request 76), but no `cargo test` result for it is recorded. `m5/f11`, on `1886189`, compiled at request 78. | HOW.md; `mac-results.md` |
| The manual check's new steps on the Mac | **Partly run.** Passed: 209 (in part), 211, 212 (in part), 213, 215 (cancelled only), 216, and 65 on `1886189`. Not run: 64 on the amended build (and 59–63, 66, 105), 208, 210, 214, 219, the rest of 209, 212 and 215, and the keyboard-after-refusal check. On-screen checks open: B67 (waits on `m5/f11`), B69, B84. B68 moved to M6. | `mac-results.md` requests 73–77 |
| A fresh reviewer finds nothing unrecorded | **Done for `640cda9`, with its findings fixed or ruled.** Code merged after `640cda9` (the pointer drag and portion rule, D77's amendment) had diff reviews of four rounds each, but no fresh project-wide read. | `M5-code-review.md` |
| Then the review phase, with the doc review | **The doc review was approved and merged (`d790bfa`) before `1886189`.** The records now lag the code (section 6). | — |

## Process findings

- **"Done but not planned" recurs, as in M4.** Part 1 grew by nine tasks (T19–T27) and four other pieces during its build. Part 2 adds the pane drag, rebuilt three times and then re-ruled. Full screen was redesigned (D77) and F11 fixed twice. M4's finding said the plan was too loose where it rested on unchecked assumptions about WebKit; it holds again here. The pane drag, full screen and F11 were each found on the Mac after "earned on Linux".
- **Per-task evidence by named scenarios let two tests sit broken until the final suite.** `shortcuts` was wrong from `d097dd6` (in `208a19f`) on. `drop-preview` was wrong from the portion rule (`8f3f08b`), and that merge's evidence didn't run it, though the review had named it as overlapping `pane-drag`. Both were tests out of date, not product bugs, but nothing caught them for a day.
- **Four merges have no Evidence line:** `48d3837`, `ecb5aef`, `ad5626d`, `208a19f`.

## Recommendation

**M5 is not yet earned.** The Linux side is as strong as two-part evidence allows. What still stands between M5 and earned:

1. **The Mac manual steps on the final merged build:** 64 with 59–63, 66 and 105 (D77's amendment); 208, 210, 214, 219; the rest of 209, 212 and 215; the keyboard-after-refusal check, with the Human's ruling on whether the address field should reopen; and B69 and B84 on screen. Also `cargo test` on the Mac at the final head.
2. **F11:** merge `m5/f11` and check it on screen (step 65's entry), or record B67 as open with the Human's ruling.
3. **The records brought up to the code** (section 6), including the M6 moves (B68, G34, 600 px), the final suite's numbers, and D77's status.

The Human can also choose:
- whether the part 1 Mac steps never run are accepted as left out, or required;
- whether a full Linux run on `7f6d863` is wanted, given that only tests changed since `1886189`;
- the ruling on R4 / B21.

## 6. Records found wrong or missing

- **HOW.md (from the doc review at `d790bfa`) lags `1886189` and `7f6d863`:**
  - it says D77's amendment is "not yet merged";
  - its latest full suite is 3,153/3 at `640cda9`;
  - B67 says "fixed in code (`7813e89`)", but request 76 saw it still;
  - the second fix (`m5/f11`) isn't mentioned.
- **WHY.md D77** Status still says "built on `m5/fsfix2`, not yet merged".
- **Not recorded anywhere in the repo:**
  - B68 moved to M6;
  - G34 (a Settings button on the bar) and the 600 px minimum width, closed for M6. HOW.md has no G34 and still shows D181's 500 px;
  - the `1886189` suite (3,443/4) and the six-scenario re-run on `7f6d863` (145/0).
- **The keyboard-after-refusal check has no manual-check step.** The decisions log cites "⌘L, type, a hidden page asks for full screen", but `manual-check.md` has no such step.
- **Part 2's Mac record lives outside the repo** (`/home/claude/m5/mac-results.md`). `M5-mac-sessions.md` stops at 2026-11-22 evening.
- **`M5-part2.md` Progress has no rows** for the review fixes, the pointer-event drag (`ecb5aef`, `8f3f08b`), D77's amendment, F11, F12 and O19. T10's row still says "F11, F12, O19 … in progress".
- **`m5/f11` branches from `1886189`, not `7f6d863`.** The difference is test-only, but it needs a merge.
- **The Mac's find, zoom, print and menu steps (204–207, 217):** HOW.md says they "passed at earlier requests", with no step-level record in the repo.
- **`manual-check.md` step 37** still says "macOS: there is no divider". F16 added dividers there.
- **HOW.md's open tag:** "[Agent to confirm the commit]" on the `640cda9` suite row is still unresolved.
- **`M5.md` cites files outside the repo** (`m5/mac-list.md`, `m5/muda-trust-review.md`, `claude/reviews/…`).
