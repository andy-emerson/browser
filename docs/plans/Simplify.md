# Milestone plan: Simplify

Approved by the Human on 2026-11-09. This plan is the boundary of consent for the build.

## Progress

- **T1 earned** (2026-11-09): on master `c9b72dd`, both builds without warnings; `cargo test` 273 passed, 0 failed; integration suite 642 passed, 0 failed.
- **T10 earned** (merged from `simplify-tools`): `tests/complete_items.rs` checks every block in an enforced list of files (18 today) parses alone as complete items; a self-test and two hand-made splits are caught. 7 files with 44 split blocks are left for T11–T14.
- **T8 earned after two review rounds:** `tests/tangle.rs` went from 52 tests in 824 lines to 22 in 504. A mutation run catches 66 of 68 breaks; the 2 uncaught each remove one of two guards for the same thing. Fence-layout edge cases and the non-UTF-8 name error are left to the parser cross-check.
- **T2 earned after two review rounds** (merged from `simplify-req`): tests first (`eb8547e`, `2f78091`, `b24cc20`), code `250d760` and `0c58356`. Full suite 689 passed, 0 failed (writer); the Agent re-ran `cargo test` (239 passed, 0 failed), the build (no warnings) and the request scenarios (75 passed, 0 failed). The reviewer probed more than 30 routes from a public page to the local machine; none reached it. Code lines: `policy` 112→65, `content_rules` 69→64, `navigation` 102→21, `views` 231→223, `main` 966→960, `platform/linux` 395→360, `platform/macos` 279→269. A harness flake was seen once: `run.py` read the event log mid-line (`JSONDecodeError` in `pane-ui-refresh`); to record in HOW.
- **Merged master `23c0b2c`** (T2, T6, T7, T8, T10; two prose conflicts resolved by the Agent): builds without warnings; `cargo test` all pass (library 163, tangler 22, parser cross-check 4, complete items 2 + 1 ignored, and the small targets); full integration suite 764 passed, 0 failed.
- **T9 earned after two review rounds** (merged from `simplify-move`, commits `4b30674`, `67bd577`, `20bf7ca`): a pure move, verified by comparing every line of code before and after (6627 → 6602 code lines: module declarations, two duplicate `use` lines and redundant `use super::*;` removed). The same 200 unit tests by name; full suite 764/764 (writer), 763/764 on the reviewer's run with a timing flake in `focused-page` (D42 check, 1.5 s window) that passed 3 of 3 alone. Renames: `navigation::Navigator` → `ViewNavigator`, `paste::check` → `check_paste`, test helper `split` → `split_address`. `no_bridge` now forbids every item of the IPC section. Done differently: all of `views` went to the wrapper (its rule-like parts need binary-only types) and nothing moved out of `main`; `lib.md` and `testlog.md` stay as small files; the complete-item check temporarily covers fewer files (T11–T14 restore it); the Windows library check wasn't run (toolchain not installed).
- **T15 earned after two review rounds** (merged, `a17ad3e`, `da96f80`): `docs/manual-check.md`, 71 steps plus a macOS-only section, replaces the three old checklists; runs against a scratch data folder; its setup block was run in a scratch HOME (13 files, the local server's `/slow` and `/redirect` work). Not run against the browser; that is the Human's Mac check.
- **D64 done** with T8: the equivalence checker, its tests and the `proc-macro2` dev-dependency are gone (comment-only edits to `build.rs` and `tangle.rs`). The project copy of `code/` still holds the two checker files, to delete at the next sync.

## The milestone

**Claim.** The browser behaves as `WHAT.md` describes after today's decisions, and its code is built the way `WHAT.md` and D62–D63 describe:
- the security code that repeats what WebKit already refuses is gone (D20, D60);
- the local-network guard, plain HTTP on the local network, typed addresses and full screen work as D9 and D20 say;
- the code is in four parts (main, UI, viewer, wrapper), in the literate style of D63;
- the tangler's tests are trimmed, the equivalence checker is retired (D64), the old cookie folder is deleted (D65), and B12 is fixed;
- everything M1–M3 earned still holds, except where today's decisions change it, and each such change is listed.

**Milestone check.** On Linux:
- the full test suite passes, with every changed expectation traced to a decision;
- the plain binary has no test hooks;
- every source block passes the complete-item check (T10);
- no platform code sits outside the wrapper;
- a fresh reviewer, who sees only the code, `WHAT.md` and this plan, finds nothing broken, unused or redundant that isn't recorded.

macOS is checked by the Human afterwards, together with M1–M3 (T15).

## Decisions

- **Closed for this milestone:** D1, D3, D9, D16, D20, D30, D60, D62, D63, D64, D65.
- **Deferred, not built here:**
  - G20 (drops onto the terminal, at M5);
  - form and function (after the macOS check);
  - how pages leave a pair, and where new rows go (D40 and D43, after the macOS check).

## How each task is run

- **Tests first.** For every behaviour change, a test writer, not the code writer, adds the test, and it is shown to fail on today's code before the code is changed.
- **Separate review.** Each diff gets a separate reviewer, who sees only the claim and the diff. Two rounds at most, then the cost goes to the Human.
- **Moves don't change tests.** A structural task changes no behaviour, so the suite is its evidence, unchanged.

## Tasks

| # | Task | Claim | Evidence | Depends on |
|---|---|---|---|---|
| T1 | Baseline | The suite passes on master before any change. | A full run, its counts recorded here. | — |
| T2 | Requests (D9, D20, D60) | **Cut:** our code no longer refuses page-started `file:` and `data:`, app-launching schemes or mixed content, and no longer tracks which page started a navigation; WebKit still refuses each one. What's left of `navigation` is the user's-navigation mark. **Local-network guard:** public pages' images, scripts, fetches, frames and WebSockets to the local machine and network are refused; links, redirects and sign-in callbacks to `localhost` open; local apps reach the local network; the content rules do only this, and PDFs display (B11). **Plain HTTP** opens for the local machine and network, typed or linked; public plain HTTP is refused. **Typed addresses:** `javascript:` and URLs with credentials are refused; `file:` opens; a file page counts as public to the guard. | Scenarios written first by a test writer, each with a positive control, failing on today's code where behaviour changes. Every refusal left to WebKit is still observed from outside (no request in the server's log, or WebKit's error page). | T1 |
| T6 | Full screen (D20) | A page can go full screen. A short notice says Esc exits, and Esc always exits, even if the page tries to keep the key. | New scenarios on Linux. If full screen can't be driven under the test display, that's a stop. | T1 |
| T7 | Small items | The old `site-data` folder is deleted at first launch (D65). A navigator file with out-of-range ids is set aside, as D31 does (B12). The equivalence checker and its tests are gone (D64). | New tests for the first two, written first. The test count drops by the checker's tests. | T1 |
| T8 | Trim the tangler's tests | Each tangler rule and each guarantee (line mapping, tests compiled only for tests) is tested once, and each test fails when its rule is broken. Duplicates are removed. | A mutation run on `tangle.rs`: every rule broken in turn, each caught. Before-and-after counts recorded. | T1 |
| T9 | Move into four parts (D62) | The code sits in `main.md`, `ui.md`, `viewer.md` and `wrapper/` as `WHAT.md` lists, with tests beside each. No behaviour changes. | The full suite, unchanged, passes. No `cfg(target_os)` outside `wrapper/`. | T2, T6–T8 |
| T10 | The complete-item check | A test confirms every `rust` block in the source is one or more complete items on its own. | The test fails on a block deliberately split mid-function. | T1 |
| T11–T14 | Rewrite each part in D63's style: main, UI, viewer, wrapper | Every block is a complete item in reading order, with its reason before it. Long functions are split into named subfunctions. Every test says what it proves and what would make it fail. Each document opens by naming its place in `WHAT.md`. No behaviour changes. | The full suite passes, unchanged. T10's check passes. A reviewer reads each document for D63's rules. The Human's reading in the review phase is the final judge. | T9, T10 (the four run in parallel) |
| T15 | One macOS checklist | A single manual check for M1, M2, M3 and Simplify on macOS, replacing the three separate ones. | The document, reviewed against `WHAT.md`. | T2, T6, T7 |
| T16 | Milestone check | As above. | The check's results, recorded in `HOW.md`. | All |

## Stops named in advance

- Full screen can't be tested on Linux (T6).

## Order

T1; then T2, T6, T7, T8 and T10 in parallel, in separate working copies (T2 holds the request files: policy, content rules, navigation); then T9; then T11–T14 in parallel; T15 alongside; T16 last.

Approved by the Human on 2026-11-09 at 17:25, with T2–T5 merged into T2.
- A part's rewrite can't keep behaviour unchanged without a design change (T11–T14).
- Any task touching `WHAT.md`'s design beyond what's listed here.

- **T16, the milestone check, on master `0d252cb`:** both builds without warnings; `cargo test` 199 passed, 0 failed; full integration suite 764 passed, 0 failed (two display start-up retries); every source passes the complete-item check; the plain binary holds no test hook (`UB_DATA_DIR` is its only `UB_` name); no `cfg(target_os)` outside `src/wrapper/`; the fresh project-wide reviewer found nothing broken, and its unused, redundant and stale findings are recorded below. Not met as worded: "no platform code sits outside the wrapper" (13 `#[cfg(unix)]` pty items in `viewer.md`). **Simplify is reached on Linux, subject to that ruling;** macOS is the Human's check (`docs/manual-check.md`).

## Notes for the review phase (done differently or found)
- **T2 review round 1:** no route from a public page to the local machine found (probes in the reviewer's report). Found:
  - B1's reach grew: any local app (not just loopback) now gets the local-network exception, so a public frame inside a router page can reach the whole local network. HOW's B1 needs widening.
  - Typed `data:` and `mailto:` URLs are now allowed (D20 didn't name them). Ruled by the Agent under Familiarity (other browsers allow them typed); to confirm with the Human.
  - A redirect to a URL with credentials is followed with the credentials stripped by WebKit (nothing disguised); `policy.md`'s prose to say so. `views.md`'s "every navigation goes through judge" to allow for wry's no-URL case.
  - Typed local-network addresses without a scheme got `https://`; changed to `http://` under D9 and Familiarity (round 2, test-first).
  - The M1/M2 manual checks expect typed `file:` to be refused; T15 replaces them.
- **T7b:** two new unit tests contradicted each other. Ruled: the damage rule stands; a file the browser saves can only reach the last id after about a billion rows, an accepted limit. A version-1 id change the code writer made only to meet a test count was reverted.
- **Found by T15's review, for HOW and WHAT at the review phase:**
  - New bug (likely, unverified): on macOS, wry 0.57.1 grants camera and microphone requests when no permission handler is set (macOS 12+). The M5 spike's "WebKit refuses permissions" was observed on Linux only. Privacy; to fix in M5 or sooner.
  - On macOS, typed `file:` URLs may not open (wry uses `loadRequest` for every URL).
  - WHAT overclaims: the macOS menu bar (no menu is built; ⌘Q, ⌘C and ⌘V may not work); "the browser writes only `navigator.toml`" (it also writes `content-rules` on Linux); the built map is stale after T9. HOW still names the deleted manual checks. B18 isn't in HOW's bug table.
- **From the T11–T14 reviews, for HOW:**
  - Test gap (predates Simplify): changing `rsplit_once('@')` to `split_once('@')` in the UI's `typed_host` isn't caught by any unit test.
  - `tests/no_bridge.rs` and `tests/no_timers.rs` read only named function bodies, so code split into helpers escaped `no_bridge` (fixed in T14 round 2 by extending it); `no_timers` reads only `compile_content_rules`.
  - macOS `watch_full_screen` and `catch_termination` stay over the ~40-line guide until the file can be compiled on a Mac.
  - The viewer keeps the Unix-only `mod device` as one ~135-line block (a module can't be split across blocks).
- **T11–T14 earned after two review rounds each; merged** (`aeaf6fa`, `96fbb5d`, `33a411e`, `b18146e`). Every source now passes the complete-item check, and `tests/complete_items.rs` holds every source to it and fails on an unlisted one (`0d252cb`). Reviews found one behaviour change (the window destroyed earlier at shutdown, restored) and `no_bridge` blind to split-out helpers (it now follows same-file calls). The viewer's Unix-only pty items are now separate top-level `#[cfg(unix)]` items.
- **Windows check (D49):** never run in this milestone (no Windows target installed). The T13 writer notes the library probably doesn't compile for Windows anyway: `Pty` uses Unix-only handle types outside `#[cfg(unix)]`, as before Simplify. D49's "the shared library is compiled for Windows as a check" is unverified and probably false: for HOW.
- **Code lines (code only, not prose), measured:**

  | | M3 (`c9b72dd`) | After Simplify (`0d252cb`) | Change |
  |---|---|---|---|
  | Browser (product Rust) | 3,120 | 3,599 | +479 (+15%) |
  | Unit tests | 3,634 | 3,373 | −261 (−7%) |
  | `tests/*.rs` | 1,717 | 1,368 | −349 |
  | `examples/` | 1,285 | 1,032 | −253 |
  | Integration (`run.py`, Python) | 3,658 | 4,530 | +872 |

  Product code by stage: T2 −188 (3,120 → 2,932); T6/T7 +353 (full screen, mostly platform code on two platforms); T9 −18; T11–T14 +332 (one `impl` block per method, split functions' signatures). The Agent's estimate was −150 to −250 for the product and −1,600 to −1,800 for all Rust; the product grew instead, and all Rust shrank by about 4%. The miss: full screen cost far more than the 60–80 lines estimated, and the rewrite added about 10%, not 2–4%.
- **T16 fresh project-wide review (code, WHAT and the plan only):** nothing broken; every Simplify behaviour traced through the code. Recorded, not fixed (outside the plan's tasks; for the Human at review):
  - **WHAT vs code:** WHAT says each part has a `.tests.md` (only `ui` and `viewer` do); WHAT gives the viewer the full-screen notice (it's in the wrapper and main) and contradicts itself on where typed addresses are checked (the check is `viewer::check`, called by main; `ui::normalize_input` only shapes text); WHAT doesn't list `lib.md` and `testlog.md`.
  - **Platform code outside the wrapper:** 13 `#[cfg(unix)]` pty items in `viewer.md`. Meets the letter of "no `cfg(target_os)` outside `src/wrapper/`", not the milestone check's "no platform code outside the wrapper"; with `Pty` holding Unix-only types, `lib.md` and `wrapper/mod.md`'s claim that the library compiles for Windows is false.
  - **Unused:** `viewer::prepare` and `ui::Navigator::focus` (tests only); four of five spikes in `examples/` (only `spike_pane_drag` is used; `spike_stores` tests the replaced persistent store; two spikes' comments are false); `RULES_TIMEOUT` still forbidden in `no_timers.rs` though gone; the plain build still computes a resize log nothing writes.
  - **Redundant:** `ui::Typed`'s two variants carry the same field; `FullScreen` and `MainLoad` defined identically in both platform files; `MAX_URL_BYTES` aliases `MAX_URL`; two layers of layout types; typed URLs checked twice on one path; two authority-cutting functions; full-screen state tracked in three places.
  - **Stale prose:** citations of replaced decisions (`index.html` D33, D53 for D54; `linux.md` D10, D26); `viewer.md` says `ui.md` uses `is_loopback` for the scheme (it's `is_local_network`); changelog prose in `wrapper/mod.md`; `main.rs`/`lib.rs` names in the wrapper and `testlog.md`; "terminal entry" in `viewer.md`; `no_bridge`'s test name says "chrome view".
  - The reviewer's build filled the disk once (47 MB free); its folder was deleted. The full suite running alongside showed no failures from it.
- **Follow-up cleanup, approved by the Human on 2026-11-10 at 06:52** (outside the original task list): step 1 remove the unused code and duplicates the T16 reviewer found (running, branch `cleanup`); step 2 group closely related methods per `impl` block (waits for the Human's approval of a D63 wording change: "Every code block is one complete item, or a few closely related items, such as two or three methods of one type that serve the same step, that read together under one reason."); step 3 fix the stale prose (a documentation pass). Each step reviewed separately; full suite at the end.
- **Design question raised by the Human (07:08), for HOW:** full screen could rely on WebKit more if the window were built differently (today the window holds several web views placed by our code, so our code must lay out, hide and restore them). To consider with form and function.
- **Rulings of 2026-11-10, 07:52–08:31** (the Human):
  - No line budget. Every feature gets exactly the code it needs, and no more; boilerplate is called out before it is added.
  - Inefficient code is defined as "code that could do the same job, as clearly, with less"; the reviewer writes the shortest clear version and reports the difference.
  - Step 2 (grouping `impl` blocks) is running on branch `cleanup-impl`.
  - Full screen in its own window (D66) is approved; its tests are being written first (branch `fs-window`), and it is built after step 2.
  - The test review's findings are all approved, except those that conflict with the architecture study's outcome. Findings that can't conflict start now; those the study shows don't conflict are pre-approved; only conflicts go to the Human. The full-screen findings go with D66's tests. The test gaps the review found are not yet ruled.
  - Loading state follows the engine (the study's finding 13), not our own tracking.
  - Problems only a Mac can show are handled at the Human's macOS check, not guessed at now.
  - The architecture study's options (A to D) are with the Human. The Human's lean: the duplication goes from `main`, not from the UI or viewer.

- **Rulings of 2026-11-10, 08:37** (the Human): the architecture study's options are steps, and the choice is where to stop. Do A, then go straight into B. After B, study C again with what A and B taught. D is dropped: it moves code around for no user gain and more developer complexity. D58's guarantee (signals handled from the first line of `main`) is kept, so A leaves out the study's finding 6. `dispatch2` for macOS signals: pros and cons asked for, not yet decided.
- **Ruling of 2026-11-10, 08:59** (the Human): macOS signals use `dispatch2` (already compiled in through tao), added to `Cargo.toml` as a direct dependency; part of step A, checked at the macOS check. Its WHY entry is drafted in the review phase.
- **Cleanup step 2 earned** (2026-11-10): `impl` blocks 122 → 82, fast-forwarded onto `cleanup`. Code lines −42 (main −24, ui −10, viewer −4, linux −2, macos −2); prose −15. Writer: builds without warnings, `cargo test` 199 (same names), integration 830/830, item listing identical. Separate review: tangled items byte-identical (798 lines), D/B/G references identical, macOS parses; three minor prose reading-order points left for the prose pass (macos.md's "Every view is built as a child" now above `new`; `from_toml`'s repeated `continues` sentence; long merged paragraphs in main.md). The Agent's earlier "~120 lines" for this step was wrong: each merge saves about one code line.
- **D66 tests earned** (`fs-window`, rebased onto step 2 as `a1a0d1a`): the three full-screen scenarios rewritten, 15 of 66 checks fail on the old code (no second window, our notice shown, bare `f` exits). Scenario code 362 → 473 lines (window and screenshot helpers, the page's own exit, `f`). Code writer running.
- **Rulings of 2026-11-10, 10:37** (the Human): deprecated features of a package are untrusted, like experimental ones (WHY's trust model); D66's use of the deprecated `gtk_widget_reparent` must go (sent back to the writer). The sender check is removed (D67), its absence recorded with a reopen trigger; done in step A. The bar's navigation test hook is extended to the pane and the terminal (step A). Camera and microphone: the Human tries them at the macOS check; a failure there may be the Mac's own settings, so it is looked into before it is called a bug.
- **Ruling of 2026-11-10, 10:40** (the Human): Linux tests use WebKitGTK's fake camera and microphone (`enable-mock-capture-devices`, test builds only) to check both are refused; part of step A's test hooks. On macOS, a fake-device pre-test is used too if a stable equivalent exists, before the real devices at the macOS check.
- **For step A's review:** the pane refuses an outside drop twice: the GTK drag guard (`guard_drags`) and the pane page's own `dragover` (`assets/chrome/pane.html` line 218, dropEffect `none` when no drag started in the pane). Found by the gap tests; the `drag-refused` checks test the guard, the dropEffect checks what the user sees. Whether one layer goes is for step A.
- **Ruling of 2026-11-10, 12:20** (the Human): the minimum WebKitGTK is raised to 2.40, so the deprecated `run_javascript_in_world` is replaced by `evaluate_javascript` (crate feature `v2_40`). Its WHY entry is drafted in the documentation pass.
- **D66 review round 1** found: the page comes back blank when its place equals the monitor size (the monitor sizing rested on a coincidence); `run_javascript_in_world` deprecated; the saved position kept twice; each main-window layout resizing the full-screen page; the logged-layout checks vacuous. Tests for each written first (`fd0759c`). Redraw options spiked; the choice (one-pixel allocation, which rests on undocumented WebKit behaviour guarded by the same-size test) is with the Human.
- **Ruling of 2026-11-10, 12:26** (the Human): full screen follows each engine (D66 rewritten, option E): macOS WebKit's own window; Linux the main window full screen showing only the page. The separate-window design on Linux is dropped (blank-on-return with no stable fix). The layout leaves a full-screen page alone (kept). Linux checks being rewritten first.
- **Ruling of 2026-11-10, 13:07–13:19** (the Human): test proposals 1–4 approved (1 done, `c861188`); mutation testing approved. A caught mutant counts as showing a check can fail (rule 27). cargo-mutants runs on the tangled code, in the background, never holding up work. Proposal 6 (harness waits on events, not timers) was explained as the removal of timers; not yet ruled.
- **D66 built (option E)** on `fs-window`: `12c76ca` (WebKitGTK 2.40), `31cada0` (Linux the engine's way), `b5f36ea` (macOS layout left alone, from the diff review). Full-screen scenarios 75/75; code −146 lines against `13b544a`. The diff review's fix read by the Agent: correct. Merge into `cleanup` waits for the harness writer, who is working in that tree. macOS unchecked.
- **Test harness and mutation testing merged** into `cleanup` (`51de448`, `5744aa5`): runs need no lock, two at once, each isolated; `falsify.py` runs a task's breaks with a baseline; `tests/mutants.sh` runs cargo-mutants on the tangled library (unit tests) or on main and the Linux wrapper (`--integration` scenarios), reporting misses by `src/*.md` line. A whole-library run is going in the background.
- **Ruling of 2026-11-10, 14:51** (the Human): mutation groups 1 (limit edges, 12) and 2 (terminal error paths, 15) fixed now; then `cleanup` merged into master after a full suite run; groups 3 (`Ended::notice`, check with integration mode) and 4 (`OnExit` two-form trait) go into step A; then step A starts if no major issues.
- **Merged to master** (`91d7575`, fast-forward from `cleanup`): full integration suite 705/705 on `cleanup` before groups 1–2 (unit tests only); after them `cargo test` all pass (lib 157), no warnings. Mutation groups: 1, 9 caught and 5 equivalent; 2, 15 caught, 1 equivalent (`POLLHUP|POLLERR`), 1 unreachable guard (`Interrupted` on a non-blocking read) moved to step A with groups 3 and 4.
- **Step A started** (the Human, 15:25): code on branch `step-a`, new checks for the two hooks on `step-a-tests`.
- **Step A built** on `step-a` (`e6b9ca8`): 11 tasks, code 3358 → 3278; diff review found no behaviour defects; 12 surviving mutants closed (4 by existing scenarios, 8 by new checks, incl. group 3). Waiting on the Human: hand-edited `javascript:` in the navigator file (task 1); D58's macOS gap with `dispatch2` (task 11). Not listed by the writer: macOS loading now shows from load start and clears on failure (follows the engine).
- **Rulings of 2026-11-10, 19:21** (the Human): both recommendations accepted. Saved `javascript:` addresses are judged by the engine only (D20 updated). D58 reworded for macOS's instant before `dispatch2` registers its sources. **Step A merged into master** (fast-forward); `cargo test` all pass after the prose fix; the full suite runs once at the end of the batch, after step B.
- **Step B started** (the Human, 19:27) on branch `step-b`.
- **Rulings of 2026-11-10, 22:30** (the Human): step B's moves 1–3 kept (code 3278 → 3322, +44: the result types the library returns so `main` can log and push; the study's estimate of −80 to −100 was wrong), to be trimmed in the remaining inefficiency pass. Move 4: option A, the Unix-only pty items in `src/wrapper/unix.md`, compiled into the library by `#[path]` (+7 lines); WHAT's description of `src/wrapper/` changes in the documentation pass.
- **Move 4 done** (`1360d5d`): option A, code 3322 → 3329; `viewer.md` has no `cfg(unix)` left. Step B in all: 3278 → 3329 (+51).
- **Step B merged into master** (fast-forward to `7505d2a`): diff review of the moves and of the test changes found no behaviour change and no lost assertion; fixes in `6ee041c` (+16: `Ui` methods) and `7505d2a` (tests). `cargo test` lib 173. Browser code after step B: see next entry.
  Browser code after step B: 3345 (step A start 3358; step B +67 on 3278).
- **Ruling of 2026-11-10, 23:45** (the Human): order is the inefficiency pass and its merge; then the full suite and the study of step C at the same time; then the Human decides whether and when to build C; then the documentation pass and the Mac check in the order that decision sets.
- **Inefficiency pass done** on `ineff` (`8d7edc9`): 17 findings committed, 3 skipped as already gone (6, 11, 14, 18 checked); browser code 3345 → 3254 (−91), chrome page scripts 300 → 286. Library mutants 25 caught, 0 missed; integration 29 caught, 2 missed (`install_url_watch` → nothing; `arrange`'s full-screen filter `&&`→`||`), with a test writer on both. The first writer stopped at 23:41 and wasn't noticed until 07:11; restarted at 07:29 with half-hourly checks.
- **Inefficiency pass merged into master** (fast-forward to `ac35f08`, with two stale-comment fixes from its diff review). Its missed mutants: `install_url_watch` is caught by `address`; the `arrange` filter mutant is unreachable except in a race (B29).
- **Ruling of 2026-11-11, 11:43** (the Human): step C is off the table (the second study measured about +2 lines net, no new testability, a new risk to D58's save). Reopen if a third kind of view, or new per-page state, appears.
- **Batch check:** full integration suite on master `ac35f08`: 724 passed, 0 failed, no reruns needed.
- **Prose fixes merged into master** (fast-forward, 11 commits): 26 corrections from the prose check, approved by the Human; diff review found nothing untrue and no code changed. B30 and B31 added to HOW.
