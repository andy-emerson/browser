# manual-check.md: M6's changes (draft for the Human)

Draft, 2026-11-24, against `docs/manual-check.md` at `81ada17`. "Line" means a line of that file, and "step" a step number. The new steps (222 on) were written from M6's integration scenarios (`settings`, `pane-sections`, `relaunch-restores`, `favorites`, `keys-way-out`, `untitled-after-titled`, `downloads-panel`) and from the built pages. None has been run by hand.

---

## 1. Lane and Sidebar, throughout

**The rule.** Where a step speaks to the person running it, "row" becomes "lane", and "the pane" or "the rows pane" becomes "the sidebar". Where a step quotes text on screen, it must match that text exactly. Not covered by the rule: file contents (`[[item]]`, `kind = "row"`), log events and scenario names, which keep the code's words.

**Steps that quote on-screen text** (these must change, or the step fails):

| Step | Line | Change |
|---|---|---|
| 6 | 576 | "the rows-pane button (a sidebar icon …)" → "the Sidebar button (a sidebar icon …)". The bar's list adds the star inside the field, left of the notice icon, greyed with nothing shown, and Settings, a gear, between the shield and Downloads (D198). New text: "…the address field, the shield, filled (untrusted, D154), Settings (a gear, D198), the Downloads button…". Field: "at its right end: the star (greyed: nothing to star) and the notice icon…". "The pane is closed" → "The sidebar is closed". |
| 8 | 578 | Add: "The window doesn't shrink below 600 by 320 (D198)." |
| 10 | 592 | "Open the pane (the rows-pane button)" → "Open the sidebar (the Sidebar button)"; "No row is made: the pane is empty" → "No lane is made: the sidebar is empty". |
| 29 | 616 | "Open the rows pane (the sidebar button …)" → "Open the sidebar (the Sidebar button …)". Expect: "The sidebar opens on the left, holding the navigator and, at its foot, "+ Section"…; click the Sidebar button again…". |
| 158 | 814 | File: **New Lane ⌘T, Reopen Closed Lane ⇧⌘T**, Open Address ⌘L, **Close Lane ⌘W**, Print… ⌘P. View: **Show Sidebar ⇧⌘L**, Show Downloads ⌥⌘L, …. History: Back ⌘[, Forward ⌘], Home ⇧⌘H, **Add to Favorites ⌘D**, Clear Browsing Data…. Window: Minimize, Zoom, then **Next Lane ⌃⇥ and Previous Lane ⌃⇧⇥**. |
| 209 | 969 | "(new row, close, reopen, … the rows pane, next and previous row)" → "(new lane, close, reopen, … the sidebar, next and previous lane)". The ⇧⌘L item reads "Show Sidebar" or "Hide Sidebar". |
| 216 | 976 | Add: "On Linux the terminal note reads "…Ctrl+Page Down and Ctrl+Page Up leave it for the next or previous lane, or click the bar or the sidebar." Next and Previous Lane list both their keys (D202). The list also has "Add to or Remove from Favorites"." |
| 217 | 977 | "Next Row, Previous Row" → "Next Lane, Previous Lane". |
| Intro to 208 | 964 | "next and previous row are Control-Tab…" → "next and previous lane are Control-Tab and Control-Shift-Tab on both; on Linux also Ctrl+Page Down and Ctrl+Page Up". |

**Steps that only say "row" or "pane" in their prose** (apply the rule): 3–5, 7, 9, 11, 13, 14, 18, 22, 24, 25, 27, 30–33, 35, 37, 40–42, 44, 45, 48, 49, 51–53, 59, 62, 65, 68–70, 78, 83, 84, 87–97, 100–106, 112, 113, 115, 117, 119, 121–124, 126, 129, 132, 135, 138–144, 149, 150, 152, 156, 163–167, 171, 172, 174, 176, 178–182, 186, 188, 190–193, 197, 198, 200, 202, 203, 206, 208, 210, 213–215. (The list comes from a word search; the "folder" hits there are files, not sections.)

---

## 2. Steps whose expected result changed

