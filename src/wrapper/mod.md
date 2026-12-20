# Wrapper: building the views, and the platform boundary

This is the wrapper part of the browser (`WHAT.md`, "The four parts"): it
talks to wry and the engine. It builds each view with its settings, and
holds everything that differs by platform behind one boundary. This shared
document holds the boundary and the building of the web views; `linux.md`
and `macos.md` hold each platform's code. Its view-building sections were
`views.md` before the code was put in four parts (D62).

## The platform boundary

The browser embeds the operating system's own WebKit through tao (windows)
and wry (web views). wry hides most of the differences between platforms,
but not all of them. Everything the browser needs that wry doesn't give it
the same way everywhere lives behind this boundary, in one module per
platform (D49). Each platform's document takes these in this order:

- the **container** the views are placed in, how a view is moved and
  sized inside it, how the views over the pages are put over the others
  (`raise`), the active viewer's outline (D176), and the dividers
  between a row's pages;
- **building a content view**, with the engine's report of the main
  frame's failed load (`LoadFailed`), a new page's view built for the page
  that opened it (`created`), and the anchoring script in the engine's
  isolated world (D127);
- **the saved store** trusted pages share (D167): the engine's own
  website-data store, saved (`SavedContext`, made by `saved_context`), and
  clearing its cookies or its cache; and, in a test-hooks build, an
  untrusted page's own store's end (`on_store_freed`);
- which view was **clicked**, keeping the **focus** on one view, and
  refusing **drags** from outside a trusted view, or taking them natively
  on the launcher, and watching **drops** on a page (D97, D144) as the view
  is built;
- the **content rules**: compiling the local-network guard's
  content-blocking rules (see `viewer.md`) and attaching them to a
  content view; compiling the block lists' rules into a store, loading
  them from it, and attaching them to a content view as it is made, while
  the browser is untrusted, and swapping a newer set into a living view
  (D154);
- **engine settings** wry doesn't expose, which harden a content view;
- a page **closing its window** (`window.close()`), reported so that the
  page goes with it (D113);
- a page going **full screen** (only the shown, focused page, D20) and
  leaving it, the engine's own way (D66);
- following a view's **address and history**;
- a page's **icon** (D170): the engine's own, fetched as the page's
  images are, with its block lists and its trust's store, reported as a
  PNG whenever it changes (`watch_icon`, with `IconWatch` and `Icons`):
  on Linux WebKitGTK's favicon database, kept in the saved store's folder
  for trusted pages and in memory only for untrusted ones; on macOS,
  where WebKit fetches no icon by itself, a hidden view that loads the
  icon as an image and whose snapshot is the icon (D170's B3);
- **downloads**: following each one the engine makes, for the downloads
  list, and cancelling, pausing and resuming one where the engine can
  (D94, D101);
- a page's **dialogs** (alert, confirm, prompt, the HTTP sign-in box),
  drawn by the browser inside the page's view, in place of the engine's
  (D152; on Linux, Q20), given the keyboard in the page's place (`focus`), and ended,
  answered as cancelled, when the user navigates the page
  (`end_page_dialogs`, D159); and the browser's own question about a
  Markdown file's unsaved edits, in the same box over a Markdown page's
  view (`watch_questions`, `ask_unsaved`; W5 task 4);
- **downloading** a file with the system's own networking (the block
  lists, D103);
- **stopping a load**, and, in a test-hooks build, waking the event loop at
  a deadline and giving a content view fake capture devices;
- **termination signals** (SIGTERM, SIGINT, SIGHUP), turned into a call the
  event loop hears about, so the browser can save and exit cleanly;
- **waking from sleep**, the system's word for it turned into a call the
  event loop hears about, for the lifecycle triggers (D108).
- **find, zoom and printing** (D139), the engine's own: a page's find
  (`Finder`, with its `new`, `search`, `step`, `end` and
  `selected_text`) and the print dialog (`print`, and on the Mac
  `printing`, whether a print sheet is up); the zoom is wry's
  own (`WebView::zoom`), the same on both;
