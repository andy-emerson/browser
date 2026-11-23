# WHAT

The developer's description of Mako: a browser for running browser apps, whether they're served from the web or from the local machine. The maps below describe the design; they never claim that a component works. Which milestones are earned is recorded in `HOW.md`.

## Overview

A web browser for macOS and Linux, written in Rust. Windows isn't built or compiled: the platform boundary leaves room for it (D49), but the terminal has only a Unix version.

One window (tao) holds several web views, embedded with wry. The engine is the one the operating system supplies: WebKit on macOS, WebKitGTK on Linux, and WebView2 on Windows (D1). Each view's trust level is fixed for its life (D154). Web pages run inside their views as the engine runs them; the browser adds only what the engine doesn't do (D20). The one script of ours in a web page is pointer anchoring, run in the engine's isolated world, with no channel to the browser (D127).

## The four parts

The code is organized in four parts by job (D62). This is the account of how they fit together; each part's source opens by naming its place here.

- **Main** is the event loop. Everything that happens arrives here as an event: a click or a typed address from the UI, a page loading or a shell ending from a viewer, a download's progress, a block list's download or compile ending, the system waking from sleep, the window resizing, a drag of the divider, and a termination signal (caught by the wrapper). Main passes each one to the part whose job it is. It also holds three things of its own: the lifecycle triggers (D108), the trust switch (D154), and the block lists' rounds of checking, downloading and compiling, with their compile helper (D137). It's the same on every platform.
- **The UI** decides where the viewers are, how they look and what the user controls. It holds the navigation bar with its shield and downloads list, the address field, the menu pane with its rows, the launcher New opens, the layout of the views and the divider, and the file the rows are saved in. It reads the messages that the bar, the pane and the launcher send, and it marks a navigation the user started. It never decides what is inside a viewer.
- **The viewer** is what's inside each view on screen.
  - **Pages** are drawn by the engine. The viewer adds the few rules the engine doesn't give: the local-network guard, the checks every address passes, typed or not, and the block lists' converter (`blocklist.md`, Brave's, taken into our code, D110), whose rules WebKit enforces. Pointer anchoring and the click guard are a script of ours (`assets/content/anchoring.js`) that the wrapper gives every content view.
  - **The terminal** is ours: the user's shell in a pseudo-terminal, drawn by xterm.js, with the paste guard at its door.
- **The wrapper** talks to wry and the engine. It builds each view with its settings, and holds everything that differs by platform, behind one boundary: one shared document, one each for Linux and macOS, and `unix.md`, the terminal's master side. `unix.md` is compiled into the library as part of the viewer, because the viewer's `Pty` is built on it (D71). On macOS one piece of our own sits in front of wry's delegates and takes what wry keeps to itself: a page closing its window, downloads, dialogs and the link menu's download items (D124). The wrapper also downloads a file with the system's networking (the block lists) and hears the system wake. A Windows document would be added beside them, with a Windows version of the terminal's master side.

A typed address shows the parts working together. The UI reads it from the address field and shapes it into a URL. Main has the viewer check it, then hands it to the focused viewer. The wrapper tells the engine to load it, and the engine draws the page. When the page commits, the event comes back through the wrapper and main, and the UI shows the address the engine reports.

## Views

| View | Trust | Message channel to the browser | Loads | Milestone |
|---|---|---|---|---|
| UI views: the navigation bar, and the menu pane holding the rows | Level 1, ours | Yes, every message checked | The browser's own bundled pages only | Bar M1; pane M2; rows M3; folders M8 |
| Launcher view, one per row New made, until the user chooses | Level 1, ours | Yes, messages with no fields | The browser's own bundled page only | M4 |
| Terminal view, one per terminal page | Level 1, ours | Yes, to its own shell | The browser's own bundled page only | M2 |
| Content view, one per web page; up to two on screen, and hidden ones keep running | Level 3, untrusted, or level 2 if made while the trust switch is on (D106, D154) | None | Public sites over HTTPS; the local machine and local network over plain HTTP too | One shown M1; several M2; two on screen M3; trust switch M4 |

## Intended behaviour

### Launch and layout
- **Launch.** The browser opens to the empty view (D54): no row selected, nothing running, the address field ready with a hint. The same view shows whenever nothing is left to show. The trust switch starts untrusted (D154).
- **Layout.** The UI computes each view's rectangle from the window size, whether the pane is open, whether the downloads list is open, and the selected row and its divider, and resizes the views whenever any of these change.
- **Navigation bar.** The menu button, back, forward, reload/stop, the Downloads button and the address field, with the shield inside it at its left end; every button sits left of the address field (D131). It's always shown; a page that wants the whole screen uses full screen (D16, D66).
- **Keyboard shortcuts.** There are none yet; everything is done by clicking, including reaching the address field from a page (D38). Browsers and terminals each have a traditional set of shortcuts, and the sets overlap, with no obvious answer where they do. Which keys the browser takes and which go to the terminal needs a study of its own (G16), before any shortcut arrives in M5, with find in page, zoom and printing (D139).

### Pages and the navigator
- **Menu pane.** The menu button opens and closes it. When collapsed, it is fully hidden. It holds only the page navigator; there are no settings. There is no menu bar yet, so on macOS ⌘Q, ⌘C and ⌘V may do nothing (B40; native menus are M5).
- **Page navigator** (M3, D37–D45).
  - **Rows.** The navigator is a list of rows in the user's order. Each row holds one or two pages: web pages, terminals or launchers.
  - **Selection.** At most one row is selected and shown: one page full width, or two pages split 50/50 with a draggable divider. Left in the row is left on screen.
  - **Focus.** In a split, the view clicked last is focused. It gets the keys, and the other view is dimmed. The address bar shows the focused page. A typed URL navigates it, even a terminal, whose shell then ends (D42). Back, forward and reload act on it.
  - **Dragging.** A row's grip reorders the rows. Dropping a page's pill into a single-page row pairs it there, on the side where it's dropped. A pair's unpair button splits it into two rows, left first. (How pages leave a pair is reopened after the macOS check, D40.)
  - **Closing.** A pill's close button removes that page, and a row left empty disappears. A page that closes its own window (`window.close()`, as a sign-in window does) goes the same way (D113).
  - **New** adds a row at the end holding a launcher, and selects it (D118). (Where new rows go is reopened after the macOS check, D43; New and a Home button move to the bar in M5.)
  - **Hidden pages** keep running, as WebKit runs them (D30). A page gets its view when its row is first selected.
- **The launcher** (D118). Our own view in the new row, from which the user picks what the row becomes. Its Terminal button makes the row a terminal, with its own shell; there can be several. An address typed in the bar makes the row that page; the cursor starts in the address field, so typing needs no click. Files, links and addresses dropped on it open there (see Drops). Nothing turns a page into a terminal. A launcher row is saved as a page with no address, and comes back a launcher.
- **New pages from a page** (D126, D142). A left click does what the link or page asks: load in the same row, or open a new page as a new row right after its opener's, shown at once. A page opened by script, such as a sign-in window, is one of these, and keeps its opener: it shares the opener's site-data store (and on Linux its web process) and can hand back a result and close itself. Only a click opens a new page, WebKit's own rule (D20). The right-click menu is WebKit's own (on macOS its download items are ours; see Downloads); its Open Link in New Window makes a new row and goes to it. Opening a link in a row that waits unloaded is left for the shortcuts' background-open clicks (G16).
- **History.** Back, forward and reload use the engine's own history for each view. The browser keeps no history of its own (D50). Recording history while trusted is planned for M5 (G28).

### Addresses and requests
- **Left to the engine** (D20). Pages can't open `file:` or `data:` URLs, launch other apps, open pop-ups without a click, or load plain-HTTP parts on HTTPS pages. The browser adds no code for these.
- **HTTPS** (D9). Public sites need HTTPS. Plain HTTP is allowed to the local machine and the local network.
- **The local-network guard** (D20, D60, D133). A public page's own requests (images, scripts, fetches, frames, WebSockets) to the local machine or the local network are refused, by the engine's content rules, whatever the trust switch says. Going to a local page is allowed: a link, a redirect or a sign-in callback opens it as its own untrusted page. Local apps may reach the local network and public servers. Local addresses are judged by their form, so a public name pointing at a local address isn't caught (B4). A public page framed inside a local app is judged as part of that app, so it can reach the local network (B1, G17).
- **Addresses.** A typed `javascript:` URL is refused: a typed address never runs as code. A URL carrying credentials (`user:pass@host`) is refused, whether typed or reached from a page. In a typed address, credentials are looked for only before the host ends, that is, before the first `/`, `\`, `?` or `#`, so an `@` in a path, such as `youtube.com/@channel`, is part of the address. A typed `file:` URL opens the file. On macOS the page may read its own folder and everything below it, so it shows its own images, stylesheets and scripts (the Human, 2026-11-14); on Linux it reads what WebKitGTK allows a file page. A typed `data:` or `mailto:` URL opens, as other browsers allow (D20). An address typed without a scheme gets `http://` when its host is local, and `https://` otherwise (D78).
- **Full screen** (D66, D77). A page may go full screen only while it is shown and focused. On macOS, WebKit moves it into a window of its own and the main window is left as it was. On Linux, the main window goes full screen showing only the page. Leaving is the engine's: Esc, or the page's own exit; on Linux also `f` or `F`, even typed in a text field. The page then returns to its row and side. Nothing of ours is shown in full screen, so a page can draw a fake address bar (B20). The engine's notice is all there is: WebKitGTK shows "Press Esc to exit full screen" on Linux, and WebKit shows none on macOS (the Human, 2026-11-14: the engine's way is kept).
- **Permissions.** Pages' requests for the camera, the microphone, location and notifications are refused, with no prompt: by WebKitGTK on Linux, and on macOS likely not (B21, unchecked). Prompts instead of refusals are M6.
- **Trusted views** show only their bundled pages, refuse every navigation away from them, and ignore links, text and files dropped from outside (D7, D45), except the launcher, which takes a drop natively, so its page never sees it (D118).
- **Messages.** Each message from a trusted view is parsed and checked against the set of allowed messages before the browser acts on it. Unknown or malformed messages are dropped.
- **Address field.** Shows the URL the engine reports for the focused content view, with the registrable domain emphasized and the rest de-emphasized. When activated, it shows the whole URL as plain, editable text. It never shows anything the page supplies.
- **Notices.** A refused address, a refused drop on the launcher, a refused paste, or a shell that ended with an error gets a one-line notice in that view; the bar's notice sits in the address field until M5 moves notices out of it (D141). It stays until the user's next action there. A user action in the side pane also clears the bar's notice. A damaged navigator file, or the first failed save in a run, gets a notice in the pane.

