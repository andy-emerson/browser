# WHAT.md: M6's changes (draft for the Human)

Draft, 2026-11-24, against `docs/WHAT.md` at `81ada17`. Line numbers are that file's. Each item gives the replacement text for the lines it names. D-numbers D199–D206 are the WHY draft's.

**How these changes treat the two maps.** The intended behaviour below describes the design as built on `m6/merge`. The maps never claim that a component works. M6's new nodes go into the **intended** map now. They go into the **built** map only when the Human rules M6 earned. M6 has only its first half built, so that ruling is not due yet.

**A wording choice for the Human (C7).** User-facing text now says "lane" and "Sidebar", while the code keeps `Row` and "rows pane". The options for WHAT, whose reader is a developer:
- (a) **Recommended:** say "lane" and "the sidebar" throughout, with one line under Overview: "A *lane* is `Row` in the code, and the *sidebar* is the rows pane, until the code's rename (`HOW.md`)."
- (b) Keep "row", and name the UI words only where WHAT quotes UI text.

The drafts below use (a). Under (b), read "row" for "lane".

---

## Stale lines found (and their fixes below)

| Line(s) | Says | Now |
|---|---|---|
| 72 | The browser opens to the empty view (D54) | It restores the last state; the empty view only when there's nothing to restore (D201) |
| 73 | The window's minimum size is 500 by 320 | 600 by 320 (D198) |
| 74–79 | The bar without Settings or the star | Settings (a gear) left of Downloads; the star in the field (D198, D204) |
| 83, 116–119 | "Settings are a page"; Settings… opens a page in a row | A panel from the bar's Settings button (D198) |
| 65 | The settings page in the Views table | Gone; the panel joins the UI views |
| 82 | The kind icon includes "the settings page" | No settings kind |
| 95 | No keyboard way out of a terminal on Linux (G33) | Ctrl+PageUp/PageDown (D202) |
| 104–110 | The Mac menus say "row", "rows pane"; no favorites item | Lane, Sidebar; Add to Favorites (⌘D) |
| 124 | Shares aren't saved, reset when another row is selected (D39) | Kept and saved (D201) |
| 123 | The kinds include "the settings page" | Web pages, terminals, launchers |
| 137 | Pills: title rule not stated | A blank title clears; the title held only within a site |
| 138–143 | The launcher: a Terminal button | Cards under Start and Favorites (D205) |
| 167 | Full screen "built on `m5/fsfix2`, not yet merged" | Merged in M5 (`1886189`); stale since M5 |
| 173 | "Prompts instead of refusals are M6" | M6's second half, after the probe's verdict (D206 ruled, not built) |
| 198 | Trust never stored | Still true; add how it meets restore (C21) |
| 237 | "the settings page's Check for updates now" | The Settings panel's |
| 276 | Zoom "isn't saved" | Saved with the page (D201) |
| 280 | Download numbering | Numbered against the folder it lands in |
| 313 | `navigator.toml` version 4 | Version 5 (D200) |
| 313–318 | No `favorites.toml` | Added |
| 321–327 | When saved | The frame and the split go out with each save |
| 403 | "the settings page" among our HTML | The settings panel |
| 452–454 | Intended map: "settings page", "Folder management M8" | Panel; sections M6; favorites M6 |
| 572 | "M5's nodes aren't shown here: M5 waits on the Human's ruling" | M5 was ruled earned 2026-11-24 (`HOW.md`), so its nodes belong in the built map. This is a leftover from M5's review, outside M6's delta |
| 677, 688 | M8 holds folders; bookmarks until G31 | Folders gone from M8 (D199); G31 stays |

---

## Replacement text, by section

### The four parts (lines 33–39)
- 33 → `  - the sidebar and its lanes and sections;`
- 34 → `  - the launcher New opens, with the favorites;`
- 35 → `  - the panels over the page: the downloads panel, the Settings panel, the find bar, the notice panel, Linux's ☰ menu, Clear Browsing Data… and Keyboard Shortcuts;`
- 36 → `  - the error page;`
- 39 → `  - the files the lanes, the favorites, the history and the settings are kept in.`