- the **Settings window** (D198, a window of its own since the Human's
  ruling of 2026-11-25, as Safari's): a second top-level window, of tao's,
  holding one view that fills it (`ViewWindow`), on Linux kept over the
  browser's window as GNOME's preferences windows are (transient for
  it), and on macOS a window of its own, as Safari's Settings; and the
  system's folder chooser over it (`ViewWindow::choose_folder`).
- the **appearance** (M6 T34): light, dark or the system's, set for the
  whole application, its windows and every view in them
  (`set_appearance`): GTK's `gtk-application-prefer-dark-theme` on
  Linux, the application's `NSAppearance` on macOS.
- the **installed monospace fonts**, for the terminal's Font
  setting (`monospace_families`): pango's monospace families on Linux,
  `NSFontManager`'s fixed-pitch fonts on macOS.
- the **browser's keys** (D166): on Linux read by the container itself,
  ahead of the page for the keys a page may not take, and after it for
  the others, by what has GTK's focus (`on_command`, `mark_keyboard`); on
  macOS the menu bar's;
- the **menu bar**: on macOS an app menu (About, Quit) and an Edit menu,
  AppKit's own items, so the standard ⌘ keys work in every view (B40),
  and the browser's commands in File, View, History and Window (D180),
  greyed where they don't apply (`show`); on Linux none: its menu is the
  bar's ☰ button's, drawn by the popup view (D180, `main.md`, "The
  popup"). The Mac's ☰ button opens the Settings window instead
  (`ui::MenuButton`).

On Linux (`linux.md`) the engine is WebKitGTK; on macOS (`macos.md`) it is
WKWebView. Windows is designed for but not built (D49): a Windows module
using WebView2 would be a third file here offering the same items, so that
no shared code has to change. There is no Windows branch yet, so the browser
itself doesn't compile for Windows. This module is declared in `main.rs`,
not in the library (`lib.rs`). The library still holds Unix-only code (the
terminal's master side, `unix.md`), so neither crate compiles for Windows
yet. One file in this folder is not part of this module: `unix.md`, the terminal's master side, is platform code the
library's viewer is built on, so it is compiled into the library as
`viewer::unix` (`viewer.md` declares it), not into the binary; the library
can't depend on the binary, and so its tests run as unit tests.

Both modules offer the same items, in the order above: `Container` (with
its `build`, `outline`, `arranging`, `add_divider`, `set_focusable`, `on_command`,
`mark_keyboard`, `watch_full_screen` and `choose_file`), `place`, `raise`, `raise_dialogs`, `Divider`
(with its `place`), `build_content`, `created`, `on_click`, `watch_menus`, `on_dialog`, `guard_drags`, `take_drops`, `LOADS_FOLDERS`, `behind_in_folder`,
`SavedContext` (with its `wry` and `clear`), `saved_context`, `forget_kept_icons`, `on_store_freed`,
`Finder` and `print`, `ContentRules` (with its `add_to` and `remove_from`), `RuleStore`, `rule_store`, `compile_content_rules`,
`load_content_rules`, `load_content_rules_later`, `forget_content_rules`,
`content_rule_identifiers`,
`harden_content_view`, `no_scripts`, `respond_from_thread`,
`forget_sign_ins`, `DOWNLOAD_HOOKS_ON_CONTEXT`,
`on_close` and `CloseWatch`, `on_process_ended`,
`FullScreenWatch`, `FULL_SCREEN_OWN_WINDOW`,
`in_own_full_screen_window`,
`install_url_watch` and
`UrlWatch`, `current_url`, `navigation_asked`, `load_url`, `read_background`, `Icons` (with its `new`), `IconWatch`,
`watch_icon`, `Downloads` (with its `new`,
`cancel`, `pause` and `resume`), `download_hooks`, `CAN_PAUSE`, `is_loading`, `focus`, `has_keyboard`, `end_page_dialogs`,
`watch_questions`, `ask_unsaved`, `fetch`, `stop`, only when the `test-hooks` feature is on `wake_at`
and `mock_capture`, and
`catch_termination` (with its `Termination`), `set_appearance`,
`system_appearance_changed` and `appearance_is_dark`, `monospace_families`, `watch_wake`, `menu_bar`
(with its `MenuBar` and its `show`), and `ViewWindow` (with its `new`,
`build`, `window`, `show` and `choose_folder`). Where a platform can't do
what an item asks, the item does less, and its file says so. What the
platforms report back of full screen, `FullScreen`, is the same on both,
so it is defined once, below, and so are `Takes`, `Drops` and `Carried`, what a
view that takes drops from outside is given, `LoadFailed`, what each
reports of a page's failed load, and `SavedStore` and `WebData`, the saved
store as the rest of the browser sees it and what can be cleared of it.

Both platforms compile the content rules by handing them to WebKit and
waiting for its answer. The browser shows no web content before the rules
are in place (`main.rs` exits if they don't compile), so the launch waits
for that answer, however long it takes: the wait is woken by WebKit's
callback, with no clock and no time limit (D57). The block lists' rules
are compiled the same way, but in a helper process (D137, `main.md`,
"Block lists"), which can wait; the browser itself only waits at launch,
for loading the rules it kept, and otherwise takes WebKit's answer as it
comes (`load_content_rules_later`).

### Choosing the platform

Exactly one platform module is compiled, chosen by the target operating
system, and its items are re-exported, so the rest of the browser writes
`wrapper::place` and never names a platform. The files these declarations
load are `linux.rs` and `macos.rs` beside this module's own generated file,
in `tangled/wrapper/`, which `build.rs` tangles from `linux.md` and
`macos.md`.

```rust
#[cfg(target_os = "linux")]
mod linux;
#[cfg(target_os = "linux")]
pub use linux::*;

#[cfg(target_os = "macos")]
mod macos;
#[cfg(target_os = "macos")]
pub use macos::*;
```

### The block lists' size

`MAX_LIST_BYTES` caps each block list's download, on both platforms
(`fetch`): 32 MiB. Today's EasyList and EasyPrivacy are about 2 to 3 MiB
each, so the cap leaves room for the lists to grow more than tenfold,
while a server that sends without end (or a hostile one in its place)
can't make the browser hold more than that; the converter and WebKit's
compiler then see at most that much too.

```rust
pub const MAX_LIST_BYTES: usize = 32 * 1024 * 1024;
```

### Checking a list again

A list is checked again with a conditional request (D103): `fetch` sends
back the validators the server gave with the list's last download, its
`ETag` as `If-None-Match` and its `Last-Modified` as `If-Modified-Since`,
each only if the server gave it, and nothing at a first download. Both
platforms send them as they are, and read them from a 200 as they are.

```rust
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Validators {
    pub etag: Option<String>,
    pub last_modified: Option<String>,
}
```

What a download that didn't fail gives: a changed list, its body and the
validators the server gave with it (200), or the server's word that the
list is as it was (304 Not Modified), with no body.

```rust
#[derive(Debug)]
pub enum Fetched {
    Changed { body: Vec<u8>, validators: Validators },
    Unchanged,
}
```

### What the platforms report

`FullScreen` is what `main.rs` hears of full screen: a page entering it,
leaving it, and, on macOS only, a page's request first seen (`Asked`) and
a refused page's view put back by WebKit (`Refused`), both under "Full
screen" in `macos.md`.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FullScreen {
    #[allow(dead_code)]
    Asked,
    Entered,
    Left,
    #[allow(dead_code)]
    Refused,
}
```

`LoadFailed` is what a platform reports of a page's main-frame load that
failed (`build_content`): the address that failed, the engine's error as
it gave it (its domain, as text, its code and its message), whether the
error carries the server's trust that failed (`peer_trust`: macOS's
`NSURLErrorFailingURLPeerTrustErrorKey`, which tells a refused
certificate within a generic TLS failure, F10; always false on Linux,
whose TLS error's code says it), and whether
the load failed before it committed, while the page shown is still the
old one. A failure before the commit is the one an error page is shown
for (D174); one after it leaves the page that committed.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LoadFailed {
    pub url: String,
    pub domain: String,
    pub code: i64,
    pub message: String,
    pub peer_trust: bool,
    pub before_commit: bool,
}
```

`Drops` is called with what a drag from outside dropped on a view that
takes drops (the launcher, D118, D143; the bar, M5 T12; a terminal, D221) carried
(`Carried`), as the platform's native drop gave it, never the page: each
address it dropped (`file:` URLs for files and folders, and links), in the
source's order, or the text it dropped as one item, and which of the two
it is (`text`, which only a terminal reads); and whether the drag
came from one of the browser's own views, which is a web page dragging a
link (D147). Nothing in it is checked yet. It returns whether the view
took the drop, which the drag's source is told. These views take anything
that offers addresses or text, so the cursor shows a drop would be taken
for any such drag, a file's included (M5 Q10, the Human, which ended
Q18's refusal of a file dragged over the bar).

`Takes` is what such a view is given: `take`, its `Drops`, and `over`,
called with `true` when a drag it would take comes over the view and
with `false` when that drag leaves it or is dropped, so the view can show
that a drop would be taken (the launcher's drop card, W4) though its page
never sees the drag. `over` may be called with the same value twice.

```rust
pub struct Carried {
    pub items: Vec<String>,
    pub text: bool,
    pub from_view: bool,
}

pub type Drops = Rc<dyn Fn(Carried) -> bool>;
```

`WebFileLink` is a web page's `file:` link the user clicked, as the
anchoring script reports it through `makoGuard` on both systems:
`W`, then, each after a tab, the page's origin as its script saw it
(`self.origin`, `null` when sandboxed), the page's address without its
fragment, `1` if the link names another window or `0`, how it was
clicked, and the link's address, last, so it may hold tabs of its own.
How it was clicked is the button, `p` for the primary one, `m` for the
middle one or `k` for a key (Return on a focused link), then the
modifiers held, `c` for Ctrl and `m` for ⌘, each at most once and in
that order (`ui::Button`, `ui::Mods`). `web_file_link` reads that form
and nothing else, for both systems' handlers. Each handler first checks
where a report came from, with what its engine shows it: on macOS, the
main frame of a view showing an `http:` or `https:` page (WebKit names
the frame); on Linux, a view whose page shown is an `http:` or `https:`
page that the report names (`linux.md`, `web_report_heard`), since
WebKitGTK doesn't name the frame. The page shown is the address of the
last commit, or a change to it since that the check takes: one with the
view not loading (`pushState`, a fragment, Back or Forward within the
page asked while it isn't loading, a failed load's address going back), or one while the page still
loads with no navigation marked (`pushState` during its load); never
the address of a navigation that hasn't committed (`linux.md`,
`ShownAddress`, with its limit). What it holds is judged by main,
against the page it has committed.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WebFileLink {
    pub url: String,
    pub origin: String,
    pub page: String,
    pub new_lane: bool,
    pub button: mako::ui::Button,
    pub mods: mako::ui::Mods,
}

pub fn web_file_link(message: &str) -> Option<WebFileLink> {
    let mut parts = message.strip_prefix("W\t")?.splitn(5, '\t');
    let (origin, page, lane, how, url) = (parts.next()?, parts.next()?, parts.next()?, parts.next()?, parts.next()?);
    let new_lane = match lane {
        "0" => false,
        "1" => true,
        _ => return None,
    };
    let (button, held) = match how.split_at_checked(1)? {
        ("p", held) => (mako::ui::Button::Left, held),
        ("m", held) => (mako::ui::Button::Middle, held),
        ("k", held) => (mako::ui::Button::Keyboard, held),
        _ => return None,
    };
    let held = held.strip_prefix('c').map_or((false, held), |rest| (true, rest));
    let mods = match held {
        (ctrl, "") => mako::ui::Mods { ctrl, ..Default::default() },
        (ctrl, "m") => mako::ui::Mods { ctrl, command: true, ..Default::default() },
        _ => return None,
    };
    Some(WebFileLink { url: url.to_string(), origin: origin.to_string(), page: page.to_string(), new_lane, button, mods })
}
```

```rust
#[derive(Clone)]
pub struct Takes {
    pub take: Drops,
    pub over: Rc<dyn Fn(bool)>,
}
```

## Events

Every view and shell reports to `main.md`'s event loop as an `AppEvent`,
sent through tao's proxy. They are defined here, beside the views that send
them, so the wrapper never names anything of `main`'s. An event from a
page's view or shell carries its view key (under "View keys").

The bar's messages are `Chrome`, the pane's `Pane` (and `PaneRefused`, a
numbered message of its that didn't parse, by its number:
`ui::refused_pane_seq`), the suggestion list's `Suggest` (D216), the Settings window's `Settings` (D198), the popup's `Popup` (the ☰ menu and the
panels it opens, D180) and the end of its web process `PopupEnded`, the find bar's `Find` (D139), a press in the
find bar `FindPressed`, a press in the bar `BarPressed`, a press in the pane `PaneClicked`, the right pane's
(notices and downloads) `Notices` and a press in it `NoticesPressed`, and what a drag from
outside dropped on the bar is `BarDropped`: the one item the bar took
(`bar_drops`, below), a file's address included (M5 Q10), unchecked, and
whether it came from one of our views (D147; M5 T12).

Besides the views' own, eight events come from outside them: `Divider`, sent on every
motion of a drag of a divider, with the divider's place among the row's
dividers (0 the leftmost) and the pointer's x in the window;
`DividerPressed`, a press on a divider, which closes the popup and the
suggestion list;
`Download`, what the engine reports of a download, by the number
`Downloads` gave it (`ui::DownloadEvent`), which is not a view's event
because a download outlives the page that started it;
`Card`, a validated message from the placeholder card at a place in the
content area (`build_card`, below), by its place;
`Born`, sent when a page has opened a new page and its view has been built
(`build_content_view`, below), for main to give it a row;
`Command`, one of the browser's commands (`ui::Command`, D166), from its
key (Linux: the container's keys, `linux.md`, "The keys") or its menu
item (the Mac: `macos.md`, "The menu bar");
`FolderChosen`, the system's folder chooser answered (`ViewWindow::choose_folder`,
for the settings' Downloads folder, D180): the folder chosen, a place
with no local path, or a cancel (`ui::FolderChoice`);
`Quit`, sent when the operating system asks the browser to end (a
termination signal; see "The program" in `main.md`); `Wake`, sent when
the system has woken from sleep (`watch_wake`; see "Lifecycle triggers" in
`main.md`); and `Lists`, the block lists' progress (`ListsEvent`, below).
A test-hooks build
has one more, `Step`: a step of the tests' live script (`main.md`, "Live
steps"), a target and its message; a plain build has no such event.

```rust
#[derive(Debug)]
pub enum AppEvent {
    Chrome(ChromeMessage),
    Pane(PaneMessage, Option<u64>),
    PaneRefused(u64),
    Suggest(ui::SuggestMessage),
    Settings(SettingsMessage),
    Popup(PopupMessage),
    PopupEnded,
    Find(FindMessage),
    FindPressed,
    BarPressed,
    PaneClicked,
    Notices(NoticesMessage),
    NoticesPressed,
    DividerPressed,
    BarDropped { item: String, from_view: bool },
    View { key: ViewKey, event: ViewEvent },
    Divider(usize, f64),
    Download { id: u64, event: DownloadEvent },
    Card(usize, ui::CardMessage),
    Born,
    Command(ui::Command),
    FolderChosen(ui::FolderChoice),
    Quit,
    Wake,
    Lists(ListsEvent),
    #[cfg(feature = "test-hooks")]
    Step(String, serde_json::Value),
}
```

The block lists' progress (`main.md`, "Block lists"), each step a
callback or a thread reports:

- `Fetched`: one list's download ended, with what it gave (`Fetched`,
  above) or what went wrong; `list` is which list it is.
- `HelperEnded`: the compile helper with process id `pid` has ended and
  been reaped, with its exit status (none if waiting for it failed) and
  what it wrote on its standard output; `set` is the number of the rule
  set it was compiling.
- `Loaded`: WebKit has answered the browser's requests to load each
  compiled rule list of a set from the store; the answers wait in the
  browser's own slots for them, since a compiled filter can't be sent
  between threads.
- `StoreListed`: the block lists' store has answered which compiled lists
  it holds, by their identifiers (`content_rule_identifiers`).

```rust
#[derive(Debug)]
pub enum ListsEvent {
    Fetched { list: usize, result: Result<Fetched, String> },
    HelperEnded { pid: u32, set: u64, status: Option<std::process::ExitStatus>, output: Vec<u8> },
    Loaded,
    StoreListed(Vec<String>),
}
```

What a page's view or shell reports:

- `Terminal`: a validated message from a terminal view's page.
- `TerminalDrop`: the text a drop from outside onto a terminal types
  (`terminal_drops`, below; D221), for its page to paste.
- `TerminalRefused`: a drop onto a terminal refused before it reached
  the page, with the notice its page is to show, if any (D221).
- `TerminalSelection`: what reading the primary selection gave, for a
  terminal's middle-click (`read_selection`, by platform; D222), with the
  number of the click it answers (`asked`), for its page to paste.
- `Launcher`: a validated message from a launcher view's page (D118).
- `Grid`: a validated message from a table's grid page (W6; `grid.md`).
- `TableReply`: a table's reader answered, or opened its file or counted
  its rows (`grid::Reply`), for its grid page.
- `ErrorPage`: a validated message from an error page's view (D141).
- `Dropped`: what a drag from outside dropped on a launcher (`Drops`,
  D143), unchecked, and whether it came from one of our views (D147); or
  the file the user picked from its drop card (W4), as a drop from
  outside of that one file.
- `DragOver`: a drag the launcher would take came over it (`true`), or
  left it or was dropped (`false`) (`Takes::over`, W4).
- `Clicked`: the user pressed a mouse button on the view.
- `Dialog`: the page asked a dialog (an alert, a confirm, a prompt or a
  sign-in box), which the browser now shows over it
  (`wrapper::on_dialog`).
- `PageLoad`: a page's load committed (`started`) or finished. For a
  commit, `user` says whether the navigator took it for the commit of a
  navigation the user started (`ViewNavigator::commit`).
- `Refused`: a navigation or pop-up was refused, with the policy's
  reason (`viewer::Reason`), which main's notice says.
- `LoadFailed`: the page's load failed before it committed, of a kind the
  engine shows a page for (`ui::failure`, D174), with the address that
  failed and the engine's message.
- `UrlChanged`: a page's address, its history, or whether it is loading
  changed, including changes made without loading (`history.pushState`, a
  hash change).
- `Title`: a page's title changed.
- `LoadEnded`: the page's load failed after its commit (a Stop, or the
  connection lost mid-page). macOS reports no finish for such a load
  (wry's `PageLoadEvent::Finished` comes only from
  `didFinishNavigation:`), so main takes this for its end (`main.md`,
  `title_changed`); WebKitGTK reports a finish too, and the second end
  changes nothing.
- `TitleRead`: the page's document's own title, as `wrapper::read_title`
  read it when main asked (`main.md`, `title_changed`).
- `FullScreen`: a page asked for full screen, went full screen or left it,
  or its refusal ended (`FullScreen`, above).
- `Closed`: the page closed its window (`window.close()`), which the
  engine allowed (D113).
- `PtyOutput`: a shell wrote output.
- `PtyExited`: a shell ended, or couldn't start.
- `Background`: the engine's answer to `read_background`, the colour behind
  the view's page, for the active viewer's outline (D176).
- `OpenBehind`: the user opened a link of the page in the background, by
  a middle click or a Ctrl/⌘-click (D166, D126), with its address, which
  the navigation policy has already allowed; the page itself didn't
  navigate. The lane waits unloaded until it is selected (D218).
- `WebFileLink`: a web page's `file:` link the user clicked, which
  WebKit would refuse without asking (`WebFileLink`, above: its
  address, the page's origin and address as its script saw them,
  whether the link names another window, and whether a key clicked
  it). The
  anchoring script reports the click and prevents it (`linux.md`, "The
  guard at the widget"; `macos.md`, "A local page's links out of its
  folder"), and main asks before it opens.
- `LinkLabel`: the link's address and its text, as the anchoring script
  reported them (D218), or as a Markdown page's own render kept them
  (`Serving::link_text`), so a lane opened behind can show that text
  before the page loads. It may arrive before or after `OpenBehind`; a
  Markdown page's always comes after.
- `Found`: the engine's answer to a find or a count in the page, naming
  what it answers (`ui::FindAnswer`, D139; past `ui::MAX_FIND_MATCHES`
  WebKit counts `u32::MAX`, its `kWKMoreThanMaximumMatchCount`).
- `Selection`: the page's selected text, as the engine read it for Use
  selection for find (`Finder::selected_text`).
- `Icon`: the page's icon changed (D170, `watch_icon`): the bytes of a
  PNG, or none when the page shows none.
- `OpenMarkdown`: a Markdown file the page linked to, as the `file:`
  address of the file it resolved to, to open in the Markdown viewer in
  the page's place, or a table file to open in the grid: followed from a
  Markdown page (`Reach::link`, anywhere), or from a local web page
  (`judge`, by `markdown::opens_from`: anywhere, from a link the user
  followed in the page itself), which the view didn't make (W4, W6). A web page's carries `asked`, the navigation id of the page that
  followed the link (`ViewNavigator::navigation`), so main can drop an
  answer that comes after the view committed another page; a Markdown
  page's carries none, its view showing one page for its life.
- `OpenAsTable`: the user chose Open as Table from the page's right-click
  menu, which offers it over a page whose address is a local JSON file's
  (`grid::is_json`), for main to show the page in the grid (W6).
- `OpenAsText`: the user chose Open as Text from a JSON file's grid's
  right-click menu (Linux), for main to show the page as text (W7).
- `OpenWeb`: a web address a Markdown page linked to, to open as a new
  lane (D225, D217); main checks it as an address.
- `MarkdownBehind`: a Markdown file a local web page or a Markdown page
  linked to that the user opened behind (D218), judged as
  `OpenMarkdown`'s is (`judge`, by `markdown::opens_from`, or
  `Reach::link`), with the link's address (`link`, for its text) and the
  file's (`file`, the one it resolved to). Main gives it a lane that
  waits unloaded, as `OpenBehind`'s, and opens it in the Markdown viewer
  once it is selected.
- `Editor`: a message from a Markdown editor's page (W5), as it read
  (`viewer::editor::parse_editor`), or `None` for one that didn't: the
  editor answers even that (`editor.md`, "Answering the page"), so the
  bridge passes it on rather than dropping it.
- `MarkdownRead`: a Markdown file's bytes, read on its page's reader for
  the editor (`read_for_editing`), with the file's address and whether
  the page was made from a link (its text is kept apart, `main.md`); or
  the sentence for why there are none (too large, unreadable).
- `Saved`: a Markdown page's text was written as a download
  (`save_download`), download number `n`: where, and how many bytes, or
  why it couldn't be.
- `Unsaved`: the user answered the question about the page's file's
  unsaved edits (`ask_unsaved`): Download, Discard or Cancel.
- `Rendered`: a Markdown page's view had its page answered, or can't
  have it: served (`served`), served as refused (`moved`), refused
  (`refused`), answered busy (`busy`), or its web process ended
  (`process`). Each ends a render of a split's preview (E2,
  `editor::Renders`), so no way a render ends leaves the next one waiting
  for ever.
- `FileBehind`: a file that is neither Markdown nor a table, which a
  local web page linked to and the user opened behind, where the file
  must be in the page's folder or below (`behind_in_folder`, macOS):
  judged so (`judge`, by `markdown::behind_file`), with the link's
  address (`link`, for its text) and the file's (`file`, the one it
  resolved to). Main gives it a lane that waits unloaded, noted as made
  from such a link, and checks it again when it loads.
- `FileChecked`: that check's answer for the page's file (`url`): `None`
  if its name still leads to itself, or the refusal (main's
  `open_page`).
- `SignInSent`: a name and password typed in an address were just sent,
  answering the page's request for a sign-in (`ui::ViewNavigator`'s
  `typed_sign_in`): the site as the address names it and the user name as
  shown (`ui::TypedSignIn::site`, `name_shown`), never the password. It
  is sent at that moment, by the platform's sign-in handler, whatever
  the server then answers and whatever becomes of the load or the view.

```rust
#[derive(Debug)]
pub enum ViewEvent {
    Terminal(TerminalMessage),
    TerminalDrop(String),
    TerminalRefused(viewer::ToPage),
    TerminalSelection { read: Option<viewer::Selection>, asked: u64 },
    Launcher(LauncherMessage),
    Grid(grid::GridMessage),
    TableReply(grid::Reply),
    ErrorPage(ErrorPageMessage),
    Dropped { items: Vec<String>, from_view: bool },
    DragOver(bool),
    Clicked,
    Dialog,
    PageLoad { started: bool, user: bool, url: String },
    Refused(ui::Refused),
    LoadFailed { url: String, kind: ui::Failure, message: String },
    UrlChanged,
    Title(String),
    TitleRead(String),
    LoadEnded,
    FullScreen(FullScreen),
    Closed,
    PtyOutput(Vec<u8>),
    PtyExited(Ended),
    Background([u8; 3]),
    OpenBehind(String),
    LinkLabel { url: String, title: String },
    WebFileLink(WebFileLink),
    Found(ui::FindAnswer),
    Selection(String),
    OpenMarkdown { file: String, asked: Option<u64> },
    OpenAsTable,
    #[cfg(target_os = "linux")]
    OpenAsText,
    OpenWeb(String),
    MarkdownBehind { link: String, file: String },
    Editor(Option<viewer::editor::EditorMessage>),
    MarkdownRead { url: String, judged: bool, read: Result<Vec<u8>, String> },
    Rendered(&'static str),
    Saved { n: u64, saved: Result<(PathBuf, u64), String> },
    Unsaved(viewer::editor::Unsaved),
    FileBehind { link: String, file: String },
    FileChecked { url: String, refused: Option<ui::Refused> },
    SignInSent { site: String, name: String },
}
```

## Views: building the web views, by trust

Every web view in the window is built here, and this is where web content
is kept apart from the browser's trusted code (D7). Views come in two kinds:

- **Trusted views** are the browser's own: the navigation bar, the rows
  pane, the right pane (notices and downloads), the Settings window's page (D198), the find
  bar (D139), the popup (the ☰ menu, Clear Browsing Data… and Keyboard
  Shortcuts, D180), the launchers New opens (D118), the terminals, the
  tables' grids (W6) and the error pages (D141). They load only
  pages bundled into the browser, served from the browser's own `app`
  scheme with a strict Content-Security-Policy. Each gets a message bridge
  to Rust, and every message it sends is validated (by `ui.md` for every
  one but a terminal and a grid, by `viewer.md` for a terminal, by
  `grid.md` for a grid) and dropped if it isn't valid. They never navigate away from that page, never show
  their page a drag from outside (D45; the launcher, the bar and the
  terminals take one natively, D118, M5 T12, D221), open no windows, have no developer tools, and keep no data on
  disk (D28). The Markdown editor's page (W5) is one too, one per Markdown
  page that shows it.
- **Content views** show web pages, and are untrusted. They have no message
  bridge of any kind, so no website has a path to the Rust side, the
  toolbar or the shell. Every navigation they make goes through the request
  policy (D20, `viewer.md`), downloads go to the Downloads folder (D94),
  and, while their site data isn't kept (by default, while the browser is
  untrusted; the trust switch's site-data member), each has a site-data
  store of its own, in memory only (D46), except a new page a page opens,
  which shares its opener's (D126); while it is kept, they share WebKit's
  saved store (D167, "The saved store", below).

The bridge is made in one place only, `build_trusted_view`, and every
trusted view above is built through it. `tests/no_bridge.rs`
holds this section to that: it fails if `build_content_view` ever gains a
message handler or a custom scheme, or if a bridge is made anywhere else,
and if any script-message handler is registered but the two of our
isolated worlds (`makoGuard`, the click guard's, below; `makoBackground`,
the background read's on Linux, `linux.md`), on either system.
So every setting a content view's builder is given stays in the body of
`build_content_view` itself, where that test reads it, except the download
hooks, which differ by platform (`wrapper::download_hooks`), and which it
reads there, and what the platform's `build_content` adds (on macOS, the
opener's configuration and wry's drag-and-drop handler, which marks a
drop), which it reads too. The handlers' own
work doesn't: it lives in `open_new_window`,
`pass_title` and `record_page_load`, and the bridge's
in `deliver`. The test follows the calls: it reads `build_content_view`,
each platform's `build_content`, and every function in the same file that
they call, directly or through each other, so that work is checked too.

Two more layers sit outside this section. `main.rs` hardens each content view
(`wrapper::harden_content_view`) and attaches the content-blocking rules
that keep a public page's own requests off the local network
(`wrapper::ContentRules`, D60), and, while blocking takes its safer form
(by default, while untrusted), the block lists' (D154), all before the
view loads anything.

After the trusted views and the content views, the section names the
views of pages by key, reports clicks on them, and last places views in
the window. These are the outside names it uses: wry's builder and its
handlers' types, the event loop's events, the test log, and the UI's and
the viewer's checks.

```rust
use std::borrow::Cow;
use std::cell::{RefCell, RefMut};
use std::ffi::{OsStr, OsString};
use std::path::{Path, PathBuf};
use std::rc::Rc;

use tao::event_loop::EventLoopProxy;
use wry::http::{header, Request, Response};
use wry::{NewWindowFeatures, NewWindowResponse, PageLoadEvent, WebView, WebViewBuilder};

use crate::testlog;
use mako::ui::{
    ChromeMessage, DownloadEvent, ErrorPageMessage, FindMessage, LauncherMessage, NoticesMessage, PaneMessage, PopupMessage,
    SettingsMessage, ViewNavigator,
};
use mako::viewer::{Ended, TerminalMessage};
use mako::{grid, ui, viewer};
```

### Trusted views

`build_trusted_view` builds a view on one bundled page, and is the only
place a message bridge is made. Every part of the builder below is part of
the trusted view's contract (D7):

- **Data.** The view is incognito: it keeps no cookies, storage or cache on
  disk, and shares nothing with the websites' store (D28). Its developer
  tools are off (wry's default turns them on in a debug build;
  `tests/no_devtools.rs`).
- **The page.** It registers the `app` scheme, served by `serve` (below),
  and loads `page` from it. `setup`, if given, is a script run before the
  page's own; terminals use it to pass the paste limit.
- **The bridge.** Each message is handed to `deliver` (below), which sends
  it on only if it is valid.
- **Navigation.** The only navigation allowed is to the page's own URL.
  Anything else is refused and logged.
- **Drags.** A drag that starts outside the view is refused before the
  page sees it (`wrapper::guard_drags`), and logged with `name`, once for
  each refused pointer motion over the view and once for a refused drop.
  On the pane wry's drag-and-drop handler returns `false`, so drags that start in the pane reach its
  page (D45; spike T1), and so it does on the Markdown editor, so text
  dragged within its text area moves there (the Human, 2026-12-05). A
  drag from outside the editor is refused before the page sees it on
  Linux (`guard_drags`); on macOS, where `guard_drags` does nothing for a
  view without `takes`, the editor's page refuses it itself: it takes a
  drop only from a drag that started in the page (its `dragstart`), so
  text or a file from outside never lands in the text area (unchecked on
  a Mac). The other views without `takes` have the handler return `true`,
  which blocks the system's handling of anything dropped from inside them,
  too. A view given `takes` (the launcher, the bar and the terminals)
  has no such handler on Linux, and on macOS has wry's handler, which
  returns `true` (`wrapper::take_drops`); it
  takes a drop from outside natively instead (on macOS a drop target of
  ours over the view), still out of its page's sight, and hands
  what it carried to `takes` (`wrapper::guard_drags` and
  `wrapper::take_drops`, which set up wry's handler for it by platform;
  D118, D143, D221).
- **New windows** are denied.

Every trusted view is built in the browser's window (its `Container`)
but the Settings window's page, which is built in that window
(`ViewWindow`): `ViewHost` is either, so the contract below is one for
both.

```rust
pub trait ViewHost {
    fn build_view(&self, builder: WebViewBuilder) -> wry::Result<WebView>;
}

impl ViewHost for Container {
    fn build_view(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        self.build(builder)
    }
}

impl ViewHost for ViewWindow {
    fn build_view(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        self.build(builder)
    }
}
```

```rust
pub fn build_trusted_view(
    host: &impl ViewHost,
    page: &'static str,
    name: &'static str,
    proxy: EventLoopProxy<AppEvent>,
    setup: Option<String>,
    takes: Option<Takes>,
    on_message: impl Fn(&str) -> Option<AppEvent> + 'static,
) -> wry::Result<WebView> {
    let page_url = format!("{ORIGIN}{page}");
    let mut builder = WebViewBuilder::new();
    if let Some(script) = setup {
        builder = builder.with_initialization_script(script);
    }
    let builder = builder
        .with_incognito(true)
        .with_devtools(false)
        .with_custom_protocol("app".into(), |_id, request| serve(request))
        .with_url(&page_url)
        .with_ipc_handler(move |request: Request<String>| deliver(page, &proxy, &on_message, request))
        .with_navigation_handler(move |url| {
            let allowed = url == page_url;
            if !allowed {
                testlog::event!("trusted-navigation-refused", { "page": page, "url": url });
            }
            allowed
        })
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny);
    let builder = match &takes {
        Some(takes) => crate::wrapper::take_drops(builder, takes),
        None => builder.with_drag_drop_handler(move |_| page != PANE_PAGE && page != EDITOR_PAGE),
    };
    let view = host.build_view(builder)?;
    crate::wrapper::guard_drags(
        &view,
        move || testlog::event!("drag-refused", { "view": name }),
        move || testlog::event!("drag-over", { "view": name }),
        takes,
    );
    Ok(view)
}
```

`deliver` is the bridge's gate. The message is turned into an event by
`on_message`, which returns `None` to drop it; the callers pass the
matching parser from `ui.md`, which validates the message. A valid
message's event is sent to the event loop. Every dropped message is logged
for the tests with the page and the message's length, not its content.

There is deliberately no check of who sent the message (D67): each of
these views is locked to its own bundled page and holds no frame from
anywhere else, and on Linux wry reports the page's address, not the
frame's, so such a check could never fail. D67's reopen trigger says when
it comes back: one of these views comes to hold a frame, load content that
isn't ours, or take messages from a page that isn't ours; a content view
gets a message handler; or wry starts reporting the sending frame's
address.

```rust
fn deliver(
    page: &str,
    proxy: &EventLoopProxy<AppEvent>,
    on_message: &impl Fn(&str) -> Option<AppEvent>,
    request: Request<String>,
) {
    match on_message(request.body()) {
        Some(event) => {
            // Fails only once the event loop has ended; nothing to do then.
            let _ = proxy.send_event(event);
        }
        None => testlog::event!("ipc-dropped", { "page": page, "len": request.body().len() }),
    }
}
```

The trusted views differ only in their page, their name, their
parser, and the event their messages become. The bar's messages become
`AppEvent::Chrome`, the pane's `AppEvent::Pane`, or `AppEvent::PaneRefused`
for a numbered one refused. The bar also takes drops
from outside (M5 T12): anything with an address dropped on it, a link, a
URL as text or a file (M5 Q10, the Human), opens in the focused row as
that address typed would. It takes the first item of a drop
(`bar_drops`, below), and its source is told the drop was taken (on macOS
by the drop target of ours over its view); the item it took becomes
`AppEvent::BarDropped`, and is checked in `main.rs`. The bar is nearly
all address field, and a drop anywhere on its view is taken as one on
the field. In a test-hooks build its setup script is the drag listener
the launcher has (`drag_test_hooks`, below).

```rust
pub fn build_bar(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    let (to, pressed) = (proxy.clone(), proxy.clone());
    // Fails only once the event loop has ended; nothing to do then.
    let takes = Takes { take: bar_drops(move |event| drop(to.send_event(event))), over: Rc::new(|_| {}) };
    let view = build_trusted_view(container, BAR_PAGE, "bar", proxy, drag_test_hooks(), Some(takes), |raw| {
        ui::parse(raw).map(AppEvent::Chrome)
    })?;
    crate::wrapper::on_click(&view, move || drop(pressed.send_event(AppEvent::BarPressed)));
    Ok(view)
}
```

`bar_drops` is what the bar does with a drag from outside, given where to
send the event for an item it takes (the event loop, in `build_bar`; the
unit tests, `wrapper/mod.tests.md`, collect them): it takes a drop's
first item, whatever it is, sends it as `BarDropped` and says it took
it, and takes nothing from a drop that carried nothing. Anything with an
address opens as if typed, files included (M5 Q10, the Human, replacing
T12's "files dropped there do nothing"), as Chrome opens a dropped local
file: a file from a file manager is its `file:` address, and is taken
like a link or a URL as text, so it doesn't matter whether a `file:`
address arrives as a list of addresses or as text. Of several items
dropped at once only the first is taken, as for links. Main then checks
the item as a typed address (D20, `viewer::check`), and refuses a
`file:`, `data:` or `blob:` link dragged from one of our web pages first
(D147).

```rust
fn bar_drops(send: impl Fn(AppEvent) + 'static) -> Drops {
    Rc::new(move |c: Carried| match c.items.into_iter().next() {
        Some(item) => {
            send(AppEvent::BarDropped { item, from_view: c.from_view });
            true
        }
        None => false,
    })
}
```

The pane also reports a press on it (`wrapper::on_click`, as a page's
view does) as `PaneClicked`, which closes the popup, as a press
anywhere outside it does; its page sends no message for a press
that changes nothing. A press there also hides the pane's tooltips until
the pointer moves (`quiet_tooltips`), so a click on an unloaded lane's
pill, which starts it running, never brings up its address after.

```rust
pub fn build_pane(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    let to = proxy.clone();
    let view = build_trusted_view(container, PANE_PAGE, "pane", proxy, None, None, |raw| {
        ui::parse_pane_numbered(raw)
            .map(|(message, seq)| AppEvent::Pane(message, seq))
            .or_else(|| ui::refused_pane_seq(raw).map(AppEvent::PaneRefused))
    })?;
    // Fails only once the event loop has ended; nothing to do then.
    crate::wrapper::on_click(&view, move || drop(to.send_event(AppEvent::PaneClicked)));
    crate::wrapper::quiet_tooltips(&view);
    Ok(view)
}
```

The suggestion list (D216) is a trusted view of its own, placed
under the address field while the user is typing
(`assets/chrome/suggest.html`). Its messages are its own
(`ui::parse_suggest`): a row's press, not the bar's keys. The keys stay
in the field, and main keeps the view from taking them.

```rust
pub fn build_suggest(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    build_trusted_view(container, SUGGEST_PAGE, "suggest", proxy, None, None, |raw| {
        ui::parse_suggest(raw).map(AppEvent::Suggest)
    })
}
```

The right pane (the Human, 2026-12-04 and 2026-12-05; `ui.md`, "The
right pane") is every notice and this run's downloads, in two tabs of
one view of its own that main places down the window's right side while
it is open, over the pages' right edge, and raises above them (`raise`).
Its messages are its own (`ui::parse_notices`): no other view can answer
or acknowledge a notice, or cancel, pause or resume a download, and it
can send nothing else. A press on it is reported (`wrapper::on_click`) as
`NoticesPressed`, which closes the popup, as a press on the Sidebar
does.

```rust
pub fn build_notices(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    let to = proxy.clone();
    let view = build_trusted_view(container, NOTICES_PAGE, "notices", proxy, None, None, |raw| {
        ui::parse_notices(raw).map(AppEvent::Notices)
    })?;
    // Fails only once the event loop has ended; nothing to do then.
    crate::wrapper::on_click(&view, move || drop(to.send_event(AppEvent::NoticesPressed)));
    Ok(view)
}
```

The Settings window's page (D198) is the user's settings, in a trusted
view of its own that fills the Settings window (`ViewWindow`, built by
main; "The settings" there), the window opened by Settings… and the
Mac's ☰ button.
Its messages are its own (`ui::parse_settings`, which refuses a zoom that
isn't one of the levels): it can't send the bar's or the right
pane's. It is given no path and sends none: the downloads folder comes
from the system's chooser (`ViewWindow::choose_folder`), never from the
page. It takes no drops.

```rust
pub fn build_settings(window: &ViewWindow, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    build_trusted_view(window, SETTINGS_PAGE, "settings", proxy, None, None, |raw| {
        ui::parse_settings(raw).map(AppEvent::Settings)
    })
}
```

The popup (D180) is Linux's ☰ menu, and Clear Browsing Data… and
Keyboard Shortcuts on both systems, in a view of its own that main places
over the pages while one is open (`ui::popup_panel`), as the downloads
panel is. Its messages are its own (`ui::parse_popup`): it can't send the
bar's or the panel's.

Its web process ending is reported (`on_process_ended`) as `PopupEnded`,
so main can close what it shows and load its page again (T9a's review,
round 3).

```rust
pub fn build_popup(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    let to = proxy.clone();
    let view = build_trusted_view(container, POPUP_PAGE, "popup", proxy, None, None, |raw| ui::parse_popup(raw).map(AppEvent::Popup))?;
    // Fails only once the event loop has ended; nothing to do then.
    crate::wrapper::on_process_ended(&view, move || drop(to.send_event(AppEvent::PopupEnded)));
    Ok(view)
}
```

The find bar (D139) is the browsers' find bar, in a view of its own that
main places over the top right of the page it finds in while it is open
(`ui::find_bar`). Its messages are its own (`ui::parse_find`). A press
on it is reported (`wrapper::on_click`) as `FindPressed`: the bar then
has the keyboard again, which an arrangement leaves with it, and the
popup closes, as for a press in a page.

```rust
pub fn build_find(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    let to = proxy.clone();
    let view = build_trusted_view(container, FIND_PAGE, "find", proxy, None, None, |raw| ui::parse_find(raw).map(AppEvent::Find))?;
    // Fails only once the event loop has ended; nothing to do then.
    crate::wrapper::on_click(&view, move || drop(to.send_event(AppEvent::FindPressed)));
    Ok(view)
}
```

A launcher (D118) is the screen New opens in its new row, from which the
user picks what the row becomes. Like a terminal there can be several, one
in each row New made and the user hasn't chosen for yet, so its messages
carry its view key (below), through `to`, and become `ViewEvent::Launcher`.
Its parser is the UI's (`ui::parse_launcher`). Clicks on it are reported
like a content view's, so a click puts the focus on its place in the row (D38). It
has the drag listener below as its setup script in a test-hooks build. It takes drops from outside (D118, D143): what one
carried becomes `ViewEvent::Dropped`, with the same key, and is checked
in `main.rs`. A drag it would take coming over it, and leaving or
dropped, becomes `ViewEvent::DragOver`, with the same key, so main can
outline its drop card (W4); the bar's drags show nothing of the kind.

```rust
pub fn build_launcher(container: &Container, to: &ViewSender) -> wry::Result<WebView> {
    let me = to.clone();
    let (dropped, over) = (to.clone(), to.clone());
    let takes = Takes {
        take: Rc::new(move |c: Carried| {
            dropped.send(ViewEvent::Dropped { items: c.items, from_view: c.from_view });
            true
        }),
        over: Rc::new(move |on| over.send(ViewEvent::DragOver(on))),
    };
    let view = build_trusted_view(container, LAUNCHER_PAGE, "launcher", to.proxy.clone(), drag_test_hooks(), Some(takes), move |raw| {
        ui::parse_launcher(raw).map(|message| me.event(ViewEvent::Launcher(message)))
    })?;
    report_clicks(&view, to);
    Ok(view)
}
```

An error page (D141) shows that an address the user asked for was
refused, in the place of the page it was asked for, or of the empty view.
Like the launcher it is one of our own pages, and there can be several,
one for each page showing one. What it says is given to its page by its
setup script, as the terminal's limits are: `refusal`, the JSON of a
`ui::Refusal`, made by serde, so it is data, which the page sets as text
(`assets/error/error.html`). Its messages carry its key, through `to`,
and become `ViewEvent::ErrorPage`; its parser is the UI's
(`ui::parse_error_page`). Clicks on it are reported with the same key, so
main can put the focus on its place in the row (D38). It takes no drops.

```rust
pub fn build_error_page(container: &Container, to: &ViewSender, refusal: &ui::Refusal) -> wry::Result<WebView> {
    let data = serde_json::to_string(refusal).expect("a refusal is strings");
    let setup = format!("window.makoRefusal = Object.freeze({data});");
    let me = to.clone();
    let view = build_trusted_view(container, ERROR_PAGE, "error", to.proxy.clone(), Some(setup), None, move |raw| {
        ui::parse_error_page(raw).map(|message| me.event(ViewEvent::ErrorPage(message)))
    })?;
    report_clicks(&view, to);
    Ok(view)
}
```

A placeholder card shows, during a drag in the pane, a page that has no
view of its own in the place the drag's drop would show it (the Human's
ruling S4; `ui.md`, "What the viewers show during a drag"): one of ours,
built at launch, one for each place the content area has
(`ui::MAX_PAGES`), so a drag builds no view. Its one message is its own
(`ui::parse_card`), carrying its place. A card is shown only while a
drag goes on, with the pointer held by the pane, so it is never clicked.
On Linux it can't take the keyboard either (`Container::set_focusable`),
so Tab can't move the keyboard onto it; on macOS that call does nothing
(B31), and nothing else keeps the keyboard off it (unchecked there).

```rust
pub fn build_card(container: &Container, proxy: EventLoopProxy<AppEvent>, place: usize) -> wry::Result<WebView> {
    let view = build_trusted_view(container, CARD_PAGE, "card", proxy, None, None, move |raw| {
        ui::parse_card(raw).map(|message| AppEvent::Card(place, message))
    })?;
    container.set_focusable(&view, false);
    Ok(view)
}
```

In a test-hooks build the setup script of the launcher and the bar, two
of the views that take drops, holds a drag listener, the tests' evidence that a
drop on it never reaches its page: it sends `{"type":"test-saw-drag"}` on
any `dragenter`, `dragover` or `drop` the page sees, before the page's own
listeners, and `{"type":"test-drag-hook"}` once, as the control that it is
there. Neither is a launcher or a bar message, so each is dropped and
logged (`ipc-dropped`, with the page and its length, `deliver` above). A
plain build has no setup script.

```rust
fn drag_test_hooks() -> Option<String> {
    #[cfg(feature = "test-hooks")]
    return Some(
        r#"(() => {
  const send = (type) => window.ipc.postMessage(JSON.stringify({ type }));
  for (const ev of ["dragenter", "dragover", "drop"]) document.addEventListener(ev, () => send("test-saw-drag"), true);
  send("test-drag-hook");
})();"#
            .to_string(),
    );
    #[cfg(not(feature = "test-hooks"))]
    return None;
}
```

There can be several terminals, so a terminal's messages carry its view key
(below), through `to`, to tell `main.rs` which terminal sent them. Clicks
on it are reported like a content view's.

The terminal page is told the paste size limit by its setup script, which
defines a frozen `window.makoLimits` before the page runs. The page then
refuses an oversized paste itself, with the same limit the viewer holds the
messages to (`viewer::MAX_PASTE_BYTES`), so the two can't disagree.

A terminal takes drops from outside (D221), as the launcher and the bar
do: natively, never shown to its page, through `takes`, which tells the
drag it may copy (`over` does nothing: a terminal shows no drop card).
What the drop carried becomes text (`terminal_drops`), which goes to main
as `TerminalDrop`, and from there to the page, which pastes it as it
pastes the clipboard (`main.md`, "Terminal messages"): the paste guard
stands between a drop and the shell as between a paste and the shell.
`shell` is the program the terminal runs, whose name says how a file's
name is quoted (`viewer::shell_kind`), and is named in the notice of a
drop refused for it; a refused drop goes to main as `TerminalRefused`,
with what the page is to show.

```rust
pub fn build_terminal(container: &Container, to: &ViewSender, shell: &str) -> wry::Result<WebView> {
    let limits = format!("window.makoLimits = Object.freeze({{ maxPaste: {} }});", viewer::MAX_PASTE_BYTES);
    let setup = format!("{limits}\n{}", terminal_test_hooks());
    let me = to.clone();
    let dropped = to.clone();
    let shell = shell.to_string();
    let take = terminal_drops(viewer::shell_kind(&shell), move |typed| {
        dropped.send(match typed {
            Ok(text) => ViewEvent::TerminalDrop(text),
            Err(why) => ViewEvent::TerminalRefused(why.to_page(&shell)),
        })
    });
    let takes = Takes { take, over: Rc::new(|_| {}) };
    let view = build_trusted_view(container, TERMINAL_PAGE, "terminal", to.proxy.clone(), Some(setup), Some(takes), move |raw| {
        viewer::parse_terminal(raw).map(|message| me.event(ViewEvent::Terminal(message)))
    })?;
    report_clicks(&view, to);
    Ok(view)
}
```

`terminal_drops` is what a terminal does with a drag from outside, given
the shell and where to send what came of it: it takes a drop that makes
text (`viewer::dropped_text`: a file's path or a link, quoted, or the text itself),
sends that text and says it took it. It refuses a drop that makes none
silently, and one refused for a reason the user should see (a name or a
link the shell can't be given exactly, a file or a link for a shell Mako doesn't
quote for, text over the paste limit) with that
reason sent on; either way its source is told nothing was dropped.

```rust
fn terminal_drops(shell: viewer::ShellKind, send: impl Fn(Result<String, viewer::DropRefused>) + 'static) -> Drops {
    Rc::new(move |c: Carried| match viewer::dropped_text(&c.items, c.text, shell) {
        Ok(Some(text)) => {
            send(Ok(text));
            true
        }
        Ok(None) => false,
        Err(why) => {
            send(Err(why));
            false
        }
    })
}
```

A Markdown editor (W5, `viewer::editor`) is one of our pages for each
Markdown page that edits, or shows its bar over the preview (E6). Like a
terminal's, its messages carry its view key, through `to`, the Markdown
page's own, and become `ViewEvent::Editor`; every message is passed on,
as it read or as `None`, since the editor answers one that didn't read
with its text (`editor.md`, "Answering the page"). Its parser is the
viewer's (`viewer::editor::parse_editor`), which holds a message to six
times the editor's cap before reading it. Clicks are reported, so a click
focuses its page (D38); it is marked as a page for the keys, so its text
area takes a key before the browser does, as a web page's does (D166).
The browser may ask about the file's unsaved edits over it
(`watch_questions`), as over the preview.

```rust
pub fn build_editor(container: &Container, to: &ViewSender) -> wry::Result<WebView> {
    let me = to.clone();
    let view = build_trusted_view(container, EDITOR_PAGE, "editor", to.proxy.clone(), None, None, move |raw| {
        Some(me.event(ViewEvent::Editor(viewer::editor::parse_editor(raw))))
    })?;
    container.mark_keyboard(&view, ui::Holder::Page);
    crate::wrapper::watch_questions(container, &view);
    report_clicks(&view, to);
    Ok(view)
}
```

In a test-hooks build the setup script also carries the terminal's test
hook, `assets/terminal/test-hooks.js`, which gives the page a
`window.mako.screen()` for the integration tests to read the terminal's text
with, and a `window.mako.options()` to read xterm.js's font, size, columns
and rows. The shipped page has neither function, and a plain build doesn't
include the file. That file's own comments say how it reaches the
terminal from outside the page.

```rust
fn terminal_test_hooks() -> &'static str {
    #[cfg(feature = "test-hooks")]
    return include_str!("../../assets/terminal/test-hooks.js");
    #[cfg(not(feature = "test-hooks"))]
    return "";
}
```

A table's grid (W6, `grid.md`) shows a CSV, TSV, Parquet, JSON or Arrow
file held by its reader in Rust. Like a terminal there can be several, so its
messages carry its view key, through `to`, and become `ViewEvent::Grid`;
its parser is the grid's (`grid::parse_grid`), a closed set of asks for
rows and cells that names no file, so a grid can ask only of the file its
own reader holds (`main.md`, "A table"). Clicks on it are reported like a
content view's, so a click puts the focus on its place in the row (D38).
It takes no drops. A JSON file's grid (`json`) has Open as Text at the
end of its right-click menu on Linux (`linux.md`, `watch_table_menu`),
sending `ViewEvent::OpenAsText`; macOS's grid has no such item yet, only
the View menu's. Everything it shows comes in the reader's replies, as
data (`grid::Reply::script`); its setup script is a test hook alone
(`table_test_hooks`): in a test-hooks build it gives the page a
`window.makoTally`, which the page calls, if it is there, each time it
measures the grown cell (its box, `#full`) and each time a growth
finishes, and which keeps those counts on the box as `data-measures` and
`data-grown` (from 0, set as the page's document is read) for the grid
probe (`main.md`, `GRID`) to read. A plain build gives the view no setup
script, so the page carries neither attribute (`tests/test_hooks.rs`).

```rust
fn table_test_hooks() -> Option<String> {
    #[cfg(feature = "test-hooks")]
    return Some(
        r#"(() => {
  const counts = ["measures", "grown"];
  window.makoTally = Object.freeze((what) => {
    const box = document.getElementById("full");
    if (box && counts.includes(what)) box.dataset[what] = String(Number(box.dataset[what] || 0) + 1);
  });
  document.addEventListener("DOMContentLoaded", () => {
    const box = document.getElementById("full");
    if (box) for (const what of counts) if (box.dataset[what] === undefined) box.dataset[what] = "0";
  });
})();"#
            .to_string(),
    );
    #[cfg(not(feature = "test-hooks"))]
    return None;
}

pub fn build_table(container: &Container, to: &ViewSender, json: bool) -> wry::Result<WebView> {
    let me = to.clone();
    let view = build_trusted_view(container, TABLE_PAGE, "table", to.proxy.clone(), table_test_hooks(), None, move |raw| {
        grid::parse_grid(raw).map(|message| me.event(ViewEvent::Grid(message)))
    })?;
    report_clicks(&view, to);
    #[cfg(target_os = "linux")]
    if json {
        let text = to.clone();
        watch_table_menu(&view, move || text.send(ViewEvent::OpenAsText));
    }
    #[cfg(not(target_os = "linux"))]
    let _ = json;
    Ok(view)
}
```

### The bundled pages

Bundled pages are served from the origin `app://localhost`: the `app`
scheme, which only trusted views register, on the host `localhost`. The host
and the origin are one macro rather than constants, because `concat!` only
accepts literals, and the terminal's Content-Security-Policy below is built
from the origin at compile time: `origin!()` is the origin, and
`origin!(host)` its host.

```rust
macro_rules! origin {
    () => { concat!("app://", origin!(host)) };
    (host) => { "localhost" };
}
```

```rust
const ORIGIN: &str = origin!();
```

The pages trusted views load, by their path on that origin:

```rust
const BAR_PAGE: &str = "/index.html";
const PANE_PAGE: &str = "/pane.html";
const SUGGEST_PAGE: &str = "/suggest.html";
const FIND_PAGE: &str = "/find.html";
const POPUP_PAGE: &str = "/popup.html";
const NOTICES_PAGE: &str = "/notices.html";
const LAUNCHER_PAGE: &str = "/launcher.html";
const TERMINAL_PAGE: &str = "/terminal.html";
const TABLE_PAGE: &str = "/table.html";
const ERROR_PAGE: &str = "/error.html";
const CARD_PAGE: &str = "/card.html";
const SETTINGS_PAGE: &str = "/settings.html";
const EDITOR_PAGE: &str = "/editor.html";
```

`serve` answers every request on the `app` scheme. A request is served only
if its host is `localhost` and its path is a bundled file; anything else
gets a plain 404. Every response carries a Content-Security-Policy, the 404
included (`default-src 'none'`), so nothing served on the scheme is ever
without one.

```rust
fn serve(request: Request<Vec<u8>>) -> Response<Cow<'static, [u8]>> {
    let ours = request.uri().host() == Some(origin!(host));
    let (status, body, kind, csp) = match bundled(request.uri().path()).filter(|_| ours) {
        Some((body, kind, csp)) => (200, body, kind, csp),
        None => (404, &b"not found"[..], "text/plain", "default-src 'none'"),
    };
    Response::builder()
        .status(status)
        .header(header::CONTENT_TYPE, kind)
        .header("Content-Security-Policy", csp)
        .body(Cow::Borrowed(body))
        .expect("valid response")
}
```

`bundled` is the whole list of files the scheme serves, each compiled into
the browser with `include_bytes!` (the bar's with its system's icon drawn
in, `bar_page`, below), so nothing is read from disk at run time.
Each file comes with its content type and the Content-Security-Policy it is
served with:

- The bar, the pane, the suggestion list (`assets/chrome/suggest.html`),
  the Settings window's page (`assets/chrome/settings.html`), the popup
  (D180), the find bar, the right pane (`assets/chrome/notices.html`), the
  launcher, the error page, the placeholder card (`assets/chrome/card.html`),
  the Markdown editor (`assets/editor/editor.html`, W5) and a table's grid
  are single,
  self-contained pages (the launcher's is `assets/launcher/launcher.html`,
  the error page's `assets/error/error.html`, the grid's
  `assets/table/table.html`). Their policy,
  `PAGE_CSP`, allows nothing to load (`default-src 'none'`) except the
  styles and scripts written inline in the page itself.
- The pane shows each page's icon (D170), which main sends it in its
  state as a `data:` address of a PNG (`ui::icon_url`), so its policy,
  `PANE_CSP`, is `PAGE_CSP` with images from `data:` addresses allowed,
  and from nowhere else: the pane still loads nothing, and no site is
  asked for anything by it.
- The terminal page loads the vendored xterm.js, its fit and web-links
  add-ons and its stylesheet (`assets/terminal/vendor/`) from the same origin, so its
  policy, `TERMINAL_CSP`, also allows scripts and styles from
  `app://localhost`. The vendored files are served with the same policy.

Any other path is not a bundled file. The `include_bytes!` paths are
relative to the file the macro is in. The generated file is
`tangled/wrapper/mod.rs`, two levels below the package root, so
`../../assets/` names the package's `assets` folder.

```rust
fn bundled(path: &str) -> Option<(&'static [u8], &'static str, &'static str)> {
    const PAGE_CSP: &str = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'";
    const TERMINAL_CSP: &str =
        concat!("default-src 'none'; style-src ", origin!(), " 'unsafe-inline'; script-src ", origin!(), " 'unsafe-inline'");
    const HTML: &str = "text/html; charset=utf-8";
    Some(match path {
        BAR_PAGE => (bar_page_source().as_bytes(), HTML, PAGE_CSP),
        PANE_PAGE => (include_bytes!("../../assets/chrome/pane.html"), HTML, PAGE_CSP),
        SUGGEST_PAGE => (include_bytes!("../../assets/chrome/suggest.html"), HTML, PAGE_CSP),
        FIND_PAGE => (include_bytes!("../../assets/chrome/find.html"), HTML, PAGE_CSP),
        POPUP_PAGE => (include_bytes!("../../assets/chrome/popup.html"), HTML, PAGE_CSP),
        NOTICES_PAGE => (include_bytes!("../../assets/chrome/notices.html"), HTML, PAGE_CSP),
        LAUNCHER_PAGE => (include_bytes!("../../assets/launcher/launcher.html"), HTML, PAGE_CSP),
        ERROR_PAGE => (include_bytes!("../../assets/error/error.html"), HTML, PAGE_CSP),
        CARD_PAGE => (include_bytes!("../../assets/chrome/card.html"), HTML, PAGE_CSP),
        SETTINGS_PAGE => (include_bytes!("../../assets/chrome/settings.html"), HTML, PAGE_CSP),
        EDITOR_PAGE => (include_bytes!("../../assets/editor/editor.html"), HTML, PAGE_CSP),
        TABLE_PAGE => (include_bytes!("../../assets/table/table.html"), HTML, PAGE_CSP),
        TERMINAL_PAGE => (include_bytes!("../../assets/terminal/terminal.html"), HTML, TERMINAL_CSP),
        "/terminal/xterm.js" => (include_bytes!("../../assets/terminal/vendor/xterm.js"), "text/javascript", TERMINAL_CSP),
        "/terminal/addon-fit.js" => {
            (include_bytes!("../../assets/terminal/vendor/addon-fit.js"), "text/javascript", TERMINAL_CSP)
        }
        "/terminal/addon-web-links.js" => {
            (include_bytes!("../../assets/terminal/vendor/addon-web-links.js"), "text/javascript", TERMINAL_CSP)
        }
        "/terminal/xterm.css" => (include_bytes!("../../assets/terminal/vendor/xterm.css"), "text/css", TERMINAL_CSP),
        _ => return None,
    })
}
```

The bar's page is the one bundled file that differs by system: its last
button holds its own system's icon and no other (the Human, 2026-12-04),
☰'s three lines on Linux (`assets/chrome/icons/menu-lines.svg`), the gear
on the Mac (`assets/chrome/icons/gear-a.svg`). The page ships an empty
place for it (`MENU_ICON`, inside `svg#menu-icon`), and `bar_page`
draws the icon's shapes there (`drawing`: what is inside the file's
`<svg>` element, after the file's comment), so neither system's page holds the other's icon, and
nothing in the page swaps it. `bar_page_source` is this build's page,
made once.

```rust
const MENU_ICON: &str = "<!--menu-icon-->";

fn bar_page(mac: bool) -> String {
    let icon = if mac { include_str!("../../assets/chrome/icons/gear-a.svg") } else { include_str!("../../assets/chrome/icons/menu-lines.svg") };
    let page = std::str::from_utf8(include_bytes!("../../assets/chrome/index.html")).expect("the bar's page is UTF-8");
    assert_eq!(page.matches(MENU_ICON).count(), 1, "the bar's page has one place for its menu icon");
    page.replacen(MENU_ICON, drawing(icon), 1)
}

fn drawing(svg: &str) -> &str {
    let svg = svg.rfind("-->").map_or(svg, |end| &svg[end + 3..]);
    let start = svg.find("<svg").and_then(|at| svg[at..].find('>').map(|end| at + end + 1));
    let end = svg.rfind("</svg>");
    match (start, end) {
        (Some(start), Some(end)) if start <= end => svg[start..end].trim(),
        _ => panic!("an icon file is one <svg> element"),
    }
}

pub fn bar_page_source() -> &'static str {
    static PAGE: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    PAGE.get_or_init(|| bar_page(cfg!(target_os = "macos")))
}
```

### Content views

`build_content_view` builds one content view; `to` sends its events with
its view key, and `nav` is the navigator it shares with `main.rs`. It must never get a message
handler. `opener` is given for a new page a page opened (below): what the
engine gave about its opener, which the new view is built on. `open` is
what to do when this view's page opens a new page. `keeps_site_data` is
whether the view keeps its site data: the site-data member of the trust
switch as the view is made (`ui::TrustLinks`; the switch itself unless the user
fixed it in Settings, D154), which the view keeps for its life. A flip,
or a change of that setting that changes it, ends every web page. It
decides the view's store, its kept sign-ins and where its icon is kept.
Blocking is separate, and main gives it (`main.md`, `Maker::blocking`).
`saved` is the store pages that keep their site data share (`SavedStore`,
below).

Where the view keeps its site data follows `keeps_site_data` (D167). When
it keeps nothing, it is built incognito, which gives it a site-data store of its own, in
memory only (D46; spike T4), which goes with the view. When it keeps its
site data, it is built on the saved store's context, which every such page shares, and
which the engine saves (`SavedStore::context`); the store is made the
first time it is needed. Either way a view built on its opener shares the
opener's store instead (`build_content`), so it is built incognito, as
wry needs a builder of some kind, and the engine then uses the opener's.
The builder is begun here, by the switch, so the checks below read every
setting it is given. Its developer tools are off, as a
trusted view's are: wry turns them on in every debug build (wry 0.57.1's
default under `debug_assertions`), which `cargo build` is, and the page's
right-click menu then showed WebKit's Inspect Element (B52, on a Mac;
WebKitGTK's the same). `tests/no_devtools.rs` holds every view's builder
to it. It is built with no URL: nothing loads
until `main.rs` navigates it, after it has hardened the view and attached
the content rules, and after the hooks below are in place. A view built on
its opener is the exception: the engine loads the new page in it once the
view is handed back, after `main.rs` has hardened it and attached the
rules (`NewWindow`, below).