### Trust and blocking
- **The trust switch** (D106, D154). Trust is one switch for the whole open web: untrusted (level 3) or trusted (level 2). Our own views are level 1, and nothing can be switched into it: trusting never gives a page a channel to the browser. The browser starts untrusted at every launch, and the switch is never stored. Each web page's view takes its rules from the switch once, when it is made; no trust change happens inside a living view.
- **The shield** (D130, D131, D154). Inside the address field at its left end: filled while blocking is on (untrusted), empty when trusted, with no colour. A click flips the switch. It never hides, is never greyed out, and has no hold, since it changes only when the user clicks it.
- **A flip ends every web page.** The pages on screen load again at once, from the address the navigator holds, under the new setting; every other row waits unloaded until it is selected. A pop-up goes with its opener. Our own views (the bar, the pane, launchers, terminals) and downloads under way are left as they are; on macOS a paused download can't be resumed after a flip (B50).
- **What trust governs** today is blocking only: an untrusted view is blocked, a trusted one isn't (D107). What else the switch is to govern (history, cookies, passwords) is G28.
- **Ad and tracker blocking** (D102, D103, D110). Every web view made while untrusted has EasyList's and EasyPrivacy's rules, alongside the local-network guard's, and WebKit enforces them; a view made while trusted has the guard's only.
  - **The lists** are downloaded from easylist.to by the browser itself, with the system's networking, in a session of its own that shares nothing with the web views (libsoup on Linux, Foundation's URL loading on macOS); a redirect to anything but HTTPS is refused. No copy is in the build: at a first launch they are downloaded at once, and pages load unblocked until the first set is ready; from then on every living untrusted page is blocked from its next request.
  - **Converting** is Brave's converter, taken into our code (`blocklist.md`), with its crashes fixed and known differences from Brave: `$badfilter` matches exactly (D117); filters that can match nothing, that name a site WebKit can't read, or that hold a NUL are skipped (D119, D120, D129), except that a bad exception name is dropped and its filter kept (D134); an empty pattern means any address (D125); `^` in the middle of a pattern is a separator (D146). What WebKit's rules can't block is measured in `docs/measurements-m4.md` (D102).
  - **Compiling** is WebKit's, in a short-lived helper process: the browser's own program, started with `--compile-block-lists` (D137). A new set is used only once WebKit has accepted it (D120): if the download fails, the helper crashes, hangs until quit, or exits without an answer, WebKit refuses the rules, or the lists give no rules or more than WebKit's 150,000, the set in force stays. An empty set is never handed to WebKit. Nothing is shown when that happens; the notice D145 asks for comes with M5's notices (D141).
  - **Staying current** (D103, D150, D153). The lists are checked at launch, on waking from sleep, and at every page load. A list is due once the expiry its header states ("Expires: 4 days") has passed since its last good check; one with no readable expiry is due at every trigger. A due list is asked for with a conditional request: "not changed" restarts its expiry; a changed list is compiled with the other list's text in force, and swapped into every living untrusted view, the new set added before the old is removed, so blocking never lapses. A failed check leaves the list due. One round runs at a time: a trigger during a round does nothing. Time passing alone is not a trigger (D57).
  - **Kept across relaunch** in the `block-lists` folder (see Storage), so the next launch blocks from its first page.
