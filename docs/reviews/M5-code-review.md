# M5 code review (project-wide, 2026-11-23)

Four fresh reviewers each read one area of the frozen tree at `640cda9`, with WHAT.md and the M5 plan. Nothing was built or run. Every finding is a claim; the Agent's own check is noted against each.

Full reports, with line numbers, in the session scratchpad:
- `m5-review-ui-main.md`
- `m5-review-linux.md`
- `m5-review-macos.md`
- `m5-review-pages-harness.md`

## Needs the Human's ruling

| # | Finding | Options |
|---|---|---|
| R1 | **Untrusted HTTP sign-ins outlive their row.** Passwords typed in an untrusted sign-in box are kept until quit and answered automatically in any later untrusted row, after the row closes and across a flip (`linux.md` ~3243–3359; the same on macOS). D167 clears untrusted state at row close, quit or a flip; T18's "until quit" was never squared with it. | (a) Forget them at the first of row close, quit and a flip, as D167 does for cookies. (b) Keep "until quit" and record it as an exception to D167. |
| R2 | **On macOS a page can open rows in the background without a click (D96).** A script firing a ⌘-click or middle-click on a link opens a background row. Linux checks WebKitGTK's `is_user_gesture()`; macOS has no public equivalent. The prose already calls this unchecked. | (a) Record it as a known gap in HOW.md. (b) Honour a background open only after a real press or key in that view since the last one (counting events, no timer). (c) Open behind only from native events Mako saw itself. |
| R3 | **The content script talks to the browser, and no decision records it.** Since the click guard (Q37), `anchoring.js` posts to a `makoGuard` handler; the view-background read uses `makoBackground`. WHAT.md and `mod.md` still say content views have "no channel to the browser" (D127, D7). The `no_bridge` source check can't see these handlers. | A WHY entry recording the exception and its limits, in the doc review. The check then names these two handlers as the only allowed ones and fails on any other. |
| R4 | B21 (camera and microphone granted on macOS, no permission handler): still open from M4, still to rule. | Unchanged. |

## Broken

The Agent checked #1, #3 and #4 at the code; #2 by reading.

1. **Home's menu item is greyed on the launcher when Home is set to an address,** and Keyboard Shortcuts leaves Home out there. `acts_on` excludes Home on the launcher unconditionally (`ui.md:4967`); `can_go_home` allows it (`ui.md:519`). On the Mac, ⇧⌘H does nothing on the launcher.
2. **History stores page titles and addresses unbounded,** against `ui.md`'s own rule that text from pages is bounded first. A trusted page could write megabytes per visit.
3. **Linux: the popup's view stays on screen in full screen** (`arrange_full_screen`, `main.md` ~4174, hides the pane, panel and find bar, not the popup).
4. **The colour check doesn't read the popup or the settings page** (`tests/no_colour.rs`'s fixed list). They're grey today by reading, but nothing would catch a colour added later.
5. **A test check that can't fail:** the `left` count in `sign-ins-forgotten` is always 0 by construction (both systems), so `clear-data`'s "none left" check proves nothing.
6. **The settings page's own controls are never exercised:** every settings scenario injects its message straight into Rust.
7. **Lower:**
   - The terminal's ready handoff can take the keyboard from an open panel (a narrow race).
   - A page's zoom survives Home, so the next page typed in that place opens at the old zoom.
   - A `$document` block also blocks the site inside other pages' frames, wider than the filter means.
   - Linux pop-ups' guard messages may reach the opener's guard (unverified; one probe settles it).
   - macOS: the downloads panel's view is re-raised on every outline change (unchecked effect on its keyboard).

## Vestigial

- **Stale build-state prose:** about a dozen "unbuilt" or "not yet built on a Mac" notes in `macos.md` that are now false (built at `640cda9`, request 68). `macos.md:46–49` still says no failed load is reported.
- **Stale design prose:**
  - `macos.md`'s menu-bar section still describes the smallest menu bar.
  - `mod.md` says the Linux ☰ menu is T9's.
  - Lists of the browser's own views lack the popup, find bar and settings page.
  - "220 pixels beside the pane" should be 200 (D181).
  - Home's "until T9's setting" notes.
  - `Refused::Folder`'s error-page heading is never reached.
- **The harness's KNOWN machinery is dead:** `known()` has no caller, but the summary field and docstrings remain.
- **Smaller items:**
  - an unneeded Clippy allow;
  - a repeated import;
  - changelog-style prose in places;
  - test-only markers shipped in the pane.

## Redundant

- `Ui::default_zoom` and `Ui::settings.zoom` are two copies of one value.
- Three copies of "set a damaged file aside" (navigator, history, settings).
- The kept sign-ins written twice (Linux, macOS), already drifting together; one generic piece in `mod.md` would do.
- The list download's answer handling written twice.
- Repeated macOS helpers: frame conversion, running a script in our own world (4 places), attaching an object to a view (5 places).
- `drop-preview`, `reorder` and `rows-drops` may now overlap `pane-drag`.

## Manual check and records

- Most of part 2 had no Mac manual-check steps. Steps 208–219 were added on 2026-11-23, after this finding.
- Steps describing changed behaviour:
  - 43 (`version = 3`, now 4);
  - 6 (the bar's order);
  - 158 (the menu bar);
  - 143 (rows of two);
  - 2 (build state);
  - 51 (trusted pages now write to `~/Library/WebKit`).
- The `test_hooks` failure under line-tables-only debug information is excused in every run but recorded nowhere. It should be a HOW.md bug, or the check should be built with full debug information.
- WHAT.md lags M5 in many places (listed in the four reports). That's for the doc review.

## Checked and sound (summarised)

- The part 1 and part 2 claims the reviewers traced:
  - New on the bar, and notices out of the field;
  - rows of three and the drop rule;
  - keys and their routing;
  - the popup's gating;
  - trust flips;
  - history (trusted only);
  - settings and the block lists' check;
  - test-hook state absent from the plain build.
- **Trust split:** each untrusted view has its own in-memory store (confirmed in wry's source), and a pop-up shares its opener's.
- **Downloads:** link-menu downloads are judged by the request policy.
- **Favicons:** untrusted icons never reach disk.
- **Block lists:** the download refuses redirects away from HTTPS and caps the body.
- **macOS:** no private API, use-after-free or new retain cycle found by reading.
- **Trusted pages:** their messages match their strict parsers one to one, and text from pages is set as text.
- **Harness:** every scenario is registered, and the test-only scripts are left out of the plain build.