The builder is given, in order, the handlers below: new windows handed to
`open`, titles passed on, and page loads recorded. Last it is given wry's download hooks, by the platform
(`wrapper::download_hooks`), with `downloads`, which follows every
download of every content view (D94, D101), except a view that keeps its site data, built
on the saved store where the platform's hooks belong to the context
(`DOWNLOAD_HOOKS_ON_CONTEXT`, Linux): there the store's own view was given
them once, as the store was made (`linux.md`, "The saved store"), and a
second hook on the same context would only be one more asked for every
download (T6 review, round 2).

Then the platform builds the view (`wrapper::build_content`), with
`navigate`, which judges every navigation, of the page and of its frames
(the engine doesn't tell them apart): `judge`, below. The platform hooks
it where it can first see a navigation with the click that made it, so
that a link opened behind (D166, D126) is told apart before anything
judges it as the page's own: on the Mac through wry's navigation handler,
in front of which its own delegate answers (`macos.md`, "In front of
wry's delegates"); on Linux on the engine's own policy signal, in place
of wry's handler (`linux.md`, "Navigations"), since wry's, connected
first, decides every navigation itself and lets no later handler see
one. A navigation WebKit reports with no request or no URL is left to
WebKit's default, which allows it, as wry 0.57.1 left it. A link the user
opens behind is judged by `navigate` as a navigation of the page is,
since its address comes from the page; if it is allowed, the page doesn't
navigate, and the address goes to the event loop (`ViewEvent::OpenBehind`),
where `main.rs` gives it a row of its own that
waits, unloaded, until it is selected (`open_behind`, D218); if not, the refusal is told as any refused
navigation's is. The link's text, when the anchoring script has reported
it (`LinkLabel`, below), is kept until that row is made. Each link's action is logged for the tests
(`link-action`), with the button and the modifiers as the engine gives
them (WebKitGTK's GDK button and modifier mask; WebKit's `buttonNumber`
mask and `modifierFlags` on the Mac), so what each engine reports can be
read on each system.

The platform builds the view with the
downloads to follow it for, `opener` for a new page a page opened (D126,
below), the navigator, in which the platform marks an address dropped on
the page (below), whether the view keeps its site data, for the sign-in passwords kept by
that ("The kept sign-ins", below; `macos.md`, "The sign-in box"; `linux.md`,
"Dialogs"), how a download chosen from the link menu is judged
(on Linux WebKit starts it without asking the navigation hook, B61; on
macOS WebKit's own item does nothing, D160): as a navigation is (`allowed`, below),
and what to
do when the main frame's load fails, which both platforms report
(`LoadFailed`): the failure is logged, with the address that failed (so a test
can tell which load it was, since WebKit's loads overlap) and the
engine's error, its domain and code (D174: the kind is the engine's), and ends the mark of the user's navigation
that failed, by that address, in the navigator (`ViewNavigator::failed`, `ui.md`). A failure before the
commit of a kind the engine shows a page for (`ui::failure`) is sent to
the event loop (`ViewEvent::LoadFailed`), where `main.rs` shows our error
page in the page's place, and the platform is told it was taken
(`true`), so that the engine shows no page of its own under it; any other
failure is left to the engine, as before (`false`). One with no address
is left to the engine too: there would be no address to keep in the
field. The platform also gives the view the anchoring
script, in an isolated world (below). Then clicks on the view are
reported, and last the platform holds back the presses the click guard
stops (below, "The guard at the widget"): last, because a press it holds
back goes to no handler connected after it, and the browser's own (the
click's report, which moves the focus to the view) should still see it.

The anchoring script reports the link under a press through the click
guard's handler (D218). On Linux that handler keeps the last one, with
the key of the view that reported it (`note_link_title`);
`take_link_title` is what `open_behind` reads when the row is made, for
the view the link was opened from, if that report arrived first, and
taking it clears it, so a later link the script did not report gets no
stale text. A report for another address, or from another view (another
page, or an earlier view of the same page), is left for its own link. A report that arrives
later is `LinkLabel`. A Mac build has no such message, so the title
stays empty until the page loads.

```rust
struct LinkText {
    page: String,
    gen: u64,
    url: String,
    title: String,
}

thread_local! {
    static LINK_TEXT: std::cell::RefCell<Option<LinkText>> = const { std::cell::RefCell::new(None) };
}

pub fn note_link_title(view: &ViewKey, url: &str, title: &str) {
    let title = ui::bounded_title(title);
    let text = LinkText { page: view.page.clone(), gen: view.gen, url: url.to_string(), title };
    LINK_TEXT.with(|slot| *slot.borrow_mut() = Some(text));
}

pub fn take_link_title(view: &ViewKey, url: &str) -> String {
    LINK_TEXT.with(|slot| {
        let mut slot = slot.borrow_mut();
        match slot.take() {
            Some(kept) if kept.page == view.page && kept.gen == view.gen && kept.url == url => kept.title,
            other => {
                *slot = other;
                String::new()
            }
        }
    })
}
```

```rust
#[allow(clippy::too_many_arguments)]
pub fn build_content_view(
    container: &Container,
    to: &ViewSender,
    nav: Rc<RefCell<ViewNavigator>>,
    downloads: &Downloads,
    saved: &SavedStore,
    opener: Option<&NewWindowFeatures>,
    open: NewWindow,
    keeps_site_data: bool,
) -> wry::Result<WebView> {
    let judged = to.clone();
    let on_saved = keeps_site_data && opener.is_none();
    let mut shared = if on_saved { Some(saved.context()?) } else { None };
    let builder = match shared.as_deref_mut() {
        Some(context) => WebViewBuilder::new_with_web_context(context.wry()),
        None => WebViewBuilder::new().with_incognito(true),
    };
    let builder = builder
        .with_devtools(false)
        .with_new_window_req_handler(open_new_window(to, open))
        .with_document_title_changed_handler(pass_title(to))
        .with_on_page_load_handler(record_page_load(to, &nav));
    let builder = if on_saved && crate::wrapper::DOWNLOAD_HOOKS_ON_CONTEXT {
        builder
    } else {
        crate::wrapper::download_hooks(builder, downloads)
    };
    let (menu, failed, marks, behind, link, table) = (to.clone(), to.clone(), nav.clone(), to.clone(), to.clone(), to.clone());
    let (file_refused, sent) = (to.clone(), to.clone());
    let navigate = {
        let (nav, reader) = (nav.clone(), Reader::new(markdown_thread));
        move |url| judge(&judged, &nav, &reader, url)
    };
    let view = crate::wrapper::build_content(
        container,
        builder,
        downloads,
        opener,
        marks,
        keeps_site_data,
        navigate,
        move |url: String| behind.send(ViewEvent::OpenBehind(url)),
        move |button: i64, modifiers: &str| {
            testlog::event!("link-action", { "entry": link.key.page, "button": button, "modifiers": modifiers });
        },
        move |url| allowed(&menu, url),
        move |f: crate::wrapper::LoadFailed| {
            testlog::event!(
                "main-load-failed",
                { "entry": failed.key.page, "url": f.url, "domain": f.domain, "code": f.code, "peer_trust": f.peer_trust, "before_commit": f.before_commit },
            );
            nav.borrow_mut().failed(&f.url);
            let shown = ui::failure(&f.domain, f.code, f.peer_trust).filter(|_| f.before_commit && !f.url.is_empty());
            if !f.before_commit {
                failed.send(ViewEvent::LoadEnded);
            }
            if let Some(kind) = shown {
                failed.send(ViewEvent::LoadFailed { url: f.url, kind, message: f.message });
            }
            shown.is_some()
        },
        move || table.send(ViewEvent::OpenAsTable),
        move |url: String| {
            testlog::event!("navigation", { "entry": file_refused.key.page, "url": url, "decision": "Refuse(PageFileLink)" });
            file_refused.send(ViewEvent::Refused(ui::Refused::PageFileLink(ui::LinkWhy::OutsideFolder)));
        },
        move |site: String, name: String| sent.send(ViewEvent::SignInSent { site, name }),
    )?;
    report_clicks(&view, to);
    report_dialogs(&view, to);
    let titled = to.clone();
    let filed = to.clone();
    crate::wrapper::guard_presses(
        &view,
        move |url, title| {
            note_link_title(&titled.key, url, title);
            titled.send(ViewEvent::LinkLabel { url: url.to_string(), title: title.to_string() });
        },
        move |link| filed.send(ViewEvent::WebFileLink(link)),
    );
    Ok(view)
}
```

### The Markdown viewer

A Markdown page (W4, D47, D225) is shown in a view of its own: not a
trusted view, since it shows a file's content, and not a content view,
since nothing in it may run. What it may load and open is the library's
(`viewer::markdown`, "The viewer's reach"); this is the view around it.
Every part of the builder is part of its contract:

- **No scripts.** The page has none: `to_html` keeps only the raw HTML
  its allowlist names, written anew (`markdown.md`, "Raw HTML"), and the
  page is ours around it. The engine runs none either:
  JavaScript is turned off in the view before it loads anything
  (`wrapper::no_scripts`, by platform), and every answer carries the
  policy `markdown::CSP`, which names no script source. The view has no
  message bridge (no IPC handler) and its developer tools are off.
- **Its own scheme.** The page and every request it makes go to the
  `mako-md` scheme, served by `serve_markdown` (below) from the page's
  `Reach`: the page itself, rendered from the file, and the folder's
  images; anything else gets a 404. The view never loads a `file:`
  address, so the engine's own reach for file pages (D88's, which on
  Linux was never checked) plays no part.
- **Off the browser's thread, one reader per view.** Nothing of the view
  touches the disk on the browser's thread. The handler is wry's
  asynchronous one: each request goes to the view's own reading thread
  (`MarkdownReader`, below), where the file is opened, read (at most
  `markdown::MAX_BYTES`, 4 MiB; an image at most
  `markdown::MAX_IMAGE_BYTES`, 32 MiB) and rendered, and the answer is
  handed back to the engine on the main thread
  (`wrapper::respond_from_thread`); a link to a file is judged there
  too (`follow_markdown`). A hostile file's second of rendering never
  holds the window; a page that asks for thousands of images has them
  read one after another on its one thread, rather than a thread for
  each; and a read that never returns (a mount that has stopped
  answering) stalls only the page reading from it, while every other
  view reads on its own thread.
- **Limits across the page's requests.** The handler answers from a
  `markdown::Serving`: the page is served only for a navigation to it
  (its load or a reload), never as an image of itself, and the page's
  images together are held to a budget of bytes
  (`markdown::PAGE_BUDGET`, 64 MiB), past which they are refused; an
  address with a query is refused, so one file has one address
  (`markdown.md`, "Serving the view").
- **Data.** The view is incognito, as an untrusted page's: no cookies,
  storage or cache on disk. The web images it loads are judged by the
  same content rules as a web page's (the local-network guard, and the
  block lists while blocking takes its safer form), which main adds
  before the page loads (`main.md`, "A Markdown page").
- **Navigation.** Every navigation is a link followed (there is no
  script to start one) or the page's own first load. Each is judged by
  `Reach::link` (on the view's reader, where it must open a file), logged
  (`markdown-link`), and only the page itself (its load, a heading of
  it) goes ahead in the view. A `.md` file, or a table file (`Link::Table`,
  which opens in the grid), wherever it is, becomes `ViewEvent::OpenMarkdown`, and a web address
  `ViewEvent::OpenWeb`, for main to open; anything else is refused, and
  the bar says so (`ViewEvent::Refused`). A link opened behind, by a
  middle click or a Ctrl/⌘-click (D166, D218), is judged the same way,
  and makes a lane that waits unloaded instead (below).
- **New windows** are denied, and drags from outside refused as on a
  trusted view (`wrapper::guard_drags`). Clicks are reported, so a click
  puts the focus on the page's place (D38), and the view is marked as a
  page for the keys (`Container::mark_keyboard`): the page hears a key
  before the browser takes it, as a web page does (D166).

The view is built with no address; main loads the page
(`wrapper::load_url`, with `Reach::page`) once it has added the content
rules, so no request escapes them. Its reader is the Markdown page's,
made by main (`MarkdownReader::new`) and kept with the page, which reads
the editor's text on it too (`read_for_editing`), and dropped with it
(`main.md`, `MarkdownView`). It is returned with its serving, which main
gives the editor's text to render (`Serving::set_text`, W5).
`moved` is the notice for a `judged` page whose name now leads elsewhere
(`markdown::Answer::Moved`): the refusal of the kind of link that made
the page.

The platform builds the view (`wrapper::build_markdown`) and hooks its
navigations where it can see the click that made each, as for a content
view ("Content views"): on Linux on the engine's policy signal,
in place of wry's handler; on the Mac in front of wry's navigation
delegate, after a press in the view that could have made it. Either way
the judge is told how the link was followed (`judging`), and a link
opened behind (`Followed::Behind`) never navigates the view. It also tells main when the view's web
process ends (`ViewEvent::Rendered`, `process`): on Linux by the engine's
signal (`on_process_ended`), on the Mac by the front piece in front of
wry's navigation delegate (`webViewWebContentProcessDidTerminate:`,
unchecked on a Mac).

```rust
pub fn build_markdown_view(
    container: &Container,
    to: &ViewSender,
    reach: viewer::markdown::Reach,
    moved: ui::Refused,
    reader: &MarkdownReader,
) -> wry::Result<(WebView, std::sync::Arc<viewer::markdown::Serving>)> {
    let serving = std::sync::Arc::new(viewer::markdown::Serving::new(reach));
    let (served, judged, me, told, link, ended) = (serving.clone(), serving.clone(), to.clone(), to.clone(), to.clone(), to.clone());
    let (reads, follows) = (reader.0.clone(), reader.0.clone());
    let builder = WebViewBuilder::new()
        .with_incognito(true)
        .with_devtools(false)
        .with_asynchronous_custom_protocol(viewer::markdown::SCHEME.into(), move |_id, request, responder| {
            let (serving, told) = (served.clone(), told.clone());
            reads.run(Box::new(move |read| {
                #[cfg(feature = "test-hooks")]
                let read = read && !busy_for_test(&request);
                let response = if read {
                    serve_markdown(&serving, &request, &told, moved)
                } else {
                    if is_document(&request) {
                        told.send(ViewEvent::Rendered("busy"));
                    }
                    markdown_busy(&request)
                };
                crate::wrapper::respond_from_thread(responder, response);
            }));
        })
        .with_document_title_changed_handler(pass_title(to))
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny)
        .with_drag_drop_handler(|_| true);
    let view = crate::wrapper::build_markdown(
        container,
        builder,
        move |url| follow_markdown(&judged, &follows, &me, url),
        move |button: i64, modifiers: &str| {
            testlog::event!("link-action", { "entry": link.key.page, "button": button, "modifiers": modifiers });
        },
        move || ended.send(ViewEvent::Rendered("process")),
    )?;
    crate::wrapper::no_scripts(&view);
    container.mark_keyboard(&view, ui::Holder::Page);
    crate::wrapper::watch_questions(container, &view);
    crate::wrapper::guard_drags(
        &view,
        || testlog::event!("drag-refused", { "view": "markdown" }),
        || testlog::event!("drag-over", { "view": "markdown" }),
        None,
    );
    report_clicks(&view, to);
    Ok((view, serving))
}
```

`follow_markdown` is the view's navigation handler: `Reach::link`'s
answer, logged with the page and the address (`markdown-link`), and acted
on as above. It runs on the browser's thread, so it answers there only
what needs no disk (`Serving::link_now`, which also lets the page's own
load serve the page): the page itself goes ahead, and a web address or
an address refused by its name alone is acted on at once. A file of the
folder is judged on the view's reader, where it is opened, after the
page's requests before it, and the view stays where it is meanwhile: a
link to a file never goes ahead in the view, whatever the answer, so the
answer only decides what is sent. If the view's reader couldn't be
started, the link is refused (`Busy`). A refused link's notice is the
bar's, as a web page's refused navigation's is (D141).

A file the link opens is sent as `OpenMarkdown` with no navigation id
(`asked: None`): a Markdown view shows one page for its whole life
(another file opens in a new view, with a new generation), so an answer
that comes after the page was left is for a view that is gone, and main
drops it by its generation as any old view's event.

A link opened behind (`Followed::Behind`, D166, D218) is judged by the
same rule, and the page stays where it is whatever the answer. A `.md`
file or a table file is sent as `MarkdownBehind`, which main makes a lane
that waits unloaded (`main.md`, `open_markdown_behind`), and a web
address as `OpenBehind`, a lane as any web link opened behind makes
(`open_behind`); each is followed by its `LinkLabel`, the link's text as
the page's render kept it (`Serving::link_text`), so the waiting lane is
named by it. A refused one is refused as a followed link is, with its
notice. A link to the page itself (a heading) opens nothing behind. The
page's own `asked` (`Serving::link_now`) is left alone, since a link
opened behind loads nothing in the view.

```rust
fn follow_markdown(serving: &std::sync::Arc<viewer::markdown::Serving>, reader: &Reader, to: &ViewSender, url: String) -> bool {
    use viewer::markdown::{Link, Refusal};
    let behind = FOLLOWED.get() == Followed::Behind;
    let now = if behind { serving.reach().link_now(&url) } else { serving.link_now(&url) };
    if let Some(link) = now {
        return markdown_link(serving, to, &url, link, behind);
    }
    let (serving, to) = (serving.clone(), to.clone());
    reader.run(Box::new(move |read| {
        let link = if read { serving.link(&url) } else { Link::Refused(Refusal::Busy) };
        markdown_link(&serving, &to, &url, link, behind);
    }));
    false
}

fn markdown_link(serving: &viewer::markdown::Serving, to: &ViewSender, url: &str, link: viewer::markdown::Link, behind: bool) -> bool {
    use viewer::markdown::Link;
    testlog::event!("markdown-link", { "entry": to.key.page, "url": url, "link": format!("{link:?}"), "behind": behind });
    let named = |lane: String| ViewEvent::LinkLabel { url: lane, title: serving.link_text(url) };
    match link {
        Link::Here => return !behind,
        Link::Markdown(file) | Link::Table(file) if behind => {
            to.send(ViewEvent::MarkdownBehind { link: url.to_string(), file: file.clone() });
            to.send(named(file));
        }
        Link::Web(address) if behind => {
            to.send(ViewEvent::OpenBehind(address.clone()));
            to.send(named(address));
        }
        Link::Markdown(file) | Link::Table(file) => to.send(ViewEvent::OpenMarkdown { file, asked: None }),
        Link::Web(address) => to.send(ViewEvent::OpenWeb(address)),
        Link::Refused(why) => to.send(ViewEvent::Refused(ui::Refused::MarkdownLink(ui::link_why(why)))),
    }
    false
}
```

`serve_markdown` answers one request, on the view's reader: `Serving::answer`'s
page, rendered, or image of the folder, or a 404 with the refusal's
reason. A page served is logged as rendered (`markdown-render`, from the
file or the editor's text) and told to main (`ViewEvent::Rendered`), which
ends a render of a split's preview (W5, E2); so is a page served as
refused (`Moved`), and a document the view asked for and was refused (a
reload's request answered `Unasked`, say), since that render ended too.
Busy answers and the view's web process ending tell main the same
(`build_markdown_view`). A document is told from an image by what the
engine says it accepts (`is_document`: a request accepting `text/html`
first, as a navigation's does, where an image's accepts images; one
saying nothing is taken for a document, which errs toward ending a
render): only a document may be served the page
(`Serving::answer_as`), and an `img` naming the page itself is refused
as `Unasked`, takes nothing from the reload's own request, and ends no
render. A page refused as `Moved` is served as our page saying so, and
`moved`, its notice, is sent to main (`ViewEvent::Refused`), which shows
it if the page is focused. Every answer carries `markdown::CSP`, and each is logged
(`markdown-request`) with the address, its status and, for a refusal,
why.

```rust
fn serve_markdown(
    serving: &viewer::markdown::Serving,
    request: &Request<Vec<u8>>,
    to: &ViewSender,
    moved: ui::Refused,
) -> Response<Cow<'static, [u8]>> {
    use viewer::markdown::Answer;
    let address = request.uri().to_string();
    #[cfg(feature = "test-hooks")]
    stall_for_test(&address);
    let (status, kind, body, why): (u16, &str, Vec<u8>, Option<String>) = match serving.answer_as(&address, is_document(request)) {
        Answer::Page(html) => {
            let text = serving.text();
            testlog::event!("markdown-render", {
                "entry": to.key.page, "url": address, "from": if text.is_some() { "text" } else { "file" }, "tail": rendered_tail(text.as_deref()),
            });
            to.send(ViewEvent::Rendered("served"));
            (200, "text/html; charset=utf-8", html.into_bytes(), None)
        }
        Answer::Moved(html) => {
            to.send(ViewEvent::Refused(moved));
            to.send(ViewEvent::Rendered("moved"));
            (200, "text/html; charset=utf-8", html.into_bytes(), Some("Moved".to_string()))
        }
        Answer::Image(bytes, kind) => (200, kind, bytes, None),
        Answer::Refused(why) => {
            if is_document(request) {
                to.send(ViewEvent::Rendered("refused"));
            }
            (404, "text/plain", b"not found".to_vec(), Some(format!("{why:?}")))
        }
    };
    #[cfg(feature = "test-hooks")]
    let (body, bare) = with_test_script(body, status == 200 && kind.starts_with("text/html"));
    #[cfg(not(feature = "test-hooks"))]
    let bare = false;
    testlog::event!("markdown-request", { "url": address, "status": status, "refused": why });
    let policy = if bare { "" } else { viewer::markdown::CSP };
    markdown_response(status, kind, policy, body)
}
```

`rendered_tail` is the last 64 characters of an editor's text a page was
rendered from, for the tests to see an edit reach the preview
(`markdown-render`); it is made only where the test log is on
(`testlog::event!` reads its fields only then), which a plain build's
never is.

```rust
fn rendered_tail(text: Option<&str>) -> String {
    text.map(|t| t.chars().rev().take(64).collect::<Vec<_>>().into_iter().rev().collect()).unwrap_or_default()
}

fn is_document(request: &Request<Vec<u8>>) -> bool {
    request.headers().get(header::ACCEPT).and_then(|a| a.to_str().ok()).is_none_or(|a| a.starts_with("text/html"))
}
```

```rust
fn markdown_response(status: u16, kind: &str, policy: &str, body: Vec<u8>) -> Response<Cow<'static, [u8]>> {
    Response::builder()
        .status(status)
        .header(header::CONTENT_TYPE, kind)
        .header("Content-Security-Policy", policy)
        .body(Cow::Owned(body))
        .unwrap_or_else(|_| Response::new(Cow::Borrowed(&b""[..])))
}
```

#### One reader per view

Every read of a Markdown view's files is done on that view's own thread,
its reader (`MarkdownReader`), as the Human ruled on 2026-12-01: each
open Markdown page gets one thread, which answers the page's requests in
the order they came (the page itself, then its images, then any link to
a file it judges) and ends when the view closes. A local web page that
follows a link to a `.md` file has a reader of its own too, for judging
those links (`judge`, below).

Why one per view. A read can block for good: a read of a file on a
network mount that has stopped answering never returns, and a blocked
read can't be interrupted. No thread can be got back from it, so the
design is to keep the harm where it falls rather than to detect it. A
dead mount stalls only the page reading from it: its later requests wait
behind the read, as they would in any program reading that file, and
every other view keeps reading on its own thread. Two rejected ways
detected it instead, a time after which a shared worker counted as stuck
and a limit on a shared queue; the Human rejected both as arbitrary (how
long is too long, how many is too many), and both needed a number that a
slow but working disk, or a page of many images, could cross. So there
is no clock here (nothing waits on one, D57, and nothing needs to read
one), no rule of how long a thread has been busy, and no limit on the
queue's length. The queue is bounded by what the page itself asks for:
a page of at most 4 MiB names only so many images, and the bytes read
for them are held to the page's budget (`markdown::PAGE_BUDGET`, 64 MiB;
`markdown.md`, "Serving the view"); a page that asks for
thousands of images has them answered one after another on its one
thread, rather than starting a thread for each (the security review's
fan-out, where a thread per request had reached 270 threads).

What this costs, stated plainly. A thread stuck in the kernel stays
there until its read returns, which may be never: closing the view
doesn't end it. Closing drops the view's channel, so a thread that is
only waiting for its next job ends at once, and one in the middle of a
read ends once the read returns and the jobs already sent to it have run;
until then it is one thread, holding
nothing of the window's. So the browser's threads grow by one for each
view whose reader is held at once, never by one per request.

How it works:

- **Started on the view's first job.** A reader starts its thread when
  its first job comes (a Markdown view's first job is its page). If the
  thread can't be started, that view's jobs are answered at once, as
  busy, for the rest of its life: a request gets `markdown_busy` (a 503,
  read from nothing), a link is refused (`Busy`); nothing panics. The
  next view starts its own and tries again.
- **Answered in order.** Jobs go to the thread on a channel and are run
  one at a time, in the order sent. A job that panics on the thread is
  caught there, so the thread lives on to take the next.
- **Ended with the view.** `MarkdownReader` is held by main with the
  view (`main.md`, `MarkdownView`); dropping it closes the reader: its
  channel is dropped, so the thread ends once any read under way
  returns and the jobs already sent have run (a download among them,
  which so still ends), and a job that comes after (a request the
  engine still makes) is answered at once as busy. A local web page's reader is held
  by its navigation handler, and closes when the view's handlers are
  dropped with it.
- **Never waiting on the browser's thread.** Sending a job never blocks
  (the channel has no fixed size), and the lock around it is only ever
  taken on the browser's thread, briefly, so it is never held by a
  thread that is reading. Nothing panics there (it is in GLib's
  callback, where a panic can't unwind).

```rust
type MarkdownJob = Box<dyn FnOnce(bool) + Send>;

type Spawn = fn(Box<dyn FnOnce() + Send>) -> std::io::Result<()>;

#[derive(Clone)]
struct Reader {
    state: std::sync::Arc<std::sync::Mutex<Reading>>,
    spawn: Spawn,
}

enum Reading {
    NotYet,
    On(std::sync::mpsc::Sender<MarkdownJob>),
    Closed,
}

pub struct MarkdownReader(Reader);

impl MarkdownReader {
    pub fn new() -> MarkdownReader {
        MarkdownReader(Reader::new(markdown_thread))
    }
}

impl Drop for MarkdownReader {
    fn drop(&mut self) {
        self.0.close();
    }
}

fn markdown_thread(work: Box<dyn FnOnce() + Send>) -> std::io::Result<()> {
    std::thread::Builder::new().name("mako-md".into()).spawn(work).map(drop)
}

impl Reader {
    fn new(spawn: Spawn) -> Reader {
        Reader { state: std::sync::Arc::new(std::sync::Mutex::new(Reading::NotYet)), spawn }
    }

    fn run(&self, job: MarkdownJob) {
        if let Some(job) = self.send(job) {
            job(false);
        }
    }

    fn send(&self, job: MarkdownJob) -> Option<MarkdownJob> {
        let Ok(mut state) = self.state.lock() else { return Some(job) };
        if matches!(*state, Reading::NotYet) {
            let (send, take) = std::sync::mpsc::channel::<MarkdownJob>();
            *state = match (self.spawn)(Box::new(move || read_jobs(&take))) {
                Ok(()) => Reading::On(send),
                Err(_) => Reading::Closed,
            };
        }
        match &*state {
            Reading::On(send) => send.send(job).err().map(|refused| refused.0),
            Reading::NotYet | Reading::Closed => Some(job),
        }
    }

    fn close(&self) {
        if let Ok(mut state) = self.state.lock() {
            *state = Reading::Closed;
        }
    }
}

fn read_jobs(take: &std::sync::mpsc::Receiver<MarkdownJob>) {
    while let Ok(job) = take.recv() {
        let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| job(true)));
    }
}

fn markdown_busy(request: &Request<Vec<u8>>) -> Response<Cow<'static, [u8]>> {
    testlog::event!("markdown-request", { "url": request.uri().to_string(), "status": 503, "refused": "Busy" });
    markdown_response(503, "text/plain", viewer::markdown::CSP, b"busy".to_vec())
}
```

In a test-hooks build, `MAKO_TEST_MARKDOWN_SCRIPT` puts scripts into
the page, which `to_html` never would, so the tests can see that none
runs (`markdown-viewer`'s scenario): an inline `script` and an image
whose `onerror` handler sets the title (its address, `x`, is refused).
Set to `bare`, the page is served with no policy at all, header or
`meta`, so only the view's own switch keeps them from running; set to
anything else, with the policy as always. A plain build has no such
hook.

```rust
#[cfg(feature = "test-hooks")]
fn with_test_script(body: Vec<u8>, page: bool) -> (Vec<u8>, bool) {
    let Some(mode) = std::env::var("MAKO_TEST_MARKDOWN_SCRIPT").ok().filter(|_| page) else { return (body, false) };
    let bare = mode == "bare";
    let mut html = String::from_utf8_lossy(&body).into_owned();
    if bare {
        let meta = format!("<meta http-equiv=\"Content-Security-Policy\" content=\"{}\">", viewer::markdown::CSP);
        html = html.replace(&meta, "");
    }
    let scripts = "<script>document.title = 'script ran';</script><img src=\"x\" onerror=\"document.title = 'handler ran'\">";
    (html.replace("</main>", &format!("{scripts}</main>")).into_bytes(), bare)
}
```

`read_for_editing` reads a Markdown page's file for the editor (W5) on
the page's reader, as every read of its files is, by the viewer's own
steps (`Reach::read`: bounded by its folder, a plain file, at most
`MAX_BYTES`; a page made from a link whose name now leads elsewhere,
`Reach::moved`, is not read), and sends the bytes to main as `MarkdownRead`, with the
file's address, or the sentence for why there are none. A reader that
can't take the job answers at once that the file couldn't be read.

```rust
pub fn read_for_editing(reader: &MarkdownReader, reach: viewer::markdown::Reach, url: String, to: &ViewSender) {
    use viewer::markdown::Read;
    let (to, judged) = (to.clone(), reach.is_judged());
    reader.0.run(Box::new(move |read| {
        let read = match read.then(|| if reach.moved() { Read::Unreadable } else { reach.read() }) {
            Some(Read::Bytes(bytes)) => Ok(bytes),
            Some(Read::TooLarge) => Err("This file is too large to edit: it is over 4 MB.".to_string()),
            Some(Read::Unreadable) | None => Err("This file couldn't be read.".to_string()),
        };
        testlog::event!("markdown-read", { "entry": to.key.page, "url": url, "ok": read.is_ok() });
        to.send(ViewEvent::MarkdownRead { url, judged, read });
    }));
}
```

`save_download` writes a Markdown page's text as a download (W5, task 3,
D226: saving is downloading), in `folder` (the downloads folder,
`downloads_folder`, made if it is missing), under `name`, the page's
file's own name, numbered as a download's is when that name is taken
there (`numbered`: `notes.md`, then `notes (1).md`). The text is the one
being edited (`DownloadText::Edited`, its bytes), or else the file's,
read here for this download alone (`DownloadText::File`): read as the
editor reads it, by the viewer's own steps (`Reach::read`; a page made
from a link whose name now leads elsewhere is not read), and written with
its line endings put back (`editor::Buffer::from_file`, then `bytes`,
E9), so a file downloaded unedited is its bytes again. Nothing of that
read is kept: the page's later renders and Reloads read the file as
before. It runs on the page's reader, as every file of the page is read
there, so a stalled disk holds that page alone. It sends the path and the
bytes written, or why it failed, as `Saved`, whatever happened: with no
downloads folder (no home folder), with a read or a write that failed, and
with a job that panicked (`unpanicked`). The job runs even if the view
is gone by then (a closed reader still runs the jobs already sent it),
and main takes `Saved` whatever became of the view (`main.md`, "The
event loop"), so a download listed as started always ends. Mako writes
nothing else of the page: the original is never opened for writing.

```rust
pub enum DownloadText {
    Edited(Vec<u8>),
    File,
}

pub fn save_download(
    reader: &MarkdownReader, folder: Option<PathBuf>, name: OsString, text: DownloadText, reach: viewer::markdown::Reach, to: &ViewSender,
    n: u64,
) {
    let to = to.clone();
    reader.0.run(Box::new(move |read| {
        let saved = if read { unpanicked(|| download(folder.as_deref(), &name, text, &reach)) } else { Err("busy".to_string()) };
        testlog::event!("markdown-download", {
            "entry": to.key.page, "n": n, "saved": saved.as_ref().map(|(p, _, _)| p).ok(), "way": saved.as_ref().map(|(_, _, way)| way).ok(),
            "error": saved.as_ref().err(),
        });
        to.send(ViewEvent::Saved { n, saved: saved.map(|(path, bytes, _)| (path, bytes)) });
    }));
}

fn unpanicked<T>(work: impl FnOnce() -> Result<T, String>) -> Result<T, String> {
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(work)).unwrap_or_else(|_| Err("The download stopped.".to_string()))
}
```

`download` is one download's work. The copy is given the original's
permission bits, as far as the user's file mode mask allows (a new
file's `mode`, which the mask then narrows), so a private note (0600)
stays private in the downloads folder; where there is no original to
look at (`original`: a new document has none, and a link-made page whose
name leads elsewhere is not looked at) or it is gone, the copy is made
as any new file is (0666, narrowed by the mask).

```rust
fn download(folder: Option<&Path>, name: &OsStr, text: DownloadText, reach: &viewer::markdown::Reach) -> Result<(PathBuf, u64, Move), String> {
    use std::os::unix::fs::PermissionsExt as _;
    #[cfg(feature = "test-hooks")]
    download_gate_for_test();
    #[cfg(feature = "test-hooks")]
    let failure = download_failure_for_test();
    #[cfg(feature = "test-hooks")]
    if failure.as_deref() == Some("panic") {
        panic!("MAKO_TEST_DOWNLOAD_FAIL");
    }
    let folder = folder.ok_or_else(|| "There is no downloads folder.".to_string())?;
    let bytes = match text {
        DownloadText::Edited(bytes) => bytes,
        DownloadText::File => file_text(reach)?,
    };
    let original = original(reach).and_then(|file| std::fs::metadata(file).ok());
    let mode = original.map_or(0o666, |m| m.permissions().mode() & 0o777);
    write_new(folder, name, mode, |file| {
        use std::io::Write as _;
        #[cfg(feature = "test-hooks")]
        if failure.as_deref() == Some("write") {
            file.write_all(&bytes[..bytes.len() / 2])?;
            return Err(std::io::Error::other("MAKO_TEST_DOWNLOAD_FAIL"));
        }
        file.write_all(&bytes)
    })
}

fn original(reach: &viewer::markdown::Reach) -> Option<&Path> {
    (!reach.is_new() && !reach.moved()).then(|| reach.file())
}

fn file_text(reach: &viewer::markdown::Reach) -> Result<Vec<u8>, String> {
    use viewer::markdown::Read;
    match if reach.moved() { Read::Unreadable } else { reach.read() } {
        Read::Bytes(bytes) => viewer::editor::Buffer::from_file(&bytes)
            .map(|(buffer, endings)| buffer.bytes(endings))
            .ok_or_else(|| "This file is too large to download: it is over 4 MB.".to_string()),
        Read::TooLarge => Err("This file is too large to download: it is over 4 MB.".to_string()),
        Read::Unreadable => Err("This file couldn't be read.".to_string()),
    }
}
```

`write_new` makes the download all or nothing: a write that fails (a
full disk, a quota, a failed sync) leaves no file behind, never a
truncated one under a plain name. The bytes are written (`write`) to a
hidden file of its own in the same folder (`part_file`, made new, with
the copy's `mode`) and synced, and only then given their name, numbered,
by a move that doesn't write over a file already there (`move_new`,
with its limits below): a name taken between its numbering and the move
is numbered again, so nothing already in the folder is written over, the
page's own file among them when the downloads folder is its folder. On
any error the hidden file is deleted (`Part`, on its drop, a panic's
too). After a move it is still deleted if it is still there (a move by
link whose removal of the old name failed): that removal is tried once
more on the way out, and if it fails again the hidden file stays, as
`Part` can't say so. A browser ended in the middle of the write leaves
the hidden file, never a plain one. It returns the copy's path, its
bytes, and the way it was moved (`Move`), which `save_download` logs as
`way`. `write_new_by` is the same with the move given, for the tests.

```rust
fn write_new(
    folder: &Path, name: &OsStr, mode: u32, write: impl FnOnce(&mut std::fs::File) -> std::io::Result<()>,
) -> Result<(PathBuf, u64, Move), String> {
    write_new_by(folder, name, mode, write, move_new)
}

fn write_new_by(
    folder: &Path, name: &OsStr, mode: u32, write: impl FnOnce(&mut std::fs::File) -> std::io::Result<()>,
    move_to: impl Fn(&Path, &Path) -> std::io::Result<Move>,
) -> Result<(PathBuf, u64, Move), String> {
    let text = |e: std::io::Error| e.to_string();
    std::fs::create_dir_all(folder).map_err(text)?;
    let (mut file, mut part) = part_file(folder, mode).map_err(text)?;
    write(&mut file).and_then(|()| file.sync_all()).map_err(text)?;
    let bytes = file.metadata().map_err(text)?.len();
    drop(file);
    let from = part.0.clone().unwrap_or_default();
    for _ in 0..1000 {
        let path = numbered(folder, name);
        match move_to(&from, &path) {
            Ok(way) => {
                if std::fs::symlink_metadata(&from).is_err() {
                    part.0 = None;
                }
                return Ok((path, bytes, way));
            }
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {}
            Err(e) => return Err(e.to_string()),
        }
    }
    Err("no free name".to_string())
}

struct Part(Option<PathBuf>);

impl Drop for Part {
    fn drop(&mut self) {
        if let Some(path) = self.0.take() {
            let _ = std::fs::remove_file(path);
        }
    }
}

fn part_file(folder: &Path, mode: u32) -> std::io::Result<(std::fs::File, Part)> {
    use std::os::unix::fs::OpenOptionsExt as _;
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    loop {
        let k = NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let path = folder.join(format!(".mako-download-{}-{k}", std::process::id()));
        match std::fs::OpenOptions::new().write(true).create_new(true).mode(mode).open(&path) {
            Ok(file) => return Ok((file, Part(Some(path)))),
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {}
            Err(e) => return Err(e),
        }
    }
}
```

`move_new` gives a file a new name in its folder, and fails as
`AlreadyExists` if that name is taken. It tries three ways in turn
(`Move`), each where the one before can't be done on the folder's file
system, and says which it took:

1. `Rename`: one call to the system, `renameat2` with `RENAME_NOREPLACE`
   on Linux and `renamex_np` with `RENAME_EXCL` on macOS (unchecked on a
   Mac). An older file system answers that it doesn't know the flag
   (`EINVAL`, `ENOSYS`, `ENOTSUP`, `EOPNOTSUPP`).
2. `Link`: the file linked under the new name, which fails as
   `AlreadyExists` where the name is taken, and its old name removed
   (`link_new`, which doesn't report a removal that fails; `write_new`
   tries it once more). A file system with no hard links (vboxsf, some
   9p, FAT and exFAT, some SMB shares on macOS) answers `EPERM`,
   `ENOTSUP`, `EOPNOTSUPP` or `ENOSYS`.
3. `Reserve`: the name taken first by an empty file of its own, made new
   (`AlreadyExists` where the name is taken), then the file renamed over
   that placeholder (`reserve_new`). The rename replaces whatever is
   under the name by then: the placeholder, unless another program wrote
   that name in the moment between. If the rename fails, the name is
   removed, the placeholder or, in that same moment, the other program's
   file. A browser ended between the two leaves the empty placeholder
   under the real name. Only this way has these gaps; the first two
   have none.

In a test-hooks build `MAKO_TEST_DOWNLOAD_MOVE` set to `link` or
`reserve` starts at that way, as on a file system without the ones
before it (`markdown-download-fail`'s scenario).

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, serde::Serialize)]
#[serde(rename_all = "lowercase")]
enum Move {
    Rename,
    Link,
    Reserve,
}

fn move_new(from: &Path, to: &Path) -> std::io::Result<Move> {
    move_from(from, to, first_move())
}

fn first_move() -> Move {
    #[cfg(feature = "test-hooks")]
    match std::env::var("MAKO_TEST_DOWNLOAD_MOVE").as_deref() {
        Ok("link") => return Move::Link,
        Ok("reserve") => return Move::Reserve,
        _ => {}
    }
    Move::Rename
}

fn move_from(from: &Path, to: &Path, first: Move) -> std::io::Result<Move> {
    let answers = |e: &std::io::Error, codes: &[i32]| e.raw_os_error().is_some_and(|code| codes.contains(&code));
    if first <= Move::Rename {
        match rename_no_replace(from, to) {
            Err(e) if answers(&e, &[libc::EINVAL, libc::ENOSYS, libc::ENOTSUP, libc::EOPNOTSUPP]) => {}
            done => return done.map(|()| Move::Rename),
        }
    }
    if first <= Move::Link {
        match link_new(from, to) {
            Err(e) if answers(&e, &[libc::EPERM, libc::ENOSYS, libc::ENOTSUP, libc::EOPNOTSUPP]) => {}
            done => return done.map(|()| Move::Link),
        }
    }
    reserve_new(from, to).map(|()| Move::Reserve)
}

fn rename_no_replace(from: &Path, to: &Path) -> std::io::Result<()> {
    #[cfg(any(target_os = "linux", target_os = "macos"))]
    {
        use std::os::unix::ffi::OsStrExt as _;
        let c = |p: &Path| std::ffi::CString::new(p.as_os_str().as_bytes()).map_err(|_| std::io::Error::from(std::io::ErrorKind::InvalidInput));
        let (f, t) = (c(from)?, c(to)?);
        // SAFETY: both are NUL-terminated paths that live through the call.
        #[cfg(target_os = "linux")]
        let r = unsafe { libc::renameat2(libc::AT_FDCWD, f.as_ptr(), libc::AT_FDCWD, t.as_ptr(), libc::RENAME_NOREPLACE) };
        // SAFETY: as above.
        #[cfg(target_os = "macos")]
        let r = unsafe { libc::renamex_np(f.as_ptr(), t.as_ptr(), libc::RENAME_EXCL) };
        if r == 0 { Ok(()) } else { Err(std::io::Error::last_os_error()) }
    }
    #[cfg(not(any(target_os = "linux", target_os = "macos")))]
    Err(std::io::Error::from_raw_os_error(libc::ENOSYS))
}

fn link_new(from: &Path, to: &Path) -> std::io::Result<()> {
    std::fs::hard_link(from, to)?;
    let _ = std::fs::remove_file(from);
    Ok(())
}

fn reserve_new(from: &Path, to: &Path) -> std::io::Result<()> {
    std::fs::OpenOptions::new().write(true).create_new(true).open(to)?;
    std::fs::rename(from, to).inspect_err(|_| {
        let _ = std::fs::remove_file(to);
    })
}
```

`MAKO_TEST_DOWNLOAD_FAIL`, in a test-hooks build, makes every Markdown
download fail on its reader: set to `write`, its write stops halfway
with an error, as a full disk would; set to `panic`, the job panics
(`markdown-download-fail`'s scenario).

```rust
#[cfg(feature = "test-hooks")]
fn download_failure_for_test() -> Option<String> {
    std::env::var("MAKO_TEST_DOWNLOAD_FAIL").ok()
}
```

`MAKO_TEST_DOWNLOAD_GATE`, in a test-hooks build, names a named pipe
that every Markdown download's job opens and reads to its end before it
writes, logged as `markdown-download-gate`: the write waits there,
holding its page's reader, until the test opens the pipe for writing and
closes it (`markdown-unsaved-leave-write`'s scenario: a view that goes
while its Download is being written). It waits on the pipe, not a timer.

```rust
#[cfg(feature = "test-hooks")]
fn download_gate_for_test() {
    use std::io::Read as _;
    if let Some(gate) = std::env::var_os("MAKO_TEST_DOWNLOAD_GATE") {
        testlog::event!("markdown-download-gate", {});
        if let Ok(mut fifo) = std::fs::File::open(gate) {
            let _ = fifo.read_to_end(&mut Vec::new());
        }
    }
}
```

`MAKO_TEST_MARKDOWN_BUSY`, in a test-hooks build, set to `<prefix>:<n>`,
answers the first `n` documents asked whose last path part starts with
`<prefix>` as busy, as a reader that couldn't take them would
(`markdown-render-busy`'s scenario: a render that ends busy leaves the
next one free to start).

```rust
#[cfg(feature = "test-hooks")]
fn busy_for_test(request: &Request<Vec<u8>>) -> bool {
    static ANSWERED: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let Some((prefix, n)) = std::env::var("MAKO_TEST_MARKDOWN_BUSY").ok().and_then(|v| {
        let (prefix, n) = v.split_once(':')?;
        Some((prefix.to_string(), n.parse::<u64>().ok()?))
    }) else {
        return false;
    };
    let address = request.uri().to_string();
    let ours = is_document(request) && address.rsplit('/').next().is_some_and(|last| last.starts_with(&prefix));
    ours && ANSWERED.fetch_add(1, std::sync::atomic::Ordering::SeqCst) < n
}
```

`MAKO_TEST_MARKDOWN_STALL`, in a test-hooks build, holds a reader as a
read from a mount that has stopped answering would: set to
`<prefix>:<seconds>`, a request, or a local page's followed link to a
`.md` file, whose last path part starts with `<prefix>` holds its
view's reader that many seconds before it is answered, logged as
`markdown-stall` (`markdown-stall`'s scenario).

```rust
#[cfg(feature = "test-hooks")]
fn stall_for_test(address: &str) {
    let Some((prefix, secs)) = std::env::var("MAKO_TEST_MARKDOWN_STALL").ok().and_then(|v| {
        let (prefix, secs) = v.split_once(':')?;
        Some((prefix.to_string(), secs.parse::<u64>().ok()?))
    }) else {
        return;
    };
    if address.rsplit('/').next().is_some_and(|last| last.starts_with(&prefix)) {
        testlog::event!("markdown-stall", { "url": address });
        std::thread::sleep(std::time::Duration::from_secs(secs));
    }
}
```

### The saved store

Trusted pages keep their site data in WebKit's own saved store (D167),
one for all of them, as a browser's normal pages share one: cookies,
local storage, the cache. WebKit chooses its format; on Linux the browser
names its folder, `web-data` in the data folder, and on macOS WebKit's
default store keeps its data where WebKit chooses for the app
(`macos.md`).
`SavedStore` is that store as the rest of the browser sees it: the
folder, the downloads (which must follow the store's downloads once, as
every content view's), and the platform's context for it
(`SavedContext`), made the first time a trusted page or a clear needs it
and kept to the end, so a run that is never trusted makes nothing on
disk.

Trusted pages' icons are kept in its folder's `icons` (`ICONS_FOLDER`,
D170): WebKitGTK's favicon database on Linux, the browser's own files on
macOS.

```rust
const SAVED_FOLDER: &str = "web-data";

pub struct SavedStore {
    dir: PathBuf,
    downloads: Downloads,
    context: RefCell<Option<crate::wrapper::SavedContext>>,
}
```

What can be cleared of it (D180's Clear Browsing Data…, whose third
choice, the history, is the browser's own file, `ui::History`): its
cookies and site data together (the coordinator's ruling, 2026-11-23, by
Familiarity): cookies, local and session storage, IndexedDB, service
workers and every other kind of website data the engine keeps, but the
cache and the list of sites that asked for HTTPS only (HSTS); and with
them the browser's own kept sign-ins for trusted pages
(`forget_sign_ins`), which happens before the engine is asked and stands
even if the clear then fails. WebKit's own copy of a sign-in for the
session is left as WebKit keeps it (the coordinator's option C, 2026-11-23,
following the Human's F5: kept as WebKit does it; logged for the Human,
with ending the trusted pages or answering without WebKit's copy as the
alternatives). A known limit on Linux: WebKitGTK has no public call that
clears a session's credentials, and the copy is the shared trusted
store's, not a view's, so until quit every trusted page that meets the
same protection space (host, port and realm) is still sent the credentials after the clear, with no box, views
made after the clear included (the `clear-data` scenario checks both as
they are). On macOS, whether
WebKit's copy goes with the store's data is unchecked. Or its cache,
the other choice. Cookies and
site data are what Chrome and Firefox clear under that name. HSTS is
where Mako differs: it never clears it, on either system, because macOS
has no public type for it and the two systems should behave the same
(as far as was checked, Chrome clears it with the cache and Firefox with
both, unconfirmed). Keeping it costs little, since public sites are reached over
HTTPS only anyway (D9). That HSTS survives a clear is unchecked: the test
server sends no HSTS header on a host whose certificate WebKit trusts,
and D9 refuses the plain-HTTP address that would show an upgrade. Each is cleared by the engine's own call,
which answers when it is done. Clear Browsing Data… names them (D180,
`main.md`, "The popup"), as the test hooks' `clear` step does.

```rust
#[derive(Clone, Copy, Debug)]
pub enum WebData {
    Cookies,
    Cache,
}

impl WebData {
    pub fn name(self) -> &'static str {
        match self {
            WebData::Cookies => "cookies",
            WebData::Cache => "cache",
        }
    }
}
```

`context` gives the store's context, making it if it isn't made yet
(`saved_context`), and lends it for as long as the caller holds it: a
view is built on it while it is held. A context that can't be made is
an error for the view being built, or the clear, and is tried again the
next time. `clear` clears one of the two and calls `done` with how it
went.

```rust
impl SavedStore {
    pub fn new(data: &Path, downloads: &Downloads) -> SavedStore {
        SavedStore { dir: data.join(SAVED_FOLDER), downloads: downloads.clone(), context: RefCell::new(None) }
    }

    fn context(&self) -> wry::Result<RefMut<'_, crate::wrapper::SavedContext>> {
        if self.context.borrow().is_none() {
            let made = crate::wrapper::saved_context(&self.dir, &self.downloads)?;
            *self.context.borrow_mut() = Some(made);
        }
        Ok(RefMut::map(self.context.borrow_mut(), |c| c.as_mut().expect("made above")))
    }

    pub fn clear(&self, what: WebData, done: impl FnOnce(Result<(), String>) + Send + 'static) {
        match self.context() {
            Ok(context) => context.clear(what, done),
            Err(e) => done(Err(e.to_string())),
        }
    }
}
```

`forget_icons` deletes the trusted pages' kept icons, for Clear history
(`main.md`, "Clearing what trusted mode keeps"): the platform's
`forget_kept_icons`, given the icons' folder and the store's context if
it has been made this run, without making it (a run that was never
trusted needn't start one to delete files).

```rust
const OLD_ICONS_FOLDER: &str = "icons";

impl SavedStore {
    pub fn forget_old_icons(&self) -> Result<(), String> {
        let old = self.dir.join(OLD_ICONS_FOLDER);
        let removed = match std::fs::symlink_metadata(&old) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(()),
            Err(e) => return Err(e.to_string()),
            Ok(m) if m.is_dir() => std::fs::remove_dir_all(&old),
            Ok(_) => std::fs::remove_file(&old),
        };
        removed.map_err(|e| e.to_string())?;
        testlog::event!("old-icons-deleted", {});
        Ok(())
    }
}
```


A drop on a web page works only on an element that takes it (D97, D144):
a navigation of the view to exactly the address dropped is refused, once,
and other navigations leave the mark (`ViewNavigator::refuses_drop`, in
`judge` below). The platform marks that address, in the navigator
`build_content` is given, each in its own way (`linux.md` and `macos.md`,
"Watching drops on a page").

A page opens a new page only on the user's click: WebKit refuses one asked
for without the user's action before any handler hears of it (D20). One it
allows is the page asking for a new page, or the user choosing WebKit's
own "Open Link in New Window" from the link menu (D142), and opens at once
as a new row (D126). Neither engine says whether the new page keeps its link to its
opener, so every one is built on its opener (`build_content`), which keeps
the link wherever the page asked for it, and the engine cuts it wherever
the page didn't (a `target=_blank` link, `noopener`). WebKit needs the new
view back at once, inside its call, and the browser's state is `main.rs`'s,
so `main.rs` gives each view what to do (`NewWindow`): build the new
page's view, keep it, tell the event loop (`AppEvent::Born`), and answer
WebKit with the view (`wrapper::created`), or refuse it (`Deny`). The
request is logged.

A new page for a Markdown or a table file (a local page's `target=_blank`
link to a `.md` or a `.csv`, or its `window.open`) is refused before any view is made: the new
page's own navigation to the file would be refused (`judge`; it is no
link followed in that page), and would leave an empty row. It is logged
as `markdown-refused` (`NewWindow`), and the bar says so, as for a
refused link of the page.

So is a new page for a new document's address (`mako-new:`, W5), which
only the browser's New Markdown makes: a row holding it would open the
user's document there. It is logged as a refused navigation
(`Refuse(NewDocument)`), and the bar says why.

```rust
pub type NewWindow = Rc<dyn Fn(String, &NewWindowFeatures) -> NewWindowResponse>;
```

```rust
fn open_new_window(to: &ViewSender, open: NewWindow) -> impl Fn(String, NewWindowFeatures) -> NewWindowResponse + 'static {
    let to = to.clone();
    move |url, features| {
        testlog::event!("new-window", { "entry": to.key.page, "url": url });
        if let Some(file) = ViewerFile::of(&url) {
            testlog::event!("markdown-refused", { "entry": to.key.page, "url": url, "why": "NewWindow" });
            to.send(ViewEvent::Refused(file.refused(ui::LinkWhy::NewWindow)));
            return NewWindowResponse::Deny;
        }
        if viewer::markdown::is_new_document(&url) {
            testlog::event!("navigation", { "entry": to.key.page, "url": url, "decision": "Refuse(NewDocument)" });
            to.send(ViewEvent::Refused(ui::Refused::Policy(viewer::Reason::NewDocument)));
            return NewWindowResponse::Deny;
        }
        open(url, &features)
    }
}
```

A download goes to the system's Downloads folder (D94), which wry finds
through the `dirs` crate (the XDG setting on Linux) and names the file in,
numbering it if the name is taken, unless the user chose another in the
settings (D180's Downloads folder; `set_downloads_folder`, below). Each
platform's download hook calls `in_downloads_folder` with the path wry
chose, which makes sure of three things wry doesn't:

- **The folder is the user's choice** while there is one and it is
  there: the download goes to the chosen folder, with wry's name,
  numbered there. A chosen folder that isn't there at the time (a drive
  unplugged) is passed over for the system's, as with no choice, so the
  download still lands in a Downloads folder, as Chrome falls back to its
  default when its chosen folder is gone.
- **There is a Downloads folder** (D112). When the system names none, or
  names one that doesn't exist, wry would save in the working folder, or
  fail. Instead the download goes to `~/Downloads`, created if need be.
- **The file is in it** (D123). wry joins the site's suggested name to its
  folder, so a name that isn't a plain file name (`..`, `.`, empty) ends up
  in the folder above. Such a path no longer has wry's folder as its
  parent, and that is how it is told apart: its file is named `download`
  instead.

A path that is wry's folder and a plain file name (`ui::plain_file_name`),
written out exactly so, no longer than a file name may be (`MAX_NAME`),
and wry's folder is the Downloads folder, is left
as it is: wry's name and numbering stand. The comparison is of the text of
the path, not of its parts, which would take `x/.` and `x/` for `x`.
Otherwise the file gets wry's plain name, or `download`, in the Downloads
folder, with any number wry gave it in its own folder taken off
(`unnumbered`, below), and numbered afresh there as wry numbers names
(`numbered`): a name wry numbered because the system's folder had it is
numbered only if the folder it is saved to has it too. Last, the path is
checked the same way to be a plain name directly in the Downloads folder
(`directly_in`). The hook says whether the download may go ahead: not when
there is no home folder or `~/Downloads` can't be made, nor when that last
check fails, so a download never lands anywhere else. wry then cancels it,
and the list shows it failed: the user didn't cancel it. `placed` does
all this for wry's folder and the Downloads folder as given, so the
tests can give their own.

```rust
pub fn in_downloads_folder(path: &mut PathBuf) -> bool {
    let set = dirs::download_dir();
    let wry_folder = set.clone().or_else(|| std::env::current_dir().ok());
    let chosen = CHOSEN_DOWNLOADS.with(|c| c.borrow().clone()).filter(|d| d.is_dir());
    let Some(folder) = chosen.or_else(|| set.filter(|d| d.is_dir())).or_else(home_downloads) else { return false };
    placed(path, wry_folder.as_deref(), &folder)
}

