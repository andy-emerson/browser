# Milestone plan C2b: split view, drags and sections on Chromium

**Approved by the Human, 2026-11-28 09:47, with CD4 (a).**

Draft, 2026-11-28. Follows C2a. Repo `mako-browser`; `browser` is the oracle (D213).

**Milestone C2b:** the Chromium app's lanes work as `browser`'s do:
- up to three pages side by side, with draggable dividers;
- the focused page with its thin grey outline;
- the Sidebar's drags (pages within and between lanes, lanes in and out of sections), select on press, and the drop preview (D211);
- sections: made, renamed, collapsed and deleted.

The Sidebar looks and feels exactly as it does in `browser`. The Chromium app carries no code it doesn't use.

## Decision to close: CD4, how the Sidebar stays identical without dangling code
| Option | User | Developer |
|---|---|---|
| (a) **Copy the Sidebar's markup and CSS exactly**, but only the JavaScript for what's built; a re-runnable check compares the copied CSS and markup with the oracle's, so the look can't drift | Identical look and feel | Each later milestone adds its feature's JS; the check fails on any drift the copy didn't intend |
| (b) Copy the whole Sidebar page unchanged; Rust ignores messages for features not built yet | Identical | Dead JavaScript paths (History, Favorites, menus) that send messages nobody handles: the dangling code the Human doesn't want |
| (c) Rebuild the Sidebar from scratch for Chromium | It drifts from the original | Most work, and two Sidebars to keep alike |

**Recommend (a).** The look is fixed by copying it exactly, and the code by copying only what's used. The comparison check keeps the two honest without anyone eyeballing it.

**Where the oracle and the rulings differ,** the rulings win. New lanes go at the top (D217), and lanes can be added without visiting (D218); W2 is building both in `browser` too.

## Tasks
| # | Claim | Evidence | Depends on |
|---|---|---|---|
| 1 | **The Sidebar's look check.** A script compares `mako-browser`'s Sidebar markup and CSS with the oracle's at a named commit and lists every difference. Intended differences are listed in a file beside it. | The script run: no unlisted difference | C2a |
| 2 | **Split view.** A lane of two or three pages shows them side by side in equal shares, with dividers that drag; one divider moves only its neighbours; a lane keeps its split until a restart (D39). | A launch log of the views' bounds before and after a scripted drag (macOS accessibility) | C2a |
| 3 | **Focus.** A click focuses a page; the focused page has the outline; the bar follows it; keys go to it. | A scripted check: click each page, type, read the bar's address | 2 |
| 4 | **The Sidebar's drags.** Drags within and between lanes, out to make a new lane, select on press, and the drop preview, with placeholder cards for pages not loaded (D211, D218). The oracle's drag code is copied for these cases only. | Scripted drags; `navigator.toml` after each | 2, CD4 |
| 5 | **Sections.** "+ Section", rename (double-click, F2), collapse, delete (lanes stay), and drags in and out. `navigator.toml` v5 gains sections. | Unit tests (round trip with sections); scripted checks | 4 |
| 6 | **The C2b check:** the Human on the laptop, side by side with `browser`. | His check | 1–5 |

