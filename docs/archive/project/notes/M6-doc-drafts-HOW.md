# HOW.md: M6's review changes (draft 2, for the Human)

Draft, 2026-11-28, against `docs/HOW.md` at `c83859d` (`m6/merge`). It replaces draft 1 (2026-11-24). HOW is still at M5's state, so most sections are rewritten.

## Milestone map: replace it whole
Two tracks, from the Human's direction (2026-11-27 22:07–22:56) and `claude/plans/milestones-draft-2026-11-27.md`. Earned milestones stay as nodes.

```mermaid
flowchart LR
  M1["M1 Foundation<br/>earned on Linux"] --> M2["M2 Terminal, menu pane and navigator<br/>earned on Linux"]
  M2 --> M3["M3 Lanes, split view and page isolation<br/>Working, earned on Linux"]
  M3 --> S["Simplify<br/>earned on Linux"]
  S --> M4["M4 Everyday: wrapper<br/>earned on Linux and macOS"]
  M4 --> M5["M5 Everyday: UI<br/>earned"]
  M5 --> M55["M5.5 Chromium probe<br/>answered"]
  M5 --> M6["M6 Everyday: Sidebar, favorites, Settings<br/>earned"]
  M6 --> W0["W0 Close M6: merge to main"]
  W0 --> W1["W1 Terminal"]
  W0 --> W2["W2 Sidebar and address field"]
  W0 --> W3["W3 Local files"]
  W3 --> W4["W4 Markdown viewer"]
  W4 --> W5["W5 Markdown editor"]
  W3 --> W6["W6 Table viewer"]
  W6 --> W7["W7 Table queries"]
  W7 --> W8["W8 Flight SQL"]
  W2 --> W9["W9 Branching history"]
  W10["W10 Signing"]
  M4 --> M10["M10 Windows<br/>not v1"]

  G17{{"G17 Frames judged by their own origin"}} -.-> W3
  G20{{"G20 Drops onto the terminal"}} -.-> W1
  G22{{"G22 Middle-click into the terminal"}} -.-> W1
  G31{{"G31 Bookmarks"}} -.-> W2
  G35{{"G35 Markdown's rendering"}} -.-> W4
  G36{{"G36 The editor's write access"}} -.-> W5
  G37{{"G37 Where the table engine runs"}} -.-> W6
  G38{{"G38 Flight SQL and trust"}} -.-> W8
```

**The Chromium track** is in `mako-browser`, with its own plans (C1 first, `claude/plans/C1.md`). It uses this repo as its oracle (D213), so its milestones aren't on this map. One line under the map says so.

## Where things stand: replace it
- **Earned:** M1–M4, M5 (the Human, 2026-11-24) and M6 (the Human, 2026-11-27).
- **Next:** W0, merging `m6/merge` to `main` once README is done, then W1–W10 in the Human's order. The Chromium track runs in parallel (C1 is in its build).
- **The branch:** `m6/merge` holds M6 and its review; GitHub's `main` holds M5.
- **Working** is M3. The order after it is two tracks (D213; the Human, 2026-11-27): WebKit's milestones, each about two days, grouped by related features; and Chromium's catching up.
- **Ungated:** W0, W2's address-field part, W9 and W10. W10 needs the Human's Apple developer account.