| Step | Line | Now |
|---|---|---|
| 1 (header) | 3 | "One check for M1 to M5 together" → "One check for M1 to M6 together". |
| Data folder | 27 | "The browser keeps `navigator.toml` (your lanes and sections, and what a restart restores) there; `favorites.toml` once you star a page; `settings.toml` once you change a setting; `block-lists` …". |
| 38 | 625 | Linux. Do: "Drag the pair's divider off centre. Click New, which adds a second lane (a launcher). Then select the pair's lane again." Expect: "The divider is where you left it: a lane keeps its split (D201). It is evened only when the lane's pages change." |
| 42 | 629 | Last sentence → "The empty view shows only when no lanes the sidebar draws are left: lanes inside a collapsed section don't count (C4)." |
| 43 | 630 | Do: "Open `localhost:8000/ticks.html` in a lane, select it, and click it. Quit and restart. Run `head -n 1 "$MAKO/navigator.toml"`." Expect: "The ticks lane is selected and shown, loading again, with the keyboard in it, and the sidebar is as you left it (D201). The file starts `version = 5` (D200). Step 227 checks the rest of a restore." |
| 45 | 632 | Unchanged (nothing is selected, so the empty view shows). |
| 51 | 643 | Add `favorites.toml` to the data folder's possible contents (if a page was starred). |
| 85 | 697 | Unchanged. |
| 88 | 710 | Expect: "A new lane at the end, selected, showing the launcher: "New", "Type an address in the bar above, or start something here.", then **Start** with a Terminal card and **Favorites** with "No favorites yet. The star in the address field adds the page it shows." It has no address field of its own…" (the rest unchanged; step 233 checks the cards). |
| 174 | 842 | Expect: "The trusted lane shown at quit is shown again and loads, **untrusted**: the shield is filled, as at every launch (D154; C21)." |
| 212 | 972 | **Remove.** Settings is now a panel, and steps 236–246 replace this step. Pairs with their addition. |
| 219 | 979 | "In Settings tick Option as Meta" → "In the Settings panel (the gear) tick Option as Meta". |

---

## 3. New steps: "### M6's first half", after step 221

macOS keys are given. On Linux read ⌘ as Ctrl.

### Sections

| # | On | Do | Expect |
|---|---|---|---|
| 222 | Both | Reset the data folder. Make four lanes: `example.com`, `localhost:8000/ticks.html`, a terminal, `localhost:8000/store.html`. Open the sidebar. Click "+ Section" at its foot, type `Work` and press Return. Then click "+ Section" again and press Escape at once. | Each time, a section named "New Section" appears at the top of the list, its name selected and ready to type, with the keyboard. Return names it Work. Escape leaves it named "New Section" (C16). |
| 223 | Both | Drag the ticks lane's grip into Work, then the terminal's. Drag the terminal's grip out, just above Work's header. Drag store.html's pill onto Work's lane of ticks (to make a pair inside it). | Each lane follows the pointer as a copy, with a dashed placeholder showing where it lands. The release does what was shown: ticks then terminal in Work, indented; then the terminal loose, before Work; then a pair inside Work (the drag is unchanged, D199). |
| 224 | Both | Click Work's header. Press Ctrl+Tab from `example.com` until you come round. Click the header again. With the keyboard on the header (Tab to it), press F2, type `Reading`, press Return; double-click the name, type `Nope`, press Escape. | The first click collapses Work: its lanes are hidden and the header shows it collapsed. Ctrl+Tab skips Work's lanes (C3). The second click opens it. F2 renames it Reading. A double-click toggles twice, then begins the rename, and Escape keeps "Reading" (C16). |
| 225 | Both | Collapse Reading. Drag `example.com`'s grip onto its collapsed header and let go. Open it. Then click Reading's ✕. | Dropped on the collapsed header, the lane goes to the end of Reading, and Reading stays collapsed. Opened, it shows the lane last. ✕ deletes the section with no question, and its lanes stay as loose lanes where it was, still running (C2). |
| 226 | Both | Make a section, put two lanes in it, collapse it, select a lane outside it and close that lane's page, until only the collapsed section's lanes are left. | The empty view shows (C4). Opening the section shows its lanes. Note it if you expected the hidden lane to show instead (Arc does; C16). |

### Restart restores (D201)