fn placed(path: &mut PathBuf, wry_folder: Option<&Path>, folder: &Path) -> bool {
    let name = wry_folder.and_then(|w| directly_in(path, w).map(|n| (w, n.to_os_string())));
    let too_long = name.as_ref().is_some_and(|(_, n)| n.len() > MAX_NAME);
    if name.is_none() || too_long || wry_folder != Some(folder) {
        let name = name.map_or_else(|| OsString::from("download"), |(w, n)| unnumbered(w, &n));
        *path = numbered(folder, &name);
    }
    directly_in(path, folder).is_some()
}
```

`unnumbered` undoes wry's numbering of `name` in wry's folder, so a name
numbered there is numbered afresh in the folder the file is saved to
(`numbered`): wry gave "name (k).ext" only because "name.ext" and "name
(1).ext" to "name (k-1).ext" were all in its folder (it tries them in
turn), so a name of that shape whose forerunners are all there is taken
for wry's numbering of "name.ext", and any other name is the site's
own: wry writes its number with no leading zero, so "name (01).ext" is
the site's.
wry puts the number before the suggested name's first dot, and the part
before that dot has none, so the number sits before the first dot of
the name wry gave. A name that isn't UTF-8 is left as it is. A site
that suggests a numbered name itself ("notes (3).txt") while its
forerunners happen to all be in the system's folder is saved as
"notes.txt" (numbered if need be): the one case this can't tell apart,
and the file is still saved under a free name.

```rust
fn unnumbered(wry_folder: &Path, name: &OsStr) -> OsString {
    let Some(text) = name.to_str() else { return name.to_os_string() };
    let (stem, ext) = text.split_once('.').map_or((text, String::new()), |(s, e)| (s, format!(".{e}")));
    let Some((base, n)) = stem.strip_suffix(')').and_then(|s| s.rsplit_once(" (")) else { return name.to_os_string() };
    let Some(k) = n.parse::<u32>().ok().filter(|k| *k >= 1 && !n.starts_with('0') && n.bytes().all(|b| b.is_ascii_digit())) else {
        return name.to_os_string();
    };
    let forerunner = |i: u32| if i == 0 { format!("{base}{ext}") } else { format!("{base} ({i}){ext}") };
    if (0..k).all(|i| wry_folder.join(forerunner(i)).exists()) {
        OsString::from(forerunner(0))
    } else {
        name.to_os_string()
    }
}
```

The folder the user chose is kept here for the download hooks, which wry
calls with nothing of the browser's in reach: one per thread, the main
thread's being the browser's, where wry calls the hooks and main sets it
(`set_downloads_folder`, from the settings at launch and on each
change). `downloads_folder` is the folder the next download goes to, for
the Settings window to show: the chosen one while it is there, else the
system's, else `~/Downloads` (which isn't made just to be shown).

```rust
thread_local! {
    static CHOSEN_DOWNLOADS: RefCell<Option<PathBuf>> = const { RefCell::new(None) };
}

