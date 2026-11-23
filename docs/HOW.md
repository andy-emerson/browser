# HOW

## Milestone map

An arrow from X to Y means Y depends on X. Dashed arrows are open decisions gating a milestone.

```mermaid
flowchart LR
  M1["M1 Foundation<br/>earned on Linux"] --> M2["M2 Terminal, menu pane and navigator<br/>earned on Linux"]
  M2 --> M3["M3 Rows, split view and page isolation<br/>Working, earned on Linux"]
  M3 --> S["Simplify<br/>earned on Linux"]
  S --> M4["M4 Everyday: wrapper<br/>earned on Linux"]
  M4 --> M5["M5 Everyday: UI"]
  M5 --> M6["M6 Everyday: viewer"]
  M6 --> M7["M7 Niche: terminal"]
  M6 --> M8["M8 Niche: navigator"]
  M6 --> M9["M9 Niche: local content"]
  M4 --> M10["M10 Window and platforms"]

  G16{{"G16 Which shortcuts"}} -.-> M5
  G28{{"G28 What the trust switch governs"}} -.-> M5
  G30{{"G30 No system bus on Linux"}} -.-> M5
  G19{{"G19 Passwords' gates"}} -.-> M6
  G17{{"G17 Frames judged by their own origin"}} -.-> M7
  G17 -.-> M8
  G17 -.-> M9
  G20{{"G20 Drops onto the terminal"}} -.-> M7
  G22{{"G22 Middle-click into the terminal"}} -.-> M7
  G15{{"G15 Managing folders"}} -.-> M8
```

