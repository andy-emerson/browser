# M6 review, steps 1–3 (draft for the Human)

Drawn from the commit log of `m6/merge` (head `0b7d942`) and the decisions log (`claude/reviews/M6-agent-decisions.md`). Task numbers are the plan's (`claude/plans/M6.md`) and its amendment's; branch names sometimes number differently.

## 1. The claim, as evidence

M6's check has four parts.

| Part | State | Evidence |
|---|---|---|
| The full Linux suite passes, every changed expectation traced to a ruling | **Nearly:** 3950 passed, 1 failed | `full-0b7d942.log`. The failure (click guard, own-anchoring) passed 4/4 when re-run; a different timing check (≤20 ms on 10,000 paragraphs) failed 1 in 4 there, 0 in 4 on `16affbf`. Both read as load flakes; **unproven**. drag-ends cancel fails 1 in 4 under load on every head since S4 (a bug). |
| `cargo test`, source checks and Clippy on Linux and the Mac | **Linux yes; Mac to `df1abf0` only** | Linux on `0b7d942`: 0 failed, Clippy clean. Mac: last build `df1abf0` (request 93, passed). T35 and T36 never compiled on a Mac (the Grok probe's step 3 would do it). |
| The manual check's new and carried steps pass on the Mac | **Partly** | Passed: launch at the launcher, ☰ → Settings window, ⌘W closes it, refused port, error pill, Back, 214 (GitHub), collapsed section, History "never record", drop preview, white strip, B68 (VoiceOver bar), ⌃Tab on visible lanes. Pending: ⇧⌘]/⇧⌘[ on the right build, Appearance, sidebar tabs, Settings groups, two screens, the Settings window's rarer cases (`carried/mac-checks.md`). Google passkey sign-in fails (needs a Developer ID; not a regression). |
| A fresh reviewer finds nothing broken, unused or redundant that isn't recorded | **Not run** | Each task had a fresh review; the project-wide review (step 2) hasn't been run. |

## 2. Project-wide code review

Not run yet. Proposed: one fresh reviewer over `origin/main..m6/merge`, findings verified before they reach you.

## 3. Delta against the plan

**Planned and done**

| Task | Merge | Evidence |
|---|---|---|
| T2 sections, `navigator.toml` v5 | `c256527` | unit tests, old files read |
| T3 nothing changes over a restart | `934276e` | relaunch scenario |
| T4, T5 sections drawn; lanes drag in and out | `6eebaba` | pane-sections, pane-drag |
| T6 S3 select on press; S4 drop preview | `3d38305`, `be83931` | 76 touched scenarios; drop-preview scenarios; Mac: passes |
| T7 Ctrl+PageUp/Down from a terminal (Linux) | `748c77c` | scenario |
| T8, T9 Settings button; 600 px minimum | `39b839a` | scenarios (T8 then superseded, below) |
| T10 B68 VoiceOver reads the bar | — | the Human, 12:00 |
| T11 the Mac findings | `47b88ac`, `c480b34` | per finding; the refused port by ruling |
| T15 "lane" everywhere the user sees | `81ada17` | expected text, grep |
| T16 favorites star | `1734182` | unit tests, scenarios |
| T17 the new launcher | `47e7872` | scenarios, screenshots |
| T33–T36 (amendment): Mac lane keys, Appearance, Settings groups, sidebar tabs | `e9d7185`, `df1abf0`, `16affbf`, `0b7d942` | their scenarios; the full suite |

**Planned and not done**
- **T1, M5's carried Mac checks:** 214 passed; the rest of the carried list isn't all recorded as run.
- **T12–T14** (the refactor D186, permission prompts, saved passwords): gated on the probe's verdict. The verdict is now Chromium, Mac first; all three live in the WebKit wrappers, so they move out of M6 (the Human, 16:24), to be re-planned on CEF.
- The Mac half of M6's check (above).

**Done but not planned:** T18 panels drawn in stacking order; T19 the suite's stale checks; T20 ☰ as the last button; T21 Mac ☰ opens Settings; T22 launch at the launcher (D54); T22b; T24 a selected lane shown in a collapsed section; T25 Settings as a window; T27 the error-page pill; T28–T29 the Trust section; T30 header drop; T31 lost keys (X11); T32 scroll-track colours; T37 Safari user agent (on its branch, not merged: the Mac hasn't compiled it).
- **Process finding:** that list is longer than the plan's. Nearly all came from your rulings and Mac findings during the build, each approved as it came, so they were consented to, but the plan stopped being the boundary it's meant to be. From now on the plan document is amended at each ruling (as the 25 Nov amendment did), not only the log.

**Done differently**
- Settings: a bar panel (T8, D198) → a window of its own (T25, your ruling).
- Folders (G15) → sections; dividers kept until a restart, not over it (D39, your ruling).
- Launch: restore the last lane (T3) → always the launcher, untrusted, nothing loaded (D54, your ruling).
- History: a page (amendment T36 first form) → a sidebar tab with Open and Favorites; favorites can be whole lanes (`favorites.toml` v2); removing a history item rewrites `history.toml` (D168's append-only now holds only for adding).
- Trust: one switch → a master switch with per-behaviour settings (your principle, 00:59).

## 4. Recommendation (for step 4)

**Not earned yet.** Missing: the Mac compile of T35–T37, the pending Mac checks, and the project-wide review. All but the review need the Mac (the laptop, or the Grok probe for the compile).