pub fn set_downloads_folder(folder: Option<PathBuf>) {
    CHOSEN_DOWNLOADS.with(|c| *c.borrow_mut() = folder);
}

pub fn downloads_folder() -> Option<PathBuf> {
    let chosen = CHOSEN_DOWNLOADS.with(|c| c.borrow().clone()).filter(|d| d.is_dir());
    chosen.or_else(|| dirs::download_dir().filter(|d| d.is_dir())).or_else(|| Some(dirs::home_dir()?.join("Downloads")))
}
```

`directly_in` is the path's file name when the path is exactly `folder`
and that plain name, as text, and `None` otherwise.

```rust
fn directly_in<'a>(path: &'a Path, folder: &Path) -> Option<&'a OsStr> {
    let name = path.file_name().filter(|n| ui::plain_file_name(n))?;
    (path.as_os_str() == folder.join(name).as_os_str()).then_some(name)
}
```

`~/Downloads`, made if it isn't there, or `None` when there is no home
folder or it can't be made.

```rust
fn home_downloads() -> Option<PathBuf> {
    let folder = dirs::home_dir()?.join("Downloads");
    std::fs::create_dir_all(&folder).ok()?;
    Some(folder)
}
```

`numbered` is wry's own numbering, for the folder wry didn't look in: the
name as it is if no file has it, and otherwise "name (1).ext", "name
(2).ext" and so on, the number put before the first dot, as wry puts it.
A name is taken by anything there under it, a link included, even one
that leads nowhere (`symlink_metadata`, which doesn't follow it): a broken
link named as the file is passed over, not taken for a free name that
can't then be made. Each name it tries is fitted to the longest a file name may be
(`fitted`, D136).

```rust
fn numbered(folder: &Path, name: &OsStr) -> PathBuf {
    let name = name.to_string_lossy();
    let (base, ext) = name.split_once('.').map_or((&*name, String::new()), |(b, e)| (b, format!(".{e}")));
    let mut path = folder.join(fitted(&name, "", &format!("{base}{ext}")));
    let mut n = 1;
    while std::fs::symlink_metadata(&path).is_ok() {
        let suffix = format!(" ({n})");
        path = folder.join(fitted(&name, &suffix, &format!("{base}{suffix}{ext}")));
        n += 1;
    }
    path
}
```

A file name may be at most 255 bytes, on Linux's file systems and on
macOS's. WebKitGTK writes a download to its name with `.wkdownload` added
until it ends (seen in the `downloads` scenario), and a name within 255
bytes but not within 255 with that added still fails: so the names given
are kept that much shorter, which is short enough on macOS too.

```rust
const MAX_NAME: usize = 255 - ".wkdownload".len();
```

`fitted` is `whole`, the name tried (with its number `suffix`, if any),
when it fits. Otherwise the name is shortened from `name`, the name
before numbering, as D136 asks: its extension (from its last dot) is
kept, and the part before it is cut at a whole character and marked with
"…", followed by the number, so the whole fits. An "extension" too long to
leave room for one character before it isn't kept: the name is then cut
as if it had none.

```rust
fn fitted(name: &str, suffix: &str, whole: &str) -> String {
    if whole.len() <= MAX_NAME {
        return whole.to_string();
    }
    const MARK: &str = "…";
    let fixed = MARK.len() + suffix.len();
    let (stem, ext) = match name.rfind('.') {
        Some(i) if i > 0 && fixed + (name.len() - i) < MAX_NAME => name.split_at(i),
        _ => (name, ""),
    };
    let end = stem.floor_char_boundary(MAX_NAME - fixed - ext.len());
    format!("{}{MARK}{suffix}{ext}", &stem[..end])
}
```

A download's response promises the file's length only when its bytes are
the file's: with no `Content-Encoding`, or one that is empty or
`identity`. With any other (gzip, say) the length is that of the encoded
bytes, while WebKit writes the decoded ones, so no total is shown and the
download ends as WebKit says (D128). `plain_encoding` is that rule, given
the response's `Content-Encoding` if it has one, for both platforms.

```rust
pub fn plain_encoding(encoding: Option<&str>) -> bool {
    encoding.is_none_or(|e| {
        let e = e.trim();
        e.is_empty() || e.eq_ignore_ascii_case("identity")
    })
}
```

A page's title is passed on, for the navigator to show.

```rust
fn pass_title(to: &ViewSender) -> impl Fn(String) + 'static {
    let to = to.clone();
    move |title| to.send(ViewEvent::Title(title))
}
```

wry reports a load as `Started` when it commits (on Linux, from WebKit's
committed event), on both platforms. The commit is recorded in the
navigator right here, inside the engine's callback, so the page showing is
known as soon as the engine has it. The event then goes to the event loop
as well, saying whether the navigator took the commit for that of a
navigation the user started.

A commit that is WebKit swapping a page the browser asked for for a
blank one (a page on a port the engine won't load from,
`ViewNavigator::swapped_for`, `ui.md`) is a load that failed, though the engine reported no failure:
after the commit, which main records as any (the blank page is what the
view shows, and the page before is gone, as in Chrome), the failure is
sent as a failed load's (`LoadFailed`), so main shows the failed load's
error page over the blank page, naming the address asked for, with
Back and Reload as on any failed load's error page (`main.md`, "Refused
addresses"). It is logged (`blank-swap`). Its kind is `Other`, the
generic one, with no message of the engine's, since the engine gave
none: the page says the page couldn't be loaded, and guesses no reason
from the address.

```rust
fn record_page_load(to: &ViewSender, nav: &Rc<RefCell<ViewNavigator>>) -> impl Fn(PageLoadEvent, String) + 'static {
    let (to, nav) = (to.clone(), nav.clone());
    move |event, url| {
        let started = matches!(event, PageLoadEvent::Started);
        let swapped = if started { nav.borrow().swapped_for(&url) } else { None };
        let user = started && nav.borrow_mut().commit(&url);
        to.send(ViewEvent::PageLoad { started, user, url });
        if let Some(asked) = swapped {
            testlog::event!("blank-swap", { "entry": to.key.page, "url": asked });
            to.send(ViewEvent::LoadFailed { url: asked, kind: ui::Failure::Other, message: String::new() });
        }
    }
}
```

`judge` is called for every navigation of a content view that has a URL,
whoever started it. A navigation to the address just dropped on the page
is refused first (D144, above), and logged as `Refuse(Dropped)`, with no
notice: the user dropped it, and nothing in the page changed. Otherwise it
is judged by the request policy (`allowed`, below). An allowed navigation
to a Markdown file (`markdown::is_markdown`; a web page can't reach a
`file:` address, so this is a local page's) never goes ahead in the view.
It is judged by the rule for a local page's links (`markdown::opens_from`;
D88 as changed, the Human's ruling of 2026-12-05 06:22, (a)): a `.md` anywhere, from a
link the user followed in the page itself, while the page showing (as
the navigator last committed it) is a local one. Such a file is sent to main (`ViewEvent::OpenMarkdown`, as the
file it resolved to), which opens it in the Markdown viewer in the page's
place (W4), and logged as `markdown-open`. The navigation is refused at
once in the view whatever the answer; a frame's or a script's (no
followed link) is judged at once too, since that needs no disk, and a
followed link's file is opened and judged on the view's own reader
(`Reader`, "One reader per view": one thread for the view, started at
its first such link, held by its navigation handler and ended with it),
so a file on a mount that has stopped answering never holds the
browser's thread, and holds only this page's later links; if the
reader couldn't be started, the link is refused (`Busy`) and the bar
says so.

Since the answer comes later, the page may have moved on by then: the
user typed another address, or a link of the page committed another
page in the same view, which keeps its generation. So the answer
carries the navigation id of the page that asked
(`ViewNavigator::navigation`, the count of the view's commits, as it
was when the link was followed), and main opens the file only if the
view has committed nothing since (`main.md`, `open_markdown_here`); a
late answer is dropped, logged as `markdown-late`, and never replaces
the newer page. Anything else is refused and
logged as `markdown-refused`, with why: a file that isn't Markdown once
resolved, or isn't there, and any `.md` a frame or the page's script asks
for (`Frame`), which would otherwise put a file from anywhere on the disk
in the page's place. A
refused link the user followed says so in the bar; a frame's refusal is
silent, as a frame's load is.

A link to a Markdown file the user opens behind, by a middle click or a
Ctrl/⌘-click (D166), is judged the same way, by the same rule and on the
same reader, and the page stays where it is: the platform says so
(`Followed::Behind`). Allowed, the file is sent as
`ViewEvent::MarkdownBehind`, logged as `markdown-behind`, and main gives
it a lane that waits unloaded until it is selected, named by the link's
text, as any link opened behind (D218; `main.md`, `open_markdown_behind`);
selected, it opens in the Markdown viewer. Its page can't be sent as
`OpenBehind`: a page may never hand the browser a `file:` address
(D147), and this one is handed only because the judge allowed it.
Refused, it is refused as a followed link is, with its notice. The
lane is made whenever the answer comes, even if the page has moved on
since: it replaces nothing, and the user asked for it.

Whether the navigation is a link the user followed in the page itself,
or opened behind, is the platform's to say, from the engine's navigation
action, and it says so around its call to the judge (`judging`): on
Linux, a link
clicked (`LinkClicked`) by the user (`is_user_gesture`); WebKitGTK's
action doesn't say which frame it is for, so a link the user clicks
inside a local frame counts as the page's, while a frame's own load,
which is no click, is refused. On macOS, a link activated
(`WKNavigationTypeLinkActivated`) whose target frame is the main frame
(`targetFrame.isMainFrame`); unchecked: not yet built or run on macOS.
There the rule is weaker than its name: WebKit reports a link the page's
own script clicks (`a.click()`) as `WKNavigationTypeLinkActivated` too,
the same as a user's click, so on macOS "only from a link the user
followed" can't be checked, and a local page's script can open a `.md`
of its own folder or below in the viewer. Not one outside it: WebKit
on macOS reads a local page's folder only (`load_url`) and drops a
navigation out of it before it asks, so a click out of the folder to a
Markdown or table file is reported by the anchoring script instead,
from the user's own click only, and judged here as a followed link; a
click out of the folder to any other file is refused, with its notice
(`ui::Refused::PageFileLink`; `macos.md`, "A local page's links out of
its folder").

A local page's link to any other local file that the user opens behind
opens what a click would open in its place (the Human, 2026-12-05 06:47;
`ui::opens_behind_from`, in main). Where a click out of the page's
folder opens nothing (`behind_in_folder`: macOS, by the ruling of
2026-12-05 06:22, (a)), the file must be a plain file in the page's
folder or below by where it really is (`markdown::behind_file`: its path
decoded and resolved, symbolic links included, against the page's folder
resolved), not by how the link spells it: `..%2F..%2Fx%2Fevil.html` and a
linked folder inside the page's folder both lead out, and a link to the
folder itself (`./`) is no file. That reads the disk, so it is judged on
the view's reader; the page stays where it is whatever the answer, a
file inside is sent as the file it resolved to (`FileBehind`), whose
lane main notes and checks again as it loads, so the read access its
load grants is that file's own folder, never one above the page's; one
outside, or no file, is refused with its notice
(`ui::Refused::PageFileLink`, with why; a reader that couldn't be started
gives `Busy`). On Linux a click out of the folder opens the file (the
known bug), so behind opens it too, and this isn't asked.

A refusal ends the blank-swap record of that address
(`ViewNavigator::refused`, `ui.md`): the hook reports no failure, so
nothing else would end it, and a later blank page would be read as
WebKit's swap of the load.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Followed {
    No,
    Here,
    Behind,
}

thread_local! {
    static FOLLOWED: std::cell::Cell<Followed> = const { std::cell::Cell::new(Followed::No) };
}

pub fn judging<R>(followed: Followed, judge: impl FnOnce() -> R) -> R {
    FOLLOWED.set(followed);
    let judged = judge();
    FOLLOWED.set(Followed::No);
    judged
}

fn judge(to: &ViewSender, nav: &RefCell<ViewNavigator>, reader: &Reader, url: String) -> bool {
    if nav.borrow_mut().refuses_drop(&url) {
        nav.borrow_mut().refused(&url);
        testlog::event!("navigation", { "entry": to.key.page, "url": url, "decision": "Refuse(Dropped)" });
        return false;
    }
    if !allowed(to, url.clone()) {
        nav.borrow_mut().refused(&url);
        return false;
    }
    if let Some(file) = ViewerFile::of(&url) {
        nav.borrow_mut().refused(&url);
        let (page, asked) = {
            let nav = nav.borrow();
            (nav.committed().map(str::to_string), nav.navigation())
        };
        let how = FOLLOWED.get();
        let followed = how != Followed::No;
        let to = to.clone();
        let open = move |read: bool| {
            let judged = if read {
                #[cfg(feature = "test-hooks")]
                if followed {
                    stall_for_test(&url);
                }
                viewer::markdown::opens_from_as(page.as_deref(), &url, followed, file.kind())
            } else {
                Err(viewer::markdown::Refusal::Busy)
            };
            page_markdown(&to, &url, judged, asked, how == Followed::Behind, file);
        };
        if followed {
            reader.run(Box::new(open));
        } else {
            open(true);
        }
        return false;
    }
    if FOLLOWED.get() == Followed::Behind && crate::wrapper::behind_in_folder() && url.starts_with("file:") {
        let page = nav.borrow().committed().map(str::to_string);
        let to = to.clone();
        reader.run(Box::new(move |read| {
            let judged = if read {
                page.as_deref().map_or(Err(viewer::markdown::Refusal::Outside), |p| viewer::markdown::behind_file(p, &url))
            } else {
                Err(viewer::markdown::Refusal::Busy)
            };
            match judged {
                Ok(file) => {
                    testlog::event!("file-behind", { "entry": to.key.page, "url": file, "link": url });
                    to.send(ViewEvent::FileBehind { link: url, file });
                }
                Err(why) => {
                    testlog::event!("navigation", { "entry": to.key.page, "url": url, "decision": "Refuse(PageFileLink)", "why": format!("{why:?}") });
                    to.send(ViewEvent::Refused(ui::Refused::PageFileLink(ui::link_why(why))));
                }
            }
        }));
        return false;
    }
    true
}

fn page_markdown(to: &ViewSender, url: &str, judged: Result<String, viewer::markdown::Refusal>, asked: u64, behind: bool, file: ViewerFile) {
    match judged {
        Ok(file) if behind => {
            testlog::event!("markdown-behind", { "entry": to.key.page, "url": file, "link": url });
            to.send(ViewEvent::MarkdownBehind { link: url.to_string(), file });
        }
        Ok(file) => {
            testlog::event!("markdown-open", { "entry": to.key.page, "url": file });
            to.send(ViewEvent::OpenMarkdown { file, asked: Some(asked) });
        }
        Err(why) => {
            testlog::event!("markdown-refused", { "entry": to.key.page, "url": url, "why": format!("{why:?}") });
            if why != viewer::markdown::Refusal::Frame {
                to.send(ViewEvent::Refused(file.refused(ui::link_why(why))));
            }
        }
    }
}
```