- **Lifecycle triggers** (D108, D115, D116). One place in main announces launch and waking from sleep, and features register checks with it; the block lists are the first. Registering runs nothing: a check runs at the next trigger. Waking comes from the system: logind's `PrepareForSleep` on the system bus, through `gio`, on Linux, accepted only from logind's own bus name; the workspace's wake notification on macOS. With no system bus on Linux, or once it is lost, no wake comes: the browser runs on with wake checks off, and launch checks still run. No timer.

### Pointer anchoring
- **What's under the pointer stays still** (D127, D132, D140). While the pointer rests over anything on a page, clickable or not, content added or resized above it scrolls the page by the same amount, so the thing stays where it was on screen. In a scrolling panel it stays still whichever scrolled: content changing inside the panel scrolls the panel, content changing above the panel scrolls the page. An embedded frame is one thing on its page. Content below moves nothing, and the user's own scrolling, typing and pointer movement simply happen.
- **The click guard** (D135, D140). A click lands only on what was under the pointer when it last stopped; if the page removed, replaced or wrapped that thing under a still pointer, the click is ignored. Any movement of the pointer, or the user's own scrolling, learns what's under it again. A page that has just loaded takes its first pointer report for the stop.
- **How.** A script of ours, `assets/content/anchoring.js`, runs from the start of every document in every content view, never in a trusted view: the click guard in every frame, the anchoring in the top-level frame. It runs in the engine's isolated world (a named WebKitGTK script world; a named `WKContentWorld` on macOS), so the page can't see or reach it, and it has no channel to the browser: it only reads the page's layout, scrolls it, and stops pointer events. This is the one exception to D7's "nothing of ours in a web page". A hostile page can still defeat it in one known way (B48). Pointer anchoring only over what you'd click, beside the engine's own scroll anchoring, is planned for M5 (D158, pending approval).

