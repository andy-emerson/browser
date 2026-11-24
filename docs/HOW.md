# HOW

## Milestone map

An arrow from X to Y means Y depends on X. Dashed arrows are open decisions gating a milestone.

```mermaid
flowchart LR
  M1["M1 Foundation<br/>earned on Linux"] --> M2["M2 Terminal, menu pane and navigator<br/>earned on Linux"]
  M2 --> M3["M3 Rows, split view and page isolation<br/>Working, earned on Linux"]
  M3 --> S["Simplify<br/>earned on Linux"]
  S --> M4["M4 Everyday: wrapper<br/>earned on Linux and macOS"]
  M4 --> M5["M5 Everyday: UI<br/>built; pending the Human's ruling"]
  M5 --> M55["M5.5 Chromium (CEF) probe"]
  M5 --> M6["M6 Everyday: viewer"]
  M6 --> M7["M7 Niche: terminal"]
  M6 --> M8["M8 Niche: navigator"]
  M6 --> M9["M9 Niche: local content"]
  M4 --> M10["M10 Window and platforms"]

  G32{{"G32 CEF as a second engine"}} -.-> M55
  G19{{"G19 Passwords' gates"}} -.-> M6
  G31{{"G31 Bookmarks"}} -.-> M6
  G33{{"G33 A keyboard way out of a terminal (Linux)"}} -.-> M6
  G17{{"G17 Frames judged by their own origin"}} -.-> M7
  G17 -.-> M8
  G17 -.-> M9
  G20{{"G20 Drops onto the terminal"}} -.-> M7
  G22{{"G22 Middle-click into the terminal"}} -.-> M7
  G15{{"G15 Managing folders"}} -.-> M8
```

G32 gates only M5.5's second step (parity). Its first step, the probe, is approved and ungated (D187).

