# WHAT.md: M6's changes (draft 2, for the Human)

Draft, 2026-11-27, against `docs/WHAT.md` at `61ef599` (`m6/merge`), checked against `src/ui.md` and `src/main.md` at the same commit. Line numbers are that file's. It replaces draft 1 (2026-11-24), which assumed launching where you left off, a settings panel, no sidebar tabs and favorites v1.

## Three questions first

1. **The M6 nodes M6 didn't build.** The intended map still gives M6 three nodes that moved out on 2026-11-26: "Dialogs as one page of ours; the dividers and the outline shared" (the D186 refactor), "Permission prompts" and "Secrets manager (D48)". **Recommend:** label them "after the Chromium move", with no milestone number, until the Chromium plan places them. HOW then gives them a gate.
2. **Marking M6 built.** The built map gains M6's nodes only once you rule M6 earned (review step 4). This draft writes them in, marked **[on the ruling]**.
3. **Lane or row: ruled (the Human, 2026-11-27 17:29 PT): rename throughout.** WHAT says *lane* for a row and *the Sidebar* for the rows pane everywhere (about 120 lines), with one Overview line naming the code's `Row` and "rows pane". The items below still say "row" and are read with that rename.

## Overview (lines 18–40)
- After the parts list, add: "A lane is `Row` in the code, and the Sidebar is the rows pane."
- 36: "the settings page and the error page" → "the Settings and Keyboard Shortcuts windows, and the error page".
- 39: "the files the rows, the history and the settings are kept in" → "…the rows, the history, the favorites and the settings…".

## Views table (lines 61–67)
- 63: "the rows pane" → "the Sidebar (the rows pane), with its Open, History and Favorites tabs". The ☰ menu stays Linux's.
- 64: the launcher's message set now carries an address or a lane's addresses (`OpenFavorite`, `RemoveFavorite`, `OpenLane`, `RemoveLane`). "messages with no fields" → "every message checked; a favorite's address or a lane's addresses only". The milestone becomes "M4; favorites M6".
- 65, replace: `| The Settings window, at most one, a window of its own | Level 1, ours | Yes, every message checked | The browser's own bundled page only | Page M5; window M6 |`.
- Add a row for the Keyboard Shortcuts window if it is a window of its own: `ui.md` calls it "the Keyboard Shortcuts window". **[Agent to confirm against `main.md` before recording.]**

## Launch and layout (72–83)
- 72 → "**Launch** (D54 as ruled 2026-11-24, D154). Every launch starts untrusted at the launcher, with nothing loaded: no row is selected, no page loads and no shell starts until the user chooses. Everything else is as it was at quit: the rows and their sections, each section open or collapsed, each page's zoom, the pane open or closed and its tab, and the window's frame. If reading a file left a notice, the pane opens."
- 73: "500 by 320 (with the pane open, the pages keep 200 pixels)" → "600 by 320 (D198; with the pane open, the pages keep 300 pixels)".
- 74–79, the bar: the address field also holds the favorites star at its right, beside the notice icon (M6 T16). The last item is "☰ on Linux, which opens the menu, and a gear on the Mac, which opens Settings (the Human, 2026-11-24)".
- 83 → "**The Sidebar** (the rows pane) is 300 pixels wide, fixed (D181). The Sidebar button opens and closes it; collapsed, it is fully hidden. It has three tabs: Open (the page navigator), History and Favorites (below)."

## Keys and menus (86–119)
- 87: the row keys are now named New Lane, Reopen Closed Lane, Close Lane, and Next and Previous Lane. Next and previous also take Ctrl+Page Down and Ctrl+Page Up on Linux, a second pair that works from a terminal too. The Mac keeps ⌃Tab and ⌃⇧Tab. Add: Show History (⌘Y, Ctrl+H), Show Favorites (⌥⌘B, Ctrl+B) and Add Lane to Favorites (⇧⌘D, Ctrl+Shift+D).
- 95: "So there is no keyboard way out of a terminal on Linux, only a click (G33)" → "Ctrl+Page Up and Ctrl+Page Down still leave a terminal on Linux (G33 closed)".
- 104–110, the Mac's menus as `MAC_MENUS` has them:
  - File: New Lane, Reopen Closed Lane | Open Address | Close Lane | Print…;
  - View: Show Sidebar, Show Downloads | Reload, Stop | the zoom items, then full screen;
  - History: Back, Forward, Home | Show History, Show Favorites | Add to Favorites, Add Lane to Favorites | Clear Browsing Data…;
  - Window: Next Lane and Previous Lane.
- 113: Linux's ☰ menu has the same groups as sections. Settings… comes before Keyboard Shortcuts in the last section.
- 114: "Untrusted pages keep nothing on disk, so it clears what trusted pages kept" → "It clears what was kept while the trust settings let pages keep it (Trust, below)".
- 115: Keyboard Shortcuts is a window, not a panel **[see the Views question]**.
- 116–119 → "**Settings** (D180, D188, D198). Settings… (the gear on the Mac) opens the Settings window, at most one, never saved in `navigator.toml`. Its settings: Home address (D169); Downloads folder; Default zoom; Appearance (light, dark or the system's); on the Mac, Terminal: Option as Meta; and Trust, one setting per member of the trust switch (below). The block lists' Check for updates now is there too, as the lists' own state. How a value is kept: unchanged."

