# WHAT.md: proposed changes for the M4 doc review (draft)

Draft: `/home/claude/m4/drafts/WHAT.md`. `/home/claude/WHAT.md` is untouched. Code described: `m4/merge` at `25a5faf`. D158–D160 are cited "(pending approval)"; D161 is cited as "drafted, not yet ruled".

## Changes

| Section | Old (short) | New (short) | Reason |
|---|---|---|---|
| Overview | "Each view has a fixed trust level." | "Each view's trust level is fixed for its life"; adds that the one script of ours in a page is pointer anchoring, isolated, no channel | D154, D127 |
| The four parts: Main | Events: UI, viewer, resize, divider, signal | Adds download progress, list download/compile, waking; Main holds lifecycle triggers, the trust switch, the block lists' rounds and compile helper | D108, D137, D154 |
| The four parts: UI | Bar, address field, pane, layout, file | Adds the shield, the downloads list, the launcher and its messages | D104, D118, D130 |
| The four parts: Viewer | Guard and address checks | Adds the block-list converter (`blocklist.md`) and the anchoring script | D110, D127 |
| The four parts: Wrapper | Views and platform boundary | Adds macOS front piece (closing, downloads, dialogs, link menu), list downloads, wake | D124, D152, D160 |
| Views table | Trust: "Trusted"/"Untrusted"; no launcher | Trust as levels 1/2/3; new launcher row (M4); content view "trust switch M4" | D106, D118, D154 |
| Launch and layout: Launch | "A terminal is reached through New in the menu." | Removed (now under the launcher); adds "trust switch starts untrusted" | D118, D154 |
| Layout | Window, pane, row, divider | Also whether the downloads list is open | D104 (bar view taller while open, `ui.md` `bar_height`) |
| Navigation bar | Menu, back, forward, reload/stop, address field | Adds Downloads button, shield inside the field, every button left of the field | D104, D131 |
| Keyboard shortcuts | Kept | Kept (still true); adds find, zoom, printing arrive with them in M5 | D139 |
| Menu pane | No menu bar note | Same, cites B40 and M5's native menus | HOW M5 row |
| Navigator: Rows | Web pages or terminals | Web pages, terminals or launchers | D118 |
| Navigator: Closing | Pill's close button | Adds a page closing its own window goes the same way | D113 |
| Navigator: New | "New makes a terminal in a new row at the end…" | New adds a launcher row at the end; New and Home move to the bar in M5 | D118, HOW M5 |
| Navigator: Hidden pages | Keep running | Same, adds a page gets its view when its row is first selected | D30 (as built) |
| New: The launcher | — | New bullet: Terminal button, typing in the bar, drops, saved as a page with no address | D118, D143 |
| New: New pages from a page | (was "Pop-ups (M4 and M5)… blocked, with a notice. A banner…") | The link decides; new row after the opener shown at once; shares opener's store (and Linux web process); right-click menu is WebKit's (macOS download items ours); background open left to G16; the pop-up banner is gone from the text and the map | D126, D142, D109 |
| History | Engine's only | Same; adds trusted history planned for M5 (G28) | HOW M5 row |
| Local-network guard | — | Adds "whatever the trust switch says", D133 | D133, D154 |
| Trusted views | Ignore drops | Except the launcher, which takes drops natively | D118 |
| Notices | "A refused address, pop-up, download or paste…" | Refused address, refused launcher drop, refused paste, shell error; notices sit in the address field until M5 (D141) | D126 (pop-ups no longer refused), D104 (downloads not refused), D141 |
| Trust and blocking | — (WHAT had no trust or blocking) | New section: the switch, the shield, a flip ends every web page, what trust governs today (blocking only; G28 for the rest), ad and tracker blocking (lists, converting, compiling, staying current, kept), lifecycle triggers | D102, D103, D106, D107, D108, D110, D115–D117, D119–D121, D125, D129–D131, D133, D134, D137, D145, D146, D150, D153, D154 |
| Pointer anchoring | — | New section: what stays still, the click guard, how (isolated world, every frame/top frame), B48, M5's D158 combination | D127, D132, D135, D140, D158 (pending) |
| Planned app essentials → Everyday features | Upload, download ("refused with a notice", G9), clipboard (G13), drag and drop, pop-ups, all "M4" planned | Rewritten as built: downloads (folder, names, list, interrupted, macOS link menu), dialogs, clipboard, uploads, dragging out, drops (pages, launcher, either half) | D94, D95, D97, D99–D101, D104, D112–D114, D122, D123, D128, D136, D142–D144, D147, D148, D152, D159 (pending), D160 (pending) |
| Upload | "(WebKit already shows the system picker on Linux, pinned by the `upload` scenario)" | Removed: a check result, HOW's | Placement |
| Storage: Site data | "Pages share nothing" | Except a page opened by another, which shares its opener's | D126 |
| Storage: Own files | One paragraph: navigator.toml and Linux content-rules | Bulleted: navigator.toml, content-rules, the `block-lists` folder (installed.toml, lists-<set>, checks.toml, Linux compiled sets); "Trust isn't stored" | D103, D120, D150, D154 |
| Storage: save moments | Under "Own files" | Own sub-heading "When the navigator is saved", same content | Readability |
| Source and build: Four parts | No blocklist.md; main untested by units | Adds `blocklist.md`, `blocklist.tests.md`, `main.tests.md` (lifecycle, list due) | D110, D116 |
| Source and build: licence | — | New bullet: converter stays MPL-2.0 file by file; G25 | D110, G25 |
| Literate source | "the drag-source example in `examples/`" | "the two examples in `examples/`" (drag source; drop target) | `examples/drop_receiver.rs` added in M4 T6 |
| Checks of the source | `no_timers` "uses a clock" | "waits on a clock (reading the steady clock allowed, D138)"; adds `tests/blocklists.sh` and `tests/measure/` | D138, M4 T7/T12 |
| Test hooks | — | Names the easylist.to stand-in and the lists' clock among `UB_TEST_*`; the compile helper is in every build | `main.md` |
| Components | wry "pop-up hooks"; no macOS crates beyond dispatch2; no networking or converter | wry "new-window hooks"; engine row adds macOS 13 (D155) and content rules; adds objc2 family, gtk/webkit2gtk with gio, soup3, Brave's converter (not a package), idna, dirs; toml also for block-list records; HTML/CSS adds launcher | Cargo.toml at 25a5faf, D110, D108, D155 |
| Intended map | Pop-up banner M5 (and edges popview→popup, chrome→popup, rows→popup); "Upload and download M4"; "Clipboard, drag and drop M4"; "Pop-up view M4" | Banner and its 3 edges removed. New M4 nodes: Main lifecycle, lists, trust; Wrapper popview (renamed "New pages' views, built on their opener"), downloads, dialogs, menu, fetch, wake; UI launcher, dlist, shield; Viewer convert, anchor, clip (renamed), drops. "Upload and download" folded into Wrapper downloads and Viewer clip. New M5 nodes: menus, barnew, field, dpanel, trustdata, anchor5; keys gains find/zoom/printing | D109, D118, D154, HOW M5 row, D158 (pending) |
| Built map | M1–M3, Simplify; intro "M1, M2, M3 and Simplify are earned on Linux" | Adds every M4 node and its edges; intro "…Simplify and M4 are earned on Linux", macOS still HOW's | Assumes the Human's M4 ruling |
| v1 | "(M4 window, M5 UI side, M6 viewer side)" | "(M4 wrapper side, …)" | HOW's M4 name |
| Beyond v1 | "A history beyond the engine's back and forward, including a branching history (D50)" | "A branching history (D50)" (trusted history is M5); excluded list adds "a second chrome layout (D157)" | HOW M5 row (G28), D157 |