### Everyday features
- **Downloads** (D94, D101, D104).
  - **Where.** A download goes to the system's Downloads folder; with none set, or one that doesn't exist, to `~/Downloads`, made if need be (D112). It is named from the site's suggested name, numbered on a clash ("name (1).txt"). A name that isn't a plain file name (`.`, `..`, empty) is saved as `download` (D123), and one too long for the file system keeps its extension, the rest shortened at a whole character and marked with "…" (D136).
  - **The list.** The Downloads button never hides, and opens this run's downloads, newest first, below the bar's buttons; the bar's view is taller while it is open. Each shows its name, how much has arrived of how much, and whether it is running, paused, finished, failed or cancelled, as the engine reports it. A download can be cancelled on both systems, and paused and resumed on macOS; WebKitGTK has no resume. Kept in memory only: quitting clears it (D50). In M5 it becomes a small panel dropping from its button.
  - **Interrupted** (D128). A download that ends with fewer bytes than the site promised is never shown finished: on macOS it shows paused, with Resume, from WebKit's resume data; on Linux, failed. A cancelled download's partial file is left as WebKit leaves it (D113).
  - **The link menu on macOS** (D142, D160). WebKit's own Download Linked File, Download Image and Download Media do nothing on macOS without a private call, so they are ours, under WebKit's titles and in WebKit's places: choosing one has WebKit ask for its partner "Open … in New Window", and the browser downloads that request instead, judged by the request policy (D20) like a clicked link, with no new row. A download item without its partner is removed. Public calls only. On Linux the menu's download items are WebKit's own.