A local page's link to a table file (`grid::is_table`: a CSV, Parquet or
Arrow IPC file) is judged as one to a Markdown file is, by the same rule
(anywhere, from a link the user followed) and on the same reader, and
opens in the grid in the page's place, or behind (W6, the Human,
2026-12-04): it is sent as the same events
(`OpenMarkdown`, `MarkdownBehind`, which carry a viewer's file, the
Markdown viewer's or the grid's; main opens each address in the view
its kind says) and logged under the same names. Without this a local
page's link to a `.csv` would show the file as text in WebKit, and the
page would reopen in the grid after a relaunch, since its saved address
is the file's. A link to a JSON file goes ahead in the web page's view,
as text, as a typed one does. `ViewerFile` says which kind a link's file
is, the name it must have (`opens_from_as`), and which refusal the bar
gives, with why (`ui::link_why`: the file isn't there, is of another
kind, or the link asked for a new window).

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ViewerFile {
    Markdown,
    Table,
}

impl ViewerFile {
    fn of(url: &str) -> Option<ViewerFile> {
        if viewer::markdown::is_markdown(url) {
            Some(ViewerFile::Markdown)
        } else if grid::is_table(url) {
            Some(ViewerFile::Table)
        } else {
            None
        }
    }

    fn kind(self) -> fn(&std::path::Path) -> bool {
        match self {
            ViewerFile::Markdown => viewer::markdown::is_md,
            ViewerFile::Table => grid::opens_by_itself,
        }
    }