**Where things stand.** M1, M2, M3, Simplify and M4 are earned on Linux, ruled by the Human (M1 and M2 on 2026-11-08, M3 on 2026-11-09, Simplify on 2026-11-10, M4 on 2026-11-19). On macOS the browser builds and has been through the manual check (steps 1–70 on 2026-11-13 to 15, M4's on 2026-11-17); M4's macOS fixes of 2026-11-18 and waking haven't been run there, and whether the milestones are earned there is open. Master `25a5faf` holds M4. The engine stays WebKit through v1 (D93). Next: planning M5 (started 2026-11-19), which also holds M4's remaining macOS checks.

**Working** is M3 (D55). The critical path is M1 → M2 → M3. The Human set the order after it (D83): first the features every browser has, so they're designed into the window together (M4–M6), then the niche (M7–M9). Each group is split by the part of the code it touches most (D62). M10 holds whatever of the window research isn't folded into M4, and Windows.

**Ungated:** M9 and M10 (they wait only on earlier milestones). M5 waits on G16, G28 and G30; M6 on G19; M7 on G20 and G22; M7–M9 also on G17; M8 on G15.

v1 is the version ready for public release, and includes M4–M9 (D83).

## Milestones

| ID | Claim | Evidence | Depends on | Gates | Status |
|---|---|---|---|---|---|
| M1 | One window shows a trusted chrome view and an untrusted content view.<br/>• **Navigation:** back, forward and reload/stop work. The address field shows the URL the engine reports, with the domain emphasized.<br/>• **Policy:** navigation and requests follow the request policy (D20), and the content rules are never looser than it (D60).<br/>• **Isolation:** the content view has no bridge. The chrome view refuses navigation away from its bundled page and ignores drops.<br/>• **Stores:** site data persists across relaunch in the platform's default store (D28; replaced at M3 by D46). The chrome view's store is never written to disk and shares nothing with the content view. | Unit tests of the request policy, content rules, navigation state, address display and message validator. A source check and a runtime probe that no content view has a bridge. Integration checks against a local test server, with stand-in public hosts. `docs/manual-check.md` (which replaced the per-milestone checks) on macOS and Linux. | — | — | **Earned on Linux.** macOS: not built or run. Plan and accounting: `claude/plans/M1.md`. |
| M2 | The terminal and the navigator.<br/>• **Terminal:** it runs the user's default shell in a PTY. Input, output, resizing and full-screen programs work.<br/>• **Pastes:** a paste never runs anything (D11, D36).<br/>• **Ending a terminal:** it behaves like closing a desktop terminal window (D53). A shell that ends by itself closes its entry, and an error end shows a notice.<br/>• **Pane:** the menu pane shows the page navigator. Entries run out of sight, close and delete as D29–D33 describe, and `navigator.toml` (D31) survives relaunch. A damaged file is set aside. | Unit tests of the paste check, the PTY, layout, the entry lifecycle and `navigator.toml`. Integration checks in bash and zsh. `docs/manual-check.md` on macOS and Linux. | M1 | — | **Earned on Linux.** macOS: not built or run. Plan and accounting: `claude/plans/M2.md`. |
| M3 | The claim in `claude/plans/M3.md`:<br/>• **Navigator:** rows of one or two pages, a selected row, a focused view, dragging, closing and New (D37–D45).<br/>• **Stores:** a site-data store per page, in memory (D46).<br/>• **Saving:** `navigator.toml` version 2 (D44).<br/>• **Launch:** the empty view at launch (D54).<br/>• **Working:** the later milestones (old numbers M4, M8, M9, M10) can be built on this model without rework. | The task evidence in the plan, the manual check on Linux and macOS, and a fresh reviewer's verdict on Working. | M2 | — | **Earned on Linux** (the Human, 2026-11-09). macOS: built and through the manual check, 2026-11-13 to 15 (results below). [Human to rule: earned on macOS, with the gaps listed?] |
| Simplify | The claim in `claude/plans/Simplify.md`: the security code that repeats WebKit is gone (D20, D60); the local-network guard, plain HTTP on the local network, typed addresses and full screen work as D9 and D20 say; the code is in four parts (D62) in D63's style; the tangler's tests trimmed; D64, D65 and B12 done. | The milestone check in the plan. | M3 | — | **Earned on Linux**, ruled by the Human 2026-11-10 (at the milestone: suite 764/764, `cargo test` 199/199). Qualification: the rule "no platform code outside the wrapper" is reworded to cover `#[cfg(unix)]` (D49); the Unix-only terminal code now sits in `src/wrapper/unix.md` (D71). macOS: built and through the manual check, 2026-11-13 to 15, with the fixes on `mac-url`. [Human to rule: earned on macOS, with the gaps listed?] |
| M4 | **Everyday features, wrapper side:** downloads to the Downloads folder, with the Downloads button and its list, progress, and pause and resume where the engine has them (D94, D101, D104, D128); the clipboard during the user's own action (D95, D122); new pages as the link decides, and dialogs as the engine shows them, on macOS inside the page's view (D126, D114, D152, D159); drops onto pages and out of them, and uploads (D97, D99, D100, D143, D144); New opens the launcher (D118); one trust switch for the open web, untrusted at every launch (D154); ad and tracker blocking with self-updating EasyList and EasyPrivacy, checked at launch and on waking (D102, D103, D108); pointer anchoring and the click guard (D127, D135, D140); on macOS, the link menu's download items (D160). | The milestone check in `claude/plans/M4.md`: T14 (Linux suite, `cargo test`, the source checks, a fresh code review in four parts, Clippy reviewed), the macOS build and unit tests, and the manual check on a Mac. | Simplify | — | **Earned on Linux** (2026-11-19, the Human's approval of the review): at `52746a6` the full suite 1,390 passed, 0 failed; `cargo test` 261. **macOS:** `52746a6` builds with no warnings and `cargo test` passes (252); the manual check ran 2026-11-17 (T13); the macOS fixes of 2026-11-18 (the link menu's downloads, dialogs ending with what asked, one resume at a time) and steps 111–112 (waking) haven't been run on a Mac, so M4 isn't yet earned there. |
| M5 | **Everyday features, UI side.** First, M4's macOS checks, moved here by the Human (2026-11-19): the manual check's steps for the 2026-11-18 fixes (77a, 77b, 81, 116a, the dialog items) and 111–112 (waking) run on a Mac; then DX-P9 is ruled and M4 is ruled on macOS. First task: the M4 code review's approved proposals (`claude/reviews/M4-code-review-proposals.md`, Ruling column; `M4-code-review-part4.md`: DX-P1–P8, P10–P12 approved, P12's gesture items left out, DX-P9 to rule after the Mac run); pointer anchoring over what you'd click, beside the engine's own scroll anchoring (D158, replacing CA-P4's A); the four Clippy fixes; and the tests and tooling fixes mutation testing found (`claude/reviews/M4-mutation-testing.md`). Then: the downloads list as a familiar small panel dropping from its button, not a full-width panel pushing the page down (the Human, 2026-11-17; changes D104's look); notices out of the address field (D141); find in page, zoom and printing with the keyboard shortcuts (D139, G16); favicons in pills; a link dropped on the address field opens; New moves from the pane to the bar, beside a new Home button (Home turns the row you're in into its home, by default the launcher; its address is one of the few settings); native menus on all three systems with `muda` (the Human, 2026-11-17): on macOS an app menu (About, Settings…, Quit) and an Edit menu, which fixes B40, and a way into settings on Linux; trusted mode's cookies and history (G28, the Human, 2026-11-17): cookies kept in a saved store for trusted pages (reopens D46), history recorded while trusted (settles D50's open design), Clear cookies and Clear history in the menu; saved passwords stay in M6. The pop-up banner is dropped (D109). | To be planned. | M4 | G16, G28, G30 | **Planning.** Scope agreed 2026-11-17; decisions and the task list still to settle. |
| M6 | **Everyday features, viewer side:** saved passwords (D48), so logins survive a restart; permission prompts (camera, microphone, notifications) instead of always refusing. | To be planned. | M5 | G19 | **Not started.** |
| M7 | **Niche, terminal:** drops onto the terminal (G20); the middle-click route into the terminal guarded (G22); better pastes (D36); opening a terminal link in a page. | To be planned. | M6 | G20, G22, G17 | **Not started.** |
| M8 | **Niche, navigator:** folders (G15); leaving a pair by dragging a pill out, and where new rows go (D40, D43, reopened after the macOS check); the queue. | To be planned. | M6 | G15, G17 | **Not started.** |
| M9 | **Niche, local content:** Markdown files (D47); what local file pages may reach; local search. | To be planned. | M6 | G17 | **Not started.** |
| M10 | **Window and platforms:** what the window research doesn't fold into M4; Windows. | To be planned. | M4 | — | **Not started.** Not part of v1 (D89). |

## Earlier milestone numbers

Until 2026-11-10 the plan used other numbers after M3. The Human renumbered them (the plans and the reviews before that date use the old ones):

| Old | What it was | Now |
|---|---|---|
| M4 | Secrets manager | Passwords in M6 |
| M5 | App essentials | M4 (downloads, upload, clipboard, drag and drop); permission prompts in M6 |
| M6 | History | Removed (D50) |
| M7 | Pop-up prompts | M4 (the view) and M5 (the banner) |
| M8 | Collapsible navigation bar | Dropped (D16) |
| M9 | Navigator folders | M8 |
| M10 | Keyboard shortcuts | M5 |

## Open decisions (gates)

| ID | Question | Gates | Source |
|---|---|---|---|
| G15 | Managing folders: creating, renaming and deleting them, and moving pages between them. Until then, pairing works only within a folder. | M8 | D29 |
| G16 | Which keyboard shortcuts, and which keys? Browsers and terminals each have a traditional set, and they overlap with no obvious answer; it needs a study of its own before any shortcut is built. The study started 2026-11-15. Background-opening clicks (middle-click, Ctrl/Cmd-click) belong here, not in D126 (the Human, 2026-11-15). | M5 (D139) | Deferred in planning M2; the study named by the Human, 2026-11-11 |
| G17 | A public page framed inside a local app is judged as part of that app (B1). Should frames be judged by their own origin? | After the everyday milestones (M4–M6), before the niche ones (M7–M9) | Found in the M1 build; reach accepted for now by the Human, 2026-11-10 |
| G19 | The password work's gates, kept for when M6 is planned: D7 changes for saving and filling passwords; address matching; prompts; managing saved passwords; no keychain available; M6's claim. | M6 | Planning M3 |
| G20 | Drops onto the terminal: accept them, checked like pastes (D45's reopen trigger)? | M7 | Planning Simplify |
| G22 | Middle-click into the terminal: on Linux a page's script can fill the middle-click buffer without a click; guard it with the paste check, or turn middle-click paste off in the terminal? (A4) | M7 | The old-M5 spike |
| G25 | The project's licence, and how the MPL-2.0 converter files (D110) are offered with a binary (MPL §3.2). `Cargo.toml` says `UNLICENSED`. | Before the first release (the Human, 2026-11-15) | Found building M4 (T7) |
| G29 | The browser's name. Rejected: Benchmark (search results would mix it with browser speed tests); Mako (taken: "Mako: Fast Private Browser", an Android browser that blocks ads and trackers, 10K+ downloads, updated October 2026; also MakoBrowser, an anti-detect browser, and Mako, an AI and data desktop app; found by the Human, 2026-11-17); Chimera (taken three times as a browser name, including Mozilla's Mac browser renamed Camino in 2003, and UCSF Chimera in science); Carrel, Diptych, Trestle, Jig (the Human didn't care for them, or taken). A trademark check goes with G25. | Before the first release | M4 (2026-11-17) |
| G26 | The pane as tabs (the Human, 2026-11-15; reopens D50, history). Leaning: three tabs, as familiar: **Bookmarks** (links kept, not open; saved), **Pages with history** (open rows, saved at quit, visits recorded), **Pages without history** (open rows that leave no trace: not saved at quit, nothing recorded; their cookies already vanish, D46). Agreed if built this way: private rows aren't saved at quit; a row can move between the two page tabs; a pair holds pages of one kind only; seeing one tab at a time is an accepted cost. Alternative considered: tabs by trust (trusted vs untrusted), more niche. To decide: which, and the history design D50 deferred (flat list or branching). | M5 or M6, to plan | Planning M5 |
| G27 | Lean on wry as the layer between the engine and the browser (the Human, 2026-11-17): where wry 0.57.1 offers something, use it on every system, so Windows (WebView2) needs less of its own; where it doesn't, the code stays per system; wry isn't patched. Relying on JavaScript instead of engine hooks was considered and dropped. A study (in progress during M4, not built in M4) marks each platform section as covered by wry fully, partly or not, with what WebView2 offers, and sizes a refactor. To decide: whether and when to refactor, from the study. | Before the Windows work | M4 build (study) |
| G28 | What the trust switch (D154) governs (the Human, 2026-11-17). **Untrusted** (the default): history is not recorded (history already recorded stays); new cookies are cleared when done (old cookies stay); ads and trackers are blocked. **Trusted:** the opposite: history recorded, cookies kept, nothing blocked. **Sign-in passwords** (the Human, 2026-11-17): kept in memory only until quit in both modes for now (WebKit needs them for every request); once the secrets manager exists (M6), trusted saves them and untrusted doesn't. Still to decide: what "when done" means (the row closing, quitting, or flipping to trusted); and keeping cookies reopens D46 (every page's own store, in memory only) and touches the secrets manager (M6). History is built in M5 or M6. Also to decide: on macOS the code keeps a sign-in password for its view (a trust flip, or a row unloaded and reloaded, asks again), not until quit as D152 and this gate say. | M5 onwards, as features land | M4 planning (D154) |
| G30 | No system bus on Linux: as built, with none, or once it's lost, the browser runs on with wake checks off, and launch checks still run. Accept as built, or do something else? | M5 | M4 review (the Human, 2026-11-18) |
| G23 | Closed by D157 (the Human, 2026-11-17): one layout, no chrome modes. | — | — |

**Closed gates:** G24, which engine, by D93 on 2026-11-15 (WebKit through v1); G2 (pop-ups) by D96, G9 (downloads) by D94 and G13 (the clipboard) by D95, for M4 on 2026-11-14 and 15; G6 by D55; G18 by D56; G21, the window's design (can the split view keep its features while full screen and the like lean on the engine?), by D66 on 2026-11-10. G14 (clearing a site's data) no longer applies: under D46 nothing a page stores outlives it. [Human to rule: confirm G14 is withdrawn.]

## Assumptions

| ID | Assumption | Status |
|---|---|---|
| A1 | wry can host several child web views in one window, each positioned and resized independently. | Linux: holds, with platform code. macOS: unchecked. |
| A3 | Trusted views can use a store never written to disk. At M3, every content view also gets its own in-memory store. | Linux: holds for trusted views and for per-page stores (the `bridge-stores` and `page-stores` scenarios). macOS: unchecked. |
| A4 | A paste can be inspected and refused before any text reaches the PTY. | Linux: holds (the page catches the paste event first). macOS: unchecked. Other paste routes (middle-click selection, input-method composition) are unchecked on a real desktop. |
| A5 | wry and WebKit show the system file picker for a page's file input. | Linux: holds (the `upload` scenario). macOS: unchecked (M4). |
| A6 | wry's new-window handler reports the requested URL and lets the browser block it. | Linux: holds. macOS: unchecked. Allowing one is unchecked (M4). |
| A7 | A window-level shortcut can be caught before a focused content or terminal view receives it. | Unchecked (M5). |
| A9 | wry's download hooks let Rust choose where each download is saved. | Linux: the hook runs and can refuse. Choosing the location is unchecked (M4). |
| A10 | Refusing subresources needs WebKit content-blocking rules, which wry doesn't expose. | Holds: platform code compiles the rules. Linux: checked. macOS: written, not built. |

## Bugs and known risks

| ID | Bug or risk | Found |
|---|---|---|
| B1 | A public page framed inside a local app is judged as part of that app, so it can reach the local machine. Since Simplify any local app gets the exception, not just loopback, so a public frame inside a router's page can reach the whole local network. Accepted for now; decision G17. | M1 build; widened in Simplify |
| B2 | A page that navigates many times a second can cancel the user's own navigation inside WebKit. Nothing disallowed is reached. | M1 build |
| B3 | macOS judges navigations without redirect information, so a public frame in a local app blocks that app's links until its next page loads. From reading the code. | M1 build |
| B4 | Known risk (D20): a public name that points at a local address isn't treated as local, because the local-network guard judges addresses by their form. | M1 build |
| B5 | The paste check uses a list of characters; unassigned code points aren't caught. | M2 build |
| B6 | A program that ignores hangup keeps the terminal's waiting thread and file open until it ends. | M2 build |
| B7 | Links in terminal output open nothing. | M2 build |
| B8 | If WebKit never answers the content-rule compile, the launch waits forever with an empty window (accepted by D57). | Review |
| B9 | On macOS there's no failed-load hook, so the user-navigation mark lasts until commit, stop or use. If the engine never commits a navigation the user started, the next commit counts as theirs. That's at most one extra save per user action. | Review |
| B10 | A crash, or a signal before `main` runs, loses page-made changes since the last save. | Review |
| B13 | macOS: the terminal's wait uses `select`, limited to 1,024 file descriptors. A page's `window.close()` may destroy its view (to be seen in the macOS manual check). The code isn't compiled here. | Review |
| B20 | Known risk (D20, D66): in full screen a page can draw a fake address bar. Our notice is dropped; WebKit's own way out is relied on. | Planning |
| B21 | Checked on macOS 26.3.1 (2026-11-14, step 58): the page got no camera or microphone access, and macOS didn't ask. [Human to rule: close, or keep until checked with the Mac's privacy settings granted.] Before the check: on macOS, wry 0.57.1 grants camera and microphone requests when no permission handler is set (macOS 12+). Privacy. To fix; checked at the Human's macOS check, where a failure is first checked against the Mac's own privacy settings before it is called a bug. On Linux both are refused (the `permissions` scenario, with fake devices). | Simplify review (T15) |
| B22 | Confirmed on macOS (2026-11-14): a typed `file:` URL opened blank. Fixed on `mac-url`: the wrapper loads local files with WebKit's own call, reading the page's folder and below (D88); steps 13, 44 and 45 then passed. Closed when `mac-url` is merged. | Simplify review (T15) |
| B23 | Harness flake: `focused-page`'s D42 check uses fixed waits (1.5 s) and failed once in a full run. To fix in the test harness. | Simplify build (T9) |
| B24 | Seen once in three runs: in `fullscreen` keep mode (the page refuses Esc and asks again), the browser didn't exit in time. Unreproduced. Likely cause, from reading the code: leaving and re-entering full screen back to back on the GTK window can leave WebKit mid-transition. To look into. | Simplify cleanup (D66 build) |
| B25 | Test gap found by mutation testing: the unit test `dropping_leaves_a_foreground_program_that_ignores_hangup_running` fails under load (fixed waits). Whether a scenario covers main's handling of a failed save (the pane notice) is unverified. | Simplify cleanup (mutation testing) |
| B26 | `host_in_text` ends the authority at `/`, `?` or `#` but not at a backslash, which special schemes read as `/`. For `https://b\@ab.example/` the parser's host is `b`, but the emphasis falls on the `b` inside `ab.example`, in the path. The emphasized text is still the real host. It differs from the typed-address check, which counts `\` as `/`. | Simplify cleanup (mutation tests) |
| B27 | Flake, seen once in step B: `shell-end` failed 4 checks (a shell ending by itself while other terminals are open, and the closes after it), then passed 79/79 twice and 111/111 with `terminal` and `paste`. Not investigated. | Simplify cleanup (step B) |
| B28 | Flake, seen twice: both tests in `tests/test_hooks.rs` failed on a first `cargo test`, then passed on every rerun. Suspected cause: another build replacing the binary in the shared target folder while the test reads it. Not confirmed. | Simplify cleanup (step B) |
| B29 | Race, unverified: if the user selects another row while a page's full-screen request is granted but not yet handled, the window is full screen with that page off screen and the normal layout shown. Too narrow to test. The mutant `&&`→`||` in `arrange`'s full-screen filter would show the page instead, which may be better. | Simplify cleanup (inefficiency pass) |
| B30 | Likely, unverified: closing a page that is full screen calls `set_fullscreen(None)` on the main window on every platform. On macOS the page's full screen is WebKit's own window, so this may take the main window out of a full screen the user chose. For the macOS check. | Documentation pass (prose check) |
| B31 | Not seen in the macOS check (2026-11-14): Tab didn't leave the focused page. Nothing of ours holds it there, so it rests on WebKit. | Documentation pass (prose check) |
| B36 | A `file:` page's pill says "Empty", because it has no host. To say "Local file" (D90). | macOS check (2026-11-14) |
| B37 | Pasting 100,000 characters into the terminal takes about 90 seconds. Cause not yet found. | macOS check (2026-11-14) |
| B38 | Flake, seen once on macOS: the unit test `dropping_ends_a_background_job` failed, then passed. Cause not yet found. | macOS check (2026-11-13) |
| B39 | Test gap: no scenario checks the reload and stop icons themselves; the macOS check found Stop's icon showing after a load (fixed on `mac-url`, an SVG has no `hidden` property). | macOS check (2026-11-14) |
| B45 | Flaky under load, seen in several M4 workers' full suites and on master a18891e: `pane-ui-refresh` ("during drag B, over a row, the drop marker shows"; once, on m4/t11 45f997a, "A, dropped below e2 after a redraw" sent `to: 0` instead of 3); also `notices` "the notice goes with the user's next action in that view" (cause found, a test race: after a pane click, the frame that hides the notice is either the whole-window redraw or a later bar-only drawing, and neither's shape identifies it; fix: read the notice point at each drawing after the bar runs, until it changes; this checks "gone within the wait" rather than "gone in the first frame", with `no_timers` ruling out a hide by timer); also `divider` (9 checks in its re-pair part, the split not following the pointer; once at m4/merge d41f8af; 2/2 alone); also `trust-switch` ("the page on screen loads its address as the navigator holds it, trusted", once at m4/merge d2e7e20; 2/2 alone); also `pane-select-keys` (a pane click didn't select row e2; once, on m4/merge 8f04017; 3/3 alone); also `trust-switch` under CPU load in the mutation run; also seen once each: `fullscreen` exit, `notices`, `navigation-state`, `permissions`, `divider`, `outside-drops`. Each passed when rerun alone. | M4 build (2026-11-15) |
| B46 | Found by T4: pairing a page on the left of a launcher leaves the launcher's half blank; on the right it shows. Not investigated. | M4 T4 |
| B47 | Found by T4: a launcher in the dimmed half of a pair takes no drops (the dimming overlay takes them), so D147 can't be reached by an integration test on Linux. Ruled D148: drops pass the dimming. | M4 T4 |
| B48 | Known gap in scroll anchoring (T15), found in simulation only: a deliberately hostile page can leave the user's wheel or key turn open by cancelling its scroll after the script has looked (cancelling keypress for Space; a window listener added during the event's dispatch), then later scroll something under the still pointer and have it learned. Also: a key cancelled at keypress isn't treated as typing. Accepted for M4 (the Human, option A after option B's review); the fix is to decide whether a turn scrolled from something the page can't cancel after the check. | M4 T15 review |
| B40 | macOS: ⌘C, ⌘V and ⌘Q do nothing, since there's no menu bar. Right-click › Paste works. M5's native menus (`muda`) fix it. | macOS check (2026-11-14) |
| B41 | Fixed on `mac-url`: on macOS, Esc during full screen could crash the browser in wry (a view WebKit held was placed). Main now asks WebKit, at the moment of placing, whether it holds the view (D86). Closed when `mac-url` is merged. | macOS check (2026-11-14) |
| B50 | macOS, by reading (uncompiled, unrun): a paused or interrupted download can't be resumed after a trust flip (D154), because WebKit resumes a download through a view and a flip ends every web page's view. Running downloads continue. Its entry is then never freed. Accepted as a known gap (the Human, 2026-11-17). | M4 T17 review |
| B51 | Test harness: `events()` (tests/integration/run.py ~267) reads the browser's log while the browser writes it and can split a UTF-8 character, aborting the run (seen once, `downloads`, full suite at m4/merge d41f8af). The harness should read only complete lines. | M4 merge |
| B52 | macOS: "Inspect Element" is in the plain build's right-click menu. | T13 (2026-11-17) |
| B53 | macOS: a folder dropped on the launcher gives a blank page, and the address field stays empty. | T13 |
| B54 | macOS: after a row closes (a page closing itself included), no row is selected until one is clicked. | T13 |
| B55 | A launcher's pill says "Empty". | T13 |
| B56 | macOS: the bar's address field shows a blue focus ring; the dialog's password field and pressed buttons probably use the accent colour. No colour is the standing rule. | T13; code review part 3 |
| B57 | macOS, known limit: the Esc that closes a dialog sends its key-up to the page after the dialog has gone. | T13; code review part 3 |
| B58 | macOS, known gap: pointer moves still reach the page under a dialog (WebKit's own tracking area). | T16 |
| B59 | macOS: VoiceOver can't see the in-view dialogs (no dialog role; the message isn't read), and Tab doesn't reach OK or Cancel. A design question: drawing our own box (D152) gave up the system dialog's accessibility. | Code review part 3 |
| B60 | macOS, unchecked: NTLM and Negotiate sign-ins get no box (Basic and Digest only), unlike WebKitGTK. | Code review part 3 |
| B61 | Linux, by reading: WebKit's own Download Linked File calls WebKit's download directly, so it probably skips the request policy (D20). | macOS fixes (2026-11-18) |
| B62 | macOS, low: a page's own `window.open` racing the menu's Download item could have its request taken as the download (judged by D20 first). | Review of D160's code |
| B63 | macOS: a click within about a second of a link download may be ignored; cause unknown. | T13 (step 75) |
| B64 | macOS, not seen: a resumed download might be listed "Failed" if WebKit counts its bytes from a different start. | Review of `807f4f0` |
| B65 | macOS: step 79's `..` is saved as `named` (WebKit's suggested name), not `download` as on Linux; still a plain name inside Downloads (D123). The checklist's expectation is Linux's. | T13 |
| B66 | macOS, harmless: wry declares a failed download's resume data non-optional and we may pass none; wry never reads it. | Review of `807f4f0` |
| B32 | The library doesn't compile for Windows: `viewer::Pty` holds `PtyClosing`, which exists only under `#[cfg(unix)]` in `wrapper/unix.md`. No Windows compile is run (no target installed). D49 states it. | Simplify (T13, T16) |
| B33 | Known gap, accepted until checked: before macOS 13 there is no `fullscreenState`, so nothing reports full screen and there is no backstop to the engine setting. Whether changing a view's preferences after it is built takes effect is unchecked on a Mac. | Simplify (D66 build) |
| B34 | Known risk (D66): on Linux, WebKitGTK leaves full screen on `f` or `F` before the page sees the key, so typing `f` in a full-screen page's text field leaves full screen. [Human to rule: accept as the engine's way (D66, Familiarity applied to the engine), or reopen D66.] | Documentation pass |
| B35 | Test gap, from the T11–T14 reviews, unverified since: changing `rsplit_once('@')` to `split_once('@')` in the UI's `typed_host` isn't caught by any unit test. | Simplify (T11–T14) |