### Views (lines 63–65)
- 63, first cell → `UI views: the navigation bar; the sidebar; the downloads and Settings panels; the find bar; the popup (Linux's ☰ menu, Clear Browsing Data…, Keyboard Shortcuts); the error page`. In the milestone cell, add `; Settings panel M6`.
- 64 → `| Launcher view, one per lane New made, until the user chooses | Level 1, ours | Yes: Terminal, and opening or removing a favorite, its address checked as one the list could hold | The browser's own bundled page only | M4; cards and favorites M6 |`
- 65: **delete** (the settings page row).

### Launch and layout (lines 72–83)
- 72 → **Launch** (D201). The browser opens as it was at quit: the lanes and sections, the selection and focus, each lane's split, the sidebar open or closed, the window's frame (on the screen it overlaps most, held inside it) and each page's zoom. The shown lane's pages load again; every other lane waits unloaded until selected. The empty view (D54) shows only when there is nothing to restore: no selection saved, or the saved lane gone. It also shows whenever nothing is left to show. The trust switch starts untrusted (D154), so a restored lane loads untrusted (C21).
- 73, last sentence → `The window's minimum size is 600 by 320 (D198; with the sidebar open, the pages keep 300 pixels).` The minimum is a request to the window system; a smaller window is still laid out (`ui.md`, "The bar, the pane and the content area").
- 74–79 → Left to right:
  - the Sidebar button (a sidebar icon);
  - Back, Forward, Reload/Stop, Home and New;
  - the address field, which holds the active viewer's kind icon at its left, and at its right the favorites star (D204) and the notice icon;
  - the shield, Settings (a gear, D198) and Downloads;
  - on Linux, the ☰ menu.
- 82: in "the launcher or the settings page" → `or the launcher`.
- 83 → **The sidebar** is 300 pixels wide, fixed (D181). The Sidebar button opens and closes it. When collapsed, it is fully hidden. It holds the page navigator, with "+ Section" at its foot.

### Keys and menus (lines 87–119)
- 87 → **Lanes:** new lane, reopen closed lane (the last 10 web pages closed, kept in memory), open address, close lane, next and previous lane (⌃Tab and ⌃⇧Tab, Ctrl+Tab and Ctrl+Shift+Tab; on Linux also Ctrl+Page Down and Ctrl+Page Up, D202), the sidebar, Downloads, and add to or remove from favorites (⌘D, Ctrl+D).
- 95 → **A terminal** gets every key on Linux, the reserved ones included (Ctrl+W deletes a word), except Ctrl+Page Down and Ctrl+Page Up, which are Next and Previous lane from anywhere and never reach the view (D202). On the Mac, ⌘ keys are the app's and Ctrl keys the terminal's, as in Mac terminals, and there is no Page-key way out (C6). Next and previous lane are greyed there, so ⌃Tab reaches the terminal. Option types characters, unless Option as Meta is set. Ctrl+D reaches the shell.
- 104–110:
  - File: New Lane, Reopen Closed Lane, Open Address, Close Lane, Print…;
  - View: Show/Hide Sidebar, Downloads, Reload, Stop, the zoom items, full screen;
  - History: Back, Forward, Home, Add to/Remove from Favorites, Clear Browsing Data…;
  - Window: Next Lane and Previous Lane, with macOS's own items.
- 116–119 → **Settings** (D180, D198). A panel from the bar's Settings button, 400 pixels wide, under the button and over the page, which doesn't move. Settings… (the Mako menu or ☰) and ⌘, / Ctrl+, open it, and the button toggles it. It closes as the downloads panel does, and only one of the two is open at a time. It stays open while its own folder chooser or list is up. Escape discards a half-typed Home address.
  - **The settings:** the Home address (D169); the Downloads folder (GTK's or AppKit's folder chooser, with a note when the chosen folder is gone); the Default zoom; and, on the Mac only, Terminal: Option as Meta (off by default).
  - **The block lists:** Check for updates now, with when they last updated.
  - **How a value is kept:** unchanged (keep line 119).

