# WHAT

The developer's description of Mako: a browser for running browser apps, whether they're served from the web or from the local machine. The maps below describe the design; they never claim that a component works. Which milestones are earned is recorded in `HOW.md`.

## Overview

A web browser for macOS and Linux, written in Rust. Windows isn't built or compiled. The platform boundary leaves room for it (D49), but the terminal has only a Unix version.

One window (tao) holds several web views, embedded with wry. The engine is the one the operating system supplies: WebKit on macOS, WebKitGTK on Linux, and WebView2 on Windows (D1). A probe of Chromium (CEF) as a second engine is planned in M5.5. It decides nothing by itself (D187; `HOW.md`).

Each view's trust level is fixed for its life (D154). Web pages run inside their views as the engine runs them, and the browser adds only what the engine doesn't do (D20). Our scripts in a web page run only in the engine's isolated worlds, which the page can't see or reach:
- pointer anchoring and the click guard (`assets/content/anchoring.js`), which on macOS also reports the user's click on a local page's link out of its folder;
- one-line scripts that read the selection for find, ask the page to leave full screen, and on macOS read the page's icon links;
- on Linux, a watch on the page's colour scheme.

Two of these talk to the browser, each through one narrow handler: the click guard's `makoGuard` (on macOS it carries only that click report) and the colour scheme's `makoBackground` (Linux only). They are the only exceptions to D7's "no channel" (D184).

## The four parts

The code is organized in four parts by job (D62). This is the account of how they fit together. Each part's source opens by naming its place here.

- **Main** is the event loop. Everything that happens arrives here as an event, and main passes each one to the part whose job it is:
  - from the UI: a click, a key's command, a menu item or a typed address;
  - from a viewer: a page loading, or a shell ending;
  - a download's progress, or a block list's download or compile ending;
  - the system waking from sleep, the window resizing, or a drag of a divider;
  - a folder chosen in the system's chooser;
  - a termination signal (caught by the wrapper).

  Main holds five things of its own: the lifecycle triggers (D108); the trust switch and what it governs (D154, D167); the block lists' rounds of checking, downloading and compiling, with their compile helper (D137); the browser's commands (D166, D180); and the settings in force (D180). It's the same on every platform.