**Where things stand.**
- **Earned.** M1, M2, M3, Simplify and M4 are earned on Linux, ruled by the Human: M1 and M2 on 2026-11-08, M3 on 2026-11-09, Simplify on 2026-11-10 and M4 on 2026-11-19. M4 is also earned on macOS (the Human, 2026-11-22, after M5's T11 ran its remaining Mac steps).
- **M5** is built on Linux and in its review phase. Its status waits on the Human's ruling (below).
- **Next**, by the Human's plan of 2026-11-23:
  1. the Human's ruling on M5 (its documentation review is approved);
  2. M6, which opens with the refactor (D186);
  3. the M5.5 probe, which may run beside M6.
- **The branch.** `m5/merge` holds M5. GitHub's `main` holds M4.

**Working** is M3 (D55). The critical path is M1 → M2 → M3. The Human set the order after it (D83): first the features every browser has, so they're designed into the window together (M4–M6), then the niche (M7–M9). Each group is split by the part of the code it touches most (D62). M10 holds whatever of the window research isn't folded into M4, and Windows. M5.5 sits outside v1: a probe whose result the Human weighs (D187).

**Ungated:** M5.5's probe, M9 and M10 (they wait only on earlier milestones). M6 waits on G19, G31 and G33; M7 on G20 and G22; M7–M9 also on G17; and M8 on G15.

v1 is the version ready for public release, and includes M4–M9 (D83).

## Milestones

| ID | Claim | Evidence | Depends on | Gates | Status |
|---|---|---|---|---|---|
| M1 | One window shows a trusted chrome view and an untrusted content view.<br/>• **Navigation:** back, forward and reload/stop work. The address field shows the URL the engine reports, with the domain emphasized.<br/>• **Policy:** navigation and requests follow the request policy (D20), and the content rules are never looser than it (D60).<br/>• **Isolation:** the content view has no bridge. The chrome view refuses navigation away from its bundled page and ignores drops.<br/>• **Stores:** site data persists across relaunch in the platform's default store (D28; replaced at M3 by D46). The chrome view's store is never written to disk and shares nothing with the content view. | Unit tests of the request policy, content rules, navigation state, address display and message validator. A source check and a runtime probe that no content view has a bridge. Integration checks against a local test server, with stand-in public hosts. `docs/manual-check.md` (which replaced the per-milestone checks) on macOS and Linux. | — | — | **Earned on Linux.** macOS: not built or run at the time. Plan and accounting: `docs/plans/M1.md`. |
| M2 | The terminal and the navigator.<br/>• **Terminal:** it runs the user's default shell in a PTY. Input, output, resizing and full-screen programs work.<br/>• **Pastes:** a paste never runs anything (D11, D36 as first recorded).<br/>• **Ending a terminal:** it behaves like closing a desktop terminal window (D53). A shell that ends by itself closes its entry, and an error end shows a notice.<br/>• **Pane:** the menu pane shows the page navigator. Entries run out of sight, close and delete as D29–D33 describe, and `navigator.toml` (D31) survives relaunch. A damaged file is set aside. | Unit tests of the paste check, the PTY, layout, the entry lifecycle and `navigator.toml`. Integration checks in bash and zsh. `docs/manual-check.md` on macOS and Linux. | M1 | — | **Earned on Linux.** macOS: not built or run at the time. Plan and accounting: `docs/plans/M2.md`. |
| M3 | The claim in `docs/plans/M3.md`:<br/>• **Navigator:** rows of one or two pages, a selected row, a focused view, dragging, closing and New (D37–D45).<br/>• **Stores:** a site-data store per page, in memory (D46).<br/>• **Saving:** `navigator.toml` version 2 (D44).<br/>• **Launch:** the empty view at launch (D54).<br/>• **Working:** the later milestones can be built on this model without rework. | The task evidence in the plan, the manual check on Linux and macOS, and a fresh reviewer's verdict on Working. | M2 | — | **Earned on Linux** (the Human, 2026-11-09). macOS: built and through the manual check, 2026-11-13 to 15. [Human to rule: earned on macOS, with the gaps listed?] |
| Simplify | The claim in `docs/plans/Simplify.md`: the security code that repeats WebKit is gone (D20, D60); the local-network guard, plain HTTP on the local network, typed addresses and full screen work as D9 and D20 say; the code is in four parts (D62) in D63's style; the tangler's tests trimmed; D64, D65 and B12 done. | The milestone check in the plan. | M3 | — | **Earned on Linux**, ruled by the Human 2026-11-10 (at the milestone: suite 764/764, `cargo test` 199/199). Qualification: the rule "no platform code outside the wrapper" is reworded to cover `#[cfg(unix)]` (D49); the Unix-only terminal code sits in `src/wrapper/unix.md` (D71). macOS: built and through the manual check, 2026-11-13 to 15. [Human to rule: earned on macOS, with the gaps listed?] |
| M4 | **Everyday features, wrapper side**:<br/>• downloads, the Downloads button and its list;<br/>• the clipboard during the user's own action;<br/>• new pages as the link decides, and dialogs as the engine shows them;<br/>• drops and uploads;<br/>• New opens the launcher;<br/>• the trust switch;<br/>• ad and tracker blocking, self-updating;<br/>• pointer anchoring and the click guard;<br/>• on macOS, the link menu's download items.<br/>(The claim in `docs/plans/M4.md`.) | The milestone check in `docs/plans/M4.md`; M4's remaining Mac steps in M5's T11. | Simplify | — | **Earned on Linux** (2026-11-19: at `52746a6` the full suite 1,390 passed, 0 failed; `cargo test` 261). **Earned on macOS** (the Human, 2026-11-22): T11 ran steps 77a, 77b, 81, 111–112 (sleep) and 115, 116 and 129 on a Mac, all passing (`docs/plans/M5-mac-sessions.md`). DX-P9 ruled: drop the third check. |
| M5 | **Everyday features, UI side**, in two parts, each approved as the boundary of consent (`docs/plans/M5.md`, 2026-11-19; `docs/plans/M5-part2.md`, 2026-11-22).<br/>**Part 1:**<br/>• the M4 code review's proposals;<br/>• our own anchoring (D158);<br/>• our own converter (D110);<br/>• notices out of the field (D141, D190);<br/>• New on the bar;<br/>• the macOS menu bar;<br/>• the link drop on the bar (D194);<br/>• pastes as D36 now reads;<br/>• our dialogs on Linux (D114);<br/>• the error pages (D174);<br/>• the rename to Mako (D165);<br/>• the known bugs (T19, T20, T22, T25);<br/>• M4's macOS checks.<br/>**Part 2:**<br/>• the active viewer shown (D176);<br/>• rows of up to three (D177–D179), with the drag rebuilt on the pointer's events (D185);<br/>• the bar's layout and Home (D171, D169);<br/>• the downloads panel (D172);<br/>• the keys and opening behind (D166);<br/>• find, zoom and printing (D139);<br/>• trusted mode's store and history (D167, D168);<br/>• favicons (D170);<br/>• menus and settings on both systems (D180, D188).<br/>**From M5's code review:** R1 (D182), R2 (D183), R3 (D184), and the review's broken, vestigial and redundant findings.<br/>**From the Mac sessions of 2026-11-22 to 24:** full screen refused by taking the page out (D77, amended); a page's full screen in one stage on macOS (B67). | M5's check (`M5-part2.md`):<br/>• the full Linux suite passes;<br/>• `cargo test`, the source checks and Clippy pass;<br/>• the macOS build and `cargo test` pass on the Mac, and the manual check's new steps pass there;<br/>• a fresh reviewer finds nothing broken, unused or redundant that isn't recorded;<br/>• then this review phase. | M4 | — (G16, G28, G30 closed by D166, D167/D168, D173) | **Pending the Human's ruling.** Where the evidence stands is under "Latest check results" and "M5's review" below. In short:<br/>• the full Linux suite passes at `d8fa018` (3,447 passed, 0 failed; `cargo test` 524 passed), the final head's code; the run before, at `1886189`, had 4 failures, all tests, fixed test-only (`7f6d863`);<br/>• the fresh review is done, with its findings fixed or ruled;<br/>• the Mac has built the final head's product code with `cargo test` and Clippy passing (request 78), and part of manual-check steps 208–219 has run there (request 73); the rest of the Mac's manual steps haven't;<br/>• the pane's pointer-event drag (D185) is merged (`8f3f08b`);<br/>• D77's amendment is merged (`1886189`); on the Mac steps 64 and 65 pass with it, and B67 is fixed (`2f3841d`) and checked on the Human's screen. |
| M5.5 | **A probe of Chromium (CEF) as a second engine** (D187): P1–P8 answered with measurements on Linux and the Mac, judged by the criteria set in advance in `docs/plans/M5.5-draft.md`. A second step, parity, only on a pass and the Human's go. | The probe report, `docs/reviews/M5.5-probe.md`, and the probe's branch. | M5 | G32 (step 2 only) | **Approved** (the Human, 2026-11-23 20:42); the probe starts 2026-11-24. Not part of v1. |
| M6 | **Everyday features, viewer side.** It opens with the refactor: dialogs as one page of ours on both systems, and the dividers and the outline shared, losing no feature (D186). Then saved passwords (D48), so logins survive a restart; permission prompts (camera, microphone, notifications) instead of always refusing; and bookmarks, if G31 places them here. Closed for it: Settings as a bar button beside Downloads with a downloads-style panel, on both systems, and the window's minimum width 600 px (G34, by D198). Moved to it from M5: VoiceOver reading the bar's buttons by name (B68). | To be planned. | M5 | G19, G31, G33 (G34 closed by D198) | **Next.** To be planned. |
| M7 | **Niche, terminal:** drops onto the terminal (G20); the middle-click route into the terminal guarded (G22); opening a terminal link in a page. Better pastes were built in M5 (D36). | To be planned. | M6 | G20, G22, G17 | **Not started.** |
| M8 | **Niche, navigator:** folders (G15); where new rows go (D43); the queue. Leaving a row by dragging was built in M5 (D179). | To be planned. | M6 | G15, G17 | **Not started.** |
| M9 | **Niche, local content:** Markdown files (D47); what local file pages may reach; local search. | To be planned. | M6 | G17 | **Not started.** |
| M10 | **Window and platforms:** what the window research doesn't fold into M4; Windows. | To be planned. | M4 | — | **Not started.** Not part of v1 (D89). |

## M5's review

The evidence for the Human's ruling, stated as strongly as the record allows (AGENTS.md, review step 1).

- **Part 1.**
  - **Earned on Linux:** T1–T10, T12–T15, T17–T27, the Linux dialogs (Q20), the dialog text, O7/F6, and the macOS batch and its merge (`M5.md`, Progress).
  - **T11** is earned, and M4 is ruled on macOS.
  - **T16**, part 1's own check, was never recorded on its own. It is folded into M5's check below.
- **Part 2.**
  - **Earned on Linux:** T0b, T1, T2, T3, T4, T5, T6, T7, T8, T9a, T9b, T10 (in part) and the pane drag's HTML rebuild (`M5-part2.md`, Progress).
  - **Done:** T0, the probe (B3 chosen).
  - **Merged:**
    - the pane drag's pointer-event rebuild (D185), with the portion rule, the fitted copy and the scroll bar's room, at `8f3f08b`;
    - D77's amendment (full screen refused by taking the page out), at `1886189`, with Linux's full-screen scenarios, `cargo test` and Clippy as its evidence, and the Mac's steps 64 and 65 (requests 76 and 78);
    - B67's fix (`m5/f11`: the full-screen view's top obscured inset set to 0), at `2f3841d`, checked on the Human's screen (request 78);
    - the final suite's test fixes, at `7f6d863`.