## Milestones table
- **M5 row:** status → **Earned** (the Human, 2026-11-24). The Mac hand checks carried into M6 have passed (T1: the Human's checks 2026-11-25 and 26).
- **M6 row:** rewrite the claim as built. Sections and `navigator.toml` v5; launch at the launcher; the way out of a terminal; lane and Sidebar; favorites (pages and lanes, sections, `favorites.toml` v3); the launcher's cards; Settings as a window with Appearance and Trust settings; the Sidebar's History and Favorites tabs with Clear History; Safari's user agent; anchoring under floating boxes; select on press and the drop preview; the refused port's error page.
  - **Evidence:** Linux full suite on `8b7889b`: 3977 passed, 11 failed, all in `keys-way-out`, which passed 4/4 alone (B71). Every later fix passed its touched scenarios: T46 684/0; T47/T47b 49/0; T48/T48b 51/0. Mac `cargo test` 594/0 with Clippy clean. The Human's hands-on checks on the Mac passed (2026-11-25, 26, 27).
  - **Moved out:** T12–T14 (the refactor D186, permission prompts, saved passwords) to the Chromium track (D213).
  - **Status:** **Earned** (the Human, 2026-11-27 23:20).
- **Remove** the M7, M8 and M9 rows. **Add** W0–W10, claims and evidence from the milestones draft. **Keep** M10 as Windows, outside v1.
- **M5.5:** status → answered; the verdict is D213.

## "M5's review" section: remove
It is a chronology of M5's review, now in the commit log and `claude/reviews/`. Its process finding moves into Open work's process notes (below).

## "Earlier milestone numbers": add a line
2026-11-27: M7–M9 regrouped as W1–W9 (terminal W1; navigator W2; local content W3–W5, with the table viewer W6–W8 new); the Chromium work as its own track.

## Open decisions (gates)
- **Close:** G15 (D199), G32 (D213), G33 (D202). G19 moves to the Chromium track (its C4); list it as closed here, "moved, D213".
- **G26:** fold into G31 (bookmarks). The Sidebar's tabs answered its history part. **[the Human to confirm]**
- **G27** (lean on wry): close as overtaken by D213. **[the Human to confirm]**
- **Add:**
  - G35, Markdown's rendering: in Rust or in the page, and which flavour. Gates W4.
  - G36, the Markdown editor's write access: which files, and save as you type or on Save. Gates W5.
  - G37, where the table engine runs: in Rust, with rows sent to the page, or in the page. Gates W6–W8.
  - G38, Flight SQL and trust: which servers, the local network, and where credentials live. Gates W8.
- **Gates column:** G17 gates W3 (it was M7–M9); G20 and G22 gate W1; G31 gates W2.

## Bugs and known risks
- **Close, with M6's evidence** (each needs its row's evidence confirmed when recorded):
  - B68: VoiceOver reads the bar (the Human, 2026-11-25 12:00).
  - B69: there is no "Search with…" in our views (`f983a0e`, matched on the Mac). This is now moot, since D215 brings search.
  - B77: a refused port shows our error page (D212).
- **Move to the Chromium track:** B21 (permission grants) and B59 (dialogs' VoiceOver), both bound to WebKit's wrapper.
- **B71** (unidentified flake in keys and terminal): name it as `keys-way-out`, 11 failures in one full run and 4/4 passes alone.
- **Add:**
  - The drag-end cancel flake.
  - The own-anchoring timing check.
  - On the Mac, "+ Section" in Favorites may leave stale filter text.
  - A lane favorite can't be removed while an error page covers one of its pages.
  - The History filter's " x " test is weak.
  - Google's passkey sign-in fails without a Developer ID (W10).
  - The code's prose still says "the pane has no menu of its own" (`ui.md`, near "The menus"), though right-clicking a lane opens one.
- **Not re-read for this draft:** the other rows (B1–B89). They stand as they are.

## Open work
- **Remove:** "Carried from M5 into M6", which is done. Remove "Seen on the Mac, 2026-11-24" too: its items were fixed in M6 or recorded as bugs.
- **"Ideas for after v1":** take the table viewer out. It is now W6–W8. DataFusion is ruled out as too large (the Human, 2026-11-27 23:23); G37 weighs GlueSQL for local files and an Arrow Flight SQL client for servers.
- **Add:** a code rename of `Row` to lane (D203), open work and not a milestone.
- **Process findings:**
  - M6 had many "done but not planned" items: two amendments, N1–N4, the tabs, Appearance and the trust settings. Each was approved, but the plan was loose. From now on, each milestone is about two days, as the Human asked.
  - Grok writes and Claude reviews (the Human, 2026-11-26).

## Latest check results: replace the table
| Check | Result |
|---|---|
| `tests/integration/run.py`, all scenarios, `8b7889b` (`--jobs 2`) | 3977 passed, 11 failed (all `keys-way-out`, which passed 4/4 alone), 2026-11-27 |
| Touched scenarios after `8b7889b` | T46: 684/0; T47b: `launcher-pair` and `favorites` 49/0; T48b: the same, 51/0 |
| macOS (Intel, macOS 15.7, the Human's laptop): `cargo test`, Clippy | 594 passed, 0 failed; Clippy clean (on `8b7889b` and on each later task branch) |
| Manual checks, macOS | The Human's checks of M6's features passed, 2026-11-25 to 27; the record is the decisions log |
| Mutation testing | Not re-run since M4 |