- **The UI** decides where the viewers are, how they look and what the user controls:
  - the navigation bar and the address field;
  - the Sidebar: its Open, History and Favorites tabs, and the lanes and sections;
  - the launcher New opens, with the favorites;
  - the panels over the page (the downloads panel, the find bar, the suggestion list under the address field, Linux's ☰ menu, Clear Browsing Data… and Keyboard Shortcuts), and the notice pane on the right;
  - the Settings window and the error page;
  - the layout of the views, the dividers and the active viewer's outline;
  - the keys and the menus' items;
  - the files the lanes, the history, the favorites and the settings are kept in.

  It reads the messages that all of these views send, and it marks a navigation the user started. It never decides what is inside a viewer.
- **The viewer** is what's inside each view on screen.
  - **Pages** are drawn by the engine. The viewer adds the few rules the engine doesn't give: the local-network guard, the checks every address passes (typed or not), and the block-list converter (`blocklist.md`, our own, D110), whose rules WebKit enforces. Pointer anchoring and the click guard are a script of ours (`assets/content/anchoring.js`) that the wrapper gives every content view.
  - **The terminal** is ours. It is the user's shell in a pseudo-terminal, drawn by xterm.js, with the paste guard at its door.
  - **Markdown pages** are ours around the file's content: its Markdown turned into HTML in Rust, and what the page may load or open (`markdown.md`). The wrapper serves it in a view of its own.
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
| UI views: the navigation bar; the Sidebar; the downloads panel; the find bar; the popup (Linux's ☰ menu, Clear Browsing Data…, Keyboard Shortcuts); the error page; the suggestion list; the notice pane | Level 1, ours | Yes, every message checked against its own closed set | The browser's own bundled pages only | Bar M1; pane M2; lanes M3; panels, popup, error page M5; suggestion list, notice pane W2 |
| Launcher view, one per lane New made, until the user chooses | Level 1, ours | Yes, messages with no fields | The browser's own bundled page only | M4 |
| The Settings window's page, at most one, in a window of its own | Level 1, ours | Yes, every message checked | The browser's own bundled page only | Page M5; window M6 |
| Terminal view, one per terminal page | Level 1, ours | Yes, to its own shell | The browser's own bundled page only | M2 |
| Grid view, one per table page | Level 1, ours | Yes, a closed set: `ready`, and asks for `rows` and a `cell` of the one file its reader holds | The browser's own bundled page only (`assets/table/table.html`) | W6 |
| Markdown view, one per Markdown page | Its own: a file's content, served by our own page with JavaScript off; incognito whatever the trust switch says | None | Its file and its folder's images, on our own scheme (`mako-md`); images from the web, under the content rules | W4 |
| Content view, one per web page. Up to three are on screen, and hidden ones keep running | Level 3, untrusted; or level 2 if made while the trust switch is on (D106, D154) | None from the page. Our scripts' two handlers, in isolated worlds only (D184) | Public sites over HTTPS; the local machine and local network over plain HTTP too | One shown M1; several M2; two on screen M3; trust switch M4; three on screen M5 |

## Intended behaviour

### Launch and layout
- **Launch** (D54 as ruled 2026-11-24, D227). Every launch starts at the launcher, with nothing loaded: no lane is selected, no page loads and no shell starts until the user chooses. Everything else is as it was at quit: the lanes and their sections, each section open or collapsed, each page's zoom, the Sidebar open or closed and its tab, and the window's frame. The trust switch starts as the At launch setting says: by default as it was at quit, and untrusted at a first launch or when the setting can't be read (D227). If reading a file left a notice in the Sidebar, the Sidebar opens. Notices found at launch open the notice pane once, without taking the keyboard. The same launcher shows whenever nothing is left to show.
- **Layout.** The UI computes each view's rectangle from four things: the window size, whether the pane is open, the selected lane, and its dividers. It resizes the views whenever any of these change. The panels lie over the page and never move it. The notice pane floats over the right edge of the page area, as wide as the Sidebar, and never narrows the pages, with or without the Sidebar. Views over the pages stack, from the bottom up: the notice pane, page dialogs, the find bar, the downloads panel, the suggestion list, pop-ups. The find bar sits beside the notice pane, and over it only when the page has no room beside it. On macOS a page's dialog is drawn inside the page's view, so it stays under the notice pane (`HOW.md`). The window's minimum size is 600 by 320 (D198; with the Sidebar open, the pages keep 300 pixels).
- **Navigation bar** (D171, D169, D180, D229). Left to right:
  - the Sidebar button (a sidebar icon);
  - Back, Forward, Reload/Stop, Home and New;
  - the address field, which holds the active viewer's kind icon at its left, and at its right the favorites star;
  - the shield, Downloads, and ☰ on Linux (the menu) or a gear on the Mac (Settings), each system's bar carrying only its own icon;
  - last, the bell, which opens and closes the notice pane and shows how many notices are open.

  The bar is always shown. A page that wants the whole screen uses full screen (D16, D66). Its keyboard order is the order seen.
- **The active viewer** (D176) is the focused page of the selected lane, where the keys go. A grey outline is drawn just inside its edges, in a lane of one, two or three alike. The grey is dark on a light background and light on a dark one, chosen from the background the engine reports. The bar's kind icon shows whether it is a web page, a terminal, or the launcher. The pane marks the active page in a lane of two or three. Only the active viewer has a live caret, and an inactive terminal's block cursor is hollow. Nothing is dimmed, and there are no name strips.
- **The Sidebar** is 300 pixels wide, fixed (D181). The Sidebar button opens and closes it. When collapsed, it is fully hidden. It has three tabs: Open, the page navigator; History; and Favorites (below). The code calls a lane a row (`Row`) and the Sidebar the rows pane.

### Keys and menus
- **The keys** (D166). On the Mac they use ⌘ with Safari's letters, and on Linux Ctrl with Chrome's and Firefox's.
  - **Lanes:** new lane, reopen closed lane (the last 10 web pages the user closed, kept in memory), open address, close lane, next and previous lane (⌃Tab and ⌃⇧Tab, Ctrl+Tab and Ctrl+Shift+Tab; on Linux also Ctrl+Page Down and Ctrl+Page Up), the Sidebar, Downloads.
  - **History and favorites:** Show History (⌘Y, Ctrl+H), Show Favorites (⌥⌘B, Ctrl+B), Add to Favorites, and Add Lane to Favorites (⇧⌘D, Ctrl+Shift+D).
  - **The page:** Reload; Stop (⌘. on the Mac; Escape on Linux, from a page only); Back, Forward and Home.
  - **Find, zoom and printing:** find, next and previous match, the Mac's Use Selection for Find (⌘E), zoom in and out, Actual Size, print.
  - **Settings:** ⌘, and Ctrl+,.

  `ui.md`'s "The keys" is the full table.
- **Where a key goes** depends on what holds the keyboard.
  - **A web page** (or a PDF) may take any key except the reserved set, which is Chromium's (new, close and reopen closed lane, next and previous lane): those are the browser's before the page sees them. The other command keys go to the page first, and are the browser's only if the page leaves them. On Linux, Back, Forward and Home are also the browser's first, because WebKitGTK's own scrolling would take them otherwise (as Epiphany does).
  - **A terminal** gets every key on Linux, the reserved ones included (Ctrl+W deletes a word). Ctrl+Page Down and Ctrl+Page Up are the one way out: they change lanes from a terminal too. On the Mac, ⌘ keys are the app's and Ctrl keys the terminal's, as in Mac terminals. Next and previous lane are greyed there, so ⌃Tab reaches the terminal. Option types characters, unless Option as Meta is set.
  - **Our own views** (the bar, which holds the keyboard for the launcher; the pane; the error page; a dialog; the panels) send every command to the browser, but Escape, which is the view's own.
  - **On the Mac** the menu takes every ⌘ command key before any view, so a page can take none of them. This is a known difference from Linux.
- **Opening behind** (D126, D166). A middle click on a link, or a click with ⌘ (Mac) or Ctrl (Linux), or Return with ⌘ or Ctrl on a focused link, opens it in a new lane after its page's lanes, in click order. The new lane isn't shown and waits unloaded until selected, named by the link's text until it loads (D218). It opens what a left click would open in the page's place (D88 as changed): a local page's `file:` link included, under its rules for links (see "Local pages' links"). A `data:`, `blob:` or `javascript:` link opened this way is refused, and so is a `file:` link whose path hides a slash in its encoding (`%2F`, `%5C`). Only the user opens a link behind (D96):
  - On Linux, WebKitGTK says whether the user made the click.
  - On macOS, WebKit doesn't say, so the browser counts the presses and keys it sees in the view (D183). Only a press that could open a link behind lets one open, and at most two can be in hand. A plain press, or the page being replaced, clears them.
  - A stated limit on macOS: a page that isn't replaced keeps unspent presses until the next ordinary press or key.
- **Menus** (D180). Each system gets the familiar kind. Every command with a key has an item, greyed where it doesn't apply to the active viewer.
  - **macOS** has the menu bar only:
    - Mako: About, Settings…, Services, Hide, Quit;
    - File: New Lane, Reopen Closed Lane, Open Address, Close Lane, Print…;
    - Edit: AppKit's own items, Find and its items;
    - View: Show Sidebar, Show Downloads, Reload, Stop, the zoom items, full screen, Open as Table;
    - History: Back, Forward, Home; Show History, Show Favorites; Add to Favorites, Add Lane to Favorites; Clear Browsing Data…;
    - Window: Next Lane and Previous Lane, with macOS's own items;
    - Help: Keyboard Shortcuts.

    ⌘C, ⌘V and ⌘Q work. ⌘Q runs the same teardown and save as closing the window. The browser's own views' right-click menu has no "Search with …".
  - **Linux** has no menu bar. The ☰ menu at the bar's right end holds the same commands, in sections, as a view of ours drawn in greys. It leaves out Cut, Copy and Paste (the page's own), About, and Use Selection for Find. Down, Up, Home, End, Return, Space and Escape work in it as in GTK's menus.
  - **Clear Browsing Data…** is a panel with three choices, all checked to start: the history, cookies and site data, and the cache. It clears what was kept while the trust settings let pages keep it (see Trust).
  - **Keyboard Shortcuts** is a panel listing Mako's keys for each viewer, and the shell's common keys, marked as the shell's. Panels are read and dismissed: neither is a lane (D188).
- **Settings** (D180, D188, D198). Settings… (the gear on the Mac) opens the Settings window, a window of its own. There is at most one.
  - **The settings:** the Home address (D169); the Downloads folder (GTK's or AppKit's folder chooser); the Default zoom; Appearance (light, dark or the system's, the default); on the Mac only, Terminal: Option as Meta (off by default); Trust, one setting for each member of the trust switch, Passwords in addresses among them (see Trust); and At launch: as it was at quit (the default) or always untrusted (D227).
  - **The block lists** have Check for updates now, with when they last updated. These are the lists' own state, not a setting.
  - **How a value is kept:** each value is read on its own, and a bad one falls back alone. `settings.toml` is version 3 (D230):
    - An older file (version 1 or 2) gets defaults for any missing keys and is saved at once, every value it held kept as written.
    - In a current file, a missing key is damage, reported like a bad value.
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
  - **Pills** show the page's title and icon (D170). A launcher's pill reads "New", with "Launcher" as its detail (D192). A `file:` page's detail is "Local file" (D90). A local file's page whose document has no title is titled by its file name, as browsers title a text or JSON file's tab, shown inertly: a name's control and bidirectional characters show as visible stand-ins (see The table viewer). An unloaded lane's pill shows what is known without a visit (the link's text, or the History or favorite title), its site or "Local file" as its second line, and its full address on hover (D218). On Linux, after a press in the Sidebar no tooltip shows until the pointer moves.
- **The launcher** (D118, D192). This is our own view in the new lane, from which the user picks what the lane becomes.
  - **Start:** a Terminal card makes the lane a terminal, with its own shell, and there can be several. The drop card, Open File…, reads "Drop a file here to open it". It is outlined while a drag the launcher would take is over the launcher, and a click opens the system's file picker, whose file opens as a dropped one does. The Table card ("Table", "CSV, Parquet or Arrow") opens the file picker, titled Open Table, listing only CSV, Parquet and Arrow files, in any letter case; the file opens in the grid (D232).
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
- **Left to the engine** (D20). Pages can't open `file:` or `data:` URLs, launch other apps, open pop-ups without a click, or load plain-HTTP parts on HTTPS pages. The browser adds no code for these.
- **HTTPS** (D9). Public sites need HTTPS. Plain HTTP is allowed to the local machine and the local network.
- **The local-network guard** (D20, D60, D133). A public page's own requests (images, scripts, fetches, frames, WebSockets) to the local machine or the local network are refused by the engine's content rules, whatever the trust switch says.
  - Going to a local page is allowed: a link, a redirect or a sign-in callback opens it as its own untrusted page.
  - Local apps may reach the local network and public servers.
  - Local addresses are judged by their form, so a public name pointing at a local address isn't caught (B4).
  - A public page framed inside a local app is judged as part of that app, so it can reach the local network (B1, G17).
- **Addresses.**
  - A typed `javascript:` URL is refused: a typed address never runs as code.
  - A URL carrying credentials (`user:pass@host`) is refused when a page reaches it. Typed, a password before the host follows the trust switch's Passwords in addresses member (D215; see Trust), and a user name with no password is refused. In a typed address, credentials are looked for only before the host ends, at the first `/`, `\`, `?` or `#`. So an `@` in a path, such as `youtube.com/@channel`, is part of the address.
  - A typed `file:` URL opens the file; a `.md` file opens in the Markdown viewer and a CSV, Parquet or Arrow file in the grid (below); a JSON file opens as text (D232). On macOS the page may read its own folder and everything below it, so it shows its own images, stylesheets and scripts. On Linux it reads what WebKitGTK allows a file page.
  - On macOS a folder, or a package such as an app, typed or dropped, is refused with a notice in the notice pane, because WebKit shows nothing for one (D196).
  - **Local pages' links** (D88 as changed 2026-12-05). A link the user clicks in a local page's main frame to a Markdown or table file opens wherever the file is: judged by its real path, opened in the viewer or the grid in the page's place, as the file it resolved to, and checked again when its lane opens. Any other file in the page's folder or below opens as WebKit opens it. Any other file outside the folder is refused on macOS, with the notice "Only Markdown and table files open from outside this page's folder"; on Linux WebKitGTK opens it (a known bug, `HOW.md`, B101). On macOS WebKit drops a link out of the page's folder before asking, so the anchoring script reports the user's own click on one (a trusted event, in the main frame, naming no other window, on a `file:` link with no host) through `makoGuard`, and Rust judges the address itself. A frame's or the page's own script's navigation to a Markdown or table file is refused (on macOS a script's click on a link of the folder can't be told from the user's, B99). A web page's links never open a local file.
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
- **Trusted views** show only their bundled pages, refuse every navigation away from them, and ignore links, text and files dropped from outside (D7, D45). The exceptions are the launcher and the bar, which take a drop natively, so their pages never see it (D118, D194).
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
- **Notices** (D229). The bell at the bar's right end opens the notice pane, which floats over the page's right edge.
  - Each notice is a line that expands to show its details and buttons.
  - A notice that only needs acknowledging has a ✓ on its line. One that needs an answer (Trust now, Settings) shows its buttons when expanded.
  - Sort switches between Newest first and Oldest first. Acknowledge All, greyed when there is nothing to acknowledge, clears every acknowledge-only notice.
  - Identical notices merge into one with a count.
  - A notice leaves when answered, acknowledged, or no longer true (no timers). The pane's messages are a closed set, and Rust acts only on notices still open.

  The kinds today:
  - trust at launch couldn't be read (Trust now, Settings), which stays while the switch is untrusted and At launch unset;
  - a page couldn't be opened, which stays until that page opens or is closed;
  - refused addresses and refused navigations with no error page to show them: text dropped on the bar that isn't an address, a folder on macOS, a page's refused navigation or link to open behind, a partly refused drop on the launcher, a Markdown page's refused link, a local page's refused link to a Markdown or table file or (macOS) to another file out of its folder, and a page made from a link whose file name now leads elsewhere. A refused link's notice says why, in one of eight sentences (`ui.md`, "The error page"): only Markdown and table files open from outside the page's folder; only Markdown files, table files and web pages open from a Markdown page; the file can't open in a new window; it isn't there or can't be read; it can't be read just now; its name leads to a file of another kind; its name now leads to another file; or it can't be opened from here;
  - a password typed in an address refused (Settings), which stays while Passwords in addresses is at its safer form;
  - a sign-in typed in an address sent: "Sent your sign-in to <site> as <name>";
  - a shell that ended with an error;
  - an error page that couldn't be built.

  A blocked pop-up and a started download have no notice. A terminal shows its one notice itself, for a paste too large to take. The Sidebar keeps its own notice for damaged files and failed saves or history appends.