### Pages and the navigator (lines 122–143)
- 123 → **Lanes and sections** (D199). The navigator is a list in the user's order of loose lanes and sections. A section has a name and is open or collapsed, and it holds lanes, or none. Each lane holds one, two or three pages: web pages, terminals or launchers.
- Insert after 123 → **Sections** (D199). "+ Section" at the sidebar's foot makes "New Section" at the top of the list, its name ready to type. A double-click or F2 renames it, a click on its header collapses or opens it, and its ✕ deletes it, its lanes left loose in its place, with nothing closed. Sections reorder by dragging their header. Lanes drag in and out by the drag below, and a drop on a collapsed header appends to it and leaves it collapsed. Next and Previous lane skip a collapsed section's lanes unless the selected lane is in it. A selected lane inside a collapsed section isn't drawn (C16, to rule).
- 124 → **Selection.** At most one lane is selected and shown. Its pages are shown side by side, in equal shares to start, with a draggable divider between each pair of neighbours. One of three dividers moves only its two neighbours. A lane keeps its split when another is selected and over a restart, and it is evened only when its pages change (D39 as changed by D201). Left in the lane is left on screen.
- 133, closing → add: `If only lanes inside collapsed sections remain, the empty view shows (C4).`
- 137 → **Pills** show the page's title and icon (D170). A page that finishes loading with no title has none, and the pill shows its detail line, as a tab shows an untitled page's address. Within one site (scheme, host and port) the old title is kept through a navigation until the new one arrives. A commit to another site clears it at once, so one site's title never sits beside another's address (C13). Over an error page, the pill shows the page under it (C14, to rule). A launcher's pill reads "New", with "Launcher" as its detail (D192). A `file:` page's detail is "Local file" (D90).
- 138–143 → **The launcher** (D118, D192, D205). Our own view in the new lane. Under "New" it says "Type an address in the bar above, or start something here.", then:
  - **Start:** a Terminal card, a still of a terminal naming the user's shell and its start folder. It makes the lane a terminal with its own shell, and there can be several.
  - **Favorites:** one card per favorite, with a page sketch showing the site's initial (not its icon, C18), its title and host, and a quiet ×. A card opens its page in the launcher's place, with a typed address's checks. The × removes it. With none: "No favorites yet. The star in the address field adds the page it shows."
  - Cards are buttons, not links, so nothing opens from our view by a middle-click.
  - An address typed in the bar makes the lane that page, and the cursor starts in the address field. Files, links and addresses dropped on it open there. Nothing turns a page into a terminal.
  - The launcher is a kind of its own in `navigator.toml` (version 3 and later).
- Insert after the launcher → **Favorites** (D204). The star in the address field keeps the shown page in `favorites.toml` and takes it out again, as do ⌘D and Ctrl+D. Only `http`, `https` and `file` pages can be starred, and elsewhere the star is greyed (D121). An address is kept in standard form without its fragment. The title kept is the one at starring, and the list keeps starring order. A page can be starred while untrusted too (C9, to rule). Ctrl+D goes to a page first, as the browser's unreserved keys do, and always to a terminal.