    fn refused(self, why: ui::LinkWhy) -> ui::Refused {
        match self {
            ViewerFile::Markdown => ui::Refused::PageMarkdownLink(why),
            ViewerFile::Table => ui::Refused::PageTableLink(why),
        }
    }
}
```

`allowed` checks a URL with the request policy (`viewer::check`, as not
typed), logs the outcome for the tests, and returns whether the request
may go ahead. A refusal is also sent to the event loop with its reason, so
the bar can say why the page didn't go where it tried to. Besides every
navigation (`judge`), on both systems it judges a download chosen from
the link menu, which is no navigation, so that the menu is no way around
the policy (given to `wrapper::build_content`; `linux.md` and `macos.md`,
"Downloading from the link menu"): a refused one isn't downloaded, and
the bar says why, as for a refused click.

```rust
fn allowed(to: &ViewSender, url: String) -> bool {
    let decision = viewer::check(&url, false);
    testlog::event!("navigation", { "entry": to.key.page, "url": url, "decision": format!("{decision:?}") });
    match decision {
        viewer::Decision::Allow => true,
        viewer::Decision::Refuse(reason) => {
            to.send(ViewEvent::Refused(ui::Refused::Policy(reason)));
            false
        }
    }
}
```

### The kept sign-ins

A name and password typed in a page's sign-in box (HTTP Basic or
Digest) are kept in memory, never written, and answer the next request
for the same protection space with no box (M5 T18): the server's
protocol, host and port, its realm, the sign-in scheme, and whether it
is a proxy, which each platform reads from its engine (`linux.md`,
"Dialogs"; `macos.md`, "The sign-in box"). How long, and where they may
be answered, is the switch's (G28), as for cookies (D167; the Human's
ruling R1 at M5's review, 2026-11-23):

- **Trusted**, until quit, in any trusted view, as Safari keeps one
  entered without "Remember", but that clearing cookies forgets them
  (`forget`, D180).
- **Untrusted**, only in the views on the store of the view that was
  asked: its own, and a page it opened, which shares it (D126). They go
  when the last view on that store goes, as its cookies do: so at the
  latest at the first of its row closing, the browser quitting and a
  flip of the switch, and sooner where a row holds more than one page,
  since each page has its own store (per page, stricter than per row). A
  pop-up keeps its opener's, even after the opener's row has closed,
  until the pop-up's own view goes. A kept one whose store has ended is
  never answered, and is dropped at the next keep, answer or clear. On
  Linux the store is the view's WebKit context, which wry frees with the
  view (the `untrusted-store-freed` event shows it). On macOS it is the
  view's configuration's website data store, held weakly: whether WebKit
  frees it when the view closes, or keeps it alive a while (so a kept
  sign-in would stay answerable to a view on that same store, of which
  none is left), is unchecked.

A trusted view's sign-ins and an untrusted view's are kept apart (Q24):
no decision says a password typed in one mode is used in the other.

This is the one copy of the rule. The platforms give a key
(`SignInKey`): where it may be answered (`SignInHolder`: trusted, or the
untrusted store, held weakly, `SignInStore`) and its protection space
(`SignInSpace`); and they keep the list (`KeptSignIns`, theirs a
thread-local, since every request and every answer comes on the main
thread). Each keeps its own credential type.

```rust
enum SignInHolder<S> {
    Trusted,
    Untrusted(S),
}

trait SignInSpace {
    fn same_as(&self, other: &Self) -> bool;
}

trait SignInStore {
    fn alive(&self) -> bool;
    fn same_as(&self, other: &Self) -> bool;
}

struct SignInKey<P, S> {
    holder: SignInHolder<S>,
    space: P,
}

impl<P: SignInSpace, S: SignInStore> SignInKey<P, S> {
    fn is(&self, other: &Self) -> bool {
        self.answers(&other.holder, &other.space)
    }

    fn answers(&self, holder: &SignInHolder<S>, space: &P) -> bool {
        self.space.same_as(space)
            && match (&self.holder, holder) {
                (SignInHolder::Trusted, SignInHolder::Trusted) => true,
                (SignInHolder::Untrusted(a), SignInHolder::Untrusted(b)) => a.alive() && a.same_as(b),
                _ => false,
            }
    }

    fn trusted(&self) -> bool {
        matches!(self.holder, SignInHolder::Trusted)
    }

    fn lives(&self) -> bool {
        match &self.holder {
            SignInHolder::Trusted => true,
            SignInHolder::Untrusted(store) => store.alive(),
        }
    }
}

struct KeptSignIns<P, S, C> {
    all: RefCell<Vec<(SignInKey<P, S>, C)>>,
}
```

`keep` keeps a credential the user gave in a box for its key, in place
of any kept before. `answer` is the credential a request is answered
with, with no box, if one is kept for its key. A request that comes
after a failure of the kept one (the server refused it: the password was
changed, or the name has no access), which the platform tells from what
its engine proposes (`failed`), is not answered from it: the kept one is
forgotten and the box is shown. So a refusal is never answered from the
kept one twice running, and can't loop. A password typed in a box is
kept as it is given, before the server has answered, so a wrong one is
kept, refused, forgotten, and the box shows again.

`forget` forgets every kept sign-in of one trust: the trusted ones when
the saved store's cookies are cleared. It logs how many it forgot and,
read again after, how many a view of that trust could still be answered
from (`sign-ins-forgotten`'s `left`, for the `clear-data` scenario):
each kept one asked about with `answer`'s own predicate (`answers`), for
a trusted view, or, untrusted, for a view on the kept one's own store.
So `left` doesn't restate the clear's filter: a clear that leaves one
answerable is counted.

```rust
impl<P: SignInSpace, S: SignInStore, C: Clone> KeptSignIns<P, S, C> {
    const fn new() -> Self {
        KeptSignIns { all: RefCell::new(Vec::new()) }
    }

    fn keep(&self, key: SignInKey<P, S>, credential: C) {
        let mut all = self.all.borrow_mut();
        all.retain(|(k, _)| k.lives() && !k.is(&key));
        all.push((key, credential));
    }

    fn answer(&self, key: &SignInKey<P, S>, failed: impl FnOnce(&C) -> bool) -> Option<C> {
        let mut all = self.all.borrow_mut();
        all.retain(|(k, _)| k.lives());
        let at = all.iter().position(|(k, _)| k.is(key))?;
        if failed(&all[at].1) {
            all.remove(at);
            return None;
        }
        Some(all[at].1.clone())
    }

    fn answerable(&self, trusted: bool) -> usize {
        let all = self.all.borrow();
        // Every kept one is asked by a view of this trust: a trusted view,
        // or an untrusted one on the kept one's own store.
        let asked = |k: &SignInKey<P, S>| match &k.holder {
            _ if trusted => k.answers(&SignInHolder::Trusted, &k.space),
            SignInHolder::Untrusted(_) => k.answers(&k.holder, &k.space),
            SignInHolder::Trusted => false,
        };
        all.iter().filter(|(k, _)| asked(k)).count()
    }