Closed: B11 (PDFs, by D60 in Simplify), B12 (out-of-range ids, Simplify), B14 (by D64), B19 (by D20 in Simplify). [Human to rule: B15–B18 aren't in this table and have no closure record; B18 (Stop showing after a commit on macOS) is likely superseded by D76. Record them as closed, or restore those still open.]

## Open work


- **Wrapping up before the engine question** (the Human, 2026-11-15): this documentation pass (WHAT and WHY approved 2026-11-15; HOW, README and the checklist next); merging `mac-url` (the macOS fixes) once the full Linux suite passes; finishing `harness-events`.
- **`harness-events`**, proposal 6 in full (the Human, 2026-11-14): the harness waits on events, not timers. Two fresh reviews; the fixes from the first are in. Now also moving the browser's own test timers to events where a check allows it (D91). Last full run: 729 of 730, the failure a test-timer race.
- **The engine question:** closed by D93. Spike A is shelved; its record is the research docs of 2026-11-15 (the Servo research pass, the HPC survey, the WebKit vs Servo comparison, the Ladybird survey, built-in AI). Its partial Servo build is deleted.
- **Ideas for after v1** (2026-11-15): Wasmtime compute workers; a shared model cache; added engines (WebNN through Core ML, Accelerate); built-in AI, on Apple's model or an open one; agent search; Lua. [Human to rule: a persistent store per trusted app, an embedder choice that reopens D46, is considered in M4–M6 or after v1.]
- **Not yet ruled:** the test review's test gaps (2026-11-10 07:52).
- **Test gaps** named by reviewers: duplicate keys; `view_key` unit tests.
- **Mutation testing** keeps running in the background (D74); its misses are recorded here as test gaps.
- **WHY.md gaps.**
  - Options considered aren't recorded for D2, D7–D9, D12, D14, D15, D37, D38, D40 and D44.
  - Reasons aren't recorded for D9, D12 and D14.
  - Most decisions before D16 have no reopen trigger.
- **Restructuring WHY.md:** the principles are done; collecting the reopen triggers in one section is still to do.
- **Form and function,** a principle pair for what we design ourselves (after Optimize for the niche or Meet expectations): "Do the job well, and look good doing it." Built into a schematic like the other two after the Human's macOS check, once there are examples to judge.
- **Future features** not yet in a milestone: a richer or branching history (D50).

**Process lesson** (kept from the earlier open work): when a review loop keeps finding new cases, the Agent stops after the second round and brings the cost to the Human. [Human to rule: this is a process rule, not open work; keep it here, move it into the milestone plans' "How each task is run", or drop it as covered by the plans' two-round limit.]

## Latest check results

Linux (Xvfb, WebKitGTK 2.52.6), `m4/merge` at `52746a6` unless a row says otherwise. macOS 26.3.1 on an arm64 Mac mini.

| Check | Result |
|---|---|
| `cargo build` (plain and `test-hooks`) | No warnings. The plain binary holds no test-hook names except `MAKO_DATA_DIR` (`tests/test_hooks.rs`, 2 plain, 2 hooks). |
| `cargo test` | 261 passed, 0 failed, including `no_timers` 4, `complete_items` 2, `no_bridge` 2, `tangle` 22. |
| `tests/integration/run.py`, all scenarios | 1,390 passed, 0 failed. |
| Mutation testing (`tests/mutants.sh`), at `d41f8af` | Library: 966 tried, 761 caught, 107 missed (94 in the converter). Integration, 7 groups: 166 of 391 tried, 119 caught, 33 missed. Summary and proposed tests: `claude/reviews/M4-mutation-testing.md`. |
| macOS: `cargo build`, `cargo test` (`52746a6`) | Both builds with no warnings; `cargo test` 252 passed, 0 failed. |
| Manual check, macOS (2026-11-13 to 15) | Pass: 1–12, 14–17, 19–27, 30–43, 46, 47, 49, 50 and 52–70. Passed after fixes made during the check: 13, 44 and 45 (`file:`, B22), 18 (Stop's icon, B39), and Esc after full screen (B41). Step 48 passes except the notice, which is the engine's and absent on macOS (D87). Not built on macOS, as expected: the divider (28, 29), dimming, the drag guard. Step 51 is Linux-only. Open: B36, B37, B40; pop-ups are refused and a dropped file replaces the page (both M4). |
| Clippy (`52746a6`) | 4 distinct warnings, each ruled (D85): fixes in M5's first task. |
| Manual check, macOS, M4 steps (T13, 2026-11-17) | Steps 72–117 at `1280c9e`/`807f4f0`, results in `claude/plans/M4.md`: most pass; findings B52–B57, B63, B65. Not run: 91, 94, 95, 99, the text drags of 90/92/93, the pairing half of 103, the first half of 107, 111–112, and every step added for the 2026-11-18 fixes. Step 117 couldn't be judged as written (its pop-up page is now `listed.html`). |

## Reports for third-party projects

Bugs found in packages we don't own, for the Human to report from their own account. Each is fixed or guarded on our side meanwhile.

| Project | Bug | Found | Our side |
|---|---|---|---|
| Brave adblock-rust 0.13.5 | A `$domain=` value IDNA refuses panics the content-blocking conversion (`content_blocking.rs:477`, an `unwrap`). One line: `\|\|ads.example^$domain=a\u{FFFD}.com` | M4 T7 | Fixed in our copy (D110) |
| Brave adblock-rust 0.13.5 | `\|ws://$~websocket` panics (`unreachable!` in `url_filter`): `$~websocket` clears the only scheme bit | M4 T7 | Fixed in our copy |
| Brave adblock-rust 0.13.5 | A filter that can match nothing (`$third-party,~third-party`) becomes a rule blocking every load | M4 T7 | Skipped in our copy (D119) |
| Brave adblock-rust 0.13.5 | Site names WebKit can't compile pass through, and WebKit then refuses the whole rule set | M4 T7 | Skipped in our copy (D120) |
| Brave adblock-rust 0.13.5 | Patterns that reduce to nothing (`^$image`, `*^`, `^*`) give an empty url-filter, and WebKit refuses the whole rule set | M4 T7 | Awaiting the Human's ruling |
| Brave adblock-rust 0.13.5 | A `^` separator in the middle of a pattern is kept as a literal caret, so those filters never match (73 in EasyList, 306 in EasyPrivacy today) | M4 T10 | Fixed in our copy (D146) |
| WebKit (WebKitGTK 2.52.6, `ContentExtensionParser.cpp` `getDomainList`) | The escape table lists `[` twice and `]` never, so a `[` in a content-blocker domain becomes a live regex class; some names make the whole rule set refused, others compile to the wrong meaning | M4 T7 review | Refused in our converter (D120) |
| WebKit (WebKitGTK 2.52.6) | A NUL character in a url-filter or domain cuts the pattern off and refuses the whole rule set | M4 T7 review | Skipped in our converter (D129) |
| wry 0.57.1 (Linux) | A suggested download name of `..` saves the file in the folder above Downloads | M4 T2 | Guarded on our side (D123) |
| wry 0.57.1 (macOS) | wry is the web view's only delegate and doesn't pass on `webViewDidClose:` or a download's progress, pause, resume and cancel | M4 T2, T3 | Our front piece (D124) |