## Pages and the navigator (122–149)
- 123: "launchers or the settings page" → "or launchers".
- 124: "The shares aren't saved, and they reset when another row is selected (D39)" → "A row's dividers stay where the user put them until a restart (D39 as ruled 2026-11-24), and each row starts evenly split after one."
- After 128, add a **Sections** item: the Open tab's rows can be grouped in named sections. "+ Section" makes one. A section can be renamed, deleted (its rows go loose) and collapsed. Rows and pages drag in and out with the same drag.
- After the navigator, add **History and Favorites tabs** (M6). Both are full lists with a filter at the top that matches titles and addresses. History is grouped by day, newest first; Favorites is in the user's order, in sections. An item is drawn as a lane of pills, and a click opens it as a new lane in Open, never replacing one. Items can be removed. Favorites can be reordered by drag and grouped with their own "+ Section". The History tab's foot has Clear History, with an inline confirmation.
- Add **Favorites** (D204): a page or a whole lane. They are added by the star (the shown page), by Add Lane to Favorites, by right-clicking a lane, or by dragging a page or lane onto the Favorites tab. Kept in `favorites.toml`, version 3.
- 149: "(D168; see Trust)" → "(D168), when the trust settings record history (see Trust)".

## Addresses and requests
- Add: on macOS, web pages send Safari's user agent, with the installed Safari's version (M6 T37). If that can't be read, they keep WKWebView's own.

## Trust and blocking (196–219)
- 207–209: rewrite "What the switch governs" as the master switch (the Human's principle, 2026-11-25). The switch owns no behaviour; it switches its members (blocking, site data, history), each with a safer form and a looser one. Untrusted gives a member its safer form, trusted its looser one, unless the member's setting fixes it at one form. Changing a setting that changes what a new view would take ends every web page, as a flip does.
- 214: "Nothing else reads it yet (Show History is later)" → "The History tab reads it".
- 215–219: add the History tab's Clear History beside Clear Browsing Data….

## Pointer anchoring (250–265)
- Add the overlay rule after 252: "A candidate in a fixed or absolute box is skipped when a clickable element lies beneath it, outside the box and not around it. The element beneath is held instead, so a hover preview floating over a list doesn't anchor the list (the Human's option A, 2026-11-26)."
- Add: an anchor that vanishes, is hidden or has no size moves nothing, and the anchor is chosen again.

## Everyday features
- 276: "Each page has its own level while it lives, which isn't saved" → "Each page keeps its own level, saved in `navigator.toml` when it differs from the default".
- 302 (the launcher): it lists every favorite under Start, with sections as headings and a lane favorite as one card. Opening a page favorite replaces the launcher. Opening a lane favorite opens a new lane **[pending T47 and your ruling on replace or new]**.

## Storage (307–327)
- 313: "version 4, rows of up to three…" → "version 5: loose rows and sections in the user's order, each section with its name, whether it is collapsed and its rows; the pane's tab; the window's frame; each page's zoom. Versions 1–4 are converted."
- Add `favorites.toml`, version 3: pages and lanes in sections, in the same shape as `navigator.toml` v5. Versions 1 and 2 are read.
- `settings.toml`: add Appearance and Trust.

## Components (around 397–403)
- 403: "the rows pane … the settings page" → "the Sidebar and its tabs … the Settings and Keyboard Shortcuts windows".

## Intended map (406–575)
- 26, 48, 65: relabel as in question 1.
- 47: "The settings page and settings.toml<br/>M5" → "Settings and settings.toml<br/>page M5; window M6".
- 35: "Rows, split view, focus, empty view" → "Rows, split view, focus, the launcher at launch<br/>M3; three per row M5; sections M6".
- Add M6 nodes: "The Sidebar's History and Favorites tabs<br/>M6"; "Favorites: star, lanes, sections, favorites.toml<br/>M6"; "The trust switch's members and settings<br/>M6"; "Appearance<br/>M6"; "Safari's user agent (macOS)<br/>M6". Edges: tabs ← rows, trustdata; favorites ← rows, tabs; members ← trustdata, settings.

## Built map (575–670)
- **[on the ruling]** Add the M5 nodes the built map still lacks, then the M6 nodes above. Check that the built map is a subset of the intended one, node by node.
- 599: "empty view" → "the launcher at launch".

## v1 and Beyond v1 (675–696)
- 680: "The niche milestones' plan is written when M4–M6 …" → after M6, the Chromium move (`mako-browser`) comes before M7–M10 (the Human, 2026-11-26). **[HOW owns the order; this line points there.]**
- 687: "Show History" is built. Keep only "a branching history (D50, D168)".

## Found outside WHAT (for HOW's bug list; fix later in a doc pass on the code's own prose)
- `src/ui.md` (around 9071) says "the pane has no menu of its own". Right-clicking a lane now opens one (N3).
- The checks: I compared against the code only the items I read: the menus, the titles, the settings, the trust members, the launch and `navigator.toml` v5. The bracketed items are not yet checked.