- **Dialogs** (D114, D152, D159). Alert, confirm, prompt and the HTTP sign-in box show as the engine shows them, with or without a click. On Linux WebKitGTK draws them inside the page's own view. On macOS, where WebKit leaves them to the app, the browser draws them inside the page's own view too: a panel of ours over the page, the page dimmed under it, headed by the host of the frame that asked ("This page" when it has none), made of AppKit's standard controls. A hidden row's dialog stays with its page, unseen until the row is shown; the rest of the browser stays usable. The panel keeps the keys, presses, drops and force clicks it doesn't use from the page; the page may still see the pointer move under it, through WebKit's own tracking. A page's dialog ends when a navigation starts in its view, a new page commits, or its web process ends, but not when a load fails; a sign-in box ends with its load (another navigation's start, a failure, the commit, or the process ending). An ended dialog is answered as cancelled, once. A sign-in's password is kept by WebKit in the view's store, in memory, until the view goes (D152; G28).
- **Clipboard** (D95, D122). Copy and paste work between pages, the terminal and the operating system. A page writes to the clipboard only during the user's own action (a click or a key press, the engine's user activation), and reads it only when the user pastes. On macOS, until M5's menus, copying and pasting are by the right-click menu (B40).
- **Uploads** (D100). A page's file input opens the operating system's file picker, the engine's own, and only the chosen files reach the page.
- **Dragging out** (D99). Text, links and images dragged out of a page reach other programs as the engine offers them.
- **Drops.**
  - **On a loaded page** (D97, D144). A drop works only on an element of the page that takes it; anywhere else nothing happens and the page stays: the navigation WebKit would make to exactly the dropped address is refused, once. On Linux WebKitGTK never gives a page a dropped file, so a page gets dropped files on macOS only (D143). On macOS only a dropped file is caught, not a dropped link (wry gives only file paths).
  - **On the launcher** (D118, D143, D147). A file, a link or an address dropped on it opens there, a folder as WebKit shows it; with several, the first opens in the launcher's row and each other in a new row after it. A `file:`, `data:` or `blob:` link dragged from one of our web pages is refused (on Linux; macOS can't tell where a drag came from).
  - **Either half of a pair** takes drops, through the dimming (D148). The pane accepts drags that start inside it (D45). Drops onto the terminal are ignored (G20, M7).