Checked by script on the draft: every built node and edge appears, identically, in the intended map; every intended node labelled M1–M4 or Simplify is in the built map; every intended edge between built nodes is in the built map; no edge names an unknown node.

## Flags (unsure, or for the Human)

1. **M4 earned.** The built map and its intro assume the Human rules M4 earned on Linux. If not, the M4 nodes come out of the built map and the intro reverts.
2. **D152's password.** The code keeps a sign-in password until the view goes (a trust flip, or a row unloaded and reloaded), not until quit as D152 says. The draft describes the code and cites D152 and G28; it follows whichever way the Human rules the WHY draft's question.
3. **D161 (no system bus)** is not ruled; the draft states the built behaviour and says "drafted, not yet ruled". Drop the citation if D161 isn't recorded.
4. **D158–D160 pending.** D159 and D160 describe code already built (`m4/macfix2`); D158's combination is M5 work, shown only as the M5 node `anchor5` and one sentence. "Pointer anchoring" is D158's name; if D158 is declined, the section keeps D127's "what's under the pointer stays still".
5. **Brave's adblock crate is not a dependency.** D110 chose option B (the converter copied into `src/blocklist.md`), and `Cargo.toml` has no `adblock`. The components table lists the converter as "not a package" rather than the crate the brief named. `gio` isn't a direct dependency either (through `gtk`); it is named in the gtk row.
6. **macOS 13 (D155)** is put on the engine's row as the minimum. The code still holds pre-13 paths in full screen (`macos.md` "Following the state"), so the minimum may be design not yet carried out in code (WR-P4, an M5 proposal?). Remove it if D155 isn't yet in force.
7. **Naming downloads.** WHY D94 says WebKit numbers clashing names; the code (`linux.md`, `macos.md`, `mod.md` `numbered`) says wry does. The draft says "numbered on a clash" without saying who.
8. **Linux's own Download Linked File** probably bypasses the request policy (by reading, M4 plan's last entry). The draft says only that Linux's menu items are WebKit's own; the finding is HOW's.
9. **Node placement.** `drops` and `clip` are in the Viewer box (as the old "Clipboard, drag and drop" was) though their code is in main, the UI's `ViewNavigator` and the wrapper; `anchor` is in Viewer though its prose is in `wrapper/mod.md` and its script in `assets/content/`. Move them to Wrapper if the boxes should follow the code's documents.
10. **trustdata (M5)** carries open questions (G28's "when done", D46 reopened). It is in the intended map as other gated items are (folders, G15); drop it if it should wait until G28 closes.
11. **Known gaps cited inline** as the old text did (B4, B1, B20): B40, B48, B50, and the pointer still seen under a macOS dialog. Move any of these to HOW only if you'd rather WHAT name none.
12. **D156 (`$document`)** is decided but not built (the converter still gives Brave's empty type list); the draft doesn't mention it. Likewise D126's "open in a row that waits" right-click choice, which isn't built: the draft says it is left for G16, as D142 does.
13. **"A second chrome layout (D157)"** added to the excluded list: D157 closes G23 with one layout, but it isn't phrased as an exclusion from v1. Drop it if that over-reads D157.