### Trust and blocking
- **The trust switch** (D106, D154). Trust is one switch for the whole open web: untrusted (level 3) or trusted (level 2).
  - Our own views are level 1, and nothing can be switched into it: trusting never gives a page a channel to the browser.
  - The switch is kept over a restart, in `navigator.toml`, and set at launch by the At launch setting (D227).
  - Each web page's view takes its rules and its store from the switch once, when it is made. No trust change happens inside a living view.
- **The shield** (D130, D154, D171). It is a bar button right of the address field. It is filled while blocking is on (untrusted), empty when trusted, and has no colour. A click flips the switch. It never hides, is never greyed out, and has no hold, since it changes only when the user clicks it.
- **A flip ends every web page** (D154, D195).
  - Each page is ended in the engine first, then its view is dropped. On Linux its web process is ended, so no request of the page's reaches the server after the flip. On macOS WebKit has no public call for this, so a page ends when its view is freed, about 60 ms later (Q33's count is open, `HOW.md`).
  - The pages on screen load again at once, from the address the navigator holds, under the new setting. Every other lane waits unloaded until it is selected.
  - A pop-up goes with its opener.
  - Our own views and downloads under way are left as they are. On macOS a paused download can't be resumed after a flip (B50).
  - An open find bar closes, keeping its text.