### Storage
- **Site data.** Every page has its own site-data store, in memory only (D46), except a page opened by another page, which shares its opener's (D126). Nothing a page stores reaches the disk. Trusted views use a separate store that is never written to disk. Logins don't survive a restart or a closed page. Until M6, the browser saves and fills no passwords (D51). The `site-data` folder left by M2 builds is deleted at launch (D65).
- **Own files.** They live in the folder `MAKO_DATA_DIR` names, or else in `org.makobrowser.mako` in Application Support on macOS (the bundle identifier: a plain `Mako` could be another product's) and in `~/.local/share/mako-browser` on Linux, and are not encrypted. A default folder from before the name, `untitled-browser`, is moved to the new one once at launch, if the new one isn't there yet; if the move fails, the old folder is used and the pane says so. The local-network rules compiled under the old identifier are then removed:
  - `navigator.toml`, the rows and pages in the user's order (D44). A navigator file it can't read, or one whose ids are out of range (D79), is kept beside it as `navigator.toml.damaged-…` and the browser starts empty (D31).
  - on Linux `content-rules`, the compiled local-network rules (on macOS WebKit keeps them);
  - `block-lists`: `installed.toml`, naming the set of block rules in force and its rule count; `lists-<set>`, the lists' texts that set was built from, with `checks.toml`, each list's validators, last good check and stated expiry; and on Linux the compiled sets (on macOS WebKit keeps them). A new set gets a new number, so a crash while compiling can't damage the set in force.

  Trust isn't stored (D154).
- **When the navigator is saved:**
  - right after a user action that changes it;
  - when a navigation the user started commits;
  - at quit;
  - on a termination signal (SIGTERM, SIGINT or SIGHUP): on Linux from the first line of `main`; on macOS from the moment its signal sources are registered, an instant later, a signal in that instant being ignored (D58).
  
  A page's own title or address change is held in memory until the next save.

### The terminal
- **Terminal.** The user's default shell runs in a pseudo-terminal (portable-pty) and is drawn with xterm.js.
  - **Pastes.** A paste never runs anything. One containing a line break, or hidden, look-alike or control characters (other than tab), is refused with a notice (D11, D36).
  - **Drops.** Drops from outside are ignored. Accepting them, checked like pastes, is gate G20 (M7).
  - **Closing.** Closing a terminal behaves like closing a desktop terminal window: everything attached to it is hung up, and deliberately detached programs keep running (D53). A shell that ends by itself closes its page, a shell that ended with an error gets a one-line notice, and an ended shell isn't replaced automatically.

## Source and build

- **Four parts** (D62). `src/main.md`, `src/ui.md`, `src/viewer.md` with the block lists' converter in `src/blocklist.md`, and the wrapper as `src/wrapper/mod.md`, `linux.md`, `macos.md` and `unix.md`. `src/lib.md` is the library's root and `src/testlog.md` the test log. The UI and the viewer have their unit tests in `ui.tests.md`, `viewer.tests.md` and `blocklist.tests.md`; main has unit tests of its lifecycle triggers, of when a list is due and of moving the data folder from before the name in `main.tests.md` (D116), and the rest of main and the wrapper are tested through the integration suite.
- **The converter's licence** (D110). `src/blocklist.md`, and its tangled form, stay under the MPL-2.0, file by file, which is why the converter is a module of its own. How the project's own licence and the MPL files go together is G25.
- **Literate source** (D52, D63). Every Rust module is a Markdown file. `build.rs` runs the tangler (`tangle/tangle.rs`), which joins each file's ```` ```rust ```` blocks into a git-ignored `tangled/` folder; line N of the generated file is line N of the Markdown. Every block is one complete item, or a few closely related ones read under one reason, so each document puts its blocks in reading order. Long functions are split into named subfunctions, one block each. Every test says what it proves and what breakage would make it fail. A `.tests.md` file is compiled only for tests, never into the browser users get. The files that stay `.rs` are `build.rs`, `tangle/tangle.rs`, the two crate roots in `src/roots/`, the test crates in `tests/`, and the two examples in `examples/`, a drag source and a drop target in another program, both for the integration tests.
- **Guarding against honest mistakes** in the Markdown (D61). This doesn't cover deliberate evasion.
  - **The tangler** refuses doc comments in code, code meant only for tests in a module, symlinked tests files, and near-miss `rust` labels.
  - **A test** checks every real source with pulldown-cmark (a test-only dependency), under CommonMark and GFM. The code the parser shows as Rust must be exactly the code the tangler compiles, with no HTML.
- **Checks of the source.** `tests/complete_items.rs` holds every block to D63; `tests/no_bridge.rs` fails if a content view gains a bridge; `tests/no_timers.rs` fails if the shipped browser waits on a clock (reading the steady clock to compare two moments is allowed, D138). `tests/mutants.sh` runs cargo-mutants on the tangled code: the library under its unit tests, or main and the Linux wrapper under chosen integration scenarios. A caught mutant counts as showing a check can fail (D74). `tests/blocklists.sh` compares the converter's rules for today's lists with Brave's, and `tests/measure/` re-runs the M4 measurements.
- **No timers in our own code.** The shipped browser waits only on events. Vendored third-party code, such as xterm.js, is left as it is.
- **Test hooks.** The environment variables the integration tests drive the browser with (`MAKO_TEST_*`, among them the stand-in for easylist.to and the lists' clock, `MAKO_EXIT_AFTER_MS`, `MAKO_START_URL`) exist only in builds with the Cargo feature `test-hooks`. Their timers exist only there too, as do the terminal's `screen()` probe, the event log (`MAKO_TEST_LOG`), the wrapper's `wake_at`, and WebKitGTK's fake camera and microphone (`MAKO_TEST_MOCK_CAPTURE`, Linux only, D75). `MAKO_DATA_DIR` is a real setting, and the compile helper is in every build.

## Components

| Component | Role |
|---|---|
| Rust | Application language |
| wry | Embeds the engine's views: navigation hooks, new-window hooks, download hooks, drag and drop, storage, per-view message channels |
| tao | Window, keyboard events |
| WKWebView (macOS; 13 or later from M5, D155) / WebKitGTK 2.40 or later (Linux, D68) / WebView2 (Windows, not built) | Engine, provided and patched by the operating system; also compiles and enforces the content rules |
| objc2, objc2-foundation, objc2-web-kit, objc2-app-kit, block2 (macOS) | The WebKit and AppKit calls wry doesn't make: the front piece in front of wry's delegates (D124), content rules, downloads, dialogs, the link menu, list downloads with Foundation's URL loading, and the wake notification |
| dispatch2 (macOS) | Termination signals (D69) |
| gtk, webkit2gtk (Linux) | The view container and the WebKitGTK calls wry doesn't make; `gio`, through gtk, hears logind's wake (D108) |
| soup3 (Linux) | Downloads the block lists (libsoup, already in the tree through WebKitGTK) |
| Brave's adblock-rust 0.13.5 converter, taken into `src/blocklist.md` (MPL-2.0, D110) | Converts EasyList and EasyPrivacy to WebKit's content rules; not a package |
| idna | The converter's punycode site names, already in the tree through `url` |
| dirs | The system's Downloads folder and data folder |
| portable-pty | Runs each shell in a pseudo-terminal |
| xterm.js | Draws each terminal inside its view |
| psl | The public suffix list, for the emphasized domain (D35) |
| toml | `navigator.toml` (D28) and the block lists' records |
| HTML / CSS | Navigation bar, menu pane, launcher, notices |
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
  end
  subgraph Wrapper
    wrap["View building and platform code, termination signals: Linux, macOS<br/>M1"]
    unix["The terminal's master side (unix.md)<br/>M2"]
    full["Full screen, each engine's way<br/>Simplify"]
    popview["New pages' views, built on their opener<br/>M4"]
    downloads["Downloads: the folder, names, following each, pause and resume<br/>M4"]
    dialogs["macOS dialogs drawn in the page's view<br/>M4"]
    menu["macOS link menu's download items<br/>M4"]
    fetch["Downloading a file with the system's networking<br/>M4"]
    wake["The system's word of waking: logind, NSWorkspace<br/>M4"]
    windows["Windows (WebView2)<br/>M10"]
  end
  subgraph UI
    layout["Layout and divider<br/>M1"]
    ipc["Message checking<br/>M1"]
    chrome["Navigation bar: address field, notices<br/>M1"]
    pane["Menu pane<br/>M2"]
    nav["Page navigator and navigator.toml<br/>M2"]
    rows["Rows, split view, focus, empty view<br/>M3"]
    launcher["The launcher<br/>M4"]
    dlist["Downloads button and list<br/>M4"]
    shield["The shield<br/>M4"]
    keys["Keyboard shortcuts; find in page, zoom, printing<br/>M5"]
    icons["Favicons in pills<br/>M5"]
    menus["Native menus (muda)<br/>M5"]
    barnew["New and Home on the bar<br/>M5"]
    field["Notices out of the address field; a link dropped on it opens<br/>M5"]
    dpanel["The downloads list as a small panel<br/>M5"]
    trustdata["Trusted mode's cookies and history (G28)<br/>M5"]
    prompts["Permission prompts<br/>M6"]
    folders["Folder management<br/>M8"]
    rearrange["Leaving a pair by dragging; where new rows go<br/>M8"]
    queue["The queue<br/>M8"]
    search["Local search<br/>M9"]
  end
  subgraph Viewer
    content1["Content view and its store<br/>M1; a store per page M3"]
    guard["Local-network guard, content rules and address checks<br/>M1"]
    pty["Shell bridge (portable-pty)<br/>M2"]
    paste["Paste guard<br/>M2"]
    term["Terminal view (xterm.js)<br/>M2"]
    convert["Block-list converter (Brave's)<br/>M4"]
    anchor["Pointer anchoring and the click guard<br/>M4"]
    clip["Clipboard, uploads, dragging out: the engine's<br/>M4"]
    drops["Drops onto pages and the launcher<br/>M4"]
    anchor5["Pointer anchoring over what you'd click, beside the engine's<br/>M5"]
    secrets["Secrets manager (D48)<br/>M6"]
    termdrops["Drops onto the terminal; the middle-click guard; better pastes; terminal links<br/>M7"]
    markdown["Markdown files; what local file pages may reach<br/>M9"]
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
  nav --> rows
  layout --> rows
  rows --> folders
  rows --> rearrange
  rows --> queue
  content1 --> popview
  rows --> popview
  wrap --> downloads
  content1 --> downloads
  downloads --> dlist
  chrome --> dlist
  downloads --> menu
  guard --> menu
  content1 --> dialogs
  rows --> launcher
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
  rows --> trust
  chrome --> shield
  trust --> shield
  core --> keys
  rows --> keys
  rows --> icons
  core --> menus
  chrome --> barnew
  launcher --> barnew
  chrome --> field
  dlist --> dpanel
  trust --> trustdata
  content1 --> trustdata
  anchor --> anchor5
  chrome --> prompts
  content1 --> prompts
  content1 --> secrets
  term --> termdrops
  paste --> termdrops
  content1 --> markdown
  chrome --> search
  wrap --> windows
```

## Built map

M1, M2, M3, Simplify and M4 are earned on Linux. On macOS the browser builds, passes its unit tests, and has been through the manual checklist, with the gaps `HOW.md` lists; whether the milestones are earned there is `HOW.md`'s to record. The built nodes are these:

```mermaid
flowchart TD
  subgraph Main
    core["Event loop: window, keys (tao)<br/>M1"]
    lifecycle["Lifecycle triggers: launch, waking<br/>M4"]
    lists["Block lists: checking, downloading, the compile helper, the set kept<br/>M4"]
    trust["The trust switch: views made by it, a flip ends every web page<br/>M4"]
  end
  subgraph Wrapper
    wrap["View building and platform code, termination signals: Linux, macOS<br/>M1"]
    unix["The terminal's master side (unix.md)<br/>M2"]
    full["Full screen, each engine's way<br/>Simplify"]
    popview["New pages' views, built on their opener<br/>M4"]
    downloads["Downloads: the folder, names, following each, pause and resume<br/>M4"]
    dialogs["macOS dialogs drawn in the page's view<br/>M4"]
    menu["macOS link menu's download items<br/>M4"]
    fetch["Downloading a file with the system's networking<br/>M4"]
    wake["The system's word of waking: logind, NSWorkspace<br/>M4"]
  end
  subgraph UI
    layout["Layout and divider<br/>M1"]
    ipc["Message checking<br/>M1"]
    chrome["Navigation bar: address field, notices<br/>M1"]
    pane["Menu pane<br/>M2"]
    nav["Page navigator and navigator.toml<br/>M2"]
    rows["Rows, split view, focus, empty view<br/>M3"]
    launcher["The launcher<br/>M4"]
    dlist["Downloads button and list<br/>M4"]
    shield["The shield<br/>M4"]
  end
  subgraph Viewer
    content1["Content view and its store<br/>M1; a store per page M3"]
    guard["Local-network guard, content rules and address checks<br/>M1"]
    pty["Shell bridge (portable-pty)<br/>M2"]
    paste["Paste guard<br/>M2"]
    term["Terminal view (xterm.js)<br/>M2"]
    convert["Block-list converter (Brave's)<br/>M4"]
    anchor["Pointer anchoring and the click guard<br/>M4"]
    clip["Clipboard, uploads, dragging out: the engine's<br/>M4"]
    drops["Drops onto pages and the launcher<br/>M4"]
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
  nav --> rows
  layout --> rows
  content1 --> popview
  rows --> popview
  wrap --> downloads
  content1 --> downloads
  downloads --> dlist
  chrome --> dlist
  downloads --> menu
  guard --> menu
  content1 --> dialogs
  rows --> launcher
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
  rows --> trust
  chrome --> shield
  trust --> shield
```

Every built node and edge appears in the intended map.

## v1

v1 is the version ready for public release: Working (M3) plus M4–M9. The everyday features every browser has come first, so they're designed into the window together (M4 wrapper side, M5 UI side, M6 viewer side). Then the niche, the reasons this browser exists, split by the part of the code each touches most:
- **M7, the terminal:** drops onto it, a guarded middle-click route into it, better pastes, and opening a terminal's link in a page.
- **M8, the navigator:** folders, leaving a pair by dragging a pill out, where new rows go, and the queue.
- **M9, local content:** Markdown files, what local file pages may reach, and local search.

M10 (what the window research doesn't fold into M4, and Windows) is not part of v1 (the Human, 2026-11-14). The niche milestones' plan is written when M4–M6 are done.

## Beyond v1

These are not mapped and not assigned to a milestone:

- Settings, each approved case by case (D22).
- A branching history (D50).

Excluded from v1 by decision:
- tabs (D5);
- extensions (D6);
- sync and accounts (D15);
- a collapsible navigation bar (D16);
- a second chrome layout (D157).
