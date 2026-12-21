# WHAT

The developer's description of Mako: a browser for running browser apps, whether they're served from the web or from the local machine. The maps below describe the design; they never claim that a component works. Which milestones are earned is recorded in `HOW.md`.

## Overview

A web browser for macOS and Linux, written in Rust. Windows isn't built or compiled. The platform boundary leaves room for it (D49), but the terminal has only a Unix version.

One window (tao) holds several web views, embedded with wry. The engine is the one the operating system supplies: WebKit on macOS, WebKitGTK on Linux, and WebView2 on Windows (D1). A probe of Chromium (CEF) as a second engine is planned in M5.5. It decides nothing by itself (D187; `HOW.md`).

Each view's trust level is fixed for its life (D154). Web pages run inside their views as the engine runs them, and the browser adds only what the engine doesn't do (D20). Our scripts in a web page run only in the engine's isolated worlds, which the page can't see or reach:
- pointer anchoring and the click guard (`assets/content/anchoring.js`), which also reports the user's click on a web page's `file:` link, and on macOS on a local page's link out of its folder;
- one-line scripts that read the selection for find, and ask the page to leave full screen;
- on Linux, a watch on the page's colour scheme.

Two of these talk to the browser, each through one narrow handler: the click guard's `makoGuard` (on macOS it carries only those click reports) and the colour scheme's `makoBackground` (Linux only). They are the only exceptions to D7's "no channel" (D184).

## The four parts

The code is organized in four parts by job (D62). This is the account of how they fit together. Each part's source opens by naming its place here.

- **Main** is the event loop. Everything that happens arrives here as an event, and main passes each one to the part whose job it is:
  - from the UI: a click, a key's command, a menu item or a typed address;
  - from a viewer: a page loading, a shell ending, or a link a terminal or a page asks to open;
  - a download's progress, or a block list's download or compile ending;
  - the system waking from sleep, the window resizing, or a drag of a divider;
  - a folder chosen in the system's chooser;
  - a termination signal (caught by the wrapper).

  Main holds five things of its own: the lifecycle triggers (D108); the trust switch and what it governs (D154, D167); the block lists' rounds of checking, downloading and compiling, with their compile helper (D137); the browser's commands (D166, D180); and the settings in force (D180). It's the same on every platform.