- **What the switch governs** (D107, D167, D168, D170, D182). The switch is a master switch the user can customize (the Human's principle, 2026-11-25). It owns no behaviour of its own. It switches its members, each of which has a safer form and a looser one: blocking, site data (with sign-ins and icons, one store), the history, and passwords in addresses (D215). Untrusted gives each member its safer form and trusted its looser one, unless the member's own setting in Settings fixes it at one form. A change of a setting that changes what a new web page's view would take ends every web page, as a flip does; the history and passwords in addresses apply at once and reload no page. With every member following the switch, the default:
  - **Untrusted**, each web page has a store of its own, in memory only (D46), shared with the pages it opens (D126). Its cookies, site data, sign-ins and icons go with the last view on that store: at the latest at the first of its lane closing, the browser quitting and a flip. Its visits are never recorded. Ads and trackers are blocked. An address typed with a password before its host is refused, with its error page and a notice offering Settings.
  - **Trusted**, every web page shares WebKit's own saved store (`web-data` in the data folder on Linux; WebKit's default store on macOS, where WebKit puts an app's). So trusted logins and site data survive a restart. A sign-in typed in a trusted box is kept until quit, for every trusted view. Icons are kept on disk. Visits are recorded. Nothing is blocked. An address typed with a password before its host loads without its name and password, which answer that site's first sign-in request once and are kept as a sign-in typed in a box is; the password never reaches the field, the history, the lanes or a favorite, and a notice says "Sent your sign-in to <site> as <name>" the moment it is sent.
  - **Kept apart.** Nothing of an untrusted store ever reaches the saved one, and sign-ins typed in one mode are never used in the other (Q24).
- **The history** (D168). It is `history.toml` in the data folder. It begins with `version = 1`, and one `[[visit]]` table is appended per visit, never rewritten. A visit holds the address, the page's first non-empty title, and the time in UTC (RFC 3339, to the second).
  - **A visit is** a top-level commit of an `http`, `https` or `file` page: a typed address, a link, Back, Forward, Reload, a redirect's end, or a saved lane selected. Fragments and `pushState` aren't visits.
  - **Bounds:** titles and addresses are bounded as the lanes bound them.
  - **Reading it:** the file is checked at launch and set aside if damaged. The History tab reads it.
- **Clearing what trusted pages kept** (D180, D188). Clear Browsing Data… has three parts, each cleared on its own:
  - **The history:** its file, and the trusted icons with it.
  - **Cookies and site data:** every kind WebKit keeps (local storage, IndexedDB, service workers and the rest), and the trusted sign-ins Mako keeps. Not the cache, and never HSTS, on either system.
  - **The cache.**

  A known limit on Linux: WebKitGTK's own session copy of an HTTP sign-in lasts until quit, so a trusted site already signed in is still answered after the clear (`HOW.md`).
- **Ad and tracker blocking** (D102, D103, D110). Every web view made while untrusted has EasyList's and EasyPrivacy's rules, alongside the local-network guard's, and WebKit enforces them. A view made while trusted has the guard's only.
  - **The lists** are downloaded from easylist.to by the browser itself, with the system's networking, in a session of its own that shares nothing with the web views (libsoup on Linux, Foundation's URL loading on macOS).
    - A redirect to anything but HTTPS is refused, and a list's size is capped.
    - No copy is in the build. At a first launch they are downloaded at once, and pages load unblocked until the first set is ready. From then on every living untrusted page is blocked from its next request.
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
    - A changed list is compiled with the other list's text in force, and swapped into every living untrusted view, the new set added before the old is removed, so blocking never lapses.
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
  - **The panel.** The Downloads button never hides. It opens a panel about 380 by 240 pixels, dropping from the button over the page, which isn't moved. The panel lists this run's downloads, newest first. Each shows its name, a progress bar, how much has arrived of how much, and whether it is running, paused, finished, failed or cancelled, as the engine reports it.
    - **Buttons:** Pause, Resume and Cancel are always there, greyed when they don't apply. A download can be cancelled on both systems, and paused and resumed on macOS (WebKitGTK has no resume).
    - **Closing it:** a press outside, Escape (which returns the keyboard to the button), the window losing focus, a dialog, or full screen.
    - **Kept** in memory only: quitting clears it (D50).
  - **Interrupted** (D128). A download that ends with fewer bytes than the site promised is never shown finished. On macOS it shows paused, with Resume, from WebKit's resume data. On Linux it shows failed. A cancelled download's partial file is left as WebKit leaves it (D113).
  - **The link menu on macOS** (D142, D160). WebKit's own Download Linked File, Download Image and Download Media do nothing on macOS without a private call, so they are ours, under WebKit's titles and in WebKit's places.
    - Choosing one has WebKit ask for its partner "Open … in New Window", and the browser downloads that request instead, with no new lane. The request policy (D20) judges it like a clicked link.
    - A download item without its partner is removed.
    - Public calls only.
    - On Linux the menu's download items are WebKit's own, judged by the request policy too.