- **M5's check, by item.**
  - **The full Linux suite:** 3,443 passed, 4 failed, at `1886189`. The four were tests, fixed test-only (`m5/finalfix`, merged `7f6d863`):
    - two out of date with the design: `shortcuts` didn't expect Home among the launcher's keys, and `drop-preview`'s no-change drop wasn't held inside the page's own portion of the row;
    - two racing: `/fs-delayed`'s reports arriving out of order (`fullscreen-focus`), and `clear-data` reading the history before the visit was written.

    The six scenarios those fixes touch pass at `7f6d863` (145 passed, 0 failed). The full suite at `d8fa018`, the final head's code: 3,447 passed, 0 failed (2026-11-24). One unidentified flaky failure in the keys and terminal scenarios was seen in 1 of 4 runs (B71).
  - **`cargo test`, the source checks and Clippy:** they pass on Linux at each merge (`M5-part2.md`). New source checks: `no_colour`, which now reads every shipped page; `no_bridge`, which allows exactly the two handlers in isolated worlds (D184); and `one_name_once`.
  - **The macOS build and `cargo test`:** `m5/f11` on `1886189` (request 78, 2026-11-24), the final head's product code (later merges changed only tests and docs), builds both apps on the Mac, and `cargo test` (508 passed, 3 ignored) and Clippy pass. Its manual checks are open, apart from steps 64 and 65.
  - **The manual check's new steps on the Mac:** of steps 208–219 (keys, find, zoom, print, menus, settings, favicons, the downloads panel, history), the Agent's own checks at request 73 passed: Keyboard Shortcuts (216), Settings and the Home address (212, in part), the bar's order (211), Previous Row and Hide/Show Rows from the menus (209, in part), favicons (213) and the Clear Browsing Data panel (215, shown and cancelled). O16 (B83), the menus, find, zoom and print passed at earlier requests. Not run: 208, 210, 214, 219 and the rest of 209, 212 and 215. On the final product code (requests 76 and 78): 65 passes in one stage (B67); 64 holds, with the address field kept open and the typing kept when the refused page asks while the user types (the case step 220 checks). Not yet run with D77's amendment: 59–63, 66 and 105; step 221 (B21) is new. Part 1's steps ran across the sessions of 2026-11-21 and 22 (`M5-mac-sessions.md`). Not yet run there, from the sessions' own lists: 50, 62 (the ⌘` part), 66, 86, 125, 132 (first half), 133, 134 (no Force Touch trackpad), 137 (no NTLM server), 150, 168, 169, 171, 188, 196 (items 4 and 5), 202, and the Mac's dialog-cap measurement.
  - **A fresh reviewer:** M5's code review (2026-11-23, four reviewers, `docs/reviews/M5-code-review.md`). Its fate:
    - R1–R3 are ruled and built (D182–D184). R4 is B21, kept open until it is checked with the Mac's privacy settings granted (step 221; the Human, 2026-11-24).
    - "Broken" items 1–4, 6 and the lower list are fixed (`208a19f`, `ad5626d`), and item 5 too (`ed85ef8`).
    - The vestigial prose is fixed (`a4e7fd6`, `2441b0f`).
    - The redundant kept sign-ins are made one (`43afbbe`) and the macOS helpers shared (`d15353e`). The rest of "redundant" is recorded below as open work.
    - Two review rounds of the fixes; the macOS fixes build and pass `cargo test` on the Mac (requests 74 and 78). On screen, F11's fix in them (`7813e89`) didn't remove B67 (request 76), and `m5/f11` did (request 78); F12's (B68) moves to M6; O19's (B69) is unchecked.
- **Done but not planned:** the pane drag's two rebuilds (D185); the parallel runner (`--jobs`); `one_name_once`; D77's amendment; B67's second fix (`m5/f11`); the final suite's test fixes.
- **Done differently:** T9 split into menus and settings, with settings as a page and the panels (D188); T19's B37 closed by D36 rather than by a fix of ours.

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

## Open decisions (gates)

| ID | Question | Gates | Source |
|---|---|---|---|
| G15 | Managing folders: creating, renaming and deleting them, and moving pages between them. How links are grouped comes first (work, personal, favourites; folders may not be the answer); when folders come, rows drag freely across them (the Human, 2026-11-19, Q2). Until then, pairing works only within a folder, and the folder-rule test is set aside. | M8 | D29 |
| G17 | A public page framed inside a local app is judged as part of that app (B1). Should frames be judged by their own origin? | After the everyday milestones (M4–M6), before the niche ones (M7–M9) | Found in the M1 build; reach accepted for now by the Human, 2026-11-10 |
| G19 | The password work's gates, kept for when M6 is planned: D7 changes for saving and filling passwords; address matching; prompts; managing saved passwords; no keychain available; M6's claim. Trusted mode saves them and untrusted doesn't (G28's ruling, kept for M6). | M6 | Planning M3 |
| G20 | Drops onto the terminal: accept them, checked like pastes (D45's reopen trigger)? | M7 | Planning Simplify |
| G22 | Middle-click into the terminal: on Linux a page's script can fill the middle-click buffer without a click; guard it with the paste check, or turn middle-click paste off in the terminal? (A4) | M7 | The old-M5 spike |
| G26 | The pane as tabs (the Human, 2026-11-15): bookmarks, pages with history and pages without. Partly overtaken: history is now by trust (D168), not by tab. [Human to rule: fold into G31, or keep.] | M6, with G31 | Planning M5 |
| G27 | Lean on wry as the layer between the engine and the browser (the Human, 2026-11-17). A study marks each platform section as covered by wry fully, partly or not, with what WebView2 offers, and sizes a refactor. M5.5's P7 marks the same sections for CEF, and M6's refactor (D186) is a first step toward a thinner layer. To decide: whether and when to refactor further, from both. | Before the Windows work | M4 build (study) |
| G31 | Bookmarks: not dropped (D180). How they'd live in the rows pane is open, and there is no Bookmarks menu until then (the Human, 2026-11-22). | M6 | D180 |
| G32 | Chromium (CEF) as a second engine behind `src/wrapper/`, chosen at build time (reopens D1, D49 and D93 for study). Decided by the Human from the probe's report, by the criteria set in advance. Raises its own gates if it goes on: the content-blocking matcher; where Chromium's own features replace ours; how Chromium updates reach users; which of Chromium's services stay off; when Windows is tested. | M5.5 step 2 | D187 |
| G33 | A keyboard way out of a terminal on Linux. The terminal takes every key, Ctrl+Tab included, so only a click on the bar or pane leaves it (D166's reopen trigger). Options: leave it as D166 rules; reserve one key terminals rarely bind (Ctrl+PageUp/PageDown, say); a key to focus the address field. | M6 (keys are touched by its refactor) [Human to confirm the gate] | The Agent's question, 2026-11-23 |

**Closed gates:**
- **Closed for M6** (built there): G34 (Settings on the bar) by D198, 2026-11-24, with the window's minimum width 600 px.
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
| A1 | wry can host several child web views in one window, each positioned and resized independently. | Holds on both, with platform code (rows of three on Linux; on the Mac, checked by hand 2026-11-23). |
| A3 | Our own views can use a store never written to disk, and every untrusted content view its own in-memory store. | Linux: holds (the `bridge-stores`, `page-stores` and `untrusted-store-freed` scenarios; wry makes a new ephemeral context per incognito view, read in its source). macOS: step 51 found no site data on disk (2026-11-21). Whether WebKit frees an untrusted store at once is unchecked (B79). |
| A4 | A paste can be inspected and changed before any text reaches the PTY. | Linux: holds (the page catches the paste event first). macOS: steps 75–78 pass (2026-11-21). Other paste routes (middle-click selection, input-method composition) are unchecked on a real desktop. |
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
| B7 | Links in terminal output open nothing (M7). | M2 build |
| B8 | If WebKit never answers the content-rule compile, the launch waits forever with an empty window (accepted by D57). | Review |
| B9 | On macOS there's no failed-load hook for the user mark, so it lasts until commit, stop or use. If the engine never commits a navigation the user started, the next commit counts as theirs: at most one extra save per user action. [to confirm: macOS now reports failed loads to the front piece (`report_failure`); whether the mark uses it is unchecked.] | Review |
| B10 | A crash, or a signal before `main` runs, loses page-made changes since the last save; a visit waiting for its title is lost too. | Review |
| B13 | macOS: the terminal's wait uses `select`, limited to 1,024 file descriptors (`unix.md`). Step 86 not yet run. | Review |
| B20 | Known risk (D20, D66): in full screen a page can draw a fake address bar. Accepted (2026-11-19). | Planning |
| B21 | macOS: wry 0.57.1 grants camera and microphone requests when no permission handler is set, and none is set (M5 review, R4). Checked on macOS 26.3.1 (2026-11-14): the page got no access and macOS didn't ask. On the 2026-11-21 session, `navigator.mediaDevices` was absent (step 72). Kept open until checked on a Mac with camera and microphone granted to Mako in the Mac's privacy settings (the Human, 2026-11-24); that check, step 221, is one of M5's remaining Mac steps. Linux refuses both (the `permissions` scenario). | Simplify review (T15) |
| B24 | Seen once in three runs: in `fullscreen` keep mode, the browser didn't exit in time. T19 part A changed the harness's exit to a key; whether the cause was found is [to confirm]. | Simplify cleanup |
| B27 | Flake, seen once: `shell-end` failed 4 checks, then passed. Not investigated, and not seen since in the records read. | Simplify cleanup |
| B29 | Race, unverified: if the user selects another row while a page's full-screen request is granted but not yet handled, the window can be full screen with that page off screen. It stays open (WebKit's own full-screen state when interrupted; the work in progress is kept, 2026-11-21). | Simplify cleanup |
| B30 | Likely, unverified: closing a page that is full screen calls `set_fullscreen(None)` on the main window, which on macOS may take the main window out of a full screen the user chose. Step 66 not run. | Documentation pass |
| B31 | macOS: Tab doesn't leave the focused page in the check, but nothing of ours holds it there (step 35). | Documentation pass |
| B32 | The library doesn't compile for Windows: `viewer::Pty` holds `PtyClosing`, which exists only under `#[cfg(unix)]`. No Windows compile is run (D49). | Simplify |
| B34 | Linux: WebKitGTK leaves full screen on `f` or `F` before the page sees the key. Accepted as the engine's way (the Human, 2026-11-19). | Documentation pass |
| B35 | Test gap, unverified since: changing `rsplit_once('@')` to `split_once('@')` in `typed_host` isn't caught by any unit test. | Simplify |
| B45 | Flaky under load. Most races found were fixed in M5 (T19 parts A and C, T22: the pane drags, the notices, the divider's re-pair, full screen's viewport, outside drops, the first launch). The parallel runner shows load still matters: at 4 workers on a 2-core machine, 3 of 4 subset runs failed checks that pass serially, and at 2 none did. Kept as the family of load flakes. | M4 build |
| B48 | Known gap in scroll anchoring, in simulation only: a deliberately hostile page can leave the user's wheel or key turn open by cancelling its scroll after the script has looked, then later scroll something under the still pointer and have it learned. Accepted for M4 (the Human). | M4 T15 review |
| B50 | macOS: a paused or interrupted download can't be resumed after a trust flip, because WebKit resumes through a view and a flip ends every web page's view. Its entry is then never freed. Accepted (the Human, 2026-11-17). | M4 T17 review |
| B59 | macOS: VoiceOver can't see the in-view dialogs (no dialog role), and Tab doesn't reach OK or Cancel. A design question; M6's shared dialog page (D186) may settle it. Step 201 found the bar unannounced too (B68). | Code review part 3 |
| B60 | macOS, unchecked: NTLM and Negotiate sign-ins may get no box. Step 137 unchecked (no server at hand). | Code review part 3 |
| B62 | macOS, low: a page's own `window.open` racing the menu's Download item could have its request taken as the download (judged by D20 first). Accepted as a known limit (Q28). | Review of D160's code |
| B64 | macOS, not seen: a resumed download might be listed "Failed" if WebKit counts its bytes from a different start. It can't be forced by hand. | Review of `807f4f0` |
| B68 | macOS (F12): VoiceOver reads the bar as a group, and the Back button isn't announced by its name. Partly fixed in code (`c97445b`, `bc6dbb9`: the overlays out of the accessibility tree, and the field's description); built on the Mac (requests 74 and 78), unchecked on screen. Moved to M6 (the Human, M5's review). | Mac step 201, 2026-11-22 night |
| B69 | macOS (O19): the right-click menu in our own views offers "Search with …", though Mako doesn't search. Removed in code (`f983a0e`), matched by an undocumented label; built on the Mac (request 74), unchecked on screen. | Mac step 151, 2026-11-22 night |
| B70 | Linux, under Xvfb: the ☰ menu draws only its top strip over a web page. Unchecked on a real display. | M5 review fixes, 2026-11-23 |
| B71 | One unidentified flaky failure in the keys and terminal scenarios, seen in 1 of 4 runs. | M5 review fixes, 2026-11-23 |
| B72 | macOS (Q33): after a trust flip a page ends only when its view is freed (about 60 ms on the Mac). How many of its requests leave in that moment isn't counted. | M5 T19C, Mac 2026-11-22 |
| B73 | macOS: the widget guard (D184) isn't built (`guard_presses` is empty). So a page that calls `document.open()` and at once adds its own listener can see a still click before the script's guard is back. | M5 T3 review (Q37) |
| B74 | Converter, low: a `$document` block also blocks the site inside other pages' frames, wider than the filter means (no `load-context`). Unprobed; to fix or to record as a decision. | M5 code review |
| B75 | Linux, unverified: a pop-up's `makoGuard` messages may reach its opener's guard, as WebKitGTK routes a pop-up's rules through its opener. One probe settles it (D184's reopen trigger). | M5 code review |
| B76 | macOS (O11): the page under a dialog isn't redrawn at a new size until the dialog is answered. Likely WebKit's (the page's process waits on the dialog); unchecked against Safari. | Mac step 112, 2026-11-22 |
| B77 | Engine behaviour, recorded: WebKit loads a restricted port (`:9`) as `about:blank` with no failure reported, so nothing is shown (O13). A hidden page's own commit under a failed load's error page clears it (O14). | M5 O7 build |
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

- **This review phase:** the Human's ruling on M5.
- **Before the ruling, for the evidence:**
  - the full Linux suite on the final head (running, 2026-11-24);
  - the Mac's manual-check steps 208, 210, 214 and 219, the rest of 209, 212 and 215, step 221 (B21), and the on-screen checks of B69 and B84;
  - D77's amendment on the Mac: steps 59–63, 66 and 105 with it, and whether a refused page flashes.
- **The content scripts' channel** (D184): revisit after its test, as the Human asked. The first step is B75's probe.
- **The Mac's dialog-cap measurement** (D164). The smaller figure of the two systems sets the cap.
- **D145's notice** isn't built. A list set that outgrows WebKit's cap is kept silently (`main.md`, "Block lists").
- **Redundant code** from M5's review, not yet merged:
  - `Ui::default_zoom` and `Ui::settings.zoom` are two copies of one value;
  - three copies of "set a damaged file aside";
  - the list download's answer handling, written twice;
  - `drop-preview`, `reorder` and `rows-drops` may overlap `pane-drag`.
- **"Menu pane" in the code's prose** (renamed rows pane): still in 11 places in `src`, `assets` and `tests` (a grep at `8f3f08b`).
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
- **Ideas for after v1** (2026-11-15): Wasmtime compute workers; a shared model cache; added engines; built-in AI; agent search; Lua; a table viewer on DataFusion (2026-11-19, not ruled). [Human to rule: a persistent store per trusted app is now largely D167's saved store; drop the item?]
- **Not yet ruled:** the test review's test gaps (2026-11-10 07:52).
- **Test gaps** named by reviewers: duplicate keys; `view_key` unit tests; the widget guard in a pop-up (B75); the `PressSeen` count on a real Mac.

**Process lesson** (kept from the earlier open work): when a review loop keeps finding new cases, the Agent stops after the second round and brings the cost to the Human. M5 ran under the Human's later rule (2026-11-22 22:25) that further rounds go ahead by default. [Human to rule: drop the lesson as replaced by that rule, or keep it.]

**Process finding** (AGENTS.md, review step 3): M5 had several items "done but not planned" (two pane-drag rebuilds, the parallel runner, the T9 split). Each was approved or logged as it happened, but the plans were looser than the work. [For the Human.]

## Latest check results

Linux (Xvfb, WebKitGTK 2.52.6) unless a row says otherwise. macOS 26.3.1 on an arm64 Mac mini.

| Check | Result |
|---|---|
| `tests/integration/run.py`, all scenarios, `d8fa018` (`--jobs 2`) | 3,447 passed, 0 failed (2026-11-24); `cargo test` 524 passed. |
| `tests/integration/run.py`, all scenarios (`1886189`) | 3,443 passed, 4 failed. All four were tests: `shortcuts` and `drop-preview` out of date with the design, `fullscreen-focus` (`/fs-delayed`'s reports) and `clear-data` racing. Fixed test-only (`m5/finalfix`, merged `7f6d863`). |
| `tests/integration/run.py`, the six scenarios the fixes touch (`fullscreen-focus`, `shortcuts`, `drop-preview`, `clear-data`, `menu-full-screen`, `downloads-panel`; `7f6d863`) | 145 passed, 0 failed. |
| `cargo test`, source checks, Clippy (`m5/merge`, per merge) | All pass, Clippy clean with and without `test-hooks`: `cargo test` 524 passed at D77's amendment (`1886189`) and at the test fixes (`m5/finalfix`). Each merge's own runs are in its commit. |
| macOS: `cargo build`, `cargo test`, Clippy (`m5/f11` on `1886189`, request 78, 2026-11-24 01:24 MST) | Both apps build; `cargo test` 508 passed, 0 failed, 3 ignored; Clippy passes. This is the final head's product code: the merges after it changed only tests and docs. |
| Manual check, macOS (M5 sessions, 2026-11-21 to 24; `M5-mac-sessions.md`) | About 110 steps on 2026-11-21, with four failures (69, 115/116/129, 190, 196), all fixed and passing on 2026-11-22. M4's remaining steps passed (T11). The night of 2026-11-22: 65 passes with F11 (B67); 201 found F12 (B68); 151 found O19 (B69); 143 found O17, the engine's (the step corrected); F14 and O16 were found, fixed in T1; F16 (no dividers on macOS) was fixed and checked by the Human; F10 was fixed and checked (2026-11-23 00:40). Request 73, the Agent's own checks: 209 (in part), 211, 212 (in part), 213, 215 (cancelled) and 216 passed; a report there that the find bar closes panels was retracted (the Agent's background control tool took the window's key status for an instant, and panels close when the window loses it, as designed). Not run: 208, 210, 214, 219 and the rest of 209, 212 and 215. Request 76 (`1886189`): 65 passes, with B67 still seen. Request 78 (`m5/f11`): 65 in one stage, twice (B67 fixed); 64 holds, the field kept open with the typing kept (step 220's case). |
| Mutation testing (`tests/mutants.sh`) | Not re-run on our own converter. The last summary is M4's (`docs/reviews/M4-mutation-testing.md`). T14 fixed the tooling (all modes complete). |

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