- **The UI** decides where the viewers are, how they look and what the user controls:
  - the navigation bar and the address field;
  - the Sidebar: its Open, History and Favorites tabs, and the lanes and sections;
  - the launcher New opens, with the favorites;
  - the panels over the page (the find bar, the suggestion list under the address field, Linux's ☰ menu, Clear Browsing Data… and Keyboard Shortcuts), and the right pane, with its Notices and Downloads tabs;
  - the Settings window and the error page;
  - the layout of the views, the dividers and the active viewer's outline;
  - the keys and the menus' items;
  - the files the lanes, the history, the favorites, the settings and the saved queries are kept in.

  It reads the messages that all of these views send, and it marks a navigation the user started. It never decides what is inside a viewer.
- **The viewer** is what's inside each view on screen.
  - **Pages** are drawn by the engine. The viewer adds the few rules the engine doesn't give: the local-network guard, the checks every address passes (typed or not), and the block-list converter (`blocklist.md`, our own, D110), whose rules WebKit enforces. Pointer anchoring and the click guard are a script of ours (`assets/content/anchoring.js`) that the wrapper gives every content view.
  - **The terminal** is ours. It is the user's shell in a pseudo-terminal, drawn by xterm.js, with the paste guard at its door.
  - **Markdown pages** are ours around the file's content: its Markdown turned into HTML in Rust, and what the page may load or open (`markdown.md`). The wrapper serves it in a view of its own. The editor beside it is ours too: a page of ours showing the text, which Rust holds (`editor.md`).
  - **Table pages** are ours: a grid page of our own, and the file read in Rust with Apache Arrow's readers, a reader thread per grid (`table.md`, `grid.md`). Only the rows on screen reach the page.
- **The wrapper** talks to wry and the engine. It builds each view with its settings, and it holds everything that differs by platform, behind one boundary. There is one shared document (`mod.md`), one each for Linux and macOS, and `unix.md`, the terminal's master side.
  - `unix.md` is compiled into the library as part of the viewer, because the viewer's `Pty` is built on it (D71).
  - On macOS one piece of our own sits in front of wry's delegates and takes what wry keeps to itself: a page closing its window, downloads, dialogs, the link menu's download items, and failed loads (D124).
  - On both systems the wrapper draws a page's dialogs itself, inside the page's view (D152, D114), and builds the menus (D180).
  - It also downloads a file with the system's networking (the block lists) and hears the system wake.
  - A Windows document would be added beside them, with a Windows version of the terminal's master side.

A typed address shows the parts working together:
1. The UI reads it from the address field and shapes it into a URL.
2. Main has the viewer check it, then hands it to the active viewer.
3. The wrapper tells the engine to load it, and the engine draws the page.
4. When the page commits, the event comes back through the wrapper and main, and the UI shows the address the engine reports.
5. A refused address never reaches the engine. The UI shows our error page in the page's place instead.

## Views

| View | Trust | Message channel to the browser | Loads | Milestone |
|---|---|---|---|---|
| UI views: the navigation bar; the Sidebar; the find bar; the popup (Linux's ☰ menu, Clear Browsing Data…, Keyboard Shortcuts); the error page; the suggestion list; the right pane (Notices and Downloads) | Level 1, ours | Yes, every message checked against its own closed set | The browser's own bundled pages only | Bar M1; pane M2; lanes M3; panels, popup, error page M5; suggestion list W2; the right pane W5 (the notice pane W2) |
| Launcher view, one per lane New made, until the user chooses | Level 1, ours | Yes, messages with no fields | The browser's own bundled page only | M4 |
| The Settings window's page, at most one, in a window of its own | Level 1, ours | Yes, every message checked | The browser's own bundled page only | Page M5; window M6 |
| Terminal view, one per terminal page | Level 1, ours | Yes, a closed set: its shell's input and pastes, a link to open or hovered, and the answer to a link's question | The browser's own bundled page only | M2; links and drops W1 |
| Grid view, one per table page | Level 1, ours | Yes, a closed set: `ready`, and asks for `rows` and a `cell` of the one file its reader holds | The browser's own bundled page only (`assets/table/table.html`) | W6 |
| Editor view, one per Markdown page showing its bar or its text (Edit, Preview's bar, a split's editor) | Level 1, ours | Yes, a closed set: `ready`, `edit`, and the bar's buttons (`show-edit`, `show-preview`, `split`, `save-as`) | The browser's own bundled page only (`assets/editor/editor.html`) | W5 |
| Markdown view, one per Markdown page | Its own: a file's content, served by our own page with JavaScript off; incognito whatever the trust switch says | None | Its file and its folder's images, on our own scheme (`mako-md`); images from the web, under the content rules | W4 |
| Content view, one per web page. Up to three are on screen, and hidden ones keep running | Level 3, in secure mode; or level 2 if made while the trust switch is on (D106, D154) | None from the page. Our scripts' two handlers, in isolated worlds only (D184) | Public sites over HTTPS; the local machine and local network over plain HTTP too | One shown M1; several M2; two on screen M3; trust switch M4; three on screen M5 |

## Intended behaviour

### Launch and layout
- **Launch** (D54 as ruled 2026-11-24, D227). Every launch starts at the launcher, with nothing loaded: no lane is selected, no page loads and no shell starts until the user chooses. Everything else is as it was at quit: the lanes and their sections, each section open or collapsed, each page's zoom, the Sidebar open or closed and its tab, and the window's frame. The trust switch starts as the At launch setting says: by default as it was at quit, and secure at a first launch or when the setting can't be read (D227). If reading a file left a notice in the Sidebar, the Sidebar opens. Notices found at launch open the right pane at Notices once, without taking the keyboard. The same launcher shows whenever nothing is left to show.
- **Layout.** The UI computes each view's rectangle from four things: the window size, whether the pane is open, the selected lane, and its dividers. It resizes the views whenever any of these change. The panels lie over the page and never move it. The right pane floats over the right edge of the page area, as wide as the Sidebar, and never narrows the pages, with or without the Sidebar. Views over the pages stack, from the bottom up: the right pane, page dialogs, the find bar, the suggestion list, pop-ups. The find bar sits beside the right pane, and over it only when the page has no room beside it. On macOS a page's dialog is drawn inside the page's view, so it stays under the right pane (`HOW.md`). The window's minimum size is 600 by 320 (D198; with the Sidebar open, the pages keep 300 pixels).
- **Navigation bar** (D171, D169, D180, D229). Left to right:
  - the Sidebar button (a sidebar icon);
  - Back, Forward, Reload/Stop, Home and New;
  - the address field, which holds the active viewer's kind icon at its left, and at its right the favorites star;
  - the shield, and ☰ on Linux (the menu) or a gear on the Mac (Settings), each system's bar carrying only its own icon;
  - last, the bell, which opens and closes the right pane, counts the open notices on its badge, and draws the downloads under way as one thin progress track (several at once as one, as Safari's button does).

  The bar is always shown. A page that wants the whole screen uses full screen (D16, D66). Its keyboard order is the order seen.
- **The active viewer** (D176) is the focused page of the selected lane, where the keys go. A grey outline is drawn just inside its edges, in a lane of one, two or three alike. The grey is dark on a light background and light on a dark one, chosen from the background the engine reports. The bar's kind icon shows whether it is a web page, a terminal, or the launcher. The pane marks the active page in a lane of two or three. Only the active viewer has a live caret, and an inactive terminal's block cursor is hollow. Nothing is dimmed, and there are no name strips.
- **The Sidebar** is 300 pixels wide, fixed (D181). The Sidebar button opens and closes it. When collapsed, it is fully hidden. It has three tabs: Open, the page navigator; History; and Favorites (below). The code calls a lane a row (`Row`) and the Sidebar the rows pane.

### Keys and menus
- **The keys** (D166). On the Mac they use ⌘ with Safari's letters, and on Linux Ctrl with Chrome's and Firefox's.
  - **Lanes:** new lane, reopen closed lane (the last 10 web pages the user closed, kept in memory), open address, close lane, next and previous lane (⌃Tab and ⌃⇧Tab, Ctrl+Tab and Ctrl+Shift+Tab; on Linux also Ctrl+Page Down and Ctrl+Page Up), the Sidebar, Downloads.
  - **History and favorites:** Show History (⌘Y, Ctrl+H), Show Favorites (⌥⌘B, Ctrl+B), Add to Favorites, and Add Lane to Favorites (⇧⌘D, Ctrl+Shift+D).
  - **The page:** Reload; Stop (⌘. on the Mac; Escape on Linux, from a page only); Back, Forward and Home.
  - **Find, zoom and printing:** find, next and previous match, the Mac's Use Selection for Find (⌘E), zoom in and out, Actual Size, print.
  - **A Markdown page:** Show Editor or Show Preview (⇧⌘P, Ctrl+Shift+P, GitHub's key) and Save As… (⌘S, Ctrl+S).
  - **Settings:** ⌘, and Ctrl+,. **Quit:** ⌘Q and Ctrl+Q (D245, D246).

  `ui.md`'s "The keys" is the full table.
- **Where a key goes** depends on what holds the keyboard.
  - **A web page** (or a PDF) may take any key except the reserved set, which is Chromium's (new, close and reopen closed lane, next and previous lane): those are the browser's before the page sees them, and so is Quit, so a page can't take Ctrl+Q on Linux, as in Firefox there. The other command keys go to the page first, and are the browser's only if the page leaves them. On Linux, Back, Forward and Home are also the browser's first, because WebKitGTK's own scrolling would take them otherwise (as Epiphany does).
  - **A terminal** gets every key on Linux, the reserved ones included (Ctrl+W deletes a word). Ctrl+Page Down and Ctrl+Page Up are the one way out: they change lanes from a terminal too. On the Mac, ⌘ keys are the app's and Ctrl keys the terminal's, as in Mac terminals. Next and previous lane are greyed there, so ⌃Tab reaches the terminal. Option types characters, unless Option as Meta is set.
  - **Our own views** (the bar, which holds the keyboard for the launcher; the pane; the error page; a dialog; the panels) send every command to the browser, but Escape, which is the view's own.
  - **On the Mac** the menu takes every ⌘ command key before any view, so a page can take none of them. This is a known difference from Linux.
- **Opening behind** (D126, D166). A middle click on a link, or a click with ⌘ (Mac) or Ctrl (Linux), or Return with ⌘ or Ctrl on a focused link, opens it in a new lane after its page's lanes, in click order. The new lane isn't shown and waits unloaded until selected, named by the link's text until it loads (D218). It opens what a left click would open in the page's place (D88 as changed): a local page's `file:` link included, under its rules for links (see "Local pages' links"), and a web page's `file:` link once its question is answered Open (D264; see "Web pages' `file:` links"). A `data:`, `blob:` or `javascript:` link opened this way is refused, and so is a `file:` link whose path hides a slash in its encoding (`%2F`, `%5C`). Only the user opens a link behind (D96):
  - On Linux, WebKitGTK says whether the user made the click.
  - On macOS, WebKit doesn't say, so the browser counts the presses and keys it sees in the view (D183). Only a press that could open a link behind lets one open, and at most two can be in hand. A plain press, or the page being replaced, clears them.
  - A stated limit on macOS: a page that isn't replaced keeps unspent presses until the next ordinary press or key.
- **Menus** (D180, D243). Each system gets the familiar kind. Every command with a key has an item.
  - **macOS** has the menu bar only. An item that doesn't apply now is greyed.
    - Mako: About, Settings…, Services, Hide, Quit Mako (Mako's own item in AppKit's place, so ⌘Q asks about unsaved edits, D245);
    - File: New Lane, Reopen Closed Lane, Open Address, Close Lane, Save As…, Print…;
    - Edit: AppKit's own items, Find and its items;
    - View: Show Sidebar, Show Downloads, Reload, Stop, the zoom items, Show Editor or Show Preview, Open as Table (Open as Text on a JSON grid), full screen;
    - History: Back, Forward, Home; Show History, Show Favorites; Add to Favorites, Add Lane to Favorites; Clear Browsing Data…;
    - Window: Next Lane and Previous Lane, with macOS's own items;
    - Help: Keyboard Shortcuts.

    ⌘C and ⌘V work. ⌘Q and Quit Mako ask about unsaved edits as closing the window does, then run the same teardown and save. AppKit's own quit from outside the menu bar (the Dock's Quit, logging out) reaches the browser only as the loop's end, too late to ask, so unsaved edits are lost there. The browser's own views' right-click menu has no "Search with …".
  - **Linux** has no menu bar. The ☰ menu, the button before the bell, is a view of ours drawn in greys (D243). Its top level mirrors the Mac's menu bar: the submenus File, Edit, View, History, Window and Help, then a line and Settings…, then a line and Quit (Ctrl+Q), as GNOME's apps put Preferences in their main menu and Quit at its foot.
    - A submenu opens in place, in the same box, with a "‹ File" header row that goes back; Right, Return or Space open one, and Left or Escape go back. Down, Up, Home, End, Return, Space and Escape work in it as in GTK 4's popover menus. Nothing slides (no timers).
    - An item that can never apply to the active viewer's kind is left out (a Markdown page's items on a web page, Open as Table on a Markdown page, a web page's items on a terminal or the launcher), and a submenu left with nothing is hidden. An item that applies to this kind but not now is greyed.
    - The box is as tall as the level shown; the tallest level fits under the bar at the window's minimum height, so the menu never scrolls.
    - It leaves out Cut, Copy and Paste (the page's own), About, and Use Selection for Find.
  - **Clear Browsing Data…** is a panel with three choices, all checked to start: the history, cookies and site data, and the cache. It clears what was kept while the trust settings let pages keep it (see Trust).
  - **Keyboard Shortcuts** is a panel listing Mako's keys for each viewer, and the shell's common keys, marked as the shell's. Panels are read and dismissed: neither is a lane (D188).
- **Settings** (D180, D188, D206, D242). Settings… (the gear on the Mac) opens the Settings window, a window of its own. There is at most one. A row of tabs at its top shows one panel at a time:
  - **General:** the General group, with the Home address (D169), the Downloads folder (GTK's or AppKit's folder chooser), the Default zoom and Appearance (light, dark or the system's, the default); and the Terminal group (D250, D251): Shell (a full path, empty for the account's shell), Font (from the installed monospace fonts, empty for the system's) and Font size (9 to 32 points, 13 by default), and on the Mac only Option as Meta (off by default).
  - **Trust:** the Trust group, with At launch (as it was at quit, the default, or always secure, D227; the choice still reads "Always untrusted") and one setting for each member of the trust switch, Passwords in addresses among them (see Trust); and the Block lists group, with Check for updates now and when the lists last updated (the lists' own state, not a setting).
  - **Which tab:** the window opens at General from the menus and the bar; a notice's Settings button opens it at the tab its setting is on (At launch and Passwords in addresses are Trust's). The window is as tall as the taller panel, so choosing a tab never changes its size. The tab is never saved.
  - **How a value is kept:** each value is read on its own, and a bad one falls back alone. `settings.toml` is version 4 (D230, D252, D267):
    - In a current file, a missing key is damage, reported like a bad value.
    - An older file (version 1, 2 or 3) gets the default for each key its version came before, and is written again at once as version 4, every value it held kept as written.
    - A key an older file's own version required, missing, is damage. At launch or a member of the trust switch so missing is a question instead: the setting holds its safe value (secure at launch, the member's safer form), and a notice asks with the setting's two choices until it is answered there or in Settings. Such a file is left as it is until a save, and version 4 keeps the open questions (`ask`) so each launch asks again.
    - A file of a version this browser doesn't know, such as a newer Mako's, can't be read: every setting is its default, and Mako launches secure (`HOW.md`, G43).
    - A damaged file is left until the first change, then set aside (`settings.toml.damaged-…`) before a new one is written.
    - Every save writes a temporary file and renames it.

### Pages and the navigator
- **Page navigator** (M3, D37–D45, D177–D179).
  - **Lanes.** The navigator is a list of lanes in the user's order. The lanes may be grouped in named sections. Each lane holds one, two or three pages: web pages, terminals or launchers.
  - **Selection.** At most one lane is selected and shown. Its pages are shown side by side, in equal shares to start, with a draggable divider between each pair of neighbours. One of three dividers moves only its two neighbours. A lane's dividers stay where the user put them until a restart (D39 as ruled 2026-11-24); after one, every lane starts evenly split. Left in the lane is left on screen.
  - **Focus.** The view clicked last is active (D38, D176), and the address bar shows it. A typed URL navigates it, even a terminal, whose shell then ends (D42). Back, Forward and Reload act on it.
  - **Dragging** (D178, D179, D185). Dragging in the pane uses the pointer's own events, not the system's drag and drop, so nothing from outside can be dropped on the pane (D45). The dragged item follows the pointer as a floating copy, and a placeholder moves through the lanes as the copy crosses them. The release does what is shown.
    - A lane's grip moves a whole lane.
    - **Up and down** (D179): as the copy's middle crosses a lane's edge band (a quarter of the lane's height), a page leaves its lane for a new lane in the gap, or joins the lane above or below if that lane has fewer than three pages. A full lane offers only the gaps above and below it.
    - **Sideways** (D178, D185): a page's place in a lane is the portion of the lane the pointer's x is in, one equal portion per place the lane would have with the page in it. So a pair the page is in, or a lane of one it joins, is halved, and a lane of three it is in, or a pair it joins, is cut in thirds. Within a lane the page changes place only once the pointer is 4 px past a boundary, so a still or wavering pointer doesn't flip it.
    - **The copy** is fitted to the lane it is over: as wide as its place there, centred on the pointer's x, and held inside the list, so near the pane's edge it stops at the edge while the place still follows the pointer.
    - **The scroll bar's room** is always kept (`overflow-y: scroll`; WebKitGTK ignores `scrollbar-gutter`), so a scroll bar coming or going never moves a page. With classic scroll bars an empty track shows.
    - The page moved or joined becomes active. There is no unpair button.
  - **Closing.** A pill's close button removes that page, and a lane left empty disappears. If it was the selected lane, the lane that takes its place is selected, or else the last lane. A page that closes its own window (`window.close()`, as a sign-in window does) goes the same way (D113), except that its opener's lane is selected (D193).
  - **New** (on the bar, D118) adds a lane holding a launcher first in the list, before any section, and selects it (D217). An address typed with nothing selected makes its lane there too.
  - **Lanes added without visiting** (D218). A favorite or a History item dropped on the Open tab becomes a lane where it is dropped, unloaded and not selected; it loads only when selected, as a link opened behind does.
  - **Home** (D169) turns the active viewer into home: the launcher, unless the Home address is set, which opens as if typed, with the same checks. Over an error page in the launcher's place, Home clears it back to the launcher. A page's zoom goes when Home makes it the launcher.
  - **Sections.** "+ Section" at the foot of the Open tab makes one. A section can be renamed, deleted (its lanes stay, loose) and collapsed. Lanes and pages drag in and out of sections with the same drag.
  - **Hidden pages** keep running, as WebKit runs them (D30). A page gets its view when its lane is first selected.
  - **Pills** show the page's title, and no icon (D280). A launcher's pill reads "New", with "Launcher" as its detail (D192). A `file:` page's detail is "Local file" (D90). A local file's page whose document has no title is titled by its file name, as browsers title a text or JSON file's tab, shown inertly: a name's control and bidirectional characters show as visible stand-ins (see The table viewer). An unloaded lane's pill shows what is known without a visit (the link's text, or the History or favorite title), its site or "Local file" as its second line, and its full address on hover (D218). On Linux, after a press in the Sidebar no tooltip shows until the pointer moves.
- **The launcher** (D118, D192). This is our own view in the new lane, from which the user picks what the lane becomes.
  - **Start:** a Terminal card makes the lane a terminal, with its own shell, and there can be several. The New Markdown card makes the lane a new, empty Markdown document in Edit (see The Markdown editor). The drop card, Open File…, reads "Drop a file here to open it". It is outlined while a drag the launcher would take is over the launcher, and a click opens the system's file picker, whose file opens as a dropped one does. The Table card ("Table", "CSV, TSV, Parquet or Arrow") opens the file picker, titled Open Table, listing only CSV, TSV, Parquet and Arrow files, in any letter case; the file opens in the grid (D232).
  - **Favorites:** one card for every favorite, in the list's order, with the sections as headings; a lane favorite is one card. A card opens its page, or its lane's pages, in the launcher's place, checked as a typed address is. Opened from the empty view's launcher, a lane favorite opens as a new lane. Each card's × removes it.
  - An address typed in the bar makes the lane that page. The cursor starts in the address field, so typing needs no click.
  - Files, links and addresses dropped on it open there (see Drops).
  - Nothing turns a page into a terminal.
  - The launcher is a kind of page of its own, saved as such in `navigator.toml` (version 3 and later). Older files' pages with no address are read as launchers.
- **New pages from a page** (D126, D142).
  - A left click does what the link or page asks: load in the same lane, or open a new page as a new lane right after its opener's, shown at once.
  - A page opened by script, such as a sign-in window, is one of these. It keeps its opener: it shares the opener's site-data store (and, on Linux, its web process), and it can hand back a result and close itself.
  - Only a click opens a new page, WebKit's own rule (D20). On macOS this is set as WebKit's preference (`javaScriptCanOpenWindowsAutomatically` off), because its default would let a page open one later.
  - The right-click menu is WebKit's own (on macOS its download items are ours; see Downloads). Its Open Link in New Window makes a new lane and goes to it.
- **History.** Back, Forward and Reload use the engine's own history for each view. The browser also records each visit while the trust settings say to (D168; see Trust).
- **The History and Favorites tabs** (M6). Each is a full list with a filter at its top that matches titles and addresses. History is grouped by day, newest first, and its foot has Clear History, with a confirmation in place. Favorites is in the user's order, in sections, with its own "+ Section", and can be reordered by dragging. An item is drawn as a lane of pills, and a click opens it as a new lane in Open, never replacing one. Items can be removed.
- **Favorites** (D204). A favorite is a page or a whole lane. One is added by the star (the shown page), by Add Lane to Favorites, by right-clicking a lane, or by dragging a page or lane onto the Favorites tab. Only `http`, `https` and `file` pages can be favorites.

### Addresses and requests
- **Left to the engine** (D20). Pages can't open `data:` URLs, launch other apps, open pop-ups without a click, or load plain-HTTP parts on HTTPS pages. The browser adds no code for these. The engine refuses a web page's `file:` links too; the browser asks about the user's own click on one (see "Web pages' `file:` links").
- **HTTPS** (D9). Public sites need HTTPS. Plain HTTP is allowed to the local machine and the local network.
- **The local-network guard** (D20, D60, D133). A public page's own requests (images, scripts, fetches, frames, WebSockets) to the local machine or the local network are refused by the engine's content rules, whatever the trust switch says.
  - Going to a local page is allowed: a link, a redirect or a sign-in callback opens it as its own secure-mode page.
  - Local apps may reach the local network and public servers.
  - Local addresses are judged by their form, so a public name pointing at a local address isn't caught (B4).
  - A public page framed inside a local app is judged as part of that app, so it can reach the local network (B1, G17).
- **Addresses.**
  - A typed `javascript:` URL is refused: a typed address never runs as code.
  - A URL carrying credentials (`user:pass@host`) is refused when a page reaches it. Typed, a password before the host follows the trust switch's Passwords in addresses member (D215; see Trust), and a user name with no password is refused. In a typed address, credentials are looked for only before the host ends, at the first `/`, `\`, `?` or `#`. So an `@` in a path, such as `youtube.com/@channel`, is part of the address.
  - A typed `file:` URL opens the file; a `.md` file opens in the Markdown viewer and a CSV, TSV, Parquet or Arrow file in the grid (below); a JSON file opens by Mako's guess, in the grid or as text (D279). On macOS the page may read its own folder and everything below it, so it shows its own images, stylesheets and scripts. On Linux it reads what WebKitGTK allows a file page.
  - On macOS a folder, or a package such as an app, typed or dropped, is refused with a notice in the right pane, because WebKit shows nothing for one (D196).
  - **Local pages' links** (D88 as changed 2026-12-05). A link the user clicks in a local page's main frame to a Markdown or table file opens wherever the file is: judged by its real path, opened in the viewer or the grid in the page's place, as the file it resolved to, and checked again when its lane opens. Any other file in the page's folder or below opens as WebKit opens it. Any other file outside the folder is refused on macOS, with the notice "Only Markdown and table files open from outside this page's folder"; on Linux WebKitGTK opens it (a known bug, `HOW.md`, B101). On macOS WebKit drops a link out of the page's folder before asking, so the anchoring script reports the user's own click on one (a trusted event, in the main frame, naming no other window, on a `file:` link with no host) through `makoGuard`, and Rust judges the address itself. A frame's or the page's own script's navigation to a Markdown or table file is refused (on macOS a script's click on a link of the folder can't be told from the user's, B99).
  - **Web pages' `file:` links** (D262–D264). WebKit refuses a web page's `file:` link without asking the browser, so the anchoring script reports the user's own click on one in the top-level page (`makoGuard`, both systems), and the browser asks before it opens: a notice in the right pane only, counted by the bell, "A page links to a file on this computer", naming the page's site and the file, with Open and Dismiss. Nothing in the page shows it (`HOW.md`'s B118; how to show it is G44). A plain click, a middle click, a ⌘- or Ctrl-click and ⌘- or Ctrl-Return ask; Open opens the file as typed, in the page's place (in a new selected lane when the link names another window), or behind for the clicks that open a link behind. A Shift- or Alt-click is left to WebKit, which refuses it. A link the typed checks refuse, another host's, or one holding a hidden or bidi character is refused with its notice and never asked about. The question lasts while the page shows what asked: its next load forgets it. While the switch is trusted Open is remembered for that site and that exact file, in memory only, and a click on the same file from the same site then opens with no question (one made by a key always asks); a flip to secure forgets every answer, and in secure mode nothing is kept. Only `file:` links ask: a page's links to the local network open as before (D20). The report carries the page's origin and address, and one that doesn't match the page the browser has committed is dropped. On Linux, where WebKitGTK doesn't say which frame sent it, the report must also name the page the view shows, never the address of a navigation not yet committed (`wrapper/linux.md`; its limit is `HOW.md`'s B116).
  - A typed `data:` or `mailto:` URL opens, as other browsers allow (D20).
  - An address typed without a scheme gets `http://` when its host is local, and `https://` otherwise (D78).
- **Full screen** (D66, D77). A page may stay full screen only while it is shown and active.
  - **The refusal.** Element full screen is on in the engine for every page, so every page sees it as supported, whether or not it had the focus when it loaded. A page that isn't the shown, focused page is refused when it asks, by being taken straight out, on both systems: the page sees full screen begin and end, and nothing of the browser's changes. Neither engine has a public way to refuse before the page is in (WebKitGTK 2.52.6 emits `enter-fullscreen` after it), and on macOS a brief flash is possible (unchecked). This is built on `m5/fsfix2`, not yet merged; `m5/merge` still turns the engine's setting off for every page but the shown, focused one (`HOW.md`).
  - On macOS, WebKit moves the page into a window of its own, and the main window is left as it was. The page's view follows WebKit's window as it grows.
  - On Linux, the main window goes full screen showing only the page. The panels and the popup are hidden.
  - Leaving is the engine's: Esc, or the page's own exit. On Linux `f` or `F` also leaves, even typed in a text field. The page then returns to its lane and its place.
  - Nothing of ours is shown in full screen, so a page can draw a fake address bar (B20). Commands that change what's shown do nothing in a page's full screen.
  - The engine's notice is all there is: WebKitGTK shows "Press Esc to exit full screen" on Linux, and WebKit shows none on macOS.
- **Permissions.** Pages' requests for the camera, the microphone, location and notifications are refused, with no prompt. This is done by WebKitGTK on Linux, and on macOS it is likely not done (B21, to rule). Prompts instead of refusals are the Chromium track's (C4, in `mako-browser`).
- **Trusted views** show only their bundled pages, refuse every navigation away from them, and ignore links, text and files dropped from outside (D7, D45). The exceptions are the launcher, the bar and the terminals, which take a drop natively, so their pages never see it (D118, D194, D221).
- **Messages.** Each message from a trusted view is parsed and checked against that view's own set of allowed messages before the browser acts on it. Unknown or malformed messages are dropped.
- **The user agent.** On macOS web pages are sent Safari's user agent, with the installed Safari's version, so sites treat the browser as Safari (M6). If that version can't be read, the view keeps WKWebView's own.
- **Address field.** It shows the URL the engine reports for the active content view, with the registrable domain emphasized and the rest de-emphasized. When activated, it shows the whole URL as plain, editable text. It never shows anything the page supplies, and it holds only the address (D141). Typed text is an address or a Brave search by D215's rules; a password before a host is never searched. While typing, a list under the field shows the best matches from what's saved (history as recorded, favorites, open lanes), with "Search Brave for …" last when the text is a search, and the best one completed in the field. Accepting a completion opens the saved address exactly (D216). Nothing leaves the machine while typing.
- **Drops on the bar** (D194). Anything with an address dropped anywhere on the bar opens in the active lane as if typed, with the same checks. That includes a link, a URL as text, and a file from outside. A `file:`, `data:` or `blob:` link dragged from one of our web pages is refused (D147). On macOS the bar's drop is native and asks the drag's source whether it came from a page of ours.
- **Error pages** (D141, D174, D190). Our own page in the page's place, with the address kept in the field. Nothing on it comes from a page. It shows:
  - a typed address refused, as not an address or by the request policy;
  - a page's `file:`, `data:` or `blob:` link dropped on the launcher or the bar;
  - a load the engine refused or that failed before it committed, its kind read from the engine's error: blocked by the block lists, a bad certificate, a server that can't be found or reached, and any other failure.

  Back on an error page goes where the press finds it. Reload retries a failed load. A failed load's error page goes when the page under it commits, and a refused address's stays until Back, a new address, or the page's close.

  Known limits: WebKit loads a restricted port (`:9`) as a blank page with no failure reported, and Reload retries a failed form submission as a plain load.
- **Notices** (D229, D244). Notices are the right pane's Notices tab (see The right pane).
  - Each notice is a line that expands to show its details and buttons.
  - A notice that only needs acknowledging has a ✓ on its line. One that needs an answer (Trust now, Settings) shows its buttons when expanded.
  - Sort switches between Newest first and Oldest first. Acknowledge All, greyed when there is nothing to acknowledge, clears every acknowledge-only notice.
  - Identical notices merge into one with a count.
  - A notice leaves when answered, acknowledged, or no longer true (no timers). The pane's messages are a closed set, and Rust acts only on notices still open.

  The kinds today:
  - trust at launch couldn't be read (Trust now, Settings), which stays while the switch is secure and At launch unset;
  - a page couldn't be opened, which stays until that page opens or is closed;
  - refused addresses and refused navigations with no error page to show them: text dropped on the bar that isn't an address, a folder on macOS, a page's refused navigation or link to open behind, a partly refused drop on the launcher, a Markdown page's refused link, a local page's refused link to a Markdown or table file or (macOS) to another file out of its folder, a page made from a link whose file name now leads elsewhere, and a terminal's link or a web page's `file:` link that the typed checks refuse. A refused link's notice says why, in one of eight sentences (`ui.md`, "The error page"): only Markdown and table files open from outside the page's folder; only Markdown files, table files and web pages open from a Markdown page; the file can't open in a new window; it isn't there or can't be read; it can't be read just now; its name leads to a file of another kind; its name now leads to another file; or it can't be opened from here;
  - a password typed in an address refused (Settings), which stays while Passwords in addresses is at its safer form;
  - a sign-in typed in an address sent: "Sent your sign-in to <site> as <name>";
  - a shell that ended with an error;
  - a new terminal's Shell setting that couldn't be run, so the account's shell runs instead;
  - a setting an older `settings.toml` lacked that its version required (At launch or a trust member), asked with the setting's two choices until answered;
  - a web page's `file:` link, asked about with Open and Dismiss (see "Web pages' `file:` links"); it can't be acknowledged away;
  - a table's sort or filter refused ("A table couldn't be sorted", "A table couldn't be filtered"), with why: too large for the memory available now, its memory can't be told, or the file's error (see The table viewer);
  - an error page that couldn't be built.

  A blocked pop-up and a started download have no notice; a Markdown page's Save As… that fails or is refused is said in the page's bar, with no notice. A terminal shows its own notices itself, at its bottom right: a paste or a selection refused, a drop refused, and a link's question (Open, Dismiss). The Sidebar keeps its own notice for damaged files and failed saves or history appends.

- **The right pane** (D229, D244). One view of ours floating over the page area's right edge, as wide as the Sidebar, with two tabs in the Sidebar's tab style, **Notices** and **Downloads**, and one button, the bell.
  - **What opens it, at which tab:** the bell opens it at Notices while any notice is open, else at the tab shown last; Show Downloads (⌘⌥L, Ctrl+J, the menus) opens it at Downloads; a notice at launch opens it at Notices, without the keyboard. Opened by the user, it takes the keyboard.
  - **What closes it:** the bell, Show Downloads while it shows Downloads, or Escape in it. It isn't a panel: a press elsewhere, another panel or the popup leave it open.
  - The last tab is kept in memory only: Notices at every launch.

### Trust and blocking
- **The trust switch** (D106, D154). Trust is one switch for the whole open web, with two modes: secure (level 3) or trusted (level 2). Records before 2026-12-19, the code's identifiers and some of the interface's words call the secure mode "untrusted" (`HOW.md`, Open work).
  - Our own views are level 1, and nothing can be switched into it: trusting never gives a page a channel to the browser.
  - The switch is kept over a restart, in `navigator.toml`, and set at launch by the At launch setting (D227).
  - Each web page's view takes its rules and its store from the switch once, when it is made. No trust change happens inside a living view.
- **The shield** (D130, D154, D171). It is a bar button right of the address field. It is filled while blocking is on (secure), empty when trusted, and has no colour. A click flips the switch. It never hides, is never greyed out, and has no hold, since it changes only when the user clicks it.
- **A flip ends every web page** (D154, D195).
  - Each page is ended in the engine first, then its view is dropped. On Linux its web process is ended, so no request of the page's reaches the server after the flip. On macOS WebKit has no public call for this, so a page ends when its view is freed, about 60 ms later (Q33's count is open, `HOW.md`).
  - The pages on screen load again at once, from the address the navigator holds, under the new setting. Every other lane waits unloaded until it is selected.
  - A pop-up goes with its opener.
  - Our own views and downloads under way are left as they are. On macOS a paused download can't be resumed after a flip (B50).
  - An open find bar closes, keeping its text.
- **What the switch governs** (D107, D167, D168, D182). The switch is a master switch the user can customize (the Human's principle, 2026-11-25). It owns no behaviour of its own. It switches its members, each of which has a safer form and a looser one: blocking, site data (with sign-ins, one store), the history, and passwords in addresses (D215). Secure gives each member its safer form and trusted its looser one, unless the member's own setting in Settings fixes it at one form. A change of a setting that changes what a new web page's view would take ends every web page, as a flip does; the history and passwords in addresses apply at once and reload no page. With every member following the switch, the default:
  - **Secure**, each web page has a store of its own, in memory only (D46), shared with the pages it opens (D126). Its cookies, site data and sign-ins go with the last view on that store: at the latest at the first of its lane closing, the browser quitting and a flip. Its visits are never recorded. Ads and trackers are blocked. An address typed with a password before its host is refused, with its error page and a notice offering Settings.
  - **Trusted**, every web page shares WebKit's own saved store (`web-data` in the data folder on Linux; WebKit's default store on macOS, where WebKit puts an app's). So trusted logins and site data survive a restart. A sign-in typed in a trusted box is kept until quit, for every trusted view. Visits are recorded. Nothing is blocked. An address typed with a password before its host loads without its name and password, which answer that site's first sign-in request once and are kept as a sign-in typed in a box is; the password never reaches the field, the history, the lanes or a favorite, and a notice says "Sent your sign-in to <site> as <name>" the moment it is sent.
  - **Kept apart.** Nothing of a secure-mode store ever reaches the saved one, and sign-ins typed in one mode are never used in the other (Q24).
- **The history** (D168). It is `history.toml` in the data folder. It begins with `version = 1`, and one `[[visit]]` table is appended per visit, never rewritten. A visit holds the address, the page's first non-empty title, and the time in UTC (RFC 3339, to the second).
  - **A visit is** a top-level commit of an `http`, `https` or `file` page: a typed address, a link, Back, Forward, Reload, a redirect's end, or a saved lane selected. Fragments and `pushState` aren't visits.
  - **Bounds:** titles and addresses are bounded as the lanes bound them.
  - **Reading it:** the file is checked at launch and set aside if damaged. The History tab reads it.
- **Clearing what trusted pages kept** (D180, D188). Clear Browsing Data… has three parts, each cleared on its own:
  - **The history:** its file, and the icons earlier versions kept (`web-data/icons`), if still there (D280).
  - **Cookies and site data:** every kind WebKit keeps (local storage, IndexedDB, service workers and the rest), and the trusted sign-ins Mako keeps. Not the cache, and never HSTS, on either system.
  - **The cache.**

  A known limit on Linux: WebKitGTK's own session copy of an HTTP sign-in lasts until quit, so a trusted site already signed in is still answered after the clear (`HOW.md`).
- **Ad and tracker blocking** (D102, D103, D110). Every web view made in secure mode has EasyList's and EasyPrivacy's rules, alongside the local-network guard's, and WebKit enforces them. A view made while trusted has the guard's only.
  - **The lists** are downloaded from easylist.to by the browser itself, with the system's networking, in a session of its own that shares nothing with the web views (libsoup on Linux, Foundation's URL loading on macOS).
    - A redirect to anything but HTTPS is refused, and a list's size is capped.
    - No copy is in the build. At a first launch they are downloaded at once, and pages load unblocked until the first set is ready. From then on every living secure-mode page is blocked from its next request.
  - **Converting** is our own converter (`blocklist.md`, D110), written from the lists' documented syntax and WebKit's documented rule format.
    - **Two lists:** the rules go into separate lists for blocking and for hiding, so each list's exceptions undo what they must (D163).
    - **Pages and pop-ups:** a `$document` filter blocks the page itself (D156), and every exception naming documents is placed after the page blocks. `$popup` rules are converted to WebKit's pop-up type, and `$domain=` sites to an anchored top-page condition.
    - **Redirects:** a `$redirect` filter that isn't `$important` becomes a plain block, and an `$important` one is skipped (D162).
    - **A filter with no pattern** means any web address for its types (`^https?://`, and `^wss?://` for WebSockets; D125).
    - **What is skipped:** a filter only where WebKit can't run it or the browser doesn't need it, each with its reason (the Brave principle).

    What WebKit's rules can't block is measured in `docs/measurements/measurements-m4.md` (D102).
  - **Compiling** is WebKit's, in a short-lived helper process: the browser's own program, started with `--compile-block-lists` (D137).
    - A new set is used only once WebKit has accepted it (D120). The set in force stays if any of these happen: the download fails; the helper crashes, hangs until quit, or exits without an answer; WebKit refuses the rules; or the lists give no rules, or more than WebKit's 150,000 in one list.
    - An empty set is never handed to WebKit.
    - Nothing is shown when the set in force stays. D145's notice isn't built (`HOW.md`).
  - **Staying current** (D103, D150, D153). The lists are checked at launch, on waking from sleep, at every page load, and when the Settings window's Check for updates now is pressed.
    - A list is due once the expiry its header states ("Expires: 4 days") has passed since its last good check. One with no readable expiry is due at every trigger.
    - A due list is asked for with a conditional request. "Not changed" restarts its expiry.
    - A changed list is compiled with the other list's text in force, and swapped into every living secure-mode view, the new set added before the old is removed, so blocking never lapses.
    - A failed check leaves the list due.
    - One round runs at a time: a trigger during a round does nothing. Time passing alone is not a trigger (D57).
  - **Kept across relaunch** in the `block-lists` folder (see Storage), so the next launch blocks from its first page. Rule sets the browser no longer uses are swept at launch, on both systems, each data folder in its own store (D175).
- **Lifecycle triggers** (D108, D115, D116, D173). One place in main announces launch and waking from sleep, and features register checks with it. The block lists are the first.
  - Registering runs nothing: a check runs at the next trigger.
  - Waking comes from the system. On Linux it is logind's `PrepareForSleep` on the system bus, through `gio`, accepted only from logind's own bus name. On macOS it is the workspace's wake notification.
  - With no system bus on Linux, or once it is lost, no wake comes. The browser runs on with wake checks off, and launch and page-load checks still run (D173).
  - No timer.

### Pointer anchoring
- **What's under the pointer stays still** (D127, D132, D140, D158). One script of ours keeps two anchors. It doesn't ask whether the engine anchors on its own.
  - **Pointer anchoring.** While the pointer rests on something clickable, what's under it stays still: content added or resized above it scrolls the page by the same amount.
    - **Not a floating box over something clickable.** A candidate inside a fixed or absolutely placed box is skipped when a clickable element lies beneath it, outside the box and not around it; that element is held instead. So a hover preview floating over a list doesn't anchor the list (the Human's option A, 2026-11-26).
    - **An anchor that vanishes**, is hidden or has no size moves nothing, and the anchor is chosen again.
    - **Clickable** means links, buttons and fields, editable regions, `label` and `summary`, media with controls, interactive ARIA roles, a `tabindex` of 0 or more, and an `onclick` attribute.
    - **Not clickable:** containers (landmark roles, `tabindex="-1"`), images, embedded frames, and an element only because of its pointer cursor.
    - **Web components:** something inside a clickable element counts as it, and the buttons inside an open shadow root count.
  - **Our own scroll anchoring.** Otherwise (the pointer on plain text or off the page), the element being read stays still. It is chosen as the CSS scroll-anchoring spec chooses its anchor: none at the page's top, else the field being typed in, else the deepest element at the top of the view that isn't excluded. WebKit doesn't support `overflow-anchor`, so a page can't opt out (Q31, accepted).
  - **Panels.** In a scrolling panel the thing stays still whichever scrolled.
  - **What moves nothing:** content below the anchor. The user's own scrolling, typing and pointer movement simply happen.
- **The click guard** (D135, D140). A click lands only on what was under the pointer when it last stopped.
  - If the page removed, replaced or wrapped that thing under a still pointer, the click is ignored.
  - Any movement of the pointer, or the user's own scrolling, learns what's under it again.
  - A page that has just loaded takes its first pointer report for the stop.
  - A lane shown again takes back what was under a still pointer only at the exact place it left from, on the same element.
  - On Linux the browser also holds a press back before the engine sees it, while the script's copy in that document says the press would land on something new (the widget guard, `makoGuard`, D184). So a page that rewrites itself with `document.open()` can't see the still click first. This isn't built on macOS (`HOW.md`).
- **How.** A script of ours, `assets/content/anchoring.js`, runs from the start of every document in every content view, never in a trusted view: the click guard in every frame, and the anchoring in the top-level frame.
  - It runs in the engine's isolated world (a named WebKitGTK script world; a named `WKContentWorld` on macOS), so the page can't see or reach it.
  - It reads the page's layout, scrolls it, and stops pointer events. Its one message to the browser is the widget guard's, through a handler that exists only in its own world (D184).
  - It acts only on the engine's own events, never on one the page made.
  - A hostile page can still defeat it in one known way (B48).

### Everyday features
- **Find, zoom and printing** (D139). These are WebKit's own: the engine finds, highlights, zooms and prints, and the system shows its print dialog.
  - **Find.** A find bar of ours hangs from the bar over the top right of the page, on both systems. macOS's own find bar isn't public (D160). It has a field, a count, Previous, Next and Close.
    - On Linux the count says how many matches there are ("3 matches", "More than 1000 matches", "No matches"), not which one is current. WebKitGTK gives a count only (D189). On macOS WebKit gives no count, so the bar says "No matches" or nothing.
    - The bar keeps the keyboard until a click elsewhere or the address key.
  - **Zoom** steps through Chrome's and Safari's levels, from half to three times. Each page keeps its own level, saved in `navigator.toml` when it isn't the default. A new page starts at the Default zoom setting.
  - **Printing** opens the system's print dialog for the active page.
- **Downloads** (D94, D101, D104, D172).
  - **Where.** A download goes to the Downloads folder setting, or else the system's Downloads folder; with none set, or one that doesn't exist, to `~/Downloads`, made if need be (D112). A set folder missing when a download starts sends it to the system's folder.
  - **Its name** comes from the site's suggested name, numbered on a clash ("name (1).txt"). A name that isn't a plain file name (`.`, `..`, empty) is saved as `download` (D123). One too long for the file system keeps its extension, the rest shortened at a whole character and marked with "…" (D136).
  - **The list** is the right pane's Downloads tab (see The right pane): this run's downloads, newest first. Each shows its name, a progress bar, how much has arrived of how much, and whether it is running, paused, finished, failed or cancelled, as the engine reports it.
    - **Buttons:** Pause, Resume and Cancel are always there, greyed when they don't apply. A download can be cancelled on both systems, and paused and resumed on macOS (WebKitGTK has no resume).
    - **A download starting opens nothing:** the bell's progress track shows it (D244).
    - **Kept** in memory only: quitting clears it (D50).
  - **Interrupted** (D128). A download that ends with fewer bytes than the site promised is never shown finished. On macOS it shows paused, with Resume, from WebKit's resume data. On Linux it shows failed. A cancelled download's partial file is left as WebKit leaves it (D113).
  - **The link menu on macOS** (D142, D160). WebKit's own Download Linked File, Download Image and Download Media do nothing on macOS without a private call, so they are ours, under WebKit's titles and in WebKit's places.
    - Choosing one has WebKit ask for its partner "Open … in New Window", and the browser downloads that request instead, with no new lane. The request policy (D20) judges it like a clicked link.
    - A download item without its partner is removed.
    - Public calls only.
    - On Linux the menu's download items are WebKit's own, judged by the request policy too.
- **Dialogs** (D114, D152, D159, D164). Alert, confirm, prompt, the leave-page question and the HTTP sign-in box show whether or not the page had a click. Mako's own question about unsaved edits uses the same box (see The Markdown editor).
  - **Drawn by us** inside the page's own view, on both systems: a box of the system's standard controls over the page, the page dimmed under it, headed by the host of the frame that asked ("This page" when it has none; on Linux, the page's host for a frame's dialog). It is drawn with GTK's on Linux and AppKit's on macOS. In M6 it becomes one page of ours on both systems (D186).
  - **Only its page is held.** A hidden lane's dialog stays with its page, unseen until the lane is shown, and dims only its own page. The rest of the browser stays usable. The box keeps keys, presses and drops from the page.
  - **Its text** is capped at 2,000 characters. Long unbroken stretches are broken for showing, after the last space or `/` in each 100 characters, or else at 100. The heading wraps within the box, so a long one (a file's name in the unsaved-edits question) is shown whole; on the Mac a window smaller than the box still clips it (`HOW.md`).
  - **When it ends.** A page's dialog ends when the user starts a navigation in its view (Reload, Back, Forward, a typed address; not Stop), when a new page commits, or when its web process ends, but not when a load fails. A sign-in box ends with its load. An ended dialog is answered as cancelled, once.
  - **Kept sign-ins** (D152, D182). A name and password typed in a sign-in box are kept in memory, never written, and answer the next request for the same protection space with no box: trusted ones until quit, in any trusted view; secure-mode ones only on their page's store, until it goes. Within one view WebKit itself also sends a kept sign-in to the signed-in page's folder and below, whatever the realm (F5, WebKit's own). Saving passwords is M6.
- **Clipboard** (D95, D122). Copy and paste work between pages, the terminal and the operating system. A page writes to the clipboard only during the user's own action (a click or a key press, the engine's user activation), and reads it only when the user pastes. On macOS the Edit menu's keys work everywhere.
- **Uploads** (D100). A page's file input opens the operating system's file picker, the engine's own, and only the chosen files reach the page.
- **Dragging out** (D99). Text, links and images dragged out of a page reach other programs as the engine offers them.
- **Drops.**
  - **On a loaded page** (D97, D144). A drop works only on an element of the page that takes it. Anywhere else nothing happens and the page stays: the navigation WebKit would make to exactly the dropped address is refused, once. On Linux WebKitGTK never gives a page a dropped file, so a page gets dropped files on macOS only (D143). A drop on a dialog is refused.
  - **On the launcher** (D118, D143, D147). A file, a link or an address dropped on it opens there, and a folder as WebKit shows it on Linux (refused on macOS, D196). With several, the first opens in the launcher's lane and each other in a new lane after it. A `file:`, `data:` or `blob:` link dragged from one of our web pages is refused, on both systems.
  - **On the bar:** see Addresses.
  - **Any page of a lane** takes drops, active or not (D148). The pane takes none from outside (D45, D185).
  - **On a terminal:** see The terminal.

### Storage
- **Site data.** In secure mode each page has its own site-data store, in memory only (D46), except a page opened by another page, which shares its opener's (D126). Nothing such a page stores reaches the disk. Trusted pages share WebKit's own saved store (D167). Our own views use a separate store that is never written to disk. The browser saves and fills no passwords until M6 (D51). The `site-data` folder left by M2 builds is deleted at launch (D65).
- **Own files.** They live in the folder `MAKO_DATA_DIR` names, or else in `org.makobrowser.mako` in Application Support on macOS (the bundle identifier, since a plain `Mako` could be another product's) and in `~/.local/share/mako-browser` on Linux. They are not encrypted.

  A default folder from before the name, `untitled-browser`, is moved to the new one once at launch, if the new one isn't there yet, and safely against two instances. If the move fails, the old folder is used and the pane says so. The local-network rules compiled under the old identifier are then removed.

  The files:
  - `navigator.toml`, the lanes and pages in the user's order: version 7: loose lanes and sections in the user's order, each section with its name, whether it is collapsed and its lanes of up to three; the Sidebar's tab; the window's frame; each page's zoom; the launcher a kind of its own (D44, D177, D192); the trust switch as it was at quit (`trusted`, D227); and a page made from a link to the Markdown or table file at its address marked with the kind of link (`link`, `markdown` or `page`), and on macOS a page opened behind from a local page's link to another kind of file marked `file`, so each is checked again as it opens after a restart (D231, D88); and each Markdown page's mode (`mode`: `edit`, `split-edit` or `split-preview`; none is Preview), so a split comes back as a split, each half in its mode (D237). A new document's page is never written, so it isn't restored. A mark this build doesn't know is still checked as its page opens: read as `markdown` on a Markdown or table file's address and as `file` on any other; a build before `file` was added reads `file` as `markdown`, and so opens such an HTML lane unchecked. A `mode` that isn't one of the three is no mode, a mode on a page that isn't a Markdown page is dropped, and a split half whose other half isn't beside it is itself. Versions 1–6 are converted as they are read (version 5 with no marks, version 6 with no modes), and written as version 7 at the next save. Some files are kept beside it as `navigator.toml.damaged-…`, and the browser starts empty (D31): one it can't read, one whose ids are out of range (D79), or one of a version it doesn't know.
  - `settings.toml`, the settings (D180), version 4 (D252), with the settings still to ask about (`ask`) while any are; versions 1 to 3 are read as "Settings" says (D230, D267).
  - `history.toml`, the visits recorded (D168).
  - `favorites.toml`, the favorites: version 3, pages and lanes, loose or in sections, in the shape of `navigator.toml`'s. Versions 1 and 2 are read.
  - `queries.toml`, the saved queries (D277): version 1, one `[[query]]` table per query, its `name` and its `text` (the name is the text, kept for a later renaming), oldest first. It is read and written as `favorites.toml` is: a damaged file is set aside as `queries.toml.damaged-…` and the list starts empty.
  - on Linux `web-data`, WebKit's saved store for trusted pages: cookies, site data and cache, in WebKit's own formats. On both systems a `web-data/icons` folder left by an earlier version (its page icons) is deleted at launch and by Clear history, without following a link (D280). On macOS the trusted store's data is where WebKit keeps an app's (under `~/Library`; unchecked which folders).
  - on Linux `content-rules`, the compiled local-network rules (on macOS WebKit keeps them, in a store per data folder);
  - `block-lists`: `installed.toml`, naming the set of block rules in force, its lists and their rule counts; `lists-<set>`, the lists' texts that set was built from, with `checks.toml`, each list's validators, last good check and stated expiry; and on Linux the compiled sets. A new set gets a new number, so a crash while compiling can't damage the set in force.

- **When the navigator is saved:**
  - right after a user action that changes it;
  - when a navigation the user started commits;
  - at quit, once every question about unsaved edits is answered: closing the window, Quit Mako and ⌘Q on the Mac, Quit and Ctrl+Q on Linux;
  - on a termination signal (SIGTERM, SIGINT or SIGHUP). On Linux this is from the first line of `main`. On macOS it is from the moment its signal sources are registered, an instant later; a signal in that instant is ignored (D58).

  A page's own title or address change is held in memory until the next save.

### The terminal
- **Terminal** (D250, D251). The Shell setting's program, or else the account's shell, runs as a login shell in a pseudo-terminal (portable-pty), drawn with xterm.js in the Font setting's family and size. A Shell that can't be run when a terminal starts falls back to the account's shell, with a notice. A change of Shell applies to new terminals; a change of font, to every terminal at once.
  - **Pastes** (D36, D222). A paste never runs anything the shell hasn't chosen to run.
    - Where the shell has turned bracketed paste on, the paste is sent bracketed, so a multi-line paste waits at the prompt. Where it hasn't, the paste is sent as it is, and its lines run.
    - Hidden, look-alike and control characters (other than tab and line breaks) are removed, and look-alike spaces become normal spaces. The paste isn't refused.
    - A paste over 1 MiB is refused, with a notice in the terminal.
    - On Linux a middle-click pastes the primary selection, read by main (the page can't read it), through the same check. Only the latest click's selection is pasted; one that isn't text is refused with the terminal's notice. The Mac has no primary selection.
  - **Drops** (D221, D265, D266). A drop from outside is taken natively, never shown to the page, and pasted as a paste is, through the same check. A local file becomes its path and a link one word, each quoted for the shell the terminal started (bash, zsh, ksh and mksh; fish; POSIX `sh` and its kin), followed by a space; text is itself. A name or a link that can't be typed exactly for that shell is refused, and so is a file or a link for a shell Mako doesn't quote for (tcsh, say), whose text drops still go through; a refusal says why in the terminal, and the drag is told nothing was dropped. A drop of only white space types nothing. Where the drag started doesn't matter here, unlike on the bar and the launcher (D147): a path at the prompt runs nothing until the user presses Return.
  - **Links** (D249, D260, D261). Links a program marks (OSC 8) and `http`, `https` and `file` addresses found in the text are links; nothing else a program marks is. ⌘-click (Mac) or Ctrl-click (Linux) opens one in a new selected lane, as New and then the address typed would, with every check a typed address takes; a plain click selects text. Hovering a link shows the address it would open (the whole host, a password masked, hidden and bidi characters as codes), so an OSC 8 link's text can't hide where it leads; one that won't open shows "Won't open:" and why. A link to a `file:` address, or to this machine or the local network, asks first in the terminal (Open, Dismiss), one question per terminal, nothing remembered. A `file://` link to `localhost` or this machine's name opens as the plain local address; one to another host is refused. A link the typed checks refuse makes no lane, and its refusal is a notice.
  - **Closing.** Closing a terminal behaves like closing a desktop terminal window: everything attached to it is hung up, and deliberately detached programs keep running (D53). A shell that ends by itself closes its page, and a shell that ended with an error gets a notice. An ended shell isn't replaced automatically.
  - **The keyboard.** A terminal takes the keyboard once ready only if its view still has it, and never from an open panel, popup or find bar.

### The Markdown viewer
- **What it is** (D47, D225). A `.md` file opens as a page drawn from its Markdown, in a view of its own. The Markdown is turned into HTML in Rust by comrak, in GitHub's and comrak's forms: pipe tables, footnotes, strikethrough, sub- and superscript, task lists, definition lists, `::: name` blocks, heading ids, autolinks, callouts, maths as MathML, wiki links and front matter. What comrak doesn't parse shows as written. Mermaid shows as code.
  - **The guard.** A broken or Pandoc-style `:::` fence never wraps the rest of the document; its lines show as plain text.
  - **Raw HTML** is cleaned in Rust to GitHub's kind of list of harmless tags and attributes (`<details>`, `<kbd>`, `<sub>`, tables, images, links and the like; the list is `markdown.md`'s "Raw HTML"), and everything else is removed: no script, style, frame, form or event attribute reaches the page. A kept tag must close in the element it opens in, so an unclosed `<details>` can't swallow the file. A kept image or link is judged as a Markdown one is.
  - **Links and images** keep only web, mail and relative addresses.
- **Its reach** (D231, D88). The page is served on our own scheme, `mako-md://local/<path>`, never as a `file:` page. The handler resolves each request, symbolic links included, and serves only the page itself (once for each load or reload) and images of the file's folder and below; files are opened, then checked by the opened file's real path. Web images load as a web page's do, under the content rules. JavaScript is off in the view, every answer carries a strict policy naming no script source, and the view has no message channel.
  - **Caps:** the file at 4 MiB (a larger one shows "This file is too large to show"), an image at 32 MiB, and a page's images together at 64 MiB.
  - **A click on a link:** a `.md` file anywhere opens in the page's place, as the file it resolved to, and its reach is then its own folder (D231 as changed); a CSV, TSV, Parquet or Arrow file anywhere opens in the grid in its place (D232); a web address opens as a new lane at the top (D217); anything else is refused, with a notice. A link opened behind makes a lane that waits unloaded, named by the link's text (D218).
  - **From a local web page:** a user's click in its main frame may open a `.md` wherever it is (see Local pages' links); a frame or the page's own script can't (with the limits in `HOW.md`).
  - **A lane made from a link** is checked again when it opens: its file name must still lead to the file the rule for links let through, or the page is refused. The mark is kept over a restart in `navigator.toml` and follows a reopened page; a page the user names (typed, dropped or picked) has none.
- **The reader** (D231). Each Markdown view reads its files on one thread of its own, never on the browser's thread, so a stalled disk stalls only the page reading from it. A thread stuck in a read that never returns stays until the read does, even after its view closes.
- **The five ways a file comes:** a drop on the launcher; the drop card's file picker; a typed `file:` address; a link from a local page or another Markdown page; and a link opened behind.
- **The bar.** For a Markdown page the bar shows its `file:` address. Reload renders the preview again from the text being edited, if the file is being edited anywhere, else reads the file again; with unsaved edits it asks first (see The Markdown editor). Back and Forward have nothing to go to (a linked file replaces the page's view), and find, zoom and printing are greyed. The star can keep it as a favorite.
- **The look.** The Sidebar's greys, light or dark with the system; the system's font, code in its monospace, in a centred column 60 characters wide; links underlined in grey. Callouts are told apart by a glyph, not a colour, and task boxes are drawn by our sheet. The page loads no font, sheet or image of ours from outside.

### The Markdown editor
- **What it is** (D226, D233). Every Markdown page can be edited. Its text is shown in a plain text area in a trusted page of ours (`assets/editor/editor.html`): monospace, Tab inserts a tab, the engine's own undo, text can be dragged within it. Its top is the Markdown bar (D235): an Edit · Preview toggle, Split and Save As…, in greys.
- **Its modes** (D226, D237, D238). A page's mode says what its place shows; main holds it by page id, and `navigator.toml` keeps it.
  - **Preview**, every Markdown page's first mode: the bar over the rendered page (the Markdown view, above). The preview renders when the user switches to it, not as the text changes.
  - **Edit:** the bar and the text area, filling the page's place.
  - **Split:** two pages side by side in the lane, the editor on the left and the preview on the right, with no bar of its own, redrawn live as the text changes (D234). In the editor's bar Edit and Preview are greyed, Split unsplits (closing the preview and leaving the editor in Edit), and Save As… acts. Split is greyed when the lane already holds three pages. Closing either half, or dragging it away, leaves the other in its own mode.
  - Show Editor or Show Preview (⇧⌘P, Ctrl+Shift+P, and the View menu) toggles Edit and Preview (D239).
- **The text is Rust's** (D236). A file's text, by its address, is one buffer shared by every page showing it, a split's two halves included; a page made from a link has its own, read through its own check. The pages never talk to each other: each sends its edits to Rust, and Rust sends the others the text. An edit is refused, and the page sent Rust's text, if it would run past the end, split a two-unit character, take the text over 4 MiB (the viewer's cap), or leave the page's copy a different length from Rust's; an edit made on a text Rust has since replaced is dropped. The text is read once, on the page's reader, the first time a page of that file goes to Edit, and dropped when no page shows the file. Nothing of it is ever written but by Save As….
- **The preview's redraw** (D234). In a split, on every change, with at most one render running; changes made during it make exactly one more render, of the text as it is then. No timer, no debounce (D57). The engine's reload keeps the preview's scroll. The preview runs no scripts.
- **Line endings** (D241). The text is edited with line feeds alone; a file that had carriage-return line feeds is saved with them put back. A bad byte stays U+FFFD and a lone carriage return a line feed.
- **Save As…** (D281). The bar's Save As…, ⌘S or Ctrl+S, and File's Save As… open the system's save panel (GTK's on Linux, asking before it replaces a file; AppKit's on macOS, as a sheet), in the downloads folder (the Settings choice, else the system's) with the file's own name. One panel at a time. Mako writes the text being edited (or the file as it is, read again on the page's reader, if it isn't being edited) to a hidden file beside the choice and renames it over it, on the page's reader thread; the new file takes the permission bits of the file it replaces, or else of the original. It refuses the file the page opened, by the same canonical path or the same file on the same device, and the page's bar says "Save As can't replace the file you opened; choose another name or folder."; a failed write is said in the bar too ("The file couldn't be saved: …"); the panel's Cancel writes nothing. Mako never writes the file it opened. Saves are not downloads: they aren't in the Downloads tab. There is no ⌘⇧S: Ctrl+Shift+S is a terminal's way out on Linux (D202).
- **Unsaved edits** (D226, D240, D245–D248, D281). A text has unsaved edits while an edit has been applied since it was read or since the last save of it that succeeded; undoing every edit is more edits. Before such edits would be lost, Mako asks in the page's dialog box, as TextEdit asks: "Do you want to save the changes made to “name”?", the name wrapping so a long one is shown whole, then **Save As…** (the default, Return), **Discard** or **Cancel** (Escape). The page's lane is selected and the page focused first.
  - **What asks:** closing the last page showing the file (closing one half of a split asks nothing); Reload of any page of the file; leaving the page in its own place (an address typed, dropped or chosen from the suggestions, Home, a link in its preview to another Markdown file); and closing the window or quitting, one question per file with unsaved edits in turn. Back and Forward never leave a Markdown page.
  - **Save As…** opens the save panel, and once the file is written takes the step again; the panel's Cancel, a refusal or a failed write leaves the step untaken (a quit stops). **Discard** drops the text (every page of the file reads it again) and takes the step. **Cancel** does nothing and stops a quit; leaving from the address field opens the field again holding what was typed, with the caret or selection where it was at Return (a chosen suggestion's text with the caret at its end).
  - While its question is up or its save is being written, the page is held: a second close, Reload, navigation or bar button on it does nothing.
  - **What loses edits without asking:** a termination signal, and on the Mac AppKit's quit from outside the menu bar (the Dock's Quit, logging out). Unsaved edits are never kept over a restart.
- **A new document** (the launcher's New Markdown card). A Markdown page with no file, titled "Untitled", opened in Edit in the launcher's place; its text starts empty, and Save As… offers the name `Untitled.md`. Its address (`mako-new:N`) is made by that card alone, refused to every navigation, and never saved, recorded or starred, and the bar shows none: it lasts the run. Discard on a new document empties its text with nothing read, and the step goes on (Reload's Discard leaves it open in Edit, emptied).

### The table viewer
- **What it is** (D228, D232, D278). A CSV, TSV, Parquet or Arrow IPC file opens as a grid laid out as a spreadsheet's, in a view of its own, one of our trusted pages (`assets/table/table.html`). JSON opens by a guess (D279; below). A CSV's separator is a comma, or a semicolon when its header line holds no comma outside quotes and at least one semicolon; a `.tsv` file's is a tab.
  - **The grid:** column letters over the columns' names, row numbers down the left, numbers aligned right, and a selected cell, moved by a click, the arrow keys, Page Up and Down, Home and End, and with ⌘ (Ctrl on Linux) the arrows, Home and End to the table's edges. The rows scroll virtually: only the rows in view are drawn and asked for. The pane is an ARIA grid of rows, row headers, column headers and grid cells.
  - **The bar** (D255): the selected cell's name in a box of its own (`B2`), and the filter field filling the rest; the cell's value isn't shown there. "Sorting…" or "Filtering…" shows in it from an ask until its answer. Under it, the message line shows only when there is something to say, three lines at most and then scrolled: a filter's error, a question with its choices as buttons, each choice applied with its Change button, the cells that didn't read as their column's kind, and the Undo of a removed saved query. A text of the user's in it is isolated for direction.
  - **The status line:** the rows ("N of M rows" while a filter is set), the columns and the format (`CSV`, `TSV`, `CSV (semicolon)`, `Parquet`, `JSON` or `Arrow`); "counting…" until a CSV, TSV or JSON file is counted.
  - **The look** (D275, D276): the Sidebar's greys, light or dark with the system, with no colour. The selected cell's row and column are banded in the Sidebar's grey, with the Sidebar's lines.
  - **The grown cell** (D276). A selected cell that can't show its whole value (cut for the grid, or wider than the cell) grows from its place to show it: wider, up to the smaller of a measure of 70 characters and 60% of the data area (never narrower than its own cell), then taller, wrapped. A value that fits keeps its top on its row and grows downward, moved up or sideways only as far as it must to stay in the data area; one that still doesn't fit fills the area's height, centred in it, and scrolls. It grows in 160 ms (at once with reduced motion) and shrinks back when the selection moves. A click or drag in it selects its text; Enter, F2 or a double-click gives it the keyboard (the arrows scroll it), and Escape, Enter or F2 give the keyboard back. A screen reader is told the cell's name and value, a long value's start and its length.
- **Sort** (D258). Every header sorts: a click, or Enter or Space on it (each header is a Tab stop), cycles its column ascending, descending and unsorted. Every sorted column applies at once, in the order its header was first clicked. A sorted header shows ▲ or ▼, and its place among the keys when more than one is sorted; the first sorted header alone has `aria-sort`, and each header's name says its sort and place. The sort is stable, empty cells last in either direction, each column by its type's order (a CSV, TSV or JSON column by the type the grid shows it as); NaN and -0 are made canonical first (D273). The row numbers stay 1 to N, and the selection follows its row's data. One ask runs at a time: a click while one is unanswered waits its turn.
- **Filter** (D254, D269–D274). The filter field takes a condition in SQL's WHERE syntax, kept small, applied with Enter (`table.md`, "The filter's text"): comparisons of a column with a value (`=`, `!=`, `<>`, `<`, `<=`, `>`, `>=`), `LIKE` and `NOT LIKE` with `%`, `_` and `ESCAPE`, `IS NULL` and `IS NOT NULL`, `AND`, `OR`, `NOT` and parentheses, with an optional leading `WHERE`.
  - **Names** (D271): a bare name matches its column in any case, a name in double quotes only as written; a bare name two columns answer to is an error asking for quotes.
  - **LIKE** (D269, D270) matches case exactly; `ILIKE` is refused with a message; `LIKE` on a column that isn't text is an error naming its kind.
  - **A value of another kind than its column** (D272) is asked about in the message line, once a column, and nothing runs until it is answered: a bare number or `true`/`false` against a text column (Compare as numbers, or as true or false; Compare as text), or a quoted number against a number column (Use the number). The answer applies to every later filter on that column for the page's life, kept in the reader and never saved, and is said each time with Change. An answer that rewrites the value puts the text that ran in the field.
  - **Cells that don't read** as their column's kind are empty to a comparison and sorted last, and the message line counts them: left out, or in rows kept anyway.
  - **Anything else** is an error in words in the message line, and nothing changes: what doesn't parse, a column that isn't there (with a hint to double-quote a column named like a SQL word), a comparison with `NULL`, two columns compared, and any other form (functions, `IN`, `BETWEEN`, arithmetic). Text over 16 KiB, the limit of every message from Mako's pages (`ui::MAX_MESSAGE_BYTES`), is refused before it is parsed: "the filter is too long: at most 16 KiB" (D274). Only a saved query from a hand-edited `queries.toml` shows those words; a typed filter near the limit makes a message over 16 KiB, which the grid drops unanswered (B133).
  - **Sort and filter compose:** the rows a filter keeps are sorted by the headers' keys; a new filter keeps the sort, and a sort keeps the filter. Escape clears the filter (the sort stays); Escape while a filter runs cancels it, and nothing changes. A newer filter replaces one waiting.
  - **Nothing is kept over a restart** (D257): a table opens unsorted and unfiltered, with an empty field.
- **The whole table** (D256). A sort or a filter reads the table whole into Rust, on the grid's reader thread, once its estimate fits the memory available. The estimate is an upper bound from what the file says about itself (CSV, TSV and JSON: its rows and columns counted and its bytes checked, in passes over the whole file; Parquet: its footer, and where that doesn't say, its pages' headers and dictionary pages; Arrow IPC: its batches' decoded sizes); a Parquet file it can't bound is refused ("can't tell how much memory"), and so is a table of more than 4,294,967,295 rows. The read asks for 4.5 times its estimate, and each sort and filter then asks for 2.0 times its own. Every reservation is held in one pool for the whole process while it runs, and the check is against the memory available less what is reserved, so two tables can't count the same memory. A refusal is a notice ("A table couldn't be sorted", "A table couldn't be filtered"), and the grid stays as it was. The table is held, as read, while a column is sorted or a filter is set, and dropped when the last is cleared. A sort is a list of row numbers and a filter the row numbers it keeps (4 bytes a row); neither copies a value. Known limit: Parquet's own decoders are unbounded, so a crafted compressed file can take more memory than its estimate (`HOW.md`).
- **Saved queries** (D259, D277). Every filter that runs is saved, as the text that ran: one list for every table, in order of use, each text once, kept in `queries.toml` (see Storage). Typing in the filter field, or Down or Up, opens a list under it of the saved queries holding the field's text, in any case: those whose columns this table has first, the rest in a quieter grey with why not; the most recent first in each. Enter or a click runs one (one that doesn't fit runs too, and fails in words). A saved query over 16 KiB is greyed with "the filter is too long: at most 16 KiB" and isn't parsed. Its × or Shift+Delete removes it at once, and the message line offers Undo. Every table's page is sent the list again after each change.
- **The readers** (D228). Apache Arrow's readers, in Rust, on a thread of the grid's own (`grid::Reader`), so opening, counting, reading, sorting and filtering never hold the browser's thread. The file stays in Rust: the page is sent the columns, the row count, the rows it asks for, the selected cell's value, what a sort or filter did, and the saved queries.
  - **The budget:** one read holds at most 64 MiB of decoded rows, judged from what the file says about itself before decoding; a read returns fewer rows rather than take more, and a single row too large for it is an error in its place while the rows around it still read.
  - **Windows:** at most 10,000 rows come back from one read, read in blocks of 1,024 rows around what was asked.
  - **The index:** for CSV, TSV and JSON, where every 1,024th row begins, built only as far as rows have been asked for (16 bytes per block); Parquet's and Arrow's own footers for the others.
  - **Bad bytes:** bytes that aren't UTF-8 become U+FFFD in their own field only; the rest of the rows read.
  - **Long values** are cut at 10,000 characters for showing, ending in `…`, with a grey mark in the cell; the grown cell shows the value up to the cut, and a screen reader is told it is more than 10,000 characters.
  - **Shown inertly:** every text of the file (a cell, a column's name, the file's name, a reader's error) is set as text, never markup, each cell isolated for direction; control characters show as their Control Pictures symbols (␇) and bidirectional controls as their code points (⟨U+202E⟩), so nothing in a file acts on the page.
  - **A file that can't be read** shows the grid's error page, with the file's name and the reader's own error.
- **The page's messages** are a closed set, checked as every trusted page's are: `ready`, `rows` (a range of rows and columns), `cell`, `sort`, `filter` (with the choices made in the message line), `cancel` (a running filter), `forget` (remove a saved query), `restore` (its Undo), `open-as-text` and `open-key` (the not-a-table page's ways). `forget`, `restore`, `open-as-text` and `open-key` are main's; the rest go to the reader. The file is fixed from the page's own address when its view is built, so the page can ask only about the one file its reader holds.
- **The ways in** (D232, D278): a typed `file:` address, a drop on the launcher or the address field, the drop card's picker, the Table card's picker, and a link from a local page or a Markdown page (see Local pages' links). A table page's title is its file name, shown inertly.
- **JSON** (D279). A JSON page opens by a guess made on the grid's reader thread, never the browser's: a file whose first characters, within its first 64 KB and after a byte order mark and spaces, are `[` then `{` opens in the grid, one row an item; so does a file that is one object with exactly one top-level key holding a list of objects, and nothing after it (`{"data": [...]}`), found by streaming the object through once (`table::holds_one_list`), and the message line then says "Showing “data”, the list inside this file". Anything else, newline-delimited JSON among it, opens as text, as WebKit shows it. Columns are in the order their keys first appear, for an array and newline-delimited JSON alike.
  - **Switching:** the View menu's item (Linux: the ☰ menu's View submenu) is Open as Table on JSON shown as text and Open as Text on a JSON grid. The right-click menu has Open as Table on the text, and Open as Text on the grid on Linux only. The Table card's picker shows `.json` files; the card's words don't name JSON.
  - **What isn't a table**, when Open as Table is chosen for it or a file that began `[{` turns out invalid (an empty array, an array of non-objects, a plain object, invalid JSON, two keys holding lists) gets the grid's page "This file can’t be shown as a table", saying what it is, with its ways forward as buttons: Open as text, or a key's list as a table.
  - **Nothing of the choice is saved:** it lasts until the page leaves its address or the browser quits, and a reopened JSON page is guessed again.
- **A lane made from a link** to a table file is checked again when it opens, also after a restart, with the same `navigator.toml` marks as a Markdown page's (D231). What the check catches: a name that now leads to another file (a symbolic link, at any part of the path). What it doesn't: a copy or a hard link put under the same name, which is read. A judged table whose address can't be placed doesn't open.

## Source and build

- **Four parts** (D62).
  - **The files:** `src/main.md`; `src/ui.md`; `src/viewer.md`, with the block-list converter in `src/blocklist.md`, the Markdown viewer's turning and reach in `src/markdown.md`, the Markdown editor's text in `src/editor.md`, and the table viewer's reading in `src/table.md` and its grid's messages, text and reader in `src/grid.md`; and the wrapper as `src/wrapper/mod.md`, `linux.md`, `macos.md` and `unix.md`. `src/lib.md` is the library's root and `src/testlog.md` the test log.
  - **Unit tests:** the UI, the viewer, the converter, the Markdown module, the editor and the table viewer's in `ui.tests.md`, `viewer.tests.md`, `blocklist.tests.md`, `markdown.tests.md`, `editor.tests.md`, `table.tests.md` and `grid.tests.md`. Tests of time (the Markdown module's `:::` guard and raw-HTML cleaning on a hostile megabyte; the table reader's timing on a million rows), measurements, and tests needing files from outside are `#[ignore]`, run by hand. Main's are in `main.tests.md`: its lifecycle triggers, when a list is due, the sweep of unused lists, and moving the data folder from before the name (D116). The wrapper's pure parts are in `wrapper/mod.tests.md` and `linux.tests.md`.
  - **The integration suite** tests the rest of main and the wrapper.
- **The licence** (D161). MIT OR Apache-2.0, at the user's choice (`LICENSE`, `LICENSE-MIT`, `LICENSE-APACHE`). Every file is the project's own.
- **Literate source** (D52, D63). Every Rust module is a Markdown file.
  - **Tangling:** `build.rs` runs the tangler (`tangle/tangle.rs`), which joins each file's ```` ```rust ```` blocks into a git-ignored `tangled/` folder. Line N of the generated file is line N of the Markdown.
  - **Blocks:** every block is one complete item, or a few closely related ones read under one reason, so each document puts its blocks in reading order. Long functions are split into named subfunctions, one block each.
  - **Tests:** every test says what it proves and what breakage would make it fail. A `.tests.md` file is compiled only for tests, never into the browser users get.
  - **What stays `.rs`:** `build.rs`, `tangle/tangle.rs`, the two crate roots in `src/roots/`, the test crates in `tests/`, and the examples in `examples/` (a drag source and a drop target in another program, and `table_fixture`, which writes a CSV's rows as Parquet or Arrow; all for the integration tests, and the last for the manual check too).
- **Guarding against honest mistakes** in the Markdown (D61). This doesn't cover deliberate evasion.
  - **The tangler** refuses doc comments in code, code meant only for tests in a module, symlinked tests files, and near-miss `rust` labels.
  - **A test** checks every real source with pulldown-cmark (a test-only dependency), under CommonMark and GFM. The code the parser shows as Rust must be exactly the code the tangler compiles, with no HTML.
- **Checks of the source.**
  - `tests/complete_items.rs` holds every block to D63.
  - `tests/no_bridge.rs` fails if a content view gains a bridge, a custom scheme, or any script-message handler but `makoGuard` and `makoBackground`, each only in an isolated world (D184).
  - `tests/no_timers.rs` fails if the shipped browser waits on a clock. Reading the steady clock to compare two moments is allowed (D138).
  - `tests/no_colour.rs` fails if any shipped page of ours names a colour that isn't grey (the colour rule).
  - `tests/no_devtools.rs` fails if the developer tools can be reached in a plain build.
  - `tests/one_name_once.rs` fails if the integration harness defines a top-level name twice.
  - `tests/mutants.sh` runs cargo-mutants on the tangled code: the library and the converter under their unit tests, main's unit tests, or main and the Linux wrapper under chosen integration scenarios. A caught mutant counts as showing a check can fail (D74).
  - `tests/blocklists.sh` converts today's lists and checks the rules, with WebKit's own reading of them.
  - `tests/measure/` re-runs the measurements recorded in `docs/measurements/`.
- **The integration suite** (`tests/integration/run.py`) can run several scenarios at a time (`--jobs`; the default is the smaller of 4 and the machine's cores). Load-sensitive scenarios run alone.
- **The documents.** `README.md` is for the person using Mako; `docs/WHAT.md`, `WHY.md`, `HOW.md` and `manual-check.md` are for the person building it. `docs/archive/` holds finished history (earlier plans, reviews, drafts and research), read only when history is needed and never updated.
- **No timers in our own code.** The shipped browser waits only on events. Vendored third-party code, such as xterm.js, is left as it is.
- **Test hooks.** The environment variables the integration tests drive the browser with (`MAKO_TEST_*`, among them the stand-in for easylist.to and the lists' clock, `MAKO_EXIT_AFTER_MS`, `MAKO_START_URL`) exist only in builds with the Cargo feature `test-hooks`. These exist only there too:
  - their timers, and Save As…'s stand-ins for the tests: the panel's answer (`MAKO_TEST_SAVE_CHOICE`), a gate that holds the write (`MAKO_TEST_SAVE_GATE`) and a failed write (`MAKO_TEST_SAVE_FAIL`);
  - the terminal's `screen()` probe, the table page's counters of its grown cell (`window.makoTally`, D59) and the pane's drag driver (`pane-drag.js`);
  - the table reader's fault and memory-pool hooks (`panic_in_sort`, `use_pool`) and its count of a filter's column preparations (`Whole::parses`);
  - the event log (`MAKO_TEST_LOG`);
  - the wrapper's `wake_at`;
  - WebKitGTK's fake camera and microphone (`MAKO_TEST_MOCK_CAPTURE`, Linux only, D75).

  `MAKO_DATA_DIR` is a real setting, and the compile helper is in every build.

## Components

| Component | Role |
|---|---|
| Rust | Application language |
| wry | Embeds the engine's views: navigation hooks, new-window hooks, download hooks, drag and drop, storage, per-view message channels |
| tao | Window, keyboard events |
| WKWebView (macOS 13 or later, D155) / WebKitGTK 2.40 or later (Linux, D68) / WebView2 (Windows, not built) | Engine, provided and patched by the operating system; also compiles and enforces the content rules, finds, zooms and prints |
| objc2, objc2-foundation, objc2-web-kit, objc2-app-kit, block2 (macOS) | The WebKit and AppKit calls wry doesn't make: the front piece in front of wry's delegates (D124), content rules, downloads, dialogs, the save panel, the link menu, the outline and dividers, list downloads with Foundation's URL loading, the wake notification, and the installed monospace fonts (`NSFontManager`) |
| muda (macOS) | The menu bar (D180, D191) |
| dispatch2 (macOS) | Termination signals (D69) |
| gtk, webkit2gtk (Linux) | The view container, the dialogs' widgets, the primary selection, the installed monospace fonts (pango), and the WebKitGTK calls wry doesn't make; `gio`, through gtk, hears logind's wake (D108) |
| javascriptcore-rs (Linux) | Reads the widget guard's messages (D184), already in the tree through webkit2gtk |
| soup3 (Linux) | Downloads the block lists (libsoup, already in the tree through WebKitGTK) |
| comrak | Parses Markdown into a tree (W4, D225); BSD-2-Clause |
| math-core | Turns a Markdown page's LaTeX into MathML (W4, D225); MIT |
| arrow-csv, arrow-json, arrow-ipc, parquet (with arrow-array, arrow-schema, arrow-cast) | Read the table viewer's files (W6, D228); Apache-2.0 |
| sqlparser, arrow-ord, arrow-select, arrow-string, arrow-buffer | Read the filter's SQL, and sort and filter a whole table with Arrow's kernels (M7, D253, D268); Apache-2.0 |
| flate2, brotli-decompressor, lz4_flex, snap, zstd | Decompress a Parquet dictionary page, bounded, for the memory estimate (M7, D268); already in the tree through parquet; `zstd` wraps the C library libzstd |
| idna | The converter's punycode site names, already in the tree through `url` |
| dirs | The system's Downloads folder and data folder |
| portable-pty, filedescriptor | Run each shell in a pseudo-terminal, and wait on it |
| xterm.js, with its fit and web-links addons | Draws each terminal inside its view, and finds its links (D249) |
| psl | The public suffix list, for the emphasized domain (D35) |
| toml | `navigator.toml` (D28), `settings.toml`, `history.toml`, `favorites.toml`, `queries.toml` and the block lists' records |
| base64 | Bytes to the terminal's page |
| HTML / CSS | The bar, the Sidebar and its tabs, the launcher, the panels and popup, the find bar, the right pane, the Settings window, the error page, the grid, the Markdown editor |
| pulldown-cmark, syn, quote, memchr, regex, brotli | Tests only (D61, D70; brotli writes the streams the estimate's decoder is tested on) |

## Intended map

An arrow from X to Y means Y depends on X. Each node names the milestone that earns it. The boxes are the four parts (D62).

```mermaid
flowchart TD
  subgraph Main
    core["Event loop: window, keys (tao)<br/>M1"]
    lifecycle["Lifecycle triggers: launch, waking<br/>M4"]
    lists["Block lists: checking, downloading, the compile helper, the set kept<br/>M4"]
    trust["The trust switch: views made by it, a flip ends every web page<br/>M4"]
    commands["The browser's commands; settings in force<br/>M5"]
    extensions["Optional parts: added, verified, turned on and removed; the Extensions tab<br/>M9"]
  end
  subgraph Wrapper
    wrap["View building and platform code, termination signals: Linux, macOS<br/>M1"]
    unix["The terminal's master side (unix.md)<br/>M2"]
    full["Full screen, each engine's way<br/>Simplify"]
    popview["New pages' views, built on their opener<br/>M4"]
    downloads["Downloads: the folder, names, following each, pause and resume<br/>M4"]
    dialogs["Dialogs drawn in the page's view<br/>macOS M4; Linux M5"]
    menu["macOS link menu's download items<br/>M4"]
    fetch["Downloading a file with the system's networking<br/>M4"]
    wake["The system's word of waking: logind, NSWorkspace<br/>M4"]
    saved["The saved store; kept sign-ins by trust<br/>M5"]
    menus["Menus: the Mac's menu bar (muda), Linux's ☰ menu<br/>M5; Linux's submenus, Mako's own Quit W5"]
    shared["Dialogs as one page of ours; the dividers and the outline shared<br/>Chromium track, C4"]
  end
  subgraph UI
    layout["Layout and divider<br/>M1"]
    ipc["Message checking<br/>M1"]
    chrome["Navigation bar: address field, notices<br/>M1; search and suggestions, the bell W2"]
    pane["Sidebar<br/>M2"]
    nav["Page navigator and navigator.toml<br/>M2"]
    lanes["Lanes, split view, focus, the launcher at launch<br/>M3; three per lane M5"]
    launcher["The launcher<br/>M4; cards and favorites M6"]
    dlist["Downloads list<br/>M4"]
    shield["The shield<br/>M4"]
    keys["Keys and opening behind; find, zoom, printing<br/>M5"]
    active["The active viewer shown<br/>M5"]
    drag["Dragging pills and lanes on the pointer's events<br/>M5"]
    barnew["The bar's order: New, Home, the shield and Downloads<br/>M5"]
    field["Error pages and notices; drops on the bar<br/>M5; the notice pane W2"]
    dpanel["The right pane: Notices and Downloads, the bell<br/>the downloads panel M5; the right pane W5"]
    trustdata["Trusted mode's store and history; Clear Browsing Data<br/>M5"]
    settings["Settings and settings.toml<br/>page M5; window, Appearance and trust settings M6; At launch and version 3 W2; tabs W5; the terminal's shell and font, version 4 W1"]
    prompts["Permission prompts<br/>Chromium track, C4"]
    sections["Sections in the Sidebar; navigator.toml v5<br/>M6; v6's link marks W4; v7's modes W5"]
    tabs["The Sidebar's History and Favorites tabs<br/>M6"]
    favorites["Favorites: the star, lanes, sections, favorites.toml<br/>M6"]
    members["The trust switch's members and their settings<br/>M6; passwords in addresses W2"]
    ua["Safari's user agent (macOS)<br/>M6"]
    rearrange["Where new lanes go; lanes added without visiting<br/>W2"]
    devswitch["The Developer tools switch: the terminal, the editor and the local server behind it<br/>not scheduled (D282)"]
    search["Local search<br/>not yet in a milestone (G39)"]
  end
  subgraph Viewer
    content1["Content view and its store<br/>M1; a store per page M3"]
    guard["Local-network guard, content rules and address checks<br/>M1"]
    pty["Shell bridge (portable-pty)<br/>M2"]
    paste["Paste guard<br/>M2; bracketed and cleaned M5"]
    term["Terminal view (xterm.js)<br/>M2"]
    convert["Block-list converter<br/>M4; our own M5"]
    anchor["Pointer anchoring and the click guard<br/>M4"]
    clip["Clipboard, uploads, dragging out: the engine's<br/>M4"]
    drops["Drops onto pages and the launcher<br/>M4"]
    anchor5["Our own scroll anchoring; the widget guard<br/>M5"]
    secrets["Secrets manager (D48)<br/>Chromium track, C4"]
    termdrops["The terminal's drops, middle-click paste and links; a web page's file: links asked about<br/>W1"]
    markdown["Markdown files; what local file pages may reach<br/>the viewer W4; local file pages M12"]
    editor["The Markdown editor: modes and split, Save As…, the unsaved-edits question, new documents<br/>W5; Save As… M7"]
    tables["Table viewer: the grid and Arrow's readers<br/>W6; sort, filter, saved queries, JSON M7; editing M11"]
    webserver["Local web server for a chosen folder (tiny_http)<br/>not scheduled (D283)"]
  end

  core --> wrap
  core --> layout
  core --> ipc
  wrap --> chrome
  wrap --> content1
  wrap --> term
  wrap --> unix
  unix --> pty
  ipc --> chrome
  layout --> chrome
  guard --> content1
  content1 --> full
  core --> full
  chrome --> pane
  layout --> pane
  ipc --> term
  pty --> term
  paste --> term
  pane --> nav
  term --> nav
  content1 --> nav
  nav --> lanes
  layout --> lanes
  lanes --> sections
  lanes --> tabs
  trustdata --> tabs
  tabs --> favorites
  launcher --> favorites
  trustdata --> members
  settings --> members
  content1 --> ua
  lanes --> rearrange
  content1 --> popview
  lanes --> popview
  wrap --> downloads
  content1 --> downloads
  downloads --> dlist
  chrome --> dlist
  downloads --> menu
  guard --> menu
  content1 --> dialogs
  lanes --> launcher
  ipc --> launcher
  wrap --> launcher
  launcher --> drops
  content1 --> drops
  content1 --> clip
  term --> clip
  wrap --> anchor
  content1 --> anchor
  wrap --> fetch
  wrap --> wake
  core --> lifecycle
  wake --> lifecycle
  lifecycle --> lists
  fetch --> lists
  convert --> lists
  content1 --> lists
  lists --> trust
  lanes --> trust
  chrome --> shield
  trust --> shield
  core --> commands
  lanes --> commands
  commands --> keys
  commands --> menus
  core --> menus
  lanes --> active
  layout --> active
  lanes --> drag
  pane --> drag
  chrome --> barnew
  launcher --> barnew
  shield --> barnew
  chrome --> field
  drops --> field
  dlist --> dpanel
  trust --> saved
  content1 --> saved
  saved --> trustdata
  dialogs --> saved
  menus --> trustdata
  commands --> settings
  ipc --> settings
  anchor --> anchor5
  dialogs --> shared
  layout --> shared
  active --> shared
  chrome --> prompts
  content1 --> prompts
  content1 --> secrets
  saved --> secrets
  term --> termdrops
  paste --> termdrops
  anchor --> termdrops
  field --> termdrops
  content1 --> markdown
  markdown --> editor
  ipc --> editor
  dialogs --> editor
  wrap --> editor
  launcher --> editor
  commands --> editor
  wrap --> tables
  ipc --> tables
  launcher --> tables
  settings --> extensions
  fetch --> extensions
  chrome --> search
  settings --> devswitch
  term --> devswitch
  editor --> devswitch
  devswitch --> webserver
  wrap --> webserver
```

## Built map

M1, M2, M3, Simplify and M4 are earned on Linux, M4 is earned on macOS too (the Human, 2026-11-22), M5 is earned (the Human, 2026-11-24), M6 is earned (the Human, 2026-11-27), W2 is earned (the Human, 2026-12-04, delegated), W4 and W6 are earned (the Human, 2026-12-05, delegated), W5 is earned (the Human, 2026-12-07), W1 is earned (the Human, 2026-12-11), and M7 is earned (the Human, 2026-12-20). Whether M1–Simplify are earned on macOS is `HOW.md`'s to record. This map is the intended map with only the built nodes and the edges between them. The built nodes are these:

```mermaid
flowchart TD
  subgraph Main
    core["Event loop: window, keys (tao)<br/>M1"]
    lifecycle["Lifecycle triggers: launch, waking<br/>M4"]
    lists["Block lists: checking, downloading, the compile helper, the set kept<br/>M4"]
    trust["The trust switch: views made by it, a flip ends every web page<br/>M4"]
    commands["The browser's commands; settings in force<br/>M5"]
  end
  subgraph Wrapper
    wrap["View building and platform code, termination signals: Linux, macOS<br/>M1"]
    unix["The terminal's master side (unix.md)<br/>M2"]
    full["Full screen, each engine's way<br/>Simplify"]
    popview["New pages' views, built on their opener<br/>M4"]
    downloads["Downloads: the folder, names, following each, pause and resume<br/>M4"]
    dialogs["Dialogs drawn in the page's view<br/>macOS M4; Linux M5"]
    menu["macOS link menu's download items<br/>M4"]
    fetch["Downloading a file with the system's networking<br/>M4"]
    wake["The system's word of waking: logind, NSWorkspace<br/>M4"]
    saved["The saved store; kept sign-ins by trust<br/>M5"]
    menus["Menus: the Mac's menu bar (muda), Linux's ☰ menu<br/>M5; Linux's submenus, Mako's own Quit W5"]
  end
  subgraph UI
    layout["Layout and divider<br/>M1"]
    ipc["Message checking<br/>M1"]
    chrome["Navigation bar: address field, notices<br/>M1; search and suggestions, the bell W2"]
    pane["Sidebar<br/>M2"]
    nav["Page navigator and navigator.toml<br/>M2"]
    lanes["Lanes, split view, focus, the launcher at launch<br/>M3; three per lane M5"]
    launcher["The launcher<br/>M4; cards and favorites M6"]
    dlist["Downloads list<br/>M4"]
    shield["The shield<br/>M4"]
    keys["Keys and opening behind; find, zoom, printing<br/>M5"]
    active["The active viewer shown<br/>M5"]
    drag["Dragging pills and lanes on the pointer's events<br/>M5"]
    barnew["The bar's order: New, Home, the shield and Downloads<br/>M5"]
    field["Error pages and notices; drops on the bar<br/>M5; the notice pane W2"]
    dpanel["The right pane: Notices and Downloads, the bell<br/>the downloads panel M5; the right pane W5"]
    trustdata["Trusted mode's store and history; Clear Browsing Data<br/>M5"]
    settings["Settings and settings.toml<br/>page M5; window, Appearance and trust settings M6; At launch and version 3 W2; tabs W5; the terminal's shell and font, version 4 W1"]
    sections["Sections in the Sidebar; navigator.toml v5<br/>M6; v6's link marks W4; v7's modes W5"]
    tabs["The Sidebar's History and Favorites tabs<br/>M6"]
    favorites["Favorites: the star, lanes, sections, favorites.toml<br/>M6"]
    members["The trust switch's members and their settings<br/>M6; passwords in addresses W2"]
    ua["Safari's user agent (macOS)<br/>M6"]
    rearrange["Where new lanes go; lanes added without visiting<br/>W2"]
  end
  subgraph Viewer
    content1["Content view and its store<br/>M1; a store per page M3"]
    guard["Local-network guard, content rules and address checks<br/>M1"]
    pty["Shell bridge (portable-pty)<br/>M2"]
    paste["Paste guard<br/>M2; bracketed and cleaned M5"]
    term["Terminal view (xterm.js)<br/>M2"]
    convert["Block-list converter<br/>M4; our own M5"]
    anchor["Pointer anchoring and the click guard<br/>M4"]
    clip["Clipboard, uploads, dragging out: the engine's<br/>M4"]
    drops["Drops onto pages and the launcher<br/>M4"]
    anchor5["Our own scroll anchoring; the widget guard<br/>M5"]
    termdrops["The terminal's drops, middle-click paste and links; a web page's file: links asked about<br/>W1"]
    markdown["Markdown files<br/>the viewer W4"]
    editor["The Markdown editor: modes and split, Save As…, the unsaved-edits question, new documents<br/>W5; Save As… M7"]
    tables["Table viewer: the grid and Arrow's readers<br/>W6; sort, filter, saved queries, JSON M7"]
  end

  core --> wrap
  core --> layout
  core --> ipc
  wrap --> chrome
  wrap --> content1
  wrap --> term
  wrap --> unix
  unix --> pty
  ipc --> chrome
  layout --> chrome
  guard --> content1
  content1 --> full
  core --> full
  chrome --> pane
  layout --> pane
  ipc --> term
  pty --> term
  paste --> term
  pane --> nav
  term --> nav
  content1 --> nav
  nav --> lanes
  layout --> lanes
  lanes --> sections
  lanes --> tabs
  lanes --> rearrange
  trustdata --> tabs
  tabs --> favorites
  launcher --> favorites
  trustdata --> members
  settings --> members
  content1 --> ua
  content1 --> popview
  lanes --> popview
  wrap --> downloads
  content1 --> downloads
  downloads --> dlist
  chrome --> dlist
  downloads --> menu
  guard --> menu
  content1 --> dialogs
  lanes --> launcher
  ipc --> launcher
  wrap --> launcher
  launcher --> drops
  content1 --> drops
  content1 --> clip
  term --> clip
  wrap --> anchor
  content1 --> anchor
  wrap --> fetch
  wrap --> wake
  core --> lifecycle
  wake --> lifecycle
  lifecycle --> lists
  fetch --> lists
  convert --> lists
  content1 --> lists
  lists --> trust
  lanes --> trust
  chrome --> shield
  trust --> shield
  core --> commands
  lanes --> commands
  commands --> keys
  commands --> menus
  core --> menus
  lanes --> active
  layout --> active
  lanes --> drag
  pane --> drag
  chrome --> barnew
  launcher --> barnew
  shield --> barnew
  chrome --> field
  drops --> field
  dlist --> dpanel
  trust --> saved
  content1 --> saved
  saved --> trustdata
  dialogs --> saved
  menus --> trustdata
  commands --> settings
  ipc --> settings
  anchor --> anchor5
  term --> termdrops
  paste --> termdrops
  anchor --> termdrops
  field --> termdrops
  content1 --> markdown
  markdown --> editor
  ipc --> editor
  dialogs --> editor
  wrap --> editor
  launcher --> editor
  commands --> editor
  wrap --> tables
  ipc --> tables
  launcher --> tables
```

Every built node and edge appears in the intended map. Node labels name the milestone that earned each node's built part; the intended map's labels add what later milestones bring.

## v1

v1 is the version ready for public release: Working (M3) plus the everyday features (M4–M6) and the niche ones, the reasons this browser exists. The everyday features came first, so they were designed into the window together: M4 the wrapper side, M5 the UI side, M6 the Sidebar, favorites, Settings and trust settings. The niche features are the terminal's (drops, a guarded middle-click route, a terminal's link opened in a page), the Sidebar's and the address field's (where new lanes go, lanes added without visiting, search and suggestions), a Markdown viewer and editor, a table viewer with queries, branching history (M8) and optional parts (M9). Whether local content (what local file pages may reach, M12) and the milestones after M9 are in v1 is open (`HOW.md`, G45). `HOW.md` holds the milestones and their order.

The dialogs refactor (D186), permission prompts and saved passwords moved to the Chromium track, `mako-browser`, which uses this browser as its oracle (C4 there). Windows isn't a milestone of this repository: it comes through the Chromium track (D89).

## Beyond v1

These are not mapped and not assigned to a milestone:

- More settings, each approved case by case (D22, D180): which block lists, the secrets manager's own.
- Bookmarks, until G31 places them.

Excluded from v1 by decision:
- tabs (D5);
- browser extensions (D6). Mako's own optional parts (the Extensions node above; WHY's lean core) are another thing: parts of Mako, fetched when first used, whose design is still open (`HOW.md`, Extensions);
- sync and accounts (D15);
- a collapsible navigation bar (D16);
- a second chrome layout (D157).