- **Dialogs** (D114, D152, D159, D164). Alert, confirm, prompt, the leave-page question and the HTTP sign-in box show whether or not the page had a click.
  - **Drawn by us** inside the page's own view, on both systems: a box of the system's standard controls over the page, the page dimmed under it, headed by the host of the frame that asked ("This page" when it has none; on Linux, the page's host for a frame's dialog). It is drawn with GTK's on Linux and AppKit's on macOS. In M6 it becomes one page of ours on both systems (D186).
  - **Only its page is held.** A hidden lane's dialog stays with its page, unseen until the lane is shown, and dims only its own page. The rest of the browser stays usable. The box keeps keys, presses and drops from the page.
  - **Its text** is capped at 2,000 characters. Long unbroken stretches are broken for showing, after the last space or `/` in each 100 characters, or else at 100.
  - **When it ends.** A page's dialog ends when the user starts a navigation in its view (Reload, Back, Forward, a typed address; not Stop), when a new page commits, or when its web process ends, but not when a load fails. A sign-in box ends with its load. An ended dialog is answered as cancelled, once.
  - **Kept sign-ins** (D152, D182). A name and password typed in a sign-in box are kept in memory, never written, and answer the next request for the same protection space with no box: trusted ones until quit, in any trusted view; untrusted ones only on their page's store, until it goes. Within one view WebKit itself also sends a kept sign-in to the signed-in page's folder and below, whatever the realm (F5, WebKit's own). Saving passwords is M6.
- **Clipboard** (D95, D122). Copy and paste work between pages, the terminal and the operating system. A page writes to the clipboard only during the user's own action (a click or a key press, the engine's user activation), and reads it only when the user pastes. On macOS the Edit menu's keys work everywhere.
- **Uploads** (D100). A page's file input opens the operating system's file picker, the engine's own, and only the chosen files reach the page.
- **Dragging out** (D99). Text, links and images dragged out of a page reach other programs as the engine offers them.
- **Drops.**
  - **On a loaded page** (D97, D144). A drop works only on an element of the page that takes it. Anywhere else nothing happens and the page stays: the navigation WebKit would make to exactly the dropped address is refused, once. On Linux WebKitGTK never gives a page a dropped file, so a page gets dropped files on macOS only (D143). A drop on a dialog is refused.
  - **On the launcher** (D118, D143, D147). A file, a link or an address dropped on it opens there, and a folder as WebKit shows it on Linux (refused on macOS, D196). With several, the first opens in the launcher's lane and each other in a new lane after it. A `file:`, `data:` or `blob:` link dragged from one of our web pages is refused, on both systems.
  - **On the bar:** see Addresses.
  - **Any page of a lane** takes drops, active or not (D148). The pane takes none from outside (D45, D185). Drops onto the terminal are ignored (G20, M7).