### Addresses and requests
- 173 → **Permissions.** Pages' requests for the camera, the microphone, location and notifications are refused, with no prompt, on Linux by WebKitGTK; on macOS likely not (B21). Prompts are M6's second half, after the CEF probe's verdict: ask every time untrusted, remember per site trusted (D206, not built).
- 185: unchanged. The restricted-port limit stands while C12 is open.
- 167: delete "This is built on `m5/fsfix2`, not yet merged; `m5/merge` still turns the engine's setting off for every page but the shown, focused one (`HOW.md`)." (stale since M5's merge).

### Trust and blocking
- 198 → `  - The browser starts untrusted at every launch, and the switch is never stored, so a lane restored at launch loads untrusted (D201, C21).`
- 237: "the settings page's Check for updates now" → "the Settings panel's Check for updates now".

### Everyday features
- 276 → **Zoom** steps through Chrome's and Safari's levels, from half to three times. Each page has its own level, saved with it in `navigator.toml` when it isn't the default (D201). A new page starts at the Default zoom setting.
- 280, numbering → `numbered on a clash with what is in the folder it lands in ("name (1).txt"); wry's own numbering against the system's Downloads folder is undone for a chosen folder (C15).`

### Storage (lines 313–327)
- 313 → `navigator.toml`, the sidebar in the user's order, and the state a restart keeps: **version 5** (D200), one `[[item]]` list of loose lanes (`kind = "row"`) and sections (`kind = "section"`: `id`, `name`, `collapsed`, its lanes); `selected`, `focused`, `pane`, `[window]`; each lane's `dividers`; each page's `zoom` when it isn't the default. Versions 1–4 are converted as they are read (a non-empty `folder` becomes a section, and an old settings page is dropped), and written as version 5 at the next save. Repeated ids are renewed in version 5 and refused in 1–4 (C1). The damaged-file rule is unchanged.
- After 315, insert → `- \`favorites.toml\`, the favorites (D204): \`version = 1\`, then one \`[[favorite]]\` per favorite (\`url\`, \`title\`) in starring order.`
- 321–327, add a line → `A divider drag writes nothing itself: its split, and the window's frame (not read while full screen, maximized or minimized), go out with the next save.`

### Components (line 403)
- 403 → `| HTML / CSS | The bar, the sidebar, the launcher, the panels and popup, the find bar, the Settings panel, the error page |`
- 401 → add `favorites.toml` to the toml row.

### Intended map (lines 410–568)
- 438 `pane["Rows pane<br/>M2"]` → `pane["The sidebar<br/>M2"]`
- 439 `nav[...]` → `nav["Page navigator and navigator.toml<br/>M2; version 5, restore at launch M6"]`
- 441 `launcher[...]` → `launcher["The launcher<br/>M4; cards M6"]`
- 452 `settings["The settings page and settings.toml<br/>M5"]` → `settings["Settings and settings.toml<br/>M5; the bar's panel M6"]`
- 454 `folders["Folder management<br/>M8"]` → `sections["Sections in the sidebar<br/>M6"]` (the edge `rows --> folders` becomes `rows --> sections`, plus `drag --> sections`)
- Add `favorites["The favorites: the star, favorites.toml, the launcher's list<br/>M6"]` with edges `chrome --> favorites`, `launcher --> favorites`.
- Add `wayout["The way out of a Linux terminal<br/>M6"]` folded into `keys`'s label: `keys["Keys and opening behind; find, zoom, printing<br/>M5; Ctrl+PageUp/PageDown M6"]`. That is one node, not a new one.
- The built map gets **none** of these until M6 is ruled earned.

### Built map (line 572)
- 572 → `M1, M2, M3, Simplify and M4 are earned on Linux, M4 on macOS too, and M5 is earned (the Human, 2026-11-24). Whether M1–Simplify are earned on macOS is HOW.md's to record. M6 is in its build (its first half built) and none of its nodes is shown.` Add M5's nodes (`commands`, `saved`, `menus`, `keys`, `active`, `drag`, `icons`, `barnew`, `field`, `dpanel`, `trustdata`, `settings`, `anchor5`, `dialogs` Linux) and their edges. That is the M5 doc review's leftover; it could go in a separate doc pass if the Human prefers.

### v1 and beyond (lines 675–688)
- 677 → `- **M8, the navigator:** where new lanes go, the queue, and bookmarks if G31 places them there. Sections were built in M6 (D199).`
- 675: M6 is now in two halves: "M6 the viewer side, in two halves: what carries over to any engine first, and the refactor (D186), permission prompts and passwords after the CEF probe's verdict." The second half depends on the probe, so this should not read as a promise.
- 688: unchanged unless the Human rules that favorites close G31.

### Removals that pair with these additions
- The settings page: the Views row (65), "the settings page" in lines 36, 82, 123, 237 and 403, and line 116's "opens the settings page in a row of its own".
- "No keyboard way out of a terminal" (95), "The shares aren't saved" (124), "which isn't saved" (276), "version 4" (313), and M8's folders (454, 677).
- The stale `m5/fsfix2` sentence (167).