| # | On | Do | Expect |
|---|---|---|---|
| 227 | Both | Make a pair (two pages) in a section and collapse another section. Select the pair, click its right page, zoom it in twice (⌘=), drag its divider off centre, leave the sidebar open, then move and resize the window. Quit (⌘Q; Linux: close the window) and start the browser again. | The window is where you left it, at its size. The sidebar is open, the sections are collapsed or open as you left them, the pair is selected, the divider where you dragged it, and the keyboard and outline on the right page, at its zoom; the left page at the default. Both pages load again; no other lane's page loads until you select it (`grep '"engine-load"' ~/mako-log.jsonl` with the debug log, if in use). |
| 228 | Both | Select a terminal lane, quit and restart. Type `echo back`. | The terminal is shown with exactly one new shell, which has the keyboard: `back` is printed. |
| 229 | Both | Quit. Edit `"$MAKO/navigator.toml"`: change `selected = "…"` to `selected = "e999"`. Start the browser. Then quit, unplug or turn off a second screen the window was on (if you have one), and start it again. | The empty view, with nothing running (the saved lane is gone). On one screen, the window opens on it, held inside it. |

### Favorites, the star and ⌘D (D204)

| # | On | Do | Expect |
|---|---|---|---|
| 230 | Both | Open `localhost:8000/ticks.html#top`. Look at the star in the address field (right end, before the notice icon). Click it. Run `cat "$MAKO/favorites.toml"`. Press ⌘D twice. | The star is enabled, unpressed. The click fills it ("Remove from Favorites" on hover). The file holds `version = 1` and one `[[favorite]]` with the address **without** `#top`, titled as the page was. ⌘D unstars, then stars again; the file follows. macOS: History ▸ Add to Favorites / Remove from Favorites says the same. |
| 231 | Both | Show the launcher (New), a terminal, `data:text/html,hi` and `about:blank`. In the terminal, at a `read x` prompt, press Ctrl+D. | The star is there and greyed in each (D121). In the terminal, Ctrl+D ends the `read` (end of input): it is the shell's, and nothing is starred. |
| 232 | Both | Click the shield (trusted), star a page, click it again (untrusted), star another. Quit and restart. | Both are kept in `favorites.toml`. A page starred untrusted is kept too (C9, the Human's ruling pending). |

### The launcher (D205)

| # | On | Do | Expect |
|---|---|---|---|
| 233 | Both | With two or three favorites, click New. Look at it in light and dark mode. Press Tab through it. Middle-click a favorite card. | "New", the line under it, **Start** with the Terminal card (a still of a terminal naming your shell and "in ~"), and **Favorites** with a card each: a page sketch with the site's initial, its title and host, and a quiet ×. Greys only. Tab goes Terminal, then each card and its ×. A middle-click opens nothing new (cards are buttons). |
| 234 | Both | Click a favorite card. Click New again and click a card's ×. Look at the star on that page. | The page opens in the launcher's place, its star filled. The × removes that favorite: its card goes, `favorites.toml` drops it, and the page's star is no longer filled. |
| 235 | Both | Quit. Add a favorite by hand to `favorites.toml` with `url = "https://user:pw@example.com/"`. Start, click New, click that card. | The card is listed. Opening it is refused as a typed address would be: the error page in the launcher's place, nothing loaded. |

### The Settings panel (D198)

| # | On | Do | Expect |
|---|---|---|---|
| 236 | Both | Look at the bar. Click Settings (the gear). Click it again. | The gear sits between the shield and Downloads. The panel drops from it, about 400 px wide, its right edge under the button's and its top at the bar's bottom, over the page, which doesn't move. It holds Home address (empty: the launcher), Downloads folder (the system's) with Choose…, Default zoom (100%), the block lists' Check for updates now with when they last updated, and macOS only Terminal: Option as Meta (off). The second click closes it. |
| 237 | Both | Press ⌘, (Ctrl+,). Press it again. Close it. Open it from Mako ▸ Settings… (Linux: ☰ ▸ Settings…). Linux: with it open, click ☰. | ⌘, opens it; again leaves it open. The menu's Settings… opens it, with the menu closed. Linux: opening ☰ closes it. |
| 238 | Both | Open it and press Tab and Shift+Tab, then Escape, then Space. | Tab moves within the panel. Escape closes it and leaves the keyboard on the gear (its ring shows). Space opens it again. |
| 239 | Both | Close it, in turn, with a click on the page, a click in the address field, a click in the sidebar, and switching to another app. | Each closes it. A click on the page reaches the page too. |
| 240 | Both | Open Settings, then click Downloads. Then click Settings. | One panel at a time: Downloads closes Settings and opens its own, and the other way round. |
| 241 | Both | In Home address type `hello world` and press Return. Then type `example.com` and press Return. Press ⇧⌘H on a page. Click New, then Home there. | The first is refused with the field's own words ("Not an address…") under it, the old value kept, and nothing saved. `example.com` is kept. Home opens it in the page's place, as if typed. New is still the launcher, and Home there opens example.com (D169). |
| 242 | Both | In Home address type `exam` and click the page. Open Settings. Type `exam` again and press Escape. Open Settings. | Both times the field shows `example.com` again: a half-typed address is never kept (C19). |
| 243 | Both | With a page open, set Default zoom to 125%. Open a new page. | The list leaves the panel open. The open page keeps its zoom, and the new one opens at 125%. |
| 244 | Both | Click Choose… and press Escape. Click Choose… again and pick a new, empty folder. First put empty files `settings.txt` and `settings (1).txt` in `~/Downloads`. Then open `localhost:8000/named?name=settings.txt` twice (the test server's named download). Then delete the chosen folder and open Settings. | The system's folder chooser opens over the window, with the panel still open behind it. Escape cancels it, and the folder stays. The chosen folder is shown. The downloads land in it as `settings.txt`, then `settings (1).txt`, numbered against that folder only, not `settings (2).txt` (C15). With the folder gone, the panel says it's missing. |
| 245 | Both | Click Check for updates now. | It says it is checking, then shows a new "last updated" time. |
| 246 | Both | Quit and restart; open Settings. | Every setting is as set. Settings never opens as a lane, and none is restored (an old file's settings page is dropped, C19). |

### The panels at 600×400 (T18)

| # | On | Do | Expect |
|---|---|---|---|
| 247 | Both | Make the window as small as it goes (600 by 320 is the minimum: note the size it stops at), then 600 by 400, with a web page shown. Look at the bar. Open Settings, then Downloads with a download listed; Linux: ☰ and Keyboard Shortcuts. | Every bar control is there, in order, none overlapping or cut off, and the address field keeps its room. Each panel opens inside the window and is drawn to its last row, over the page, never under it. Settings' last rows (Check for updates now; macOS Option as Meta) can be seen. |

### Leaving a terminal on Linux (D202)

| # | On | Do | Expect |
|---|---|---|---|
| 248 | Linux | Have a terminal lane and a page lane. In the terminal press Ctrl+Tab, then Ctrl+Page Down. In the page press Ctrl+Page Up. In the terminal press Ctrl+Page Up. In `less /etc/services` in the terminal, press Ctrl+Page Down. | Ctrl+Tab goes to the shell (nothing changes lanes). Ctrl+Page Down goes to the next lane, and Ctrl+Page Up to the previous, wrapping round, from the terminal and from the page. `less` never sees the key. ☰ shows Next Lane with Ctrl+Tab, and Keyboard Shortcuts lists both (step 216). |

### Titles across sites (C13)

| # | On | Do | Expect |
|---|---|---|---|
| 249 | Both | Open `localhost:8000/arrived.html` (pill "Arrived"). In the same lane open `localhost:8000/untitled.html` (a new test page, below). Back. Then open `127.0.0.1:8000/ticks.html` (another site: another host). Then `data:text/html,hi`. | Over the untitled page, once it has loaded, the pill has no title and shows `localhost` (as a tab shows an untitled page's address). Back shows "Arrived" again. Going to `127.0.0.1`, the pill never shows "Arrived" beside the new address: it clears at the commit, then reads "Ticks …". The `data:` page's pill has no title, and its detail reads "Empty". |
| 250 | Both | On `arrived.html`, type `localhost:8999` (nothing listens there). | The error page shows. The pill keeps "Arrived" and `localhost`, the page under the error page (C14, the Human's ruling pending). |

**New test page** (add to "Test pages", beside `arrived.html`):

```sh
cat > untitled.html <<'EOF'
<!doctype html><meta charset="utf-8"><h1>No title here</h1>
EOF
```

---

## 4. "Left out" (line 992 on)
Add one row: `| M6: the v5 file's repeated ids renewed (C1); a pre-v5 file with a \`folder\` read as a section | File cases, checked by \`cargo test\` and the \`pane-sections\` and \`relaunch-restores\` scenarios; not something to see by hand. |`