### Storage
- **Site data.** Untrusted pages each have their own site-data store, in memory only (D46), except a page opened by another page, which shares its opener's (D126). Nothing an untrusted page stores reaches the disk. Trusted pages share WebKit's own saved store (D167). Our own views use a separate store that is never written to disk. The browser saves and fills no passwords until M6 (D51). The `site-data` folder left by M2 builds is deleted at launch (D65).
- **Own files.** They live in the folder `MAKO_DATA_DIR` names, or else in `org.makobrowser.mako` in Application Support on macOS (the bundle identifier, since a plain `Mako` could be another product's) and in `~/.local/share/mako-browser` on Linux. They are not encrypted.

  A default folder from before the name, `untitled-browser`, is moved to the new one once at launch, if the new one isn't there yet, and safely against two instances. If the move fails, the old folder is used and the pane says so. The local-network rules compiled under the old identifier are then removed.

  The files:
  - `navigator.toml`, the lanes and pages in the user's order: version 6: loose lanes and sections in the user's order, each section with its name, whether it is collapsed and its lanes of up to three; the Sidebar's tab; the window's frame; each page's zoom; the launcher a kind of its own (D44, D177, D192); the trust switch as it was at quit (`trusted`, D227); and a page made from a link to the Markdown or table file at its address marked with the kind of link (`link`, `markdown` or `page`), and on macOS a page opened behind from a local page's link to another kind of file marked `file`, so each is checked again as it opens after a restart (D231, D88). A mark this build doesn't know is still checked as its page opens: read as `markdown` on a Markdown or table file's address and as `file` on any other; a build before `file` was added reads `file` as `markdown`, and so opens such an HTML lane unchecked. Versions 1–5 are converted as they are read (version 5 with no marks), and written as version 6 at the next save. Some files are kept beside it as `navigator.toml.damaged-…`, and the browser starts empty (D31): one it can't read, one whose ids are out of range (D79), or one of a version it doesn't know.
  - `settings.toml`, the settings (D180), version 3 (D230); versions 1 and 2 are read and written again at once as version 3.
  - `history.toml`, the visits recorded (D168).
  - `favorites.toml`, the favorites: version 3, pages and lanes, loose or in sections, in the shape of `navigator.toml`'s. Versions 1 and 2 are read.
  - on Linux `web-data`, WebKit's saved store for trusted pages: cookies, site data and cache, in WebKit's own formats. On both systems `web-data/icons` holds trusted pages' icons: WebKitGTK's favicon database on Linux, and the browser's own files on macOS. Untrusted icons are kept in memory only. On macOS the trusted store's data is where WebKit keeps an app's (under `~/Library`; unchecked which folders).
  - on Linux `content-rules`, the compiled local-network rules (on macOS WebKit keeps them, in a store per data folder);
  - `block-lists`: `installed.toml`, naming the set of block rules in force, its lists and their rule counts; `lists-<set>`, the lists' texts that set was built from, with `checks.toml`, each list's validators, last good check and stated expiry; and on Linux the compiled sets. A new set gets a new number, so a crash while compiling can't damage the set in force.

- **When the navigator is saved:**
  - right after a user action that changes it;
  - when a navigation the user started commits;
  - at quit, ⌘Q and the Mac's Quit menu item included;
  - on a termination signal (SIGTERM, SIGINT or SIGHUP). On Linux this is from the first line of `main`. On macOS it is from the moment its signal sources are registered, an instant later; a signal in that instant is ignored (D58).

  A page's own title or address change is held in memory until the next save.

### Favicons
- **Icons** (D170). A pill shows its page's icon.
  - **On Linux** it comes from WebKitGTK's favicon database, kept in `web-data/icons` for trusted pages, and pointed at a folder that can't exist for untrusted ones, so their icons stay in memory.
  - **On macOS** WebKit fetches no icon by itself, so the address is read from the page's `<link rel=icon>`, else `/favicon.ico`. A hidden view on the page's own store and block lists loads it as an image, and its snapshot is the icon, drawn on the pane's background. So the block lists and the trust switch judge the icon as they judge the page's images.
  - **Untrusted icons** are kept in memory only and go with the page's store. **Trusted icons** are kept on disk, and Clear history deletes them.
  - A known limit: a trusted page opened offline loses its kept icon.

### The terminal
- **Terminal.** The user's default shell runs in a pseudo-terminal (portable-pty) and is drawn with xterm.js.
  - **Pastes** (D36). A paste never runs anything the shell hasn't chosen to run.
    - Where the shell has turned bracketed paste on, the paste is sent bracketed, so a multi-line paste waits at the prompt. Where it hasn't, the paste is sent as it is, and its lines run.
    - Hidden, look-alike and control characters (other than tab and line breaks) are removed, and look-alike spaces become normal spaces. The paste isn't refused.
    - A paste over 1 MiB is refused, with a notice in the terminal.
  - **Drops.** Drops from outside are ignored. Accepting them, checked like pastes, is gate G20 (M7).
  - **Closing.** Closing a terminal behaves like closing a desktop terminal window: everything attached to it is hung up, and deliberately detached programs keep running (D53). A shell that ends by itself closes its page, and a shell that ended with an error gets a notice. An ended shell isn't replaced automatically.
  - **The keyboard.** A terminal takes the keyboard once ready only if its view still has it, and never from an open panel, popup or find bar.

### The Markdown viewer
- **What it is** (D47, D225). A `.md` file opens as a page drawn from its Markdown, in a view of its own. The Markdown is turned into HTML in Rust by comrak, in GitHub's and comrak's forms: pipe tables, footnotes, strikethrough, sub- and superscript, task lists, definition lists, `::: name` blocks, heading ids, autolinks, callouts, maths as MathML, wiki links and front matter. What comrak doesn't parse shows as written. Mermaid shows as code.
  - **The guard.** A broken or Pandoc-style `:::` fence never wraps the rest of the document; its lines show as plain text.
  - **Raw HTML** is cleaned in Rust to GitHub's kind of list of harmless tags and attributes (`<details>`, `<kbd>`, `<sub>`, tables, images, links and the like; the list is `markdown.md`'s "Raw HTML"), and everything else is removed: no script, style, frame, form or event attribute reaches the page. A kept tag must close in the element it opens in, so an unclosed `<details>` can't swallow the file. A kept image or link is judged as a Markdown one is.
  - **Links and images** keep only web, mail and relative addresses.
- **Its reach** (D231, D88). The page is served on our own scheme, `mako-md://local/<path>`, never as a `file:` page. The handler resolves each request, symbolic links included, and serves only the page itself (once for each load or reload) and images of the file's folder and below; files are opened, then checked by the opened file's real path. Web images load as a web page's do, under the content rules. JavaScript is off in the view, every answer carries a strict policy naming no script source, and the view has no message channel.
  - **Caps:** the file at 4 MiB (a larger one shows "This file is too large to show"), an image at 32 MiB, and a page's images together at 64 MiB.
  - **A click on a link:** a `.md` file anywhere opens in the page's place, as the file it resolved to, and its reach is then its own folder (D231 as changed); a CSV, Parquet or Arrow file anywhere opens in the grid in its place (D232); a web address opens as a new lane at the top (D217); anything else is refused, with a notice. A link opened behind makes a lane that waits unloaded, named by the link's text (D218).
  - **From a local web page:** a user's click in its main frame may open a `.md` wherever it is (see Local pages' links); a frame or the page's own script can't (with the limits in `HOW.md`).
  - **A lane made from a link** is checked again when it opens: its file name must still lead to the file the rule for links let through, or the page is refused. The mark is kept over a restart in `navigator.toml` and follows a reopened page; a page the user names (typed, dropped or picked) has none.