    fn forget(&self, trusted: bool) {
        let forgotten = {
            let mut all = self.all.borrow_mut();
            all.retain(|(k, _)| k.lives());
            let before = all.len();
            all.retain(|(k, _)| k.trusted() != trusted);
            before - all.len()
        };
        let left = self.answerable(trusted);
        crate::testlog::event!("sign-ins-forgotten", { "trusted": trusted, "forgotten": forgotten, "left": left });
    }
}
```

### Keeping what's under the pointer still

Pages that load in parts move what the user is about to click, sometimes
on purpose, so that the click lands on an ad, and move what the user is
reading. The browser keeps both still itself, with one script of its own
and two anchors (D127, D132, and the Human's ruling of 2026-11-19, which
replaces D158's reliance on the engine's own scroll anchoring): the
script doesn't ask whether the engine anchors on its own (WebKitGTK has
it only as an experimental feature, off by default; WKWebView doesn't).

- **Pointer anchoring.** While the pointer rests on something clickable,
  the thing under it stays still: content added or resized above it
  scrolls the page by the same amount. Clickable is D158's list, as the
  Human narrowed it (M5's Q30) and its review widened it by D158's own
  reason (resting on a control suggests a click), less two of the
  review's rules that the Human took out again (2026-11-21): links
  (`a[href]`, `area[href]`); buttons and fields (`button`, `input`,
  `select`, `textarea`, and an editable region, `contenteditable`);
  `label` and `summary`; `video` and `audio` with `controls`; an element
  with an interactive ARIA role (button, link, checkbox, radio, menuitem
  and its checkbox and radio variants, tab, option, switch, slider,
  spinbutton, combobox, textbox, searchbox, treeitem, gridcell,
  scrollbar, columnheader, and row when it has a `tabindex`, so it can
  take the focus); one with a `tabindex` of 0 or more; and one with an
  `onclick` attribute. Containers aren't clickable: a container with a
  landmark role (`<main role="main">`, `role="region"`) or
  `tabindex="-1"`, `details`' content, media without controls, and
  embedded content (images, `object`, `embed`, and embedded frames,
  `iframe` and `frame`).
  Two rules are left out on purpose. An element doesn't count by its
  computed `cursor` of `pointer`, and an embedded frame doesn't count at
  all. A page can give the pointer cursor to a wrapper around all of
  it, and a frame can fill its page; counted, either would be what is
  held wherever the pointer rests, which holds nothing inside it still
  and leaves our own scroll anchoring (below) nothing to do: anchoring
  would be off everywhere on that page. The cost: a button made by
  script (a plain element with a listener the script can't see) and a
  control inside a frame aren't held still. That costs comfort only,
  since the click guard (D135, D140, below) still stops a click on
  whatever came under the still pointer.
  Something inside a clickable element counts as it, since the element
  is found from the pointer's out: a span in a link is the link, and an
  image map's area is held by its image (an area has no box of its own).
  A web component's own buttons count too: the script looks into open
  shadow roots, from the pointer's place, for what is under it inside
  the component, and walks out through the slot the page's own content
  is shown in, so the page's text slotted into a component's button is
  the button (a closed one can't be looked into, and a change inside a
  shadow root isn't heard, only changes around the component). The
  pointer coming onto another element is what chooses the anchor again,
  and that too is looked for inside open shadow roots: the engine gives
  the script's listeners, outside the component, the component itself as
  the target of every move in it, so the pointer coming onto the
  component's button from its margin or padding was no change to the
  script, which held what it had chosen on the margin, nothing (M5's Mac
  session of 2026-11-22, the manual check's step 196; not the Mac's own:
  Linux's test came straight onto the button, and now comes from the
  component's padding too). Inside a
  scrolling panel the thing stays still whichever changed: content
  changing above it inside the panel scrolls the panel, and content
  changing above the panel scrolls the page (D132; which boxes count,
  below).
- **Our own scroll anchoring.** Otherwise (the pointer on plain text, on
  the page's margin, or off the page), the element being read stays
  still, chosen as the CSS scroll-anchoring spec chooses its anchor node
  (https://drafts.csswg.org/css-scroll-anchoring/): none while the page
  is at its top; else the field being typed in, if it is in view; else
  the deepest element at the top of the view that isn't excluded
  (`display: none`, which the `hidden` attribute gives; `position: fixed`
  or `sticky`; `overflow-anchor: none`). When content above it changes
  size, the page scrolls by exactly as far as it moved.

Content below the anchor moves nothing, and the user's own scrolling is
left alone. And a click lands only on what was under the pointer when it
last moved (D135): if the page removed, replaced or wrapped that thing
under a still pointer (a button swapped for an ad, with nothing moving),
the click is ignored, and any movement of the pointer learns what is
under it again, as does the user's own scrolling (D140). A legitimate
change costs at most one more click.

It is done by a small script of the browser's,
`assets/content/anchoring.js`, which every content view runs in every
frame, from the start of each document, never in a trusted view: the
click guard in every frame, the anchoring in the top-level frame only. It
runs in the engine's isolated world, not the page's: on Linux a named
WebKitGTK script world, on macOS a named `WKContentWorld`. The two worlds
share the DOM, and nothing else: the page's scripts can't see the
script's names, and anything the page puts on `window` or on the DOM's
prototypes (its own wrappers of `getBoundingClientRect` or `scrollBy`, say)
isn't what the script calls. It reads the page's layout, scrolls it, and
stops pointer events; its one message to the browser is the click guard's
(below), through a handler that exists only in its own world. It is one
of two script-message handlers a content view has (R3; the other,
`makoBackground`, tells Linux's browser that the page's colour scheme
changed, from a world of its own), and the reason each is narrow.

Every listener of the script's is in the capture phase, on the window
(and one on the document), so it runs before any listener of the page's,
and each acts only on the engine's own events (`isTrusted`), never on one
the page made with `dispatchEvent`: a page can't point the guard at an ad
with a made-up `mousemove`. A page that rewrites itself with
`document.open()` takes those listeners away. WebKitGTK then runs the
script afresh for the rewritten document when markup is written into it
or the document is closed, but not when the page builds it with DOM calls
and leaves it open (the review of M5 T3 found the guard gone then; what
WKWebView does is unchecked). So each copy also watches the
document's own children (a `MutationObserver`): when the document is
emptied, it puts its listeners back (adding one that is still there does
nothing) and starts again as a fresh copy would, with nothing under the
pointer. Each copy leaves its own mark on its world's window, which the
rewrite keeps and the page can't see: a fresh copy finds it and knows the
document was rewritten under the pointer, and the old copy, finding the
mark no longer its own, does nothing more, so nothing is guarded or
anchored twice (a copy that kept on beside the fresh one made two copies
anchor, scrolling twice as far).

### The guard at the widget

The page can still see a press before the script's guard does (Q37; the
Human, 2026-11-19: the guard may leave the one script). A target's
listeners run in the order they were added, whatever world added them,
so a page that calls `document.open()` (which takes the script's
listeners away) and at once adds its own on the window has its own run
first, before the script can put its back: the review of M5 T3 found that
page's listener saw the still click. Nothing in the page can be first:
the isolated world doesn't keep its listeners through `document.open()`,
WebKitGTK runs no fresh copy of the script for a document built with DOM
calls, and no synchronous event (no mutation event) reaches the script's
world during `document.open()` (probed in WebKitGTK 2.4x). So the
browser holds the press back before the engine sees it:

- Each copy of the script (each document, in each frame) tells the
  browser, through a script message handler registered in the script's
  world only (`makoGuard`), whether a press at the still pointer
  would be stopped there now: the pointer is over that document, or in a
  frame of it, and the element there, or the links and buttons around
  it, is not the one learned. For a frame the element is the frame's,
  and the place is where the pointer came into the frame, since the
  document around a frame hears none of the moves in it: so it tells
  only of a change at that place (the frame replaced, or moved from
  there), not of one elsewhere in the frame's area (a link put over the
  pointer's spot further in), which the frame's own copy can't see
  either. A copy that knows only the place (one the pointer has just come
  into) says nothing. It says so each time that can have changed: after
  any change to the document (once the anchoring has held what it holds),
  any scroll, a transition's or an animation's end, a resource's load,
  and any move. A copy whose document is rewritten says 1 for the rewrite
  if the pointer was there, whether it goes on or the engine runs a fresh
  copy for the new document. Each message is sent only when it differs
  from what the copy said last, and again after every move.
- A 1 carries the place on the screen where the copy last learned the
  pointer, unless the pointer is in a frame (whose moves the copy
  doesn't hear): the browser disregards a 1 for a place the pointer has
  left, since it was sent before the copy saw the move.
- The browser holds back every press while any copy's last word is 1;
  the extra presses of a double or triple click and the release follow
  their click's press, so the engine gets a press and its release
  together or neither. It forgets every copy's word at every move of the
  pointer to a new place (D135: any movement re-learns; the pointer
  leaving or coming into the view counts, at another place than the last
  seen, whatever made the crossing, a grab's included; the view moved or
  shown under a still pointer, at the same place, doesn't), and at every
  new page (its start and its commit).
- At a press the engine first updates what is under the pointer, and the
  documents there get its boundary events at the still pointer's place;
  a press held back never reaches it, so the browser gives the engine a
  move to the press's place instead: what is under the pointer is
  updated as at the press, and nothing is pressed. The page sees that
  move: a `mousemove` at the press's place, which a press that reached
  the engine wouldn't have given it; its movement is 0 unless the
  engine's last motion was elsewhere (after a grab it carries the jump).
  It never makes the browser forget what the copies said.
- The script's own guard is unchanged, and still learns only the place
  from a document's first event after the pointer was away (below): it
  is what stops a still click where no copy told the browser (the link
  put over the pointer's spot in a frame's area, above; a frame moved
  under the pointer while it rests in another frame; a whole view shown
  under a still pointer), and what happens between a change and its
  message. Only a page that also has its own listeners first
  (`document.open()`, above) can see a still click on those paths.
  Where the browser holds nothing back (no handler: macOS for now), the
  script's guard is all there is.

A change and its message are one hop apart: the script sends it from the
engine's callback for the change, before the engine draws the change;
that the browser has it before the frame that shows the change is
on screen is not checked.

How the anchoring works, all of it on the engine's own callbacks, with no
clock:

- One record, the click guard's: the point where the pointer stopped and
  the element there (below). In the top-level page, each time it names a
  new element, the anchor is chosen again. If the element is in
  something clickable, that is the anchor (pointer anchoring); if the
  page took the element out, the anchor is found again from the point,
  whatever is there now, while the guard still holds to the element it
  learned, so the next click is still stopped until the pointer moves.
  Otherwise the anchor is the one being read.
- The one being read is found from the place, not by the spec's walk of
  the page in document order from its root, which costs as much as the
  page is long at every scroll and every change (the first build did
  that, and own-anchoring's long page bounds the cost). The engine's hit
  test (`elementFromPoint`) just inside the top of the view, in the
  middle first and further left and right only if nothing is found there,
  gives the element hit, unless it is excluded or inside something
  excluded (a fixed header over the view): then the point moves to just
  below that and the test is made again. If the element holds others (the
  point fell in a margin between its children), points a little further
  down find the deepest one inside it. The hit test's cost is the
  engine's, and in WebKitGTK it grows with the siblings it passes (about
  0.5 ms on a page of 10,000 paragraphs, 5 ms on 100,000), so the script
  makes as few as it can.
- A box inside the page that clips (its `overflow` not `visible`) may
  hold the anchor by its own scroll. The anchor's places are where it
  sits in each such box's content (its top less the box's, plus the
  box's scroll), innermost first, and in the page's (its top in the
  viewport plus the window's scroll), with each box's height. A scroll
  doesn't change a place; a change of layout above the anchor, inside
  that box, does. The box that holds a change is the innermost in which
  the anchor moved, unless that box is passed through:
  - For the one being read, as the engines' scroll anchoring does where
    Chrome and Firefox agree: a scroll container (`overflow` neither
    `visible` nor `clip` on an axis) scrolled away from its top when the
    anchor is chosen holds it; any other box, at its top or one that
    only clips, is passed through, and the page holds what is read in
    it. Blink examines nested boxes like any other and measures through
    their scroll, and a scroll container at its top has no anchor
    (`scroll_anchor.cc`, `Examine`, `RelativeBounds`,
    `NotifyBeforeLayout`); Gecko descends into a nested scroll container,
    `overflow: hidden` included, unless it can keep its own anchor
    (scrolled away from zero), when the box is the page's anchor and
    holds its content itself (`ScrollAnchorContainer.cpp`,
    `ExamineAnchorCandidate`, `CanMaintainAnchor`). Chrome then also
    scrolls the page by the same change, a double jump (measured in
    Chrome 153: a box scrolled 200 px with 100 px inserted at its top,
    box and page each scroll 100 px); Firefox doesn't, nor does this.
    So a fixed-height ticker or card at its top, read at the top of the
    view, scrolls the page when it changes inside, as in both engines.
  - For the pointer's, D132, which no engine has: every box whose
    `overflow` isn't `visible` (`clip` too), decided when the change
    lands. A box whose height the change changed (its height follows
    its content: a wrapper that only clips) is passed through, and what
    is outside it holds the thing. Any other holds it by its own scroll:
    a panel, or a box with `overflow: hidden`, which a script can scroll;
    if it can't scroll that far (a fixed-height card or ticker with
    nothing to scroll), nothing holds it and the page doesn't move, and
    the click guard stops a still click on what came under the pointer.
  Round 3 decided both by one rule (whether the user could scroll the
  box when the anchor was chosen); its review found that rule scrolled
  the page for a change inside a fixed-height box under the pointer, and
  for one inside a panel that only then filled up.
- After any change to the page (a `MutationObserver` on the whole
  document, called as soon as the script that made the change has
  finished, and so before the engine draws it), after a change of size of
  something that can move the anchor (a `ResizeObserver` on the anchor's
  ancestors and on the 16 siblings nearest before it and before each
  ancestor, called after the engine lays out and before it draws: a CSS
  transition, a web font, an image or video taking its size, none of
  which changes the DOM), and after a resource of the page finishes
  loading (heard on the document: a resource's `load` never reaches the
  window), the box that holds the change (or the page) is scrolled by as
  much as the anchor's place in it moved, and the anchor is chosen and
  measured again. So one change
  scrolls once: a second call for it finds nothing moved. Where nothing
  moved nothing is scrolled, not even by zero: a scroll of zero ends a
  smooth scroll on its way, the page's own or the user's Page Down, which
  the review of M5 T3 measured (code review proposal A53, which dropped
  the test as redundant, doesn't hold).
- For the one being read, no adjustment while the page is at its top,
  and none where the spec suppresses it, narrowed to what can be told
  from a script's change: a change of the inline style of the anchor or
  of anything around it, up to the page, that changes its position,
  offsets, margins, padding, size or transform, told from the style's
  value before the change.
- After any scroll, the page's or an element's, the anchor is chosen and
  measured again, so no scroll is undone by the next change; and so once
  the page's own listeners of its load have run, since the engine sends
  the event of a scroll only at its next frame, and a page that scrolls
  itself as it loads may change before then. When the pointer leaves the
  page, nothing is under it, and the anchor is the one being read.

Simplified from the spec, each because nothing here needs more, and each
said again where the script does it:

- A box holds what is read in it only when it is around the page's
  anchor, at the top of the view; the spec gives every scrolled box an
  anchor of its own, at the top of its own view.
- The anchor is an element, never a text node, and its box is its border
  box, not its scrollable overflow. The view is the window's inner size:
  `scroll-padding` doesn't narrow it, and a scrollbar is counted in it.
  The page's scroll is taken on the block axis only.
- The hit test passes by what has `visibility: hidden` or
  `pointer-events: none`, so neither is ever the anchor. The first
  candidate found is the one, where the spec would take the first in
  document order (for points side by side in one column, the same
  element).
- Of the spec's priority candidates, only the focused field (the engine's
  find-in-page match can't be seen from a script); scroll snapping is not
  taken into account; an absolutely positioned element is never excluded
  (for the page's own scrolling the spec's rule never applies).
- Of the suppression triggers, a change made by a class or a style sheet
  alone isn't seen, nor is an element becoming or ceasing to be
  absolutely positioned.
- The anchor is chosen at the last scroll, stop of the pointer or change,
  not in the layout just before a change as the engine would: a page that
  scrolls itself at another time than its load and changes before the
  next frame is measured from the anchor chosen before its scroll (at its
  top, none).
- A real adjustment during a smooth scroll ends it, as a scroll of the
  page's own would.

How the click guard works, by D140's one rule: what the user does (moving
the pointer, scrolling with the wheel, the trackpad or the keys) just
happens, and what is under the pointer is learned again after it; what
the page does under a still pointer (inserting, resizing, swapping,
wrapping, scrolling itself, rewriting its document) never gets a click
through.

- What is under the pointer is what was there when it last stopped
  (D140). It is learned from the engine's `mouseover` and `mousemove`,
  only when the pointer is at a new place on the screen (`screenX`,
  `screenY`): the engine sends the same events at the same place after the
  page changes or scrolls under a still pointer, and those teach nothing.
- A document that hasn't had the pointer for a while learns only the
  place from its next event, wherever that is, and has nothing under the
  pointer until the pointer moves in it: when the pointer leaves it (a
  `mouseout` with no `relatedTarget`, which also forgets what it had) or
  goes into a frame of it, since it may be moved or put under the pointer
  after the pointer stopped (a frame moved over the thing by CSS, a frame
  swapped in). Except where the pointer left it: an event at the very
  place on the screen it left from, on the same element in the same
  links, buttons and forms, has the pointer over the element that was
  under it when it last stopped, and teaches it again. That is a row
  shown again under a still pointer: a hidden page's view is moved off
  the window, and WebKit gives the page a `mouseout` with no
  `relatedTarget` then and a `mouseover` when it is back, though
  sometimes the whole crossing doesn't reach WebKit, and the page sees
  neither. An event anywhere else in between, or a rewrite, drops what
  was kept.
  A frame starts that way. So does a document rewritten with
  `document.open()`, whether a fresh copy of the script runs in it or the
  old one goes on (the anchoring scenario's run under a never-moving
  pointer fails without it). A top-level page that has just loaded can't
  know where the pointer stopped, so its first event stands in for the
  stop and teaches what it reports.
- With the element the script keeps the links, buttons and forms it is
  in (`a`, `area`, `button`, `input`, `select`, `textarea`, `label`,
  `summary`, `form`, itself among them): a page that wraps it in a new
  link or form changes those.
- The user's own action that moves things under a still pointer is a
  scroll they start, a turn: a `wheel` turn, or a scrolling key
  (Page Up or Down, the arrows, Home, End, Space; not in a field, nor
  Space on a button), that something it is over can take in its
  direction (a scrolling element whose `overflow-x` or `overflow-y`, by
  the turn's axis, lets it scroll, or the page, with room left and its
  own overflow not `hidden` or `clip`), and that reaches the window
  uncancelled. That is known only after the page's own listeners: a
  listener the script adds while the event is in its capture phase runs
  in the window's bubble phase after every one the page had, and looks
  only at that event; a turn the page cancels, or hides from the window
  (`stopPropagation`), starts nothing. The scroll begins with the first
  `scroll` after the turn, and ends at the first `scrollend` after the
  user's last turn (the Human's option B): what is under the pointer is
  taken once, at the pointer's place (`elementFromPoint`), and nothing
  stays open. A turn with no scroll yet is over at the user's next input
  or the next `scrollend`. A move or a press during the scroll ends
  nothing of it. A wheel turn that scrolls nothing teaches nothing, since
  nothing moved; nor does a scroll the page makes itself.
- A press, a release or a context menu from the pointer (`pointerdown`,
  `mousedown`, `pointerup`, `mouseup`, `contextmenu`) lands only on that
  element, still in the same links and buttons. A click (`click`,
  `auxclick`, `dblclick`) lands only after a press that landed, on that
  element or on the nearest element holding both its press and its
  release (a drag can make that an ancestor). Anything else is stopped
  before any listener of the page's, and its default action prevented, so
  neither the page's handlers nor, say, a link run. A click from the
  keyboard (`detail` 0) and the page's own untrusted events are left
  alone.
- A stopped press still gives the page user activation: the engine grants
  it before any listener runs, and the anchoring scenario's first runs
  showed a page reading `navigator.userActivation.isActive` and writing to
  the clipboard after one. So each stopped event spends it: a detached
  `input`'s `showPicker()` needs activation and uses it up, and shows
  nothing, since the input is in no page. Spending it in a frame spends
  it for the whole page.

The costs: a click after anything the page did under a still pointer is
stopped until the pointer moves; so is the first click in a document the
pointer came into in a single motion (WebKit merges motions that come
faster than the page takes them, so a quick move can arrive as one), and
in a menu the page shows on hover under a still pointer, which takes one
small move before a click; so does the click right after a quick series
of wheel turns, since the engine can end one scroll of the series and go
on with the next turn's after the `scrollend` that ended the user's. A
turn the page hides from the window without cancelling it, which the
engine still scrolls, also leaves the click after it waiting for a move.
Between the user's turn and the first `scroll` after it, a scroll the
page makes is taken as the user's; so is one the page makes during the
user's scroll. And a change of an element's own link or handlers, with
the element and its links, buttons and forms the same, still gets the
click (the Human to rule).

What it doesn't do, each left open: what moves inside an embedded
frame's own page is not anchored (D132 leaves it for later); and after a
scroll the script holds whatever the engine's own pointer events next
report, nothing more.

`tests/no_timers.rs` reads the script, since it is built in with
`include_bytes!` from this file. The isolated world's name is the same on
both platforms.

```rust
const ANCHORING_WORLD: &str = "mako-anchoring";
```

```rust
fn anchoring_script() -> &'static str {
    std::str::from_utf8(include_bytes!("../../assets/content/anchoring.js")).expect("the anchoring script is UTF-8")
}
```

### View keys

Each view a page gets has a key, the page's id and the view's generation,
and every event from the view carries it. A page whose view is dropped and
built again gets a new generation, so an event still arriving from the
dropped view can be told apart from the new view's, and ignored. `main.rs`
hands out the generations. The test log writes a key as `PAGE#GENERATION`.

```rust
#[derive(Clone, Debug)]
pub struct ViewKey {
    pub page: String,
    pub gen: u64,
}
```

Every event a page's view or shell sends goes through a `ViewSender`,
which holds the view's key and the event loop's proxy: `event` makes the
`AppEvent` for one of the view's events, and `send` sends it. Each callback
keeps a clone. `main.rs` makes one for each view it builds.

```rust
#[derive(Clone)]
pub struct ViewSender {
    key: ViewKey,
    proxy: EventLoopProxy<AppEvent>,
}
```

```rust
impl ViewSender {
    pub fn new(page: &str, gen: u64, proxy: EventLoopProxy<AppEvent>) -> ViewSender {
        ViewSender { key: ViewKey { page: page.to_string(), gen }, proxy }
    }

    pub fn event(&self, event: ViewEvent) -> AppEvent {
        AppEvent::View { key: self.key.clone(), event }
    }

    // A proxy's send fails only once the event loop has ended, when there
    // is no one left to tell, so its result is dropped.
    pub fn send(&self, event: ViewEvent) {
        let _ = self.proxy.send_event(self.event(event));
    }
}
```

### Clicks

A click on a content view, a launcher, a terminal, a table's grid or an error page is reported by the platform
(`wrapper::on_click`) and sent to the event loop as `Clicked`, with the
view's key, so `main.rs` can move the focus to it (D38). A press on the
pane is reported the same way, as `PaneClicked` (`build_pane`), so that it
closes the popup.

```rust
fn report_clicks(view: &WebView, to: &ViewSender) {
    let to = to.clone();
    crate::wrapper::on_click(view, move || to.send(ViewEvent::Clicked));
}
```

A content view's dialogs are drawn by the platform (`wrapper::on_dialog`
says when one is asked), and each is sent to the event loop as `Dialog`,
so a page needing the user's attention closes the popup.

```rust
fn report_dialogs(view: &WebView, to: &ViewSender) {
    let to = to.clone();
    crate::wrapper::on_dialog(view, move || to.send(ViewEvent::Dialog));
}
```

### Placing views

The layout (`ui.md`) gives each view a rectangle in logical pixels, and
views are placed in logical pixels too, so the screen's scale factor never
enters the arithmetic. Views are built without bounds, and `main.rs` places
each one before anything is drawn.

`set_bounds` places a view at its rectangle. `set_bounds_offscreen` places
it, at the same size, entirely to the left of the window, with a 100-pixel
margin. That is how hidden pages are hidden: the view is not stopped, so it
keeps running unseen (D30).

```rust
pub fn set_bounds(view: &WebView, r: ui::Rect) {
    place_at(view, r.x as i32, r.y as i32, r, true);
}
```

```rust
pub fn set_bounds_offscreen(view: &WebView, r: ui::Rect) {
    place_at(view, -(r.width as i32) - 100, r.y as i32, r, false);
}
```

`place_at` gives a view the size of `r` at a position that may differ from
`r`'s own, on the window (`seen`) or off it. It sets the bounds through wry
and then calls `wrapper::place`, which on Linux also moves the view in its
GTK container, because wry's bounds alone don't stay put there, and lets a
dialog over the view take the keyboard only while the view is on the window
(`wrapper/linux.md`); on macOS it does nothing. wry's `set_bounds` returns a result but never an error on either
platform (wry 0.57.1), so there is nothing to handle, and it is dropped.

```rust
fn place_at(view: &WebView, x: i32, y: i32, r: ui::Rect, seen: bool) {
    let rect = wry::Rect {
        position: wry::dpi::LogicalPosition::new(x, y).into(),
        size: wry::dpi::LogicalSize::new(r.width, r.height).into(),
    };
    let _ = view.set_bounds(rect);
    crate::wrapper::place(view, x, y, r.width as i32, r.height as i32, seen);
}
```
