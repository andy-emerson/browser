# M4 review: the delta against the plan (draft for the Human)

Drawn from `claude/plans/M4.md` (tasks, progress, amendments), the T13 and T14 records, and `m4/merge` at `807f4f0`. Classification is the Agent's; the Human corrects it.

## 1. Planned and done

| Task | Evidence |
|---|---|
| T1 Baseline | master `a18891e`: suite 732/732, `cargo test` ok. |
| T2 Downloads (D94, D101, D104, D128) | Linux: earned, 3 rounds. Mac manual check: 74, 76–80, 82 pass; the resumed-download crash found and fixed (`807f4f0`, confirmed by the Human). |
| T3 Pop-ups (as D126, D142) | Linux: earned. Mac: 84–87 pass; dialogs in-view (T16). |
| T4 Drops (D97, D143, D144, D147, D148) | Linux: earned. Mac: 88, 89 and the file parts of 92–93 pass. |
| T5 New (as D118's launcher) | Linux: earned. Mac: the launcher works (72, and New in 103). |
| T6 The engine's own behaviour (D95, D99, D100) | Linux: earned. Mac: 96–98, 100 pass. |
| T7 The `adblock` crate's trust check (D110) | Earned (no platform code). |
| T8 Lifecycle triggers | Linux: earned (faked wake by test hook). |
| T10 Lists, conversion, blocking (D102, D103, D120, D137) | Linux: earned; kept under D154. Mac: 107 (second half), 108–110 pass. |
| T11 Updating (D103, D150) | Linux: earned after merge (`d41f8af`, review found nothing lost). |
| T12 Measurements | Linux: `docs/measurements-m4.md`, re-run by the Agent. |
| T13 The manual check | Written, reviewed (11 findings fixed), run on the Mac 2026-11-17 (`/home/claude/m4/t13-results.txt`). |
| T14 The milestone check | `807f4f0`: Linux suite 1,390/1,390, `cargo test` 261/261, `no_timers`, `complete_items`, `no_bridge`, `test_hooks` (plain and hooks) pass; macOS builds without warnings, `cargo test` 252/252. |

## 2. Planned and not done

- **Real waking from sleep on the Mac** (T8's evidence; manual steps 111–112). Needs the Human at the Mac.
- **T12's macOS compile-time number.** Not measured.
- **Manual-check steps not run on the Mac:** 91, 94, 95, 99; the text drags of 90/92/93; the pairing half of 103; the first-minute half of 107. **Step 117 can't be judged on a Mac** as written: the block lists stop the pop-up `ads.html` itself.
- **Clippy's findings reviewed one by one (D85):** 5 warnings at `807f4f0`, not yet put to the Human.
- **Items parked by the Human's choice (2026-11-15), status to confirm:** T2: the folder when the system sets no Downloads folder; a cancelled download's partial file. T3: the sign-in window's row after it closes itself; dialogs without a click. T8: late registration; no system bus; where the registry lives.
- **The fresh project-wide review** of the code since part 2 (T16, `807f4f0`): running now.

## 3. Done but not planned

- **T15** What's under the pointer stays still (D127, D132, D135, D140). Added by amendment 2026-11-15; six rounds; earned on Linux with a known gap; Mac 113–116 pass.
- **T16** macOS dialogs drawn inside the page's view (D152). Added when T13's review found B49; three rounds; Mac: works, keys don't reach the page.
- **T17** One trust switch (D154). Added by the replan 2026-11-17; three rounds; Mac 101–106, 108–110 pass.
- **The D151 merge rounds** (four rounds, then measured and replaced by D154).
- **The M4 code review**, parts 1 and 2, and its proposals document with rulings (most of the proposals go into M5's first task).
- **The wry study** (G27, `claude/research/G27-wry-study.md`).
- **Mutation testing** of the converter and anchoring (`/home/claude/m4/mutants-report.md`); not yet reported to the Human.
- **B45's notices test fix** (`eaa3f0a`).
- **A test-log event `engine-load`** (in `807f4f0`, for the "click after a download" bug).

## 4. Done differently from the plan

- **Trust.** Planned: a shield showing the focused page's site, toggled by origin, remembered across restarts in its own file (T9, D107). Built: one switch for the whole open web, untrusted at every launch, no trust file; a flip ends every web page (D154). The milestone claim's "Trust, minimal" bullet no longer describes the build.
- **Pop-ups.** Planned: any new page other than a sign-in window becomes a row that waits unloaded (D96, D105). Built: follow the engine; the link decides (D126, D142). The claim's "Pop-ups" bullet no longer matches.
- **New.** Planned: an empty page with an address field (D98). Built: a launcher with a Terminal button, typing in the bar (D118).
- **Downloads.** Interrupted downloads per D128; macOS dialogs in the view rather than wry's (D152).
- **Blocking.** Lists compiled in a helper process (D137); the last accepted rule set kept (D120); a newer set swapped into living untrusted stores (D154 as amended); macOS minimum raised to 13 (WR-P4).

## Process findings

- Three tasks were added during the build (T15, T16, T17), and one was replaced (T10's per-page trust). Recurring "done but not planned" means the plan was too loose where it rested on unchecked assumptions about WebKit: per-page rules and dialogs both turned out differently once built.
- The two-round review limit was exceeded, each time with the Human's go-ahead, in T2, T9, T15, T16, T17 and the D151 merge: about a third of the tasks.
- The Mac was reached late (one session, near the end), so Mac-only bugs (B49 dialogs, the resumed-download crash) surfaced after their tasks were "earned on Linux".