- **The reader** (D231). Each Markdown view reads its files on one thread of its own, never on the browser's thread, so a stalled disk stalls only the page reading from it. A thread stuck in a read that never returns stays until the read does, even after its view closes.
- **The five ways a file comes:** a drop on the launcher; the drop card's file picker; a typed `file:` address; a link from a local page or another Markdown page; and a link opened behind.
- **The bar.** For a Markdown page the bar shows its `file:` address, and Reload reads the file again. Back and Forward have nothing to go to (a linked file replaces the page's view), and find, zoom and printing are greyed. The star can keep it as a favorite.
- **The look.** The Sidebar's greys, light or dark with the system; the system's font, code in its monospace, in a centred column 60 characters wide; links underlined in grey. Callouts are told apart by a glyph, not a colour, and task boxes are drawn by our sheet. The page loads no font, sheet or image of ours from outside.

### The table viewer
- **What it is** (D228, D232). A CSV, Parquet or Arrow IPC file opens as a grid laid out as a spreadsheet's, in a view of its own, one of our trusted pages (`assets/table/table.html`). Newline-delimited JSON opens there only by Open as Table; any JSON file opens as text first.
  - **The grid:** column letters over the columns' names, row numbers down the left, numbers aligned right, a selected cell moved by click or the arrow keys, Home and ⌘↑/↓ (Ctrl+Home/End on Linux), and a query bar over the grid that shows the selected cell's value and its name (`B2`). A status line gives the rows, the columns and the format ("counting…" until a CSV or JSON file is counted). The rows scroll virtually: only the rows in view are drawn and asked for.
  - **The look:** the Sidebar's greys, light or dark with the system, with no colour.
- **The readers** (D228). Apache Arrow's readers, in Rust, on a thread of the grid's own (`grid::Reader`), so opening, counting and reading never hold the browser's thread. The file stays in Rust: the page is sent the columns, the row count, the rows it asks for and the selected cell's value.
  - **The budget:** one read holds at most 64 MiB of decoded rows, judged from what the file says about itself before decoding; a read returns fewer rows rather than take more, and a single row too large for it is an error in its place while the rows around it still read.
  - **Windows:** at most 10,000 rows come back from one read, read in blocks of 1,024 rows around what was asked.
  - **The index:** for CSV and JSON, where every 1,024th row begins, built only as far as rows have been asked for (16 bytes per block); Parquet's and Arrow's own footers for the others.
  - **Bad bytes:** bytes that aren't UTF-8 become U+FFFD in their own field only; the rest of the rows read.
  - **Long values** are cut at 10,000 characters for showing, ending in `…`, with a grey mark in the cell; the query bar says the value is longer than shown.
  - **Shown inertly:** every text of the file (a cell, a column's name, the file's name, a reader's error) is set as text, never markup, each cell isolated for direction; control characters show as their Control Pictures symbols (␇) and bidirectional controls as their code points (⟨U+202E⟩), so nothing in a file acts on the page.
  - **A file that can't be read** shows the grid's error page, with the file's name and the reader's own error.
- **The page's messages** are a closed set, checked as every trusted page's are: `ready`, `rows` (a range of rows and columns) and `cell`. The file is fixed from the page's own address when its view is built, so the page can ask only about the one file its reader holds.
- **The ways in** (D232): a typed `file:` address, a drop on the launcher or the address field, the drop card's picker, the Table card's picker, and a link from a local page or a Markdown page (see Local pages' links). A table page's title is its file name, shown inertly.
- **Open as Table** is in the View menu (Linux: the ☰ menu's View section) and the right-click menu, enabled only on a local JSON page shown as text. It lasts until the page leaves that address or the browser quits: nothing of it is saved (D232).
- **A lane made from a link** to a table file is checked again when it opens, also after a restart, with the same `navigator.toml` marks as a Markdown page's (D231). What the check catches: a name that now leads to another file (a symbolic link, at any part of the path). What it doesn't: a copy or a hard link put under the same name, which is read. A judged table whose address can't be placed doesn't open.

## Source and build

- **Four parts** (D62).
  - **The files:** `src/main.md`; `src/ui.md`; `src/viewer.md`, with the block-list converter in `src/blocklist.md`, the Markdown viewer's turning and reach in `src/markdown.md`, and the table viewer's reading in `src/table.md` and its grid's messages, text and reader in `src/grid.md`; and the wrapper as `src/wrapper/mod.md`, `linux.md`, `macos.md` and `unix.md`. `src/lib.md` is the library's root and `src/testlog.md` the test log.
  - **Unit tests:** the UI, the viewer, the converter, the Markdown module and the table viewer's in `ui.tests.md`, `viewer.tests.md`, `blocklist.tests.md`, `markdown.tests.md`, `table.tests.md` and `grid.tests.md`. Tests of time (the Markdown module's `:::` guard and raw-HTML cleaning on a hostile megabyte; the table reader's timing on a million rows), measurements, and tests needing files from outside are `#[ignore]`, run by hand. Main's are in `main.tests.md`: its lifecycle triggers, when a list is due, the sweep of unused lists, and moving the data folder from before the name (D116). The wrapper's pure parts are in `wrapper/mod.tests.md` and `linux.tests.md`.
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
  - their timers;
  - the terminal's `screen()` probe and the pane's drag driver (`pane-drag.js`);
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
| objc2, objc2-foundation, objc2-web-kit, objc2-app-kit, block2 (macOS) | The WebKit and AppKit calls wry doesn't make: the front piece in front of wry's delegates (D124), content rules, downloads, dialogs, the link menu, icons, the outline and dividers, list downloads with Foundation's URL loading, and the wake notification |
| muda (macOS) | The menu bar (D180, D191) |
| dispatch2 (macOS) | Termination signals (D69) |
| gtk, webkit2gtk (Linux) | The view container, the dialogs' widgets, and the WebKitGTK calls wry doesn't make; `gio`, through gtk, hears logind's wake (D108) |
| javascriptcore-rs (Linux) | Reads the widget guard's messages (D184), already in the tree through webkit2gtk |
| soup3 (Linux) | Downloads the block lists (libsoup, already in the tree through WebKitGTK) |
| comrak | Parses Markdown into a tree (W4, D225); BSD-2-Clause |
| math-core | Turns a Markdown page's LaTeX into MathML (W4, D225); MIT |
| arrow-csv, arrow-json, arrow-ipc, parquet (with arrow-array, arrow-schema, arrow-cast) | Read the table viewer's files (W6, D228); Apache-2.0 |
| idna | The converter's punycode site names, already in the tree through `url` |
| dirs | The system's Downloads folder and data folder |
| portable-pty, filedescriptor | Run each shell in a pseudo-terminal, and wait on it |
| xterm.js | Draws each terminal inside its view |
| psl | The public suffix list, for the emphasized domain (D35) |
| toml | `navigator.toml` (D28), `settings.toml`, `history.toml`, `favorites.toml` and the block lists' records |
| base64 | Icons for the pills; bytes to the terminal's page |
| HTML / CSS | The bar, the Sidebar and its tabs, the launcher, the panels and popup, the find bar, the Settings window, the error page, the grid |
| pulldown-cmark, syn, quote, memchr, regex | Tests only (D61, D70) |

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
    menus["Menus: the Mac's menu bar (muda), Linux's ☰ menu<br/>M5"]
    shared["Dialogs as one page of ours; the dividers and the outline shared<br/>Chromium track, C4"]
    windows["Windows (WebView2)<br/>M10"]
  end
  subgraph UI
    layout["Layout and divider<br/>M1"]
    ipc["Message checking<br/>M1"]
    chrome["Navigation bar: address field, notices<br/>M1; search and suggestions, the bell W2"]
    pane["Sidebar<br/>M2"]
    nav["Page navigator and navigator.toml<br/>M2"]
    lanes["Lanes, split view, focus, the launcher at launch<br/>M3; three per lane M5"]
    launcher["The launcher<br/>M4; cards and favorites M6"]
    dlist["Downloads button and list<br/>M4"]
    shield["The shield<br/>M4"]
    keys["Keys and opening behind; find, zoom, printing<br/>M5"]
    active["The active viewer shown<br/>M5"]
    drag["Dragging pills and lanes on the pointer's events<br/>M5"]
    icons["Favicons in pills<br/>M5"]
    barnew["The bar's order: New, Home, the shield and Downloads<br/>M5"]
    field["Error pages and notices; drops on the bar<br/>M5; the notice pane W2"]
    dpanel["The downloads panel<br/>M5"]
    trustdata["Trusted mode's store and history; Clear Browsing Data<br/>M5"]
    settings["Settings and settings.toml<br/>page M5; window, Appearance and trust settings M6; At launch and version 3 W2"]
    prompts["Permission prompts<br/>Chromium track, C4"]
    sections["Sections in the Sidebar; navigator.toml v5<br/>M6; v6's link marks W4"]
    tabs["The Sidebar's History and Favorites tabs<br/>M6"]
    favorites["Favorites: the star, lanes, sections, favorites.toml<br/>M6"]
    members["The trust switch's members and their settings<br/>M6; passwords in addresses W2"]
    ua["Safari's user agent (macOS)<br/>M6"]
    rearrange["Where new lanes go; lanes added without visiting<br/>W2"]
    search["Local search<br/>M9"]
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
    termdrops["Drops onto the terminal; the middle-click guard; terminal links<br/>M7"]
    markdown["Markdown files; what local file pages may reach<br/>the viewer W4; the editor W5; local file pages W3"]
    tables["Table viewer: the grid and Arrow's readers<br/>W6; queries W7"]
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
  lanes --> icons
  trust --> icons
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
  content1 --> markdown
  wrap --> tables
  ipc --> tables
  launcher --> tables
  chrome --> search
  wrap --> windows
```

## Built map

M1, M2, M3, Simplify and M4 are earned on Linux, M4 is earned on macOS too (the Human, 2026-11-22), M5 is earned (the Human, 2026-11-24), M6 is earned (the Human, 2026-11-27), W2 is earned (the Human, 2026-12-04, delegated), and W4 and W6 are earned (the Human, 2026-12-05, delegated). Whether M1–Simplify are earned on macOS is `HOW.md`'s to record. This map is the intended map with only the built nodes and the edges between them. The built nodes are these:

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
    menus["Menus: the Mac's menu bar (muda), Linux's ☰ menu<br/>M5"]
  end
  subgraph UI
    layout["Layout and divider<br/>M1"]
    ipc["Message checking<br/>M1"]
    chrome["Navigation bar: address field, notices<br/>M1; search and suggestions, the bell W2"]
    pane["Sidebar<br/>M2"]
    nav["Page navigator and navigator.toml<br/>M2"]
    lanes["Lanes, split view, focus, the launcher at launch<br/>M3; three per lane M5"]
    launcher["The launcher<br/>M4; cards and favorites M6"]
    dlist["Downloads button and list<br/>M4"]
    shield["The shield<br/>M4"]
    keys["Keys and opening behind; find, zoom, printing<br/>M5"]
    active["The active viewer shown<br/>M5"]
    drag["Dragging pills and lanes on the pointer's events<br/>M5"]
    icons["Favicons in pills<br/>M5"]
    barnew["The bar's order: New, Home, the shield and Downloads<br/>M5"]
    field["Error pages and notices; drops on the bar<br/>M5; the notice pane W2"]
    dpanel["The downloads panel<br/>M5"]
    trustdata["Trusted mode's store and history; Clear Browsing Data<br/>M5"]
    settings["Settings and settings.toml<br/>page M5; window, Appearance and trust settings M6; At launch and version 3 W2"]
    sections["Sections in the Sidebar; navigator.toml v5<br/>M6; v6's link marks W4"]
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
    markdown["Markdown files<br/>the viewer W4"]
    tables["Table viewer: the grid and Arrow's readers<br/>W6"]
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
  lanes --> icons
  trust --> icons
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
  content1 --> markdown
  wrap --> tables
  ipc --> tables
  launcher --> tables
```

Every built node and edge appears in the intended map. Node labels name the milestone that earned each node's built part; the intended map's labels add what later milestones bring.

## v1

v1 is the version ready for public release: Working (M3) plus the everyday features (M4–M6) and the niche ones, the reasons this browser exists. The everyday features came first, so they were designed into the window together: M4 the wrapper side, M5 the UI side, M6 the Sidebar, favorites, Settings and trust settings. The niche features are the terminal's (drops, a guarded middle-click route, a terminal's link opened in a page), the Sidebar's and the address field's (where new lanes go, lanes added without visiting, search and suggestions), local content (what local file pages may reach, local search), a Markdown viewer and editor, and a table viewer with queries. `HOW.md` holds their milestones and order.

The dialogs refactor (D186), permission prompts and saved passwords moved to the Chromium track, `mako-browser`, which uses this browser as its oracle (C4 there). Windows (M10) is not part of v1.

## Beyond v1

These are not mapped and not assigned to a milestone:

- More settings, each approved case by case (D22, D180): which block lists, the terminal's shell and font size, the secrets manager's own.
- A branching history (D50, D168).
- Bookmarks, until G31 places them.

Excluded from v1 by decision:
- tabs (D5);
- extensions (D6);
- sync and accounts (D15);
- a collapsible navigation bar (D16);
- a second chrome layout (D157).