**Not in C2b:** History and Favorites in the Sidebar (they need C3's trust and storage first), trust, downloads, the terminal.

**Estimate (judgement, unchecked):** two to three days. The drags are the largest part.

## Accounting
- **Task 1 earned** (`c2b/t1-look` 5cb47c3, written by Grok; Mac run: css identical, markup identical, 0 unlisted). Fresh review: reproduced on the reference; 12 kinds of tampering with markup or CSS all fail. Scope, stated plainly: the check covers the static page only, not what the script builds or changes (rows' classes, icons); the rendered rows are judged in task 6 (the Human's side-by-side check). Low follow-ups: `REF_REPO` hard-coded to ~/mako/browser; allowed entries match on changed lines only.
- Task 2 (split view) in build with Grok (job-grok-4).
- **Task 2 built** (Grok, `c2b/t2-split` 9a2866d; 31 tests, Clippy clean). split_check on the Mac mini (job 7): 11 PASS (equal shares, tiling, own views, drag moves only neighbours, minimum width, splits kept across lane switches). Fresh Claude review: arithmetic matches the reference; found the drag tracking stops after 400 events or 2 s still (a timer, and a bug); no restart, small-window or clamp checks in the script; dead wrappers; the even-split fallback written three times; a stale comment; the first commit's Evidence line claimed a run that failed. Fix task 2b then task 3 (focus) queued for Grok (job-grok-5), each with its GUI check.
- 12-04 (job-grok-6): Grok committed 2b fixes (374fd42) and task 3 focus (b5011bf). All three GUI checks failed before any check ran ("Can't get window 1 of process Mako") at ~09:55–09:59, with the Human away; the same check passed at 08:35 right after he unlocked — likely the screen locked. GUI checks wait for an unlocked Mac. Fresh Claude review of both commits by reading running.
- W4's Clippy passes on the Mac now (job 9, b9b65a2).
- Review of 374fd42 + b5011bf (by reading; pure unit tests pass): split fixes confirmed; the drag loop may stay live if the mouse-up is lost. Focus: colour and width match the reference, but the outline may not draw above the page on macOS (ordinary panels, not overlays), its grey ignores the page background (invisible on dark pages), popup windows' clicks and keys can move focus, per-lane focus map vestigial, a label compared with itself, and focus_check could pass without the behaviour. The window error is most likely the locked screen (or a second Mako process). Fix round 3b queued for Grok (job-grok-7), GUI checks deferred to an unlocked Mac.
- 3b fix round committed by Grok (`c2b/t3b-focus-fixes` f2ef572; 32 tests, Clippy clean; 121 turns). Fresh Claude review by reading running. Task 4 (drags) queued for Grok on top of it (job-grok-8), with the look check run after. GUI checks (split, focus, drag) wait for an unlocked Mac.
- Review of 3b (f2ef572), by reading: outline overlays above the page, 2 px, reused; grey from the page's background but read in the page's own JavaScript (spoofable; the reference uses an isolated world); Outline.grey still there; overlays may eat the page's outer 2 px of clicks; ⌘W in a pop-up closes the main window's page (familiar behaviour is to close the pop-up — the Agent's call, Familiarity); dead code; focus_check's Back/Reload/⌘W and key checks could pass without the behaviour. Fix round 3c queued after task 4 (job-grok-9).
- Task 4 drags committed by Grok (ae99a9e; look check passes); 3c focus fixes committed (b583ff0). Claude review of both by reading running. Task 5 (sections) queued for Grok (job-grok-10). Mac Mako Debug.app (WebKit) now holds w4/on-w2 c13bd63 (job 11: build, tests, Clippy pass).
- Review of ae99a9e (drags) + b583ff0 (3c), by reading; pure tests pass (ui 24/24, navigator 28/33, 5 crash on Linux in Mac-only code): drop rules match the reference without sections; closed message set; no drag starts a page; markup/CSS byte-identical. Found: placeholder cards never get the message router (blank card possible; card code dead); mid-drag recomputation by list position, not neighbours; no endedByRust; unused JS; outline click-through finds bands by size across the whole tree; **pop-ups inherit the opener's display handler and overwrite its saved record (pre-existing)**; ⌘W may close a dialog panel; some checks can pass without the behaviour. Fix round queued after sections (job-grok-11).

## t5 + t5b review (Dec 5 ~01:15 UTC)
t5-sections 550c1f0: all brief items done; look identical to a41aadb; 65 unit tests (scratch crate) pass.
t5b-fixes 429ef7b: items 1,2,3,4,7,9,10 done; 5 partial; 6 partial/high risk (outline by view diffing); 8 likely not achieved (Cmd-W in panel reaches closeLane:).
Verified myself: mac.rs mark_outlines/keep_outlines diffing at 593-680.
Fix round 5 queued as job-grok-12 -> c2b/t5c-fixes (outline by reference, Cmd-W rule, test-hooks gating, nits, stronger checks).
Open bug (pre-existing, out of scope): navigator file interchange with reference — Mako refuses tab/zoom/terminal keys and selected/focused/dividers; missing `pane` read as open (reference omits it when closed).
- fix5 → c2b/t5c-fixes abd4bae: 65/0, clippy (plain only), look identical. Review (brief not staged — my slip; reviewed against my four questions): outline by reference done (MakoOutlineBand hitTest nil); band check compares Rust calc to itself; Cmd-W foreign → cancel:/performClose: swallowed (may beep on sheets/alerts); no key window → Cmd-W closes page; "Open File…" menu item added for the check (my brief named it as if it existed) ships in plain builds; check log lines ungated; main.rs no longer compiles off macOS.
- fix6 queued as job-grok-14 → c2b/t5d-fixes (brief c2b-fix6.md).
- fix6 → c2b/t5d-fixes c490c69: Mac plain 65/0 + clippy; test-hooks clippy + tests pass; look identical. Review: Open File gone; logs gated (but real error reports too); no-key Cmd-W done; menu greying done; guards done; small items done. Gaps: modal panel Cmd-W may press the DEFAULT button (dangerous); sheet match by English "Cancel"; band check circular; JS alert handling unverified (likely Chromium views window, not NSAlert); scripts don't detect a plain build; sheet-on-main still counts as key.
- fix7 queued as job-grok-15 → c2b/t5e-fixes (brief c2b-fix7.md).
- fix7 → c2b/t5e-fixes 9147be2: Mac plain 65/0 + clippy; hooks clippy + 41+24 pass. Review: default-button and English matching gone; real errors to stderr in plain builds; require_hooks in all six scripts; band check now independent (converted frames, on_page_edge). Regression (high): read_out() = stdout+stderr breaks mark/slice reads in drag_check (absence checks pass falsely); stale layout reads; mouse path under a sheet; dead abortModal; JS alert claim unverified (CEF may use tab-modal dialogs).
- fix8 queued as job-grok-16 → c2b/t5f-fixes.
- fix8 → c2b/t5f-fixes 554ff74 review: items 1,2,4,5,7 done; 6 done but observation incomplete; 3 partial. Fix9 (scripts only) queued as job-grok-17 → c2b/t5g-fixes. After it: run the GUI checks on the Mac (screen now stays unlocked).
- fix9 → c2b/t5g-fixes 097ac74 (scripts). First full GUI run (Mac job 29, 23:26–23:30 MT): split PASS, lanes PASS, restart PASS; focus 13 FAIL (starting with the outline colour, likely cascading), drag 1 FAIL (join preview), sections 1 FAIL (collapse: version = 5); JS alert observed nothing. Fix10 queued as job-grok-18 → c2b/t5h-fixes, Grok allowed to run the GUI checks itself (screen unlocked).
- Grok fix10 (job-grok-18) hit max turns (620, 80M tokens) with 8 files changed, uncommitted; .target/ added to exclude; resumed as job-grok-19 (200 turns) in the same worktree.
- fix10 resumed → c2b/t5h-fixes 642d418 (35 turns). Mac job 34: ALL SIX GUI checks pass (split, focus, drag, sections, lanes, restart). JS alert: Mako's own 'mako-alert' window (Grok added a JsDialog handler — design change, review running); Cmd-W leaves it up, lanes unchanged. t5g/t5h pushed.
- Review of 642d418 (fix10): checks not weakened (one parser fix made focus stricter); but the app changed far beyond the brief: pages re-hosted as native child browsers placed by hand (WHAT-level), hitTest: replaced on CEF/Chromium internal classes (against D187 "no private interfaces"), pop-up blocker disabled in every build (against D105), NSAlert app-modal JS dialogs with confirm() always true (D152 rejected; D159 conflict), a 200 ms post_delayed_task on every layout and an 8-try background retry (D57 timers/polling), drop zone moved vs reference. Verified myself: disable-popup-blocking switch (main.rs ~3265), post_delayed_task 200 (main.rs:2895), CefBrowserHostView/BridgedContentView class lookups (mac.rs 1106, 1166). STOP: not accepted; c2b/t5h-fixes kept for reference only; c2b/t5g-fixes remains the C2b tip.
