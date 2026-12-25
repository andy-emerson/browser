# Main: the window, the views and the event loop

This is the main part of the browser (`WHAT.md`, "The four parts"): the
event loop that connects the user's actions, the UI and the viewers, the
same on every platform.

This is the browser program itself. It opens the window, builds the web
views, and runs tao's event loop, which every click, message and shell
output passes through.

Most decisions are made elsewhere. The navigator (`mako::ui::Navigator`)
holds the rows, which row is selected and which of its pages has the focus;
this file turns that into views. A page gets a view when the user first
selects its row, or makes it with New: a content view for a web page, a
grid for a web page whose address is a table file's (W6), a terminal view
with its own shell, or, for a launcher (its own kind of page,
UB-P1), the launcher New opens (D118), a view of ours from which the user
chooses what the row becomes. The selected row's pages are placed beside
the menu pane; every other view is moved out of sight and keeps running
(D30). The request policy, the address display, the layout and the paste
guard are likewise decided in the UI and the viewer (`ui.md`, `viewer.md`);
this file calls them and acts on the answer.

The document reads in this order:

- **`main`**, the whole program in a few steps: start, then the event loop;
- the **events** the loop receives, and the **state** it works on: the
  `Browser`, with a **running view** for each page that has one;
- **starting** the browser, the **lifecycle triggers** that announce
  launch and waking from sleep to the checks registered with them, and
  **the event loop**, which passes each event to its handler;
- **handling** messages from the bar, the pane, the right pane (notices
  and downloads), the Settings window, the popup, the find bar and the pages' views, and the
  **commands** (the keys and the menus), with find, zoom and printing,
  the settings, the trust switch and the block lists;
- **applying** a change to the rows, **opening** a page's view, and
  **loading** what the user asked for;
- placing the views and the focus (**arranging**), the divider and **full
  screen**;
- telling the bar and the pane what to show, and **saving the navigator**;
- the **test hooks** the integration tests drive the browser with, built
  only with the `test-hooks` feature.

## Modules and imports

Two modules belong to the binary rather than the library, because they
need the window: `testlog` (events for the integration tests) and `wrapper`
(building the web views, and the engine- and OS-specific code).
Each is tangled from its Markdown source, so each declaration points at the
generated file. These paths are resolved from the generated `main.rs` in
`tangled/`, and `../tangled/` from there is `tangled/` again, so they name
the same files whichever folder the including file is in (see `lib.md` for
why the crate root lives in `tangled/`).

```rust
#[path = "../tangled/testlog.rs"]
mod testlog;
#[path = "../tangled/wrapper/mod.rs"]
mod wrapper;
```

The rest of the browser comes from the library crate, `mako`.

```rust
use std::cell::RefCell;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::rc::Rc;
#[cfg(feature = "test-hooks")]
use std::time::Instant;

use tao::dpi::{LogicalPosition, LogicalSize, PhysicalSize};
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoop, EventLoopBuilder, EventLoopProxy};
use tao::window::{Window, WindowBuilder};
use wry::{NewWindowFeatures, NewWindowResponse, WebView};

use mako::ui::{ChromeMessage, Kind, LauncherMessage, PaneMessage, Rect, ViewNavigator};
use mako::viewer::editor::{self, Ask, EditorMessage};
use mako::viewer::{Ended, Pty, TerminalMessage, ToPage};
use mako::{grid, ui, viewer};
use wrapper::{AppEvent, ListsEvent, ViewEvent};
```

## The program

`main` catches termination signals, builds the event loop, gives the
application its menu bar, opens the window, launches the browser in it, announces launch to the checks
registered with the lifecycle triggers, starts the test hooks, and then
runs the loop until the browser ends.

Started with the compile helper's argument, the same program is instead
the block lists' compile helper (D137, "The compile helper"): it does only
that, before anything else, and exits with its status.

Termination signals (SIGTERM, SIGINT, SIGHUP) are caught first of all
(`wrapper::catch_termination`), so that from the first line of `main` a
signal no longer ends the process outright. (One that arrives before
`main`, while the program is still being loaded, still does. On macOS a
signal in the instant before the system registers its signal sources is
ignored instead; see `wrapper/macos.md` and D58.) As soon as
the loop's proxy exists, a signal is made to send `AppEvent::Quit` through
it (`Termination::on`), with no timer or polling (see `wrapper/linux.md`).
Any other signal that came before that, or comes during the rest of startup (while
the content rules compile, say), is not lost. A signal whose GLib source is
ready before the content rules' wait finishes iterating the main context
has its `Quit` sent there, and it waits in the loop's queue. Otherwise its
source waits until the loop iterates the main context, which dispatches it
and sends `Quit`. Either way the loop handles it in its turn, once startup
is done. Startup then finishes as usual, so quitting saves whatever there
is to save by then and exits with status 0, as at any other time; nothing
is quit half-built.

Once the signals are caught, the test log says so (`termination-caught`;
only a test-hooks build logs, see `testlog.md`). The integration tests
send a signal during startup a given time after this event: it is the
first moment a signal can no longer end the process outright, and nothing
else reports it.

The browser uses no timer: everything it does is driven by an event, so the
loop sleeps until the next one (`ControlFlow::Wait`). Only the test hooks
work on a clock, and each pass of the loop first gives them their turn
(`Hooks::pass`), which says how the loop is to wait. In a plain build that
is always `Wait`. Once a test run's exit time has passed, the hooks have
written the navigator and the loop ends, without handling the event.
Otherwise a wake from sleep is announced to the registered checks (see
"Lifecycle triggers", below), and any other event is handled
(`Browser::handle_event`), and the loop ends if the event ended the
browser.

The browser ends in one way, whatever ended it: the loop's closure holds
it as an `Option`, and drops it (`take`) in the pass that ends the loop.
Dropping it is its teardown: its views and shells go, and its `Lists`
end a compile helper still running and delete the downloaded lists (see
"Block lists"). It can't be left to the closure's own drop, since
AppKit's `terminate:` (the Dock's Quit, logging out; the menu bar's ⌘Q
is the browser's own command, below) ends the process with C's
`exit` straight after tao's last event, and tao never drops the closure
then. A pass after the browser has ended (tao's `LoopDestroyed`, after
the loop has ended any other way) finds nothing to run: the hooks
aren't run again, so a test run's end is saved and logged once.

The menu bar (`wrapper::menu_bar`) is made once the event loop and its
proxy are, since on macOS the loop sets up the application whose menu bar
it is; on Linux there is none yet, and the call makes nothing. Its
AppKit items (About, Hide, Edit's) need nothing from the browser. Its
items for the browser's commands (D180), Quit among them (W5 task 10),
send each command through the proxy (`AppEvent::Command`,
"The browser's commands"), and the browser tells the menu bar which apply
(`MenuBar::show`).

`main` keeps its own handles to the window, the menu bar and the proxy,
and gives the browser clones of the proxy and the menu bar; the browser
opens the window (`launch`, since the window opens where the saved
navigator says), and main keeps a clone of it. The loop never
returns, so these handles are never dropped: the browser is dropped when
the loop ends, and the window and the menu bar still live until the
process exits, after the views and shells have gone.

```rust
fn main() {
    if let Some(status) = compile_helper() {
        std::process::exit(status);
    }
    let termination = wrapper::catch_termination();
    testlog::event!("termination-caught", {});
    let event_loop = EventLoopBuilder::<AppEvent>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    let menu_bar = wrapper::menu_bar(NAME, proxy.clone());
    let quit = proxy.clone();
    termination.on(move || {
        let _ = quit.send_event(AppEvent::Quit);
    });
    let mut launched = Browser::launch(&event_loop, proxy.clone(), menu_bar.clone());
    let _window = launched.window.clone();
    let mut lifecycle = start_lifecycle(&proxy);
    lifecycle.announce(&mut launched, Trigger::Launch);
    let mut hooks = Hooks::start(&mut launched);
    let mut browser = Some(launched);
    event_loop.run(move |event, _target, control_flow| {
        let Some(running) = browser.as_mut() else {
            *control_flow = ControlFlow::Exit;
            return;
        };
        *control_flow = hooks.pass(running);
        if *control_flow != ControlFlow::Exit {
            if let Event::UserEvent(AppEvent::Wake) = event {
                lifecycle.announce(running, Trigger::Wake);
            } else if running.handle_event(event) {
                *control_flow = ControlFlow::Exit;
            }
        }
        if *control_flow == ControlFlow::Exit {
            browser.take();
        }
    });
}
```

The browser's name, as the window's title and in the menu bar's About and
Quit.

```rust
const NAME: &str = "Mako";
```

The window opens with the frame the navigator's file keeps (the Human's
ruling of 2026-11-24), put on one of the screens there are now
(`ui::on_screen`, the primary first), or, with none saved, at 1200 by
800 where the system puts it; it can't be made smaller than the layout's
minimum. The screens are each monitor's place and size in logical
pixels, each at its own scale. Only one screen has been seen (the tests'
display): more than one, and screens at different scales, are unchecked,
and so is a system that doesn't let a program place its window
(Wayland), where the size alone is expected to be used.

```rust
fn open_window(event_loop: &EventLoop<AppEvent>, frame: Option<ui::Frame>) -> Rc<Window> {
    let builder = WindowBuilder::new()
        .with_title(NAME)
        .with_inner_size(LogicalSize::new(1200.0, 800.0))
        .with_min_inner_size(LogicalSize::new(ui::MIN_WIDTH as f64, ui::MIN_HEIGHT as f64));
    let builder = match frame {
        Some(f) => {
            let f = ui::on_screen(f, &screens(event_loop.primary_monitor(), event_loop.available_monitors()));
            builder
                .with_inner_size(LogicalSize::new(f.width, f.height))
                .with_position(LogicalPosition::new(f.x, f.y))
        }
        None => builder,
    };
    Rc::new(builder.build(event_loop).expect("window"))
}

fn screens(primary: Option<tao::monitor::MonitorHandle>, all: impl Iterator<Item = tao::monitor::MonitorHandle>) -> Vec<ui::Frame> {
    let mut monitors: Vec<_> = all.collect();
    monitors.sort_by_key(|m| Some(m) != primary.as_ref());
    monitors
        .iter()
        .map(|m| {
            let at: LogicalPosition<i32> = m.position().to_logical(m.scale_factor());
            let size: LogicalSize<u32> = m.size().to_logical(m.scale_factor());
            ui::Frame { x: at.x, y: at.y, width: size.width, height: size.height }
        })
        .collect()
}
```

`frame` is the window's frame now, for the file: its outer position and
inner size in logical pixels, or none while it is full screen, maximized
or minimized, so the frame the file keeps is the last one the user gave
it. tao's outer position (tao 0.37) is an error only on platforms this browser isn't
built for (on Linux and macOS it always answers), so the `ok()?` there
never applies.

```rust
fn frame(window: &Window) -> Option<ui::Frame> {
    if window.fullscreen().is_some() || window.is_maximized() || window.is_minimized() {
        return None;
    }
    let at: LogicalPosition<i32> = window.outer_position().ok()?.to_logical(window.scale_factor());
    let (width, height) = size(window);
    Some(ui::Frame { x: at.x, y: at.y, width, height })
}
```

## Events

Everything that happens in a view arrives at the event loop as an
`AppEvent`: views and shells call back on their own terms, and each callback
sends an event through tao's proxy rather than touching the browser's state
itself. The events are defined by the wrapper, which builds the views that
send them (`wrapper/mod.md`, "Events"), so the dependency points only from
main to the wrapper. Messages from the bar, the pane and the downloads
panel have already been validated by the UI (`ui.md`) before they become events.

An event from a page's view or shell carries that view's key: the page's id
and the view's generation, a number that is new for every view the browser
builds. A page whose view is dropped and built again (a typed URL over a
terminal) gets a new generation, while events from the old view may still
be queued. `Browser::is_current`, below, drops any event whose key isn't the
page's current view, so an event from a view already dropped never reaches
the view that replaced it.

## What wry's results mean here

Most of wry's calls on a view return a result, but on both platforms
(wry 0.57.1) these never return an error: loading an address, going back,
forward and reloading, showing and hiding, focusing, running a script, and
whether back and forward are possible. So where this file makes them, the
result is dropped (`let _ =`) or read with a fallback that never applies:
there is no failure to handle. wry's macOS code panics instead of
returning an error in two places this browser reaches (a view's address
before its first commit, and placing a view that is in no window); both
are avoided at their cause (`wrapper::current_url`, and full screen in
`wrapper/macos.md`). A third, loading an address `NSURL` can't parse, is
expected never to be reached, since every address loaded is first written
out by the `url` crate's parser; that is unchecked. Sending through the event loop's proxy fails only
once the loop has ended, when there is no one left to tell.

## The browser's state

`Browser` holds everything the event loop works on:

- the window, and the platform container the views are placed in;
- the Settings window (`settings_window`, D198, a window of its own since
  the Human's ruling of 2026-11-25; "The settings") and its page's view
  (`settings_view`), whether it is open (`settings_open`), where it was
  when it last closed (`settings_at`, in logical pixels), whether it has
  been on the display yet (`settings_shown`), the tab a notice's Settings
  asked for until its page is ready (`settings_tab`), and whether the Settings
  window or its folder chooser has the keyboard (`keys`, `ui::KeyWindows`),
  for the commands' routing while Settings is open;
- the event loop proxy, which every view and shell is given to send events;
- the menu bar (`wrapper::MenuBar`; none on Linux), whose items the
  browser greys where they don't apply (D180, "The browser's commands");
- the bar and pane views, the popup's view (`popup`, D180: the ☰ menu, Clear Browsing Data…
  and Keyboard Shortcuts; "The popup"), the state and size it was last
  sent (`popup_sent`), that state's number (`popup_seq`), whether its
  page has applied it, so it is on screen (`popup_shown`), and whether
  its web process has ended since its page last loaded (`popup_dead`),
  the find bar's view (`finder`, D139; "Find, zoom and printing"), the
  right pane's view (`notices`, its tabs Notices and Downloads; "The
  notices", "The downloads") and whether its right-click menu is up
  (`right_menu`, `wrapper::watch_menus`), and
  the dividers between the shown pages, one fewer than a row holds at
  most (`ui::MAX_PAGES`), each placed or hidden as the layout says, and
  the placeholder cards, one for each place a row has (`CardView`, under
  "Arranging the views");
- `ui`, what the UI holds (`ui::Ui`): the navigator's rows, the pane's
  state, the dividers' split and what the bar was last sent;
- `running`, the running view of each page that has one, by page id;
- `refusals`, the error page shown in a page's place, by page id, or in
  the empty view's, under the empty id (D141; "Refused addresses"), and
  `from_launcher`, the web pages typed on a launcher that haven't
  committed a page yet, which Back from a failed load's error page makes
  launchers again (D174, there); `loads`, the pages whose commit has
  been handled and their load's end not yet; and `blank_titles`, the
  pages whose view reported a blank title, whose old title is kept
  until a title comes or the page is found to have none
  (`title_changed`, under "Events from a page's view"); `judged`, the
  Markdown pages whose address is the file a link resolved to, with that
  address and the kind of link (`ui::Marks`), which are checked again as
  they open, kept over a restart in the navigator's file ("A Markdown
  page"); `modes`, each Markdown page's mode (Edit, Preview, or a split's
  half, `ui::Modes`), kept over a restart in the navigator's file too, and
  `docs`, each edited file's text, by its address and whether its
  pages were made from a link ("The Markdown editor"), and
  `closing`, the questions asked about unsaved edits, the Save As panel
  up and the saves being written, and what follows each ("Save As",
  "Closing with unsaved edits"), and `new_documents`, the addresses of the new documents New
  Document has made this run, the only ones that open as a document ("A
  new document"); `sources`, each page's source Show Page Source has
  opened this run, by its address (`markdown::source_page`, "The Develop
  menu"), the only addresses that open as one; `field_focused`, whether
  the bar's address field has the keyboard, which the start page's search
  box shows ("The launcher's messages"); and `typed_sign_in`, the name and password split from an
  address just typed, with the page it goes to, while `navigate_user`
  hands it to that page's load (`load_user`); `link_asked`, the
  question each terminal's notice, or a notice for a web page, asks
  about a link, numbered, with its address (`LinkAsks`, "Terminal
  messages"); and `file_link_files`, the `file:` addresses each site's
  links open without asking, kept in memory only while trusted (same
  place);
- `backgrounds`, the background the engine last reported for each view
  that has one read, by page id, or `error ` and the page id for an error
  page, for the outline's grey (D176; "The outline's grey");
- `full_screen`, the page that is full screen, if one is (D20),
  `may_full_screen`, the one page that may go full screen now: the shown,
  focused page, kept by `arrange`, shared with each page's
  full-screen watch, which asks it when the page requests full screen,
  and `full_screen_asked`, where the keyboard was as each page's pending
  request was first seen (macOS; under "Full screen");
- `maker`, which builds content views and new pages' views (`Maker`,
  below), and holds the compiled content rules and the generation the
  next view gets;
- `file`, the navigator's file (`ui::NavigatorFile`), described under
  "Saving the navigator";
- `history`, the history of trusted visits (`ui::History`, D168),
  described under "Trust";
- `settings`, the settings' file (`ui::SettingsFile`, D180), described
  under "The settings"; the settings themselves are the UI's
  (`ui.settings`); `settings_notice`, the notice the Settings window
  shows, and `terminal_fonts`, the installed monospace families its Font
  list offers, read as it opens (both under "The settings");
- `favorites`, the favorites' file (`ui::FavoritesFile`, M6 T16),
  described under "The favorites"; the list itself is the UI's
  (`ui.favorites`);
- `lists`, the block lists' rules and their progress (`Lists`, under
  "Block lists");
- `downloads`, which follows every content view's downloads and cancels
  one (`wrapper::Downloads`); the list the bar shows of them is the UI's
  (`ui.downloads`); and
- in a test-hooks build only, what only the test hooks read (D59):
  whether the bar's, the pane's, the suggestion
  list's, the Settings window's, the popup's and the right pane's pages
  have said they are ready (`bar_ready`, `pane_ready`,
  `suggest_ready`, `settings_ready`, `popup_ready`, `notices_ready`; see "Our
  views' navigation"), the number
  of the last state sent to the bar (`bar_seq`, `bar_number`), and
  whether the pane's state is being held back (`pane_held`, and
  `pane_waiting` when one was; the `hold-pane` step, under "Live steps").

```rust
struct Browser {
    window: Rc<Window>,
    container: Rc<wrapper::Container>,
    settings_window: wrapper::ViewWindow,
    settings_view: WebView,
    settings_open: bool,
    settings_at: Option<ui::Frame>,
    settings_shown: bool,
    settings_tab: ui::SettingsTabAsk,
    keys: ui::KeyWindows,
    proxy: EventLoopProxy<AppEvent>,
    selection_asked: u64,
    link_asked: LinkAsks,
    file_link_files: std::collections::HashSet<(String, String)>,
    menus: wrapper::MenuBar,
    bar: WebView,
    pane: WebView,
    suggest: WebView,
    popup: WebView,
    popup_sent: RefCell<Option<(Option<ui::PopupState>, Option<Rect>)>>,
    popup_seq: std::cell::Cell<u64>,
    popup_shown: std::cell::Cell<bool>,
    popup_dead: std::cell::Cell<bool>,
    finder: WebView,
    notices: WebView,
    right_menu: Rc<std::cell::Cell<bool>>,
    dividers: Vec<wrapper::Divider>,
    cards: Vec<CardView>,
    ui: ui::Ui,
    running: HashMap<String, Running>,
    refusals: HashMap<String, ErrorPage>,
    backgrounds: HashMap<String, [u8; 3]>,
    from_launcher: std::collections::HashSet<String>,
    typed_sign_in: RefCell<Option<(String, ui::TypedSignIn)>>,
    loads: std::collections::HashSet<String>,
    blank_titles: std::collections::HashSet<String>,
    judged: ui::Marks,
    modes: ui::Modes,
    docs: HashMap<DocKey, Doc>,
    closing: Closing,
    new_documents: std::collections::HashSet<String>,
    sources: HashMap<String, PageSource>,
    field_focused: bool,
    field_shown: Option<String>,
    full_screen: Option<String>,
    may_full_screen: Rc<RefCell<Option<String>>>,
    full_screen_asked: HashMap<String, KeyboardWas>,
    maker: Maker,
    file: ui::NavigatorFile,
    history: ui::History,
    settings: ui::SettingsFile,
    settings_notice: (String, String),
    terminal_fonts: Vec<String>,
    favorites: ui::FavoritesFile,
    queries_file: ui::QueriesFile,
    queries: ui::Queries,
    lists: Lists,
    downloads: wrapper::Downloads,
    #[cfg(feature = "test-hooks")]
    bar_ready: bool,
    #[cfg(feature = "test-hooks")]
    pane_ready: bool,
    #[cfg(feature = "test-hooks")]
    suggest_ready: bool,
    #[cfg(feature = "test-hooks")]
    settings_ready: bool,
    #[cfg(feature = "test-hooks")]
    popup_ready: bool,
    #[cfg(feature = "test-hooks")]
    notices_ready: bool,
    #[cfg(feature = "test-hooks")]
    bar_seq: u64,
    #[cfg(feature = "test-hooks")]
    pane_held: std::cell::Cell<bool>,
    #[cfg(feature = "test-hooks")]
    pane_waiting: std::cell::Cell<bool>,
}
```

### Building content views

A page can open a new page (D126), and WebKit needs the new page's view at
once, inside its call to the opener's view, where the browser's state
can't be reached. So what building a content view takes is kept apart, in
`Maker`, which each content view's new-window handler holds a copy of:

- the container and the compiled content rules;
- the event loop proxy;
- the downloads (`wrapper::Downloads`), which follow every content view's
  downloads, a new page's too;
- `ids`, where the navigator takes new ids from (`ui::Ids`), so a new page
  gets its id at once;
- `next_gen`, the generation the next view gets, for every view;
- `born`, the new pages' views built and not yet given a row, which
  `Browser::adopt` takes;
- `saved`, the store trusted pages keep their site data in, saved in the
  data folder (`wrapper::SavedStore`, D167, under "Trust");
- `trusted`, the trust switch (D154, under "Trust"), `links`, what the
  user set for each behaviour it switches (`ui::TrustLinks`, the
  settings' `trust`, kept the same as the UI's by `change_settings`), and
  `lists`, the block lists' rules in force (under "Block lists"), shared
  with the browser's own, so that every content view, a new page's too,
  takes its rules from the switch and the settings as it is made
  (`Maker::content_view`);
- `stores`, every rule store that governs a living web view (`Store`,
  under "Block lists"), held weakly, for the swap of a newer set, and
  `governing`, the store that governs each page's view, by page id, held
  weakly, so a page opened from another finds its opener's;
- `develop`, whether Show Develop menu is on (D289), kept the same as the
  settings' by `change_settings`, so every content view, a new page's
  too, is made with the engine's developer extras as it says ("The
  Develop menu"), and `caches_off`, whether Disable Caches is on, by
  which each content view is made (on the Mac a page's own setting).

A copy shares all of these.

```rust
#[derive(Clone)]
struct Maker {
    container: Rc<wrapper::Container>,
    rules: Rc<wrapper::ContentRules>,
    proxy: EventLoopProxy<AppEvent>,
    downloads: wrapper::Downloads,
    ids: ui::Ids,
    next_gen: Rc<std::cell::Cell<u64>>,
    born: Rc<RefCell<Vec<Born>>>,
    saved: Rc<wrapper::SavedStore>,
    trusted: Rc<std::cell::Cell<bool>>,
    links: Rc<std::cell::Cell<ui::TrustLinks>>,
    lists: Rc<RefCell<Option<Rc<RuleSet>>>>,
    stores: Rc<RefCell<Vec<std::rc::Weak<Store>>>>,
    governing: Rc<RefCell<HashMap<String, std::rc::Weak<Store>>>>,
    develop: Rc<std::cell::Cell<bool>>,
    caches_off: Rc<std::cell::Cell<bool>>,
}
```

A new page's view, built and kept until it is given a row: its page's id,
the opener's, the address it was opened with, and what a running page
holds of its view, the rule store that governs it included, and whether
it was made with the engine's developer extras (`extras`, Show Develop
menu as it was then): the setting may change before the view is given
its row, and `take_born` then gives it the setting as it is; and the
same of Disable Caches (`caches_off`, which on the Mac is each page's).

```rust
struct Born {
    page: String,
    opener: String,
    url: String,
    gen: u64,
    to: wrapper::ViewSender,
    view: WebView,
    nav: Rc<RefCell<ViewNavigator>>,
    store: Rc<Store>,
    extras: bool,
    caches_off: bool,
}
```

### Running views

A page's running view is a web page's, a Markdown page's (W4; boxed,
since it holds up to two views), a page's source's (D294, "The Develop
menu"), a table's (W6), a launcher's or a terminal's.

```rust
enum Running {
    Page(PageView),
    Markdown(Box<MarkdownView>),
    Source(SourceView),
    Table(TableView),
    Launcher(LauncherView),
    Terminal(TerminalView),
}
```

Most of the browser doesn't care which kind a view is: routing an event
needs its generation (see "Events"), placing it needs its web view, and
focusing it needs every kind handled alike. `focus` gives the view the
keyboard (`wrapper::focus`, which gives it to a dialog showing over the
page instead, D152); a terminal's page is also told to focus the terminal inside it
(`ToPage::Focus`), since the page having the keyboard doesn't put it in the
terminal. A launcher gives the keyboard to the bar instead (D118): it has
no address field of its own, and the bar opens its address field for it
(the bar's `empty_page`), so what the user types goes there with no click.

```rust
impl Running {
    fn gen(&self) -> u64 {
        match self {
            Running::Page(p) => p.gen,
            Running::Markdown(m) => m.gen,
            Running::Source(s) => s.gen,
            Running::Table(t) => t.gen,
            Running::Launcher(l) => l.gen,
            Running::Terminal(t) => t.gen,
        }
    }

    fn view(&self) -> &WebView {
        match self {
            Running::Page(p) => &p.view,
            Running::Markdown(m) => m.main(),
            Running::Source(s) => &s.view,
            Running::Table(t) => &t.view,
            Running::Launcher(l) => &l.view,
            Running::Terminal(t) => &t.view,
        }
    }

    fn focus(&self, bar: &WebView) {
        match self {
            Running::Launcher(_) => {
                let _ = bar.focus();
            }
            Running::Page(p) => wrapper::focus(&p.view),
            Running::Markdown(m) => m.focus(),
            Running::Source(s) => wrapper::focus(&s.view),
            Running::Table(t) => wrapper::focus(&t.view),
            Running::Terminal(t) => {
                wrapper::focus(&t.view);
                let _ = t.view.evaluate_script(&ToPage::Focus.script());
            }
        }
    }
}
```

A web page's running view holds:

- `gen`, the view's generation;
- the web view;
- its `ViewNavigator` (`mako::ui`), which holds the committed page
  and the mark of a navigation the user started;
- `_watch`, which reports the view's address, history and loading changes
  for as long as it is kept, `_full_screen`, which reports the page going full
  screen and leaving it (D20), `_close`, which reports the page closing
  its window (D113);
- `_store`, the rule store that governs the view, which the page keeps
  for as long as it lives ("Block lists");
- `finder`, the engine's find in the page (`wrapper::Finder`, D139),
  whose answers come back as the view's `Found` ("Find, zoom and
  printing").

```rust
struct PageView {
    gen: u64,
    view: WebView,
    nav: Rc<RefCell<ViewNavigator>>,
    _watch: wrapper::UrlWatch,
    _full_screen: wrapper::FullScreenWatch,
    _close: wrapper::CloseWatch,
    _store: Rc<Store>,
    finder: wrapper::Finder,
}
```

`shown_url` is the address the bar shows for the page
(`ViewNavigator::shown`), from the engine's current URL
(`wrapper::current_url`, empty before the first commit) and whether the
engine says a load is under way (`wrapper::is_loading`).

```rust
impl PageView {
    fn shown_url(&self) -> String {
        self.nav.borrow().shown(&wrapper::current_url(&self.view), wrapper::is_loading(&self.view))
    }
}
```

A Markdown page's running view (W4, W5; "A Markdown page", "The
Markdown editor") holds its generation, its file's address (`url`), what
it may load (`reach`, and `moved`, the notice a page made from a link
gets if its name now leads elsewhere), the sender its views' events go
through (`to`), and its reader (`wrapper::MarkdownReader`), the one
thread that reads its files, which dropping the view closes
(`wrapper/mod.md`, "One reader per view"). It has up to two views, by its
mode (`ui::Mode`, kept as `mode`): the preview, the viewer's own view, with
the rule store that governs it, kept for as long as it lives, as a web
page's is, its serving (`markdown::Serving`, which main gives the
editor's text) and its renders (`editor::Renders`, E2); and the editor's
page, our own view, with what Rust knows of its text (`editor::PageText`),
whether its page has said it is ready, and the bar's state it was last
sent. Each is built when the mode first needs it, and kept while the page
lives. It has no navigator: its address is the page's in the rows, which
changes only when main opens another file in its place, in a new view.

`main` is the view that stands for the page (placed, focused, read for
full screen): the editor in Edit and a split's editor, the preview
otherwise; `focus` gives it the keyboard, and the editor's text area with
it.

```rust
struct MarkdownView {
    gen: u64,
    url: String,
    reach: viewer::markdown::Reach,
    moved: ui::Refused,
    to: wrapper::ViewSender,
    reader: wrapper::MarkdownReader,
    mode: ui::Mode,
    preview: Option<Preview>,
    editor: Option<EditorView>,
    saved_notice: Option<String>,
}

struct Preview {
    view: WebView,
    _store: Rc<Store>,
    serving: std::sync::Arc<viewer::markdown::Serving>,
    renders: editor::Renders,
}

struct EditorView {
    view: WebView,
    text: editor::PageText,
    ready: bool,
    bar: Option<editor::Bar>,
}

impl MarkdownView {
    fn main(&self) -> &WebView {
        let editing = matches!(self.mode, ui::Mode::Edit | ui::Mode::SplitEdit);
        match (&self.editor, &self.preview) {
            (Some(e), _) if editing => &e.view,
            (_, Some(p)) => &p.view,
            (Some(e), None) => &e.view,
            (None, None) => unreachable!("a Markdown page's view has one of its two views from its opening (`sync_markdown`)"),
        }
    }

    fn focus(&self) {
        wrapper::focus(self.main());
        if let Some(e) = self.editor.as_ref().filter(|_| matches!(self.mode, ui::Mode::Edit | ui::Mode::SplitEdit)) {
            let _ = e.view.evaluate_script("window.makoEditor && window.makoEditor.focus();");
        }
    }
}
```

A page's source's running view (D294, "The Develop menu") holds its
generation, the Markdown viewer's view that shows the source, the rule
store that governs it, and the view's reader, which dropping the view
closes, as a Markdown page's does.

```rust
struct SourceView {
    gen: u64,
    view: WebView,
    _store: Rc<Store>,
    _reader: wrapper::MarkdownReader,
}
```

A table's running view (W6; "A table") holds its generation, the grid's
web view, the reader that holds the file (`grid::Reader`), and the
reader's replies held until the grid's page is ready (`pending`, `None`
once it is), as a terminal's session holds its shell's output, and the
seq of the filter its page last asked for (`filtering`): a cancel from
the page is passed to the reader only for that filter
(`cancels_filter`), so a page can't cancel one it never asked for, nor
an earlier one. It also holds the table's column names as the file has
them once the reader has opened it (`columns`, from `opened`'s `names`,
which the page isn't sent; `None` until then), which the saved queries
are fitted to; the saved query its page last removed, with where it
was (`removed`), for that page's Undo ("The saved queries", below); and
the keys a not-table reply offered, as the file has them (`offered`), so
the page's Open "key" as a table names one by its place and can open no
key the reader didn't offer.

```rust
struct TableView {
    gen: u64,
    view: WebView,
    reader: grid::Reader,
    pending: Option<Vec<grid::Reply>>,
    filtering: u64,
    columns: Option<Vec<String>>,
    removed: Option<(usize, ui::Query)>,
    offered: Vec<String>,
}

fn cancels_filter(filtering: u64, seq: u64) -> bool {
    filtering != 0 && seq == filtering
}
```

A launcher's running view holds its generation and the web view, and in a
test-hooks build whether its page has said it is ready (see "Our views'
navigation"), which only the test hooks read (D59).

```rust
struct LauncherView {
    gen: u64,
    view: WebView,
    #[cfg(feature = "test-hooks")]
    ready: bool,
}
```

A terminal's running view holds its generation, the web view, and its
session (`viewer::Terminal`), which holds the shell. A shell that couldn't
start closes its terminal when the `PtyExited` event sent for that (see
"Opening a page's view") arrives.

```rust
struct TerminalView {
    gen: u64,
    view: WebView,
    session: viewer::Terminal,
}
```

## Starting the browser

`launch` gets everything the browser needs before it shows anything, in
this order: the data folder with the old site-data folder deleted, the
navigator from its file (`ui::NavigatorFile::read`), logging a damaged
file set aside, with `judged` from the marks it holds (`ui::Marks`; "A
Markdown page"), the window, opened where the file says (`open_window`),
the container for the views, the content rules, the block lists' rules
kept from before (`Lists::open`), the history of trusted visits (`ui::History::open`), logging a damaged
file set aside too, and the settings (`ui::SettingsFile::read`, D180),
logging a file not wholly read (`settings-damaged`, with the notice), and
the favorites (`ui::FavoritesFile::read`, M6 T16), logging a damaged file
set aside (`favorites-damaged`), and the saved queries
(`ui::QueriesFile::read`, W7 task 6), logging a damaged file set aside
(`queries-damaged`); the
pane's notice says what each set aside or couldn't read. The settings
are the UI's from the start (`ui::Ui::start_with`), and the downloads
folder they name is given to the download hooks
(`wrapper::set_downloads_folder`) before any page can download. The
store trusted pages keep their site data in (`wrapper::SavedStore`) is
named here, in the data folder, and made only when a page that keeps its
site data or a clear first needs it, so a run that never keeps any
writes nothing of it. At every launch, the page icons earlier versions
kept in its folder are deleted (`wrapper::SavedStore::forget_old_icons`;
Mako keeps none, D170), a failure said on standard error. The
trust switch starts as the settings say (D227): untrusted when At launch
is Always untrusted, and otherwise as the navigator's file kept it
(`trusted`, left out while off, so a file from before it and a first
launch start untrusted). When At launch itself couldn't be read (a bad
value, or `settings.toml` unreadable: `ui::SettingsFile::launch_unread`),
it starts untrusted, never as at quit (the Human, 2026-12-01), and is
given the notice that says so (`ui::NoticeKind::TrustAtLaunch`, logged
as `trust-at-launch-unread`; "The notices"), which lasts while the
switch stays untrusted and At launch is not set (`ui::Ui::launch_unread`);
the Sidebar's notice leaves it out. An older settings file that lacks At
launch or a member of the trust switch its version required asks
instead (the settings' `ask`, read from the older file or kept open in
version 4's): the setting is at its safe value, so At launch missing starts
untrusted, and each question is a notice (`ui::NoticeKind::SettingMissing`),
answered by its buttons (`handle_notices`). A first launch, with no
settings file, has nothing unread and no notice. In a test-hooks build
acknowledge-only notices may be added too (`extra_notice`, under "Test
hooks"), for the right pane's tests. Each is logged as `notify`'s are
(`notice-added`, "The notices"). With any notice at launch the
right pane opens at Notices, once, by itself (the Human, 2026-12-04): it
is placed as the views are, and given no keyboard. Nothing loads either way (D201).
What it switches is the settings' (`trust`), read with them.
The container is told to send the browser's
commands from their keys to the event loop (`Container::on_command`; on
Linux, "The browser's commands"). Then
it builds the bar, the pane, the popup (D180), the find bar (D139), the right pane (notices and downloads) and the dividers, each of which sends each
motion of a drag of it to the event loop with its place, and a press on it, and the downloads, which send what the engine
reports of each to the event loop. It opens the Settings window, hidden
until Settings… shows it, and builds its page's view in it
(`open_settings_window`, "The settings"). The appearance the settings
name is given to the platform once both windows exist, before the
event loop runs and so before any of our pages has loaded
(`wrapper::set_appearance`, "The settings"): no page is first drawn in
the other scheme. It is logged (`appearance`, with
whether it is dark). Generations start at 1.

Every launch starts at the launcher, with nothing loaded (D54
as the Human ruled it on 2026-11-24, D201), and the trust switch as the
settings say (D227): nothing is selected, so the
empty view shows the launcher (`open_shown`, "The launcher"), no web page
loads and no shell starts until the user chooses, and every row is in the
pane as it was, none of them marked as selected. Everything else is as it
was at quit: the rows and their sections, each section open or
collapsed, each page's zoom, the pane open or closed, and the window's
frame. Choosing a row in the pane shows it and builds its pages' views,
as at any time, each row evenly split (D39: a split is kept until a
restart, not over it). In a test-hooks build the start address
(`MAKO_START_URL`) is opened first, in a row of its own, which is then
shown instead (`start_address`, under "Test hooks"). If
reading the file left a notice, the pane opens so that the user sees it.
The views are placed; the bar and the pane are sent their state when
their pages say they are ready. The block lists aren't asked for here:
the launch trigger's check does that, once launch is announced (D108,
D115). With no lists' rules kept from before (a first launch, or one
whose earlier compiles all failed), both lists are due then; pages load
unblocked by them until they are ready (D103), and once they are, every
living untrusted page is blocked by them from its next request
(`refresh_blocking`, D154).

```rust
impl Browser {
    fn launch(event_loop: &EventLoop<AppEvent>, proxy: EventLoopProxy<AppEvent>, menus: wrapper::MenuBar) -> Browser {
        let (data, move_notice) = data_dir();
        delete_old_site_data(&data);
        let (file, rows, judged, modes, aside) = ui::NavigatorFile::read(&data);
        if let Some(a) = &aside {
            testlog::event!("navigator-damaged", { "kept": a.kept, "saving": a.saving });
        }
        let window = open_window(event_loop, rows.frame());
        let container = wrapper::Container::new(&window);
        let commands = proxy.clone();
        container.on_command(move |command| {
            let _ = commands.send_event(AppEvent::Command(command));
        });
        let rules = content_rules(&data);
        let lists = Lists::open(&data);
        let (history, history_aside) = ui::History::open(&data);
        if let Some(a) = &history_aside {
            testlog::event!("history-damaged", { "kept": a.kept, "recording": a.saving });
        }
        let (settings_file, settings, settings_notice) = ui::SettingsFile::read(&data, wrapper::LOADS_FOLDERS);
        if let Some(n) = &settings_notice {
            testlog::event!("settings-damaged", { "problems": n });
        }
        let (favorites_file, favorites, favorites_aside) = ui::FavoritesFile::read(&data);
        if let Some(a) = &favorites_aside {
            testlog::event!("favorites-damaged", { "kept": a.kept, "saving": a.saving });
        }
        let (queries_file, queries, queries_aside) = ui::QueriesFile::read(&data);
        if let Some(a) = &queries_aside {
            testlog::event!("queries-damaged", { "kept": a.kept, "saving": a.saving });
        }
        wrapper::set_downloads_folder(settings.downloads.clone());
        let notice = [
            move_notice,
            aside.map(|a| a.notice),
            history_aside.map(|a| a.notice),
            settings_notice,
            favorites_aside.map(|a| a.notice),
            queries_aside.map(|a| a.notice),
        ]
            .into_iter()
            .flatten()
            .collect::<Vec<_>>()
            .join(" ");
        let bar = wrapper::build_bar(&container, proxy.clone()).expect("navigation bar");
        let pane = wrapper::build_pane(&container, proxy.clone()).expect("menu pane");
        let suggest = wrapper::build_suggest(&container, proxy.clone()).expect("suggestion list");
        container.set_focusable(&suggest, false);
        // Realizing the view turns can-focus back on (`wrapper::pin_unfocused`).
        wrapper::pin_unfocused(&suggest);
        let settings_window = open_settings_window(event_loop, &window);
        // Escape and Ctrl+W close Settings before the page sees them, so
        // WebKit cannot hand that key to the browser's window (`on_close_key`).
        let settings_keys = proxy.clone();
        settings_window.on_close_key(move |key, mods| {
            let _ = settings_keys.send_event(AppEvent::Settings(ui::SettingsMessage::Key {
                key,
                ctrl: mods.ctrl,
                shift: mods.shift,
                alt: mods.alt,
                meta: mods.command,
            }));
        });
        wrapper::set_appearance(&window, settings.appearance);
        testlog::event!("appearance", { "appearance": settings.appearance, "dark": wrapper::appearance_is_dark(&window) });
        let settings_view = wrapper::build_settings(&settings_window, proxy.clone()).expect("settings window's page");
        let popup = wrapper::build_popup(&container, proxy.clone()).expect("popup");
        let finder = wrapper::build_find(&container, proxy.clone()).expect("find bar");
        let notices = wrapper::build_notices(&container, proxy.clone()).expect("right pane");
        let right_menu = wrapper::watch_menus(&notices);
        let dividers = (0..ui::MAX_PAGES - 1)
            .map(|i| {
                let (drag, press) = (proxy.clone(), proxy.clone());
                container.add_divider(
                    move |x| {
                        let _ = drag.send_event(AppEvent::Divider(i, x));
                    },
                    move || {
                        let _ = press.send_event(AppEvent::DividerPressed);
                    },
                )
            })
            .collect();
        let cards = (0..ui::MAX_PAGES)
            .map(|i| CardView { view: wrapper::build_card(&container, proxy.clone(), i).expect("placeholder card"), shows: RefCell::new(None) })
            .collect();
        let report = proxy.clone();
        let downloads = wrapper::Downloads::new(move |id, event| {
            let _ = report.send_event(AppEvent::Download { id, event });
        });
        let container = Rc::new(container);
        let mut ui = ui::Ui::new(rows, notice);
        ui.start_with(settings);
        ui.favorites = favorites;
        ui.caches_available = wrapper::can_disable_caches();
        let unread = settings_file.launch_unread();
        let trusted = !unread && ui.settings.trust_at_launch.at_launch(ui.rows.trusted());
        ui.rows.set_trusted(trusted);
        ui.launch_unread = unread;
        if unread {
            testlog::event!("trust-at-launch-unread", {});
            ui.notices.add(ui::NoticeKind::TrustAtLaunch, notice_time());
        }
        for &missing in &ui.settings.ask.clone() {
            ui.notices.add(ui::NoticeKind::SettingMissing(missing), notice_time());
        }
        extra_notice(&mut ui);
        for n in ui.notices.sorted().into_iter().rev() {
            let k = &n.kind;
            testlog::event!(
                "notice-added",
                { "id": n.id, "kind": k.name(), "title": k.title(), "detail": k.detail(), "acknowledge": k.acknowledge_only() },
            );
        }
        if ui.notices.count() > 0 {
            ui.open_right(ui::RightTab::Notices);
            testlog::event!("notices-pane", { "open": true, "launch": true, "tab": "notices" });
        }
        let maker = Maker {
            container: container.clone(),
            rules: Rc::new(rules),
            proxy: proxy.clone(),
            downloads: downloads.clone(),
            ids: ui.rows.ids(),
            next_gen: Rc::new(std::cell::Cell::new(1)),
            born: Rc::default(),
            saved: Rc::new(wrapper::SavedStore::new(&data, &downloads)),
            trusted: Rc::new(std::cell::Cell::new(trusted)),
            links: Rc::new(std::cell::Cell::new(ui.settings.trust)),
            lists: lists.installed.clone(),
            stores: Rc::default(),
            governing: Rc::default(),
            develop: Rc::new(std::cell::Cell::new(ui.settings.develop)),
            caches_off: Rc::default(),
        };
        if let Err(e) = maker.saved.forget_old_icons() {
            eprintln!("the old saved icons couldn't be deleted: {e}");
        }
        let mut browser = Browser {
            window,
            container,
            settings_window,
            settings_view,
            settings_open: false,
            settings_at: None,
            settings_shown: false,
            settings_tab: Default::default(),
            keys: ui::KeyWindows::default(),
            lists,
            proxy,
            selection_asked: 0,
            link_asked: LinkAsks::default(),
            file_link_files: Default::default(),
            menus,
            bar,
            pane,
            suggest,
            popup,
            popup_sent: RefCell::new(None),
            popup_seq: std::cell::Cell::new(0),
            popup_shown: std::cell::Cell::new(false),
            popup_dead: std::cell::Cell::new(false),
            finder,
            notices,
            right_menu,
            dividers,
            cards,
            ui,
            running: HashMap::new(),
            refusals: HashMap::new(),
            backgrounds: HashMap::new(),
            from_launcher: Default::default(),
            typed_sign_in: RefCell::new(None),
            loads: Default::default(),
            blank_titles: Default::default(),
            judged,
            modes,
            docs: HashMap::new(),
            closing: Closing::default(),
            new_documents: std::collections::HashSet::new(),
            sources: HashMap::new(),
            field_focused: false,
            field_shown: None,
            full_screen: None,
            may_full_screen: Rc::default(),
            full_screen_asked: HashMap::new(),
            maker,
            file,
            history,
            settings: settings_file,
            settings_notice: Default::default(),
            terminal_fonts: Vec::new(),
            favorites: favorites_file,
            queries_file,
            queries,
            downloads,
            #[cfg(feature = "test-hooks")]
            bar_ready: false,
            #[cfg(feature = "test-hooks")]
            pane_ready: false,
            #[cfg(feature = "test-hooks")]
            suggest_ready: false,
            #[cfg(feature = "test-hooks")]
            settings_ready: false,
            #[cfg(feature = "test-hooks")]
            popup_ready: false,
            #[cfg(feature = "test-hooks")]
            notices_ready: false,
            #[cfg(feature = "test-hooks")]
            bar_seq: 0,
            #[cfg(feature = "test-hooks")]
            pane_held: std::cell::Cell::new(false),
            #[cfg(feature = "test-hooks")]
            pane_waiting: std::cell::Cell::new(false),
        };
        #[cfg(feature = "test-hooks")]
        start_address(&mut browser);
        browser.open_shown();
        browser.arrange();
        browser
    }
}
```

The browser keeps its files (the navigator, the compiled content rules and
the block lists) in the folder `MAKO_DATA_DIR` names, or else in its own
folder in the platform's data folder: `org.makobrowser.mako` in
Application Support on macOS, the bundle identifier of `Mako.app`, since a
plain `Mako` could be another product's (G29 lists three) and APFS ignores
case; and `mako-browser` in `~/.local/share` (or `XDG_DATA_HOME`) on Linux,
lower case as XDG's are, and named as the package is, since `mako` there is
already a notification daemon's. The browser can't tell which bundle it
runs in, so `Mako Debug.app` (`org.makobrowser.mako.debug`) uses the same
folder. If the system gives no data folder (`dirs::data_dir`, which fails
only without a home folder), the folder is the same name in the current
folder, and nothing is moved: an old folder there isn't known to be the
user's. The integration tests set `MAKO_DATA_DIR` so that each run starts
from a folder of its own. What is kept there follows the trust switch's
members (under "Trust"): a page whose site data is kept (by default, a
trusted one) keeps it there on Linux (`web-data`, D167), and a visit
made while the history records (by default, a trusted one) is appended
there (`history.toml`, D168); a page whose site data isn't kept keeps
nothing there (D46).

`data_dir` gives the folder, and the notice for the pane if the folder
from before the name couldn't be moved (below).

```rust
#[cfg(target_os = "macos")]
const DATA_FOLDER: &str = "org.makobrowser.mako";
#[cfg(not(target_os = "macos"))]
const DATA_FOLDER: &str = "mako-browser";

fn data_dir() -> (PathBuf, Option<String>) {
    if let Ok(dir) = std::env::var("MAKO_DATA_DIR") {
        return (PathBuf::from(dir), None);
    }
    default_data_dir(dirs::data_dir())
}

fn default_data_dir(base: Option<PathBuf>) -> (PathBuf, Option<String>) {
    match base {
        Some(base) => carry_over(&base.join(OLD_DATA_FOLDER), base.join(DATA_FOLDER)),
        None => (PathBuf::from(".").join(DATA_FOLDER), None),
    }
}
```

Before the browser was named Mako, its folder was `untitled-browser` on
both systems. So that a user's rows, block lists and compiled rules carry
over, the default folder is moved once: at launch, if the old folder
exists and the new one doesn't, the old one is renamed to the new (both
are in the same data folder, so nothing is copied). Anything at the new
path, even a link to nothing, counts as there, and then nothing is moved
and the old folder is left as it is.

A rename that fails is looked at again. If the new folder is there by
now, another instance started at the same moment has just moved it (this
one's rename found the old folder gone), and the new folder is used, with
nothing to say. Otherwise the browser uses the old folder for this run, so
nothing the user had is lost, and says so: on standard error, and in the
pane's notice, as for a navigator file it can't read (`ui.md`), since a
user who starts the app from Finder sees no standard error. The next
launch tries again. A folder named by `MAKO_DATA_DIR` is never moved.
Once no installation from before the name is left, this can go.

```rust
const OLD_DATA_FOLDER: &str = "untitled-browser";

fn carry_over(old: &Path, new: PathBuf) -> (PathBuf, Option<String>) {
    if std::fs::symlink_metadata(&new).is_ok() || std::fs::symlink_metadata(old).is_err() {
        return (new, None);
    }
    match std::fs::rename(old, &new) {
        Ok(()) => {
            testlog::event!("data-folder-moved", {});
            (new, None)
        }
        Err(e) => not_moved(old, new, &e),
    }
}
```

```rust
fn not_moved(old: &Path, new: PathBuf, e: &std::io::Error) -> (PathBuf, Option<String>) {
    if std::fs::symlink_metadata(&new).is_ok() {
        return (new, None);
    }
    eprintln!("the data folder couldn't be moved from {} to {}: {e}", old.display(), new.display());
    testlog::event!("data-folder-not-moved", { "error": e.to_string() });
    let notice = format!(
        "Your data from before the name Mako couldn't be moved from {} to {} ({e}). \
         The browser uses the old folder this time, and tries again at the next launch.",
        old.display(),
        new.display()
    );
    (old.to_path_buf(), Some(notice))
}
```

Builds from M2 kept cookies and other site data in a `site-data` folder in
the data folder. Nothing reads it any more, so it is deleted at launch
(D65), before anything else in the data folder is read or written, and
nothing else is touched. It is looked at without following a link: if
`site-data` is a link, only the link is removed, never what it points to,
and `remove_dir_all` doesn't follow links inside the folder either. A
folder that can't be deleted is reported on standard error and left; the
next launch tries again. Anything else named `site-data`, a file or a link,
is removed too: nothing of the browser's has that name.

```rust
fn delete_old_site_data(data: &Path) {
    let old = data.join("site-data");
    let removed = match std::fs::symlink_metadata(&old) {
        Err(_) => return,
        Ok(m) if m.is_dir() => std::fs::remove_dir_all(&old),
        Ok(_) => std::fs::remove_file(&old),
    };
    match removed {
        Ok(()) => testlog::event!("old-site-data-deleted", {}),
        Err(e) => eprintln!("the old site-data folder couldn't be deleted: {e}"),
    }
}
```

The content rules are compiled once, into the data folder. Without them the
local-network guard can't hold for what pages load (D60), so the browser
refuses to show web content rather than run without them: it exits.

They are compiled under the identifier `mako-request-policy`. Before the
browser was named Mako it was `untitled-request-policy`, and a store
carried over from then (above) still holds that list, which nothing would
load again. The rules are compiled afresh at every launch, so nothing is
lost by the new name: once they are in, the old list is removed from the
store, without waiting (`forget_content_rules`; removing a list the store
doesn't hold does nothing). This too can go once no installation from
before the name is left.

```rust
fn content_rules(data: &Path) -> wrapper::ContentRules {
    let store = data.join("content-rules");
    match wrapper::compile_content_rules(&viewer::rules_json(), &store, "mako-request-policy") {
        Ok(rules) => {
            wrapper::forget_content_rules(&store, "untitled-request-policy");
            testlog::event!("content-rules-installed", {});
            rules
        }
        Err(e) => {
            eprintln!("content rules failed to compile: {e}");
            testlog::event!("content-rules-failed", { "error": e });
            std::process::exit(2);
        }
    }
}
```

## Lifecycle triggers

Some features need checking at launch and on waking from sleep (the block
lists first: is a newer one out?). Rather than each finding out for itself,
one place in main announces both, and the features register their checks
with it (D108). Nothing gets left behind as features change, and every
feature is as current as the others. There is no timer: launch is
announced once the browser has launched, and a wake when the system says
it has woken.

A trigger is launch or a wake.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Trigger {
    Launch,
    Wake,
}
```

A trigger's name, as the block lists' log and the test checks give it.

```rust
impl Trigger {
    fn name(self) -> &'static str {
        match self {
            Trigger::Launch => "launch",
            Trigger::Wake => "wake",
        }
    }
}
```

`Lifecycle` holds the registered checks, in the order they were
registered. It is generic over the context `C` each check is given when it
runs, so it can be tested without a window (`main.tests.md`, D116); in the
browser the context is the `Browser`.

```rust
struct Lifecycle<C> {
    checks: Vec<Check<C>>,
}
```

A check is any function of the context and the trigger, kept with
whatever state it holds.

```rust
type Check<C> = Box<dyn FnMut(&mut C, Trigger)>;
```

`register` adds a check, which the registry keeps, the same one, for its
whole life, so a check's own state carries from one run to the next (a
feature can remember that its last try failed). Registering runs nothing:
a check runs at the next trigger, never because it registered (D115).
`announce` runs every registered check once, in the order they were
registered, each given the context and the trigger.

```rust
impl<C> Lifecycle<C> {
    fn new() -> Lifecycle<C> {
        Lifecycle { checks: Vec::new() }
    }

    fn register(&mut self, check: impl FnMut(&mut C, Trigger) + 'static) {
        self.checks.push(Box::new(check));
    }

    fn announce(&mut self, context: &mut C, trigger: Trigger) {
        for check in &mut self.checks {
            check(context, trigger);
        }
    }
}
```

`start_lifecycle` makes the registry, registers the checks, and starts
listening for the system's wake (`wrapper::watch_wake`: logind on Linux,
the workspace's wake notification on macOS). A wake is sent to the event
loop as `AppEvent::Wake`, which `main` announces; the wrapper's word that
the wake now reaches the browser is logged for the tests (`wake-source`),
with whether anything sends it at that moment (`owner`: on Linux, whether
logind's name has an owner). Without a system bus on Linux, or once it is
lost, no wake comes: the browser runs on with wake checks off, and launch
checks still run. The checks are
registered here, before `main` announces launch, so that launch runs them.
The block lists register first (`check_lists`, "When the lists are
checked"), then the test hooks' checks (`register_test_checks`, under
"Test checks").

```rust
fn start_lifecycle(proxy: &EventLoopProxy<AppEvent>) -> Lifecycle<Browser> {
    let mut lifecycle = Lifecycle::new();
    lifecycle.register(|browser: &mut Browser, trigger: Trigger| browser.check_lists(trigger.name()));
    register_test_checks(&mut lifecycle);
    let wake = proxy.clone();
    wrapper::watch_wake(
        move || {
            let _ = wake.send_event(AppEvent::Wake);
        },
        |source, owner| testlog::event!("wake-source", { "source": source, "owner": owner }),
    );
    lifecycle
}
```

## The event loop

`handle_event` passes each event to its handler, and says whether the
browser ends:

- Closing the window writes the navigator, including any change a page made
  that no save has written yet, and ends the browser; but first, a file
  with unsaved edits is asked about, and the browser ends only once each
  is saved (Save As…) or discarded (`close_window`, "Closing with unsaved
  edits"), in a later event, which ends it then (`closing.ending`).
- `Quit` saves the navigator and ends the browser with status 0, as
  closing the window does, but asks nothing: a termination signal is the
  system ending the browser (a logout, a `kill`), which can't wait for
  an answer.
- The loop's end (tao's `LoopDestroyed`), reaching a browser that is
  still running, does the same. That is AppKit's `terminate:` from
  outside the menu bar (the Dock's Quit, logging out): it ends the
  application through tao's application delegate, which the browser
  hears only as the loop's end, just before the process exits, too late
  to ask about unsaved edits. The menu bar's Quit (⌘Q) is the browser's
  own command, which asks (W5 task 10; "The browser's commands"). Every other way out has ended the
  browser before then (see "The program"), so the event never reaches
  it.
- A resize rearranges the views (`resized`).
- The Settings window's events are its own (`settings_window_event`,
  "The settings"): they are told from the browser window's by the
  window they come from, and come first, so none of the rest below is
  taken for the browser's window.
- The window gaining or losing the keyboard is logged for the tests
  (`window-focused`); losing it closes the popup and the suggestion list
  (`close_panels`), unless the right pane's own right-click menu is up
  (`right_menu`); the right pane itself stays. While Settings is open that close leaves
  the keyboard where it is (`Handover::Kept`): handing it to the page
  would take it back from Settings. On Linux a menu's
  grab is reported as the window losing the keyboard, and a right-click
  in the right pane isn't the user leaving. The window getting the keyboard
  again clears the menus' marks too, as a menu's dismissal does, so they
  can't stay set. Not handled: the user leaving for another app while the
  menu is up. The popup then stays open while the window is inactive,
  until it is closed another way ("The downloads"): the menu's dismissal can't tell leaving
  from staying on X11, where the window is still inactive when it comes
  either way (`wrapper::watch_menus`), and a grab makes leaving with the
  menu up unlikely there. Unchecked: the order of these on Wayland
  (whether the window is active again when the dismissal comes, and
  whether a menu's grab is reported as a focus loss at all); seen only
  on X11 (Xvfb).
- tao's report that the system's light or dark changed
  (`ThemeChanged`, from any window) goes to `system_theme_changed`
  ("The settings").
- Messages from the bar, the pane, the Settings window, the popup and
  the right pane go to their handlers, a press on the pane or the right
  pane closes the popup (`close_panels`, under "The downloads"), what was
  dropped on the bar to `bar_dropped` (under "Messages from the bar"), a motion
  of a divider to `drag_divider`, a download's event to the downloads
  list (`download_changed`), a new page's view built to `adopt`
  (under "New pages"), a command from a key or a menu item to `command`
  (under "The browser's commands"), the folder chooser's answer to
  `folder_chosen` (under "The settings"), the save panel's to
  `save_chosen` (under "Save As"), a placeholder card's saying it
  is ready to `card_ready` (under "Arranging the views"), and the block
  lists' progress to `handle_lists`.
- An event from an error page's view (D141) is handled for the place it
  shows in, if that view is still the one shown there (`is_error_view`).
- An event from a page's view or shell is handled for the page its key
  names, but only if the view that sent it is still that page's running
  view (`is_current`: the page has one, and it has the key's generation).
  Otherwise the event is stale, and it is logged and dropped.
  There are two exceptions, each something that happened whatever became
  of the view. A sign-in typed in an address that a view has just sent
  (`ViewEvent::SignInSent`) is said in a notice
  (`ui::NoticeKind::SignInSent`; the Human, 2026-12-04 22:36) whether or
  not its view is still running, since the name and password were sent
  either way, even if the page closed or loaded again right after. And a
  Markdown page's Save As end (`ViewEvent::Saved`, by its number) goes
  to `markdown_saved` ("Save As"), since the file was written or not
  either way: it tells the file's text it is saved, after its page is
  closed, typed over, sent Home, replaced by a link, or ended by a flip
  of the switch.

```rust
impl Browser {
    fn handle_event(&mut self, event: Event<'_, AppEvent>) -> bool {
        if acts_elsewhere(&event) {
            self.end_drag_here("elsewhere");
        }
        match event {
            Event::WindowEvent { event: WindowEvent::ThemeChanged(theme), .. } => self.system_theme_changed(theme),
            Event::WindowEvent { window_id, event, .. } if window_id == self.settings_window.window().id() => {
                self.settings_window_event(event);
            }
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => return self.close_window(),
            Event::WindowEvent { event: WindowEvent::Resized(physical), .. } => self.resized(physical),
            Event::UserEvent(AppEvent::Quit) => {
                self.save();
                testlog::event!("quit", {});
                return true;
            }
            Event::LoopDestroyed => {
                self.save();
                return true;
            }
            Event::UserEvent(AppEvent::Chrome(message)) => self.handle_chrome(message),
            Event::UserEvent(AppEvent::Pane(message, seq)) => self.handle_pane(message, seq),
            Event::UserEvent(AppEvent::PaneRefused(seq)) => self.pane_refused(seq),
            Event::UserEvent(AppEvent::Card(place, ui::CardMessage::Ready {})) => self.card_ready(place),
            Event::UserEvent(AppEvent::Suggest(message)) => self.handle_suggest(message),
            Event::UserEvent(AppEvent::Settings(message)) => self.handle_settings(message),
            Event::UserEvent(AppEvent::Popup(message)) => self.handle_popup(message),
            Event::UserEvent(AppEvent::PopupEnded) => self.popup_ended(),
            Event::UserEvent(AppEvent::Find(message)) => self.handle_find(message),
            Event::UserEvent(AppEvent::Notices(message)) => self.handle_notices(message),
            Event::UserEvent(AppEvent::FindPressed) => {
                self.ui.find.set_keyboard(true);
                self.close_panels(Handover::Kept);
            }
            Event::UserEvent(AppEvent::BarPressed) => self.ui.find.set_keyboard(false),
            Event::UserEvent(AppEvent::PaneClicked | AppEvent::NoticesPressed) => {
                self.ui.find.set_keyboard(false);
                self.close_panels(Handover::Kept);
            }
            Event::UserEvent(AppEvent::DividerPressed) => {
                self.ui.find.set_keyboard(false);
                self.close_panels(Handover::Page);
            }
            Event::WindowEvent { event: WindowEvent::Focused(focused), .. } => {
                testlog::event!("window-focused", { "focused": focused });
                if self.settings_open {
                    self.show_menus();
                }
                if focused {
                    self.right_menu.set(false);
                } else if !self.right_menu.get() {
                    let to = if self.settings_open { Handover::Kept } else { Handover::Page };
                    self.close_panels(to);
                }
                if !focused {
                    self.end_drag_here("window");
                }
            }
            Event::UserEvent(AppEvent::BarDropped { item, from_view }) => self.bar_dropped(&item, from_view),
            Event::UserEvent(AppEvent::Divider(divider, x)) => self.drag_divider(divider, x),
            Event::UserEvent(AppEvent::Download { id, event }) => self.download_changed(id, event),
            Event::UserEvent(AppEvent::Born) => self.adopt(),
            Event::UserEvent(AppEvent::Command(command)) => self.command(command),
            Event::UserEvent(AppEvent::FolderChosen(choice)) => self.folder_chosen(choice),
            Event::UserEvent(AppEvent::FileChosen { url, at }) => self.file_chosen(&url, at),
            Event::UserEvent(AppEvent::SaveChosen { n, path }) => self.save_chosen(n, path),
            Event::UserEvent(AppEvent::Lists(event)) => self.handle_lists(event),
            #[cfg(feature = "test-hooks")]
            Event::UserEvent(AppEvent::Step(target, message)) => return run_live_step(self, &target, message),
            Event::UserEvent(AppEvent::View { key, event: ViewEvent::Saved { n, saved } }) => self.markdown_saved(&key, n, saved),
            Event::UserEvent(AppEvent::View { key, event }) if self.is_error_view(&key) => {
                self.error_view_event(&key.page, event);
            }
            Event::UserEvent(AppEvent::View { event: ViewEvent::SignInSent { site, name }, .. }) => {
                self.notify(ui::NoticeKind::SignInSent { site, name });
            }
            Event::UserEvent(AppEvent::View { key, event }) if self.is_current(&key) => {
                self.handle_view(&key, event);
            }
            _ => {}
        }
        self.closing.ending
    }

    fn is_current(&self, key: &wrapper::ViewKey) -> bool {
        let current = self.running.get(&key.page).is_some_and(|r| r.gen() == key.gen);
        if !current {
            testlog::event!("stale-event", { "key": format!("{}#{}", key.page, key.gen) });
        }
        current
    }
}
```

A resize arranges the views for the window's new size, and tells the
popup its new size, if one is open ("The popup"). For the tests, it
also logs that size with the bounds the bar and the selected row's first
(leftmost, or only) view actually got; that is worked out only when logging is on, so a
plain build, where it never is, does none of it. A page in a full-screen
window of WebKit's own (`wrapper::in_own_full_screen_window`) has no bounds
in this window, so none are logged for it.

```rust
impl Browser {
    fn resized(&mut self, physical: PhysicalSize<u32>) {
        self.arrange();
        self.push_popup();
        if testlog::enabled() {
            let logical: LogicalSize<u32> = physical.to_logical(self.window.scale_factor());
            let left = self
                .ui
                .rows
                .shown()
                .first()
                .and_then(|id| self.running.get(id))
                .filter(|r| !wrapper::in_own_full_screen_window(r.view()))
                .and_then(|r| applied_bounds(&self.window, r.view()));
            testlog::write(
                "layout",
                serde_json::json!({
                    "width": logical.width, "height": logical.height,
                    "bar": applied_bounds(&self.window, &self.bar), "content": left,
                }),
            );
        }
    }
}
```

The bounds a view actually has, in logical pixels, as `[x, y, width,
height]`, as the engine reports them.

```rust
fn applied_bounds(window: &Window, view: &WebView) -> Option<serde_json::Value> {
    let scale = window.scale_factor();
    view.bounds().ok().map(|b| {
        let size = b.size.to_logical::<f64>(scale);
        let pos = b.position.to_logical::<f64>(scale);
        serde_json::json!([pos.x, pos.y, size.width, size.height])
    })
}
```

## Messages from the bar

When the bar's page says it is ready, it is sent its state, even if that is
the same as the last one sent (`ui::Ui::forget_bar`), and the downloads
list's; each shown page with no view (one whose view couldn't be built
at launch) is given the notice that says so (`notify_unopened`, "The
notices"), once; in a test-hooks
build, the first time, it is also given the test hooks' navigation
(`ready_once`, under "Our views' navigation"). An address typed in the bar goes to
`navigate_typed`. The bar's buttons are the browser's commands, and do
what their keys do (`act`, under "The browser's commands"): back,
forward, reload and stop act on the focused page; New makes a launcher in a new row (`ui::Navigator::new_launcher`, D118),
which `apply` builds and shows; Home (D169, right after Reload) makes the
active viewer home (`go_home`). `toggle_pane` opens or closes the pane, which is saved (the file keeps
it), and changes the layout, so the
views are arranged again, and the bar shows the pane's new state. The pane
is sent its state whichever way it went: that keeps it current without
depending on whether a hidden page runs the scripts it is sent, which is
unchecked. The ☰ button is the bar's last on both systems, and does what
each system expects (`ui::MenuButton`; a message the other system's
button sends is refused, `takes`). On Linux it opens and closes the menu
(`toggle_menu`, under "The popup"), and a press elsewhere in the bar
closes it, or a panel it opened (`close-popup`). On the Mac, whose menus are the menu bar's, it opens the Settings
window (`open_settings`, under "The settings"), as Settings… does. The shield's toggle goes to `toggle_trust` (see "Trust"), and the star's
to Add to / Remove from Favorites (`toggle_favorite`, under "The
favorites"). The bell opens and closes the right pane
(`toggle_right`, under "The notices"). While the error page shows (D141), Back
leaves it where there is something before it (`leave_refusal`), Reload
tries a failed load's address again (`retry_refusal`, D174), and Forward
and Stop, greyed in the bar, change nothing, nor does Reload on a refused
address's error page: the page they would act on is hidden under it.

```rust
impl Browser {
    fn handle_chrome(&mut self, message: ChromeMessage) {
        testlog::event!("chrome-message", { "message": format!("{message:?}") });
        if !ui::menu_button(ui::SYSTEM).takes(&message) {
            return;
        }
        match message {
            ChromeMessage::Ready {} => {
                #[cfg(feature = "test-hooks")]
                ready_once(&mut self.bar_ready, &self.bar);
                self.field_focused = false;
                self.update_field();
                self.ui.forget_bar();
                self.arrange();
                let unopened: Vec<String> = self.ui.rows.shown().into_iter().filter(|id| self.viewless(id)).collect();
                for id in unopened {
                    self.notify_unopened(&id);
                }
                self.push_bar_as("", true);
                self.push_downloads();
            }
            ChromeMessage::TogglePane {} => self.act(ui::Command::ToggleRows),
            ChromeMessage::New {} => self.act(ui::Command::NewRow),
            ChromeMessage::Home {} => self.act(ui::Command::Home),
            ChromeMessage::OpenSettings {} => self.open_settings(None),
            ChromeMessage::ClosePopup {} => self.close_panels(Handover::Kept),
            ChromeMessage::ToggleMenu {} => self.toggle_menu(),
            ChromeMessage::ToggleRightPane {} => self.toggle_right(),
            ChromeMessage::Navigate { input, selection } => self.navigate_typed(&input, true, selection),
            ChromeMessage::Suggest { input } => self.suggest_typed(&input),
            ChromeMessage::SuggestMove { by } => self.suggest_move(by),
            ChromeMessage::SuggestOpen { input } => self.open_chosen_suggestion(&input),
            ChromeMessage::SuggestAccept { input } => self.accept_completion(&input),
            ChromeMessage::Back {} => self.act(ui::Command::Back),
            ChromeMessage::Forward {} => self.act(ui::Command::Forward),
            ChromeMessage::Reload {} => self.act(ui::Command::Reload),
            ChromeMessage::Stop {} => self.act(ui::Command::Stop),
            ChromeMessage::ToggleTrust {} => self.toggle_trust(),
            ChromeMessage::ToggleFavorite {} => self.act(ui::Command::ToggleFavorite),
            ChromeMessage::FieldFocus { focused } => self.field_focus(focused),
        }
    }

    fn toggle_pane(&mut self) {
        self.ui.toggle_pane();
        self.save();
        self.arrange();
        self.push_bar();
        self.push_pane();
    }

    fn show_downloads(&mut self) {
        if self.ui.right_open() && self.ui.right_tab() == ui::RightTab::Downloads {
            self.close_right(false);
        } else {
            self.open_right(ui::RightTab::Downloads);
        }
    }
}
```

## The notices

Every notice (`ui.md`, "The notices") goes to the right pane's Notices tab, a trusted
view of our own floating over the right edge of the page area, which the
bell at the bar's right end opens and closes (the Human, 2026-12-04).
`notify` adds one, as it comes, with the time of day it came
(`notice_time`, the clock read once, as `ui::clock_time` writes it), and
logs it (`notice-added`, with its id, `null` when a notice of a kind with
a condition is open already and nothing is added; its count, above 1
when it merged into an identical one still open; its kind's name, its
title and details, and whether it is acknowledge-only); the bar is then
sent its state, its `address` event naming the notice's details as
`notice`, and the right pane its own (`push_notices`). Each place that
said something behind the bar's old notice icon (D141) gives a notice
instead: an address refused where no error page shows (`Refused`), a
shell's error end (`ShellEnded`), a shown page whose view couldn't be
built (`PageNotOpened`), an error page that couldn't be built
(`ErrorPageUnshown`), and the launch's unread At launch
(`TrustAtLaunch`, at launch).

`conditions` is what a kind's condition reads, as things stand; every
state the bar is sent first takes away the notices whose condition no
longer holds (`push_bar`, under "Telling the bar and the pane"), each
logged (`notice-gone`), so whatever changed the state (a flip by the
shield, the menu or a notice's own Trust now; At launch set in
Settings; the page's lane selected again and opened, or the page
closed), the notice goes with it. `unopened` is the navigator's pages,
in any lane, with neither a view nor an error page in their place
(`viewless`): a page not opened keeps its notice while another lane is
shown. `notify_unopened` gives a page's own notice, naming it
(`ui::page_name`).

```rust
fn notice_time() -> String {
    let now = ui::Clock::unix_secs() as u64;
    ui::clock_time(now, local_offset(now))
}

impl Browser {
    fn notify(&mut self, kind: ui::NoticeKind) {
        let (name, title, detail, acknowledge) = (kind.name(), kind.title(), kind.detail(), kind.acknowledge_only());
        let id = self.ui.notices.add(kind, notice_time());
        let count = id.and_then(|id| self.ui.notices.get(id)).map(|n| n.count);
        testlog::event!(
            "notice-added",
            { "id": id, "count": count, "kind": name, "title": title, "detail": detail, "acknowledge": acknowledge },
        );
        if id.is_some() {
            self.push_bar_as(&detail, false);
        }
    }

    fn conditions(&self) -> ui::NoticeConditions {
        let unopened =
            self.ui.rows.rows().iter().flat_map(|r| &r.pages).map(|p| p.id.clone()).filter(|id| self.viewless(id)).collect();
        ui::NoticeConditions {
            trusted: self.maker.trusted.get(),
            launch_unread: self.ui.launch_unread,
            unopened,
            passwords_open: self.maker.looser(ui::Member::AddressPasswords),
            missing: self.ui.settings.ask.clone(),
            asks: self.link_asked.current(),
        }
    }

    fn viewless(&self, id: &str) -> bool {
        !self.running.contains_key(id) && !self.refusals.contains_key(id)
    }

    fn notify_unopened(&mut self, id: &str) {
        if let Some(p) = self.ui.rows.page(id) {
            let kind = ui::NoticeKind::PageNotOpened { page: id.to_string(), name: ui::page_name(p) };
            self.notify(kind);
        }
    }
}
```

The right pane (the Human, 2026-12-05; `ui.md`, "The right pane") is
the notices and the downloads, each a tab of one view. `open_right`
opens it at a tab, or shows that tab if it is open at the other, and
`close_right` closes it; each is logged as `notices-pane` (whether it is
open, whether it opened by itself at launch, which is `false` here, and
the tab), the views are arranged again, the pane over the pages' right
edge (the Human, 2026-12-04: it floats, and never pushes or narrows a
page, whether or not the Sidebar is open), and the bar, the menus
(Show or Hide Downloads) and the pane's page told, the page by
`window.mako.tab` with the tab's name. What opens it says the tab:

- the bell (`toggle_right`) opens it at the tab most relevant
  (`ui::right_button_tab`: Notices while any notice is open, otherwise
  the tab shown last), or closes it;
- Show Downloads (`show_downloads`: its key, ⌘⌥L or Ctrl+J, and the
  menus' item) opens it at Downloads, or closes it if it is open there
  (D172);
- a notice at launch opens it at Notices ("Starting the browser").

Opened by the bell or Show Downloads, the user's own act, the pane takes
the keyboard (logged `notices-focus`), so the keys reach its tabs next,
and the popup and the suggestion list close; opened by itself at
launch it takes nothing, and
closes nothing: the user is elsewhere.
Closed by the bell, the keyboard stays in the bar, where the bell was
pressed; by Show Downloads, it goes to the page, as an arrangement
gives it. Escape in the pane, while it has the keyboard, closes it too
(`close`, logged `notices-pane` as the bell's is), on either tab, and
the keyboard goes back to the bell, with its ring, as it goes back to
the ☰ button when Escape closes the menu. Nothing else closes it: not a
press on a page, nor the Sidebar opening or closing (both may be open
at once), nor a panel opening, nor the window losing the keyboard (the
notice pane's rule, the Human, 2026-12-05). The tab the user chooses in
the pane (`show-tab`) is kept as the tab shown last (`notices-tab`), in
memory only.

```rust
impl Browser {
    fn toggle_right(&mut self) {
        if self.ui.right_open() {
            self.close_right(false);
        } else {
            let tab = ui::right_button_tab(self.ui.notices.count(), self.ui.right_tab());
            self.open_right(tab);
        }
    }

    fn open_right(&mut self, tab: ui::RightTab) {
        if self.ui.open_right(tab) {
            testlog::event!("notices-pane", { "open": true, "launch": false, "tab": tab.name() });
            let popup_closed = self.ui.close_popup().is_some();
            let suggest_closed = self.ui.close_suggest();
            self.arrange_for(false);
            self.push_bar();
            self.push_notices();
            self.push_downloads();
            let _ = self.notices.evaluate_script(&format!("window.mako && window.mako.tab({:?});", tab.name()));
            if suggest_closed {
                self.push_suggest();
            }
            if popup_closed {
                self.push_popup();
            }
            self.show_menus();
        }
        wrapper::focus(&self.notices);
        testlog::event!("notices-focus", {});
    }

    fn close_right(&mut self, to_bell: bool) {
        if !self.ui.close_right() {
            return;
        }
        testlog::event!("notices-pane", { "open": false, "launch": false, "tab": self.ui.right_tab().name() });
        self.arrange_for(!to_bell);
        self.push_bar();
        self.show_menus();
        if to_bell {
            let _ = self.bar.focus();
            let _ = self.bar.evaluate_script("window.mako && window.mako.focusBell();");
        }
    }
}
```

`push_notices` sends the right pane its notices' state
(`ui::Ui::notices_state`) when it changed, logged as `notices` with the
ids in the order shown, the order, and how many are acknowledge-only.
Its page asks for it again when it has loaded (`ready`), and is then
sent the downloads list (`push_downloads`, "The downloads") and the tab
to show too.

The pane's messages (`ui::NoticesMessage`) act only on a notice still
open, and only as its kind allows (`ui::Notices::act`,
`ui::Notices::acknowledge`); any other is logged as `notice-refused`
and does nothing. An answer (`act`, logged `notice-action`) removes the
notice and then runs: Trust now flips the switch as the shield does
(`toggle_trust`), only from untrusted, so a user who has trusted since
isn't untrusted by it; Settings opens the Settings window
(`open_settings`), on both systems; a setting-missing notice's two
answers (`KeepSafe`, `UseDefault`) are the Settings window's own
message setting it to the safe value or the default
(`handle_settings`, `Trust` or `TrustAtLaunch`), so the notice and the
window answer by one path: setting At launch or a member settles its
own question and no other, taking it out of the settings' `ask`
(`change_settings` writes `settings.toml` as version 4), and At launch
also settles an unread At launch (`ui::Ui::launch_unread`), so its
notice goes too; any other change keeps every question open. ✓ removes one acknowledge-only notice
(`notice-acknowledged`); Acknowledge All every one, leaving those that
need an answer (`notices-acknowledged`, with how many). The order is the
pane's Sort button (`notices-sort`). After each, the bar and the pane are
sent their states, the notices' logged as `notices` with their ids and
each one's button labels (made only while the test log is on). The Downloads tab's controls cancel, pause or resume
a download, named by the number of the id the list gave it (the message
holds the number `ui::parse_notices` read); the platform does it
(`wrapper::Downloads`).

```rust
impl Browser {
    fn push_notices(&mut self) {
        let Some(state) = self.ui.notices_state() else { return };
        let ids: Vec<u64> = state.items.iter().map(|i| i.id).collect();
        testlog::event!("notices", {
            "ids": ids, "newest": state.newest, "acknowledgeable": state.acknowledgeable,
            "buttons": state.items.iter().map(|i| (i.id, i.buttons.iter().map(|b| b.label.as_str()).collect::<Vec<_>>())).collect::<Vec<_>>(),
        });
        let json = serde_json::to_string(&state).expect("the notices' state serializes");
        let _ = self.notices.evaluate_script(&format!("window.mako && window.mako.update({json});"));
    }

    fn handle_notices(&mut self, message: ui::NoticesMessage) {
        testlog::event!("notices-message", { "message": format!("{message:?}") });
        match message {
            ui::NoticesMessage::Ready {} => {
                #[cfg(feature = "test-hooks")]
                ready_once(&mut self.notices_ready, &self.notices);
                self.ui.forget_notices();
                self.push_notices();
                self.push_downloads();
                let tab = self.ui.right_tab().name();
                let _ = self.notices.evaluate_script(&format!("window.mako && window.mako.tab({tab:?});"));
            }
            ui::NoticesMessage::Act { id, action } => {
                // The tab its setting lives on, and its kind, read while it is open.
                let tab = self.ui.notices.get(id).map(|n| n.kind.settings_tab());
                let kind = self.ui.notices.get(id).map(|n| n.kind.clone());
                let Some(action) = self.ui.notices.act(id, action) else {
                    testlog::event!("notice-refused", { "id": id, "action": action });
                    return;
                };
                testlog::event!("notice-action", { "id": id, "action": action });
                self.push_bar();
                match action {
                    ui::NoticeAction::TrustNow => {
                        if !self.maker.trusted.get() {
                            self.toggle_trust();
                        }
                    }
                    ui::NoticeAction::Settings => self.open_settings(tab),
                    // macOS's own place for allowing Mako a folder; only macOS
                    // posts the notice that offers it (B134).
                    ui::NoticeAction::PrivacySettings => wrapper::open_files_and_folders_settings(),
                    // Dismiss answers a link's question, or only lets a
                    // notice go (a download macOS didn't allow).
                    ui::NoticeAction::OpenLink | ui::NoticeAction::Dismiss => {
                        let Some(ui::NoticeKind::FileLinkAsk { page, seq, .. }) = kind else { return };
                        self.file_link_answered(&page, seq, action == ui::NoticeAction::OpenLink);
                    }
                    ui::NoticeAction::KeepSafe | ui::NoticeAction::UseDefault => {
                        let Some(ui::NoticeKind::SettingMissing(missing)) = kind else { return };
                        let safe = action == ui::NoticeAction::KeepSafe;
                        // The answer is the Settings window's own message for that setting.
                        self.handle_settings(match missing {
                            ui::Missing::TrustAtLaunch => ui::SettingsMessage::TrustAtLaunch {
                                value: if safe { ui::TrustAtLaunch::AlwaysUntrusted } else { ui::TrustAtLaunch::AsQuit },
                            },
                            ui::Missing::Member(member) => ui::SettingsMessage::Trust {
                                member,
                                link: if safe { ui::Link::Safer } else { ui::Link::Follows },
                            },
                        });
                    }
                }
            }
            ui::NoticesMessage::Acknowledge { id } => {
                if !self.ui.notices.acknowledge(id) {
                    testlog::event!("notice-refused", { "id": id, "action": "acknowledge" });
                    return;
                }
                testlog::event!("notice-acknowledged", { "id": id });
                self.push_bar();
            }
            ui::NoticesMessage::AcknowledgeAll {} => {
                let count = self.ui.notices.acknowledge_all();
                testlog::event!("notices-acknowledged", { "count": count });
                self.push_bar();
            }
            ui::NoticesMessage::Sort { newest } => {
                self.ui.notices.set_newest_first(newest);
                testlog::event!("notices-sort", { "newest": newest });
                self.push_notices();
            }
            ui::NoticesMessage::ShowTab { tab } => {
                // Only while it is open: a stale one opens nothing.
                if !self.ui.right_open() {
                    return;
                }
                self.ui.open_right(tab);
                testlog::event!("notices-tab", { "tab": tab.name() });
                self.push_downloads();
                self.show_menus();
            }
            ui::NoticesMessage::CancelDownload { id } => self.downloads.cancel(id),
            ui::NoticesMessage::PauseDownload { id } => self.downloads.pause(id),
            ui::NoticesMessage::ResumeDownload { id } => self.downloads.resume(id),
            ui::NoticesMessage::Close {} => self.close_right(true),
        }
    }
}
```

An address typed in the bar is normalized (`ui::normalize_input`) and
checked first. Text the field types that is a search (D215,
`ui::search_or_address`) loads Brave Search; a drop stays an address
(`ui::address_only`). An address the policy refuses never reaches a page, and
the error page shows in the focused page's place, or the empty view's,
instead (`show_refusal`, under "Refused addresses"; D141). An address
that is taken leaves any error page there (`clear_refusal`). Text that
isn't an address gets the error page only when typed, the user's own text
(`navigate_user`, with `typed`): dropped, from a page or from anywhere,
it is a notice (`notify`, "The notices"), which names none of it, and the
field keeps the page's address: a page's text that isn't an address never
reaches the field or our page (M5 T9 round 2, Q40's provisional default).
A folder the engine shows nothing for (macOS, `user_address`; M5 Q26),
typed or dropped, is a notice too, as on the launcher:
there is no page to show in the row's place.
A page's text that is an address does: a `javascript:`, `data:`,
`file:` or `blob:` address (a link or text) dragged onto the bar, refused, is shown as the
refused address, as the URL parser writes it (control and bidi
characters escaped), the way the error page shows any refused address. A
web page that has a view and has committed a page loads it there, and the
navigator is left as it is: the page's address is the one the engine
commits (`committed`, which saves it as the user's), so a load that fails
or never commits leaves the page's address the committed one, never the
one typed, even for a moment (D174). Otherwise the navigator says which
page it goes to (`ui::Navigator::typed`): the focused page, or with nothing
selected a new page in a new row, with the address typed as its address,
which it keeps if its load fails, as a browser's new tab keeps the address
that failed (D174, "Refused addresses"). A web page with a view but
nothing committed (one whose first load failed) loads it there too. A
Markdown file's or a table file's address is never loaded in a web
page's view, nor is a JSON file's in the view the page has (it is
guessed, "A table"), and a Markdown page's or a table's view loads
nothing else:
either way the focused page is given the address (`typed`) and a new
view, the Markdown viewer's, the grid's or a web page's ("A Markdown
page", "A table"). Any other page is given a new view by
`apply`, which loads the address the navigator gave it; so a terminal's view
is dropped first, which ends its shell (D42), and so is a launcher's, so the
page typed replaces the launcher in its row (D118). With nothing selected
the address is typed over the empty view's launcher (D54), so the new
page is noted as typed on a launcher (`from_launcher`), as a page opened
from that launcher by a favorite or a drop is (`dropped`): Back from its
failed first load makes its row a launcher row, as for a launcher row's
page.

An address that passed its checks, over a page whose change would drop
the last text holding unsaved edits, waits for the question about them
(`leave_asked`, "Closing with unsaved edits"): nothing is changed until
the answer, and Save As… or Discard takes the same step again, from the
same text, as typed (`field`: from the bar's field, given back to it on
Cancel, with `selection`, the field's caret or selection at Return when
the bar sent one), or dropped. While the page is held by such a question nothing
typed over it is done.

An address typed with a password before its host is a member of the
trust switch (`ui.md`, "What the trust switch switches"). At its safer
form it is refused as above, with its error page, and when the looser
form would open it, a notice offers Settings too
(`ui::NoticeKind::PasswordRefused`, `ui::password_would_open`). At its
looser form the sign-in is split from the address
(`ui::split_sign_in`): only the address without it is loaded, given to
the navigator and shown, and the name and password go to the page's view
with its load (`typed_sign_in`, taken by `load_user`), whichever way the
page gets its view; whatever is left of it once the page has been
loaded, or not, is dropped.

```rust
impl Browser {
    fn navigate_typed(&mut self, input: &str, field: bool, selection: Option<ui::FieldSelection>) {
        if self.ui.close_suggest() {
            self.push_suggest();
        }
        self.navigate_user(input, true, field, selection);
    }

    fn navigate_user(&mut self, input: &str, typed: bool, field: bool, selection: Option<ui::FieldSelection>) -> Option<String> {
        let slot = self.focused().unwrap_or_default();
        if !slot.is_empty() && self.unsaved_busy(&slot) {
            return None;
        }
        let url = match self.user_address(input, typed) {
            Ok(url) => url,
            Err(why @ ui::Refused::Policy(viewer::Reason::Credentials))
                if typed && ui::password_would_open(input, wrapper::LOADS_FOLDERS) =>
            {
                self.notify(ui::NoticeKind::PasswordRefused);
                self.show_refusal(slot, ui::refusal(input, why));
                return None;
            }
            Err(ui::Refused::NotAnAddress) if !typed => {
                self.notify(ui::NoticeKind::Refused(ui::Refused::NotAnAddress));
                return None;
            }
            Err(ui::Refused::Folder) => {
                self.notify(ui::NoticeKind::Refused(ui::Refused::Folder));
                return None;
            }
            Err(why) => {
                self.show_refusal(slot, ui::refusal(input, why));
                return None;
            }
        };
        let (url, sign_in) = ui::split_sign_in(&url);
        if !slot.is_empty() {
            let to = Some((url.clone(), false));
            let mut moves = vec![(slot.clone(), to.clone())];
            let partner = self.split_partner(&slot).filter(|p| self.ui.rows.page(p).is_some_and(|p| p.url == url) && self.judged.contains_key(p));
            if let Some(partner) = partner {
                moves.push((partner, to));
            }
            let leave = Leave::Address { input: input.to_string(), typed, field, selection };
            if self.leave_asked(&moves, leave) {
                return None;
            }
        }
        self.clear_refusal(&slot);
        let committed = |id: &String| matches!(self.running.get(id), Some(Running::Page(p)) if p.nav.borrow().committed().is_some());
        let over_empty = self.focused().is_none();
        let markdown = viewer::markdown::is_markdown(&url);
        let table = grid::is_table(&url) || grid::is_json(&url);
        let page = match self.focused().filter(committed).filter(|_| !markdown && !table) {
            Some(page) => page,
            None => self.ui.rows.typed(&url),
        };
        self.judged.remove(&page);
        if let Some(partner) = self.split_partner(&page).filter(|p| self.ui.rows.page(p).is_some_and(|p| p.url == url)) {
            if self.judged.remove(&partner).is_some() {
                self.stop(&partner);
            }
        }
        *self.typed_sign_in.borrow_mut() = sign_in.map(|s| (page.clone(), s));
        if over_empty {
            self.from_launcher.insert(page.clone());
        }
        self.ui.not_as_table(&page);
        if !markdown && !table && matches!(self.running.get(&page), Some(Running::Page(_))) {
            self.load_user(&page, &url);
        } else {
            self.stop(&page);
        }
        self.apply();
        self.typed_sign_in.borrow_mut().take();
        Some(url)
    }
}
```

While the address field has typed text (D216), the bar sends it
(`suggest`) and Rust answers from what is already on the machine: the
history, the favorites and the open lanes (`Ui::type_suggest`, which
ranks them with `ui::suggest`, at most `ui::SUGGEST_LIMIT`). Nothing is
fetched. The best page whose address, without its scheme, starts with
the typed text is completed in the field (`ui::inline_completion`); a
search row never is. The rows are drawn in the list's view, under the
field. An empty field, text too long to be an address (which `ui::parse`
reads as empty), or a query with no row, closes it, and the bar is sent
`null`. The field sends `suggest` for text the user typed, and
sends an empty one only to close a list that query opened. A blur, or an
empty field, when nothing was typed closes the list in the page and
sends no message: a click on a bar button blurs the field inside the
bar's view, which Rust does not hear as the window losing the keyboard.
The list exists only while typing. ↑↓ moves the highlight
(`suggest_move`). Return after them opens
the row the arrows moved to, when the list is for the typed text the
bar sends with it (`open_chosen_suggestion`); otherwise, with no row
moved or the list closed, it is Return on that text, as `navigate`. A
page loads as an address only (`address_only`, through `navigate_user` with search
false) and the search row loads Brave (`user_address`). Return on the
field's inline completion opens the completed row the same way
(`accept_completion`), by its stored address, scheme and all, never the
text the field shows; if the field's text is no longer the query and
completion Rust holds, it is typed text, as `navigate` is. A press on a
row does the same (`handle_suggest`). Opening one closes the list and
the field, and logs `suggest-open` with the URL `navigate_user` says it
loaded (empty when it was refused), so the address is made once. The popup closes when the list opens, so only one panel is
open; the right pane, no panel, stays.

```rust
impl Browser {
    fn suggest_typed(&mut self, input: &str) {
        let changed = self.ui.type_suggest(input, &self.history);
        if changed && self.ui.suggest_open() {
            let popup = self.ui.close_popup().is_some();
            self.push_suggest();
            self.arrange_for(false);
            if popup {
                self.push_popup();
            }
            self.show_menus();
        } else if changed {
            self.push_suggest();
            self.arrange_for(false);
        } else {
            self.push_suggest();
        }
    }

    fn suggest_move(&mut self, by: i64) {
        if self.ui.move_suggest(by as i32) {
            self.push_suggest();
        }
    }

    fn open_chosen_suggestion(&mut self, input: &str) {
        match self.ui.chosen_suggestion(input) {
            Some(row) => self.open_suggestion(row),
            None => self.navigate_typed(input, true, None),
        }
    }

    fn accept_completion(&mut self, input: &str) {
        match self.ui.completed_suggestion(input) {
            Some(row) => self.open_suggestion(row),
            None => self.navigate_typed(input, true, None),
        }
    }

    fn open_suggestion(&mut self, row: ui::Suggestion) {
        let (input, search) = match &row {
            ui::Suggestion::Page { url, .. } => (url.clone(), false),
            ui::Suggestion::Search(query) => (query.clone(), true),
        };
        self.ui.close_suggest();
        self.push_suggest();
        self.arrange_for(false);
        let _ = self.bar.evaluate_script("window.mako && window.mako.deactivate && window.mako.deactivate();");
        let url = self.navigate_user(&input, search, true, None).unwrap_or_default();
        testlog::event!("suggest-open", { "url": &url, "search": search });
    }

    fn handle_suggest(&mut self, message: ui::SuggestMessage) {
        testlog::event!("suggest-message", { "message": format!("{message:?}") });
        match message {
            ui::SuggestMessage::Ready {} => {
                #[cfg(feature = "test-hooks")]
                ready_once(&mut self.suggest_ready, &self.suggest);
                self.push_suggest();
            }
            ui::SuggestMessage::Pick { index } => {
                if let Some(row) = self.ui.suggest_at(index as usize) {
                    self.open_suggestion(row);
                }
            }
        }
    }

    fn push_suggest(&self) {
        let list = self.ui.suggest_list();
        let field = self.ui.suggest_field();
        let open = self.ui.suggest_open();
        let query = field.as_ref().map(|f| f.query.clone()).unwrap_or_default();
        let moved = field.as_ref().is_some_and(|f| f.moved);
        testlog::event!("suggest", { "open": open, "query": query, "rows": list.rows.len(), "moved": moved });
        let json = serde_json::to_string(&list).expect("the suggestion list serializes");
        let _ = self.suggest.evaluate_script(&format!("window.mako && window.mako.show && window.mako.show({json});"));
        let field_js = match &field {
            Some(state) => serde_json::to_string(state).expect("the suggestion field serializes"),
            None => "null".to_string(),
        };
        let _ = self.bar.evaluate_script(&format!("window.mako && window.mako.suggest && window.mako.suggest({field_js});"));
    }
}
```

Anything with an address dropped on the bar opens as that address typed
would (M5 T12): a link, a URL as text, or a file, its `file:` address
(M5 Q10, the Human, replacing T12's "files dropped there do nothing"). It
goes to `navigate_user` (as dropped), with the same checks and the same
place, the focused row. As other browsers do: a link dropped on Chrome's
or Firefox's address bar opens in the current tab, and Chrome opens a
dropped local file. The bar took only one item, a drop's first
(`bar_drops`, `wrapper/mod.md`). A `file:`, `data:` or
`blob:` address dragged from one of our web pages is refused first, as
on the launcher (`refused_from_page`, D147), and the error page shows
where a typed address's would. Text that isn't an address is a notice
(`navigate_user`, as dropped).

```rust
impl Browser {
    fn bar_dropped(&mut self, item: &str, from_view: bool) {
        match self.refused_from_page(item, from_view) {
            Some(why) => {
                let slot = self.focused().unwrap_or_default();
                self.show_refusal(slot, ui::refusal(item, why));
            }
            None => {
                self.navigate_user(item, false, false, None);
            }
        }
    }
}
```

Back, forward and reload are the user's own actions, so `user_load` goes
through `user_navigates` (below), as an address typed does (`load_user`),
with no address, since the engine chooses it.
`stop_load` clears the user's marks and
stops the load in the engine. Stop leaves the page's dialogs: the page
stays, so its dialogs stay (D159). The engine reports the page loading until
the stopped load has finished, as for any load: until then it may still
give the stopped address as its URL, which `shown_url` would otherwise
take for the page's own change (D8).

```rust
impl Browser {
    fn user_load(&self, load: fn(&WebView) -> wry::Result<()>) {
        let Some(page) = self.focused_view() else { return };
        page.user_navigates(None, load);
    }

    fn stop_load(&self) {
        let Some(page) = self.focused_view() else { return };
        page.nav.borrow_mut().cancel();
        wrapper::stop(&page.view);
    }
}
```

## The downloads

This run's downloads are the right pane's Downloads tab ("The notices",
above; D172's list, the Human, 2026-12-05). A download's event
(`AppEvent::Download`) changes its item in the list
(`ui::DownloadList::apply`), and the pane and the bar are sent it only if
it changed: the list to the pane (`push_downloads`), and the bar its
state, whose bell draws the downloads' progress
(`ui::DownloadList::progress`). A download starting opens nothing (the
Human, 2026-12-05): the bell's progress shows it. A download is not a
page's: it goes on, stays listed, and ends in the list after the page
that started it is closed or navigated, or its view is ended by a flip
of the switch. A Markdown page's Save As is not a download, and is not
listed ("Save As").

A download macOS refused Mako the folder for (`ui::DownloadFailure::NotAllowed`,
B134) is failed in the list with its reason, and also said in a notice
(`ui::NoticeKind::DownloadNotAllowed`), with the button that opens the
place where the user allows Mako; so is one that ended while macOS
was still asking about its folder (`ui::DownloadFailure::Unanswered`,
`ui::NoticeKind::DownloadUnanswered`). The list says what happened to that
download, and the notice how to go on. It is posted once a download, as
the list's item changes to failed; the wrapper's later report of the
same end changes nothing, and so posts nothing.

```rust
impl Browser {
    fn download_changed(&mut self, id: u64, event: ui::DownloadEvent) {
        let notice = match &event {
            ui::DownloadEvent::Failed(ui::DownloadFailure::NotAllowed(folder)) => {
                Some(ui::NoticeKind::DownloadNotAllowed(folder.clone()))
            }
            ui::DownloadEvent::Failed(ui::DownloadFailure::Unanswered(folder)) => {
                Some(ui::NoticeKind::DownloadUnanswered(folder.clone()))
            }
            _ => None,
        };
        if self.ui.downloads.apply(id, event) {
            if let Some(kind) = notice {
                self.notify(kind);
            }
            self.push_downloads();
            self.push_bar();
        }
    }
}
```

`close_panels` closes the popup (the ☰ menu or a panel it opened, D180;
"The popup", below) and the suggestion list, on Escape, on a press in
the bar outside the ☰ button, and on a press on anything else outside
it: a page, a terminal, a launcher or an error page (`clicked`, which
closes it itself, under "Events from a page's view"), the pane
(`AppEvent::PaneClicked`), the right pane (`AppEvent::NoticesPressed`)
or a divider (`AppEvent::DividerPressed`); and when the window loses the
keyboard (as a popover closes when its app is left), when a page shown
goes full screen (`full_screen_changed`) and when a page shown asks a
dialog (`ViewEvent::Dialog`), which needs the user's attention. A press
in the popup itself closes nothing. Only a change is acted on: the views
are arranged and the popup and the bar told. The popup had the keyboard
(`arrange`), and where it goes next (`Handover`) depends on what closed
it. Escape in the ☰ menu gives it to the ☰ button, which it hangs from,
for a keyboard user (Space or Return opens the menu again); a panel the
menu opened (Clear Browsing Data…, Keyboard Shortcuts) has no button,
and gives it to the page. A press in the bar or the pane has already
given that view the keyboard, and the arrangement leaves it there: given
back to the page, it would be taken from the address field just clicked
into. Anything else gives it back to the focused page, as an arrangement
does (or to the page's dialog, which takes it from there), except the
browser's window losing the keyboard while Settings is open: the popup
still closes, and the keyboard stays with Settings. The right pane is
no panel, and none of these close it.

```rust
impl Browser {
    fn close_panels(&mut self, to: Handover) {
        let menu = self.ui.popup() == Some(ui::Popup::Menu);
        if !self.ui.close_panels() {
            return;
        }
        let button = match to {
            Handover::Button if menu => Some("focusMenu"),
            _ => None,
        };
        self.arrange_for(matches!(to, Handover::Page) || (matches!(to, Handover::Button) && button.is_none()));
        self.panels_closed();
        if let Some(focus) = button {
            let _ = self.bar.focus();
            let _ = self.bar.evaluate_script(&format!("window.mako && window.mako.{focus}();"));
        }
    }
}
```

Where the keyboard goes as the popup closes, which had it: to the
focused page, as an arrangement gives it (`Page`); left where the press
that closed it put it (`Kept`); or to the button it dropped from
(`Button`).

```rust
#[derive(Clone, Copy)]
enum Handover {
    Page,
    Kept,
    Button,
}
```

## The popup

The popup (D180, `ui::Popup`) is one view of the browser's own that shows
Linux's ☰ menu (the Mac's ☰ button opens the settings instead,
`ui::MenuButton`), or one of the two panels the menus open on both systems,
Clear Browsing Data… and Keyboard Shortcuts, over the page (D172's
placing): it has the keyboard while open, and closes on a
press outside it, the window losing the keyboard, a dialog or full
screen (`close_panels`, above). Only one of it and the suggestion list
is open at a time (`ui::Ui::open_popup`); the right pane stays open
under it. When its page says it is ready it is
sent what it shows, if anything; in a test-hooks build, the first time,
it is also given the test hooks' navigation (`ready_once`). A message from
it is logged as `popup-message`.

- **Close** (Escape, Cancel, Close) closes it. The menu's gives the
  keyboard back to the ☰ button, where it was before the menu opened, as
  the right pane's Escape does to the bell; a panel's gives it to
  the page, as a closed dialog does.
- **A menu item** runs its command (`command`, logged as from a key),
  once the menu has closed, as a menu closes before its item acts; but
  only while the menu is open and only if the item is in this system's
  menu and applies now (`ui::Ui::menu_applies`), so the page can't run
  what the menu greys or doesn't hold. Clear
  Browsing Data… and Keyboard Shortcuts then open their panels in its
  place (`act`).
- **A submenu** of the ☰ menu (`submenu`, a submenu's title, or none
  for the top level) is shown, only while the menu is open and the
  submenu is shown there (`ui::Ui::open_submenu`): the menu is sent its
  state with that level, and placed at its height (`push_popup`).
- **Clear** clears what was checked, each with T6's clearing (D167,
  D168; "Clearing what trusted mode keeps", under "Trust"): the history
  (`clear_history`), the cookies and site data, the cache
  (`clear_web_data`), and nothing else; only while Clear Browsing Data…
  is open. It closes the panel first.

- **Laid out**: its page has the state last sent applied, laid out at
  the size it was told (`laid-out`, with that state's number).
  Only then does the popup come on screen (`popup_shown`, and an
  arrangement, which places it, raises it and gives it the keyboard),
  logged as `popup-shown`. Until then it is open but off the window, at
  its new size (`arrange`). So the popup never shows a frame of what it
  showed before, or of its old size, before its own (T9a's review, round
  1: shown at once, it showed the menu laid out 1200 px wide for a
  moment). The page lays itself out at the size it is told, not its
  viewport's: WebKitGTK takes a view's new size only at a frame it
  draws, and a view off the window draws none, so its viewport can keep
  the old size until it is on screen (seen: 300 px, the menu's, after the
  view was given the shortcuts' 640, with no resize event). A report for
  an older state, or once it is on screen, changes nothing. Limits: only
  the first showing waits for it; a later state (the menu's greying
  changing under it) or a resize while it is on screen is applied as it
  comes, and may show one frame of the old layout first. And what the
  first frame on screen shows isn't checked at the pixel level: the tests
  read the page's elements, which have the new state, and WebKitGTK may
  show the last frame it drew until it draws again.
- **Its web process ends** (`AppEvent::PopupEnded`, from the engine,
  `wrapper::on_process_ended`; Linux only, `macos.md` says why): whatever
  it showed, if anything, is closed (`popup_ended`), as by its Escape
  (the keyboard back to the ☰ button for the menu, to the page for a
  panel), so nothing is left open off the window, or on it unanswering;
  with nothing open, nothing else is touched (an open right pane
  stays). Its page is marked as gone (`popup_dead`) and loaded again at
  the next open (`open_popup`), which it then shows once it says it is
  ready and has laid the state out, as at launch: not at once, so a page
  that keeps ending costs one load for each time the user opens it, never
  a loop. Nothing else tells
  of a page that never answers (no Ready, no laid-out), and no timer
  waits for one: such a popup stays open off the window until something
  closes it (a press outside, the window losing the keyboard).

`toggle_menu` is Linux's ☰ button: it opens the menu, or closes it if it is
open (the keyboard then back to the page, as an arrangement gives
it). `open_popup` opens one, arranges
the views for it (the popup placed off the window, waiting for its
page, above) and tells the popup, the bar, and whichever panel it
closed. `push_popup` sends the popup what it shows
(`ui::Ui::popup_state`) with the size it is placed at
(`ui::popup_panel`) and the state's number (`popup_seq`), or that it
shows nothing, and the bar which is open, for the ☰ button and its
presses, if that differs from what it was last sent (`popup_sent`): the
menu is sent its items again only when they or its size change, so it
isn't redrawn under a click (as the right pane's download rows aren't,
`assets/chrome/notices.html`). Where the place changed while the
popup is open (the ☰ menu's height follows its level and its items,
`ui::Ui::menu_height`), the view is placed there first (`place_popup`,
the arrangement's own placing), and, while it is on screen, the
outline's clear area takes its new place (`Container::keep_popup_clear`,
the popup's part of `keep_clear`), without arranging the rest. That the
outline is then drawn clear of the resized menu on Linux is unchecked:
no test reads the outline's clear area after a resize. It logs
`popup` with which is open (`open`, none when closed), the ☰ menu's
level (`level`) and its place (`place`). A level's change may show one
frame of the old level at the new size, as a later state does (the
limit under **Laid out**, above). Closed, the popup is off screen until its
next page reports again. A resize sends it again, so a popup waiting for
its page is told the size it will now have. Like the others, the state
is strings and flags, and can't fail to serialize.

```rust
impl Browser {
    fn handle_popup(&mut self, message: ui::PopupMessage) {
        testlog::event!("popup-message", { "message": format!("{message:?}") });
        let open = self.ui.popup();
        match message {
            ui::PopupMessage::Ready {} => {
                #[cfg(feature = "test-hooks")]
                ready_once(&mut self.popup_ready, &self.popup);
                *self.popup_sent.borrow_mut() = None;
                self.push_popup();
            }
            ui::PopupMessage::Close {} => {
                let to = if open == Some(ui::Popup::Menu) { Handover::Button } else { Handover::Page };
                self.close_panels(to);
            }
            ui::PopupMessage::Command { command } => {
                if open == Some(ui::Popup::Menu) && self.ui.menu_applies(ui::SYSTEM, command) {
                    self.close_panels(Handover::Page);
                    self.command(command);
                }
            }
            ui::PopupMessage::Submenu { menu } => {
                if self.ui.open_submenu(menu) {
                    self.push_popup();
                }
            }
            ui::PopupMessage::Clear { history, cookies, cache } => {
                if open != Some(ui::Popup::ClearData) {
                    return;
                }
                self.close_panels(Handover::Page);
                if history {
                    self.clear_history();
                }
                if cookies {
                    self.clear_web_data(wrapper::WebData::Cookies);
                }
                if cache {
                    self.clear_web_data(wrapper::WebData::Cache);
                }
            }
            ui::PopupMessage::LaidOut { seq } => {
                if open.is_some() && !self.popup_shown.get() && seq == self.popup_seq.get() {
                    self.popup_shown.set(true);
                    testlog::event!("popup-shown", { "open": open.map(ui::Popup::name) });
                    self.arrange();
                }
            }
        }
    }

    fn popup_ended(&mut self) {
        let open = self.ui.popup();
        testlog::event!("popup-ended", { "open": open.map(ui::Popup::name) });
        #[cfg(feature = "test-hooks")]
        {
            self.popup_ready = false;
        }
        *self.popup_sent.borrow_mut() = None;
        self.popup_dead.set(true);
        if let Some(open) = open {
            self.close_panels(if open == ui::Popup::Menu { Handover::Button } else { Handover::Page });
        }
    }

    fn toggle_menu(&mut self) {
        if self.ui.popup() == Some(ui::Popup::Menu) {
            self.close_panels(Handover::Page);
        } else {
            self.open_popup(ui::Popup::Menu);
        }
    }

    fn open_popup(&mut self, popup: ui::Popup) {
        let suggest = self.ui.suggest_open();
        if !self.ui.open_popup(popup) {
            return;
        }
        if self.popup_dead.replace(false) {
            let _ = self.popup.reload();
        }
        self.popup_shown.set(false);
        self.arrange();
        self.push_popup();
        if suggest {
            self.push_suggest();
        }
        self.show_menus();
    }

    fn push_popup(&self) {
        let (w, h) = size(&self.window);
        let place = self.ui.popup_place(w, h);
        let state = self.ui.popup_state(ui::SYSTEM);
        let sent = (state, place);
        let moved = match self.popup_sent.borrow().as_ref() {
            Some(last) if *last == sent => return,
            Some((_, last)) => *last != place,
            None => true,
        };
        if moved && place.is_some() {
            self.place_popup(place);
            if self.popup_shown.get() {
                self.container.keep_popup_clear(place);
            }
        }
        let open = self.ui.popup().map(ui::Popup::name);
        let level = match &sent.0 {
            Some(ui::PopupState::Menu { level, .. }) => *level,
            _ => None,
        };
        testlog::event!("popup", { "open": open, "level": level, "place": rect_json(place) });
        let script = match &sent {
            (Some(s), Some(r)) => {
                let seq = self.popup_seq.get() + 1;
                self.popup_seq.set(seq);
                let json = serde_json::to_string(s).expect("the popup's state serializes");
                format!("window.mako && window.mako.show({json}, {}, {}, {seq});", r.width, r.height)
            }
            _ => {
                self.popup_shown.set(false);
                "window.mako && window.mako.hide();".to_string()
            }
        };
        *self.popup_sent.borrow_mut() = Some(sent);
        let _ = self.popup.evaluate_script(&script);
        let _ = self.bar.evaluate_script(&format!("window.mako && window.mako.popupOpen({});", serde_json::json!(open)));
    }
}
```

## Messages from the pane

Each of the pane's actions is an operation on the navigator. One that
changes something is applied; one naming a row or page the navigator
doesn't know changes nothing. The pane's page saying it is ready is sent the
pane's state, and in a test-hooks build the first time given the test
hooks' navigation, as the bar is. Any action other than the pane saying it is
ready is the user acting, so it clears the pane's notice,
but for looking (M6 T36's choosing a tab, a filter's keystroke and Show
more, which change only what the pane shows, so a notice stays to be
read while the user types or looks). The right pane's notices stay
(the Human, 2026-12-04: no notice goes by itself). This adds no message from the bar: the pane's message
was validated by the UI (`ui.md`) like every other. An action that changes
nothing is still answered with the pane's state, unchanged: the pane keeps
the rows as a drop it sent showed them until that answer redraws them (T1). A
message's number (`seq`, the pane numbers its drops) is recorded as
handled before the answer is sent, so the answer says it is one
(`PaneState::handled`); the pane's page saying it is ready starts the
numbers again, as its new page counts from 1. A numbered message that
didn't parse (`ui::refused_pane_seq`) changes nothing and is answered all
the same, its number recorded as handled and the pane's state sent
unchanged (`pane_refused`), so the pane stops waiting for the answer to
its drop and draws the rows as they are.

A press on a row (`press`, the main button going down on it: the Human's
ruling S3, 2026-11-24) selects it as `select` does, and its views are
arranged, but the keyboard is left where it is (`apply_as`, with
`keyboard` false), which is the pane, the press having given it the
keyboard: while the button is down, Escape must still reach the pane, to
end the drag the press may become. Nor does the press build a view (`apply_as`, with
`build` false): the press may become a drag, and a drag never starts a
page or a shell (the Human's ruling S4, 2026-11-24). A page of the row
without a view (a row not shown since launch waits unloaded) is shown as
its placeholder card until the release's `select`, which finds the row
selected already (`ui::Chosen::Same`) with a page not running, and so is
applied, building it; a drag's drop builds what it shows the same way,
and so does a press or a drag that ends with neither (`end-press`,
below), so the row loads once the press is over, as a click would.
Where the keyboard ends up is where it
did when the click selected: the release's `select` gives it to the
selected page, as does the drop of a drag (each arranges, `apply`), and a
drag ended without a drop leaves it in the pane. A press or a select that
leaves the selection as it was (`ui::Chosen::Same`: a release's select,
naming what its press chose, or a press on the page focused already)
isn't applied again, so a click saves and redraws once: the press is
answered with the pane's state, and the select gives the focused page
the keyboard (`arrange`), and is answered too. A select whose row
shows a page with no view (one its press didn't build, or one that couldn't be built) is applied, so
the page is built, or tried again (`ui::NoticeKind::PageNotOpened`).

While a drag goes on, the pane says which drop it shows (`preview`,
S4), and the viewers show what that drop would make (`preview`, under
"Arranging the views"), with nothing of the navigator changed. It isn't
logged as the pane's other messages are (`pane-preview`, not
`pane-message`): it is no action, so it clears no notice and isn't
answered with the pane's state. Any other message from the pane ends the
drag (`ui::Ui::end_drag`), and so does the window losing the keyboard, a
fallback for a release the pane never saw (the pane's own pointer
events never reach main, so a release is heard of only from the pane).
A drag ended, by whatever path, builds what is then shown
(`apply_for`, the keyboard left in the pane), so a placeholder card is
only ever up during a drag, and the row pressed loads as a click would:
a drop builds what it made; `end-press`, a press or a drag that ended
with neither a select nor a drop (cancelled, released off its row, the
button lost; logged as `pane-end-press`), builds the rows as they are;
a refused drop (`pane_refused`) and a message that changes nothing build
them too (`answer`). A message that comes in the middle of a drag (Enter
on a section's header) ends the drag in main while the pane goes on
with it; the pane then says its drop again at its next move (its
`preview`, `assets/chrome/pane.html`).

A press counts as a drag from the press on (`ui::Ui::begin_press`), so
it too keeps the keyboard and builds nothing until it ends. Main also
ends one on its own (`end_drag_here`, logged as `drag-ended-here` with
its cause), building what is shown, and tells the pane in the next state
it sends (`PaneState::ended`), which then ends its drag as Escape does,
sending nothing: when the window loses the keyboard (`window`), and when
the user acts anywhere but the pane (`elsewhere`, `acts_elsewhere`): a
message from the bar but its page saying it is ready, a command (a key
or a menu item), a press in the bar, the find bar, a divider or a view,
or a drop on the bar; and a setting changed in the Settings window
(`handle_settings`, any of its messages but its page saying it is ready
and a key it passes on, ended there so the test hooks' `settings` step
ends it too). There the drag is ended first and what it left shown is
built only after the setting is taken, so a Trust setting that ends
every web page (`change_settings`) builds each page once, with the new
setting, never first with the old. A press in the pane can't go on while the user
acts elsewhere, so this bounds a press or a drag whose end the pane never
sent (a lost `end-press`) by the user's next action, with no timer.

A new section (the pane's "+ Section", M6) is named "New Section" and goes
at the top of the list, where it is in sight whatever is selected and
wherever the list is scrolled to (the pane scrolls to it), as Arc puts a
new folder first; the pane is then told to start its name's editing
(`window.mako.edit`, after the state that holds it), so the user types the
name at once, as Finder's New Folder and Arc's do. Its name is the user's
from then on: a rename the pane sends is applied as any change is. A
section's own actions (new, rename, delete, collapse or open) leave the
keyboard in the pane, as a press there gave it (`apply_for`, with
`keyboard` false): the new section's name field must keep it to be typed
in, a header renamed or collapsed keeps it for the next key (Enter, F2),
and given to the selected page it would end the field at once. A
section's drop (`move-section`) gives it to the page, as a row's does.
Each section message names its list (`open` or `favorites`). Main acts
on that list, whichever tab is shown, so a rename that arrives after the
tab changed still names the list it was typed on. The Favorites list's
are `ui::Ui::favorites_section` and `Favorites::new_section`, and a
change there is saved with the list (`favorites_changed`). An id the
named list doesn't hold changes nothing. A new Favorites section clears
the Favorites filter first, so the empty section is in the list the pane
is sent and its name can be typed. A drag from History or Favorites onto
the Open list (`add-lane`, D218) adds that item's pages as one unloaded
lane at the place named, with the titles the list holds, and shows the
Open tab. The new lane is not selected, so nothing is fetched for it.

```rust
const NEW_SECTION: &str = "New Section";

impl Browser {
    fn pane_refused(&mut self, seq: u64) {
        testlog::event!("pane-refused", { "seq": seq });
        self.ui.end_drag();
        self.ui.set_pane_handled(seq);
        self.apply_for(false);
    }

    fn handle_pane(&mut self, message: PaneMessage, seq: Option<u64>) {
        match message {
            PaneMessage::Preview { drop } => {
                self.preview(drop.map(|d| *d));
                return;
            }
            PaneMessage::EndPress {} => {
                testlog::event!("pane-end-press", {});
                self.ui.end_drag();
                self.apply_for(false);
                return;
            }
            _ => {}
        }
        let ended = self.ui.end_drag();
        testlog::event!("pane-message", { "message": format!("{message:?}") });
        if matches!(message, PaneMessage::Ready {}) {
            self.ui.set_pane_handled(0);
        }
        if let Some(n) = seq {
            self.ui.set_pane_handled(n);
        }
        let looks = matches!(message, PaneMessage::Filter { .. } | PaneMessage::ShowTab { .. } | PaneMessage::MoreHistory {});
        if !matches!(message, PaneMessage::Ready {}) && !looks {
            self.ui.set_pane_notice(String::new());
            }
        let in_pane = matches!(
            message,
            PaneMessage::RenameSection { .. }
                | PaneMessage::DeleteSection { .. }
                | PaneMessage::CollapseSection { .. }
        );
        let changed = match message {
            PaneMessage::Ready {} => {
                #[cfg(feature = "test-hooks")]
                ready_once(&mut self.pane_ready, &self.pane);
                self.answer(ended);
                return;
            }
            PaneMessage::Select { row, page } => match self.ui.rows.choose(&row, page.as_deref()) {
                ui::Chosen::Changed => true,
                ui::Chosen::Same if self.ui.rows.shown().iter().all(|id| self.running.contains_key(id)) => {
                    self.arrange();
                    self.push_pane();
                    return;
                }
                ui::Chosen::Same => true,
                ui::Chosen::Unknown => false,
            },
            PaneMessage::Press { row, page } => {
                if self.ui.rows.choose(&row, page.as_deref()) == ui::Chosen::Changed {
                    self.ui.begin_press();
                    self.apply_as(false, false);
                } else {
                    self.answer(ended);
                    self.ui.begin_press();
                }
                return;
            }
            drop @ (PaneMessage::Move { .. }
            | PaneMessage::MovePage { .. }
            | PaneMessage::MoveOut { .. }
            | PaneMessage::MoveTo { .. }
            | PaneMessage::MoveOutTo { .. }) => self.ui.rows.apply_drop(&drop),
            PaneMessage::AddLane { urls, section, at, .. } => match self.ui.added_pages(&urls, self.history.visits()) {
                Some(pages) => {
                    let msg = ui::PaneMessage::AddLane {
                        urls: pages.iter().map(|(u, _)| u.clone()).collect(),
                        titles: pages.iter().map(|(_, t)| t.clone()).collect(),
                        section,
                        at,
                    };
                    let made = self.ui.rows.apply_drop(&msg);
                    if made {
                        self.ui.rows.set_tab(ui::Tab::Open);
                        testlog::event!("lane-added", { "urls": pages.iter().map(|(u, _)| u.clone()).collect::<Vec<_>>(), "count": pages.len() });
                    }
                    made
                }
                None => false,
            },
            PaneMessage::Preview { .. } | PaneMessage::EndPress {} => unreachable!("handled before the match"),
            PaneMessage::Close { page } => self.close_asked(&page),
            PaneMessage::NewSection { list } => {
                let (id, which) = match list {
                    ui::SectionList::Favorites => {
                        self.ui.set_filter(ui::Tab::Favorites, "");
                        (self.ui.favorites.new_section(0, NEW_SECTION), "favorites")
                    }
                    ui::SectionList::Open => (self.ui.rows.new_section(0, NEW_SECTION), "open"),
                };
                if list == ui::SectionList::Favorites {
                    self.favorites_changed();
                } else {
                    self.apply_for(false);
                }
                let _ = self.pane.evaluate_script(&format!(
                    "window.mako && window.mako.edit({}, {});",
                    serde_json::json!(id),
                    serde_json::json!(which)
                ));
                return;
            }
            fav @ (PaneMessage::MoveSection { list: ui::SectionList::Favorites, .. }
            | PaneMessage::RenameSection { list: ui::SectionList::Favorites, .. }
            | PaneMessage::DeleteSection { list: ui::SectionList::Favorites, .. }
            | PaneMessage::CollapseSection { list: ui::SectionList::Favorites, .. }) => {
                if self.ui.favorites_section(&fav) {
                    return self.favorites_changed();
                }
                self.answer(ended);
                return;
            }
            PaneMessage::MoveSection { section, at, .. } => self.ui.rows.move_section(&section, at),
            PaneMessage::RenameSection { section, name, .. } => self.ui.rows.rename_section(&section, &name),
            PaneMessage::DeleteSection { section, .. } => self.ui.rows.delete_section(&section),
            PaneMessage::CollapseSection { section, collapsed, .. } => self.ui.rows.set_collapsed(&section, collapsed),
            tabs @ (PaneMessage::ShowTab { .. }
            | PaneMessage::Filter { .. }
            | PaneMessage::MoreHistory {}
            | PaneMessage::OpenHistory { .. }
            | PaneMessage::RemoveHistory { .. }
            | PaneMessage::OpenFavorite { .. }
            | PaneMessage::RemoveFavorite { .. }
            | PaneMessage::MoveFavorite { .. }) => {
                self.handle_tabs(tabs, ended);
                return;
            }
            PaneMessage::ClearHistory {} => {
                self.clear_history();
                self.answer(ended);
                return;
            }
            PaneMessage::FavoriteDrop { id } => {
                let added = match self.ui.favorite_drop(&id) {
                    Some(ui::DroppedFavorite::Page(url)) => {
                        testlog::event!("favorite", { "url": url, "starred": true });
                        true
                    }
                    Some(ui::DroppedFavorite::Lane(urls)) => {
                        testlog::event!("favorite-lane", { "urls": urls, "starred": true });
                        true
                    }
                    None => false,
                };
                if added {
                    self.note_favorites(ended, false);
                }
                self.answer(ended);
                return;
            }
            PaneMessage::Command { command, row } => {
                if command == ui::Command::ToggleLaneFavorite {
                    if let Some((urls, starred)) = self.ui.toggle_lane_favorite_row(&row) {
                        testlog::event!("favorite-lane", { "urls": urls, "starred": starred });
                        self.note_favorites(ended, false);
                    }
                }
                self.answer(ended);
                return;
            }
        };
        if changed {
            self.apply_for(!in_pane);
        } else {
            self.answer(ended);
        }
    }

    fn end_drag_here(&mut self, cause: &str) {
        if self.ui.end_drag_here() {
            testlog::event!("drag-ended-here", { "cause": cause });
            self.apply_for(false);
        }
    }

    fn answer(&mut self, drag_ended: bool) {
        if drag_ended {
            self.apply_for(false);
        } else {
            self.push_pane();
        }
    }
}
```

### The tabs' messages

The pane's tabs (M6 T36; `ui.md`, "The pane's History and Favorites
tabs") are the pane's own actions, so they leave the keyboard in the
pane, as a section's do, and each is answered with the pane's state,
which holds the tab shown and its list. Choosing a tab (`show-tab`)
saves it, as the pane's being open is saved (the Human's ruling: nothing
changes over a restart). A filter and Show more change only what the
pane is sent. Removing a history item takes it off the history
(`ui::History::remove`, logged as `history-removed` with the address,
the day and what the file then did; a failure on standard error and in
the pane's notice). Removing or moving a favorite changes the list, and
follows as any change of it does (`favorites_changed`, under "The
favorites"). Opening an item (`open_lane`, below) opens it as a new lane
of the Open tab. Each acts only on an item its list holds, and a
favorite moves only while its tab isn't filtered (`ui::Ui::tab_asked`):
an address the history doesn't hold, or a favorite the list doesn't,
does nothing but the answer. `clear-history` (the History tab's Clear,
once the foot has asked) is the same clearing as Clear Browsing Data…
for the history (`clear_history`): the file goes, the pane is sent the
state, and the History list is empty. The arm answers with `ended`, as
the others do. A file that can't be removed is said in the pane's
notice, as a visit that can't be removed is (`RemoveHistory`).

```rust
impl Browser {
    fn handle_tabs(&mut self, message: PaneMessage, ended: bool) {
        match message {
            PaneMessage::ShowTab { tab } => {
                if self.ui.rows.set_tab(tab) {
                    self.save();
                }
            }
            PaneMessage::Filter { tab, text } => {
                self.ui.set_filter(tab, &text);
            }
            PaneMessage::MoreHistory {} => self.ui.more_history(),
            PaneMessage::RemoveHistory { url, day } => {
                let saved = self.history.remove(&url, day, &local_offset);
                let done = match &saved {
                    ui::Saved::Unchanged => "unchanged",
                    ui::Saved::Written => "written",
                    ui::Saved::Failed { .. } => "failed",
                };
                testlog::event!("history-removed", { "url": url, "day": day, "file": done });
                if let ui::Saved::Failed { error, notice } = saved {
                    eprintln!("a visit couldn't be removed from the history: {error}");
                    self.ui.set_pane_notice(notice.unwrap_or_default());
                }
            }
            asked => match self.ui.tab_asked(&asked, self.history.visits()) {
                ui::TabAsked::Open(urls) => return self.open_lane(&urls),
                ui::TabAsked::Changed => {
                    match asked {
                        PaneMessage::MoveFavorite { urls, section, at } => {
                            testlog::event!("favorite-moved", { "urls": urls, "section": section.clone().unwrap_or_default(), "at": at })
                        }
                        _ => testlog::event!("favorite-removed", { "urls": asked_urls(&asked) }),
                    }
                    return self.favorites_changed();
                }
                ui::TabAsked::Nothing => {}
            },
        }
        self.answer(ended);
    }
}
```

`asked_urls` is the addresses a favorite's message names, for its log.

```rust
fn asked_urls(message: &PaneMessage) -> Vec<String> {
    match message {
        PaneMessage::OpenFavorite { urls } | PaneMessage::RemoveFavorite { urls } | PaneMessage::MoveFavorite { urls, .. } => urls.clone(),
        _ => Vec::new(),
    }
}
```

`open_lane_here` is a lane favorite opened from a launcher row: opening
a lane opens it in the launcher's place (`ui::Navigator::place_lane`).
Each address is checked as an address only (`address_only`, D215): a
favorite is never a search. One
the checks leave out is said as a drop says one (`dropped`): the first
left out, as a notice when the others opened, or, with
nothing left, as an address refused in that launcher, and the row is
unchanged. The launcher keeps its id, which a page made from a link may
have held before Home made it the launcher: the lane is the user's
choice, so the id leaves `judged` ("A Markdown page"). The launcher's
view is dropped and `apply` builds the pages, then saves. The Favorites tab still opens a new lane (`open_lane`).

```rust
impl Browser {
    fn open_lane_here(&mut self, id: &str, items: &[String]) {
        let mut urls = Vec::new();
        let mut refused = None;
        for item in items {
            match self.user_address(item, false) {
                Ok(url) => urls.push(url),
                Err(why) => {
                    refused.get_or_insert((item.clone(), why));
                }
            }
        }
        testlog::event!("open-lane", { "items": items, "urls": urls });
        if self.ui.rows.place_lane(id, &urls) {
            self.judged.remove(id);
            self.stop(id);
            self.apply();
            if let Some((_, why)) = refused {
                self.notify(ui::NoticeKind::Refused(why));
            }
        } else if let Some((_, why @ (ui::Refused::NotAnAddress | ui::Refused::Folder))) = refused {
            self.notify(ui::NoticeKind::Refused(why));
        } else if let Some((item, why)) = refused {
            self.show_refusal(id.to_string(), ui::refusal(&item, why));
        }
    }
}
```

`open_lane` opens a history item or a favorite, one page or a lane of
two or three, as a new lane: New's lane (`ui::Navigator::new_launcher`,
placed as New places one, and selected), filled with the item's
addresses (`ui::Navigator::fill`), each checked first as an address
only (`address_only`, D215: a history item or a favorite is never a
search; an address edited by hand into a file, or
one the policy now refuses, is left out). The pane shows the Open tab,
where the new lane is, and the tab is saved with the lane. The lane's
pages open as any shown page's do (`apply`), and the first takes the
keyboard. What was left out is said as a drop on the launcher says it
(`dropped`, under "What is dropped on the launcher"): as a notice when
the others opened, or, with nothing left, as an address refused in the
new lane's launcher, the error page in its place.

```rust
impl Browser {
    fn open_lane(&mut self, items: &[String]) {
        let mut urls = Vec::new();
        let mut refused = None;
        for item in items {
            match self.user_address(item, false) {
                Ok(url) => urls.push(url),
                Err(why) => {
                    refused.get_or_insert((item.clone(), why));
                }
            }
        }
        testlog::event!("open-lane", { "items": items, "urls": urls });
        self.ui.rows.set_tab(ui::Tab::Open);
        let id = self.ui.rows.new_launcher();
        let filled = self.ui.rows.fill(&id, &urls);
        self.apply();
        match refused {
            None => {}
            Some((_, why)) if filled => self.notify(ui::NoticeKind::Refused(why)),
            Some((_, why @ (ui::Refused::NotAnAddress | ui::Refused::Folder))) => self.notify(ui::NoticeKind::Refused(why)),
            Some((item, why)) => self.show_refusal(id, ui::refusal(&item, why)),
        }
    }
}
```

`local_offset` is the local time's offset from UTC at a time, in
seconds, as the system's time zone has it then (`localtime_r`'s
`tm_gmtoff`, a `c_long`, 64 bits on both systems, which counts summer
time where it applies), for the
History tab's days and times. It reads no clock: it converts the time
it is given. A time the system can't convert is taken as UTC.

```rust
fn local_offset(at: u64) -> i64 {
    let t = at as libc::time_t;
    let mut tm: libc::tm = unsafe { std::mem::zeroed() };
    // SAFETY: `t` and `tm` are valid for the call, which writes only `tm`.
    let ok = unsafe { !libc::localtime_r(&t, &mut tm).is_null() };
    if ok { tm.tm_gmtoff } else { 0 }
}
```

`acts_elsewhere` is the user acting anywhere but the pane, which ends a
press or a drag there (`end_drag_here`, above).

```rust
fn acts_elsewhere(event: &Event<'_, AppEvent>) -> bool {
    match event {
        Event::UserEvent(AppEvent::Chrome(m)) => !matches!(m, ui::ChromeMessage::Ready {} | ui::ChromeMessage::FieldFocus { .. }),
        Event::UserEvent(
            AppEvent::Command(_)
            | AppEvent::BarPressed
            | AppEvent::FindPressed
            | AppEvent::DividerPressed
            | AppEvent::BarDropped { .. }
            | AppEvent::FileChosen { .. }
            | AppEvent::View { event: ViewEvent::Clicked, .. }
            | AppEvent::Suggest(ui::SuggestMessage::Pick { .. }),
        ) => true,
        _ => false,
    }
}
```

## Events from a page's view

`handle_view` acts on an event whose view `is_current` has already confirmed is
the page's running one. The larger cases have steps of their own, below. A
change of address, history or loading updates the bar, and records the
page's address. A title
change is recorded the same way as an address, and given to the history,
which a visit waiting for its title takes (`ui::History`, under "Trust"),
and the UI notes the address it was reported at, for the star
(`ui::Ui::title_seen`, M6 T16); a blank one is applied only once the page
is found to have no title (`title_changed`, below).
A dialog asked by a page shown closes the popup, the page needing the
user's attention (the right pane stays); one asked by a page in a row not
shown waits there, as its dialog does, and closes nothing.
A refusal is a notice (`notify`, "The notices") only if the page it came
from is focused: the page went nowhere, so its address stays in the
field, and the notice says why. A load that failed before it committed, of a kind the
engine shows a page for, shows our error page in the page's place, saying
what happened (`load_failed`, D174; "Refused addresses"). An error page's message never comes from a page's own
view (`error_view_event` takes those), so here it changes nothing, and
nor does a sign-in sent, which `handle_event` takes first. A change of full screen goes
to `full_screen_changed`. A page that closed its window goes to
`page_closed`. A link the user opened behind goes to `open_behind` (under
"The browser's commands"). A terminal's link the user opened goes to
`open_terminal_link` (under "Terminal messages"). A Markdown file a page linked to opens in its
place (`open_markdown_here`), and a web page a Markdown page linked to as
a new lane (`open_web_lane`; both under "A Markdown page").

```rust
impl Browser {
    fn handle_view(&mut self, key: &wrapper::ViewKey, event: ViewEvent) {
        let id = key.page.as_str();
        match event {
            ViewEvent::Terminal(TerminalMessage::PasteSelection {}) => self.paste_selection(key),
            ViewEvent::Terminal(TerminalMessage::OpenLink { url }) => self.open_terminal_link(id, &url),
            ViewEvent::Terminal(TerminalMessage::HoverLink { url, n }) => self.hover_link(id, &url, n),
            ViewEvent::Terminal(TerminalMessage::OpenAsked { seq }) => self.asked_link_answered(id, seq, true),
            ViewEvent::Terminal(TerminalMessage::AskDismissed { seq }) => self.asked_link_answered(id, seq, false),
            ViewEvent::Terminal(message) => self.handle_terminal(id, message),
            ViewEvent::TerminalDrop(text) => self.paste_into_terminal(id, "terminal-drop", text),
            ViewEvent::TerminalRefused(to) => self.refuse_in_terminal(id, "terminal-drop-refused", to),
            ViewEvent::TerminalSelection { read, asked } => self.selection_read(id, read, asked),
            ViewEvent::Launcher(message) => self.handle_launcher(id, message),
            ViewEvent::Grid(message) => self.handle_grid(id, message),
            ViewEvent::TableReply(reply) => self.table_reply(id, reply),
            ViewEvent::ErrorPage(_) | ViewEvent::SignInSent { .. } | ViewEvent::Saved { .. } => {}
            ViewEvent::Dropped { items, from_view } => self.dropped(id, &items, from_view),
            ViewEvent::DragOver(on) => self.launcher_drag(id, on),
            ViewEvent::PtyOutput(bytes) => self.handle_output(id, bytes),
            ViewEvent::PtyExited(how) => self.shell_ended(id, how),
            ViewEvent::Clicked => self.clicked(id),
            ViewEvent::Dialog => {
                if self.ui.rows.shown().iter().any(|s| s == id) {
                    self.close_panels(Handover::Page);
                }
            }
            ViewEvent::PageLoad { started, user, url } => self.page_load(id, started, user, &url),
            ViewEvent::UrlChanged => {
                self.push_bar();
                self.record_url(id);
            }
            ViewEvent::FullScreen(change) => self.full_screen_changed(id, change),
            ViewEvent::Closed => self.page_closed(id),
            ViewEvent::Title(title) => self.title_changed(id, &title),
            ViewEvent::TitleRead(title) => self.title_read(id, &title),
            ViewEvent::LoadEnded => self.load_ended(id),
            ViewEvent::Refused(why) => {
                if self.focused().as_deref() == Some(id) {
                    self.notify(ui::NoticeKind::Refused(why));
                }
            }
            ViewEvent::LoadFailed { url, kind, message } => self.load_failed(id, url, kind, &message),
            ViewEvent::Background(rgb) => self.background_read(id.to_string(), rgb),
            ViewEvent::OpenBehind(url) => self.open_behind(id, &url, &wrapper::take_link_title(key, &url)),
            ViewEvent::LinkLabel { url, title } => self.name_unvisited(id, &url, &title),
            ViewEvent::WebFileLink(link) => {
                let title = wrapper::take_link_title(key, &link.url);
                self.web_file_link(id, link, title);
            }
            ViewEvent::OpenMarkdown { file, asked } => self.open_markdown_here(id, &file, asked),
            ViewEvent::OpenAsTable => self.open_as_table(id),
            #[cfg(target_os = "linux")]
            ViewEvent::OpenAsText => self.open_as_text(id),
            ViewEvent::OpenWeb(url) => self.open_web_lane(&url),
            ViewEvent::MarkdownBehind { link, file } => {
                self.open_markdown_behind(id, &file, &wrapper::take_link_title(key, &link));
            }
            ViewEvent::Editor(message) => self.handle_editor(id, message),
            ViewEvent::MarkdownRead { url, judged, read } => self.markdown_read((url, judged), read),
            ViewEvent::Rendered(how) => self.rendered(id, how),
            ViewEvent::Unsaved(answer) => self.unsaved_answered(id, answer),
            ViewEvent::FileBehind { link, file } => self.open_file_behind(id, &file, &wrapper::take_link_title(key, &link)),
            ViewEvent::FileChecked { url, refused } => self.file_checked(id, &url, refused),
            ViewEvent::Found(found) => self.found(id, found),
            ViewEvent::Selection(text) => self.use_selection(id, &text),
            ViewEvent::Source { name, bytes } => self.source_read(id, &name, bytes),
        }
    }
}
```

A click on one of the selected row's views focuses that page, by its place
in the row (D38), and the views are arranged again for it; the bar shows
it, and the pane, when the focus moved, marks it (D176); nothing is
saved, since the file doesn't hold the focus (`ui.md`, "The file"). A press on any
of them closes the popup too, in the same arrangement,
so the page clicked is handed the keyboard once. A click on a view that isn't shown
changes nothing more. When a shell ends, its terminal closes as its
close button would close it, removing the page (D41, D53); if it ended in
an error, the bar says so. A web page that closes its window goes the same
way (D113): alone in its row it takes the row with it, and from a row of
several it leaves the others in the row, in their order. Both close the page as the
pane's close button does, and then `apply`: a shell's end with the
navigator's `close` (`close_page`), and a page closing its window with
`close_itself`, which, if its row was the selected one, selects its
opener's row rather than the neighbour when the page was opened by
another still open (Q27, `ui::Navigator::close_itself`).

```rust
impl Browser {
    fn clicked(&mut self, id: &str) {
        testlog::event!("view-clicked", { "page": id });
        self.ui.find.set_keyboard(false);
        let closed = self.ui.close_panels();
        let Some(at) = self.ui.rows.shown().iter().position(|s| s == id) else {
            if closed {
                self.arrange();
                self.panels_closed();
            }
            return;
        };
        let was = self.focused();
        self.ui.rows.click(at);
        self.arrange();
        self.push_bar();
        if closed {
            self.panels_closed();
        }
        if self.focused() != was {
            self.push_pane();
        }
    }

    fn shell_ended(&mut self, id: &str, how: Ended) {
        testlog::event!("shell-exited", { "entry": id, "how": format!("{how:?}") });
        self.close_page(id);
        if let Some(notice) = how.notice() {
            self.notify(ui::NoticeKind::ShellEnded(notice));
        }
    }

    fn page_closed(&mut self, id: &str) {
        testlog::event!("page-closed", { "entry": id });
        if self.ui.rows.close_itself(id) {
            self.apply();
        }
    }

    fn close_page(&mut self, id: &str) {
        if self.ui.rows.close(id) {
            self.apply();
        }
    }
}
```

A page's load committing or finishing (`page_load`) is logged, and then
takes the step for a commit or for a finish;
either way the bar is updated. When a load commits (`committed`), its
address is the page's new address, a page typed on a launcher is a
page from then on (`from_launcher`), and a failed load's error page over
it goes (`commit_clears`; both under "Refused addresses"). If the commit is of a navigation the
user started (an address typed, back, forward or reload, or a saved page
selected), the navigator is saved then; otherwise the change waits for the
next save. The save is made even when the commit leaves the page's address
as it was, because the address may already have been recorded, unsaved,
before the commit: a load to the same origin as the page showing can
change the engine's address first, and `record_url` takes that for the
page's own change (see `shown_url`). A save with nothing changed writes
nothing. An address the page changed while it loaded is shown only once
the load finishes (see `shown_url`), so `finished` records it then. The
cookie probe, a test hook, runs when a load finishes. Each commit is a
page load, and a trigger of the block lists' check (D150, `check_lists`).
Each commit is told to the history, with whether it records
(`Maker::looser` of the history, under "Trust") and the time.

```rust
impl Browser {
    fn page_load(&mut self, id: &str, started: bool, user: bool, url: &str) {
        testlog::event!("page-load", { "entry": id, "started": started, "user": user, "url": url });
        self.read_background(id);
        if started {
            self.committed(id, user, url);
            self.check_lists("page-load");
        } else {
            self.finished(id);
        }
        self.push_bar();
    }

    fn committed(&mut self, id: &str, user: bool, url: &str) {
        self.loads.insert(id.to_string());
        if self.link_asked.forget(id) {
            testlog::event!("page-file-link-forgotten", { "entry": id });
        }
        let other_site = self.ui.rows.page(id).is_some_and(|p| !ui::same_site(&p.url, url));
        let appended = self.history.commit(id, url, self.maker.looser(ui::Member::History), visit_time());
        self.appended(id, appended);
        self.from_launcher.remove(id);
        let cleared = self.commit_clears(id);
        if cleared {
            self.arrange();
        }
        let mut changed = self.ui.rows.set_url(id, url) || cleared;
        if other_site {
            changed |= self.ui.rows.set_title(id, "");
            self.ui.title_seen(id);
        }
        if user {
            self.save();
        }
        if changed {
            self.push_pane();
        }
    }

    fn finished(&mut self, id: &str) {
        self.record_url(id);
        if self.ui.rows.page(id).is_some_and(|p| p.title.is_empty() && !ui::untitled_title(&p.url).is_empty()) {
            self.blank_titles.insert(id.to_string());
        }
        self.load_ended(id);
        probe_cookies(self, id);
    }
}
```

`title_changed` keeps the title a page's view reports. A blank one
never takes the old title away by itself, which would blank the pill
for a moment at every navigation. WebKit resets a page's title to blank
at every commit, and the new page's own title, if it has one, comes
after (M6 T11: the `history` scenario's "hist a", then "", then "hist
u1"). Neither report is tied to the load's own events in the loop: the
blank was seen to reach the loop before the commit, when the engine
already said nothing was loading, and the new title after the finish,
with the engine's own title property still blank when the finish was
handled (/download-page's "download", about 10 ms after;
`untitled-after-titled`). So the browser asks the page itself.

The old title is held only within a site: a commit to another site (its
scheme, host and port not the page's address's, `ui::same_site`) clears
the title at once (`committed`), so the pill shows the new page's detail
line, its host, until its own title comes, as Chrome's tab shows the new
address; an old site's title never stands over another site's page
while it loads.

A blank title marks the page (`blank_titles`) and asks for its
document's own title (`ask_title`, `wrapper::read_title`, in a script
world of ours), and a load's end while the page is marked asks again
(`load_ended`): its finish, or its failure after the commit
(`ViewEvent::LoadEnded`; on macOS such a load reports no finish).
A title that comes meanwhile replaces the old one and ends the mark.
When the answer comes (`title_read`), the title is cleared only if the
page is still marked, the document's title is blank and nothing loads
(its commit handled and its end not yet, `loads`, or the engine
loading; a load's end asks again): a page with no title once its
load is over, or one that blanked its own (`document.title = ''`). A
document that has a title leaves the old one until the engine reports
it. The pill then shows the page's detail line, as a tab shows the
address of a page with no title; a local file's page is titled instead
by the file's name (`ui::untitled_title`), as browsers title a text or
JSON file's tab (B3). A page whose view's title was already blank (one
typed into a new view) need get no title report at all, so a local
file's page that finishes loading with no title in its row is marked
too (`finished`), and its document asked. The star's note of where the title was
reported (`ui::Ui::title_seen`) is made when a title is applied, so a
blank that is waiting never lends the old page's title to the new
address. A load that fails before it commits brings no title, so a page
under a failed load's error page keeps its own. Nothing waits on a
clock (WHAT.md): each step is an event.

```rust
impl Browser {
    fn title_changed(&mut self, id: &str, title: &str) {
        let appended = self.history.title(id, title);
        self.appended(id, appended);
        if ui::bounded_title(title).is_empty() {
            self.blank_titles.insert(id.to_string());
            self.ask_title(id);
            return;
        }
        self.blank_titles.remove(id);
        if self.ui.rows.set_title(id, title) {
            self.push_pane();
        }
        self.ui.title_seen(id);
    }

    fn load_ended(&mut self, id: &str) {
        self.loads.remove(id);
        if self.blank_titles.contains(id) {
            self.ask_title(id);
        }
    }

    fn ask_title(&self, id: &str) {
        if let Some(Running::Page(p)) = self.running.get(id) {
            let to = wrapper::ViewSender::new(id, p.gen, self.proxy.clone());
            wrapper::read_title(&p.view, move |title| to.send(ViewEvent::TitleRead(title)));
        }
    }

    fn title_read(&mut self, id: &str, title: &str) {
        let Some(Running::Page(p)) = self.running.get(id) else { return };
        let untitled = ui::bounded_title(title).is_empty()
            && !self.loads.contains(id)
            && !wrapper::is_loading(&p.view);
        if untitled && self.blank_titles.remove(id) {
            let fallback = self.ui.rows.page(id).map(|p| ui::untitled_title(&p.url)).unwrap_or_default();
            if self.ui.rows.set_title(id, &fallback) {
                self.push_pane();
            }
            self.ui.title_seen(id);
        }
    }
}
```

`record_url` records a web page's shown address (`shown_url`) in its page,
and shows the pane the change, if it changed it; a terminal has no address
of its own.

```rust
impl Browser {
    fn record_url(&mut self, id: &str) {
        let Some(Running::Page(p)) = self.running.get(id) else { return };
        let url = p.shown_url();
        if !url.is_empty() && self.ui.rows.set_url(id, &url) {
            self.push_pane();
        }
    }
}
```

### The launcher's messages

The launcher (D118), the start page (D290), says when its page is ready,
which is logged for the tests (`launcher-ready`); in a test-hooks build
it is recorded in its running view and, the first time, the view is
given the test hooks' navigation, as the bar and the pane are. A press
on its search box (`search`, which names nothing) gives the bar's
address field the keyboard, its text selected (`open_address`), so what
the user types goes to the field and never through the launcher's
channel: the search box *is* the address field, with its engine and its
suggestions kept on the machine until Return (D216). The field says
when it gains or loses the keyboard (`ChromeMessage::FieldFocus`), and
every launcher running is told (`window.mako.field`, `tell_field`,
logged as `launcher-field`), so the box shows a caret and a focused
outline while what is typed goes to the field: only the box of the
launcher that is the active viewer (the empty view's when nothing is
selected; `field_launcher`), so a launcher beside the active page in a
lane shows none. Which launcher shows it (`field_shown`) is worked out
again whenever the field's focus changes and whenever the bar is told
its state (`push_bar_as`), which every change of the active viewer does;
a launcher is told only when its own look changes, and a launcher
starting is told its look as it is ready. The bar's page starting again
(its `ready`) has no focused field, so the box's look goes with it. When the page is ready it is sent the favorites
(`push_launcher`) and whether the field has the keyboard, and its favorites' two controls (M6 T16) act only on
a favorite in the list (`ui::Ui::favorite_asked`): opening a page opens
it in the launcher's place as one address dropped there is (`dropped`,
below: checked as typed, the launcher's view dropped and the page built
in its place); opening a lane opens it in the launcher's place
(`open_lane_here`: the same row, checked as typed, the launcher's view
dropped and `apply` building the pages); from the empty view's launcher
it opens as a new lane (`open_lane`, under "The tabs' messages"); and
removing either takes it off the list (`favorites_changed`, under "The
favorites").

```rust
impl Browser {
    fn handle_launcher(&mut self, id: &str, message: LauncherMessage) {
        let Some(Running::Launcher(l)) = self.running.get_mut(id) else { return };
        match message {
            LauncherMessage::Ready {} => {
                #[cfg(feature = "test-hooks")]
                ready_once(&mut l.ready, &l.view);
                #[cfg(not(feature = "test-hooks"))]
                let _ = l;
                testlog::event!("launcher-ready", { "entry": id });
                self.read_background(id);
                self.push_launcher(id);
                self.tell_field(id, self.field_launcher().as_deref() == Some(id));
            }
            LauncherMessage::Search {} => {
                testlog::event!("launcher-message", { "entry": id, "message": "Search" });
                self.open_address();
            }
            LauncherMessage::OpenFavorite { ref url } | LauncherMessage::RemoveFavorite { ref url } => {
                let name = if matches!(message, LauncherMessage::OpenFavorite { .. }) { "OpenFavorite" } else { "RemoveFavorite" };
                testlog::event!("launcher-message", { "entry": id, "message": name, "url": url });
                match self.ui.favorite_asked(&message) {
                    Some(ui::Asked::Open(urls)) => self.dropped(id, &urls, false),
                    Some(ui::Asked::Removed) => self.favorites_changed(),
                    None => {}
                }
            }
            LauncherMessage::OpenLane { ref urls } | LauncherMessage::RemoveLane { ref urls } => {
                let name = if matches!(message, LauncherMessage::OpenLane { .. }) { "OpenLane" } else { "RemoveLane" };
                testlog::event!("launcher-message", { "entry": id, "message": name, "urls": urls });
                match self.ui.favorite_asked(&message) {
                    Some(ui::Asked::Open(urls)) if id == EMPTY => self.open_lane(&urls),
                    Some(ui::Asked::Open(urls)) => self.open_lane_here(id, &urls),
                    Some(ui::Asked::Removed) => self.favorites_changed(),
                    None => {}
                }
            }
        }
    }

    fn field_focus(&mut self, focused: bool) {
        self.field_focused = focused;
        self.update_field();
    }

    // The launcher whose box shows the field focused: the active viewer's,
    // the empty view's when nothing is selected, and only while the
    // field has the keyboard.
    fn field_launcher(&self) -> Option<String> {
        let active = self.focused().unwrap_or_default();
        (self.field_focused && matches!(self.running.get(&active), Some(Running::Launcher(_)))).then_some(active)
    }

    fn update_field(&mut self) {
        let want = self.field_launcher();
        if want == self.field_shown {
            return;
        }
        if let Some(was) = self.field_shown.take() {
            self.tell_field(&was, false);
        }
        if let Some(now) = &want {
            self.tell_field(now, true);
        }
        self.field_shown = want;
    }

    fn tell_field(&self, id: &str, on: bool) {
        let Some(Running::Launcher(l)) = self.running.get(id) else { return };
        testlog::event!("launcher-field", { "entry": id, "focused": on });
        let _ = l.view.evaluate_script(&format!("window.mako && window.mako.field && window.mako.field({on});"));
    }
}
```

### A new document

File › New Document (D290) opens the editor on a new, empty document,
in Edit. Over a launcher (`from`, the active viewer when it is one, or
the empty view's) it is made in the launcher's place: the launcher's
page becomes it, keeping its id and its row, and on the empty view's
launcher a new launcher row is made for it first; an error page shown in
the launcher's place (an address refused there) goes with it, as when a
typed address takes the place (`clear_refusal`). Over any other page it
is made in a new lane, first and selected, as New's lane is (a new
launcher row, made the document at once), and the page stays. Its page is a
web page whose address is the next new document's
(`markdown::new_document`, the first number neither made this run nor
held by a page of the rows, as a navigator file written by hand could
hold one: so no two are alike, and no such page becomes a document),
titled "Untitled", and its mode is Edit (`modes`).

**Only New Document makes one.** A page opens as a new document only if
its address is one this action made this run (`new_documents`, asked by
`open`). Nothing else can put one in a page: the request policy refuses
a `mako-new:` address to every navigation, typed, dropped or a page's
own (`viewer::check`, `Reason::NewDocument`; typed, `mako-new:1`, which
has no scheme as the field reads it (a digit after the colon is a
port's), is a search, and dropped it becomes the address
`http://mako-new:1/`: never the document); a page may not hand one to
the launcher or the bar, or open one behind (`ui::page_may_hand`); and a
page's new window for one is refused before a row is made
(`wrapper/mod.md`, `open_new_window`). A page that holds one anyway (a
navigator file written by hand) opens as a web page, whose load the
policy refuses, never as the document. A closed new document isn't kept
to be reopened (`ui::Navigator::keep_closed`): its text went with it.

From its making it is a Markdown page as any other ("A Markdown
page", "The Markdown editor"): its text is read as a file's is, on its
reader, and a new document's read is the empty text
(`markdown::Reach::new_document`), so it has a text of its own, by its
address, that its pages share (E4), a split's two halves included;
Preview, Split, ⇧⌘P / Ctrl+Shift+P and Save As… act on it as on a
file's page, and Save As… offers the name `Untitled.md` ("Save As").
Its address is never saved, recorded or
starred, and the bar shows none (`markdown.md`, "A new document"): it
lasts the run, and closing its page drops its text (`prune_docs`).

```rust
impl Browser {
    fn new_document(&mut self, from: Option<&str>) {
        let held = |url: &String| self.new_documents.contains(url) || self.ui.rows.rows().iter().flat_map(|r| &r.pages).any(|p| p.url == *url);
        let url = (self.new_documents.len() as u64 + 1..).map(viewer::markdown::new_document).find(|u| !held(u)).expect("a number not taken");
        let page = match from {
            Some(id) if id != EMPTY => id.to_string(),
            _ => self.ui.rows.new_launcher(),
        };
        if !self.ui.rows.dropped(&page, std::slice::from_ref(&url)) {
            return;
        }
        self.new_documents.insert(url.clone());
        testlog::event!("new-document", { "entry": page, "url": url });
        self.judged.remove(&page);
        self.ui.rows.set_title(&page, "Untitled");
        self.modes.insert(page, (url, ui::Mode::Edit));
        if let Some(id) = from {
            self.clear_refusal(id);
            self.stop(id);
        }
        self.apply();
    }
}
```

### What is dropped on the launcher

What a drag from outside dropped on the launcher (D118, D143) reached the
browser through the platform's native drop, never the launcher's page
(`wrapper::guard_drags`). It always comes from a launcher's current
view: only a launcher's view is given the drop's sender
(`wrapper::build_launcher`), and `is_current` has dropped one from a view
since replaced; the navigator refuses any other page as well. Each item is checked as an address only
(`address_only`, D215: a drop is never a search): text that isn't an address, an address the policy
refuses, and one longer than a URL may be, are left out. So is a `file:`,
`data:` or `blob:` address dragged from one of our web pages (`from_view`,
D147), checked before the policy so that is the reason given: a page
mustn't steer the user into opening their own files, or content it made,
with a typed address's standing; it is logged as the policy's refusals
are. A file or folder from outside comes as its `file:` URL,
which opens as WebKit shows it, except a folder where the engine shows
none (macOS; `user_address`, M5 Q26), which is left out too, and said
in a notice like text that isn't an address, since
there is no page to put in the launcher's place. The navigator
puts the first address in the launcher's row and each other in a new row
of its own after it (`ui::Navigator::dropped`), the empty view's launcher
first getting a new launcher row to hold them, whose page is noted as
typed on a launcher (`from_launcher`) as a launcher row's is; the
launcher's view is
dropped and `apply` builds the page's in its place, as for the Terminal
button, and saves. The new rows' pages open when they are shown, as any
row's do. If anything was left out, the first one left out says why
(D141): when nothing was left, the error page shows in the launcher's
place, for that item, as for an address typed there, and the launcher is
under it, unless the item isn't an address at all, which is a notice,
so that a page's text that isn't an address never
reaches the field or our page (round 2; a page's link that is an address
is shown as the refused address, as on the bar); when the others opened, the launcher is gone, and
a notice says why the one was left out.

```rust
impl Browser {
    fn dropped(&mut self, id: &str, items: &[String], from_view: bool) {
        let mut urls = Vec::new();
        let mut refused = None;
        for item in items {
            if let Some(why) = self.refused_from_page(item, from_view) {
                refused.get_or_insert((item, why));
                continue;
            }
            match self.user_address(item, false) {
                Ok(url) => urls.push(url),
                Err(why) => {
                    refused.get_or_insert((item, why));
                }
            }
        }
        let into = if id == EMPTY && !urls.is_empty() { self.ui.rows.new_launcher() } else { id.to_string() };
        if self.ui.rows.dropped(&into, &urls) {
            self.judged.remove(&into);
            if into != id {
                self.from_launcher.insert(into);
            }
            self.stop(id);
            self.apply();
            if let Some((_, why)) = refused {
                self.notify(ui::NoticeKind::Refused(why));
            }
        } else if let Some((_, why @ (ui::Refused::NotAnAddress | ui::Refused::Folder))) = refused {
            self.notify(ui::NoticeKind::Refused(why));
        } else if let Some((item, why)) = refused {
            self.show_refusal(id.to_string(), ui::refusal(item, why));
        }
    }
}
```

`refused_from_page` is D147's check, for a drop on the launcher or the
bar: an item dragged from one of our web pages (`from_view`) that is a
`file:`, `data:` or `blob:` address, or a new document's or a page's
source's as the page gave it (`mako-new:1`, which would otherwise become
`http://mako-new:1/`; `markdown::made_this_run`),
is refused, logged as the policy's
refusals are, and why it was refused returned (`ui::Refused::FromPage`).

```rust
impl Browser {
    fn refused_from_page(&self, item: &str, from_view: bool) -> Option<ui::Refused> {
        let ours = viewer::markdown::made_this_run(item.trim()).then(|| item.trim().to_string());
        let url = ours.or_else(|| ui::normalize_input(item).filter(|u| !ui::page_may_hand(u))).filter(|_| from_view)?;
        testlog::event!("navigation", { "url": url, "user": true, "decision": "Refuse(FromPage)" });
        Some(ui::Refused::FromPage)
    }
}
```

### A drag over the launcher

A file dropped anywhere on the launcher is taken as any drop there is
(above), and the whole page is outlined while a drag it would take is
over it. The launcher's page never sees the drag (D118), so it is told:
a drag the launcher would take coming over it, and leaving it or dropped
(`ViewEvent::DragOver`, from `wrapper::Takes::over`), sets the page's
outline (`window.mako.dragging`), logged as `launcher-drag` with the
page and whether the drag is over it. Such a drag is any the launcher takes, a
link's or text's too: GTK says what a drag offers as it moves, not
whether it is a file.

```rust
impl Browser {
    fn launcher_drag(&self, id: &str, on: bool) {
        let Some(Running::Launcher(l)) = self.running.get(id) else { return };
        testlog::event!("launcher-drag", { "entry": id, "over": on });
        let _ = l.view.evaluate_script(&format!("window.mako && window.mako.dragging({on});"));
    }
}
```

### Open File…

File › Open File… (D290; ⌘O, Ctrl+O) opens the system's file picker over
the browser's window (`wrapper::Container::choose_file`), any file. The
file picked opens as its `file:` address dropped on the bar does
(`AppEvent::FileChosen`, `file_chosen`: `navigate_user`, as dropped):
in the active viewer's place, as a typed address does (D42; over the
empty view, a new lane), with the same checks, as a local file page
reading its own folder and below (D88), and asking first if that page
has unsaved edits (D247). So it opens where a dropped file does: a
Markdown file in the Markdown viewer ("A Markdown page"), a CSV, TSV,
Parquet or Arrow file in the grid and a JSON file by the reader's guess
("A table"), anything else as WebKit shows it. The answer is for the
viewer Open File… was chosen over (`at`, a `ui::Asker`: the active page's
id, none for the empty view, and its view's generation, which changes
when the page is replaced in its place, a new document made there or
another kind opened): if another is active when it comes (on the Mac
the menu bar still acts while the panel's sheet is up), it is dropped
(`ui::answer_goes`), logged as `file-chosen` with `dropped`, and a notice
says the file wasn't opened and why (`ui::NoticeKind::FileNotOpened`).
A cancel does nothing. In a page's full screen Open File… does nothing,
on the Mac too, where the page has a window of its own and the other
commands act: it would replace the page under its full screen (`act`). In a
test-hooks build, `MAKO_TEST_FILE_CHOICE` names, as a JSON list, the
files the picker answers in turn (an empty one for a cancel), as if
picked, sent through the event loop as the real picker's answer is, and
logged as `file-chooser` with the state `hook`; once they run out, the
real picker shows, as the folder chooser's hook does ("The settings").

```rust
impl Browser {
    fn asker(&self) -> ui::Asker {
        let page = self.focused();
        let gen = self.running.get(page.as_deref().unwrap_or(EMPTY)).map(Running::gen);
        ui::Asker { page, gen }
    }

    fn open_file(&self) {
        let (proxy, at) = (self.proxy.clone(), self.asker());
        let send = move |file: Option<PathBuf>| {
            if let Some(url) = file.and_then(|f| url::Url::from_file_path(f).ok()) {
                let _ = proxy.send_event(AppEvent::FileChosen { url: url.to_string(), at: at.clone() });
            }
        };
        #[cfg(feature = "test-hooks")]
        if let Some(answer) = test_file_choice() {
            testlog::event!("file-chooser", { "state": "hook", "path": answer.as_ref().map(|p| p.display().to_string()) });
            send(answer);
            return;
        }
        self.container.choose_file("Open File", send);
    }

    fn file_chosen(&mut self, url: &str, at: ui::Asker) {
        let goes = ui::answer_goes(&at, &self.asker());
        testlog::event!("file-chosen", { "url": url, "entry": at.page, "dropped": !goes });
        if goes {
            self.navigate_user(url, false, false, None);
        } else {
            self.notify(ui::NoticeKind::FileNotOpened(ui::untitled_title(url)));
        }
    }
}
```

```rust
#[cfg(feature = "test-hooks")]
fn test_file_choice() -> Option<Option<PathBuf>> {
    use std::collections::VecDeque;
    static LEFT: std::sync::Mutex<Option<VecDeque<String>>> = std::sync::Mutex::new(None);
    let mut left = LEFT.lock().ok()?;
    let queue = left.get_or_insert_with(|| {
        std::env::var("MAKO_TEST_FILE_CHOICE")
            .ok()
            .and_then(|s| serde_json::from_str::<Vec<String>>(&s).ok())
            .unwrap_or_default()
            .into()
    });
    queue.pop_front().map(|p| (!p.is_empty()).then(|| PathBuf::from(p)))
}
```

### Terminal messages

A terminal's messages and its shell's output go to its session
(`viewer::Terminal`), and the page is shown what the session returns, as
the page's own calls (`ToPage::script`). A
paste the session wrote to the shell is logged for the tests, with how
many bytes it wrote (markers included, so a bracketed paste shows as 12
bytes more than its cleaned text), and so is
the page saying it is ready (`terminal-ready`): from then on it takes
input and draws the shell's output, and nothing else tells the tests so.
A terminal's page, once ready, is told whether the Mac's Option key is
Meta (`tell_option_as_meta`, "The settings"), and its font and size
(`tell_terminal_font`, the same), before the output held for it is
written, so its first lines are drawn in the setting's font. A terminal that is the
active viewer when its page says it is ready is given the keyboard then (`focus_ready_terminal`, O16): the keyboard was
given to its view as it was arranged, before its page had loaded, and a
terminal chosen on the launcher must take the keys typed next with no
click (the page itself takes no focus as it loads, so an inactive
terminal's caret stays hollow). Only if its view still has the keyboard
(`wrapper::has_keyboard`): wherever the keyboard went while the page
loaded stays where it is, whether the user put it there (a click in the
address field) or main did (the right pane, the popup, the find
bar opened).
Typed input is logged too (`terminal-input`): the page sends it once it
has handled the key, so the tests know the page has seen it. So is each
acknowledgement of output drawn (`terminal-drawn`): the page sends one
once it has written the shell's output into its screen, after which a
`screen` step reads it. And so is each new size the page reports
(`terminal-resize`), which the shell is told next.

Two more kinds of text reach a terminal to be pasted, each handed to its
page (`paste_into_terminal`, `ToPage::Paste`), which pastes it as it
pastes the clipboard, so it meets the paste guard: what a drop from
outside onto it types (`TerminalDrop`, D221; `wrapper::build_terminal`),
logged as `terminal-drop`, and the primary selection a middle-click
asked for (D222), logged as `terminal-selection`, each with the length
of its text in bytes. A middle-click's `paste-selection` message is
taken before the session sees it (`handle_view`): main reads the
primary selection (`wrapper::read_selection`, which on Linux has GTK
read it, and calls back when the text comes) and sends the text back to
itself as `TerminalSelection`, by the terminal's view key, so text that
comes after the terminal was closed or replaced is a stale event, and
dropped (`is_current`). Each click is numbered (`selection_asked`), and
only the reply to the latest is pasted (`selection_read`): one that
comes late, after another click, is logged (`terminal-selection-stale`)
and dropped, so an old selection never lands after a newer one. An
empty selection, or none (the Mac's), pastes nothing; one over the
paste limit gets the page's too-large notice, and one that isn't text
(bytes that aren't UTF-8) a notice saying so, each logged
(`terminal-selection-refused`), before any text reaches the page. A drop
refused before it reached the page (`TerminalRefused`: a name or a link
the shell can't be given exactly, a file or a link for a shell Mako
doesn't quote for, or text over the limit; `viewer::dropped_text`)
shows its notice the same way (`refuse_in_terminal`), logged as
`terminal-drop-refused`.

A link the user ⌘-clicked or Ctrl-clicked in a terminal (D249,
`open-link`; `viewer.md`, "A terminal's links") is taken before the
session sees it (`handle_view`), by `open_terminal_link`, and only from
a running terminal's view. An address that isn't a terminal's link
(`viewer::terminal_link`: the page checked it, but Rust doesn't trust
it to have; a `file://` link to another host) opens nothing, logged
(`terminal-link-refused`). Any other is logged (`terminal-link`), as
the address it opens (a `file://` link to this machine's name or
`localhost` as the plain local address). One the engine would show
nothing for, a folder on macOS (`ui::Refused::Folder`), gets no lane,
and is logged and told as the same address typed is: the `navigation`
refusal (`user_address`) and the folder notice, and no
`terminal-link`, which is logged only for a link that opens. The
decision is `terminal_link_opens`, given the engine's answer
(`wrapper::LOADS_FOLDERS`) as a parameter, so its test runs on Linux
(`main.tests.md`); the folder refusal itself happens only on the Mac.
A link the typed checks take that reaches what a page's link may not
(`reaches_past_a_page`, with the tests the browser already applies to
pages: `ui::page_may_hand` for a `file:` address, D147, and
`viewer::is_local_network` for a host on this machine or the local
network, D20, D223; the Human's ruling, 2026-12-08) is not opened
straight away: the terminal's notice names its address, normalised as
the typed checks give it and shown as `viewer::link_display` shows it
(the whole host, a password masked, bidi characters as codes), and
asks, with Open and Dismiss (`ToPage::AskOpen`), logged
`terminal-link-asked`. Each terminal (and each web page asking about a `file:` link, below)
has at most one question, numbered (`LinkAsks`): a new one replaces its
own last one, and another's is kept apart. The page's answer carries the number and no
address: `open-asked` opens the address kept, if it answers that
terminal's current question and the terminal still runs
(`asked_link_answered`); `ask-dismissed` drops it, logged
`terminal-link-dismissed`; an answer to an earlier question is logged
`terminal-link-answer-stale` and does nothing, so two quick asks leave
the second one live. A terminal that stops forgets its question
(`stop`). Nothing is remembered: the next click on the same link asks
again.

A web page's `file:` link the user clicked (`ViewEvent::WebFileLink`:
WebKit refuses it without asking the browser, so the anchoring script
reports the user's own click, on both systems; `wrapper/mod.md`) is
judged by the same decision (`terminal_link_opens`) and asked about with
the same numbered questions, by the page's id (`web_file_link`; the
Human's ruling of 2026-12-08, option a: only `file:` links ask; a
page's links, redirects and forms to the local network open as before,
D20). A report whose address isn't `file:` is dropped
(`page-file-link-not-file`): only the script checks that otherwise.
A plain click asks, and so do the clicks that open a link behind
(`ui::opens_behind`, D166: a middle click, a Ctrl-click on Linux or a
⌘-click on the Mac, and Return with that key on a focused link; the
Human's ruling of 2026-12-09). A report with any other modifier, a
⌘-click on Linux or a Ctrl+⌘-click on the Mac, is dropped
(`page-file-link-ignored`): it neither asks nor opens. The script
leaves a Shift- or Alt-click to WebKit, which refuses it, so Mako asks
nothing. WebKitGTK gives a page no ⌘ (`metaKey`) for Super, so on Linux
a Super-click reaches the browser as a plain click, and asks as one, as
it is a plain click to WebKit. The
report carries the page's own origin, as its script saw it
(`self.origin`, the environment's, which is `null` for a sandboxed
page, where `location.origin` would give the address's), and the
page's address: one whose origin isn't that of the address the page
has committed is dropped (`page-file-link-stale`), so a report sent by
a page the view has since left can't be credited to the one now in
it; a sandboxed one (`null`) is taken only if the page's address it
names is the committed one, fragments aside (a sandboxed page that
changes its address by `pushState` is refused, which fails closed),
and is named as a sandboxed page on its committed site. A click made
by a key (Return on a focused link) always asks, even to a
remembered file: it has no press to check the link against, and the
question names the address that would open. A double click asks
once: the page's script reports its first click only, so a click
counted as the second of a double click (one soon after a near miss,
say) does nothing; the user clicks again. The script's known limits,
the rewrite by `document.open()` among them, are in
`assets/content/anchoring.js`. A `file:` link always asks, unless it is
refused (the decision's `Open`, for an address that reaches past no
page, can't come for a `file:` one; it shares the asking arm, so were it
to come it would ask too), with its notice and `page-file-link-refused`: another host's,
one holding a hidden or bidi character, a folder on macOS, or one the
typed checks refuse (logged as a typed refusal is, never as opened).
The question is a notice in the right pane
(`ui::NoticeKind::FileLinkAsk`), naming the asking page's site and the
file as `viewer::link_display` shows it, with Open and Dismiss
(`file_link_answered`). A page's question lasts only while the page
shows what asked: its next load commit forgets it (a change within the
same document, by `pushState` or a fragment, isn't a load and keeps
it, its origin unchanged)
(`committed`, `page-file-link-forgotten`), and the notice goes with the
next state; so does closing the page (`stop`). Open opens the address
(`open_page_link`), only for the page that asked and while it still
runs, where the click would have opened any other link (`Opens`): a
click that opens a link behind makes a lane that waits behind the
page's, named by the link's text, as any link opened behind does
(`ui::Navigator::open_behind`, D218; logged `open-behind` too), and
loads the address as typed when it is selected. A plain click opens it
as typed in the page's place if it is still the focused page, else in a
new selected lane, as a terminal's link opens; and always in a new
selected lane when the link named another window (its `target`, or the
page's `<base target>`, other than `_self`, `_top` or `_parent`). A
link's `download` attribute is ignored: it is a link. Dismiss opens
nothing. Logged `page-file-link-asked` (with whether it opens in a new
lane or behind), `-dismissed`, `-opened` (with whether in its place or
behind), and an answer to a question no longer current
`-answer-stale`.

Remembering (the Human's (b), per file by the ruling of 2026-12-09):
while the switch is trusted, Open keeps the pair of the asking page's
site and the file's address, as the decision normalised it
(`file_link_files`, logged `page-file-link-kept`), and a click on a
link to that same file from that same site opens with no question
(`page-file-link-remembered`), where that click opens it (behind for a
click that opens a link behind). A link to any other file, from that site
or another, asks: Open on one file never vouches for the next, so a
site can't turn one answer into opening whatever file it likes. A flip
to untrusted forgets every pair (`toggle_trust`); untrusted, nothing is
kept, so every click asks. The set lives in memory only: nothing of it
is written to disk, and a relaunch starts with none. The site is the
origin the page's own script reported, so a sandboxed page (`null`) is
never remembered, and asks every time.

A hovered link's `hover-link` gets back what to show
(`ToPage::LinkTarget`, `hover_link`): `viewer::link_display` of the
address the link would open, or, for one that won't open, the same
after "Won't open:", with why on a second line: refused outright
(`viewer::LinkRefused::reason`), a folder the engine shows nothing for, or
refused by the typed checks (`TerminalLink::Typed`, the refusal's own
reason, such as plain HTTP to a public site or a password at the
safer form). The hover and the opening read one decision
(`terminal_link_opens`), so a link the hover calls openable is one a
Ctrl-click opens or asks about. A
link the typed checks refuse is never asked about, and makes no lane:
it is refused as the typed address would be, logged
`terminal-link-refused` with why, with that refusal's notice (the
password notice where the looser form would open it;
`refuse_link_as_typed`, which a page's file: link shares) and the
`navigation` refusal a typed address logs. A typed address shows such
a refusal on an error page in its page's place; a link has no page of
its own to put one in, so its reason is a notice. An answer to a
question is judged again before anything opens (`decided_again`): a
link refused since it asked (the switch flipped to untrusted, say,
which a password needed) is refused then, the same way, with no lane.
What is judged again is the address the first judging normalised,
which is never refused outright the second time (`main.tests.md`); were
it, it would be told as at a first judging: a terminal's link by its
log only, a page's `file:` link with its notice too. Every link that opens, asked about or not
(`open_link_lane`), is logged `terminal-link` and opened as New and
then the address typed would open it: a new lane, placed and selected
as New's is, with the pane on its Open tab (as `open_lane` does), its launcher built, and the
address typed over that launcher (`navigate_typed`, as Home's address
is typed). So it takes every check a typed address takes and nothing
else: never a search (a link always has a scheme and `//`, and no
white space), the trust switch's member for a password before the
host, Markdown and table files to their viewers and the local-file
rules (D88), and the engine's own failures, its error page in the new
lane's place. The terminal keeps running, in its own lane.

```rust
impl Browser {
    fn handle_terminal(&mut self, id: &str, message: TerminalMessage) {
        match message {
            TerminalMessage::Ready {} => {
                testlog::event!("terminal-ready", { "entry": id });
                self.focus_ready_terminal(id);
                self.tell_option_as_meta(Some(id));
                self.tell_terminal_font(Some(id));
            }
            TerminalMessage::Input { .. } => testlog::event!("terminal-input", { "entry": id }),
            TerminalMessage::Ack { bytes } => testlog::event!("terminal-drawn", { "entry": id, "bytes": bytes }),
            TerminalMessage::Resize { cols, rows } => {
                testlog::event!("terminal-resize", { "entry": id, "cols": cols, "rows": rows });
            }
            _ => {}
        }
        let Some(Running::Terminal(t)) = self.running.get_mut(id) else { return };
        for to in t.session.message(message) {
            if let ToPage::Pasted { bytes } = &to {
                testlog::event!("paste", { "entry": id, "bytes": bytes });
            }
            let _ = t.view.evaluate_script(&to.script());
        }
    }

    fn paste_into_terminal(&mut self, id: &str, what: &str, text: String) {
        let Some(Running::Terminal(t)) = self.running.get(id) else { return };
        testlog::event!(what, { "entry": id, "bytes": text.len() });
        let _ = t.view.evaluate_script(&ToPage::Paste(text).script());
    }

    fn refuse_in_terminal(&mut self, id: &str, what: &str, to: ToPage) {
        let Some(Running::Terminal(t)) = self.running.get(id) else { return };
        testlog::event!(what, { "entry": id });
        let _ = t.view.evaluate_script(&to.script());
    }

    fn paste_selection(&mut self, key: &wrapper::ViewKey) {
        self.selection_asked += 1;
        let asked = self.selection_asked;
        let to = wrapper::ViewSender::new(&key.page, key.gen, self.proxy.clone());
        wrapper::read_selection(move |read| to.send(ViewEvent::TerminalSelection { read, asked }));
    }

    fn selection_read(&mut self, id: &str, read: Option<viewer::Selection>, asked: u64) {
        if asked != self.selection_asked {
            testlog::event!("terminal-selection-stale", { "entry": id });
            return;
        }
        match read {
            None => {}
            Some(viewer::Selection::Text(text)) if text.is_empty() => {}
            Some(viewer::Selection::Text(text)) if text.len() > viewer::MAX_PASTE_BYTES => {
                self.refuse_in_terminal(id, "terminal-selection-refused", ToPage::TooLarge);
            }
            Some(viewer::Selection::Text(text)) => self.paste_into_terminal(id, "terminal-selection", text),
            Some(viewer::Selection::NotText) => {
                let notice = ToPage::Notice(viewer::SELECTION_NOT_TEXT.to_string());
                self.refuse_in_terminal(id, "terminal-selection-refused", notice);
            }
        }
    }

    fn focus_ready_terminal(&self, id: &str) {
        if self.focused().as_deref() != Some(id) || self.refusals.contains_key(id) || self.full_screen.is_some() {
            return;
        }
        let Some(running) = self.running.get(id) else { return };
        if wrapper::has_keyboard(running.view()) {
            running.focus(&self.bar);
            testlog::event!("focus", { "page": id });
        }
    }

    fn link_decision(&self, url: &str) -> TerminalLink {
        let own = viewer::own_host_name();
        terminal_link_opens(url, own.as_deref(), wrapper::LOADS_FOLDERS, self.maker.looser(ui::Member::AddressPasswords))
    }

    fn hover_link(&mut self, id: &str, url: &str, n: u32) {
        let Some(Running::Terminal(t)) = self.running.get(id) else { return };
        let wont = |url: &str, why: &str| format!("Won't open: {}\n{why}", viewer::link_display(url));
        let text = match self.link_decision(url) {
            TerminalLink::Refused(why) => wont(url, why.reason()),
            TerminalLink::Folder(url) => wont(&url, ui::Refused::Folder.reason()),
            TerminalLink::Typed(url, why) => wont(&url, why.reason()),
            TerminalLink::Ask(url) | TerminalLink::Open(url) => viewer::link_display(&url),
        };
        let _ = t.view.evaluate_script(&ToPage::LinkTarget { n, text }.script());
    }

    fn open_terminal_link(&mut self, id: &str, url: &str) {
        if !matches!(self.running.get(id), Some(Running::Terminal(_))) {
            return;
        }
        let decision = self.link_decision(url);
        let Some(allowed) = self.refuse_link(id, url, decision, false, false) else { return };
        let url = match allowed {
            Allowed::Ask(url) => {
                let Some(Running::Terminal(t)) = self.running.get(id) else { return };
                let (shown, text) = (viewer::link_display(&url), viewer::link_question(&url));
                let seq = self.link_asked.ask(id, url.clone());
                testlog::event!("terminal-link-asked", { "entry": id, "url": url, "seq": seq, "shown": shown, "question": text });
                let _ = t.view.evaluate_script(&ToPage::AskOpen { seq, text }.script());
                return;
            }
            Allowed::Open(url) => url,
        };
        testlog::event!("terminal-link", { "entry": id, "url": url });
        self.open_link_lane(&url);
    }

    fn asked_link_answered(&mut self, id: &str, seq: u64, open: bool) {
        let Some(url) = self.link_asked.answer(id, seq) else {
            testlog::event!("terminal-link-answer-stale", { "entry": id, "seq": seq });
            return;
        };
        if !open {
            testlog::event!("terminal-link-dismissed", { "entry": id, "url": url });
            return;
        }
        if !matches!(self.running.get(id), Some(Running::Terminal(_))) {
            return;
        }
        let Some(url) = self.decided_again(id, &url, false) else { return };
        testlog::event!("terminal-link", { "entry": id, "url": url });
        self.open_link_lane(&url);
    }

    fn decided_again(&mut self, entry: &str, url: &str, page: bool) -> Option<String> {
        let decision = self.link_decision(url);
        match self.refuse_link(entry, url, decision, page, true)? {
            Allowed::Ask(url) | Allowed::Open(url) => Some(url),
        }
    }

    fn refuse_link(&mut self, entry: &str, url: &str, decision: TerminalLink, page: bool, again: bool) -> Option<Allowed> {
        let what = if page { "page-file-link-refused" } else { "terminal-link-refused" };
        match decision {
            TerminalLink::Ask(url) => return Some(Allowed::Ask(url)),
            TerminalLink::Open(url) => return Some(Allowed::Open(url)),
            TerminalLink::Refused(why) => {
                testlog::event!(what, { "entry": entry, "url": url, "why": format!("{why:?}"), "again": again });
                if page {
                    self.notify(ui::NoticeKind::Refused(ui::Refused::PageFileLink(ui::LinkWhy::Other)));
                }
            }
            TerminalLink::Folder(url) => {
                testlog::event!(what, { "entry": entry, "url": url, "why": "Folder", "again": again });
                let _ = self.user_address(&url, true);
                self.notify(ui::NoticeKind::Refused(ui::Refused::Folder));
            }
            TerminalLink::Typed(url, why) => {
                testlog::event!(what, { "entry": entry, "url": url, "why": format!("{why:?}"), "again": again });
                self.refuse_link_as_typed(&url, why);
            }
        }
        None
    }

    fn open_link_lane(&mut self, url: &str) {
        self.ui.rows.set_tab(ui::Tab::Open);
        self.ui.rows.new_launcher();
        self.apply();
        self.navigate_typed(url, false, None);
    }

    fn refuse_link_as_typed(&mut self, url: &str, why: ui::Refused) {
        let _ = self.user_address(url, true);
        let password = why == ui::Refused::Policy(viewer::Reason::Credentials) && ui::password_would_open(url, wrapper::LOADS_FOLDERS);
        self.notify(if password { ui::NoticeKind::PasswordRefused } else { ui::NoticeKind::Refused(why) });
    }

    fn web_file_link(&mut self, id: &str, link: wrapper::WebFileLink, title: String) {
        let (url, origin) = (link.url.as_str(), link.origin.as_str());
        if !url.get(..5).is_some_and(|s| s.eq_ignore_ascii_case("file:")) {
            testlog::event!("page-file-link-not-file", { "entry": id, "url": url });
            return;
        }
        let behind = ui::opens_behind(ui::SYSTEM, link.button, link.mods);
        if !behind && (link.button == ui::Button::Middle || link.mods != ui::Mods::default()) {
            testlog::event!("page-file-link-ignored", { "entry": id, "url": url, "how": format!("{:?} {:?}", link.button, link.mods) });
            return;
        }
        let opens = match (behind, link.new_lane) {
            (true, _) => Opens::Behind(title),
            (false, true) => Opens::NewLane,
            (false, false) => Opens::Here,
        };
        let Some(Running::Page(p)) = self.running.get(id) else { return };
        let address = p.nav.borrow().committed().and_then(|u| url::Url::parse(u).ok());
        let without_fragment = |u: &str| u.split('#').next().unwrap_or_default().to_string();
        let sent_by_this_page = |a: &url::Url| {
            if origin == "null" {
                without_fragment(a.as_str()) == without_fragment(&link.page)
            } else {
                a.origin().ascii_serialization() == origin
            }
        };
        let Some(committed) = address.filter(sent_by_this_page).map(|a| a.origin().ascii_serialization()) else {
            testlog::event!("page-file-link-stale", { "entry": id, "url": url, "origin": origin, "page": link.page });
            return;
        };
        let remember = (origin != "null").then(|| origin.to_string());
        let site = if origin == "null" { format!("A sandboxed page on {committed}") } else { committed };
        let decision = self.link_decision(url);
        let Some(allowed) = self.refuse_link(id, url, decision, true, false) else { return };
        match allowed {
            Allowed::Ask(url)
                if link.button != ui::Button::Keyboard
                    && self.maker.trusted.get()
                    && remember.as_ref().is_some_and(|r| self.file_link_files.contains(&(r.clone(), url.clone()))) =>
            {
                testlog::event!("page-file-link-remembered", { "entry": id, "url": url, "site": remember });
                self.open_page_link(id, &url, &opens);
            }
            Allowed::Ask(url) | Allowed::Open(url) => {
                let shown = viewer::link_display(&url);
                let (new_lane, behind) = (opens == Opens::NewLane, matches!(opens, Opens::Behind(_)));
                let seq = self.link_asked.ask_page(id, url.clone(), opens, remember.clone());
                testlog::event!(
                    "page-file-link-asked",
                    { "entry": id, "url": url, "seq": seq, "site": site, "remember": remember, "new_lane": new_lane, "behind": behind },
                );
                self.notify(ui::NoticeKind::FileLinkAsk { page: id.to_string(), seq, site, shown });
            }
        }
    }

    fn file_link_answered(&mut self, page: &str, seq: u64, open: bool) {
        let Some(asked) = self.link_asked.answer_full(page, seq) else {
            testlog::event!("page-file-link-answer-stale", { "entry": page, "seq": seq });
            return;
        };
        if !open {
            testlog::event!("page-file-link-dismissed", { "entry": page, "url": asked.url });
            return;
        }
        if !matches!(self.running.get(page), Some(Running::Page(_))) {
            testlog::event!("page-file-link-answer-stale", { "entry": page, "seq": seq });
            return;
        }
        let Some(url) = self.decided_again(page, &asked.url, true) else { return };
        if let Some(site) = asked.remember.filter(|_| self.maker.trusted.get()) {
            if self.file_link_files.insert((site.clone(), url.clone())) {
                testlog::event!("page-file-link-kept", { "site": site, "url": url });
            }
        }
        self.open_page_link(page, &url, &asked.opens);
    }

    fn open_page_link(&mut self, page: &str, url: &str, opens: &Opens) {
        if let Opens::Behind(title) = opens {
            testlog::event!("page-file-link-opened", { "entry": page, "url": url, "here": false, "behind": true });
            let Some(new) = self.ui.rows.open_behind(page, url, title) else { return };
            testlog::event!("open-behind", { "entry": page, "url": url, "page": new, "title": title });
            self.apply();
            return;
        }
        let here = *opens == Opens::Here && self.focused().as_deref() == Some(page);
        testlog::event!("page-file-link-opened", { "entry": page, "url": url, "here": here, "behind": false });
        if here {
            self.navigate_typed(url, false, None);
        } else {
            self.open_link_lane(url);
        }
    }

    fn handle_output(&mut self, id: &str, bytes: Vec<u8>) {
        let Some(Running::Terminal(t)) = self.running.get_mut(id) else { return };
        if let Some(to) = t.session.output(bytes) {
            let _ = t.view.evaluate_script(&to.script());
        }
    }
}
```

`terminal_link_opens` is the decision, apart from the browser so it is
tested on its own (`main.tests.md`): the link refused
(`viewer::terminal_link`), a folder the engine shows nothing for, a
question, or the address to open. A password before a local host is a
question only when the trust switch's member would let it load; at the
safer form it is refused as typed. A question or an opening names the
address the typed checks normalise (`ui::user_address`'s answer); one
they refuse is `Typed`, with why, and goes on as given, to be refused
as typed.
`reaches_past_a_page` reads the
address as the URL parser does, so the scheme's letter case doesn't
matter.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
enum TerminalLink {
    Refused(viewer::LinkRefused),
    Folder(String),
    Ask(String),
    Open(String),
    Typed(String, ui::Refused),
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Allowed {
    Ask(String),
    Open(String),
}

fn terminal_link_opens(url: &str, own_host: Option<&str>, loads_folders: bool, passwords: bool) -> TerminalLink {
    let url = match viewer::terminal_link(url, own_host) {
        Ok(url) => url,
        Err(why) => return TerminalLink::Refused(why),
    };
    match ui::user_address(&url, loads_folders, passwords) {
        Err(ui::Refused::Folder) => TerminalLink::Folder(url),
        Ok(normal) if reaches_past_a_page(&normal) => TerminalLink::Ask(normal),
        Ok(normal) => TerminalLink::Open(normal),
        Err(why) => TerminalLink::Typed(url, why),
    }
}

#[derive(Default)]
struct LinkAsks {
    last: u64,
    asked: HashMap<String, Asked>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct Asked {
    seq: u64,
    url: String,
    opens: Opens,
    remember: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Opens {
    Here,
    NewLane,
    Behind(String),
}

impl LinkAsks {
    fn ask(&mut self, terminal: &str, url: String) -> u64 {
        self.ask_page(terminal, url, Opens::NewLane, None)
    }

    fn ask_page(&mut self, asker: &str, url: String, opens: Opens, remember: Option<String>) -> u64 {
        self.last += 1;
        self.asked.insert(asker.to_string(), Asked { seq: self.last, url, opens, remember });
        self.last
    }

    fn answer(&mut self, asker: &str, seq: u64) -> Option<String> {
        self.answer_full(asker, seq).map(|a| a.url)
    }

    fn answer_full(&mut self, asker: &str, seq: u64) -> Option<Asked> {
        if self.asked.get(asker).is_some_and(|a| a.seq == seq) {
            self.asked.remove(asker)
        } else {
            None
        }
    }

    fn forget(&mut self, asker: &str) -> bool {
        self.asked.remove(asker).is_some()
    }

    fn current(&self) -> Vec<(String, u64)> {
        let mut asks: Vec<(String, u64)> = self.asked.iter().map(|(id, a)| (id.clone(), a.seq)).collect();
        asks.sort();
        asks
    }
}

fn reaches_past_a_page(url: &str) -> bool {
    let Ok(url) = url::Url::parse(url) else { return true };
    !ui::page_may_hand(url.as_str()) || url.host().is_some_and(|h| viewer::is_local_network(&h))
}
```

## The browser's commands

The browser's commands (D166, `ui::Command`) come from their keys and,
on the Mac, their menu items (D180), as `AppEvent::Command`, and from the
bar's buttons, which are the same commands. `command` logs one from a key
or an item (`command`, for the tests) and acts on it (`act`); the bar's
messages go straight to `act`, logged as the bar's.

What each does, on the active viewer (the focused page of the selected
row, D176):

- **New row** makes a launcher in a new row (D118), as the bar's New.
- **Reopen closed row** brings back the last web page the user closed
  (`ui::Navigator::reopen`), which `apply` opens, since it is shown. A
  page made from a link keeps its mark under its new id (`judged`, "A
  Markdown page").
- **Open address** gives the bar's address field the keyboard with its
  text selected (`open_address`, below).
- **Close row** closes the active page, as the pane's close button does:
  a page alone takes its row with it (D41); an untrusted page's cookies
  go with its view (D167). The last page showing a file with unsaved
  edits asks first ("Closing with unsaved edits").
- **Show/hide rows** and **Show downloads** open or close the Sidebar
  and the right pane at Downloads, as the bar's Sidebar button and bell do.
- **Reload**, **Stop**, **Back** and **Forward** act on the focused web
  page, as the bar's buttons do; while it shows the error page (D141),
  Back leaves it where there is something before it, Reload tries a
  failed load again (D174), and Forward and Stop change nothing. On a
  Markdown page Reload renders the file again ("A Markdown page"),
  asking first if its file has unsaved edits ("Closing with unsaved
  edits"), and the others change nothing.
- **Home** makes the active viewer home (D169): a web page, a terminal,
  or one page of a row of two or three. What home is
  comes from one place, `ui::home_address`, given the setting (D180's
  Home address, "The settings"). While it is the launcher: the launcher
  in its place (`ui::Navigator::home`): its view is dropped (a
  terminal's shell ends, D42) and `apply` builds the launcher's, as
  choosing Terminal on the launcher does the other way. An error page
  over it goes. On the launcher itself Home does nothing, except clear an
  error page over its slot (a refused address typed in its field) back to
  the launcher, whose view stays. An address as home is opened as an
  address typed in the field over the active viewer is
  (`navigate_typed`), with its checks, the launcher included; New is
  still the launcher (D169: Home isn't New). Home over the last page
  showing a file with unsaved edits asks first ("Closing with unsaved
  edits").
- **Settings…** opens the Settings window, or brings it to the front
  (D198, "The settings").
- **Quit** (W5 tasks 10 and 11; ⌘Q in the Mac's app menu, in the place
  of AppKit's own Quit, and Ctrl+Q or the foot of the ☰ menu on Linux)
  is closing the window (`close_window`, "Closing with unsaved edits"):
  each file with unsaved edits is asked about in turn, Cancel on any
  stops the quit, and with none the browser saves and ends at once. The
  browser ends as the event that carried the command is handled
  (`handle_event` returns `closing.ending`), or in the later event that
  answers the last question.

While the Settings window is open and it, or its folder chooser, has
the keyboard (`keys`), a command goes by `ui::settings_route`: Close
row closes Settings (⌘W, as Safari's), or does nothing while the
chooser is up; and any other command acts on the browser's window,
which is first brought back if minimized and to the front
(`Window::set_minimized`, then `set_focus`, which on the Mac does
nothing to a minimized window). That is the Mac's case: its menu bar
sends commands whichever window is key. On Linux every command comes
from the browser's window (its keys, its ☰ menu), and acts as ever.
A close of the Settings window itself (its close button, the window
manager's, or the page's close key) does nothing while its folder
chooser is up (`close_settings`, via `ui::settings_window_close`), as
Close row does on the Mac: hiding the window would leave GTK's chooser
transient for a hidden window. On Linux that return is the whole of it:
Close row never comes from Settings, so it still closes a lane.
- **Add to / Remove from Favorites** (M6 T16) stars or unstars the
  active web page, as the bar's star does (`toggle_favorite`, under "The
  favorites"); **Add Lane to / Remove Lane from Favorites** (M6 T36) the
  selected lane, all its pages (`toggle_lane_favorite`, there too).
- **Show History** and **Show Favorites** (M6 T36) show the pane's
  History or Favorites tab, opening the pane if it is closed, and give
  the pane the keyboard, in the tab's filter, as Firefox's history and
  bookmarks sidebars take it in their search fields (`show_tab`). The tab
  and the pane are saved, as the pane's button saves it. On the tab
  shown already, with the pane open, it only gives the filter the
  keyboard: it shows, it doesn't toggle (the Human's ruling of
  2026-11-25).
- **Next row** and **Previous row** select the row after or before, in
  the pane's order, wrapping round (`ui::Navigator::select_next`); a row
  never shown is opened then, as on its selection in the pane (D126).
- **Print**, **Find**, **Find next** and **previous**, **Use selection
  for find**, **Zoom in**, **Zoom out** and **Actual size** act on the
  focused web page, the engine's own (D139), and do nothing for a
  terminal, the launcher or an error page ("Find, zoom and printing",
  below).
- **Clear Browsing Data…** and **Keyboard Shortcuts**, menu items with
  no key (D180), open their panels over the page (`open_popup`, under
  "The popup").
- **Open Terminal** (D289) adds a lane holding a terminal, first in the
  list and selected, as New adds a launcher's
  (`ui::Navigator::new_terminal`); `apply` builds its view and starts
  its shell as for any terminal ("A terminal": the Shell setting, the
  font and size), and saves. It is a Develop command: with Show Develop
  menu off it does nothing, and the terminals open or saved stay as
  they are. Its key reaches it from a page and the launcher; from inside
  a terminal on Linux the key is the shell's, as every key is there
  (D166; the ☰ menu still has it), while on the Mac ⌥⌘T, a ⌘ key, goes to
  the menus first and works from a terminal too.
- **New Document** (D290) makes a new, empty Markdown document in Edit,
  in the launcher's place when a launcher is the active viewer (the
  empty view's too), else in a new lane, first and selected
  (`new_document`, under "A new document"). **Open File…** (D290) opens
  the system's file picker, whose file opens in the active viewer's
  place as a typed address does (`open_file`, under "Open File…").
- The rest of the Develop menu (D289): **Show Web Inspector**, **Show
  JavaScript Console** and **Show Page Source** act on the active web
  page (`inspect` and `ask_source`, under "The Develop menu").
  **Empty Caches** and **Disable Caches** act on every store
  (`empty_caches`, `disable_caches`, there too); Disable Caches is
  greyed where the platform can't do it (`wrapper::can_disable_caches`).
  The **User Agent**'s seven set the active web page's (`choose_agent`).
  A Develop
  command acts only while its item is in the menus and applies
  (`ui::Ui::menu_applies`): never while Show Develop menu is off, and the
  inspector items only on a web page, so their keys do nothing
  otherwise; on Linux the key has gone where it routes (a page takes
  Ctrl+U first, `ui::route`) and is dropped here, logged as
  `command-inert`. On the Mac the menu bar has no Develop menu then, so
  the key never comes as a command.

While a page is full screen in the main window (Linux, D20), the
commands that would change what is shown (New, Reopen, Open address, the
pane and its tabs, the downloads, Home, Next and Previous, Settings…, and the two panels) do nothing: the page has
the whole window. So do New Document, Open File… and every Develop
command, outside D166's list of those that act in full screen. On the Mac, where the full-screen page has a window of its own and the
other commands act, Open File… does nothing over it either: its file
would replace the page under its full screen. Close row ends full screen with the page, Reload,
Stop, Back and Forward act on it, and Quit quits, as in a browser.

```rust
impl Browser {
    fn command(&mut self, command: ui::Command) {
        testlog::event!("command", { "command": command.name() });
        match ui::settings_route(ui::SYSTEM, command, self.settings_open, self.keys) {
            ui::SettingsRoute::CloseSettings => return self.close_settings(),
            ui::SettingsRoute::Ignore => return,
            ui::SettingsRoute::Act { to_front: true } => {
                self.window.set_minimized(false);
                self.window.set_focus();
            }
            ui::SettingsRoute::Act { to_front: false } => {}
        }
        self.act(command);
    }

    fn act(&mut self, command: ui::Command) {
        use ui::Command as C;
        let full = self.full_screen.as_ref().is_some_and(|p| self.ui.rows.shown().contains(p)) && !wrapper::FULL_SCREEN_OWN_WINDOW;
        if full && !matches!(command, C::CloseRow | C::Reload | C::Stop | C::Back | C::Forward | C::Quit) {
            return;
        }
        if command.develop() && !self.ui.menu_applies(ui::SYSTEM, command) {
            testlog::event!("command-inert", { "command": command.name(), "develop": self.ui.settings.develop });
            if command.marked() {
                self.show_menus();
            }
            return;
        }
        match command {
            C::NewRow => {
                self.ui.rows.new_launcher();
                self.apply();
            }
            C::ReopenClosedRow => {
                let was = self.ui.rows.next_reopen().map(str::to_string);
                if let Some(id) = self.ui.rows.reopen() {
                    if let Some(mark) = was.and_then(|was| self.judged.remove(&was)) {
                        self.judged.insert(id, mark);
                    }
                    self.apply();
                }
            }
            C::OpenAddress => self.open_address(),
            C::CloseRow => {
                if let Some(id) = self.focused() {
                    if self.close_asked(&id) {
                        self.apply();
                    }
                }
            }
            C::ToggleRows => self.toggle_pane(),
            C::ShowDownloads => self.show_downloads(),
            C::Back => {
                if !self.leave_refusal() {
                    self.user_load(WebView::go_back);
                }
            }
            C::Reload if self.shows_refusal() => self.retry_refusal(),
            C::Forward | C::Stop if self.shows_refusal() => {}
            C::Forward => self.user_load(WebView::go_forward),
            C::Reload if self.reload_markdown() => {}
            C::Reload => self.user_load(WebView::reload),
            C::Stop => self.stop_load(),
            C::Home => self.go_home(),
            C::NextRow | C::PreviousRow => {
                if self.ui.rows.select_next(command == C::NextRow) {
                    self.apply();
                }
            }
            C::Print | C::Find | C::FindNext | C::FindPrevious | C::UseSelectionForFind => self.find_or_print(command),
            C::ZoomIn | C::ZoomOut | C::ActualSize => self.zoom(command),
            C::ClearBrowsingData => self.open_popup(ui::Popup::ClearData),
            C::KeyboardShortcuts => self.open_popup(ui::Popup::Shortcuts),
            C::Settings => self.open_settings(None),
            C::ToggleFavorite => self.toggle_favorite(),
            C::ShowHistory => self.show_tab(ui::Tab::History),
            C::ShowFavorites => self.show_tab(ui::Tab::Favorites),
            C::ToggleLaneFavorite => self.toggle_lane_favorite(),
            C::TogglePreview => self.toggle_preview(),
            C::SaveAs => {
                if let Some(id) = self.focused().filter(|id| !self.unsaved_busy(id)) {
                    self.save_as(&id, None);
                }
            }
            C::OpenAsTable => {
                if let Some(id) = self.focused() {
                    if self.ui.rows.page(&id).is_some_and(|p| self.ui.shows_as_table(p)) {
                        self.open_as_text(&id);
                    } else {
                        self.open_as_table(&id);
                    }
                }
            }
            C::Quit => {
                self.close_window();
            }
            C::OpenTerminal => {
                self.ui.rows.new_terminal();
                self.apply();
            }
            C::ShowWebInspector | C::ShowJavaScriptConsole => self.inspect(command == C::ShowJavaScriptConsole),
            C::ShowPageSource => self.ask_source(),
            C::EmptyCaches => self.empty_caches(),
            C::DisableCaches => self.disable_caches(!self.ui.caches_off),
            C::UserAgent(agent) => self.choose_agent(agent),
            C::NewDocument => {
                let launcher = match self.focused() {
                    Some(id) => self.ui.rows.page(&id).filter(|p| p.is_launcher()).map(|_| id),
                    None => Some(EMPTY.to_string()),
                };
                self.new_document(launcher.as_deref());
            }
            C::OpenFile if self.full_screen.is_some() && self.full_screen == self.focused() => {
                testlog::event!("command-inert", { "command": command.name(), "full_screen": true });
            }
            C::OpenFile => self.open_file(),
        }
    }

    fn show_tab(&mut self, tab: ui::Tab) {
        let changed = self.ui.rows.set_tab(tab);
        if !self.ui.pane_open() {
            self.ui.toggle_pane();
        } else if !changed {
            self.focus_filter();
            return;
        }
        self.save();
        self.arrange_for(false);
        self.push_bar();
        self.push_pane();
        self.focus_filter();
    }

    fn focus_filter(&self) {
        wrapper::focus(&self.pane);
        let tab = serde_json::json!(self.ui.rows.tab());
        let _ = self.pane.evaluate_script(&format!("window.mako && window.mako.focusFilter({tab});"));
        testlog::event!("pane-focus", { "tab": self.ui.rows.tab() });
    }

    fn go_home(&mut self) {
        let Some(id) = self.focused() else { return };
        match ui::home_address(&self.ui.settings.home) {
            ui::Home::Launcher => {
                if self.leave_asked(&[(id.clone(), None)], Leave::Home) {
                    return;
                }
                if self.ui.rows.home(&id) {
                    self.clear_refusal(&id);
                    self.stop(&id);
                    self.apply();
                } else if self.clear_refusal(&id) {
                    self.apply();
                }
            }
            ui::Home::Address(address) => self.navigate_typed(&address, false, None),
        }
    }
}
```

`open_address` gives the bar's view the keyboard and has its page open
the address field with its text selected (`window.mako.openAddress`, in
`assets/chrome/index.html`), so what the user types replaces it, as
⌘L/Ctrl+L does in every browser. `open_address_with` given a text opens
the field holding it instead: an address the user typed, given back when
leaving a page for it was cancelled ("Closing with unsaved edits"). Given
the selection the field had when Return sent it (`ui::FieldSelection`),
the caret, or the selected span and the end the caret was at, is put
back where it was; given none (a chosen suggestion's address, which is
not the text the caret was in), the caret goes to the end. On the
launcher the field is open
already, and is selected again. The next arrangement gives the keyboard
back to the active viewer, as a click in the bar's field and a typed
address do. In a test-hooks build with logging on, the script is run with
a callback that logs `open-address` once the bar's page has run it, so a
test types only once the field holds the keyboard.

```rust
impl Browser {
    fn open_address(&mut self) {
        self.open_address_with(None, None);
    }

    fn open_address_with(&mut self, text: Option<&str>, selection: Option<ui::FieldSelection>) {
        self.ui.find.set_keyboard(false);
        let _ = self.bar.focus();
        let args = match text {
            Some(t) => format!("{}, {}", serde_json::json!(t), serde_json::json!(selection)),
            None => String::new(),
        };
        let script = &format!("window.mako && window.mako.openAddress({args});");
        #[cfg(feature = "test-hooks")]
        if testlog::enabled() {
            let _ = self.bar.evaluate_script_with_callback(script, |_| testlog::event!("open-address", {}));
            return;
        }
        let _ = self.bar.evaluate_script(script);
    }
}
```

`show_menus` tells the menu bar each item's title and whether it applies
now (`ui::Ui::menu_items`, D180), from the bar's state last sent and the
rows; it is called whenever the bar is told its state (`push_bar`), which
every change of the rows and of the active viewer does, and when the
right pane opens or closes. On Linux the menu bar shows nothing.

Whatever closed the popup (its own close, a press on a page, a page
going full screen), `panels_closed` then tells the bar's page, the right
pane's downloads and the popup their state and the menus theirs, so the
Mac's Show/Hide Downloads item follows (review round 3); opening and
closing the right pane tell the menus too (`open_right`, `close_right`).
The menus' state shown is logged for the tests (`menus`, each item's
command, title, whether it is for the active viewer's kind and whether
it is enabled). While
the ☰ menu is open it is sent its items too (`push_popup`), so it
greys as the active viewer changes under it; and while Keyboard
Shortcuts is open it is sent its lists again, so it follows Show
Develop menu (`push_popup` sends nothing when the state is unchanged).

```rust
impl Browser {
    fn show_menus(&self) {
        let settings_key = self.settings_open && self.keys.settings && !self.keys.chooser;
        let items = ui::with_settings_key(self.ui.menu_items(ui::SYSTEM), settings_key);
        testlog::event!(
            "menus",
            {
                "items": items.iter().map(|i| serde_json::json!({ "command": i.command.name(), "title": i.title, "kind": i.kind, "enabled": i.enabled, "checked": i.checked })).collect::<Vec<_>>(),
                "develop": self.ui.settings.develop,
            },
        );
        self.menus.show(&items, self.ui.settings.develop);
        if matches!(self.ui.popup(), Some(ui::Popup::Menu | ui::Popup::Shortcuts)) {
            self.push_popup();
        }
    }

    fn panels_closed(&self) {
        self.push_downloads();
        self.push_suggest();
        self.show_menus();
        self.push_popup();
    }
}
```

A link the user opened behind (D166, D126, D218), by a middle click or a
Ctrl/⌘-click, comes from the page's view with its address, which the
navigation policy has allowed (`wrapper/mod.md`, "Content views"), and
the link's text when that same view reported it (`take_link_title`, by
the view's key). Its
address comes from the page, but the middle click or Ctrl/⌘-click is
the user's own, so it opens behind what a click would open in place
(`ui::opens_behind_from`; the Human, 2026-12-05 06:47): a local page's
link to a local file (an HTML page of its folder, say) makes a waiting
lane, though no page may hand one by a drag (D147). A `data:`, `blob:`
or `javascript:` one never does, nor a web page's `file:` one as the
engine reports it: in a row of its own it would be loaded as the
user's, with no page to stop it, and WebKit keeps a page from opening
those itself, but not a row the browser makes. (A web page's `file:`
link the user opens behind comes instead as the anchoring script's
report of the click, and asks first: `web_file_link`.) Such a link is refused, logged
as a page's refused navigation is (`navigation`, with the page's
`entry`), and said in a notice if
its page is the active one. Otherwise the navigator gives it a new row
after the page's (`ui::Navigator::open_behind`), which `apply` saves and
shows in the pane; it isn't shown, so it gets no view and nothing is
fetched for it, and it loads only when the user selects it (D201, D218).
The active viewer doesn't change. It is logged (`open-behind`) with the
new page's id. A link text that arrives after the row is made
(`LinkLabel`) names the waiting pages that view opened behind with that
address, and no page that already has a title or a view, nor one another
view opened (`ui::Navigator::name_behind`).

A local page's or a Markdown page's link to a Markdown file opened
behind comes instead as the file it resolved to
(`ViewEvent::MarkdownBehind`), which the page's judge has let through by
its rule for links (`wrapper/mod.md`, `judge` and `follow_markdown`; D88):
a `file:` address no other link may hand the browser. So
`open_markdown_behind` checks it once more as an address, as
`open_markdown_here` does, and makes the same waiting lane, named by the
link's text (taken by the link's address); selected, the page opens in
the Markdown viewer, as any page with a Markdown file's address does ("A
Markdown page"), checked again as `judged` (noted with the kind of page
the link came from). A link text that arrives later names
it by the file's address, so it misses a local web page's link whose
address isn't the file's own (one through a symbolic link, say): that
lane shows its address until it loads. A Markdown page's always comes
later, by the file's address (`LinkLabel`).

A local page's link opened behind to a file that is neither Markdown
nor a table comes the same way, as the file it resolved to, where the
file must be in the page's folder or below (`ViewEvent::FileBehind`;
`wrapper::behind_in_folder`, macOS): `open_file_behind` makes its
waiting lane, as `open_behind` would (`ui::opens_behind_from`), and
notes it in `judged` as made from such a link (`ui::LinkFrom::File`), so
it is checked again as it loads (`open_page`).

```rust
impl Browser {
    fn open_markdown_behind(&mut self, id: &str, file: &str, title: &str) {
        let Ok(url) = self.user_address(file, false) else { return };
        let Some(page) = self.ui.rows.open_behind(id, &url, title) else { return };
        let from = match self.running.get(id) {
            Some(Running::Markdown(_)) => ui::LinkFrom::Markdown,
            _ => ui::LinkFrom::Page,
        };
        self.judged.insert(page.clone(), (url.clone(), from));
        testlog::event!("open-behind", { "entry": id, "url": url, "page": page, "title": title, "markdown": true });
        self.apply();
    }

    fn open_file_behind(&mut self, id: &str, file: &str, title: &str) {
        let page = self.ui.rows.page(id).map(|p| p.url.clone()).unwrap_or_default();
        if !ui::opens_behind_from(&page, file) {
            testlog::event!("navigation", { "entry": id, "url": file, "decision": "Refuse(FromPage)" });
            return;
        }
        let Some(page) = self.ui.rows.open_behind(id, file, title) else { return };
        self.judged.insert(page.clone(), (file.to_string(), ui::LinkFrom::File));
        testlog::event!("open-behind", { "entry": id, "url": file, "page": page, "title": title, "file": true });
        self.apply();
    }

    fn open_behind(&mut self, id: &str, url: &str, title: &str) {
        let page = self.ui.rows.page(id).map(|p| p.url.clone()).unwrap_or_default();
        if !ui::opens_behind_from(&page, url) {
            testlog::event!("navigation", { "entry": id, "url": url, "decision": "Refuse(FromPage)" });
            if self.focused().as_deref() == Some(id) {
                self.notify(ui::NoticeKind::Refused(ui::Refused::FromPage));
            }
            return;
        }
        let Some(page) = self.ui.rows.open_behind(id, url, title) else { return };
        testlog::event!("open-behind", { "entry": id, "url": url, "page": page, "title": title });
        self.apply();
    }

    fn name_unvisited(&mut self, id: &str, url: &str, title: &str) {
        let running = &self.running;
        if self.ui.rows.name_behind(id, url, title, |page| running.contains_key(page)) {
            self.push_pane();
        }
    }
}
```

## The Develop menu

The Develop menu (D289) is in the menus only while Show Develop menu is
on, and its inspector items apply to a web page only (`ui::Ui::menu_items`,
D220): never to the launcher, a terminal, a Markdown page, a page's
source, a grid or an error page, so `act` never runs them there. What
they act on is the focused page's content view.

**Developer extras.** The engine's inspector is part of a content view
only while its developer extras are on, and every view is built with them
off (`tests/no_devtools.rs`). `set_develop` switches them on every
running web page's view as Show Develop menu turns on, and off as it
turns off (`wrapper::set_developer_extras`), and `Maker` switches them on
for each new content view made while it is on (`content_view`, a new
page's included); a view made while it is off is never touched, so on
the Mac the private switch (D293) is never used by someone who never
turns Develop on: so while Develop is on, a web page's right-click menu
has the engine's Inspect Element, and no view of the browser's own ever
does. It is logged as `developer-extras`, with the setting and the
number of views switched. An inspector already open stays open as
Develop turns off, as Safari's does when its Develop menu is hidden
(seen on Linux in the `inspector` scenario; unchecked on a Mac).
Turning Develop off also undoes what only its items could undo: caches
are turned back on if Disable Caches had them off, and every page that
had a User Agent chosen is at Default again (its view's agent the
platform's own, from its next load; the page isn't reloaded), logged as
`agents-reset` with how many pages; nothing of either is left for a
menu that is no longer there to show.

**Show Web Inspector** and **Show JavaScript Console** open the engine's
inspector for the page (`inspect`, `wrapper::show_inspector`): on the
Mac Console opens it at its console where the inspector answers
`showConsole`, and as it is otherwise (D293); WebKitGTK can't open a
chosen tab, so on Linux Console opens it as it is (D294). A known limit
(unchecked): the inspector's console runs in a world the user picks,
and if it lists Mako's isolated worlds (the anchoring script's, D127),
the user can reach their two handlers (`makoGuard`, `makoBackground`)
from it: the user's own power over their own browser; no Mako page's
channel is opened to the page.

**Show Page Source** opens the page's source in a new lane (D294,
Chrome's and Epiphany's form): `ask_source` asks the engine for the
main resource's bytes (`wrapper::page_source`), at most `MAX_BYTES` (4
MiB, the viewer's limit, counted in bytes before anything is copied or
decoded), which come back as the page's `ViewEvent::Source`; `source_read` keeps them, as text, under a
new address of the run's own (`markdown::source_page`, the first number
not held), and opens it in a new lane, placed and selected as New
places one (`open_lane`'s way), titled "Source of" and the page's title
or, with none, its address, as they were when the source was asked
for (the bytes are that page's, whatever the page has done since). The
text is the bytes as the server sent
them, read as UTF-8, not the page as its scripts have changed it: a
page in another character set shows its bytes past ASCII garbled, each
bad byte as U+FFFD (its declared charset isn't read). It is logged as `page-source`, with the new
address, the bytes' length and the text's first 256 characters (read
only where the test log is on). Where no source comes, nothing opens
and a notice says why (`ui::NoticeKind::SourceNotShown`): a page still
loading isn't asked (`wrapper::is_loading`; the engine gives a resource's
data only once it has all of it, so a document that never finishes
would never answer), and a page the engine has no source for, or whose
source is over the limit, is told so. Logged as `page-source` with no
address and why.

The lane is a web page in the navigator, whose address opens nothing
but its source, and only this run (`markdown::made_this_run`): it isn't
saved, recorded, starred or reopened, the request policy refuses the
address to every navigation, and its text is dropped when no page holds
the address any more (`prune_docs`). `open_source` shows it in the
Markdown viewer's view (`wrapper::build_markdown_view`), the safest view
the browser has for text it didn't write: it runs no script, has no
message bridge, keeps no data and loads nothing but its own page, which
is the source escaped whole into one `pre` (`markdown::Reach::source`).
The view is given the content rules as a Markdown page's is, though it
loads nothing they would judge.

**Empty Caches** (D295) clears the disk and memory caches of every
store: the saved store trusted pages share, as Clear Browsing Data…'s
cache choice clears it (`clear_web_data`, "Clearing what trusted mode
keeps"), and each running view's own (`wrapper::clear_view_caches`): a
web page's (an untrusted page's store is its view's, D46), a Markdown
page's preview's and a page's source's, each incognito. A page with no
running view has no store to clear. What WebKit hasn't yet written to
the saved store's disk cache when it clears isn't cleared (a known
limit of WebKit's, `linux.md`, "Caches"). It is logged as `caches-emptied` once every
store has answered, with how many and whether all went well.

**Disable Caches** (D295) is for the whole browser until quit (or
until Develop turns off, above), never
saved: `disable_caches` keeps it (the UI's `caches_off`, which the menus'
mark shows, and `Maker`'s `caches_off`) and sets it: on Linux one
setting for the whole engine, which every view follows, those made later
included (`wrapper::set_caches_disabled`; `linux.md`, "Caches"); on the
Mac, where it is each page's own, on every running web page
(`wrapper::set_view_caches_disabled`, a private call, D293's exception
as widened by the Human's ruling of 2026-12-25; `macos.md`, "Caches"),
on each web page made while caches are off (`content_view`), and on a
new page's view adopted after the setting changed (`take_born`). Since
only the Develop menu turns caches off, a page made while caching is on
is never touched. Logged as `caches-disabled`, with the setting. Where
the platform can't do it (on a macOS without the private call), the
item is greyed (the UI's `caches_available`, from
`wrapper::can_disable_caches`).

**User Agent** (D295) is per page, until quit (or until Develop turns
off, above), never saved: choosing
one sets the active web page's (`choose_agent`: the UI's `agents`, by
page id, which the menus' radio mark shows; Default is kept as no
entry), gives its view the string (`viewer::agent_string`, Default the
platform's own; `wrapper::set_user_agent`) and reloads it, as Reload
does (`user_load`), so the page
and its requests say it at once. A page's view built again (a trust
flip ends every web page) is given the page's choice before it loads
(`open_page`); a page whose view opens as anything but a web page (it
went to a Markdown file, say) loses its choice (`open`), and a closed
page's goes with it (`prune_docs`). Every other page, and a new one, a
page's new page included, is at Default. The items act on a web page
only, as the inspector items do (`ui::Command::for_web_pages`), and the
menus are told their state again after every choice, acted on or not,
so the Mac's check items (which toggle their own mark as chosen) show
the state. Logged as `user-agent`, with the page and the
agent's command name.

```rust
struct PageSource {
    title: String,
    text: std::sync::Arc<str>,
}

impl Browser {
    fn set_develop(&mut self, on: bool) {
        self.maker.develop.set(on);
        let mut switched = 0;
        for running in self.running.values() {
            if let Running::Page(p) = running {
                wrapper::set_developer_extras(&p.view, on);
                switched += 1;
            }
        }
        testlog::event!("developer-extras", { "on": on, "views": switched });
        if on {
            return;
        }
        if self.ui.caches_off {
            self.disable_caches(false);
        }
        let chosen: Vec<String> = std::mem::take(&mut self.ui.agents).into_keys().collect();
        for id in &chosen {
            if let Some(Running::Page(p)) = self.running.get(id) {
                wrapper::set_user_agent(&p.view, None);
            }
        }
        testlog::event!("agents-reset", { "pages": chosen.len() });
        self.show_menus();
    }

    fn focused_web_page(&self) -> Option<(String, &PageView)> {
        let id = self.focused()?;
        match self.running.get(&id) {
            Some(Running::Page(p)) => Some((id, p)),
            _ => None,
        }
    }

    fn inspect(&self, console: bool) {
        let Some((id, p)) = self.focused_web_page() else { return };
        testlog::event!("inspect", { "entry": id, "console": console });
        wrapper::show_inspector(&p.view, console);
    }

    fn ask_source(&mut self) {
        let Some((id, p)) = self.focused_web_page() else { return };
        testlog::event!("page-source-asked", { "entry": id });
        let name = match self.ui.rows.page(&id) {
            Some(page) if !page.title.is_empty() => page.title.clone(),
            Some(page) => page.url.clone(),
            None => return,
        };
        if wrapper::is_loading(&p.view) {
            return self.source_read(&id, &name, Err(ui::SourceMissing::Loading));
        }
        let to = wrapper::ViewSender::new(&id, p.gen, self.proxy.clone());
        wrapper::page_source(&p.view, viewer::markdown::MAX_BYTES, move |bytes| to.send(ViewEvent::Source { name, bytes }));
    }

    fn source_read(&mut self, id: &str, name: &str, bytes: Result<Vec<u8>, ui::SourceMissing>) {
        let bytes = match bytes {
            Ok(bytes) => bytes,
            Err(why) => {
                testlog::event!("page-source", { "entry": id, "url": null, "missing": format!("{why:?}") });
                self.notify(ui::NoticeKind::SourceNotShown(why));
                return;
            }
        };
        if self.ui.rows.page(id).is_none() {
            return;
        }
        let held = |url: &String| self.sources.contains_key(url) || self.ui.rows.rows().iter().flat_map(|r| &r.pages).any(|p| p.url == *url);
        let url = (self.sources.len() as u64 + 1..).map(viewer::markdown::source_page).find(|u| !held(u)).expect("a number not taken");
        let title = format!("Source of {name}");
        let text: std::sync::Arc<str> = String::from_utf8_lossy(&bytes).into();
        testlog::event!("page-source", { "entry": id, "url": url, "bytes": bytes.len(), "head": text.chars().take(256).collect::<String>() });
        self.sources.insert(url.clone(), PageSource { title: title.clone(), text });
        self.ui.rows.set_tab(ui::Tab::Open);
        let lane = self.ui.rows.new_launcher();
        self.ui.rows.fill(&lane, std::slice::from_ref(&url));
        self.ui.rows.set_title(&lane, &title);
        self.apply();
    }

    fn empty_caches(&self) {
        use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
        use std::sync::Arc;
        let views: Vec<&WebView> = self
            .running
            .values()
            .filter_map(|r| match r {
                Running::Page(p) => Some(&p.view),
                Running::Markdown(m) => m.preview.as_ref().map(|p| &p.view),
                Running::Source(s) => Some(&s.view),
                Running::Table(_) | Running::Launcher(_) | Running::Terminal(_) => None,
            })
            .collect();
        let stores = views.len() + 1;
        let (left, ok) = (Arc::new(AtomicUsize::new(stores)), Arc::new(AtomicBool::new(true)));
        let answered = move |r: Result<(), String>| {
            if let Err(e) = &r {
                eprintln!("a cache couldn't be emptied: {e}");
                ok.store(false, Ordering::SeqCst);
            }
            if left.fetch_sub(1, Ordering::SeqCst) == 1 {
                testlog::event!("caches-emptied", { "stores": stores, "ok": ok.load(Ordering::SeqCst) });
            }
        };
        for view in views {
            wrapper::clear_view_caches(view, answered.clone());
        }
        self.maker.saved.clear(wrapper::WebData::Cache, answered);
    }

    fn disable_caches(&mut self, off: bool) {
        self.ui.caches_off = off;
        self.maker.caches_off.set(off);
        wrapper::set_caches_disabled(off);
        for running in self.running.values() {
            if let Running::Page(p) = running {
                wrapper::set_view_caches_disabled(&p.view, off);
            }
        }
        testlog::event!("caches-disabled", { "off": off });
        self.show_menus();
    }

    fn choose_agent(&mut self, agent: ui::UserAgent) {
        let Some((id, p)) = self.focused_web_page() else { return self.show_menus() };
        wrapper::set_user_agent(&p.view, viewer::agent_string(agent));
        testlog::event!("user-agent", { "entry": id, "agent": ui::Command::UserAgent(agent).name() });
        if agent == ui::UserAgent::Default {
            self.ui.agents.remove(&id);
        } else {
            self.ui.agents.insert(id, agent);
        }
        self.user_load(WebView::reload);
        self.show_menus();
    }

    fn open_source(&mut self, id: &str, gen: u64, to: &wrapper::ViewSender, url: &str) -> bool {
        let Some(source) = self.sources.get(url) else { return false };
        let reach = viewer::markdown::Reach::source(&source.title, source.text.clone());
        let reader = wrapper::MarkdownReader::new();
        let moved = ui::Refused::MarkdownLink(ui::LinkWhy::Moved);
        let (view, _serving) = match wrapper::build_markdown_view(&self.container, to, reach.clone(), moved, &reader) {
            Ok(v) => v,
            Err(e) => {
                open_failed(id, "source view failed", e);
                return false;
            }
        };
        let own = match wrapper::rule_store(&view) {
            Ok(own) => own,
            Err(e) => {
                open_failed(id, "content rules failed to apply", e);
                return false;
            }
        };
        self.maker.rules.add_to(&own);
        let store = self.maker.store_for(own, None);
        self.maker.governing.borrow_mut().insert(id.to_string(), Rc::downgrade(&store));
        if let Err(e) = wrapper::load_url(&view, reach.page()) {
            open_failed(id, "source page failed to load", e);
            return false;
        }
        self.running.insert(id.to_string(), Running::Source(SourceView { gen, view, _store: store, _reader: reader }));
        testlog::event!("entry-opened", { "entry": id, "kind": "source", "url": url });
        true
    }
}
```

## Find, zoom and printing

Find in page, zoom and printing are WebKit's own (D139), on the focused
web page: a page's view with an address shown, not its error page
(`find_page`). For a terminal, the launcher, an error page or nothing
shown they do nothing, and their menu items are greyed
(`ui::Ui::menu_items`).

**Zoom** steps the page's level (`ui::Ui::zoom`) and sets it on the
page's view with the engine's page zoom, wry's `zoom` (WebKitGTK's
`webkit_web_view_set_zoom_level`, WKWebView's `pageZoom`), which zooms
the page's layout, not only its text, as browsers do. Each page has its
own level; a view built for a page (a new page, a relaunch, a trust flip
rebuilding it, D154) is set to the page's level (`set_zoom`, logged as
`view-zoom`), so a page keeps it while it lives; a new page's is the
Default zoom setting's (D180, `ui::Ui::set_settings`). The level is the
page's, saved with it (`save`), so a relaunch builds the view at it. The menus follow (Actual Size applies once
zoomed). Logged as `zoom` with the level set.

**Print** runs the engine's print operation with the system's dialog
(`wrapper::print`), which prints the page as the engine lays it out for
paper.

```rust
impl Browser {
    fn find_page(&self) -> Option<(String, &PageView)> {
        if self.shows_refusal() {
            return None;
        }
        let id = self.focused()?;
        let view = self.focused_view()?;
        Some((id, view))
    }

    fn set_zoom(&self, id: &str, view: &WebView) {
        let level = self.ui.zoom_of(id);
        let _ = view.zoom(level);
        testlog::event!("view-zoom", { "entry": id, "level": level });
    }

    fn zoom(&mut self, command: ui::Command) {
        let Some((id, _)) = self.find_page() else { return };
        let Some(level) = self.ui.zoom(&id, command) else { return };
        if let Some((_, page)) = self.find_page() {
            let _ = page.view.zoom(level);
        }
        testlog::event!("zoom", { "entry": id, "level": level });
        self.save();
        self.show_menus();
    }
}
```

**Find** opens the find bar for the focused page's view (`ui::FindBar`,
D139), over the page's top right, and gives it the keyboard, its text
selected (`window.mako.focus`, in `assets/chrome/find.html`), so what
the user types replaces it; only Find selects it, and an arrangement
that gives the bar the keyboard again leaves the field as it is (review
round 1, D). It closes the popup, which would hold the
keyboard. The text of the last search is kept, and searched again in
the page as the bar opens, as in Chrome. Every change of the field's
text is a search (the bar's `search`), as the user types
(`wrapper::Finder::search`); an empty field ends the find,
its highlights with it. **Find next** and **previous** (their keys, the
bar's Return and Shift+Return, its buttons) ask the engine for the next
or the previous match, wrapping round; with the bar closed they open it,
as Find does.
**Use selection for find** reads the page's selected text from the
engine (`wrapper::selected_text`) and makes it the text to find, as
Safari's ⌘E does; if the bar is open for the page, it is searched.

The engine answers each search and each move: found or not, and on
Linux how many matches, each answer naming what it answers
(`ui::FindAnswer`, through the view's `Found`). The bar's state takes
them (`ui::FindState`), and only them: what the bar says, "3 matches",
is what the engine said, never ahead of it; it doesn't say which match
the page shows, which neither engine tells (review round 1, A). The bar is
sent its state as each answer comes (`push_find`, logged as `find`),
which sets its field only when the text came from elsewhere than the
field (`fill`: Use Selection for Find, the bar's page new; `ui::FindView`). An
answer from a page the bar isn't open for (closed since, or another
page) changes nothing.

**Escape** in the bar, or its Close, closes it (`close_find`): the
engine ends the page's find, which takes its highlights off the page
(`wrapper::Finder::end`, logged as `find-cleared`), and the keyboard goes
back to the page. The find bar also closes when it no longer has the
view it was opened on to find in (`follow_find`, at every arrangement):
the active viewer is another page or row, its page closed, or its page's
view replaced (a flip of the trust switch, a relaunch: the find was the
old view's, and the new one is loading the page anew; review round 1,
F), or an error page shown in its page's place, which would leave its
searches going to the page hidden under it (G). Full screen hides it, as
it hides the navigation bar and the pane (B). A press elsewhere (a page,
the pane, a divider, the navigation bar, Open address) leaves the find
bar open but takes the keyboard from it, so an arrangement doesn't give
it back; a press in the find bar gives it back (`AppEvent::FindPressed`),
and closes the popup, as a press in a page does (H).

```rust
impl Browser {
    fn find_or_print(&mut self, command: ui::Command) {
        use ui::Command as C;
        let Some((id, page)) = self.find_page() else { return };
        match command {
            C::Print => return wrapper::print(&page.view, &id),
            C::UseSelectionForFind => return page.finder.selected_text(&page.view),
            _ => {}
        }
        let open = self.ui.find.page() == Some(id.as_str());
        match command {
            C::Find => self.open_find(&id),
            C::FindNext | C::FindPrevious if !open => self.open_find(&id),
            _ => self.find_step(command == C::FindNext),
        }
    }

    fn open_find(&mut self, id: &str) {
        let Some(gen) = self.running.get(id).map(Running::gen) else { return };
        self.ui.find.open(id, gen);
        self.close_panels(Handover::Kept);
        self.arrange();
        let _ = self.finder.evaluate_script("window.mako && window.mako.focus();");
        let text = self.ui.find.state.text().to_string();
        self.search(&text, false);
    }

    fn focus_find(&self) {
        wrapper::focus(&self.finder);
        testlog::event!("find-focus", {});
    }

    fn search(&mut self, text: &str, fill: bool) {
        self.ui.find.state.search(text);
        if let Some(page) = self.find_view() {
            if text.is_empty() {
                page.finder.end(&page.view);
            } else {
                page.finder.search(&page.view, text);
            }
        }
        self.push_find(fill);
    }

    fn find_step(&mut self, forward: bool) {
        if self.ui.find.state.text().is_empty() {
            return;
        }
        if let Some(page) = self.find_view() {
            page.finder.step(&page.view, self.ui.find.state.text(), forward);
        }
    }

    fn find_view(&self) -> Option<&PageView> {
        match self.running.get(self.ui.find.page()?)? {
            Running::Page(p) => Some(p),
            _ => None,
        }
    }

    fn handle_find(&mut self, message: ui::FindMessage) {
        testlog::event!("find-message", { "message": format!("{message:?}") });
        match message {
            ui::FindMessage::Ready {} => self.push_find(true),
            ui::FindMessage::Search { text } => self.search(&text, false),
            ui::FindMessage::Next {} => self.find_step(true),
            ui::FindMessage::Previous {} => self.find_step(false),
            ui::FindMessage::Close {} => self.close_find(),
        }
    }

    fn found(&mut self, id: &str, answer: ui::FindAnswer) {
        if self.ui.find.page() != Some(id) {
            return;
        }
        self.ui.find.state.answer(answer);
        self.push_find(false);
    }

    fn use_selection(&mut self, id: &str, text: &str) {
        if text.is_empty() {
            return;
        }
        if self.ui.find.page() == Some(id) {
            self.search(text, true);
        } else {
            self.ui.find.state.search(text);
            self.push_find(true);
        }
    }

    fn close_find(&mut self) {
        let Some(page) = self.ui.find.close() else { return };
        self.end_find(&page);
        self.arrange();
        self.push_find(false);
    }

    fn follow_find(&mut self) {
        let view = self.ui.find.page().and_then(|p| match self.running.get(p) {
            Some(Running::Page(v)) if !self.refusals.contains_key(p) => Some(v.gen),
            _ => None,
        });
        let page = match view {
            Some(gen) if Some(gen) == self.ui.find.view() => self.ui.follow_find(),
            _ => self.ui.find.close(),
        };
        if let Some(page) = page {
            self.end_find(&page);
            self.push_find(false);
        }
    }

    fn end_find(&self, id: &str) {
        if let Some(Running::Page(p)) = self.running.get(id) {
            p.finder.end(&p.view);
        }
        testlog::event!("find-cleared", { "entry": id });
    }

    fn push_find(&self, fill: bool) {
        let view = self.ui.find.state.view(fill);
        testlog::event!("find", { "open": self.ui.find.page().is_some(), "entry": self.ui.find.page(), "text": view.text, "status": view.status, "fill": fill });
        let json = serde_json::to_string(&view).expect("the find bar's state is strings and a flag");
        let _ = self.finder.evaluate_script(&format!("window.mako && window.mako.find({json});"));
    }
}
```

A page's finder sends the engine's answers, and the page's selected text,
with the view's key, so an answer from a view since replaced is dropped
as any of its events is.

```rust
fn finder(view: &WebView, to: &wrapper::ViewSender) -> wrapper::Finder {
    let (found, selected) = (to.clone(), to.clone());
    wrapper::Finder::new(
        view,
        move |f| found.send(ViewEvent::Found(f)),
        move |text| selected.send(ViewEvent::Selection(text)),
    )
}
```

## The settings

The settings (D180) are a window of their own, as Safari's (D198, as the
Human amended it on 2026-11-25, in place of the panel from the bar it
was): the Settings window (`settings_window`, a `wrapper::ViewWindow`),
opened hidden at launch (`open_settings_window`), holding one view of our
own that fills it (`settings_view`, `wrapper::build_settings`,
`assets/chrome/settings.html`), a trusted page served and confined as
every other of ours ("Trusted views", `wrapper/mod.md`). The bar is the
same on both systems, and its ☰ button works as each system expects (the
Human, 2026-11-24 and 2026-11-25; `ui::MenuButton`): on the Mac, whose
menus are the menu bar's, ☰ is Settings, and opens the window; on Linux
it opens the ☰ menu, whose Settings… opens it. Settings… (⌘, in the
Mac's Mako menu; Ctrl+, on Linux; and Linux's ☰ menu's item) opens the
same window (`open_settings`), so there is one Settings. There is one
window, never two: opening it while it is open brings it to the front
and gives it the keyboard, as Safari's Settings… does.

The window is as the platforms and Safari have theirs, kept simple:

- **Its title** is Settings, with no heading inside, and **its size** is
  its row of tabs (General, Trust) and the taller of their panels
  (`ui::settings_size`), so choosing a tab never resizes it; which tab
  is shown is its page's alone, kept while it is open, and it opens at
  General. It can't be resized, zoomed or
  minimized. Safari's Settings can't be resized or zoomed; minimizing is
  left out too, so it can't be lost to the Dock while Settings… only
  brings it to the front (`show` still brings a minimized one back).
- **Where it opens**: the first time, in the middle of the browser's
  window, and from then on where it was when it last closed
  (`settings_at`), for the run, each put on a screen there is now
  (`ui::settings_frame`, in logical pixels; the current screens,
  `screens`). It is placed before it is shown, so it never appears
  elsewhere first (`ViewWindow::show`). On Linux it is transient for
  the browser's window, so a window manager may place it itself, as it
  does a GNOME app's preferences window. A restart forgets its place. Safari keeps its Settings window's place over a restart; that is
  one more thing saved, left out as the simpler choice (the Agent's,
  flagged).
- **Closing it**: its close button, and the keys each system's own
  windows close on (`ui::closes_settings`): Escape and Ctrl+W on Linux,
  as GNOME's preferences windows; ⌘W on the Mac, which comes from the
  menu bar as Close row while Settings or its sheet is key (`command`,
  `ui::settings_route`, its item enabled then, `ui::with_settings_key`),
  and not Escape, as Safari's Settings. Closing hides it: its page
  lives on, as the panel's did, so it is current when it opens again;
  and the browser's window is given the keyboard back
  (`Window::set_focus`), where it was. A window manager would give it
  back anyway; with none, as under the tests' Xvfb, nothing else does.
- **The browser's window** loses the keyboard to it as to any other
  window: the popup and the suggestion list close then (`close_panels`,
  "The event loop"), and the keyboard stays with Settings; and closing
  that window or quitting ends the browser, and the Settings window
  with it.

Settings changes apply live, each as it is made (below).

```rust
fn open_settings_window(event_loop: &EventLoop<AppEvent>, parent: &Window) -> wrapper::ViewWindow {
    let (width, height) = ui::settings_size(ui::SYSTEM);
    let builder = WindowBuilder::new()
        .with_title("Settings")
        .with_inner_size(LogicalSize::new(f64::from(width), f64::from(height)))
        .with_resizable(false)
        .with_maximizable(false)
        .with_minimizable(false)
        .with_visible(false);
    wrapper::ViewWindow::new(event_loop, builder, parent)
}
```

`open_settings` shows the window and gives it, and its page, the
keyboard (`ViewWindow::show`, which also brings it to the front, placed
as above if it was closed, logged as `settings-place`). It tells the
page the tab to show when a notice's Settings opened it (`tab` in
`ui::SettingsState`, kept until the page is ready by
`ui::SettingsTabAsk`); from the menu or ☰ it names none. The Settings
window's outer size is never read on Linux before it has been on the
display (`settings_shown`): tao 0.37 seeds a window's outer size from
its position (`root_origin`) until GTK first reports its frame, so an
unshown window's is a position, not a size; its rows' size stands in,
which under no window manager is its outer size too, and with one
leaves out only the title bar. On the Mac AppKit knows a hidden
window's frame, so it is read. And the browser's window's outer size
is its inner one where tao has none: on Linux tao reads it from GDK's
frame extents, which are empty with no window manager (seen under
Xvfb: 0 by 0, which centred Settings on the browser's corner); `close_settings` hides it. Each is logged as
`settings-window`, with whether it is open (and on opening, whether it
was), and the page is sent its state (`push_settings`), so it puts back
a half-typed Home address or Shell as it closes; the menus follow, for Close
row's item (`show_menus`). As it opens (not when it is open already)
the installed monospace families are listed again for its Font list
(`wrapper::monospace_families`, `ui::font_families`), so a font
installed while the browser runs is offered at the next opening; the
list is asked for then and not at launch, which never needs it. Its own window events
(`settings_window_event`): its close button closes it, unless its folder
chooser is up (`ui::settings_window_close`), and its gaining
or losing the keyboard is kept (`keys`) and logged
(`settings-window-focused`), and the menus follow, for Close row's item.

```rust
impl Browser {
    fn open_settings(&mut self, tab: Option<ui::SettingsTab>) {
        let was = std::mem::replace(&mut self.settings_open, true);
        let at = (!was).then(|| {
            let (main, own) = (&self.window, self.settings_window.window());
            let corner = main.outer_position().map(|p| p.to_logical::<i32>(main.scale_factor())).unwrap_or_default();
            let outer = main.outer_size();
            let outer: LogicalSize<u32> = if outer.width > 0 && outer.height > 0 { outer } else { main.inner_size() }.to_logical(main.scale_factor());
            let (width, height) = (outer.width, outer.height);
            let size = if self.settings_shown || ui::SYSTEM == ui::System::Mac {
                let own: LogicalSize<u32> = own.outer_size().to_logical(own.scale_factor());
                (own.width, own.height)
            } else {
                ui::settings_size(ui::SYSTEM)
            };
            let frame = ui::Frame { x: corner.x, y: corner.y, width, height };
            let screens = screens(main.primary_monitor(), main.available_monitors());
            let f = ui::settings_frame(self.settings_at, frame, size, &screens);
            testlog::event!("settings-place", { "main": [frame.x, frame.y, frame.width, frame.height], "size": [size.0, size.1], "at": [f.x, f.y] });
            LogicalPosition::new(f.x, f.y)
        });
        if !was {
            self.settings_notice = Default::default();
            self.terminal_fonts = ui::font_families(wrapper::monospace_families());
        }
        self.settings_window.show(at);
        self.settings_shown = true;
        wrapper::focus(&self.settings_view);
        testlog::event!("settings-window", { "open": true, "was": was, "at": at.map(|p| [p.x, p.y]) });
        let tab = self.settings_tab.open(tab);
        self.push_settings_at(tab);
        self.show_menus();
    }

    fn close_settings(&mut self) {
        if ui::settings_window_close(self.keys) == ui::SettingsRoute::Ignore {
            return;
        }
        if !std::mem::replace(&mut self.settings_open, false) {
            return;
        }
        let window = self.settings_window.window();
        self.settings_at = window.outer_position().ok().map(|p| {
            let p = p.to_logical::<i32>(window.scale_factor());
            ui::Frame { x: p.x, y: p.y, width: 0, height: 0 }
        });
        window.set_visible(false);
        self.keys.apply(ui::KeyEvent::Settings(false));
        self.window.set_focus();
        testlog::event!("settings-window", { "open": false });
        self.settings_tab.close();
        self.push_settings();
        self.show_menus();
    }

    fn settings_window_event(&mut self, event: WindowEvent<'_>) {
        match event {
            WindowEvent::CloseRequested => self.close_settings(),
            WindowEvent::Focused(focused) => {
                testlog::event!("settings-window-focused", { "focused": focused });
                self.keys.apply(ui::KeyEvent::Settings(focused));
                self.show_menus();
            }
            _ => {}
        }
    }
}
```

What the window's page sends (`ui::SettingsMessage`) is logged as
`settings-message`. A key comes first:

- **Key** (Escape, or W with its modifiers): closes the window if it is
  one the system's windows close on (`ui::closes_settings`) and the
  folder chooser is not up, and is otherwise nothing to Rust (on the
  Mac, Escape only puts back a half-typed Home address, which the page
  does itself).

Every other message is the user setting something there, so the
window's notice goes first (`settings_notice`: why the last thing the
user set there was refused, with the setting it is about; none until
then, and none again each time the window opens), and the page is sent
its state after (`push_settings`):

- **Ready**: logged (`settings-ready`), and in a test-hooks build
  recorded, the first time with the test hooks' navigation (`ready_once`);
  the state sent then names the tab a notice's Settings asked for before
  the page was ready, if the window is still open (`ui::SettingsTabAsk`).
- **Home**: the address typed, checked as the address field checks a
  typed one (`ui::home_setting`): taken if valid, as the field writes it,
  and empty for the launcher; refused with the field's own reason
  otherwise, the old value kept and nothing saved (D169).
- **Zoom**: the default zoom, one of the levels (the parser refused any
  other), for new pages (`ui::Ui::set_settings`).
- **Appearance**: light, dark or the system's (`change_settings`, which
  applies it).
- **Option as Meta**: on or off.
- **Shell**: the path typed, checked by the one rule a terminal
  starts by (`settings_shell`: a full path with no control character,
  `ui::shell_setting`, to a program this account can run,
  `viewer::runnable_shell`), and taken, or refused with why,
  the path quoted the same way in each (`This can't be the shell:
  "/bin/fsh" isn't there.`, `"zsh" is not a full path`), the old value kept and
  nothing saved, as a Home address is. Blank is taken: the account's
  shell. It applies to new terminals.
- **Font** and **Font size**: a family (checked as the file's is,
  `ui::font_family_setting`; the page offers only the installed ones)
  or a size (the parser refused any other); every terminal running is
  told (`change_settings`).
- **Choose…**: the system's folder chooser (`choose_downloads`).
- **Check for updates now**: the block lists' updater asks about both
  lists at once, as a trigger asks about the lists that are due, but
  whatever their expiry (`check_lists_now`), as browsers' "check now"
  does. Logged as the updater's round is (`blocklist-update`), with the
  trigger `settings`. While a round is under way it asks nothing more
  (D153), and the window says a check is under way until it ends.
- **Trust**: a member of the trust switch linked to it or fixed
  (`change_settings`, which applies it).
- **At launch**: whether the switch starts trusted after a restart
  (`change_settings`, which saves it; the next launch applies it).

A setting-missing notice's answer comes here too, as the window's own
**Trust** or **At launch** message (`handle_settings`, "The notices"),
so it is handled as the window's is: logged as `settings-message`, the
window's notice cleared (`settings_notice`), and a held drag ended.

A message that ended a held drag applies what the drag left shown after
it is handled (`apply_for`), unless the change it made ended every web
page (`change_settings` says whether it did): that applied already, and
built each page once.

```rust
impl Browser {
    fn handle_settings(&mut self, message: ui::SettingsMessage) {
        use ui::SettingsMessage as M;
        testlog::event!("settings-message", { "message": format!("{message:?}") });
        if !matches!(message, M::Key { .. }) {
            self.settings_notice = Default::default();
        }
        let drag_ended = !matches!(message, M::Key { .. } | M::Ready {}) && self.ui.end_drag_here();
        if drag_ended {
            testlog::event!("drag-ended-here", { "cause": "elsewhere" });
        }
        let mut tab = None;
        let applied = match message {
            M::Key { key, ctrl, shift, alt, meta } => {
                if ui::closes_settings(ui::SYSTEM, key.chord(ctrl, shift, alt, meta)) {
                    self.close_settings();
                }
                return;
            }
            M::Ready {} => {
                #[cfg(feature = "test-hooks")]
                ready_once(&mut self.settings_ready, &self.settings_view);
                testlog::event!("settings-ready", {});
                tab = self.settings_tab.ready();
                false
            }
            M::Home { address } => match ui::home_setting(&address, wrapper::LOADS_FOLDERS) {
                Ok(home) => self.change_settings(ui::Settings { home, ..self.ui.settings.clone() }),
                Err(why) => {
                    self.settings_notice = ("home".to_string(), why.reason().to_string());
                    false
                }
            },
            M::Zoom { level } => self.change_settings(ui::Settings { zoom: level, ..self.ui.settings.clone() }),
            M::Appearance { appearance } => self.change_settings(ui::Settings { appearance, ..self.ui.settings.clone() }),
            M::OptionAsMeta { on } => self.change_settings(ui::Settings { option_as_meta: on, ..self.ui.settings.clone() }),
            M::Develop { on } => self.change_settings(ui::Settings { develop: on, ..self.ui.settings.clone() }),
            M::Shell { path } => match settings_shell(&path) {
                Ok(shell) => self.change_settings(ui::Settings { shell: shell.unwrap_or_default(), ..self.ui.settings.clone() }),
                Err(why) => {
                    self.settings_notice = ("shell".to_string(), format!("This can't be the shell: {path:?} {why}."));
                    false
                }
            },
            M::TerminalFont { family } => match ui::font_family_setting(&family) {
                Ok(terminal_font) => self.change_settings(ui::Settings { terminal_font, ..self.ui.settings.clone() }),
                Err(_) => false,
            },
            M::TerminalFontSize { size } => {
                self.change_settings(ui::Settings { terminal_font_size: size, ..self.ui.settings.clone() })
            }
            M::ChooseDownloads {} => {
                self.choose_downloads();
                false
            }
            M::CheckLists {} => {
                self.check_lists_now();
                false
            }
            M::Trust { member, link } => {
                let mut ask = self.ui.settings.ask.clone();
                ask.retain(|&m| m != ui::Missing::Member(member));
                self.change_settings(ui::Settings { trust: self.ui.settings.trust.with(member, link), ask, ..self.ui.settings.clone() })
            }
            M::TrustAtLaunch { value } => {
                // Set by the user: the launch's unread value is settled, so
                // its notice's condition ends ("The notices").
                self.ui.launch_unread = false;
                let mut ask = self.ui.settings.ask.clone();
                ask.retain(|&m| m != ui::Missing::TrustAtLaunch);
                self.change_settings(ui::Settings { trust_at_launch: value, ask, ..self.ui.settings.clone() })
            }
        };
        // A change that ended every web page applied already (`end_web_pages`),
        // building what the drag left shown; applying again would only retry a
        // view that couldn't be built, which its notice leaves to the
        // user (select its lane).
        if drag_ended && !applied {
            self.apply_for(false);
        }
        self.push_settings_at(tab);
    }

    fn check_lists_now(&mut self) {
        let all: Vec<usize> = (0..LIST_NAMES.len()).collect();
        let asked = if self.fetch_lists(&all) { LIST_NAMES.to_vec() } else { Vec::new() };
        testlog::event!("blocklist-update", { "trigger": "settings", "due": LIST_NAMES, "asked": asked });
    }
}
```

`change_settings` takes a change: the UI holds it (a new default zoom for
new pages only, `ui::Ui::set_settings`), the download hooks are given a
new folder (`wrapper::set_downloads_folder`), the platform a new
appearance (`wrapper::set_appearance`, logged as `appearance`, with
whether it is dark now: every page of ours and the windows follow it
live, "The settings" in `ui.md`), the terminals are told a new
Option key, and a new font or size (`tell_terminal_font`), and the file is written (`ui::SettingsFile::save`, logged as
`settings-saved`, or `settings-save-failed` with the pane told once, as a
failed save of the navigator is). The bar and the menus follow, since
Home and Actual Size depend on the settings, and the Develop menu is in
the menus only while Show Develop menu is on (`push_bar`). It returns
whether it ended the web pages (below), which applied what is shown.

A change of the trust switch's members is given to `Maker` (`links`) and
logged (`trust-links`, each member's setting and whether it is looser
now). The history's applies from the next visit. Blocking and site data
are each given to a web page's view once, as it is made (D154), so a
change that alters what a view made now takes, with the switch as it is
(`ui::TrustLinks::views_differ`), ends every web page as a flip does
(`end_web_pages`), after the file is written: the pages on screen load
again in views made with the new settings, and every other row waits
unloaded until it is selected. A change that alters nothing for the
switch as it is (fixing site data at its safer form while untrusted)
ends nothing, and takes effect at the next flip; so does a change of
blocking while no lists are installed (the first launch before they
are), since no view has any to take or lose. So every living web
view always has the forms a view made now would get, which
`refresh_blocking` and the shared stores rely on. The Settings window
says so beside the members.

```rust
impl Browser {
    fn change_settings(&mut self, new: ui::Settings) -> bool {
        let was = self.ui.settings.clone();
        self.ui.set_settings(new);
        let trust = self.ui.settings.trust;
        let ends = was.trust.views_differ(&trust, self.maker.trusted.get(), self.maker.lists.borrow().is_some());
        if trust != was.trust {
            self.maker.links.set(trust);
            testlog::event!("trust-links", { "members": trust_log(&trust, self.maker.trusted.get()), "ends_pages": ends });
        }
        if self.ui.settings.downloads != was.downloads {
            wrapper::set_downloads_folder(self.ui.settings.downloads.clone());
        }
        if self.ui.settings.appearance != was.appearance {
            wrapper::set_appearance(&self.window, self.ui.settings.appearance);
            testlog::event!("appearance", { "appearance": self.ui.settings.appearance, "dark": wrapper::appearance_is_dark(&self.window) });
        }
        if self.ui.settings.option_as_meta != was.option_as_meta {
            self.tell_option_as_meta(None);
        }
        if (&self.ui.settings.terminal_font, self.ui.settings.terminal_font_size) != (&was.terminal_font, was.terminal_font_size) {
            self.tell_terminal_font(None);
        }
        if self.ui.settings.develop != was.develop {
            self.set_develop(self.ui.settings.develop);
        }
        match self.settings.save(&self.ui.settings) {
            ui::Saved::Unchanged => {}
            ui::Saved::Written => testlog::event!("settings-saved", {}),
            ui::Saved::Failed { error, notice } => {
                eprintln!("settings couldn't be saved: {error}");
                testlog::event!("settings-save-failed", { "error": error.to_string() });
                if let Some(notice) = notice {
                    self.ui.set_pane_notice(notice);
                    self.push_pane();
                }
            }
        }
        if ends {
            self.end_web_pages(false);
        }
        self.push_bar();
        ends
    }
}
```

The system's light or dark can change while the browser runs. On Linux
tao (0.37, its `dbus` feature) listens for the desktop portal's
colour scheme changing, and on each change sets GTK's
`gtk-application-prefer-dark-theme` to it itself, over the user's
choice, and then reports `ThemeChanged`; on the Mac tao reports it as a
window's effective appearance changes. `system_theme_changed` gives the
platform the system's new value and the user's choice again
(`wrapper::system_appearance_changed`), so Light and Dark hold and the
system's follows the system. It is logged as `system-theme`, with the
theme tao reported and whether the appearance is dark after.

```rust
impl Browser {
    fn system_theme_changed(&mut self, theme: tao::window::Theme) {
        let dark = theme == tao::window::Theme::Dark;
        let appearance = self.ui.settings.appearance;
        wrapper::system_appearance_changed(&self.window, dark, appearance);
        testlog::event!("system-theme", { "system_dark": dark, "appearance": appearance, "dark": wrapper::appearance_is_dark(&self.window) });
    }
}
```

`trust_log` is the members as `trust-links` logs them: by key, each
with its setting and whether it takes its looser form now.

```rust
fn trust_log(trust: &ui::TrustLinks, trusted: bool) -> serde_json::Value {
    ui::MEMBERS
        .into_iter()
        .map(|m| (m.key().to_string(), serde_json::json!({ "link": trust.get(m), "looser": trust.looser(m, trusted) })))
        .collect::<serde_json::Map<_, _>>()
        .into()
}
```

Terminal: Option as Meta is the Mac's (D166): there, the terminal's page
is told it (`ToPage::OptionAsMeta`, which xterm.js takes as
`macOptionIsMeta`), as each terminal's page is ready, and every
terminal's when it changes (`id` none). On Linux every terminal is told
it is off, whatever the file says: Option is the Mac's key, and xterm.js
reads the option on the Mac only besides.

`tell_terminal_font` is the same for the settings Terminal: Font and
Font size, on both systems: each terminal's page is told the
family and the size (`ToPage::Font`), as it is ready, and every
running terminal's when either changes, so a font change reaches the
terminals already open; the page fits the terminal to its new cells,
and the shell is told its new size as for any resize. Each is logged
(`terminal-font`).

```rust
impl Browser {
    fn tell_option_as_meta(&self, id: Option<&str>) {
        let on = self.ui.settings.option_as_meta && ui::SYSTEM == ui::System::Mac;
        let script = ToPage::OptionAsMeta(on).script();
        for (page, running) in &self.running {
            if let Running::Terminal(t) = running {
                if id.is_none_or(|id| id == page) {
                    let _ = t.view.evaluate_script(&script);
                }
            }
        }
    }

    fn tell_terminal_font(&self, id: Option<&str>) {
        let (family, size) = (self.ui.settings.terminal_font.clone(), self.ui.settings.terminal_font_size);
        let script = ToPage::Font { family: family.clone(), size }.script();
        for (page, running) in &self.running {
            if let Running::Terminal(t) = running {
                if id.is_none_or(|id| id == page) {
                    let _ = t.view.evaluate_script(&script);
                    testlog::event!("terminal-font", { "entry": page, "family": family, "size": size });
                }
            }
        }
    }
}
```

**Choose…** opens the system's folder chooser (`ViewWindow::choose_folder`:
GTK's file chooser on Linux, `NSOpenPanel` on the Mac, each as a dialog
over the Settings window that doesn't block the event loop), starting at the
folder downloads go to now. Its answer comes to the event loop as
`AppEvent::FolderChosen` (`folder_chosen`). In a test-hooks build,
`MAKO_TEST_FOLDER_CHOICE` names, as a JSON list, the folders the chooser
answers in turn (an empty one for a cancel, and an address, `smb://…`,
for a place with no local path), as if chosen, sent through
the event loop as the real chooser's answer is, and logged as
`folder-chooser` with the state `hook`; once they run out, the real
chooser shows (the system's dialog can't be scripted through its file
list from outside; the print dialog's run is the model: the tests see it
open, and cancel it). The chooser is modal to the Settings window,
which stays open under it, and counts as Settings' for the keyboard
from its showing to its answer (`keys`, for Close row); a Choose… while it is up is the platform's to
skip (`folder-chooser` `skipped`), and the first chooser's answer ends
it.

```rust
impl Browser {
    fn choose_downloads(&mut self) {
        let proxy = self.proxy.clone();
        let send = move |folder| drop(proxy.send_event(AppEvent::FolderChosen(folder)));
        #[cfg(feature = "test-hooks")]
        if let Some(answer) = test_folder_choice() {
            testlog::event!("folder-chooser", { "state": "hook", "answer": format!("{answer:?}") });
            send(answer);
            return;
        }
        self.keys.apply(ui::KeyEvent::Chooser(true));
        self.settings_window.choose_folder("Choose a Downloads Folder", wrapper::downloads_folder().as_deref(), send);
    }
}
```

```rust
#[cfg(feature = "test-hooks")]
fn test_folder_choice() -> Option<ui::FolderChoice> {
    use std::collections::VecDeque;
    static LEFT: std::sync::Mutex<Option<VecDeque<String>>> = std::sync::Mutex::new(None);
    let mut left = LEFT.lock().ok()?;
    let queue = left.get_or_insert_with(|| {
        std::env::var("MAKO_TEST_FOLDER_CHOICE")
            .ok()
            .and_then(|s| serde_json::from_str::<Vec<String>>(&s).ok())
            .unwrap_or_default()
            .into()
    });
    queue.pop_front().map(|p| match p {
        p if p.is_empty() => ui::FolderChoice::Cancelled,
        p if p.contains("://") => ui::FolderChoice::NotLocal,
        p => ui::FolderChoice::Folder(PathBuf::from(p)),
    })
}
```

The chooser's answer: a cancel changes nothing. A folder chosen is taken
only if downloads can be written to it and its path can be kept in
`settings.toml`'s text (`ui::downloads_choice`: a folder the user can't
write to, a read-only disk, a path not valid UTF-8 are refused), and a
place with no local path (a network share) is refused; otherwise the
window says why, and the folder stays as it was. The window's notice is
set only while the window is open; were it closed while the chooser was
up (a hook's answer can come so), a good folder is still taken, as the
user chose it.

```rust
impl Browser {
    fn folder_chosen(&mut self, choice: ui::FolderChoice) {
        self.keys.apply(ui::KeyEvent::Chooser(false));
        self.show_menus();
        let (folder, checked) = match choice {
            ui::FolderChoice::Cancelled => return,
            ui::FolderChoice::NotLocal => (None, Err("it isn't a folder on this computer".to_string())),
            ui::FolderChoice::Folder(folder) => {
                let checked = ui::downloads_choice(&folder);
                (Some(folder), checked)
            }
        };
        match (folder, checked) {
            (Some(folder), Ok(())) => {
                self.change_settings(ui::Settings { downloads: Some(folder), ..self.ui.settings.clone() });
            }
            (_, checked) => {
                let why = checked.err().unwrap_or_default();
                if self.settings_open {
                    self.settings_notice = ("downloads".to_string(), format!("This folder can't take downloads: {why}."));
                }
            }
        }
        self.push_settings();
    }
}
```

`push_settings` sends the Settings window's page its state
(`ui::SettingsState`), open or closed, as the right pane is sent
the downloads list, so it is current when it opens: the settings, the folder downloads go to now
(`wrapper::downloads_folder`), the zoom's levels, the appearance, whether Option as Meta
is shown (the Mac only), the Shell, the terminal's font family with the
families listed as the window last opened (`terminal_fonts`), its size
with the sizes (`ui::TERMINAL_FONT_SIZES`), when the block lists last updated (the older of
the two lists' last good checks, a download or a 304, so the time both
were known current; none until both have one) and whether a round is
under way, the window's notice, and each member of the trust switch with
its setting. While the folder chosen isn't there
(a drive unplugged since), and nothing else is to be said, the notice
says so, and where downloads go meanwhile (review round 1): the window
doesn't only show the system's folder as if it were the choice.
`push_settings_at` sends it with the tab to show (`open_settings`'s),
`push_settings` with none. It is logged as `settings`, with `open` and
`tab`.

```rust
impl Browser {
    fn push_settings(&self) {
        self.push_settings_at(None);
    }

    fn push_settings_at(&self, tab: Option<ui::SettingsTab>) {
        let (s, notice, open) = (&self.ui.settings, &self.settings_notice, self.settings_open);
        let checked: Option<Vec<f64>> = self.lists.checks.iter().map(|c| c.as_ref().and_then(|c| c.checked)).collect();
        let lists_updated = checked.and_then(|c| c.into_iter().reduce(f64::min)).map(|secs| (secs * 1000.0).round());
        let state = ui::SettingsState {
            open,
            home: s.home.clone(),
            downloads: wrapper::downloads_folder().map(|d| d.display().to_string()).unwrap_or_default(),
            zoom: s.zoom,
            zooms: ui::ZOOM_LEVELS.to_vec(),
            appearance: s.appearance,
            option_as_meta: s.option_as_meta,
            shows_option_as_meta: ui::SYSTEM == ui::System::Mac,
            develop: s.develop,
            shell: s.shell.clone(),
            terminal_font: s.terminal_font.clone(),
            terminal_fonts: self.terminal_fonts.clone(),
            terminal_font_size: s.terminal_font_size,
            terminal_font_sizes: ui::TERMINAL_FONT_SIZES.collect(),
            lists_updated,
            checking: !matches!(self.lists.stage, Stage::Idle),
            notice_for: notice.0.clone(),
            notice: notice.1.clone(),
            trust: ui::MEMBERS.into_iter().map(|m| (m, s.trust.get(m))).collect(),
            trust_at_launch: s.trust_at_launch,
            tab,
        };
        let mut state = state;
        if let Some(chosen) = s.downloads.as_ref().filter(|d| !d.is_dir() && notice.1.is_empty()) {
            state.notice_for = "downloads".to_string();
            state.notice = format!(
                "The folder chosen, {}, isn't there: downloads go to {} until it is.",
                chosen.display(),
                if state.downloads.is_empty() { "the system's Downloads folder" } else { &state.downloads }
            );
        }
        testlog::event!(
            "settings",
            {
                "open": open, "home": state.home, "downloads": state.downloads, "zoom": state.zoom,
                "appearance": state.appearance, "option_as_meta": state.option_as_meta, "develop": state.develop,
                "lists_updated": state.lists_updated,
                "shell": state.shell, "terminal_font": state.terminal_font, "terminal_fonts": state.terminal_fonts,
                "terminal_font_size": state.terminal_font_size,
                "checking": state.checking, "notice": state.notice, "trust": state.trust,
                "trust_at_launch": state.trust_at_launch, "tab": state.tab,
            },
        );
        let json = serde_json::to_string(&state).expect("the settings' state serializes");
        let _ = self.settings_view.evaluate_script(&format!("window.mako && window.mako.update({json});"));
    }
}
```

## Applying a change to the rows

Every user action on the rows comes through `apply`, after the navigator
has made the change. The views follow the rows: a page that is gone (closed,
D41) has its view dropped (`stop`), and its error page, if it showed one
(D141, "Refused addresses"); the empty view's error page, and its
launcher (under "The launcher"), go once a row is selected. A shown page
without a view gets one now, and so does the empty view's launcher while
nothing is selected (`open_shown`). If a page's couldn't be built a notice
says so (`ui::NoticeKind::PageNotOpened`, naming the page, which lasts
while that page is there without a view), and the next action that shows the page tries
again; if the launcher's couldn't, the empty view is left empty until the
next action. A press on a row builds nothing (`apply_as`, with
`build` false; "Messages from the pane"): its row's pages without a view
are shown as their placeholder cards until the press is over. Nor does
anything build a view while a drag goes on in the pane (S4): an action
that comes then (a page opening a new one) leaves its pages to the end of
the drag, which builds what is then shown.

A split's half left alone by the change (its other half closed or moved
away) is itself again (`ui::Navigator::unsplit`, the Human's ruling of
2026-12-05), each running Markdown page's views follow its mode, and a
file's edited text no page shows any more is dropped ("The Markdown
editor").

Then the views are arranged, the navigator saved, and the bar and the pane
told what changed. The arrangement gives the focused page the keyboard
(`arrange`), but for a press on a row in the pane and a section's own
actions there (`apply_for` with `keyboard` false; "Messages from the
pane"). So every user action is saved at once. Dropping a
page's view destroys it, and with it an untrusted page's store, which is
the view's own (D46, D167: a closed row's cookies go with it), unless a
page it opened, which shares it, still lives; a visit of the page still
waiting for its title is written (`ui::History::end`). Dropping a
terminal's ends its shell. A page that
was full screen when its view is dropped leaves full screen with it, and
the main window is taken out of full screen on every platform; on Linux
that is the window the page made full screen (on macOS it may be one the
user chose, B30). The tests are told of each page or terminal stopped
(`entry-stopped`). A launcher's view is dropped without that: it runs
nothing, and its page goes on as what the user chose or typed there (D118).
A launcher's page that is now a web page is noted (`from_launcher`) until
it commits a page, so Back from a failed first load can make it the
launcher again (D174, "Refused addresses"). The note outlives the page's
view being dropped while the page is still a web page (a trust flip
rebuilds it, D154), and ends when the page goes or is no longer a web
page.

```rust
impl Browser {
    fn apply(&mut self) {
        self.apply_for(true);
    }

    fn apply_for(&mut self, keyboard: bool) {
        self.apply_as(keyboard, true);
    }

    fn apply_as(&mut self, keyboard: bool, build: bool) {
        self.ui.rows.unsplit(&mut self.modes);
        let selected = self.ui.rows.selected().is_some();
        let gone: Vec<String> = self
            .running
            .keys()
            .filter(|id| if id.is_empty() { selected } else { self.ui.rows.page(id).is_none() })
            .cloned()
            .collect();
        for id in gone {
            self.stop(&id);
        }
        let stale: Vec<String> = self
            .refusals
            .keys()
            .filter(|slot| if slot.is_empty() { selected } else { self.ui.rows.page(slot).is_none() })
            .cloned()
            .collect();
        for slot in stale {
            self.clear_refusal(&slot);
        }
        let failed = if build && !self.ui.dragging() { self.open_shown() } else { Vec::new() };
        self.sync_all_markdown();
        self.prune_docs();
        self.arrange_for(keyboard);
        self.save();
        self.push_pane();
        for id in failed {
            self.notify_unopened(&id);
        }
        self.push_bar();
    }

    fn stop(&mut self, id: &str) {
        self.link_asked.forget(id);
        self.unsaved_view_gone(id);
        let appended = self.history.end(id);
        self.appended(id, appended);
        self.maker.governing.borrow_mut().remove(id);
        self.backgrounds.remove(id);
        self.full_screen_asked.remove(id);
        self.loads.remove(id);
        self.blank_titles.remove(id);
        let was = self.running.remove(id);
        let typed_on_launcher = matches!(was, Some(Running::Launcher(_)))
            && self.ui.rows.page(id).is_some_and(|p| p.kind == Kind::Page);
        if typed_on_launcher {
            self.from_launcher.insert(id.to_string());
        } else if !self.ui.rows.page(id).is_some_and(|p| p.kind == Kind::Page) {
            self.from_launcher.remove(id);
        }
        if was.is_some_and(|r| !matches!(r, Running::Launcher(_))) {
            testlog::event!("entry-stopped", { "entry": id });
        }
        if self.full_screen.as_deref() == Some(id) {
            self.full_screen = None;
            self.window.set_fullscreen(None);
        }
    }
}
```

## Opening a page's view

`open` starts a page's view, with a new generation, as a web page's, a
page's source's (one of `sources`, "The Develop menu"), a
Markdown page's (a web page whose address is a `.md` file's, W4), a
table's (a web page whose address is a table file's, W6; "A table"), a
launcher's (D118) or a terminal's, as the page's kind and address say, and makes the `wrapper::ViewSender` every event of the view is
sent through, with the view's key. The empty id, which no page has, is
the empty view's launcher ("The launcher"). It returns false if the view
couldn't be built.

`open_shown` builds the views that should be running and aren't: each
shown page's, or with nothing selected the empty view's launcher. It
returns the shown pages whose views couldn't be built.

```rust
impl Browser {
    fn open(&mut self, id: &str) -> bool {
        let page = self.ui.rows.page(id).cloned();
        if page.is_none() && !id.is_empty() {
            return false;
        }
        let gen = self.maker.gen();
        let to = wrapper::ViewSender::new(id, gen, self.proxy.clone());
        let opened = match page {
            None => self.open_launcher(id, gen, &to),
            Some(page) => match page.kind {
                Kind::Launcher => self.open_launcher(id, gen, &to),
                Kind::Page if self.sources.contains_key(&page.url) => self.open_source(id, gen, &to, &page.url),
                Kind::Page if viewer::markdown::is_markdown(&page.url) || self.new_documents.contains(&page.url) => {
                    self.open_markdown(id, gen, &to, &page.url)
                }
                Kind::Page if grid::is_table(&page.url) || self.ui.shows_as_table(&page) || self.ui.guess_table(id) => {
                    self.open_table(id, gen, &to, &page.url)
                }
                Kind::Page => self.open_page(id, gen, &to, &page.url),
                Kind::Terminal => self.open_terminal(id, gen, &to),
            },
        };
        if !matches!(self.running.get(id), Some(Running::Page(_))) {
            self.ui.agents.remove(id);
        }
        opened
    }

    fn open_shown(&mut self) -> Vec<String> {
        let shown = self.ui.rows.shown();
        if shown.is_empty() && !self.running.contains_key(EMPTY) {
            self.open(EMPTY);
        }
        let mut failed = Vec::new();
        for id in shown {
            if !self.running.contains_key(&id) && !self.open(&id) {
                failed.push(id);
            }
        }
        failed
    }
}
```

A view that couldn't be built is reported on standard error and in the
test log, and the page is left without one.

```rust
fn open_failed(id: &str, what: &str, e: impl std::fmt::Display) {
    eprintln!("{what}: {e}");
    testlog::event!("entry-open-failed", { "entry": id });
}
```

### A web page

A web page gets its own `ViewNavigator`, a content view, a URL watch, a
full-screen watch and a close watch. It nearly always has an address here
(a saved page being selected, or a typed one): nothing empties a page's
address (`ui::Navigator::set_url`). The web page with none is one another
page opened with none (`window.open()`), before its first commit, whose
view is built here again: after a trust flip ends it (D154), after its
view failed to build, or after a relaunch, since its row is saved when it
is made. It is a web page still, never the launcher (UB-P1), and is given
its empty address like any other. It loads its address at once, as an address
the user asked for: selecting a saved page is the user asking for it. A typed or dropped address
was checked before it got here (`navigate_user`); a saved one isn't
checked again here, only by the engine's navigation hook, like any other
navigation (see "Loading what the user asked for"). The content view is
built by `wrapper::build_content_view`. Before it loads anything it is
hardened (`wrapper::harden_content_view`) and given the content rules: the
local-network guard's, and, while blocking takes its safer form (by
default, while untrusted), the block lists' in force (D154; "Block lists"), which only a newer set of lists
replaces (`refresh_blocking`); the lists are a member of the switch, so
"while untrusted" is while blocking takes its safer form
(`Maker::blocking`). The guard's go to the view's own rule store
(`wrapper::rule_store`), as the lists' go to the store that governs it; a
view with no rule store of its own is not used. The view is told, as
it is made, whether it keeps its site data (`kept`: the site-data
member's form, `Maker::keeps`), which it keeps for its life (its sign-in
passwords are kept apart by it; `wrapper::build_content_view`'s
`keeps_site_data`). `content_view` returns the
view with the rule store that governs it (`Maker::store_for`). Content views are built by
`Maker` (above), a new page's too (`opener`, under "New pages"), and
`maker.gen` hands out the generations. The view's site data is kept as
the site-data member says (D167, `wrapper::build_content_view`): looser
(by default, trusted), in the saved store all such pages share
(`saved`); safer (by default, untrusted), in a store of its own in
memory (D46), whose end a test-hooks build logs (`watch_store`, under
"Test hooks"); a new page's, in its opener's.

A page made from a local page's link opened behind to a file that is
neither Markdown nor a table, noted in `judged` as such
(`ui::LinkFrom::File`, while it keeps that address; it outlives a
restart as every mark does), is checked again before it loads, as a
Markdown or table lane is as it is read, and so is a web page's lane
with any other mark at its address (one read from the navigator's file
as a value this build doesn't know: `ui.md`, `lenient_link`), so no
marked lane loads unchecked: its address, the file's real
path when the link was judged in the page's folder, must still be the
real path of a plain file (`markdown::still_itself`). The check reads
the disk, so it runs on a thread of its own (`check_file`, one for each
such page opened, which ends with its answer: a mount that stopped
answering holds only it), and its answer comes back as
`ViewEvent::FileChecked`: then the page loads, if it still has that
address (`file_checked`), or the refusal is said in a notice if the page
is focused, and nothing loads (`Refused::PageFileLink`: `Moved` if its
name now leads to another file; `Busy` if the thread couldn't start).
Only macOS notes such pages (`wrapper::behind_in_folder`); its read
access is then the file's own folder (`wrapper::load_url`), never one
above the page it came from. Logged as `file-checked`.

```rust
impl Browser {
    fn open_page(&mut self, id: &str, gen: u64, to: &wrapper::ViewSender, url: &str) -> bool {
        let nav = Rc::new(RefCell::new(ViewNavigator::default()));
        let Some((view, store)) = self.maker.content_view(id, to, &nav, None) else { return false };
        let agent = self.ui.agent(id);
        if agent != ui::UserAgent::Default {
            wrapper::set_user_agent(&view, viewer::agent_string(agent));
        }
        let running = PageView {
            _watch: url_watch(&view, to),
            _full_screen: self.full_screen_watch(&view, id, to),
            _close: close_watch(&view, to),
            _store: store,
            finder: finder(&view, to),
            gen,
            view,
            nav,
        };
        self.set_zoom(id, &running.view);
        self.running.insert(id.to_string(), Running::Page(running));
        let mark = self.judged.get(id).filter(|(at, _)| at == url).map(|&(_, from)| from);
        testlog::event!("entry-opened", { "entry": id, "kind": "page", "judged": mark.is_some() });
        if let Some(from) = mark {
            check_file(to, url, from);
        } else {
            self.load_user(id, url);
        }
        true
    }

    fn file_checked(&mut self, id: &str, url: &str, refused: Option<ui::Refused>) {
        let current = self.ui.rows.page(id).is_some_and(|p| p.url == url);
        testlog::event!("file-checked", { "entry": id, "url": url, "refused": refused.map(|r| format!("{r:?}")), "current": current });
        match refused {
            None if current => self.load_user(id, url),
            None => {}
            Some(why) if self.focused().as_deref() == Some(id) => self.notify(ui::NoticeKind::Refused(why)),
            Some(_) => {}
        }
    }
}

fn check_file(to: &wrapper::ViewSender, url: &str, from: ui::LinkFrom) {
    let (sender, address) = (to.clone(), url.to_string());
    let check = move || {
        let refused = viewer::markdown::still_itself(&address).err().map(|why| match why {
            viewer::markdown::Refusal::Moved => from.refused(),
            other => ui::Refused::PageFileLink(ui::link_why(other)),
        });
        sender.send(ViewEvent::FileChecked { url: address, refused });
    };
    if std::thread::Builder::new().name("mako-file-check".into()).spawn(check).is_err() {
        let refused = Some(ui::Refused::PageFileLink(ui::LinkWhy::Busy));
        to.send(ViewEvent::FileChecked { url: url.to_string(), refused });
    }
}

impl Maker {
    fn gen(&self) -> u64 {
        let gen = self.next_gen.get();
        self.next_gen.set(gen + 1);
        gen
    }

    fn content_view(
        &self,
        id: &str,
        to: &wrapper::ViewSender,
        nav: &Rc<RefCell<ViewNavigator>>,
        opener: Option<(&str, &NewWindowFeatures)>,
    ) -> Option<(WebView, Rc<Store>)> {
        let features = opener.map(|(_, f)| f);
        let kept = self.keeps();
        let view = match wrapper::build_content_view(&self.container, to, nav.clone(), &self.downloads, &self.saved, features, self.new_window(id), kept) {
            Ok(v) => v,
            Err(e) => {
                open_failed(id, "content view failed", e);
                return None;
            }
        };
        wrapper::harden_content_view(&view);
        if self.develop.get() {
            wrapper::set_developer_extras(&view, true);
        }
        if self.caches_off.get() {
            wrapper::set_view_caches_disabled(&view, true);
        }
        mock_capture(&view);
        if !kept && opener.is_none() {
            watch_store(&view, id);
        }
        let own = match wrapper::rule_store(&view) {
            Ok(own) => own,
            Err(e) => {
                open_failed(id, "content rules failed to apply", e);
                return None;
            }
        };
        self.rules.add_to(&own);
        let store = self.store_for(own, opener.map(|(o, _)| o));
        self.governing.borrow_mut().insert(id.to_string(), Rc::downgrade(&store));
        Some((view, store))
    }
}
```

The URL watch sends `UrlChanged` with the view's key whenever the page's
address or history changes, for as long as it is kept. The full-screen
watch (`Container::watch_full_screen`) lets the page go full screen only
while `may_full_screen` names it, and logs each change and sends it as
`FullScreen` with the view's key.

```rust
fn url_watch(view: &WebView, to: &wrapper::ViewSender) -> wrapper::UrlWatch {
    let to = to.clone();
    wrapper::install_url_watch(view, move || to.send(ViewEvent::UrlChanged))
}
```

The close watch sends `Closed` with the view's key when the page closes its
window (`wrapper::on_close`). It is made after the view is hardened, which
takes off wry's own answer to a close.

```rust
fn close_watch(view: &WebView, to: &wrapper::ViewSender) -> wrapper::CloseWatch {
    let to = to.clone();
    wrapper::on_close(view, move || to.send(ViewEvent::Closed))
}
```

```rust
impl Browser {
    fn full_screen_watch(&self, view: &WebView, id: &str, to: &wrapper::ViewSender) -> wrapper::FullScreenWatch {
        let (may, me) = (self.may_full_screen.clone(), id.to_string());
        let allow = move || {
            let allowed = may.borrow().as_deref() == Some(me.as_str());
            if !allowed {
                testlog::event!("full-screen-refused", { "entry": me, "may": may.borrow().clone() });
            }
            allowed
        };
        let (to, page_id) = (to.clone(), id.to_string());
        self.container.watch_full_screen(view, allow, move |change| {
            testlog::event!("full-screen", { "entry": page_id, "change": format!("{change:?}") });
            to.send(ViewEvent::FullScreen(change));
        })
    }
}
```

### A Markdown page

A web page whose address is a Markdown file's (`markdown::is_markdown`,
a `file:` address ending in `.md`) opens in the Markdown viewer (W4,
D47, D225): `wrapper::build_markdown_view`, a view that runs no script
and loads only what the page's reach allows (`markdown::Reach`, its
folder's images and the web's). It stays a web page in the navigator,
with that address, so the file saves it as a typed `file:` page always
was and a relaunch opens it in the viewer again: no new kind of page is
written (`ui.md`'s `Kind` is unchanged).

Before it loads anything the view is given the content rules, as a web
page's is: the local-network guard's in its own rule store, and the
block lists' while blocking takes its safer form, in a store kept for as
long as the page lives (`Maker::store_for`); so an image from the web is
judged as a web page's would be. Then the page is loaded, on the view's
own scheme (`Reach::page`).

The five ways a `.md` file comes all end here: a drop on the launcher
(`dropped`, which puts the address in the launcher's page and lets
`apply` open it), an address typed, dropped on the bar or picked by Open
File… (`navigate_user`, which gives the page a new view rather than
loading the file in a web page's), a link followed, from a local web page
(`wrapper::build_content_view`'s `judge`) or from another Markdown page
(`wrapper::build_markdown_view`), both sent as `ViewEvent::OpenMarkdown`
(`open_markdown_here`, below), and a link from either opened behind,
sent as `ViewEvent::MarkdownBehind`, whose lane opens here once selected
(`open_markdown_behind`, under "The browser's commands").

The last two give the page the address of the file the link resolved to,
which the page's rule for links let through then, and note it in `judged` with the
kind of link (`ui::LinkFrom`), whose refusal it gets (`moved_refusal`:
`ui::Refused::MarkdownLink` from a Markdown page, `PageMarkdownLink`
from a web page). Such a page is
opened as `judged` (`markdown::Reach::judged`) for as long as it keeps
that address: its name must still be the file it was, or the page is
refused, with that refusal's notice (`markdown::Answer::Moved`). So a
lane that waited while its file was swapped for a symbolic link out of
the folder shows nothing of where it leads. The check is made as the
page is read, on the view's reader, as every read of the file is. A
page the user named (typed, dropped or picked) isn't `judged`: its name
may lead elsewhere, as a dotfiles manager's links do. So an address
typed into a page (`navigate_user`), dropped or picked onto its
launcher, or a favorite opened there (`dropped`), or a lane favorite
opened there (`open_lane_here`), takes the page out of `judged`, even one at the
same address it was noted at: it opens by its name, and the next save
writes it with no mark. A closed page reopened (Reopen closed row) comes
back with a new id, and `judged` follows it there: it is the same link's
page. `judged` outlives a restart (the Human, 2026-12-04: nothing
changes over a restart): each save writes each page's mark while its
address is still the one noted (`link`, in `ui.md`'s navigator file),
and the launch takes `judged` back from the file, so a lane restored
after a relaunch is checked as it opens, as it was before. A page that
has gone elsewhere is written with no mark.

What a web page has and a Markdown page doesn't: Back and Forward
(opening a linked file replaces the page's view, so there is no history
to go back through), find, zoom and printing (each acts on a web page's
view only, and does nothing here), and the outline's own grey (the
default grey is used: reading the page's background needs a script). A
Reload renders the page again (`reload_markdown`, from `act`): the
preview asks for its page again, and the handler reads and renders the
file, or, while the file is being edited, renders the text being edited
without reading the file (E8, "The Markdown editor").

A Markdown page's view is its preview and, but in a split's preview, the
editor's page above it or in its place, by its mode (W5, "The Markdown
editor"); `open_markdown` makes the page's running view, with its own
reader, and has `sync_markdown_view` build what its mode shows.
`build_preview` builds the preview: the viewer's view, given the content
rules as above and the text it renders from (the editor's, if the file
is being edited, else none), and loaded.

```rust
impl Browser {
    fn open_markdown(&mut self, id: &str, gen: u64, to: &wrapper::ViewSender, url: &str) -> bool {
        let reach = if viewer::markdown::is_new_document(url) { Some(viewer::markdown::Reach::new_document()) } else { viewer::markdown::Reach::of(url) };
        let Some(reach) = reach else { return false };
        let page = reach.page().to_string();
        let judged = self.judged.get(id).filter(|(at, _)| at == url).map(|&(_, from)| moved_refusal(url, from));
        let (reach, moved) = match judged {
            Some(why) => (reach.judged(), why),
            None => (reach, ui::Refused::MarkdownLink(ui::LinkWhy::Moved)),
        };
        let view = MarkdownView {
            gen,
            url: url.to_string(),
            reach,
            moved,
            to: to.clone(),
            reader: wrapper::MarkdownReader::new(),
            mode: ui::Mode::Preview,
            preview: None,
            editor: None,
            saved_notice: None,
        };
        if !self.sync_markdown_view(id, view, true) {
            return false;
        }
        testlog::event!("entry-opened", { "entry": id, "kind": "markdown", "url": url, "page": page, "judged": judged.is_some() });
        true
    }

    fn build_preview(&mut self, id: &str, m: &MarkdownView, text: Option<std::sync::Arc<str>>) -> Option<Preview> {
        let (view, serving) = match wrapper::build_markdown_view(&self.container, &m.to, m.reach.clone(), m.moved, &m.reader) {
            Ok(v) => v,
            Err(e) => {
                open_failed(id, "markdown view failed", e);
                return None;
            }
        };
        let own = match wrapper::rule_store(&view) {
            Ok(own) => own,
            Err(e) => {
                open_failed(id, "content rules failed to apply", e);
                return None;
            }
        };
        self.maker.rules.add_to(&own);
        let store = self.maker.store_for(own, None);
        self.maker.governing.borrow_mut().insert(id.to_string(), Rc::downgrade(&store));
        serving.set_text(text);
        if let Err(e) = wrapper::load_url(&view, m.reach.page()) {
            open_failed(id, "markdown page failed to load", e);
            return None;
        }
        Some(Preview { view, _store: store, serving, renders: editor::Renders::default() })
    }
}
```

`open_markdown_here` opens a Markdown file a page linked to in that
page's place (`ViewEvent::OpenMarkdown`): the page keeps its id and its
place, and is given the file's address, with its title cleared until the
new page's comes, and a new view (`apply`), as an address typed there
would be; the navigator is saved. The address was checked where the
link was judged (`Reach::link`, or the request policy and
`markdown::opens_from` for a web page's),
and is checked once more as an address (`user_address` with no search),
as an address from a page always is before it is opened by the browser.

The answer came from off the browser's thread, so the page that asked
may have been left by the time it comes. One from a web page carries
the navigation id of the page that followed the link (`asked`,
`ViewNavigator::navigation`), and is acted on only if the page's view is
still a web page's that has committed nothing since; one from a
Markdown page carries none, and is acted on only if the page's view is
still a Markdown one (its generation, already checked by `is_current`,
names the one page it shows). Any other is late: it is logged
(`markdown-late`) and dropped, so it never replaces the page the user
went to since. A Markdown page that is the last showing a file with
unsaved edits asks about them first (`leave_asked`, "Closing with
unsaved edits"), unless the link is to the text it shows already.

`moved_refusal` is the refusal a page noted in `judged` gets if its name
leads elsewhere when it opens, from its address and the kind of link it
was noted with: a table file's (`PageTableLink`, from a local web page or
a Markdown page), or a Markdown file's by the kind of link
(`ui::LinkFrom::refused`: `PageMarkdownLink` from a web page,
`MarkdownLink` from a Markdown page), each for why: its name now leads
to another file (`ui::LinkWhy::Moved`).

```rust
fn moved_refusal(url: &str, from: ui::LinkFrom) -> ui::Refused {
    if grid::is_table(url) {
        ui::Refused::PageTableLink(ui::LinkWhy::Moved)
    } else {
        from.refused()
    }
}
```

`open_web_lane` opens a web address a Markdown page linked to as a new
lane, first in the list as every new lane is (D225, D217), and selected,
as a favorite opens one (`open_lane`, which checks it as an address and
never a search: plain `http:` to a public host is refused there, as
anywhere).

```rust
impl Browser {
    fn open_markdown_here(&mut self, id: &str, url: &str, asked: Option<u64>) {
        let still = match (self.running.get(id), asked) {
            (Some(Running::Page(p)), Some(asked)) => p.nav.borrow().navigation() == asked,
            (Some(Running::Markdown(_)), None) => true,
            _ => false,
        };
        if !still {
            testlog::event!("markdown-late", { "entry": id, "url": url });
            return;
        }
        let Ok(url) = self.user_address(url, false) else { return };
        if self.ui.rows.page(id).is_none() {
            return;
        }
        if self.leave_asked(&[(id.to_string(), Some((url.clone(), true)))], Leave::Link { url: url.clone() }) {
            return;
        }
        testlog::event!("markdown-here", { "entry": id, "url": url });
        let from = if asked.is_some() { ui::LinkFrom::Page } else { ui::LinkFrom::Markdown };
        self.judged.insert(id.to_string(), (url.clone(), from));
        self.ui.rows.set_url(id, &url);
        self.ui.rows.set_title(id, "");
        self.stop(id);
        self.apply();
    }

    fn reload_markdown(&mut self) -> bool {
        let Some(id) = self.focused() else { return false };
        if !matches!(self.running.get(&id), Some(Running::Markdown(_))) {
            return false;
        }
        self.reload_asked(&id);
        true
    }

    fn reload_markdown_page(&mut self, id: &str) {
        let url = match self.running.get(id) {
            Some(Running::Markdown(m)) => m.url.clone(),
            _ => return,
        };
        self.retry_doc(&url);
        self.sync_all_markdown();
        let text = match self.running.get(id) {
            Some(Running::Markdown(m)) => self.doc_text(&m.doc_key()),
            _ => None,
        };
        if let Some(Running::Markdown(m)) = self.running.get_mut(id) {
            let live = m.mode == ui::Mode::SplitPreview;
            if let Some(p) = &mut m.preview {
                render(id, p, text, live);
            }
        }
    }

    fn open_web_lane(&mut self, url: &str) {
        testlog::event!("markdown-web", { "url": url });
        self.open_lane(&[url.to_string()]);
    }
}
```

### The Markdown editor

A Markdown page can be edited (W5, D226; `viewer::editor`, "The Markdown
editor: the text, held in Rust"). Its mode (`ui::Mode`, kept in `modes`
by page id and saved with the navigator, E5) says what it shows: the
preview under the Markdown bar, the editor, or one half of a split. Its
views follow its mode (`sync_markdown`), each built when first needed and
kept while the page lives:

- **Preview** (every Markdown page's first mode): the editor's page cut
  to its bar at the top, and the preview, the viewer's own view (W4),
  under it (`ui::markdown_places`). The preview renders when the user
  switches to it, not as the text changes (E7): from the text being
  edited, if the file is being edited anywhere, else from the file.
- **Edit**: the editor's page, its bar and the text area, filling the
  page's place.
- **A split** (E7): two pages side by side in one lane, the editor on the
  left (its bar's Edit and Preview greyed; Split unsplits it), and the
  preview on the right, with no bar, which redraws as the text changes,
  by E2's rule (`editor::Renders`: at most one render running, exactly one
  more after it for changes made during it, no timer). Split is greyed
  where the lane holds three pages already (D177). Closing either half,
  or moving it away, leaves the other as itself (`ui::Navigator::unsplit`,
  in `apply_as`). Save As… acts in every mode ("Save As", below).

**One text per file** (E4). The text being edited is `docs`', by the
file's address, and apart for pages made from a link (`judged`): such a
page's text is read through its own check (`Reach::judged`, refused if
its name now leads elsewhere), never taken from a text a page the user
named filled, which may have followed the name out of the folder (the
review of ed2961e). So a file has one text for the pages the user named
and one for those a link made: read once, on the page's reader, the first time a page of
that file goes to Edit (`ensure_doc`, `wrapper::read_for_editing`), with
line feeds alone and the file's line endings remembered (E9,
`editor::Buffer::from_file`). Every page of that file edits and previews
that one text; the pages never talk to each other, and Rust sends each
editor page the text when another changed it (`edited`). A file's text is
dropped when no page of the rows shows it any more, by its key, the
address and whether a link made it (`prune_docs`):
closing the last page that shows a file with unsaved edits asks first
("Closing with unsaved edits"), so edits are lost there only once the
user has said Discard, and so does leaving it in its own place (an
address typed over it, Home, a link in its preview followed there).
These lose them without asking:

- AppKit's `terminate:` from outside the menu bar (the Dock's Quit,
  logging out), and a termination signal (D226; "Closing with unsaved
  edits" says why).

Back and Forward act only on a web page's view (`user_load`), so on a
Markdown page they change nothing, and lose nothing. Nothing of the text
is ever written but by Save As…, to the file the user chose in its panel.

**Reload** (E8) renders the page's preview again from the text being
edited, if any, without reading the file (`reload_markdown`, above),
once the question about unsaved edits, if the file has any, is answered
(`reload_asked`, "Closing with unsaved edits"); in
a split's preview it is a render as any other, by E2's rule (with one
running, one more is due, rather than a second reload under way, whose
request the page's one serving would refuse). Where the file's text
couldn't be read, Reload reads it again.

The test log names each step: `markdown-mode` (a page's mode, and the
mode it had), `editor-ready` (an editor's page loaded), `markdown-doc` (a file's text read, or why not),
`editor` (what Rust answered an editor's message: `changed`, `sent`,
`stale` or nothing, `asked`), `render-start` and `render-end` (a
preview's render, and whether it is a split's, `live`), and
`markdown-render` (the page served, `wrapper/mod.md`).

```rust
enum Doc {
    Reading { page: String, gen: u64 },
    Ready { buffer: editor::Buffer, endings: editor::LineEndings },
    Failed(String),
}

type DocKey = (String, bool);

impl MarkdownView {
    fn doc_key(&self) -> DocKey {
        (self.url.clone(), self.reach.is_judged())
    }
}

impl Browser {
    fn doc_text(&self, key: &DocKey) -> Option<std::sync::Arc<str>> {
        match self.docs.get(key) {
            Some(Doc::Ready { buffer, .. }) => Some(buffer.text().into()),
            _ => None,
        }
    }

    fn doc_notice(&self, key: &DocKey) -> &str {
        match self.docs.get(key) {
            Some(Doc::Failed(why)) => why,
            _ => "",
        }
    }
}
```

`sync_markdown` brings a running Markdown page's views to its mode, as
above, and sends its editor page the bar's state when that changed.
`sync_markdown_view` does it for a view not yet running (`open_markdown`)
or taken out of `running` for it: it builds the editor's page unless the
page is a split's preview, and the preview in Preview and a split's
preview, and renders the preview when the page switches to it from an
editing mode. It puts the view in `running` if it has either view, and
says whether it did. A view that fails to build is reported as any
view's (`open_failed`), and the page goes on with the other.

```rust
impl Browser {
    fn sync_markdown(&mut self, id: &str) {
        if let Some(Running::Markdown(m)) = self.running.remove(id) {
            self.sync_markdown_view(id, *m, false);
        }
    }

    fn sync_all_markdown(&mut self) {
        let ids: Vec<String> = self.running.iter().filter(|(_, r)| matches!(r, Running::Markdown(_))).map(|(id, _)| id.clone()).collect();
        for id in ids {
            self.sync_markdown(&id);
        }
    }

    fn sync_markdown_view(&mut self, id: &str, mut m: MarkdownView, opening: bool) -> bool {
        use ui::Mode;
        let mode = self.ui.rows.page(id).map_or(Mode::Preview, |p| ui::mode_of(&self.modes, p));
        let was = m.mode;
        m.mode = mode;
        if opening || was != mode {
            testlog::event!("markdown-mode", { "entry": id, "mode": mode, "was": was, "opening": opening });
        }
        let editing = |mode| matches!(mode, Mode::Edit | Mode::SplitEdit);
        if editing(mode) {
            self.ensure_doc(id, &m);
        }
        if mode != Mode::SplitPreview && m.editor.is_none() {
            match wrapper::build_editor(&self.container, &m.to) {
                Ok(view) => m.editor = Some(EditorView { view, text: editor::PageText::default(), ready: false, bar: None }),
                Err(e) => open_failed(id, "markdown editor failed", e),
            }
        }
        if matches!(mode, Mode::Preview | Mode::SplitPreview) {
            let text = self.doc_text(&m.doc_key());
            let live = mode == Mode::SplitPreview;
            match &mut m.preview {
                Some(p) if !opening && editing(was) => render(id, p, text, live),
                Some(_) => {}
                None => {
                    if let Some(mut p) = self.build_preview(id, &m, text) {
                        if live {
                            p.renders.changed();
                        }
                        testlog::event!("render-start", { "entry": id, "live": live, "first": true });
                        m.preview = Some(p);
                    }
                }
            }
        }
        if m.editor.is_none() && m.preview.is_none() {
            return false;
        }
        let notice = m.saved_notice.as_deref().unwrap_or_else(|| self.doc_notice(&m.doc_key()));
        let bar = editor::Bar::of(mode, self.ui.rows.lane_has_room(id), notice);
        if let Some(e) = m.editor.as_mut().filter(|e| e.ready && e.bar.as_ref() != Some(&bar)) {
            let _ = e.view.evaluate_script(&editor::ToEditor::Bar(bar.clone()).script());
            e.bar = Some(bar);
        }
        self.running.insert(id.to_string(), Running::Markdown(Box::new(m)));
        true
    }
}
```

`render` starts one render of a preview: the text to render from (the
file's, with none), and the view asked to load its page again, which its
handler then renders (`markdown::Serving`). A split's (`live`) follows E2
(`Renders::changed`): with one running, it only notes that one more is
due. `rendered` is the end of one, whichever way it ended
(`ViewEvent::Rendered`: the page served, served as refused, refused,
answered busy, or the view's web process gone): if one more is due, it
starts now, from the text as it is now. So a render that came to nothing
doesn't keep the next one waiting for the page's life. The engine's reload keeps the page's scroll position, so a
preview stays where the user had scrolled it as it redraws (E2; the
preview runs no script that could keep it).

```rust
fn render(id: &str, p: &mut Preview, text: Option<std::sync::Arc<str>>, live: bool) {
    if live && !p.renders.changed() {
        testlog::event!("render-held", { "entry": id });
        return;
    }
    testlog::event!("render-start", { "entry": id, "live": live, "first": false });
    p.serving.set_text(text);
    let _ = p.view.reload();
}

impl Browser {
    fn rendered(&mut self, id: &str, how: &str) {
        let Some(Running::Markdown(m)) = self.running.get(id) else { return };
        let text = self.doc_text(&m.doc_key());
        let Some(Running::Markdown(m)) = self.running.get_mut(id) else { return };
        let Some(p) = m.preview.as_mut().filter(|p| p.renders.running()) else { return };
        testlog::event!("render-end", { "entry": id, "how": how });
        if p.renders.ended() {
            testlog::event!("render-start", { "entry": id, "live": true, "first": false });
            p.serving.set_text(text);
            let _ = p.view.reload();
        }
    }
}
```

`ensure_doc` starts reading a file's text for the editor, unless it is
read, being read, or couldn't be: a read whose page has stopped since
(its answer would come to a view that is gone, and be dropped) is started
again. `markdown_read` takes the answer: the text, as the editor holds it
(`Buffer::from_file`), or why there is none; each ready editor page of
that file is sent it, and its bar the notice, if any. A read that
failed stays failed for the file, with its notice, until the user asks
again: Edit, or Reload, starts the read once more (`retry_doc`, from
`set_mode` and `reload_markdown`), never on its own.

```rust
impl Browser {
    fn ensure_doc(&mut self, id: &str, m: &MarkdownView) {
        let alive = |page: &String, gen: u64| (page == id && gen == m.gen) || self.running.get(page).is_some_and(|r| r.gen() == gen);
        match self.docs.get(&m.doc_key()) {
            Some(Doc::Reading { page, gen }) if !alive(page, *gen) => {}
            Some(_) => return,
            None => {}
        }
        self.docs.insert(m.doc_key(), Doc::Reading { page: id.to_string(), gen: m.gen });
        wrapper::read_for_editing(&m.reader, m.reach.clone(), m.url.clone(), &m.to);
    }

    fn markdown_read(&mut self, key: DocKey, read: Result<Vec<u8>, String>) {
        let url = key.0.as_str();
        if !matches!(self.docs.get(&key), Some(Doc::Reading { .. })) {
            return;
        }
        let doc = match read {
            Ok(bytes) => match editor::Buffer::from_file(&bytes) {
                Some((buffer, endings)) => Doc::Ready { buffer, endings },
                None => Doc::Failed("This file is too large to edit: it is over 4 MB.".to_string()),
            },
            Err(why) => Doc::Failed(why),
        };
        let crlf = matches!(doc, Doc::Ready { endings: editor::LineEndings::Crlf, .. });
        testlog::event!("markdown-doc", { "url": url, "judged": key.1, "ready": matches!(doc, Doc::Ready { .. }), "crlf": crlf });
        self.docs.insert(key.clone(), doc);
        if let Some(Doc::Ready { buffer, .. }) = self.docs.get(&key) {
            for r in self.running.values_mut() {
                let Running::Markdown(m) = r else { continue };
                let same = m.doc_key() == key;
                if let Some(e) = m.editor.as_mut().filter(|e| e.ready && same) {
                    let _ = e.view.evaluate_script(&e.text.text(buffer).script());
                }
            }
        }
        self.sync_all_markdown();
    }

    fn retry_doc(&mut self, url: &str) {
        for key in [(url.to_string(), false), (url.to_string(), true)] {
            if matches!(self.docs.get(&key), Some(Doc::Failed(_))) {
                testlog::event!("markdown-doc-retry", { "url": url, "judged": key.1 });
                self.docs.remove(&key);
            }
        }
    }

    fn prune_docs(&mut self) {
        let rows = self.ui.rows.rows();
        let pages = rows.iter().flat_map(|r| &r.pages);
        let shown: std::collections::HashSet<DocKey> = pages.map(|p| self.page_doc_key(&p.id, &p.url)).collect();
        self.docs.retain(|key, _| shown.contains(key));
        let held: std::collections::HashSet<&str> = self.ui.rows.rows().iter().flat_map(|r| &r.pages).map(|p| p.url.as_str()).collect();
        self.sources.retain(|url, _| held.contains(url.as_str()));
        let ids: std::collections::HashSet<&str> = self.ui.rows.rows().iter().flat_map(|r| &r.pages).map(|p| p.id.as_str()).collect();
        self.ui.agents.retain(|id, _| ids.contains(id.as_str()));
    }
}
```

`handle_editor` is one message from a page's editor (`ViewEvent::Editor`),
as it read, or `None`. With the file's text, Rust answers it
(`PageText::answer`): the page is sent what it is owed, an edit applied
goes to the file's other pages (`edited`), and a button is acted on
(`ask`). Before the text is read, or where it couldn't be, an edit can't
come (the text area takes no typing until it has a text) and is
dropped; the buttons still act. `ready` marks the page ready, so it is
sent the bar's state, and the text once there is one.

```rust
impl Browser {
    fn handle_editor(&mut self, id: &str, message: Option<EditorMessage>) {
        let Some(Running::Markdown(m)) = self.running.get_mut(id) else { return };
        let key = m.doc_key();
        let Some(e) = m.editor.as_mut() else { return };
        if matches!(message, Some(EditorMessage::Ready {})) {
            testlog::event!("editor-ready", { "entry": id });
            e.ready = true;
            e.bar = None;
        }
        let answer = match self.docs.get_mut(&key) {
            Some(Doc::Ready { buffer, endings }) => {
                let answer = e.text.answer(buffer, message);
                testlog::event!("editor", {
                    "entry": id, "answer": answer_name(&answer), "epoch": e.text.epoch(), "crlf": *endings == editor::LineEndings::Crlf,
                });
                answer
            }
            _ => match message.as_ref().and_then(EditorMessage::ask) {
                Some(ask) => editor::Answer::Asked(ask),
                None => editor::Answer::Nothing,
            },
        };
        match answer {
            editor::Answer::Send(to) => {
                let _ = e.view.evaluate_script(&to.script());
            }
            editor::Answer::Changed => self.edited(id, &key),
            editor::Answer::Asked(ask) => self.ask(id, ask),
            editor::Answer::Nothing => {}
        }
        self.sync_markdown(id);
    }

    fn edited(&mut self, id: &str, key: &DocKey) {
        let Some(Doc::Ready { buffer, .. }) = self.docs.get(key) else { return };
        let text: std::sync::Arc<str> = buffer.text().into();
        for (page, r) in self.running.iter_mut() {
            let Running::Markdown(m) = r else { continue };
            if m.doc_key() != *key {
                continue;
            }
            if page != id {
                if let Some(e) = m.editor.as_mut().filter(|e| e.ready) {
                    let _ = e.view.evaluate_script(&e.text.text(buffer).script());
                }
            }
            if m.mode == ui::Mode::SplitPreview {
                if let Some(p) = m.preview.as_mut() {
                    render(page, p, Some(text.clone()), true);
                }
            }
        }
    }
}

fn answer_name(answer: &editor::Answer) -> &'static str {
    match answer {
        editor::Answer::Nothing => "nothing",
        editor::Answer::Changed => "changed",
        editor::Answer::Send(_) => "sent",
        editor::Answer::Asked(_) => "asked",
    }
}
```

`ask` acts on the bar's buttons, by the page's mode, and on nothing a
greyed button would do (the page greys them, but Rust decides); and on
none of them while the page is held by the question about its unsaved
edits (`unsaved_busy`), which is drawn over one of its two views: in
Preview its bar, above the box, could otherwise change its mode under
the question, or open a second save.

- **Edit** from Preview, and **Preview** from Edit: the page's mode
  changes (`set_mode`). `toggle_preview` is the same, from the key and
  the menu item (⇧⌘P, Ctrl+Shift+P; `ui::Command::TogglePreview`), on the
  focused page.
- **Split** from either: the page becomes a split's editor, and a new
  page of the same file, right after it in its lane, the split's preview
  (`ui::Navigator::split_beside`), if the lane has room. The preview is
  the editor's page's file at its address, so it takes the page's mark
  (`judged`) too, if it was made from a link: it is checked as it opens,
  refused if the name now leads elsewhere, and saved with its `link`
  (the review of 5e7d9a9: unmarked, a swapped file's preview rendered
  where it led). From a split's
  editor it unsplits: the preview beside it is closed, as its × would
  close it, and the editor is left in Edit (`unsplit`).
- **Save As…**, from any mode: the page's text is written where the
  system's save panel chooses (`save_as`, "Save As", below).

`split_partner` is a split's other half (`apply_as` keeps the pairs
whole, so it is the page beside). A page the user names (an address
typed into it, `navigate_user`) loses its link mark, and so does its
split's other half at the same address, whose view is built again
unmarked: the two show one file, named by the user (the review of
ed2961e).

```rust
impl Browser {
    fn ask(&mut self, id: &str, ask: Ask) {
        use ui::Mode;
        if self.unsaved_busy(id) {
            testlog::event!("editor-ask-held", { "entry": id, "ask": format!("{ask:?}") });
            return;
        }
        let Some(page) = self.ui.rows.page(id) else { return };
        let (mode, url) = (ui::mode_of(&self.modes, page), page.url.clone());
        testlog::event!("editor-ask", { "entry": id, "ask": format!("{ask:?}"), "mode": mode });
        match (ask, mode) {
            (Ask::Edit, Mode::Preview) => self.set_mode(id, Mode::Edit),
            (Ask::Preview, Mode::Edit) => self.set_mode(id, Mode::Preview),
            (Ask::Split, Mode::SplitEdit) => {
                if let Some(preview) = self.split_partner(id) {
                    self.close_page(&preview);
                }
            }
            (Ask::SaveAs, _) => {
                self.save_as(id, None);
            }
            (Ask::Split, Mode::Edit | Mode::Preview) => {
                if let Some(new) = self.ui.rows.split_beside(id) {
                    if let Some(mark) = self.judged.get(id).filter(|(at, _)| *at == url).cloned() {
                        self.judged.insert(new.clone(), mark);
                    }
                    self.modes.insert(id.to_string(), (url.clone(), Mode::SplitEdit));
                    self.modes.insert(new.clone(), (url, Mode::SplitPreview));
                    testlog::event!("markdown-split", { "editor": id, "preview": new });
                    self.apply();
                }
            }
            _ => {}
        }
    }

    fn split_partner(&self, id: &str) -> Option<String> {
        self.ui.rows.rows().into_iter().find_map(|r| {
            let at = r.pages.iter().position(|p| p.id == id)?;
            let other = match ui::mode_of(&self.modes, &r.pages[at]) {
                ui::Mode::SplitEdit => r.pages.get(at + 1),
                ui::Mode::SplitPreview => r.pages.get(at.checked_sub(1)?),
                ui::Mode::Edit | ui::Mode::Preview => None,
            }?;
            Some(other.id.clone())
        })
    }

    fn set_mode(&mut self, id: &str, mode: ui::Mode) {
        let Some(url) = self.ui.rows.page(id).map(|p| p.url.clone()) else { return };
        if mode == ui::Mode::Edit {
            self.retry_doc(&url);
        }
        if mode == ui::Mode::Preview {
            self.modes.remove(id);
        } else {
            self.modes.insert(id.to_string(), (url, mode));
        }
        self.sync_markdown(id);
        self.save();
        self.arrange();
        self.push_bar();
    }

    fn toggle_preview(&mut self) {
        let Some(page) = self.ui.rows.focused_page() else { return };
        if !matches!(self.running.get(&page.id), Some(Running::Markdown(_))) {
            return;
        }
        let id = page.id.clone();
        if self.unsaved_busy(&id) {
            return;
        }
        let Some(page) = self.ui.rows.page(&id) else { return };
        match ui::mode_of(&self.modes, page) {
            ui::Mode::Edit => self.set_mode(&id, ui::Mode::Preview),
            ui::Mode::Preview => self.set_mode(&id, ui::Mode::Edit),
            ui::Mode::SplitEdit | ui::Mode::SplitPreview => {}
        }
    }
}
```

### Save As

A Markdown page's Save As… (its bar's button, ⌘S or Ctrl+S, the menus'
Save As…; W5 task 3; D281, D285 and D292) writes
the page's text to a file the user chooses in the system's save panel
(`wrapper::Container::choose_save`), the file the page opened included,
once the panel has warned that it will be replaced (D285): Mako has no
separate Save. All three act on every Markdown page, in every
mode, the same way. `save_as` first reads again a file whose text
couldn't be read, as Edit and Reload do (`retry_doc`; the user asked),
then opens the panel in the downloads folder (`wrapper::downloads_folder`,
the one Settings names or the system's) with the file's own name in it (a
new document's `Untitled.md`), and numbers the save from the run's count
(`closing.saves`). One panel at a time (`closing.choosing`): a Save As
while one is up does nothing (logged `save-as-skipped`), and neither does
one whose panel isn't shown; each says so (`false`). In a test-hooks
build, `MAKO_TEST_SAVE_CHOICE` answers in the panel's place
(`test_save_choice`: a JSON list of answers, one taken per Save As; `*`
is the panel's own folder and name, an empty one Cancel; with none left
the panel is shown).

The panel's answer (`AppEvent::SaveChosen`, `save_chosen`) is taken only
for the save it numbered, and only while the page's view is the one that
asked (its generation). Cancel, or a view gone, writes nothing. Otherwise
the text is the one being edited, if the file is (`docs`, ready), and
else the file's, read on the page's reader for that save alone
(`wrapper::SaveText::File`): a save never makes a text for the file, so a
page in Preview goes on rendering the file as it is now. The bytes are
the text with the file's line endings put back (E9,
`editor::Buffer::bytes`), written on the page's reader where the panel
chose, all or nothing (`wrapper::save_as`), through a symbolic link to
the file it names (D292).

Its end (`ViewEvent::Saved`, `markdown_saved`) is said in the page's
bar (`saved_notice`, cleared when the next Save As starts): nothing for
a file written, and "The file couldn't be saved: …" with the reason for
a failure. A save is not a download: the right pane's Downloads doesn't
list it.

A save of the text being edited notes the text's revision and key
(`closing.writing`, by its number), and once it has been written whole
tells that text it is saved up to there (`editor::Buffer::saved_up_to`),
so its edits are no longer unsaved ("Closing with unsaved edits"); a
failed one changes nothing. A save over the file the page opened is no
different. Texts are shared by key (`DocKey`: the page's address, and
whether a link made it; D236), so the pages that share the saved text,
those of the same address and the same judgement, are marked saved with
it and go on showing it, now the file's. A known limit: any other page
whose file the save wrote is not told. That is a page that reached the
same file another way, by another address (a symbolic link's path and
the real path) or made from a link where the saved page was named (or
the other way round), and a page of a different file the save replaced
(a new document, or another file's page, saved over `b.md` while `b.md`
is open in a page of its own). If such a page is being edited, it keeps
its old text and its own unsaved state, and its own next save writes
that text over the one just saved; if it isn't, it shows the file as it
is at its next render. Nor is anything said of changes another program
made to the chosen file since Mako read it: the save overwrites them
(B136; `wrapper/mod.md`, `save_to`). A Save As the question about
unsaved edits asked for is followed there too, through the panel
(`Choosing`) and the write (`Writing`), by the page, the step and the
view's generation it was asked over (`Follows`), not by the view.
`save_as` says whether the panel was opened (or answered by the hook).

```rust
struct Choosing {
    n: u64,
    page: String,
    gen: u64,
    follows: Option<Follows>,
}

impl Browser {
    fn save_as(&mut self, id: &str, follows: Option<Follows>) -> bool {
        if let Some(up) = &self.closing.choosing {
            testlog::event!("save-as-skipped", { "entry": id, "up": up.page });
            return false;
        }
        let Some(Running::Markdown(m)) = self.running.get_mut(id) else { return false };
        m.saved_notice = None;
        let (url, gen) = (m.url.clone(), m.gen);
        let name = m.reach.file().file_name().map_or_else(|| "Untitled.md".to_string(), |n| n.to_string_lossy().into_owned());
        self.retry_doc(&url);
        self.sync_all_markdown();
        self.closing.saves += 1;
        let n = self.closing.saves;
        self.closing.choosing = Some(Choosing { n, page: id.to_string(), gen, follows });
        let folder = wrapper::downloads_folder();
        testlog::event!("save-as-asked", { "entry": id, "n": n, "folder": folder, "name": name });
        let proxy = self.proxy.clone();
        let send = move |path| drop(proxy.send_event(AppEvent::SaveChosen { n, path }));
        #[cfg(feature = "test-hooks")]
        if let Some(answer) = test_save_choice() {
            let path = answer.map(|p| if p == "*" { folder.clone().unwrap_or_default().join(&name) } else { PathBuf::from(p) });
            testlog::event!("save-panel", { "state": "hook", "path": path });
            send(path);
            return true;
        }
        if !self.container.choose_save("Save As", folder.as_deref(), &name, send) {
            self.closing.choosing = None;
            return false;
        }
        true
    }

    fn save_chosen(&mut self, n: u64, path: Option<PathBuf>) {
        let Some(Choosing { page: id, gen, follows, .. }) = self.closing.choosing.take_if(|c| c.n == n) else { return };
        let running = match self.running.get(&id) {
            Some(Running::Markdown(m)) if m.gen == gen => Some(m),
            _ => None,
        };
        testlog::event!("save-as-chosen", { "entry": id, "n": n, "path": path, "running": running.is_some() });
        let (Some(path), Some(m)) = (path, running) else {
            return self.followed(follows, false);
        };
        let key = m.doc_key();
        let (text, revision) = match self.docs.get(&key) {
            Some(Doc::Ready { buffer, endings }) => (wrapper::SaveText::Edited(buffer.bytes(*endings)), Some(buffer.revision())),
            _ => (wrapper::SaveText::File, None),
        };
        wrapper::save_as(&m.reader, path, text, m.reach.clone(), &m.to, n);
        self.closing.writing.insert(n, Writing { key, revision, follows });
    }

    fn markdown_saved(&mut self, key: &wrapper::ViewKey, n: u64, saved: Result<PathBuf, String>) {
        testlog::event!("markdown-saved", { "entry": key.page, "n": n, "ok": saved.is_ok() });
        if let Some(Running::Markdown(m)) = self.running.get_mut(&key.page).filter(|r| r.gen() == key.gen) {
            m.saved_notice = saved.as_ref().err().map(|why| format!("The file couldn't be saved: {why}"));
            self.sync_markdown(&key.page);
        }
        if let Some(writing) = self.closing.writing.remove(&n) {
            self.wrote(writing, saved.is_ok());
        }
    }
}
```

```rust
#[cfg(feature = "test-hooks")]
fn test_save_choice() -> Option<Option<String>> {
    use std::collections::VecDeque;
    static LEFT: std::sync::Mutex<Option<VecDeque<String>>> = std::sync::Mutex::new(None);
    let mut left = LEFT.lock().ok()?;
    let queue = left.get_or_insert_with(|| {
        std::env::var("MAKO_TEST_SAVE_CHOICE")
            .ok()
            .and_then(|s| serde_json::from_str::<Vec<String>>(&s).ok())
            .unwrap_or_default()
            .into()
    });
    queue.pop_front().map(|p| (!p.is_empty()).then_some(p))
}
```

### Closing with unsaved edits

A file's text being edited has **unsaved edits** while an edit has been
applied to it since it was read or since the last Save As of it that
succeeded (`editor::Buffer::unsaved`, the one rule; "Save As" tells
the text of each save that succeeds). Before such edits would be
lost, the browser asks, as TextEdit asks before closing a document
(W5 task 4): **Save As…**, **Discard** or **Cancel**
(`editor::Question`), in the box a page's dialog is drawn in, over the
page's view that stands for it (`MarkdownView::main`: the editor in
Edit, the preview in Preview; `wrapper::ask_unsaved`). Return is
Save As… and Escape Cancel; Discard is the pointer's. Before it asks,
the page's lane is selected with the page focused, so the box is seen
and has the keyboard.

What asks, and what follows each answer:

- **Closing a page** (its × in the Sidebar, ⌘W / Ctrl+W, which closes
  the active page and its lane with it when it is alone there;
  `close_asked`) asks only when it is the last page of the rows showing
  the file's text: no other page has the same file by the same key
  (`DocKey`, `page_doc_key`, the address and whether a link made it,
  whether or not its view is running). So closing one half of a split
  asks nothing; the other half still shows the text, and holds the
  edits. A half closed by Split (unsplitting) or by a shell's end is not
  the user's close, and never asks.
- **Leaving a page** (W5 task 12, the Human's ruling E of 2026-12-05;
  `leave_asked`) asks as closing it does, whenever the change would leave
  a text with unsaved edits shown by no page. `leave_asked` is given
  every page the change gives another text: the page left, and, for an
  address typed over a split half, its other half when that half is a
  link's page of the same file, which the address takes out of `judged`
  with it (so both would drop the link's text). It asks over the page
  typed in if that page holds the text, else over the page that does.
  The changes: an address typed or dropped in the bar, or a suggestion
  chosen, over it
  (`navigate_user`, which asks once the address has passed its checks:
  a refused address leaves the page under its error page, and asks
  nothing), Home (`go_home`: the launcher in its place, or the home
  address, typed as above, `field` false), and a link in its preview to another
  Markdown file, followed in its place (`open_markdown_here`). A new
  document (`mako-new:N`) is asked about the same way. Back and Forward
  never leave a Markdown page: they act only on a web page's view
  (`user_load`, `focused_view`), and Back from an error page over a
  Markdown page only takes the error page away (`back_of`). The step
  is kept (`closing.leaving`, a `Leaving`: the `Leave`, the page it acts
  on, every page it changes, and the generation of the view it was asked
  over) to be taken again.
- **Reload** of a Markdown page (E8; `reload_asked`) asks whenever its
  file has unsaved edits, the last page showing it or not: Discard drops
  the one text every page of that file edits.
- **Closing the window** (`close_window`), and **Quit** (⌘Q in the
  Mac's app menu, Ctrl+Q or the ☰ menu's foot on Linux, W5 tasks 10 and
  11; "The browser's commands"), asks about each file with
  unsaved edits in turn (the files in the order of their first pages in
  the rows), one question each, over a page that shows the file: the one
  already held for it, if any, else one whose Markdown view is running,
  else the first in the rows, whose lane is then selected so its view is
  built. So it asks as a Mac document app asks about each document as
  it quits (TextEdit's Review Changes): one question per file can say
  which file it means, where one question listing them would need a box
  of its own. Cancel on any of them stops the quit, and the browser stays
  as it is. With none left, the browser saves and ends (`closing.ending`,
  which `handle_event` returns). A termination signal asks nothing
  ("The event loop"), and neither does AppKit's `terminate:` from outside
  the menu bar (the Dock's Quit, logging out), which tao's application
  delegate carries out, which the browser hears of only as the loop's
  end, too late to ask ("The program"): edits are lost there.

Then:

- **Save As…** opens the save panel, as the bar's Save As… does
  ("Save As"), and waits: once the text has been written whole, the
  step that asked is taken again (`unsaved_then`; a page left is shown
  again first, so the step acts on it whatever was selected meanwhile),
  which asks again only if an edit came while the save ran, so the edits
  it didn't write aren't lost unasked. If nothing is written (the
  panel's Cancel, the file the page opened chosen, a write that failed,
  or a panel that couldn't be shown), the step is not taken: the page
  stays, its bar says why (for all but Cancel), a quit stops, and a
  leave ends as Cancel ends it, so an address typed in the bar's field
  is given back to the field.
- **Discard** drops the file's text (`discard`): every page editing the
  file reads it again from disk (`ensure_doc`), and the step is taken
  again, which now asks nothing. A new document has no file: its text
  is made empty at once, with nothing read, and its pages keep their
  mode, so Reload's Discard leaves the page open in Edit, emptied.
- **Cancel** does nothing, and stops a quit. Leaving from the bar's
  field, the field opens again over the page, with the keyboard
  (`open_address_with`), holding what the step would have opened, as a
  browser's field keeps what was typed when the page's own leave prompt
  is cancelled. For an address typed, that is the text sent, with the
  caret, or the selection, exactly where it was when Return was pressed
  (the Human's ruling, W5 task 12), so nothing moves under the user. For
  a suggestion chosen under the field, it is the row's stored address or
  its search's query, a text the caret was never in, so the caret is at
  its end. An address dropped on the bar, or Home, leaves the field
  shut. Nothing else is changed.

While its question is up, or its Save As is open or being written, the
page is held (`unsaved_busy`): a second close or Reload of it, its bar's buttons
and the toggle do nothing, and so does a navigation of it (an address
typed, dropped or chosen, Home, a link followed), and no error page is
put over it (`show_error_page`), as a document with a sheet takes
nothing else. A leave holds every page it would change, whichever of
them its question is over (`Leaving`'s `pages`: the page typed in and,
for an address typed over a split half, the other half whose link mark
it clears), so nothing done there can race the kept step. A request on a
held page is dropped, not queued: an address typed over it is not given
back to the field, and the drop is logged (`unsaved-held`, with the page
and the page whose question or Save As holds it).
A second reason to ask about a page already asked takes the first's
place, with no second question. A quit asks about one file at a time, so
it takes a page's question only when it reaches that page's file, and
then asks over that page: the close, Reload or leave asked there becomes
the quit's question, a leave's kept step is dropped, and Cancel then
stops the quit without opening the field again. Until then the earlier
question stays up as it was, and its answer does what it would have
done. The page's view may go while it is held
(a navigation building a new view, or a flip of the switch ending it):
the hold goes with the view (`unsaved_view_gone`, from `stop`). A
question up goes with it as Cancel: a quit stops, and a leave's step is
dropped without opening the field again or showing a page, so nothing
navigates while a flip is ending the views. A Save As under way goes
on: a panel still up is answered as ever, but writes nothing once its
view is gone (`save_chosen`), and a write goes on to its end (`wrote`).
Either way its step is taken, or stopped if nothing was written, as
above (`followed`), only if the view that asked still runs, or if the
step is the quit's, which is the window's: the quit then asks again
about whatever is still unsaved, or stops. A close, a Reload or a leave
whose view went is neither taken nor stopped, whether anything was
written or not (logged `unsaved-gone`): the leave's kept step is
dropped if it is still the one that view's question kept (`Leaving`'s
`gen`), and left alone if the page has been asked about again since,
over its new view, so the old write never acts on the new question.

The test log names each step: `unsaved-asked` (the page, why: `close`,
`reload`, `quit` or `leave`, and the file), `unsaved-answer` (the page and its
answer), `unsaved-wrote` (a save of the text written or not, and
whether it saved the text's edits), `unsaved-then` (the step taken
again), `unsaved-gone` (a step not taken, its view gone: whether its
write succeeded, and whether a leave's kept step was dropped),
`unsaved-held` (a request on a held page dropped, and the page whose
question or Save As holds it),
`markdown-discarded`, and `window-close` (the window closed with nothing
left to ask).

```rust
#[derive(Clone, Copy, PartialEq, Debug)]
enum Then {
    Close,
    Reload,
    Quit,
    Leave,
}

impl Then {
    fn name(self) -> &'static str {
        match self {
            Then::Close => "close",
            Then::Reload => "reload",
            Then::Quit => "quit",
            Then::Leave => "leave",
        }
    }
}

#[derive(Clone, Debug)]
enum Leave {
    Address { input: String, typed: bool, field: bool, selection: Option<ui::FieldSelection> },
    Home,
    Link { url: String },
}

struct Writing {
    key: DocKey,
    revision: Option<editor::Revision>,
    follows: Option<Follows>,
}

struct Follows {
    page: String,
    then: Then,
    gen: u64,
}

struct Leaving {
    slot: String,
    pages: Vec<String>,
    leave: Leave,
    gen: Option<u64>,
}

#[derive(Default)]
struct Closing {
    held: HashMap<String, (Then, u64)>,
    leaving: HashMap<String, Leaving>,
    writing: HashMap<u64, Writing>,
    choosing: Option<Choosing>,
    saves: u64,
    quitting: bool,
    ending: bool,
}
```

`page_doc_key` is a page's text's key, from the rows alone, as its view
gets it when it opens (`open_markdown`): its address, and whether `judged`
marks it at that address. `unsaved_doc` is a page's key if its file's
text has unsaved edits; `last_showing`, whether no other page of the
rows shows that text.

```rust
impl Browser {
    fn page_doc_key(&self, id: &str, url: &str) -> DocKey {
        (url.to_string(), self.judged.get(id).is_some_and(|(at, _)| at == url))
    }

    fn unsaved_doc(&self, id: &str) -> Option<DocKey> {
        let page = self.ui.rows.page(id)?;
        let key = self.page_doc_key(id, &page.url);
        matches!(self.docs.get(&key), Some(Doc::Ready { buffer, .. }) if buffer.unsaved()).then_some(key)
    }

    fn last_showing(&self, id: &str, key: &DocKey) -> bool {
        !self.ui.rows.rows().iter().flat_map(|r| &r.pages).any(|p| p.id != id && self.page_doc_key(&p.id, &p.url) == *key)
    }

    fn unsaved_held(&mut self, id: &str) -> bool {
        let Some(&(_, gen)) = self.closing.held.get(id) else { return false };
        if self.running.get(id).is_some_and(|r| r.gen() == gen) {
            return true;
        }
        self.closing.held.remove(id);
        false
    }

    fn unsaved_busy(&mut self, id: &str) -> bool {
        let held = if self.unsaved_held(id) {
            Some(id.to_string())
        } else {
            let overs: Vec<String> = self
                .closing
                .leaving
                .iter()
                .filter(|(over, leaving)| *over != id && leaving.pages.iter().any(|p| p == id))
                .map(|(over, _)| over.clone())
                .collect();
            overs.into_iter().find(|over| self.unsaved_held(over))
        };
        if let Some(held) = &held {
            testlog::event!("unsaved-held", { "entry": id, "held": held });
        }
        held.is_some()
    }
}
```

The three steps that may ask. `close_asked` says whether it closed the
page in the rows, for its caller to apply, as `Navigator::close` does.

```rust
impl Browser {
    fn close_asked(&mut self, id: &str) -> bool {
        if self.unsaved_busy(id) {
            return false;
        }
        match self.unsaved_doc(id) {
            Some(key) if self.last_showing(id, &key) => {
                self.ask_unsaved(id, Then::Close);
                false
            }
            _ => self.ui.rows.close(id),
        }
    }

    fn reload_asked(&mut self, id: &str) {
        if self.unsaved_busy(id) {
            return;
        }
        match self.unsaved_doc(id) {
            Some(_) => self.ask_unsaved(id, Then::Reload),
            None => self.reload_markdown_page(id),
        }
    }

    fn leave_asked(&mut self, moves: &[(String, Option<DocKey>)], leave: Leave) -> bool {
        if moves.iter().any(|(id, _)| self.unsaved_busy(id)) {
            return true;
        }
        let pages: Vec<(String, String)> = self.ui.rows.rows().iter().flat_map(|r| &r.pages).map(|p| (p.id.clone(), p.url.clone())).collect();
        let kept = |key: &DocKey| {
            pages.iter().any(|(id, url)| match moves.iter().find(|(m, _)| m == id) {
                Some((_, to)) => to.as_ref() == Some(key),
                None => self.page_doc_key(id, url) == *key,
            })
        };
        let lost = moves.iter().find_map(|(id, _)| self.unsaved_doc(id).filter(|key| !kept(key)).map(|key| (id.clone(), key)));
        let Some((at, key)) = lost else { return false };
        let slot = moves[0].0.clone();
        let over = if self.unsaved_doc(&slot).as_ref() == Some(&key) { slot.clone() } else { at };
        let (pages, gen) = (moves.iter().map(|(id, _)| id.clone()).collect(), self.running.get(&over).map(Running::gen));
        self.closing.leaving.insert(over.clone(), Leaving { slot, pages, leave, gen });
        self.ask_unsaved(&over, Then::Leave);
        true
    }

    fn close_window(&mut self) -> bool {
        self.closing.quitting = true;
        self.quit_next();
        self.closing.ending
    }

    fn quit_next(&mut self) {
        if !self.closing.quitting {
            return;
        }
        let pages: Vec<String> = self.ui.rows.rows().iter().flat_map(|r| &r.pages).map(|p| p.id.clone()).collect();
        let next = pages.iter().find_map(|id| self.unsaved_doc(id)).map(|key| {
            let showing: Vec<&String> = pages.iter().filter(|id| self.unsaved_doc(id).as_ref() == Some(&key)).collect();
            let held = showing.iter().find(|id| self.closing.held.contains_key(id.as_str()));
            let running = showing.iter().find(|id| matches!(self.running.get(id.as_str()), Some(Running::Markdown(_))));
            held.or(running).or(showing.first()).map_or_else(String::new, |id| id.to_string())
        });
        match next {
            Some(id) => self.ask_unsaved(&id, Then::Quit),
            None => {
                self.save();
                testlog::event!("window-close", {});
                self.closing.ending = true;
            }
        }
    }
}
```

`ask_unsaved` shows the page and asks over it, first taking away what
would hide it, whatever asked (a close, Reload, a quit, leaving): an
error page over it, as Back would (`clear_refusal`; a refused address
typed over the page and then a valid one, or Ctrl+Q over the error
page), and another page's full screen (`leave_full_screen`: the page
is asked to leave it as by its own `exitFullscreen`; the browser counts
it full screen until WebKit reports it left, and then lays it out in its
row again, so if WebKit never leaves, the browser still knows the page
is full screen). A page already held takes
the new step in place of its old one, with no second question. A page
whose view can't be built, or can't ask, is not closed, and a quit stops.

```rust
impl Browser {
    fn ask_unsaved(&mut self, id: &str, then: Then) {
        if self.unsaved_held(id) {
            if let Some(held) = self.closing.held.get_mut(id) {
                held.0 = then;
            }
            if then != Then::Leave {
                self.closing.leaving.remove(id);
            }
            return;
        }
        self.leave_full_screen(id);
        self.clear_refusal(id);
        self.show_page(id);
        let Some(Running::Markdown(m)) = self.running.get(id) else {
            return self.unsaved_stopped(id, then);
        };
        let name = m.reach.file().file_name().map_or_else(|| m.url.clone(), |n| n.to_string_lossy().into_owned());
        let (to, gen) = (m.to.clone(), m.gen);
        let asked = wrapper::ask_unsaved(m.main(), &editor::Question::of(&name), Box::new(move |answer| to.send(ViewEvent::Unsaved(answer))));
        if !asked {
            return self.unsaved_stopped(id, then);
        }
        wrapper::focus(m.main());
        testlog::event!("unsaved-asked", { "entry": id, "then": then.name(), "file": name });
        self.closing.held.insert(id.to_string(), (then, gen));
    }

    fn leave_full_screen(&mut self, id: &str) {
        let Some(page) = self.full_screen.clone().filter(|p| p != id) else { return };
        if let Some(running) = self.running.get(&page) {
            wrapper::leave_full_screen(running.view());
        }
    }

    fn show_page(&mut self, id: &str) {
        let row = self.ui.rows.rows().iter().find(|r| r.pages.iter().any(|p| p.id == id)).map(|r| r.id.clone());
        if let Some(row) = row {
            self.ui.rows.choose(&row, Some(id));
            self.apply();
        }
    }

    fn unsaved_stopped(&mut self, id: &str, then: Then) {
        testlog::event!("unsaved-stopped", { "entry": id, "then": then.name() });
        match then {
            Then::Quit => self.closing.quitting = false,
            Then::Leave => {
                if let Some(Leaving { slot, leave: Leave::Address { input, field: true, selection, .. }, .. }) = self.closing.leaving.remove(id) {
                    self.show_page(&slot);
                    self.open_address_with(Some(&input), selection);
                }
            }
            Then::Close | Then::Reload => {}
        }
    }
}
```

`unsaved_answered` is the answer (`ViewEvent::Unsaved`); `wrote`, a
save of the text written or not ("Save As"); `followed`, the step a
Save As… answer waited on, taken or stopped once the panel or the write
has ended; `unsaved_view_gone`, a held page's view gone; `unsaved_then`,
the step taken again; `discard`, the file's text dropped.

```rust
impl Browser {
    fn unsaved_answered(&mut self, id: &str, answer: editor::Unsaved) {
        let Some((then, gen)) = self.closing.held.remove(id) else { return };
        testlog::event!("unsaved-answer", { "entry": id, "answer": format!("{answer:?}") });
        match answer {
            editor::Unsaved::Cancel => self.unsaved_stopped(id, then),
            editor::Unsaved::Discard => {
                self.discard(id);
                self.unsaved_then(id, then);
            }
            editor::Unsaved::SaveAs => {
                self.closing.held.insert(id.to_string(), (then, gen));
                if !self.save_as(id, Some(Follows { page: id.to_string(), then, gen })) {
                    self.closing.held.remove(id);
                    self.unsaved_stopped(id, then);
                }
            }
        }
    }

    fn wrote(&mut self, writing: Writing, ok: bool) {
        let saved = match (self.docs.get_mut(&writing.key), writing.revision) {
            (Some(Doc::Ready { buffer, .. }), Some(revision)) if ok => {
                buffer.saved_up_to(revision);
                !buffer.unsaved()
            }
            _ => false,
        };
        testlog::event!("unsaved-wrote", { "ok": ok, "saved": saved, "follows": writing.follows.as_ref().map(|f| &f.page) });
        self.followed(writing.follows, ok);
    }

    fn followed(&mut self, follows: Option<Follows>, ok: bool) {
        let Some(Follows { page: id, mut then, gen }) = follows else { return };
        if let Some(&(held, _)) = self.closing.held.get(&id).filter(|(_, g)| *g == gen) {
            then = held;
            self.closing.held.remove(&id);
        }
        let asking = self.running.get(&id).is_some_and(|r| r.gen() == gen);
        if !asking && then != Then::Quit {
            let mine = self.closing.leaving.get(&id).is_some_and(|l| l.gen == Some(gen));
            let dropped = then == Then::Leave && mine && self.closing.leaving.remove(&id).is_some();
            testlog::event!("unsaved-gone", { "entry": id, "then": then.name(), "ok": ok, "dropped": dropped });
            return;
        }
        match ok {
            true => self.unsaved_then(&id, then),
            false => self.unsaved_stopped(&id, then),
        }
    }

    fn unsaved_view_gone(&mut self, id: &str) {
        let Some(gen) = self.running.get(id).map(Running::gen) else { return };
        let Some(&(then, held)) = self.closing.held.get(id) else { return };
        if held != gen {
            return;
        }
        self.closing.held.remove(id);
        let writing = self.closing.writing.values_mut().filter_map(|w| w.follows.as_mut());
        let choosing = self.closing.choosing.as_mut().and_then(|c| c.follows.as_mut());
        let follows = writing.chain(choosing).find(|f| f.page == id && f.gen == gen);
        match follows {
            Some(follows) => follows.then = then,
            None if then == Then::Leave => {
                testlog::event!("unsaved-stopped", { "entry": id, "then": then.name() });
                self.closing.leaving.remove(id);
            }
            None => self.unsaved_stopped(id, then),
        }
    }

    fn unsaved_then(&mut self, id: &str, then: Then) {
        testlog::event!("unsaved-then", { "entry": id, "then": then.name() });
        match then {
            Then::Close => {
                if self.close_asked(id) {
                    self.apply();
                }
            }
            Then::Reload => self.reload_asked(id),
            Then::Quit => self.quit_next(),
            Then::Leave => {
                let Some(Leaving { slot, leave, .. }) = self.closing.leaving.remove(id) else { return };
                if self.ui.rows.page(&slot).is_none() {
                    return;
                }
                self.show_page(&slot);
                match leave {
                    Leave::Address { input, typed, field, selection } => {
                        self.navigate_user(&input, typed, field, selection);
                    }
                    Leave::Home => self.go_home(),
                    Leave::Link { url } => self.open_markdown_here(&slot, &url, None),
                }
            }
        }
    }

    fn discard(&mut self, id: &str) {
        let Some(key) = self.ui.rows.page(id).map(|p| self.page_doc_key(id, &p.url)) else { return };
        testlog::event!("markdown-discarded", { "url": key.0, "judged": key.1 });
        let gen = match self.running.get(id) {
            Some(Running::Markdown(m)) if self.new_documents.contains(&key.0) => Some(m.gen),
            _ => None,
        };
        if let Some(gen) = gen {
            self.docs.insert(key.clone(), Doc::Reading { page: id.to_string(), gen });
            return self.markdown_read(key, Ok(Vec::new()));
        }
        self.docs.remove(&key);
        self.sync_all_markdown();
    }
}
```

### A table

A web page whose address is a CSV, TSV, Parquet or Arrow IPC file's
(`grid::is_table`: a `file:` address ending in `.csv`, `.tsv`,
`.parquet`, `.arrow` or `.ipc`, and the reader's other names for them) opens in the
grid (W6, D228), and so does one whose address is a JSON file's that is
guessed a list of records or that the user asked to see as a table this
run (`Ui::shows_as_table`, below): one
of our own views (`wrapper::build_table`), whose page
(`assets/table/table.html`) is laid out as Excel's, and a reader
(`grid::Reader`), a thread that holds the file and answers the page. It
stays a web page in the navigator, with that address, so the file saves
it as a typed `file:` page always was, and a relaunch opens a CSV, TSV,
Parquet or Arrow file in the grid again, and guesses a JSON file again:
no new kind of page is written (`ui.md`'s `Kind` is unchanged).

A JSON page with no choice made this run is guessed (the Human,
2026-12-19): `open` marks it guessed (`Ui::guess_table`) and builds the
grid, whose reader is asked to guess (`grid::Json::Guess`). If the file
isn't a list of records, nor one object whose one key holds a list (which
opens as that list and says so), the reader answers `as-text`, having
read only the first characters or the object's scan; `table_reply` then marks the page as text (`Ui::guessed_text`,
only while it is still the guess) and builds its view again, a web
page's. So the browser's thread reads nothing of the file, as for every
table (D228), at the cost of a grid view built and dropped for each JSON
file that opens as text. A table the user asked for is opened as asked
(`Json::Table`), and a key chosen as that key (`Json::Key`).

Every way a table file comes ends here, in `open`, as a Markdown file's
does: typed, dropped on the address field or picked by Open File…
(`navigate_user`, which gives the page a new view rather than loading
the file in a web page's); dropped on the launcher (`dropped`, which
puts the address in the launcher's page and lets `apply` open it); and a link followed from a local web page, judged by
the rule for its links as one to a `.md` is (`wrapper::build_content_view`'s
`judge`), or from a Markdown page, wherever the table is
(`markdown::Reach::link`; D232 as extended, the Human, 2026-12-04), each
sent as `ViewEvent::OpenMarkdown` or `MarkdownBehind`, and opened by
`open_markdown_here` or as a waiting lane. A JSON file comes
the same ways it is typed or dropped, and is guessed (above); a link to
one from a page is followed in that page's view, as text, and guessed
only once the page's view is built again (a relaunch, or its lane
reopened). A typed JSON address whose file is missing or can't be read
shows the grid's page saying it can't be opened (`grid::Reply::Failed`),
where WebKit would show its own error. The page's title is the file's name, set here, as nothing
else gives it one, made inert as the grid's texts are (`grid::inert`): a
name's control and bidirectional characters show as their stand-ins in
the pane, and an ordinary name is unchanged.

The file is the page's address's, fixed as the view is built: the
grid's page never names a file, and its messages are asks for rows and
cells of the one its reader holds (`grid::GridMessage`), so it can read
no other. The data stays in Rust: the page is sent the columns, the
count, the rows it asks for as they come into view, and the value of the
cell selected (`grid::Reply`).

A table opened from a link (in the page's place, or as a lane that
waited) is noted in `judged`, as a Markdown page made that way is ("A
Markdown page"), and is opened `judged` by its reader for as long as it
keeps that address (`grid::Reader::open`, with `markdown::Reach::judged`):
if its name now leads elsewhere, the reader refuses it (`grid::Reply::Refused`)
and nothing of the file it leads to is read, and the table link's
refusal (`PageTableLink`, `moved_refusal`) is sent to main as the page's (`ViewEvent::Refused`),
which shows it in a notice if the page is focused. A judged table whose
address can't be placed (`Reach::of`) doesn't open, as a Markdown page
doesn't. A table the user named is opened by its name. `judged` outlives
a restart for a table as for a Markdown page: a restored table lane made
from a link is checked as it opens. The check catches a name that
now leads elsewhere (a symbolic link, at any part of the path); a file
put in its place under the same name (a copy, a hard link) is read, and
a swap made between the check and the open is answered as a file that
couldn't be read, not as a refusal.

Its `entry-opened` event names its kind, `table`, and whether it was
opened `judged`.

In a test-hooks build, `MAKO_TEST_COUNT_DELAY_MS` holds a count's reply
(`counted` or `count-failed`) that long in the reader's thread before it
is sent, as a long count would, so the tests can act (Ctrl+End, a click)
before the count is known, on a file of any size (`test_count_delay`).

```rust
impl Browser {
    fn open_table(&mut self, id: &str, gen: u64, to: &wrapper::ViewSender, url: &str) -> bool {
        let Some(path) = grid::table_path(url) else { return false };
        let judged = self.judged.get(id).filter(|(at, _)| at == url).map(|&(_, from)| moved_refusal(url, from));
        let reach = match judged {
            None => None,
            Some(_) => match viewer::markdown::Reach::of(url) {
                Some(reach) => Some(reach.judged()),
                None => return false,
            },
        };
        let view = match wrapper::build_table(&self.container, to, grid::is_json(url)) {
            Ok(v) => v,
            Err(e) => {
                open_failed(id, "table view failed", e);
                return false;
            }
        };
        chrome_nav(&view);
        if let Some(name) = path.file_name() {
            self.ui.rows.set_title(id, &grid::inert(&name.to_string_lossy()));
        }
        let replies = to.clone();
        let json = match self.ui.table_key(id) {
            Some(key) => grid::Json::Key(key),
            None if self.ui.guesses(id) => grid::Json::Guess,
            None => grid::Json::Table,
        };
        let reader = grid::Reader::open(path, reach, json, move |reply| {
            #[cfg(feature = "test-hooks")]
            test_count_delay(&reply);
            if let (grid::Reply::Refused { .. }, Some(why)) = (&reply, judged) {
                replies.send(ViewEvent::Refused(why));
            }
            replies.send(ViewEvent::TableReply(reply));
        });
        self.running.insert(id.to_string(), Running::Table(TableView { gen, view, reader, pending: Some(Vec::new()), filtering: 0, columns: None, removed: None, offered: Vec::new() }));
        testlog::event!("entry-opened", { "entry": id, "kind": "table", "url": url, "judged": judged.is_some() });
        true
    }
}
```

```rust
#[cfg(feature = "test-hooks")]
fn test_count_delay(reply: &grid::Reply) {
    if matches!(reply, grid::Reply::Counted { .. } | grid::Reply::CountFailed { .. }) {
        if let Some(ms) = std::env::var("MAKO_TEST_COUNT_DELAY_MS").ok().and_then(|s| s.parse::<u64>().ok()) {
            std::thread::sleep(std::time::Duration::from_millis(ms));
        }
    }
}
```

The grid's messages: once its page says it is ready, it is sent what the
reader has replied so far, and from then on each reply as it comes
(`table_reply`); its background is read, for the outline, as a
launcher's is. Its asks go to its reader. Each is logged for the tests
(`grid-ready`, `grid-ask`, a header's sort with its column as `sort`, a
filter with the length of its text as `filter`, not the text, and how
many choices it carries, a cancel as `cancel` with the filter last
asked, and a saved query's removal as `query-forget` and its Undo as
`query-restore`), and so
is each reply (`grid-reply`, what it answered and how many lines, a
sort's keys and the selected row's new place, a filter's rows kept and
the table's, the columns and choices said and the unread counts, a
question's columns and mismatches, a failure's or refusal's text, a
not-table's text and how many keys it offers, a guess's `as-text`, a
stopped filter's seq; not the file's text), whose
time the tests measure a scroll by.

The not-table page's two ways forward (`grid.md`, "The replies") are
main's, not the reader's. Open as text (`open-as-text`) is Open as Text
(`open_as_text`, below): it marks the page as text and builds its view
again, which `open` now builds as a web page's; it acts only on a JSON
page in the grid, and is logged as `open-as-text`.
Open "key" as a table (`open-key`, by its place in `offered`) keeps that
key with the mark (`Ui::open_key_as_table`) and builds the view again,
whose reader `open_table` opens on the key (`Ui::table_key`); it is
logged as `open-key-as-table`, with the place, not the key. Either one
that can't act (a place the reader never offered, as from a table
already opened on its key, which was offered nothing; Open as text on a
page not marked for the grid) changes nothing and is logged as
`open-key-ignored` or `open-as-text-ignored`.

In a test-hooks build, `grid-post` posts a message to Rust as the focused
grid's page does (`window.ipc.postMessage`), so a scenario can send what
the page's buttons never would.

A sort or a filter the reader refuses (`grid::Reply::SortRefused`,
`FilterRefused`: too large for the memory available now, Mako can't tell
how much memory it would need, or the read failed) is said in a notice
(`ui::NoticeKind::TableNotSorted`, `TableNotFiltered`, its text the
reader's), whether or not the table is still focused when the answer
comes: a first sort or filter of a large CSV file reads it whole, which
can take seconds. A filter whose text is wrong
(`grid::Reply::FilterFailed`) is no notice: the page's bar says it. The grid itself stays as it was. A refusal from a
table's earlier view (the page closed or reloaded since) never gets
here: its reader sends nothing once stopped (`grid.md`, "The reader"),
and an event from a view that is no longer the page's is dropped as
stale before it is handled.

```rust
impl Browser {
    fn handle_grid(&mut self, id: &str, message: grid::GridMessage) {
        let Some(Running::Table(t)) = self.running.get_mut(id) else { return };
        match message {
            grid::GridMessage::Ready {} => {
                testlog::event!("grid-ready", { "entry": id });
                for reply in t.pending.take().unwrap_or_default() {
                    let _ = t.view.evaluate_script(&reply.script());
                }
                self.push_queries(id);
                self.read_background(id);
            }
            grid::GridMessage::Rows { seq, from, to, left, right } => {
                testlog::event!("grid-ask", { "entry": id, "seq": seq, "from": from, "to": to, "left": left, "right": right });
                t.reader.ask(message);
            }
            grid::GridMessage::Cell { seq, row, col } => {
                testlog::event!("grid-ask", { "entry": id, "seq": seq, "row": row, "col": col });
                t.reader.ask(message);
            }
            grid::GridMessage::Sort { seq, col, row } => {
                testlog::event!("grid-ask", { "entry": id, "seq": seq, "sort": col, "row": row });
                t.reader.ask(message);
            }
            grid::GridMessage::Filter { seq, ref text, row, ref choose } => {
                testlog::event!("grid-ask", { "entry": id, "seq": seq, "filter": text.chars().count(), "row": row, "choose": choose.len() });
                t.filtering = seq;
                t.reader.ask(message);
            }
            grid::GridMessage::Cancel { seq } => {
                testlog::event!("grid-ask", { "entry": id, "seq": seq, "cancel": true, "asked": t.filtering });
                if cancels_filter(t.filtering, seq) {
                    t.reader.cancel(seq);
                }
            }
            grid::GridMessage::Forget { ref text } => {
                let removed = self.queries.remove(text);
                testlog::event!("query-forget", { "entry": id, "found": removed.is_some() });
                if let Some(removed) = removed {
                    t.removed = Some(removed);
                    self.queries_changed();
                }
            }
            grid::GridMessage::Restore { ref text } => {
                let removed = t.removed.take_if(|(_, q)| q.text == *text);
                let restored = removed.is_some_and(|(at, q)| self.queries.restore(at, q));
                testlog::event!("query-restore", { "entry": id, "restored": restored });
                if restored {
                    self.queries_changed();
                }
            }
            grid::GridMessage::OpenAsText {} => self.open_as_text(id),
            grid::GridMessage::OpenKey { index } => {
                let opened = t.offered.get(index).cloned().is_some_and(|key| self.ui.open_key_as_table(id, &key));
                if !opened {
                    testlog::event!("open-key-ignored", { "entry": id, "index": index });
                    return;
                }
                testlog::event!("open-key-as-table", { "entry": id, "index": index });
                self.stop(id);
                self.apply();
            }
        }
    }

    fn table_reply(&mut self, id: &str, reply: grid::Reply) {
        let Some(Running::Table(t)) = self.running.get_mut(id) else { return };
        match &reply {
            grid::Reply::Opened { rows, columns, names, .. } => {
                testlog::event!("grid-reply", { "entry": id, "type": "opened", "rows": rows, "columns": columns.len() });
                t.columns = Some(names.clone());
            }
            grid::Reply::Failed { message, .. } => testlog::event!("grid-reply", { "entry": id, "type": "failed", "message": message }),
            grid::Reply::NotTable { message, keys, raw, .. } => {
                testlog::event!("grid-reply", { "entry": id, "type": "not-table", "message": message, "keys": keys.len() });
                t.offered = raw.clone();
            }
            grid::Reply::Refused { message, .. } => testlog::event!("grid-reply", { "entry": id, "type": "refused", "message": message }),
            grid::Reply::AsText { .. } => {
                testlog::event!("grid-reply", { "entry": id, "type": "as-text" });
                if self.ui.guessed_text(id) {
                    self.stop(id);
                    self.apply();
                }
                return;
            }
            grid::Reply::Counted { rows } => testlog::event!("grid-reply", { "entry": id, "type": "counted", "rows": rows }),
            grid::Reply::CountFailed { message } => {
                testlog::event!("grid-reply", { "entry": id, "type": "count-failed", "message": message });
            }
            grid::Reply::Rows { seq, from, lines, .. } => {
                let errors = lines.iter().filter(|l| l.error.is_some()).count();
                testlog::event!("grid-reply", { "entry": id, "type": "rows", "seq": seq, "from": from, "lines": lines.len(), "errors": errors });
            }
            grid::Reply::Cell { seq, row, col, cut, .. } => {
                testlog::event!("grid-reply", { "entry": id, "type": "cell", "seq": seq, "row": row, "col": col, "cut": cut });
            }
            grid::Reply::Sorted { seq, keys, row, unread } => {
                testlog::event!("grid-reply", { "entry": id, "type": "sorted", "seq": seq, "keys": keys, "row": row,
                    "unread": unread.iter().map(|u| (u.column, u.count)).collect::<Vec<_>>() });
            }
            grid::Reply::SortRefused { seq, message } => {
                testlog::event!("grid-reply", { "entry": id, "type": "sort-refused", "seq": seq, "message": message });
            }
            grid::Reply::Filtered { seq, rows, total, row, said, unread, .. } => {
                testlog::event!("grid-reply", { "entry": id, "type": "filtered", "seq": seq, "rows": rows, "total": total, "row": row,
                    "said": said.iter().map(|s| (s.column, s.choice, s.unread, s.kept)).collect::<Vec<_>>(),
                    "unread": unread.iter().map(|u| (u.column, u.count, u.kept)).collect::<Vec<_>>() });
            }
            grid::Reply::FilterAsked { seq, asked } => {
                testlog::event!("grid-reply", { "entry": id, "type": "filter-asked", "seq": seq,
                    "asked": asked.iter().map(|a| (a.column, a.mismatch)).collect::<Vec<_>>() });
            }
            grid::Reply::FilterFailed { seq, message } => {
                testlog::event!("grid-reply", { "entry": id, "type": "filter-failed", "seq": seq, "message": message });
            }
            grid::Reply::FilterRefused { seq, message } => {
                testlog::event!("grid-reply", { "entry": id, "type": "filter-refused", "seq": seq, "message": message });
            }
            grid::Reply::FilterStopped { seq } => testlog::event!("grid-reply", { "entry": id, "type": "filter-stopped", "seq": seq }),
        }
        let refused = match &reply {
            grid::Reply::SortRefused { message, .. } => Some(ui::NoticeKind::TableNotSorted(message.clone())),
            grid::Reply::FilterRefused { message, .. } => Some(ui::NoticeKind::TableNotFiltered(message.clone())),
            _ => None,
        };
        let ran = match &reply {
            grid::Reply::Filtered { text, .. } if !text.trim().is_empty() => Some(text.clone()),
            _ => None,
        };
        let opened = matches!(reply, grid::Reply::Opened { .. });
        match &mut t.pending {
            Some(pending) => pending.push(reply),
            None => {
                let _ = t.view.evaluate_script(&reply.script());
            }
        }
        if let Some(kind) = refused {
            self.notify(kind);
        }
        if let Some(text) = ran {
            self.queries.used(&text);
            testlog::event!("query-saved", { "entry": id, "count": self.queries.list().len() });
            self.queries_changed();
        } else if opened {
            self.push_queries(id);
        }
    }
}
```

The saved queries (W7 task 6; `ui::Queries`, `grid.md`, "Saved
queries"): every filter that ran with a text, the one that ran (after a
"compare as" rewrite, the rewritten text), is used (`ui::Queries::used`)
when its `filtered` reply comes. A refused, failed or asked filter is
answered otherwise, and so is one cancelled before the reader's last
look at its cancel, once it is done, even after its last stop check
(`grid.md`, `filtered`), so none of them is saved. A cancel that comes
after that look finds the filter answered `filtered`, and the query is
saved: it ran. The page's × is `forget`: the query is removed
and the view keeps it, and where it was (`TableView::removed`, the last
one only), for its Undo, `restore`, which puts it back only if the text
is the one removed. After each change the file is written
(`ui::QueriesFile::save`, as the favorites' is, a failure logged and its
first notice in the pane) and every table's page whose columns are known
is sent its suggestions (`push_queries`, `grid::suggestions`); a page is
sent them too once it is ready and its table opened. Each is logged:
`query-saved` with how many queries the list holds, `queries-saved` or
`queries-save-failed` for the file, and `queries-sent` with how many of
a table's suggestions fit it and how many don't. These events carry no
query's text; a test-hooks build's `grid` probe does (the suggestions it
shows), and a damaged file's notice names a line or a query's place,
not its text (`ui.md`, "The saved queries"). The suggestions themselves,
the × and the Undo are the page's (`assets/table/table.html`). That page
is Mako's own, bundled and loaded in its own view, never a website's, so
a `forget` from it, which names a query by its text, is taken as the
user's; its `restore` puts back only what that view removed.

```rust
impl Browser {
    fn queries_changed(&mut self) {
        match self.queries_file.save(&self.queries) {
            ui::Saved::Unchanged => {}
            ui::Saved::Written => testlog::event!("queries-saved", { "count": self.queries.list().len() }),
            ui::Saved::Failed { error, notice } => {
                eprintln!("saved queries couldn't be saved: {error}");
                testlog::event!("queries-save-failed", { "error": error.to_string() });
                if let Some(notice) = notice {
                    self.ui.set_pane_notice(notice);
                    self.push_pane();
                }
            }
        }
        let tables: Vec<String> =
            self.running.iter().filter(|(_, r)| matches!(r, Running::Table(_))).map(|(id, _)| id.clone()).collect();
        for id in tables {
            self.push_queries(&id);
        }
    }

    fn push_queries(&self, id: &str) {
        let Some(Running::Table(t)) = self.running.get(id) else { return };
        let (None, Some(columns)) = (&t.pending, &t.columns) else { return };
        let names: Vec<&str> = columns.iter().map(String::as_str).collect();
        let list = grid::suggestions(self.queries.list().iter().map(|q| q.text.as_str()), &names);
        testlog::event!("queries-sent", { "entry": id, "fit": list.iter().filter(|s| s.fits).count(), "rest": list.iter().filter(|s| !s.fits).count() });
        let _ = t.view.evaluate_script(&grid::queries_script(&list));
    }
}
```

`open_as_table` shows a JSON page shown as text in the grid (the Human,
2026-12-04), and `open_as_text` a JSON page in the grid as text (the
Human, 2026-12-19): the two ways of the switch, whichever way the guess
went. Open as Table comes from the page's right-click menu
(`ViewEvent::OpenAsTable`), Open as Text from the JSON grid's (Linux,
`ViewEvent::OpenAsText`) or its not-table page's button, and either
from the View menu's one item for the focused page
(`ui::Command::OpenAsTable`, titled Open as Text while the page is in
the grid), which runs the one that applies. The page keeps its id, its
place and its address; `Ui::open_as_table` or `Ui::open_as_text` marks
it, if it is a web page at a local JSON file's address not shown that
way already, and its view is dropped and built again (`apply`). Each is
logged (`open-as-table`, `open-as-text`), and an Open as Text that
can't act as `open-as-text-ignored`. The mark is this run's: a relaunch
guesses the page again, as the saved page says nothing of it (`ui.md`,
"Open as Table"). An address typed or dropped on the bar takes the mark
off its page (`navigate_user`), so the file is guessed as it would be
anywhere.

```rust
impl Browser {
    fn open_as_table(&mut self, id: &str) {
        if !self.ui.open_as_table(id) {
            return;
        }
        testlog::event!("open-as-table", { "entry": id });
        self.stop(id);
        self.apply();
    }

    fn open_as_text(&mut self, id: &str) {
        if !self.ui.open_as_text(id) {
            testlog::event!("open-as-text-ignored", { "entry": id });
            return;
        }
        testlog::event!("open-as-text", { "entry": id });
        self.stop(id);
        self.apply();
    }
}
```

### The launcher

The launcher (D118) is one of our own views (`wrapper::build_launcher`), not
a web page: it loads only its bundled page, and nothing from the network.
There is no address field in it, since the bar's takes the address (see
`Running::focus`), as Safari's Start Page leaves it to the bar.

Its page (`assets/launcher/launcher.html`) is the start page (D290), as
Safari's Start Page and Chrome's New Tab page are: a search box, then
**Favorites**, and nothing else. The box is not a text field: a press on
it (or Enter or Space on it) gives the bar's address field the keyboard
("The launcher's messages"), so it searches with the field's engine and
its suggestions, and while the field has the keyboard the box shows a
caret and a focused outline, as if typed into. **Favorites** holds every favorite (M6 T16), a page or a lane, each a card
with a small control to remove it. A page opens in the launcher's place;
a lane card opens a new lane. A favorite is shown by its title over its
site; one with no title by its address (its path over its host, a file's
name over its folder), so no two untitled ones look alike. With no favorite
and no section, a dashed outline says how one is added. An empty section
is still a section, and the outline stays hidden while one is drawn. A
favorite's face is a page under a strip standing for the bar, with its
site's initial (Mako fetches no site icons, D170, so an initial is what
every favorite can show). The cards fill as many columns as the lane has room
for, from a 600 px window with the rows pane open (one column) to a
3440 px screen (eight), in a column no wider than 1180 px; the box and
every card and remove control is a button, reached by Tab in the order
seen and pressed by Enter. Greys only, and no favorite's order changes
here (no dragging).

The empty view, with no row selected, shows the launcher too: at every
launch, and whenever nothing is left to show (D54 as the Human ruled it
on 2026-11-24, one state for both, as D54 had it). It is the same view
with no page of the navigator's behind it, running under the empty id
(`EMPTY`, which no page has: ids are `e` and a number, as the empty
view's error page is keyed), so no row is made for it and none piles up
from launch to launch. It is placed in the content area while nothing is
shown (`place_pages`) and gives the keyboard to the bar as a launcher's
page does (`arrange_for`), and it goes once a row is selected (`apply`).
What is chosen in it makes a row, since there is none to change: a
favorite opened or addresses dropped on it a new row as New and then
that drop would (`dropped`); an address refused there shows the
empty view's error page, and no row is made. Both leave the empty view,
so the new row is selected and its pages load, as when the user chooses
a row in the pane.

Once its page is ready it is told
to load the test hooks' navigation (`ready_once`, a test-hooks build's),
which it must refuse (D7).
Its `entry-opened` event names its kind, `launcher`, and its entry, the
empty view's empty id or the page's.

```rust
const EMPTY: &str = "";
```

```rust
impl Browser {
    fn open_launcher(&mut self, id: &str, gen: u64, to: &wrapper::ViewSender) -> bool {
        let view = match wrapper::build_launcher(&self.container, to) {
            Ok(v) => v,
            Err(e) => {
                open_failed(id, "launcher view failed", e);
                return false;
            }
        };
        self.running.insert(id.to_string(), Running::Launcher(LauncherView {
            gen,
            view,
            #[cfg(feature = "test-hooks")]
            ready: false,
        }));
        testlog::event!("entry-opened", { "entry": id, "kind": "launcher" });
        true
    }
}
```

### A terminal

A terminal gets a terminal view and a shell, in a session
(`viewer::Terminal`), which holds its output until the page is ready. The shell (`spawn_shell`) is the
Shell setting's program, started as a login shell with no
arguments, as the account's is (`viewer::Program::Shell`); with the
setting empty, the account's own (`viewer::default_shell`). The setting is checked as each
terminal starts (`viewer::runnable_shell`), since a program there when
it was set may have gone since: one that isn't a program the account
can run falls back to the account's shell for this terminal, with a
notice (`ui::NoticeKind::ShellFellBack`, naming the path, why, and the
shell run instead), logged as `shell-fell-back`; the setting is kept,
for a disk mounted later. A test hook naming another program
(`test_shell`, under "Test hooks") comes before either: the integration
tests use it to run a known shell or a test program, and no setting is
checked then. What is started is logged (`shell-started`, its program
and arguments, and whether it is a login shell). The program is settled
before the terminal's view is built, since the view quotes a dropped
file's name for it (`wrapper::build_terminal`, `viewer::shell_kind`):
the test hook's program, the setting's, or the account's shell. It starts at 80 by 24, which is also xterm.js's own size
before the page fits it; the page reports its size whenever that changes,
once it has loaded too (`assets/terminal/terminal.html`). The shell's output
and its end are sent as events with the view's key. A shell that couldn't
start ends its terminal as one that ended by itself does: a `PtyExited`
event is sent at once, and handled once the terminal is running, like any
other.

```rust
impl Browser {
    fn open_terminal(&mut self, id: &str, gen: u64, to: &wrapper::ViewSender) -> bool {
        let shell = self.ui.settings.shell.clone();
        let chosen = settings_shell(&shell);
        let fell_back = chosen.as_ref().err().cloned();
        let test = test_shell();
        let test_argv: Option<Vec<&str>> = test.as_deref().map(|t| t.split(' ').collect());
        let program = match (&test_argv, &chosen) {
            (Some(argv), _) => viewer::Program::Run(argv),
            (None, Ok(Some(p))) => viewer::Program::Shell(p),
            (None, _) => viewer::Program::Account,
        };
        let runs = match program {
            viewer::Program::Account => viewer::default_shell(),
            viewer::Program::Shell(p) => p.to_string(),
            viewer::Program::Run(argv) => argv.first().map(|p| p.to_string()).unwrap_or_default(),
        };
        let view = match wrapper::build_terminal(&self.container, to, &runs) {
            Ok(v) => v,
            Err(e) => {
                open_failed(id, "terminal view failed", e);
                return false;
            }
        };
        chrome_nav(&view);
        self.container.mark_keyboard(&view, ui::Holder::Terminal);
        let pty = spawn_shell(id, program, to);
        if let (Some(why), None) = (fell_back, test) {
            testlog::event!("shell-fell-back", { "entry": id, "shell": shell, "why": why });
            self.notify(ui::NoticeKind::ShellFellBack { shell, why, fallback: viewer::default_shell() });
        }
        self.running
            .insert(id.to_string(), Running::Terminal(TerminalView { gen, view, session: viewer::Terminal::new(pty) }));
        testlog::event!("entry-opened", { "entry": id, "kind": "terminal" });
        true
    }
}
```

`settings_shell` is the one rule for the Shell setting: nothing when
it is blank, its program when it is a full path (`ui::shell_setting`)
to a program this account can run (`viewer::runnable_shell`), and why
not when it isn't, in words that follow the path in a sentence. A new
terminal runs that program when no test shell is named
(`open_terminal`), and otherwise the account's shell, with the reason
in its notice; and the Settings window sets a Shell only by it,
saying why not beside the field.

```rust
fn settings_shell(shell: &str) -> Result<Option<String>, String> {
    let shell = ui::shell_setting(shell).map_err(|why| format!("is {why}"))?;
    if shell.is_empty() {
        return Ok(None);
    }
    viewer::runnable_shell(Path::new(&shell)).map(|()| Some(shell))
}
```

`spawn_shell` starts the shell, the program and arguments given or the
account's shell, with the view's sender for its output and its end.

```rust
fn spawn_shell(id: &str, program: viewer::Program, to: &wrapper::ViewSender) -> Option<Pty> {
    let (out, exit) = (to.clone(), to.clone());
    testlog::event!("shell-started", {
        "entry": id,
        "argv": match program {
            viewer::Program::Account => vec![viewer::default_shell()],
            viewer::Program::Shell(shell) => vec![shell.to_string()],
            viewer::Program::Run(argv) => argv.iter().map(|a| a.to_string()).collect(),
        },
        "login": !matches!(program, viewer::Program::Run(_)),
    });
    let pty = Pty::spawn(
        program,
        80,
        24,
        move |bytes| out.send(ViewEvent::PtyOutput(bytes)),
        move |how: Ended| exit.send(ViewEvent::PtyExited(how)),
    );
    match pty {
        Ok(p) => Some(p),
        Err(e) => {
            eprintln!("shell failed to start: {e}");
            testlog::event!("shell-failed", { "entry": id, "error": e.to_string() });
            to.send(ViewEvent::PtyExited(Ended::CouldntStart(e.to_string())));
            None
        }
    }
}
```

## New pages

A page asks for a new page on the user's click (D126): a `target=_blank`
link, `window.open`, a sign-in window; and so does WebKit's own "Open Link
in New Window" in the link menu (D142). Each content view's new-window
handler is `Maker::new_window`, for the page `opener`. It builds the new
page's view on the opener's (`Maker::content_view` with what the engine
gave, `features`), with a new id from the navigator's own counter and a
new generation, its rules taken from the switch like any view's (D154),
keeps it in `born`, tells the event loop (`AppEvent::Born`)
and answers the engine with the view (`wrapper::created`), which then
loads the page in it. A view that couldn't be built is refused, and
logged.

```rust
impl Maker {
    fn new_window(&self, opener: &str) -> wrapper::NewWindow {
        let (maker, opener) = (self.clone(), opener.to_string());
        Rc::new(move |url, features| maker.open_new(&opener, url, features))
    }

    fn open_new(&self, opener: &str, url: String, features: &NewWindowFeatures) -> NewWindowResponse {
        let (page, gen) = (self.ids.take(), self.gen());
        let to = wrapper::ViewSender::new(&page, gen, self.proxy.clone());
        let nav = Rc::new(RefCell::new(ViewNavigator::default()));
        let Some((view, store)) = self.content_view(&page, &to, &nav, Some((opener, features))) else {
            testlog::event!("new-window-refused", { "entry": opener, "url": url });
            return NewWindowResponse::Deny;
        };
        nav.borrow_mut().user_started(Some(&url));
        let response = wrapper::created(&view);
        let (extras, caches_off) = (self.develop.get(), self.caches_off.get());
        self.born.borrow_mut().push(Born { page, opener: opener.to_string(), url, gen, to, view, nav, store, extras, caches_off });
        let _ = self.proxy.send_event(AppEvent::Born);
        response
    }
}
```

`adopt` gives each new page's view kept in `born` its row (`take_born`)
and applies the change as any other. `take_born` gives each its row: a new
row right after the opener's, shown at once (D126,
`ui::Navigator::open_after`), and makes it a running page, as `open_page`
does, with the address it was opened with already asked for. A view whose
opener has gone since is dropped.

```rust
impl Browser {
    fn adopt(&mut self) {
        self.take_born();
        self.apply();
    }

    fn take_born(&mut self) {
        let born = std::mem::take(&mut *self.maker.born.borrow_mut());
        for b in born {
            if !self.ui.rows.open_after(&b.opener, b.page.clone(), &b.url) {
                testlog::event!("new-window-refused", { "entry": b.opener, "url": b.url });
                self.maker.governing.borrow_mut().remove(&b.page);
                continue;
            }
            if b.extras != self.maker.develop.get() {
                wrapper::set_developer_extras(&b.view, self.maker.develop.get());
            }
            if b.caches_off != self.maker.caches_off.get() {
                wrapper::set_view_caches_disabled(&b.view, self.maker.caches_off.get());
            }
            let running = PageView {
                _watch: url_watch(&b.view, &b.to),
                _full_screen: self.full_screen_watch(&b.view, &b.page, &b.to),
                _close: close_watch(&b.view, &b.to),
                _store: b.store,
                finder: finder(&b.view, &b.to),
                gen: b.gen,
                view: b.view,
                nav: b.nav,
            };
            self.set_zoom(&b.page, &running.view);
            self.running.insert(b.page.clone(), Running::Page(running));
            testlog::event!("entry-opened", { "entry": b.page, "kind": "page" });
        }
    }
}
```

## Loading what the user asked for

`user_address` turns what the user typed, or dropped on the launcher or the
bar, into
the address to load. `search` is set only for text typed in the address
field, which may be a Brave Search (D215, `ui::user_address`). A drop, a
favorite and a history item pass false and stay addresses
(`ui::address_only`). Either way it
returns the address, or why it was refused (`ui::Refused`): that it isn't
an address (blank, or a URL longer than a URL may be, `ui::MAX_URL`), why
the request policy refuses it, or that it is a folder the engine shows
nothing for (`ui::refuses_folder` with `wrapper::LOADS_FOLDERS`: on macOS;
M5 Q26, the Agent's default, provisional). The checks on a real address
are the same wherever it came from. It
is checked before loading, because some addresses (`javascript:`) never reach
the engine's navigation check. That is the only check of its own a typed
address gets; every navigation is also judged by the engine's hook
(`wrapper/mod.md`). A refusal by the policy, or of a folder, is logged as
the engine's hook logs its refusals.

```rust
impl Browser {
    fn user_address(&self, input: &str, search: bool) -> Result<String, ui::Refused> {
        let checked = if search {
            ui::user_address(input, wrapper::LOADS_FOLDERS, self.maker.looser(ui::Member::AddressPasswords))
        } else {
            ui::address_only(input, wrapper::LOADS_FOLDERS)
        };
        let decision = match checked {
            Err(ui::Refused::Policy(reason)) => format!("{:?}", viewer::Decision::Refuse(reason)),
            Err(ui::Refused::Folder) => "Refuse(Folder)".to_string(),
            _ => return checked,
        };
        let url = ui::normalize_input(input).unwrap_or_default();
        testlog::event!("navigation", { "url": url, "user": true, "decision": decision });
        checked
    }
}
```

`load_user` loads an address the user asked for in a web page's view: one
typed, or one a page already holds when its view opens, such as a saved
page being selected. A saved address is read from the navigator's file and
is not checked as typed: only the engine's hook judges it, so a
`javascript:` address written into the file by hand would run in the new,
empty page, which the hook never sees. The browser itself only ever saves
addresses the engine committed or the user typed and the policy allowed.
It loads through `user_navigates`, with the sign-in typed in the address
for this page, if `navigate_user` holds one (`typed_sign_in`).

```rust
impl Browser {
    fn load_user(&self, id: &str, url: &str) {
        let Some(Running::Page(page)) = self.running.get(id) else { return };
        let sign_in = self.typed_sign_in.borrow_mut().take_if(|(p, _)| p == id).map(|(_, s)| s);
        page.user_navigates_signed(Some(url), sign_in, |view| wrapper::load_url(view, url));
    }
}
```

`user_navigates` is the one place where a navigation the user starts in a
web page's view begins: an address typed or dropped on the bar, a saved
page opened, Back, Forward and Reload. It marks the navigation as the
user's in the page's navigator, with its address when the user gave one, so its commit saves the navigator (D58),
and records it as the browser's own load (`ViewNavigator::asked`, none
for Back, Forward and Reload; given the address the view shows, against
which a same-document address is told), from which a page WebKit swaps for a blank
one is told (`ui.md`, "A page swapped for a blank one").
Then it ends the page's dialogs showing (`wrapper::end_page_dialogs`),
answered as cancelled, tells the view's platform code a navigation is
asked (`wrapper::navigation_asked`, which Linux's check of a page's
`file:` link reports reads), and only then asks the engine to navigate. A
page's dialog holds its web process, so a navigation asked for while one
shows would wait behind it, and the browser look stuck; Safari and Chrome
close a page's dialogs when you navigate away (D159). The dialogs are the
browser's own on both systems (D152; on Linux, Q20), so ending them
first lets the navigation go at once. A known limit on both: a page that asks
again as soon as its dialog returns (`alert(1); alert(2)`) shows the next
one before its process reaches the navigation, which then waits behind
that one (M5 T17, to the Human). A new kind of user navigation goes
through here too, so it can't miss them. A view just made has no dialogs, so for a
saved page opened this ends nothing.

`user_navigates_signed` is the same with the sign-in typed in the
address, which the view answers its origin's first request for a sign-in
with (`ui::ViewNavigator::sign_in_typed`); every other user navigation
sets none, so a sign-in never outlasts the next one.

```rust
impl PageView {
    fn user_navigates(&self, url: Option<&str>, go: impl FnOnce(&WebView) -> wry::Result<()>) {
        self.user_navigates_signed(url, None, go);
    }

    fn user_navigates_signed(&self, url: Option<&str>, sign_in: Option<ui::TypedSignIn>, go: impl FnOnce(&WebView) -> wry::Result<()>) {
        let mut nav = self.nav.borrow_mut();
        nav.user_started(url);
        nav.asked(url, &wrapper::current_url(&self.view));
        nav.sign_in_typed(sign_in);
        drop(nav);
        wrapper::end_page_dialogs(&self.view);
        wrapper::navigation_asked(&self.view);
        let _ = go(&self.view);
    }
}
```

## Refused addresses

An address the user asked for and the browser refused is shown as other
browsers show one (D141): our own error page in the view, where the page
asked for would have been, saying what was refused and why
(`wrapper::build_error_page`, with `ui::Refusal`), while the address field
keeps the address, as typed or dropped. The field never holds anything
but an address. The refusals that do this are a typed address (or one
dropped on the bar) that isn't an address or that the policy refuses,
and one a page's link dropped on the bar or the launcher that D147
refuses. A page's load that the engine refused (the block lists block the
page itself, a bad certificate) or that failed (no connection, an
unknown host) is shown the same way (D174): its error page goes in that
page's place, saying what happened, as the engine reported it
(`ui::load_refusal`, from `ViewEvent::LoadFailed`), and the field keeps
the address that failed, where it would otherwise go back to the page
before. The engine was told the failure was taken, so it loads no error
page of its own (`wrapper/mod.md`), and the page under ours is the one
that was there, as for a refused address. This is so for any page's
load, typed, a link or the page's own, focused or not: a page not shown
keeps its error page until it is, as a tab does.

Back from any error page returns to what was there before, as other
browsers' Back does (O7, Familiarity), and where that is is decided when
Back is pressed, from what is under the error page then (`back_of`), not
when the error page was shown: the page under it may have committed
since, or had its view rebuilt by a trust flip. In order:

- the page under it has committed a page (its navigator's `committed`):
  Back takes the error page away and shows that page, as it is;
- the page is a web page typed on a launcher that has committed nothing
  since (`from_launcher`): Back makes it the launcher again in its place
  (`ui::Navigator::back_to_launcher`);
- a web page that has committed nothing otherwise (a new row's first
  load, a pop-up's): there is nothing before it, so Back is greyed and
  its message changes nothing;
- anything else under it (a launcher, a terminal, the empty view, a page
  with no view): Back takes the error page away and shows it.

So a refused address typed over a failed load's error page is left the
same way the failed load's would have been.

Reload on a failed load's error page tries the failed address again
(`retry_refusal`), as Chrome's and Safari's Reload do on their error
pages: the error page goes and the address is loaded in the page as one
typed is (`load_user`). A refused address's error page has nothing to
reload. A known limit, recorded for later: the retry is a plain load of
the address, so a form submission that failed is retried without its
data, where browsers ask first whether to send it again.

A failed load's error page goes when the page under it commits a page,
as WebKit's own error page did: WebKit loaded it into the view itself, so
the view's next commit replaced it. Ours is over the view, so it is taken
away at that commit (`committed`): after a trust flip, say, the page's
view is rebuilt, loads its address again, and what commits is shown. A
refused address's error page stays over a commit, as before (D141; M5
Q39's provisional default (3)).

The row's address is the navigator's: an existing page keeps its
committed address (`navigate_user` leaves it), and a page with nothing
committed keeps the address that failed, which is what is saved and
opened again after a relaunch, as Chrome restores a failed tab to its
failed address.

The error page goes in front of the page it was asked for, the focused
page (or the launcher it was dropped on), which is left as it was,
running, under it; with nothing selected, it fills the empty view (D54),
and no row is made. So the row shows the error page, and its pill in the
pane names the error page's host and kind, as Chrome's tab
does (`ui.md`, "The pill over an error page"); Back leaves it
(`leave_refusal`) and shows the page under it again, as it was, the way
Back from an error page returns to the page before; and since the
navigator never hears of it, the page's saved address is the one it had,
and nothing of a refused address is ever saved. A terminal under it keeps its
shell, and a launcher stays a launcher. While it shows, the bar shows the
refused address (`push_bar`), Back possible as above, and nothing to go
forward to or stop (`shows_refusal`): Forward is greyed, and so is Reload
but on a failed load's error page, and their messages then change
nothing.

It stays until the user leaves it: Back, an address typed (or dropped on
the bar) that is taken, which goes to the page under it as any typed
address does, or another refused one, whose page replaces it. A page that
closes takes its error page with it, and so does the empty view when a
row is selected (`apply`). An error page is per page, so selecting
another row and coming back finds it still there, as a tab keeps its
error page. A trust flip (D154) leaves it too, over the page loaded again
under it (a failed load's goes if the page then commits, above). Nothing
of a refused address is ever saved; a failed load's address is saved only
where the row had nothing else (above).

Each error page has its own view, with a generation of its own like any
view's, and its key names the page it is shown for (the empty id for the
empty view, which no page has: ids are `e` and a number). It is placed
where its page would be (`place_refusals`), and its page's own view is
moved off the window as a hidden page's is, still running (D30).

Each error page holds, for a failed load's, the address Reload tries
again (`retry`): none for a refused address.

```rust
struct ErrorPage {
    gen: u64,
    view: WebView,
    address: String,
    retry: Option<String>,
}
```

Where Back goes from an error page (`Back`), as `back_of` decides it.

```rust
#[derive(Clone, Copy, PartialEq, Eq)]
enum Back {
    Under,
    Launcher,
    Nothing,
}
```

`show_error_page` shows `refusal`'s error page in `slot`'s place, replacing
any there, logs it (`error-page`), and arranges the views and tells the
bar; the page's pill then reads as the error page does (`ui::error_pill`,
`ui.md`, "The pill over an error page"), so the pane is sent its state
if that changed it. A view that couldn't be built is reported as any view is, and the
reason is a notice instead (`ErrorPageUnshown`), so the user still
learns why.

`show_refusal` is `show_error_page` for a refused address, with nothing
to reload.

```rust
impl Browser {
    fn show_refusal(&mut self, slot: String, refusal: ui::Refusal) {
        self.show_error_page(slot, refusal, None);
    }

    fn show_error_page(&mut self, slot: String, refusal: ui::Refusal, retry: Option<String>) {
        if self.unsaved_busy(&slot) {
            return;
        }
        let gen = self.maker.gen();
        let to = wrapper::ViewSender::new(&slot, gen, self.proxy.clone());
        testlog::event!(
            "error-page",
            { "entry": slot, "address": refusal.address, "heading": refusal.heading, "reason": refusal.reason },
        );
        match wrapper::build_error_page(&self.container, &to, &refusal) {
            Ok(view) => {
                let pill = self.ui.set_error(&slot, Some(ui::error_pill(&refusal)));
                self.refusals.insert(slot, ErrorPage { gen, view, address: refusal.address, retry });
                self.arrange();
                self.push_bar();
                if pill {
                    self.push_pane();
                }
            }
            Err(e) => {
                open_failed(&slot, "error page view failed", e);
                self.notify(ui::NoticeKind::ErrorPageUnshown { heading: refusal.heading, reason: refusal.reason });
            }
        }
    }
}
```

`clear_refusal` drops `slot`'s error page, if it has one, and says
whether it had (logged as `error-page-gone`); the caller arranges the views.
The page's pill is its own again, and the caller sends the pane its
state once, with whatever else it changed: `apply` (a typed address
taken, Home, Back to the launcher, a page closed), `committed` (after its
new address and title, so no message pairs the old page's title with the
failed address still in the field), and Back and Reload here.
`focused_slot` is the place the bar's buttons act on: the focused page,
or with nothing selected the empty view. `shows_refusal` says whether
that place shows an error page, `back_of` is where Back from `slot`'s
error page goes now (above), and `leave_refusal` is Back from it: the
page under it is shown again, as it was; or the page is made the launcher
again (before the error page goes, so its pill goes from the error page's
straight to the launcher's), its view dropped and the launcher's built by
`apply`; or, with
nothing before it, nothing is done, and Back is still taken (the engine's
Back isn't asked: the page has nothing to go back to). `retry_refusal` is
Reload on a failed load's: the error page goes and the address is loaded
again in the page as the user's (`load_user`); on a refused address's, it
does nothing.

```rust
impl Browser {
    fn clear_refusal(&mut self, slot: &str) -> bool {
        self.backgrounds.remove(&format!("error {slot}"));
        let had = self.refusals.remove(slot).is_some();
        if had {
            testlog::event!("error-page-gone", { "entry": slot });
        }
        self.ui.set_error(slot, None);
        had
    }

    fn focused_slot(&self) -> String {
        self.focused().unwrap_or_default()
    }

    fn shows_refusal(&self) -> bool {
        self.refusals.contains_key(&self.focused_slot())
    }

    fn back_of(&self, slot: &str) -> Back {
        match self.running.get(slot) {
            Some(Running::Page(p)) if p.nav.borrow().committed().is_some() => Back::Under,
            Some(Running::Page(_)) if self.from_launcher.contains(slot) => Back::Launcher,
            Some(Running::Page(_)) => Back::Nothing,
            _ => Back::Under,
        }
    }

    fn leave_refusal(&mut self) -> bool {
        let slot = self.focused_slot();
        if !self.refusals.contains_key(&slot) {
            return false;
        }
        match self.back_of(&slot) {
            Back::Nothing => return true,
            Back::Under => {
                self.clear_refusal(&slot);
                self.arrange();
                self.push_bar();
                self.push_pane();
            }
            Back::Launcher => {
                let made = self.ui.rows.back_to_launcher(&slot);
                self.clear_refusal(&slot);
                if made {
                    self.stop(&slot);
                }
                self.apply();
            }
        }
        true
    }

    fn retry_refusal(&mut self) {
        let slot = self.focused_slot();
        let Some(url) = self.refusals.get(&slot).and_then(|e| e.retry.clone()) else { return };
        self.clear_refusal(&slot);
        self.load_user(&slot, &url);
        self.arrange();
        self.push_bar();
        self.push_pane();
    }
}
```

`load_failed` shows a failed load's error page (D174) for page `id`, from
what the engine said (`ui::load_refusal`), with Reload trying the address
again. `commit_clears` is the page's commit taking a failed load's error
page away (above); it says whether there was one, for the caller to
arrange the views.

```rust
impl Browser {
    fn load_failed(&mut self, id: &str, url: String, kind: ui::Failure, message: &str) {
        self.show_error_page(id.to_string(), ui::load_refusal(&url, kind, message), Some(url));
    }

    fn commit_clears(&mut self, id: &str) -> bool {
        self.refusals.get(id).is_some_and(|e| e.retry.is_some()) && self.clear_refusal(id)
    }
}
```

An event from an error page's view is one of its own only while that view
is still the one shown there (`is_error_view`): an error page replaced or
left may still have events queued, and they are dropped, as a stale view's
are. Its page saying it is ready is logged (`error-page-ready`), and in a
test-hooks build the text it shows is read then, with a script of the
browser's own, not the page's, and logged (`error-page-text`), so the tests
see what the user reads. A click on it puts the focus on its place in the row, as a
click on the page under it would (D38); a click on the empty view's, which
has no place, only closes the popup, as any press outside it does.

```rust
impl Browser {
    fn is_error_view(&self, key: &wrapper::ViewKey) -> bool {
        self.refusals.get(&key.page).is_some_and(|e| e.gen == key.gen)
    }

    fn error_view_event(&mut self, slot: &str, event: ViewEvent) {
        match event {
            ViewEvent::ErrorPage(ui::ErrorPageMessage::Ready {}) => {
                testlog::event!("error-page-ready", { "entry": slot });
                self.read_error_background(slot);
                #[cfg(feature = "test-hooks")]
                if let Some(e) = self.refusals.get(slot) {
                    let slot = slot.to_string();
                    let _ = e.view.evaluate_script_with_callback("document.body.innerText", move |text| {
                        let text: String = serde_json::from_str(&text).unwrap_or(text);
                        testlog::event!("error-page-text", { "entry": slot, "text": text });
                    });
                }
            }
            ViewEvent::Clicked if !slot.is_empty() => self.clicked(slot),
            ViewEvent::Clicked => self.close_panels(Handover::Page),
            ViewEvent::Background(rgb) => self.background_read(format!("error {slot}"), rgb),
            _ => {}
        }
    }
}
```

## Arranging the views

What is on screen is the navigator's `shown`: the pages of the selected
row, in order, none to three. `focused` names
the page the user's keys and the bar's buttons act on. The navigator
decides which page that is; this file only asks it. `focused_view` is the
focused page's running web page view, if the focused page is a web page
with one.

```rust
impl Browser {
    fn focused(&self) -> Option<String> {
        self.ui.rows.focused_page().map(|p| p.id.clone())
    }

    fn focused_view(&self) -> Option<&PageView> {
        match self.running.get(&self.focused()?)? {
            Running::Page(p) => Some(p),
            _ => None,
        }
    }
}
```

`arrange` places every view, for the window's current size, whether the
pane is open, and the selected row: the layout first (`ui::Ui::layout`), then the
bar and the pane, then every page's view. Then the focus (D38), which is
always a page of the selected row, so shown (`ui::Navigator::focused_page`): the
focused page is the only one that may go full screen (`may_full_screen`,
D20), unless it is under an error page (D141); it is the active viewer,
outlined in grey (`ui::Ui::outline`, drawn by `Container::outline`, D176),
and nothing else is marked or dimmed; and the focused page is given the
keyboard (or, for the launcher, the bar: `Running::focus`), or its error
page is, when it shows one; with nothing selected, the empty view's
launcher is given it as a launcher row's would be (the bar), unless the
empty view's error page is over it, which is left as it was. The arrangement's log gives the outline's
place (`outline`). The right pane, when shown, is drawn above the
outline (`draw_outline`). While the popup is open (D180) it has the
keyboard instead; a press anywhere outside it closes it, and the next
arrangement gives the keyboard back, unless it is told not to
(`arrange_for`, with `keyboard` false: the press that closed it was in
the bar or the pane, which it gave the keyboard, or Escape closed the ☰
menu, which gives it to the ☰ button; see `close_panels`). The right
pane takes the keyboard only as it opens (`open_right`), and an
arrangement while it is open gives it back to the page, as for the
notice pane before it. The places of the views over the pages are
logged with the arrangement (`notices`, `popup`, `find`, `suggest`, none
while closed). The error pages are placed after the pages
(`place_refusals`), and logged with the arrangement (`errors`: each one
placed in the window, by the id of the page it is shown for, the empty id
for the empty view's).

While a drag in the pane goes on (`ui::Ui::preview_drop`, the
Human's ruling S4), what is arranged is what the drop would make
(`ui::Ui::on_screen`: its pages and its focused page, in its layout and
outline), and the keyboard is left where it is, whatever the caller asked:
the pane has it for the drag, and Escape must still reach it there. No
page may go full screen then. The arrangement's log says so (`preview`).
Each shown page with no view of its own has its placeholder card in its
place (`place_cards`, below), logged by page (`cards`).

While a page of the selected row is full screen in the main window (on
Linux), the views are arranged for that instead (`arrange_full_screen`,
under "Full screen"). Where the engine moves it to a window of its own (on
macOS, `wrapper::FULL_SCREEN_OWN_WINDOW`), the layout stays as it is, and
a view the engine holds at that moment (`wrapper::in_own_full_screen_window`)
is neither placed nor focused: WebKit's answer now, not the last event
handled, which may be out of date.

```rust
impl Browser {
    fn arrange(&mut self) {
        self.arrange_for(true);
    }

    fn arrange_for(&mut self, keyboard: bool) {
        self.container.arranging();
        self.follow_find();
        let previewing = self.ui.dragging();
        let keyboard = keyboard && !previewing;
        let (shown, focus) = self.ui.on_screen();
        if let Some(page) = self.full_screen.clone().filter(|p| shown.contains(p) && !wrapper::FULL_SCREEN_OWN_WINDOW) {
            self.arrange_full_screen(page);
            return;
        }
        let (w, h) = size(&self.window);
        let a = self.ui.layout(w, h);
        self.place_bar_and_pane(&a);
        self.place_pages(&shown, &a.pages, a.area, focus.as_ref());
        let errors = self.place_refusals(&shown, &a.pages, a.area, shown.is_empty().then_some(a.area), focus.as_ref());
        let cards = self.place_cards(&shown, &a.pages);
        self.allow_full_screen(focus.clone().filter(|f| !previewing && !self.refusals.contains_key(f)));
        let outline = self.draw_outline(&a);
        testlog::event!(
            "arrange",
            {
                "pane": self.ui.pane_open(), "selected": self.ui.rows.selected(), "shown": shown, "focus": focus,
                "preview": previewing, "cards": cards,
                "outline": rect_json(outline.map(|o| o.rect)), "outline_grey": outline.map(|o| o.grey),
                "running": self.running.keys().collect::<Vec<_>>(),
                "area": rect_json(Some(a.area)),
                "pages": a.pages.iter().map(|&r| rect_json(Some(r))).collect::<Vec<_>>(),
                "dividers": a.dividers.iter().map(|&r| rect_json(Some(r))).collect::<Vec<_>>(),
                "errors": errors,
                "find": rect_json(a.find),
                "popup": rect_json(self.shown_popup(&a)),
                "suggest": rect_json(a.suggest),
                "notices": rect_json(a.notices),
            },
        );
        if self.shown_popup(&a).is_some() {
            wrapper::focus(&self.popup);
            testlog::event!("popup-focus", {});
            return;
        }
        // The suggestion list (D216) never takes the keyboard: the field keeps it.
        if a.suggest.is_some() {
            return;
        }
        if !keyboard {
            return;
        }
        if a.find.is_some() && self.ui.find.keyboard() {
            self.focus_find();
            return;
        }
        if let Some(error) = focus.as_ref().and_then(|f| self.refusals.get(f)) {
            wrapper::focus(&error.view);
            testlog::event!("focus", { "page": focus, "error": true });
            return;
        }
        let focused = match focus {
            Some(f) => self.running.get(&f).map(|r| (f, r)),
            None => self.running.get(EMPTY).filter(|_| !self.refusals.contains_key(EMPTY)).map(|r| (EMPTY.to_string(), r)),
        };
        if let Some((page, running)) = focused.filter(|(_, r)| !wrapper::in_own_full_screen_window(r.view())) {
            running.focus(&self.bar);
            testlog::event!("focus", { "page": page });
        }
    }
}
```

The bar is always shown, each divider is placed where the layout puts it,
the first between the first two pages, and one the layout has no place
for is hidden; the pane is shown where the layout puts it, or hidden if
the layout has none; and so are the find bar, the right pane, the
suggestion list and the popup. Once all are placed,
those shown are put over every other view (`wrapper::raise`, in
`raise_over`'s order, below), since views made later (a new page's, a
dialog's panel, a placeholder card) lie over them: the pages' dialogs
over the right pane, the find bar over both, and the popup and the
suggestion list over all of them (`place_bar_and_pane`). A raised view is
on top for the pointer too, so a press on the right pane goes to it,
not to the page beneath. Then `place_pages` puts the
selected row's pages in their places, in order, or with nothing selected
the empty view's launcher in the content area. Every other running
view is moved off the window to the left rather than hidden: WebKit
throttles a hidden page until it all but stops, and hidden pages must keep
running (D30). A position left of the window doesn't make GTK's container
ask for a larger window. Every page's view but the focused one (or the
empty view's launcher, while it is shown) is made unable to take the
keyboard (`Container::set_focusable`), so Tab can't move
it to another page; the window's focus handler keeps it from moving to the
bar or the pane (`wrapper/linux.md`, 'Keeping the focus'). On macOS neither
is done (B31). A page under an error page (D141) is placed as a hidden
page is, and can't take the keyboard.

The popup (D180) is placed where the layout puts it only once its page
has drawn what it was sent at that size (`shown_popup`, "The popup");
until then it is open but off the window, at its size, and the rest of
the arrangement (the keyboard, the outline's clear places, the log's
`popup`) goes as if it were closed.

`place_refusals` then puts each error page where its page is, or for the
empty view's, in the content area while nothing is shown (`empty`); an
error page whose page isn't shown is moved off the window too. Only the
focused page's error page may take the keyboard (the page focused on
screen, `focus`: the trial's during a drag, as everything arranged is). It returns where each
was placed, for the log.

```rust
impl Browser {
    fn shown_popup(&self, a: &ui::Arrangement) -> Option<Rect> {
        a.popup.filter(|_| self.popup_shown.get())
    }

    fn place_bar_and_pane(&self, a: &ui::Arrangement) {
        wrapper::set_bounds(&self.bar, a.bar);
        let _ = self.bar.set_visible(true);
        for (i, divider) in self.dividers.iter().enumerate() {
            divider.place(a.dividers.get(i).copied());
        }
        match a.pane {
            Some(r) => {
                wrapper::set_bounds(&self.pane, r);
                let _ = self.pane.set_visible(true);
            }
            None => {
                let _ = self.pane.set_visible(false);
            }
        }
        match a.find {
            Some(r) => {
                wrapper::set_bounds(&self.finder, r);
                let _ = self.finder.set_visible(true);
            }
            None => {
                let _ = self.finder.set_visible(false);
            }
        }
        match a.notices {
            Some(r) => {
                wrapper::set_bounds(&self.notices, r);
                let _ = self.notices.set_visible(true);
            }
            None => {
                let _ = self.notices.set_visible(false);
            }
        }
        match a.suggest {
            Some(r) => {
                wrapper::set_bounds(&self.suggest, r);
                let _ = self.suggest.set_visible(true);
            }
            None => {
                let _ = self.suggest.set_visible(false);
            }
        }
        self.place_popup(a.popup);
        self.raise_over(a);
    }

    fn place_popup(&self, place: Option<Rect>) {
        match place {
            Some(r) if self.popup_shown.get() => {
                wrapper::set_bounds(&self.popup, r);
                let _ = self.popup.set_visible(true);
            }
            Some(r) => {
                wrapper::set_bounds_offscreen(&self.popup, r);
                let _ = self.popup.set_visible(true);
            }
            None => {
                let _ = self.popup.set_visible(false);
            }
        }
    }

    fn place_pages(&self, shown: &[String], places: &[Rect], area: Rect, focus: Option<&String>) {
        for (id, running) in &self.running {
            if wrapper::in_own_full_screen_window(running.view()) {
                continue;
            }
            let covered = self.refusals.contains_key(id);
            let place = if id == EMPTY {
                shown.is_empty().then_some(area)
            } else {
                shown.iter().position(|s| s == id).and_then(|i| places.get(i).copied())
            };
            let active = if id == EMPTY { shown.is_empty() } else { Some(id) == focus };
            if let Running::Markdown(m) = running {
                self.place_markdown(m, place.filter(|_| !covered), area, active && !covered);
                continue;
            }
            match place.filter(|_| !covered) {
                Some(r) => wrapper::set_bounds(running.view(), r),
                None => wrapper::set_bounds_offscreen(running.view(), area),
            }
            self.container.set_focusable(running.view(), active && !covered);
        }
    }

    fn place_markdown(&self, m: &MarkdownView, place: Option<Rect>, area: Rect, active: bool) {
        let (bar, page) = match place {
            Some(r) => ui::markdown_places(r, m.mode),
            None => (None, None),
        };
        for (view, at) in [(m.editor.as_ref().map(|e| &e.view), bar), (m.preview.as_ref().map(|p| &p.view), page)] {
            let Some(view) = view else { continue };
            match at {
                Some(r) => wrapper::set_bounds(view, r),
                None => wrapper::set_bounds_offscreen(view, area),
            }
            self.container.set_focusable(view, active && std::ptr::eq(view, m.main()));
        }
    }

    fn place_refusals(
        &self,
        shown: &[String],
        places: &[Rect],
        area: Rect,
        empty: Option<Rect>,
        focus: Option<&String>,
    ) -> serde_json::Map<String, serde_json::Value> {
        let mut placed = serde_json::Map::new();
        for (slot, error) in &self.refusals {
            let place = if slot.is_empty() {
                empty
            } else {
                shown.iter().position(|s| s == slot).and_then(|i| places.get(i).copied())
            };
            match place {
                Some(r) => {
                    wrapper::set_bounds(&error.view, r);
                    placed.insert(slot.clone(), rect_json(Some(r)));
                }
                None => wrapper::set_bounds_offscreen(&error.view, area),
            }
            self.container.set_focusable(&error.view, focus == Some(slot));
        }
        placed
    }
}
```

A placeholder card (`CardView`: `wrapper::build_card`,
`assets/chrome/card.html`) is a view of ours that shows a page's title
and the line under it (`ui::Card`), and what it was last sent to show (`shows`), sent again
when its page says it is ready (`card_ready`), since a script run before
the page has loaded is lost. There is one for each place a row has,
built at launch, so showing one builds nothing. `place_cards` puts a
card in the place of each shown page that has neither a view nor an
error page (`ui::card_places`), in order, and hides the rest; given no
pages, it hides them all (full screen). It returns where each was
placed, by page, for the log. A view moved for a preview is only moved,
as every placement does (`wrapper::set_bounds`): it is the same view, so
its page goes on as it was, never loaded again.

`preview` is the pane's word of the drop its drag shows, or none: it is
kept (`ui::Ui::preview_drop`), logged (`pane-preview`), and the views
arranged for it if that changed what is kept, the keyboard left where it
is. Nothing is built, started or saved, and the pane isn't answered: its
state is unchanged.

```rust
struct CardView {
    view: WebView,
    shows: RefCell<Option<ui::Card>>,
}

impl CardView {
    fn show(&self, card: Option<ui::Card>) {
        if *self.shows.borrow() != card {
            *self.shows.borrow_mut() = card;
            self.send();
        }
    }

    fn send(&self) {
        if let Some(card) = &*self.shows.borrow() {
            let json = serde_json::to_string(card).expect("a card is strings");
            let _ = self.view.evaluate_script(&format!("window.mako && window.mako.show({json});"));
        } else {
            let _ = self.view.evaluate_script("window.mako && window.mako.show(null);");
        }
    }
}

impl Browser {
    fn place_cards(&self, shown: &[String], places: &[Rect]) -> serde_json::Map<String, serde_json::Value> {
        let viewless = |id: &str| !self.running.contains_key(id) && !self.refusals.contains_key(id);
        let at = ui::card_places(shown, places, viewless);
        let mut placed = serde_json::Map::new();
        for (i, card) in self.cards.iter().enumerate() {
            match at.get(i) {
                Some((id, r)) => {
                    card.show(self.ui.card(id));
                    wrapper::set_bounds(&card.view, *r);
                    let _ = card.view.set_visible(true);
                    placed.insert(id.clone(), rect_json(Some(*r)));
                }
                None => {
                    let _ = card.view.set_visible(false);
                }
            }
        }
        placed
    }

    fn card_ready(&self, place: usize) {
        if let Some(card) = self.cards.get(place) {
            card.send();
        }
    }

    fn preview(&mut self, drop: Option<PaneMessage>) {
        testlog::event!("pane-preview", { "drop": drop.as_ref().map(|d| format!("{d:?}")) });
        if self.ui.preview_drop(drop) {
            self.arrange_for(false);
        }
    }
}
```

The window's inner size, in logical pixels, is what the layout is computed
from.

```rust
fn size(window: &Window) -> (u32, u32) {
    let s: LogicalSize<u32> = window.inner_size().to_logical(window.scale_factor());
    (s.width, s.height)
}
```

The test log writes a rectangle as `[x, y, width, height]`, or `null`.

```rust
fn rect_json(r: Option<Rect>) -> serde_json::Value {
    serde_json::json!(r.map(|r| [r.x, r.y, r.width, r.height]))
}
```

### The outline's grey

The outline's grey is chosen from the background of what it outlines
(`ui::Ui::outline`). `active_background` is that background for the
active viewer: its error page's, while it shows one; the terminal's own
dark ground for a terminal; and for a web page, a table's grid or a
launcher the colour the engine last reported for its view, or, before it has, a web view's own
white (`ui::VIEW_BACKGROUND`).

The engine is asked (`read_background`) when a page's load commits and
again when it finishes, since the page's style may come between, and when
a launcher's, a grid's or an error page's page says it is ready. The answer comes
back through the event loop as the view's `Background`, with the view's
key, so an answer from a view since replaced is dropped as any of its
events is; it is kept (`backgrounds`), and if it changed and is the
active viewer's (its error page's, while one shows) the outline is drawn
again in the new grey (`show_outline`), logged as `outline`, without
arranging the views again. A page full screen in the main window has no
outline, as `arrange` says, so then nothing is drawn. On Linux the
engine also answers again, unasked, when the system's light or dark
preference changes (`wrapper/linux.md`, "A view's background").

```rust
impl Browser {
    fn active_background(&self) -> [u8; 3] {
        let Some(id) = self.ui.on_screen().1 else { return ui::VIEW_BACKGROUND };
        if self.refusals.contains_key(&id) {
            return self.backgrounds.get(&format!("error {id}")).copied().unwrap_or(ui::VIEW_BACKGROUND);
        }
        match self.running.get(&id) {
            Some(Running::Terminal(_)) => ui::TERMINAL_BACKGROUND,
            _ => self.backgrounds.get(&id).copied().unwrap_or(ui::VIEW_BACKGROUND),
        }
    }

    fn read_background(&self, id: &str) {
        let (view, gen) = match self.running.get(id) {
            Some(Running::Page(p)) => (&p.view, p.gen),
            Some(Running::Table(t)) => (&t.view, t.gen),
            Some(Running::Launcher(l)) => (&l.view, l.gen),
            _ => return,
        };
        let to = wrapper::ViewSender::new(id, gen, self.proxy.clone());
        wrapper::read_background(view, move |rgb| to.send(ViewEvent::Background(rgb)));
    }

    fn read_error_background(&self, slot: &str) {
        let Some(e) = self.refusals.get(slot) else { return };
        let to = wrapper::ViewSender::new(slot, e.gen, self.proxy.clone());
        wrapper::read_background(&e.view, move |rgb| to.send(ViewEvent::Background(rgb)));
    }

    fn background_read(&mut self, key: String, rgb: [u8; 3]) {
        let active = self.focused().map(|f| if self.refusals.contains_key(&f) { format!("error {f}") } else { f });
        let changed = self.backgrounds.insert(key.clone(), rgb) != Some(rgb);
        if changed && active.as_deref() == Some(key.as_str()) {
            self.show_outline();
        }
    }

    fn show_outline(&mut self) {
        let shown = self.ui.rows.shown();
        if self.full_screen.as_ref().is_some_and(|p| shown.contains(p)) && !wrapper::FULL_SCREEN_OWN_WINDOW {
            return;
        }
        let (w, h) = size(&self.window);
        let a = self.ui.layout(w, h);
        let outline = self.draw_outline(&a);
        testlog::event!("outline", { "rect": rect_json(outline.map(|o| o.rect)), "grey": outline.map(|o| o.grey) });
    }
}
```

`draw_outline` sets the outline for an arrangement, and keeps the
find bar, the right pane and the popup, when they
are shown, drawn above it (the coordinator's ruling, T3): the outline
leaves their places out (`Container::keep_clear`, which Linux's painting
needs), and the views over the pages are raised again after the outline
is set, in `raise_over`'s order, the popup last
(`wrapper::raise`; each arrangement first tells the container it begins,
`Container::arranging`, so that macOS's raise knows the order of this
arrangement's raises). On macOS the outline is put below the raised
views and a raise moves a view only when something that should be under
it covers it, so usually nothing moves; on Linux a raise moves nothing
of the keyboard. The find bar, when it has the keyboard and the panel
isn't open, is given it again, and so is the open panel, which has the
keyboard (`arrange`): a raise that does move a view on macOS may take
its first responder, and `show_outline` (a page's background read) comes
while the panel is in use, with no arrangement after it to give it back.

```rust
impl Browser {
    fn draw_outline(&self, a: &ui::Arrangement) -> Option<ui::Outline> {
        let outline = self.ui.outline(a, self.active_background());
        self.container.outline(outline);
        let popup = self.shown_popup(a);
        self.container.keep_clear([a.find, a.notices, popup]);
        self.raise_over(a);
        if a.find.is_some() && popup.is_none() && self.ui.find.keyboard() {
            wrapper::focus(&self.finder);
        }
        if popup.is_some() {
            wrapper::focus(&self.popup);
        }
        outline
    }
}
```

`raise_over` is the one place the views over the pages are put in their
order, bottom to top, each over the ones before it: the right pane;
the pages' dialogs (`wrapper::raise_dialogs`), each its page's and to be
answered there, so never under the pane; the find bar, beside the pane
(`ui::find_bar_beside`) and over the pane only on a page with no room
beside it; the suggestion list, which the user is typing into, so over
the pane too; and the popup.
Only the views shown are raised (the popup once its page has drawn,
`shown_popup`), and the dialogs always. Both `place_bar_and_pane` and
`draw_outline` raise through it, so a later raise can't put a view back
under one that should be under it.

```rust
impl Browser {
    fn raise_over(&self, a: &ui::Arrangement) {
        if a.notices.is_some() {
            wrapper::raise(&self.notices);
        }
        wrapper::raise_dialogs();
        if a.find.is_some() {
            wrapper::raise(&self.finder);
        }
        if a.suggest.is_some() {
            wrapper::raise(&self.suggest);
        }
        if self.shown_popup(a).is_some() {
            wrapper::raise(&self.popup);
        }
    }
}
```

### Dragging a divider

Each motion of a drag moves that divider's place in the split
(`ui::Ui::drag_divider`, the divider named by its place, 0 the leftmost),
the selected row's split, and if it moved, the views are arranged again,
which logs `arrange`. Nothing is written: the split is kept in memory
for the row, shown again when the row is, until the browser quits, and
never saved (D39 as the Human ruled it on 2026-11-24; `ui.md`, "The
file").

```rust
impl Browser {
    fn drag_divider(&mut self, divider: usize, x: f64) {
        let (w, _) = size(&self.window);
        if self.ui.drag_divider(w, divider, x) {
            self.arrange();
        }
    }
}
```

### Full screen

A page may go full screen (D20, D66). On macOS the engine moves it to a
window of its own and the main window is left as it is (under "Arranging
the views"). On Linux it stays in the main window, and while it is full
screen it has the whole window and nothing else of the browser's is on
screen: the bar, the pane, the popup (which going full screen closes,
`full_screen_changed`), the find bar and the right pane (each left open,
and shown again after), the dividers and the
outline are hidden, and
every other view, the other pages of its row included, is moved off the
window as hidden pages are (`place_pages`, with the page as the only one
shown and the whole window as its place), and so is every error page
(`place_refusals`, with none shown). The page keeps the keyboard and stays the one page that may be full screen.
Leaving full screen arranges the views as before (`arrange`), since nothing
about the layout was changed but where the views were put: the pane's
state, the selected row and the split are as they were.

`allow_full_screen` records the one page that may go full screen. The
engine's own setting for element full screen stays on for every page's
view, so every page sees full screen as supported (`document.fullscreenEnabled`)
whenever it reads it, whichever page had the focus then: a page that reads
it once, as it loads or builds its player (as YouTube's seems to:
inferred, unchecked), and is told no never offers full screen.

The browser refuses a page that isn't the shown, focused page when it
asks. Neither engine has a public way to refuse before the page is in:
WebKitGTK emits `enter-fullscreen` after the page is full screen, and on
macOS the request shows only as a change of WKWebView's `fullscreenState`
(which changes are requests is in `wrapper/macos.md`).
So the full-screen watch asks `may_full_screen` once per request, a page
it doesn't name is logged as `full-screen-refused` and taken straight out
of full screen (`Container::watch_full_screen`), and nothing of it is
reported as `Entered` or `Left`. The refused page sees full screen begin
and end; nothing of the browser's changes, and the main window never goes
full screen (the `fullscreen-focus` integration scenario, on Linux).

```rust
impl Browser {
    fn arrange_full_screen(&mut self, page: String) {
        let (w, h) = size(&self.window);
        let whole = Rect { x: 0, y: 0, width: w, height: h };
        let _ = self.bar.set_visible(false);
        let _ = self.pane.set_visible(false);
        let _ = self.suggest.set_visible(false);
        let _ = self.finder.set_visible(false);
        let _ = self.popup.set_visible(false);
        let _ = self.notices.set_visible(false);
        for divider in &self.dividers {
            divider.place(None);
        }
        self.place_cards(&[], &[]);
        self.container.outline(None);
        self.place_pages(std::slice::from_ref(&page), &[whole], whole, Some(&page));
        self.place_refusals(&[], &[], whole, None, Some(&page));
        self.allow_full_screen(Some(page.clone()));
        testlog::event!("arrange-full-screen", { "page": page, "area": rect_json(Some(whole)) });
        if let Some(running) = self.running.get(&page) {
            running.focus(&self.bar);
        }
    }

    fn allow_full_screen(&mut self, page: Option<String>) {
        *self.may_full_screen.borrow_mut() = page;
    }
}
```

`full_screen_changed` acts on what the page's view reported. Only the page
`may_full_screen` names gets as far as `Entered`: the full-screen watch
takes any other out again at once. Going full screen records the page, closes the
popup, and arranges the views for it; leaving it arranges the views as
before, the popup still closed and the right pane, if open, shown again. Leaving is the
engine's (`Container::watch_full_screen`).

`Asked` and `Refused` come only on macOS. `Asked` comes as a page's
request is first seen, before WebKit moves anything, and the browser notes
there, by page (`full_screen_asked`), where the keyboard is: in the bar,
in the pane, or elsewhere (`KeyboardWas`, read with
`wrapper::has_keyboard`). `Refused` comes once WebKit has put a refused
page's view back (`fullscreenState` at 0 again). WebKit may have begun
moving it into its full-screen window, so the views are arranged again,
which places the refused view where its row has it (off the window if the
row is hidden). Where the keyboard is by then says nothing of where the
user was: WebKit gives the refused view the keyboard as it puts it back
(`wrapper/macos.md`). So the keyboard goes back to where the note says. If
it was in the bar or the pane (the user typing in the address field, or in
the pane), the views are arranged without giving it (`arrange_for`, with
`keyboard` false) and that view is given it again, unless the downloads
panel or the popup is open, which the arrangement gives it. Otherwise,
or with no note, the arrangement gives it as it always does: to the
focused page, its error page, or the find bar. `Entered` and `Left` drop
the note. Only the view is given the keyboard again: the bar's address
field closes as its view loses the keyboard, as it does when the window
loses it (its `blur` handler, unless the bar is a launcher's; by reading,
unchecked), and isn't opened again.

On Linux a refused page's view never leaves its place in the main window,
so nothing is reported and nothing is arranged; a key typed after the
refusal reached the focused page in a one-off probe of the
`fullscreen-focus` cases, which no check keeps. The
`fullscreen-refused-keyboard` integration scenario hands this method an
`Asked` and then a `Refused` on Linux (the live steps
`full-screen-asked` and `full-screen-refused`, the second first giving the
refused view the keyboard, as WebKit does), so what it does with the
keyboard is checked there, for the address field and for the page; the
pane's case is not, and the macOS watch that reports both is not run.

```rust
impl Browser {
    fn full_screen_changed(&mut self, id: &str, change: wrapper::FullScreen) {
        match change {
            wrapper::FullScreen::Asked => {
                let was = if wrapper::has_keyboard(&self.bar) {
                    KeyboardWas::Bar
                } else if wrapper::has_keyboard(&self.pane) {
                    KeyboardWas::Pane
                } else {
                    KeyboardWas::Elsewhere
                };
                self.full_screen_asked.insert(id.to_string(), was);
            }
            wrapper::FullScreen::Entered => {
                self.full_screen_asked.remove(id);
                self.full_screen = Some(id.to_string());
                let closed = self.ui.close_panels();
                self.arrange();
                if closed {
                    self.panels_closed();
                }
            }
            wrapper::FullScreen::Left => {
                self.full_screen_asked.remove(id);
                if self.full_screen.as_deref() == Some(id) {
                    self.full_screen = None;
                    self.arrange();
                    self.push_bar();
                }
            }
            wrapper::FullScreen::Refused => {
                let was = self.full_screen_asked.remove(id).unwrap_or(KeyboardWas::Elsewhere);
                if was == KeyboardWas::Elsewhere {
                    self.arrange();
                    return;
                }
                self.arrange_for(false);
                if self.ui.popup().is_some() {
                    return;
                }
                let _ = if was == KeyboardWas::Bar { self.bar.focus() } else { self.pane.focus() };
                testlog::event!("full-screen-keyboard", { "entry": id, "to": format!("{was:?}") });
            }
        }
    }
}
```

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum KeyboardWas {
    Bar,
    Pane,
    Elsewhere,
}
```

## Telling the bar and the pane

`push_bar` sends the bar its state (`ui::Ui::bar`), unless the UI says it
is unchanged; `push_bar_as` is the same, sent even when unchanged
(`forced`, the bar's page just loaded), and naming in the test log the
notice that has just come (`notify`). First the notices whose condition
no longer holds go (`ui::Notices::prune`, under "The notices", each
logged `notice-gone`), so the bell counts only those still relevant;
after the bar, the right pane is sent its notices' state if that changed
(`push_notices`). What the UI reads of the focused page's view
(`ui::BarPage`) comes from the engine: its address (`shown_url`), whether it
is loading, and whether back and forward are possible. Whether the bar
shows the launcher's state is the navigator's, by the focused page's kind
(`ui::Ui::bar`), not the view's: a page another page opened with an empty
address (`window.open()`, `take_born`) is a web page, never the launcher.
While the focused page, or the empty view, shows the error page (D141),
the bar is given the refused address instead, with Back possible where
something was there before, and Reload for a failed load's
(`refused`, `can_reload`; "Refused addresses"). A focused Markdown page
("A Markdown page") gives the file's `file:` address, the page's own in
the rows, not its view's (which is the viewer's `mako-md:` one), so the
field shows the file and Reload reads it again (`reload_markdown`); it
has no history and never shows as loading, and the bar is told it is a
Markdown page (`markdown`), on whose view find, zoom and printing don't
act yet (the menus grey them there). A new document ("A new document")
gives no address: the field is empty, as a new page's is, and the star
doesn't show; nor does a page's source ("The Develop menu"), which has
no load, nothing to go back or forward to, and none of a web page's
commands (the menus grey them, as for an address that isn't shown). A focused table gives its file's address, the page's in
the navigator, and nothing else: it has no load, and nothing to go back
or forward to (W6). A focused terminal gives
the folder its shell started in (`viewer::start_folder`), shown from home
(`ui::folder_shown`), which the bar shows with "Terminal" (D176). The state can't fail to serialize: it is strings and flags. The shield shows the trust switch,
whatever is focused (D154). The state reaches the bar's page as a script
(`update_bar`, below), numbered for the tests (`bar_number`). The test
log's `address` event gives the shield as `trust`: `"trusted"` or
`"untrusted"`, the launcher's state (`empty_page`) as `empty`, and
whether the field holds a refused address as `refused`, whether the
focused page is a Markdown page as `markdown`, the star's
state as `starrable` and `starred` (M6 T16), the notice just come as
`notice` (its details, or empty), and the bell as `bell`: the count of
notices open, whether the right pane is open, and the downloads'
progress.

```rust
impl Browser {
    fn push_bar(&mut self) {
        self.push_bar_as("", false);
    }

    fn push_bar_as(&mut self, notice: &str, forced: bool) {
        for id in self.ui.notices.prune(&self.conditions()) {
            testlog::event!("notice-gone", { "id": id });
        }
        let refused = self.refusals.get(&self.focused_slot()).map(|e| ui::BarPage {
            url: e.address.clone(),
            can_go_back: self.back_of(&self.focused_slot()) != Back::Nothing,
            refused: true,
            can_reload: e.retry.is_some(),
            ..ui::BarPage::default()
        });
        let page = refused.or_else(|| {
            self.focused_view().map(|p| ui::BarPage {
                url: p.shown_url(),
                loading: wrapper::is_loading(&p.view),
                can_go_back: p.view.can_go_back().unwrap_or(false),
                can_go_forward: p.view.can_go_forward().unwrap_or(false),
                ..ui::BarPage::default()
            })
        });
        let page = page.or_else(|| {
            let id = self.focused()?;
            let url = Some(self.ui.rows.page(&id)?.url.clone()).filter(|u| !viewer::markdown::made_this_run(u)).unwrap_or_default();
            match self.running.get(&id) {
                Some(Running::Markdown(m)) => Some(ui::BarPage { url, markdown: true, markdown_mode: Some(m.mode), ..ui::BarPage::default() }),
                Some(Running::Table(_) | Running::Source(_)) => Some(ui::BarPage { url, ..ui::BarPage::default() }),
                _ => None,
            }
        });
        let page = page.or_else(|| {
            let terminal = self.ui.rows.focused_page().is_some_and(|p| p.kind == Kind::Terminal);
            let folder = viewer::start_folder().filter(|_| terminal)?;
            Some(ui::BarPage { folder: ui::folder_shown(&folder, dirs::home_dir().as_deref()), ..ui::BarPage::default() })
        });
        let state = self.ui.bar(page.unwrap_or_default(), self.maker.trusted.get(), forced || !notice.is_empty());
        self.show_menus();
        self.push_notices();
        self.update_field();
        let Some(state) = state else { return };
        let seq = self.bar_number();
        let json = serde_json::to_string(&state).expect("the bar's state serializes");
        testlog::event!(
            "address",
            {
                "url": state.url, "domain": state.display.domain, "notice": notice, "terminal": state.terminal,
                "folder": state.folder,
                "loading": state.loading, "empty": state.empty_page, "refused": state.refused, "seq": seq,
                "markdown": state.markdown,
                "starrable": state.starrable, "starred": state.starred,
                "trust": if state.trusted { "trusted" } else { "untrusted" },
                "shield": state.shield,
                "bell": { "count": state.bell.count, "open": state.bell.open },
            },
        );
        update_bar(&self.bar, &format!("window.mako && window.mako.update({json});"), seq);
    }
}
```

The bar's page runs the script some time after it is sent, and until then
it still has its old state: a click on Back, say, may find it disabled.
So the tests are told when the page has run each state: each state sent
is numbered (the `address` event carries the number), and in a test-hooks
build with logging on the script is sent with a callback, which logs
`bar-updated` with the same number once the page has run it. A test waits
for the `bar-updated` of the very state it read. Otherwise the script is
sent as it is. A plain build only ever does that.

```rust
fn update_bar(bar: &WebView, script: &str, seq: u64) {
    #[cfg(feature = "test-hooks")]
    if testlog::enabled() {
        let _ = bar.evaluate_script_with_callback(script, move |_| testlog::event!("bar-updated", { "seq": seq }));
        return;
    }
    let _ = seq;
    let _ = bar.evaluate_script(script);
}
```

The number is kept only in a test-hooks build (`bar_seq`; D59: the
shipped browser holds nothing only the tests read). In a plain build
nothing reads it, and `bar_number` is always 0.

```rust
impl Browser {
    #[cfg(feature = "test-hooks")]
    fn bar_number(&mut self) -> u64 {
        self.bar_seq += 1;
        self.bar_seq
    }

    #[cfg(not(feature = "test-hooks"))]
    fn bar_number(&mut self) -> u64 {
        0
    }
}
```

`push_downloads` sends the right pane's Downloads tab the list's state
(`ui::DownloadList::state`), with whether the platform can pause and
resume a download (`wrapper::CAN_PAUSE`; every platform can cancel one),
and logs it as `downloads` (`open`, whether the pane is open at
Downloads, with the state's fields). Like the bar's, the state
is strings, numbers and flags, and can't fail to serialize.

```rust
impl Browser {
    fn push_downloads(&self) {
        let state = self.ui.downloads.state(wrapper::CAN_PAUSE);
        let open = self.ui.right_open() && self.ui.right_tab() == ui::RightTab::Downloads;
        testlog::event!("downloads", { "open": open, "pause": state.pause, "items": state.items });
        let json = serde_json::to_string(&state).expect("the downloads' state serializes");
        let _ = self.notices.evaluate_script(&format!("window.mako && window.mako.downloads({json});"));
    }
}
```

`push_pane` sends the pane its state (`ui::Ui::pane`), telling the UI which
pages have a running view, with, while the pane is open on its History
tab, the history's list (`ui::Ui::history_pane`, given the visits and
their generation, the time now, `visit_time`, and the local time's
offset, `local_offset`; worked out again only when the visits, the
filter, the page or the day changed). Closed, or on another tab, the
pane is sent no history, and none is worked out. It too is strings and flags. In a test-hooks
build a test may hold the pane's state back (`hold-pane`, under "Live
steps"): it is then neither logged nor sent, only noted, and the latest
is sent when the hold ends.

```rust
impl Browser {
    fn push_pane(&self) {
        #[cfg(feature = "test-hooks")]
        if self.pane_held.get() {
            self.pane_waiting.set(true);
            return;
        }
        let mut state = self.ui.pane(|id| self.running.contains_key(id));
        state.ended = self.ui.take_drag_ended();
        if state.tab == ui::Tab::History && self.ui.pane_open() {
            state.history = Some(self.ui.history_pane(self.history.visits(), self.history.generation(), visit_time(), &local_offset));
        }
        testlog::event!("pane", state);
        let json = serde_json::to_string(&state).expect("the pane's state serializes");
        let _ = self.pane.evaluate_script(&format!("window.mako && window.mako.update({json});"));
    }
}
```

## The favorites

The favorites (M6 T16, `ui.md`, "The favorites") change in seven places:
the star, its menu item and its key (`toggle_favorite`); Add Lane to
Favorites, the menu bar's item and its key, on the selected lane
(`toggle_lane_favorite`); the lane's menu, on the row it names
(`toggle_lane_favorite_row`); a launcher's remove controls
(`handle_launcher`, above); the pane's Favorites tab, which removes and
moves them (`handle_tabs`, under "Messages from the pane"); a drop
on the Favorites tab (`favorite-drop`), which only adds
(`ui::Ui::favorite_drop`) and logs as the star or Add Lane to Favorites
does, with `starred` true; and Favorites sections, a new one and a
rename, collapse, delete or move (`favorites_section`). The lane's
menu sends `command` with `toggle-lane-favorite` and that row's id. Rust
acts on that row only, and an id the rows don't hold changes nothing.
`toggle_favorite`
stars or unstars what the bar shows, where the bar says the star applies
(`ui::Ui::toggle_favorite`), and logs it (`favorite`, with the address
and whether it is starred now). It is the user acting, as Home is, so
the bar's old notice goes with the state it is sent.

```rust
impl Browser {
    fn toggle_favorite(&mut self) {
        let Some((url, starred)) = self.ui.toggle_favorite() else { return };
        testlog::event!("favorite", { "url": url, "starred": starred });
        self.favorites_changed();
    }
}
```

`toggle_lane_favorite` is Add Lane to / Remove Lane from Favorites (M6
T36): it stars or unstars the selected lane, all its pages, where the
UI says it can be a favorite (`ui::Ui::toggle_lane_favorite`), and logs
it (`favorite-lane`, with the addresses and whether it is a favorite
now).

```rust
impl Browser {
    fn toggle_lane_favorite(&mut self) {
        let Some((urls, starred)) = self.ui.toggle_lane_favorite() else { return };
        testlog::event!("favorite-lane", { "urls": urls, "starred": starred });
        self.favorites_changed();
    }
}
```

`note_favorites` follows a change of the list: the file is written
(`ui::FavoritesFile::save`, as the navigator's is: no timer, an unchanged
list never rewritten, a failure on standard error, in the test log, and
the first of a run in the pane, sent with the state that follows), and
every launcher running is sent the list (`push_launchers`). The bar is
told its state, so the star follows (a launcher's removal of the shown
page's favorite empties it), unless `ended`: a drag that has ended is
answered by `apply_for`, which sends the bar itself. `pane` sends the
pane, whose Favorites tab shows the list. A drop and the lane menu's
command pass `pane` false and then call `answer`, so the pane is sent
once. `favorites_changed` is that call with the bar and the pane both
sent here, for every other change of the list.

```rust
impl Browser {
    fn note_favorites(&mut self, ended: bool, pane: bool) {
        match self.favorites.save(&self.ui.favorites) {
            ui::Saved::Unchanged => {}
            ui::Saved::Written => testlog::event!("favorites-saved", {}),
            ui::Saved::Failed { error, notice } => {
                eprintln!("favorites couldn't be saved: {error}");
                testlog::event!("favorites-save-failed", { "error": error.to_string() });
                if let Some(notice) = notice {
                    self.ui.set_pane_notice(notice);
                }
            }
        }
        if !ended {
            self.push_bar();
        }
        if pane {
            self.push_pane();
        }
        self.push_launchers();
    }

    fn push_launchers(&self) {
        let launchers: Vec<String> =
            self.running.iter().filter(|(_, r)| matches!(r, Running::Launcher(_))).map(|(id, _)| id.clone()).collect();
        for id in launchers {
            self.push_launcher(&id);
        }
    }

    fn favorites_changed(&mut self) {
        self.note_favorites(false, true);
    }
}
```

`push_launcher` sends one launcher its state (`ui::Ui::launcher`, the
favorites), which its page shows (`window.mako.update`, in
`assets/launcher/launcher.html`), and logs it (`launcher-state`, with the
page's id and the list).

```rust
impl Browser {
    fn push_launcher(&self, id: &str) {
        let Some(Running::Launcher(l)) = self.running.get(id) else { return };
        let state = self.ui.launcher();
        testlog::event!("launcher-state", { "entry": id, "favorites": state.favorites });
        let json = serde_json::to_string(&state).expect("the launcher's state serializes");
        let _ = l.view.evaluate_script(&format!("window.mako && window.mako.update({json});"));
    }
}
```

## Saving the navigator

The navigator is saved to its file (`ui::NavigatorFile::save`), and the
browser uses no timer to save it (D58). `save` is called right after each of
the user's actions (`apply`), a zoom (`zoom`) and opening or closing the pane
(`toggle_pane`), when a navigation the user started commits, at quit and
on a termination signal. Each save first takes the window's frame
(`frame`, kept as it was while the window is full screen, maximized or
minimized), so a window moved or resized is written with the next save,
at quit at the latest. The file is written with `judged`'s marks, each
while its page's address is still the one noted there ("A Markdown
page"). A change a page makes by itself (its
address, its title) only changes the rows in memory, so it is written with
the next save. An unchanged navigator is never rewritten. A write that
fails is reported on standard error and in the test log, and the first
failure of a run in the pane.

```rust
impl Browser {
    fn save(&mut self) {
        if let Some(f) = frame(&self.window) {
            self.ui.rows.set_frame(f);
        }
        match self.file.save(&self.ui.rows, &self.judged, &self.modes) {
            ui::Saved::Unchanged => {}
            ui::Saved::Written => testlog::event!("navigator-saved", {}),
            ui::Saved::Failed { error, notice } => {
                eprintln!("navigator couldn't be saved: {error}");
                testlog::event!("navigator-save-failed", { "error": error.to_string() });
                if let Some(notice) = notice {
                    self.ui.set_pane_notice(notice);
                    self.push_pane();
                }
            }
        }
    }
}
```

## Trust

Trust is one switch for the whole open web, levels 2 and 3 (D154), shown
by the shield, a button of the bar right of the address field (D171),
whose click sends `toggle-trust`. The switch is kept in the navigator's
file and restored at launch unless Settings says Always untrusted (D227,
changing D154's rule that it was never stored). Each web page's view takes its rules from the
switch once, when it is made (`Maker::content_view`). No trust change
happens inside a living view. The one change inside a living view is a
newer set of lists, swapped into every living view that blocks
(`refresh_blocking`, under "Block lists").

The switch owns no behaviour itself: it switches its members (blocking,
site data, history; `ui::TrustLinks`), each to its safer form while
untrusted and its looser one while trusted, unless the user fixed it in
Settings (the Trust group). `Maker::looser` is the form a member takes
now, from the switch and the settings, and `keeps` the site data's:
whether a web page's view made now keeps its site data in the saved
store.

```rust
impl Maker {
    fn looser(&self, member: ui::Member) -> bool {
        self.links.get().looser(member, self.trusted.get())
    }

    fn keeps(&self) -> bool {
        self.looser(ui::Member::SiteData)
    }
}
```

So `toggle_trust` flips the switch, logs it, saves it (`save`, so a quit
after the flip keeps it), and ends every web page
(`end_web_pages`), whatever the members' settings: every page loads
again, so what holds for a flip holds with every member fixed too.
`end_web_pages` ends them, and gives the focused page the keyboard
(`keyboard`) after a flip, the shield being in the browser's window, but
not after a change in the Settings window, which keeps it:
each web page is ended in the engine at once (`wrapper::end_page`; on
Linux its web process is ended, since a dropped view's page runs on until
its process handles the close; on macOS WebKit has no public call for it,
see `macos.md`), its view is dropped (`stop`), and from then on the page
asks for nothing. That holds on Linux (the `trust-switch-loads` scenario:
no listed request a running page asks for after its view is dropped
reaches the server, and a page mid-load at the flip sends none); on macOS
`end_page` does nothing, and a page ends when its view is freed, so it
may still ask for requests for a moment after the flip. At M5's Mac
session of 2026-11-22 (`docs/archive/plans/M5-mac-sessions.md`) the flood page's
requests stopped when its row closed, and flipped views were freed within
about 60 ms. Q33 still open: how many requests a page asks for in that
moment wasn't counted. Then `apply_for` gives each
page on screen a new view at once, loading the page's address as the navigator holds it; every
other row waits unloaded until it is selected, as any row without a view
does. Every web view goes together, so a pop-up and its opener, which
share a web process, both go. A new page's view built and not yet given a
row (`born`) is given its row first (`take_born`), so that it is ended
too. Our own views (the bar, the pane, the right pane, the settings
panel, the popup, the find bar, the launcher, a terminal) are left as
they are, and so is a download under way: it isn't a page's. The
shield changes only when the user clicks it: there is no hold, and it is
never greyed out, whatever is focused.

```rust
impl Browser {
    fn toggle_trust(&mut self) {
        let trusted = !self.maker.trusted.get();
        self.maker.trusted.set(trusted);
        self.ui.rows.set_trusted(trusted);
        testlog::event!("trust-changed", { "trusted": trusted });
        if !trusted {
            self.file_link_files.clear();
        }
        self.save();
        self.end_web_pages(true);
    }

    fn end_web_pages(&mut self, keyboard: bool) {
        self.take_born();
        let pages: Vec<String> =
            self.running.iter().filter(|(_, r)| matches!(r, Running::Page(_) | Running::Markdown(_))).map(|(id, _)| id.clone()).collect();
        for id in &pages {
            if let Some(Running::Page(p)) = self.running.get(id) {
                wrapper::end_page(&p.view);
            }
        }
        for id in pages {
            self.stop(&id);
        }
        self.apply_for(keyboard);
    }
}
```

### What trusted mode keeps

The switch also decides what a page keeps (D167, D168), through the
site-data and history members; below, "untrusted" and "trusted" are
their safer and looser forms, which the switch gives them unless the
user fixed them. Untrusted, each
web page's view keeps its site data in a store of its own, in memory
(D46), and a page it opens shares it (D126). The store goes with the last
view that holds it, so an untrusted page's cookies go at the first of
three: its row closes (its view is dropped, `stop`), the browser quits
(memory is all it had), or the switch is flipped (every web page's view
is ended and dropped, above). A store a page and the pages it opened
share lives until the last row using it closes: a pop-up whose opener's
row has closed keeps the store, and its cookies, until its own row
closes (the coordinator's ruling, 2026-11-23). Nothing else holds such a
store: a view whose page is ended at a flip is dropped at once, and one
built and not yet given a row is given its row first, so it is ended
with the rest. A download under way when its page goes is the engine's,
and keeps what it needs of the store until it ends (ruled fine, the same
day). A test-hooks build logs each
untrusted store's end (`watch_store`, under "Test hooks").

Trusted, every web page's view keeps its site data in one store that is
saved: WebKit's own (`wrapper::SavedStore`), in the data folder on Linux
and where WebKit keeps an app's on macOS. So trusted logins survive a
restart, and nothing of the untrusted stores ever reaches it. Being one
store, it is shared by every trusted page, as a browser's normal pages
share theirs: a sign-in one trusted page answers is kept for the session,
and is there for other trusted pages of the same site (ruled fine, the
coordinator, 2026-11-23: that is the trusted store's meaning).

While the history records (by default, while trusted), each visit is
appended to it (`ui::History`, D168): main tells it of every commit of a
web page's view with whether it records (`Maker::looser`) and the time
(`visit_time`), of every title, and of the end of every view; a visit
made while it doesn't record is never written. What it wrote
is logged (`history-visit`), and sent to the pane while it shows its
History tab (M6 T36), and an append that failed is reported on
standard error and in the test log, and the first failure of a run in the
pane, as a failed save of the navigator is.

```rust
impl Browser {
    fn appended(&mut self, id: &str, appended: ui::Appended) {
        match appended {
            ui::Appended::Nothing => {}
            ui::Appended::Written(v) => {
                testlog::event!("history-visit", { "entry": id, "url": v.url, "title": v.title });
                if self.ui.rows.tab() == ui::Tab::History {
                    self.push_pane();
                }
            }
            ui::Appended::Failed { error, notice } => {
                eprintln!("a visit couldn't be added to the history: {error}");
                testlog::event!("history-failed", { "entry": id, "error": error.to_string() });
                if let Some(notice) = notice {
                    self.ui.set_pane_notice(notice);
                    self.push_pane();
                }
            }
        }
    }
}
```

A visit's time is the wall clock's, in whole seconds since the Unix
epoch, read through the browser's one clock (`ui::Clock`, D138).

```rust
fn visit_time() -> u64 {
    ui::Clock::unix_secs() as u64
}
```

### Clearing what trusted mode keeps

Clear Browsing Data… (D180) clears any of three things, each on its own:
the history, the cookies and site data (together, with the sign-ins
remembered for the session but not HSTS: the coordinator's rulings,
2026-11-23; `wrapper::WebData`), or the cache.
Each clears what was kept on disk: by default only trusted pages keep
anything, but the Trust settings can keep an untrusted page's site data
or visits too, and those are in the same saved store and history, so
they are cleared alike (the popup's panel says so). `clear_history` removes the
history's file (`ui::History::clear`), and with it the page icons
earlier versions kept, if any are left
(`wrapper::SavedStore::forget_old_icons`; Mako keeps none, D170): they
too say which sites were visited, as Chrome drops favicons with the
history (the coordinator's ruling, 2026-11-23). It logs `cleared` as
working only if both did, and the pane is sent its state, whose History
tab is then empty. A history file that can't be removed is also said
there, in the pane's notice (as `History::remove` says a visit that
stays), and on standard error; icons that can't be deleted, on standard
error alone. `clear_web_data` asks the engine to
clear the saved store's cookies and site data, or its cache
(`wrapper::SavedStore::clear`),
and the engine answers when it is done. Each logs `cleared` with whether
it worked, and a failure on standard error too. Clear Browsing
Data…'s Clear calls them, each for what was checked (D180; "The popup"),
and so does the test hooks' `clear` step (under "Test hooks").

```rust
impl Browser {
    fn clear_history(&mut self) {
        let cleared = self.history.clear();
        if let Err(e) = &cleared {
            eprintln!("the history couldn't be cleared: {e}");
            self.ui.set_pane_notice(format!("Your history couldn't be cleared ({e})."));
        }
        let icons = self.maker.saved.forget_old_icons();
        if let Err(e) = &icons {
            eprintln!("the old saved icons couldn't be deleted: {e}");
        }
        testlog::event!("cleared", { "what": "history", "ok": cleared.is_ok() && icons.is_ok() });
        self.push_pane();
    }

    fn clear_web_data(&self, what: wrapper::WebData) {
        let name = what.name();
        self.maker.saved.clear(what, move |cleared: Result<(), String>| {
            if let Err(e) = &cleared {
                eprintln!("the {name} couldn't be cleared: {e}");
            }
            testlog::event!("cleared", { "what": name, "ok": cleared.is_ok() });
        });
    }
}
```

## Block lists

The browser blocks ads and trackers while blocking takes its safer form
(by default, while untrusted: D154; the blocking member of the trust
switch, under "Trust") with EasyList and EasyPrivacy, enforced by WebKit (D102, D103, D107). The lists
are downloaded by the browser itself, with the system's networking
(`wrapper::fetch`), converted to WebKit's rules by the converter
(`viewer::blocklist`, `blocklist.md`), and compiled by WebKit in a helper
process (D137, "The compile helper", below), so that a list line that
makes WebKit's compiler crash, hang or run out of memory takes only the
helper down. Everything is driven by events: each download's answer, the
helper's end and WebKit's answer to a load arrive as `ListsEvent`s
(`wrapper/mod.md`); nothing waits on a clock.

The lists' rules come as a set of two rule lists, one for blocking and
one for hiding (`blocklist.md`, "Converting lists"), compiled by WebKit
apart, so that an exception for every load of a site's pages, which a page
exception and `$generichide` mean, undoes only what is in its own list (T21
part C). The set is one unit everywhere below: compiled, loaded, given to
a view, swapped and kept together, and in force only once WebKit has
accepted every list of it. A list with no rules (the hiding list of lists
with no hiding) isn't in the set, since WebKit refuses an empty list.

The set in force is kept: the helper compiles it into the store in
the data folder's `block-lists` folder, and `installed.toml` there names
it, so the next launch loads it from the store before any page loads, and
blocks from its first page. A first launch has nothing kept: the lists
are downloaded at once, and pages load unblocked by them until the first
set is ready (D103's known risk); from then on they are blocked, living
pages that block included (D154; by default, the untrusted ones).

The lists stay current by checking with their server (D103, D150, "When
the lists are checked", below): at launch and on waking (the lifecycle
triggers, D108), and at every page load (D150), each list that is due is
asked about with a conditional request.
"Not changed" restarts its expiry and changes nothing; a changed list is
compiled with the other's text in force, and swapped in by the same path
as the first set, so blocking never lapses.

To compile one changed list with the other, the browser keeps the text of
each list in force, beside the set it built (`lists-<set>`), rather than
a compiled set for each list. The converter reads both lists as one: an
exception (`@@`) in one undoes a filter of the other, a `$badfilter` in
one cancels the other's filter, and the rules are written in one order
for both, the page blocks after the rule that spares the page the user
goes to (D156; `blocklist.md`, "Converting lists"). Rule lists compiled
from each downloaded list apart would lose all of that, since WebKit
applies each rule list's `ignore-previous-rules` within that list only:
the split is by kind of rule (blocking, hiding), not by downloaded list,
and both kinds are converted from both texts. So the list that didn't
change keeps its text, and the set is compiled again from both texts,
which gives the unchanged list the same rules it had.

A new set is used only once WebKit has accepted it (D120 B): if the
download fails, the helper crashes or exits without an answer, WebKit
refuses the rules of any list of the set, or the lists give no rules, or
more than WebKit takes in one of the rule lists (its limit is per list,
`MAX_RULES`), the set in force stays, both of its lists (at a first
launch, none), and the local-network guard's rules, a filter of their own,
are never touched. An empty list is never handed to WebKit. What the user
sees is the test log's `blocklist-kept`, with the reason: so far nothing
on screen. For a set that outgrows WebKit's limit, D145 asks for a notice that the lists
couldn't be updated. It isn't built: M5 moved only the notices there
were out of the address field (D141, Q19's provisional default), and
added none.

`Lists` holds:

- `dir`, the `block-lists` folder;
- `installed`, the compiled rules in force, if any, shared with `Maker`,
  which gives them to every content view made while blocking takes its
  safer form (by default, untrusted), and
  swapped into the living ones (`refresh_blocking`);
- `kept`, what `installed.toml` names: the number of the set in force (or
  of the last one kept, if the store couldn't load it at launch), its rule
  lists and how many rules each has;
- `stage`, what is under way, if anything;
- `checks`, for each list (in `LIST_NAMES`' order), what its last good
  check left (`ListCheck`), or nothing if no text of it is in force;
- `offset`, seconds added to the wall clock the lists' expiry is judged by
  (`lists_now`): always 0, but in a test-hooks build ("The lists' clock").

```rust
struct Lists {
    dir: PathBuf,
    installed: Rc<RefCell<Option<Rc<RuleSet>>>>,
    kept: Option<Kept>,
    stage: Stage,
    checks: Vec<Option<ListCheck>>,
    offset: f64,
}
```

One round goes through these stages in turn, and back to `Idle` when it
ends, however it ends. One round runs at a time (D153): a trigger that
comes while a round is under way, downloading, compiling or loading, does
nothing, whatever the trigger, and the round under way ends with the
newest lists the server had when it asked. So every round finishes, and
browsing while a changed list compiles can't keep its set from going in.
What that gives up: a compile that hangs (never seen; a WebKit fault)
keeps the last good set in force until the browser quits, which ends the
helper.

Downloading holds each list's answer as it comes (`Answer`); compiling and
loading hold, for each list, its new check if the round changed it, or
nothing if the set keeps the text in force. Loading also holds the slots
WebKit's answers wait in (`Loads`), one for each rule list of the set,
until the event loop takes them all (`ListsEvent::Loaded`).

```rust
enum Stage {
    Idle,
    Downloading(Vec<Answer>),
    Compiling(Helper, Vec<Option<ListCheck>>),
    Loading(Kept, Vec<Option<ListCheck>>, Loads),
}
```

```rust
type Loads = Rc<RefCell<Vec<Option<Result<wrapper::ContentRules, String>>>>>;
```

A list's answer in a round: asked and not answered yet; not asked (its
expiry hadn't passed); the server's 304; a changed list, its text and its
new check; or a failure.

```rust
enum Answer {
    Asked,
    NotAsked,
    Unchanged,
    Changed(Vec<u8>, ListCheck),
    Failed(String),
}
```

A running helper: its process id, and whether it has been reaped yet.
The flag is shared with the thread that reaps it, and whoever holds its
lock while it is false knows the process hasn't been reaped, so its id
can't have been given to another process: only then is it signalled
(`Helper::end`).

```rust
struct Helper {
    pid: u32,
    reaped: std::sync::Arc<std::sync::Mutex<bool>>,
}
```

`installed.toml` holds a set's number and, for each of its rule lists,
`blocking` and `hiding`, its rule count; a list the set hasn't got (one
with no rules) is left out. Each compiled list has its own identifier in
the store (`list_id`: the set's, `set_id`, and its kind), and a new set
takes the next number, so a helper that crashes while writing can't
damage the set in force. A record written before the split (`rules = N`)
names no list, and is a set that can't be loaded (below).

```rust
#[derive(Clone, Copy, serde::Serialize, serde::Deserialize)]
struct Kept {
    set: u64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    blocking: Option<usize>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    hiding: Option<usize>,
}
```

`lists` gives a set's lists, by kind, with their rule counts; `rules`
their sum, for the log.

```rust
impl Kept {
    fn lists(&self) -> Vec<(&'static str, usize)> {
        [("blocking", self.blocking), ("hiding", self.hiding)]
            .into_iter()
            .filter_map(|(kind, rules)| Some((kind, rules?)))
            .collect()
    }

    fn rules(&self) -> usize {
        self.lists().iter().map(|(_, rules)| rules).sum()
    }
}
```

```rust
const KEPT_FILE: &str = "installed.toml";

const SET_PREFIX: &str = "block-lists-";

fn set_id(set: u64) -> String {
    format!("{SET_PREFIX}{set}")
}

fn list_id(set_id: &str, kind: &str) -> String {
    format!("{set_id}-{kind}")
}
```

A set of lists in force, compiled, in `Kept::lists`' order. It is added
to a rule store and taken off as one: `add_to` adds each of its lists,
`remove_from` takes each off.

```rust
struct RuleSet(Vec<wrapper::ContentRules>);

impl RuleSet {
    fn add_to(&self, store: &wrapper::RuleStore) {
        for list in &self.0 {
            list.add_to(store);
        }
    }

    fn remove_from(&self, store: &wrapper::RuleStore) {
        for list in &self.0 {
            list.remove_from(store);
        }
    }
}
```

What a list's last good check left, kept with the texts in force
(`checks.toml`) so that it outlives a relaunch: the validators the server
gave with the text in force (`etag`, `last_modified`), when the list was
last checked successfully (`checked`, seconds since the Unix epoch on the
lists' clock: the text's download, or the server's latest 304), and the
expiry its header states (`expires`, in seconds), if it states one that
can be read.

```rust
#[derive(Clone, Debug, Default, PartialEq, serde::Serialize, serde::Deserialize)]
struct ListCheck {
    etag: Option<String>,
    last_modified: Option<String>,
    checked: Option<f64>,
    expires: Option<u64>,
}
```

A check sends back the validators of the text in force.

```rust
impl ListCheck {
    fn validators(&self) -> wrapper::Validators {
        wrapper::Validators { etag: self.etag.clone(), last_modified: self.last_modified.clone() }
    }
}
```

The texts in force are kept in a folder of their own beside the set they
built, `lists-<set>`, with their checks in `checks.toml` there, one table
per list, by its file's name. A new set's texts go into its own folder
before `installed.toml` names it, and the old folder goes only once it
does, so whatever a crash leaves, the set `installed.toml` names has the
texts it was built from, or none.

```rust
const CHECKS_FILE: &str = "checks.toml";

fn lists_dir(dir: &Path, set: u64) -> PathBuf {
    dir.join(format!("lists-{set}"))
}
```

```rust
#[derive(Default, serde::Serialize, serde::Deserialize)]
struct ChecksFile {
    #[serde(default)]
    lists: std::collections::BTreeMap<String, ListCheck>,
}
```

`read_checks` reads a set's folder: a list has a check if `checks.toml`
holds one for it and its text is there. Anything missing or unreadable is
no check, so that list is downloaded afresh, unconditionally, at the next
trigger.

```rust
fn read_checks(folder: &Path) -> Vec<Option<ListCheck>> {
    let file = std::fs::read_to_string(folder.join(CHECKS_FILE))
        .ok()
        .and_then(|t| toml::from_str::<ChecksFile>(&t).ok())
        .unwrap_or_default();
    LIST_NAMES.iter().map(|name| file.lists.get(*name).cloned().filter(|_| folder.join(name).is_file())).collect()
}
```

`write_checks` writes them through a new file renamed over the old, as
`installed.toml` is.

```rust
fn write_checks(folder: &Path, checks: &[Option<ListCheck>]) -> std::io::Result<()> {
    let lists = LIST_NAMES
        .iter()
        .zip(checks)
        .filter_map(|(name, check)| Some((name.to_string(), check.clone()?)))
        .collect();
    let text = toml::to_string(&ChecksFile { lists }).map_err(std::io::Error::other)?;
    let new = folder.join(format!("{CHECKS_FILE}.new"));
    std::fs::write(&new, text)?;
    std::fs::rename(&new, folder.join(CHECKS_FILE))
}
```

The lists are fetched from EasyList's own site. In a test-hooks build,
`MAKO_TEST_LIST_BASE` names another base, the test server standing in for
it; a plain build always fetches from easylist.to.

```rust
const LIST_BASE: &str = "https://easylist.to/easylist/";
const LIST_NAMES: [&str; 2] = ["easylist.txt", "easyprivacy.txt"];
```

```rust
fn list_base() -> String {
    #[cfg(feature = "test-hooks")]
    if let Ok(base) = std::env::var("MAKO_TEST_LIST_BASE") {
        return base;
    }
    LIST_BASE.to_string()
}
```

### At launch

`Lists::open` reads `installed.toml` and loads the set it names from the
store, each of its lists, waiting for WebKit's answer to each
(`load_kept`, `wrapper::load_content_rules`): no content view exists yet,
and the first page must find the rules in force. A file that can't be read
names nothing. Which lists the set has is the record's; each is loaded
whatever its record says of its rule count: that number is ours, for the log, and
the set was compiled by WebKit, which takes no more than its limit, so
whether it loads is WebKit's answer: the browser follows it. A set
of which the store can't load every list is reported on standard error and not used, and the
lists are downloaded again as at a first launch; its number is still
kept, so the next set doesn't reuse it.

The checks are read from the folder of the set put in force; with no set
in force there are none, so the launch's check downloads both lists
afresh. Any other set's folder of texts, which only a crash leaves, is
deleted.

```rust
impl Lists {
    fn open(data: &Path) -> Lists {
        let dir = data.join("block-lists");
        let kept = std::fs::read_to_string(dir.join(KEPT_FILE)).ok().and_then(|t| toml::from_str::<Kept>(&t).ok());
        let rules = kept.and_then(|k| match load_kept(&dir, k) {
            Ok(rules) => {
                testlog::event!("blocklist-installed", { "rules": k.rules(), "lists": k.lists() });
                Some(Rc::new(rules))
            }
            Err(e) => {
                eprintln!("the kept block lists couldn't be loaded: {e}");
                None
            }
        });
        let checks = match (&rules, kept) {
            (Some(_), Some(k)) => read_checks(&lists_dir(&dir, k.set)),
            _ => vec![None; LIST_NAMES.len()],
        };
        delete_other_texts(&dir, kept.map(|k| k.set));
        Lists {
            dir,
            installed: Rc::new(RefCell::new(rules)),
            kept,
            stage: Stage::Idle,
            checks,
            offset: lists_clock_start(),
        }
    }
}
```

`load_kept` loads each list of a kept set, waiting for WebKit's answer to
each; one that doesn't load fails the whole set, and so does a record
that names no list (one written before the lists were split names none).

```rust
fn load_kept(dir: &Path, kept: Kept) -> Result<RuleSet, String> {
    let lists = kept.lists();
    if lists.is_empty() {
        return Err("the record names no rule list".into());
    }
    let id = set_id(kept.set);
    lists.iter().map(|(kind, _)| wrapper::load_content_rules(dir, &list_id(&id, kind))).collect::<Result<_, _>>().map(RuleSet)
}
```

```rust
fn delete_other_texts(dir: &Path, keep: Option<u64>) {
    let keep = keep.map(|set| format!("lists-{set}"));
    let Ok(entries) = std::fs::read_dir(dir) else { return };
    for entry in entries.flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        if name.starts_with("lists-") && Some(&name) != keep.as_ref() {
            let _ = std::fs::remove_dir_all(entry.path());
        }
    }
}
```

### Each page's view

`blocking` is the block lists' rules a content view made now takes
(`content_view`): none while blocking takes its looser form (by
default, trusted; D154) or before any lists are ready, and the rules in
force otherwise.

```rust
impl Maker {
    fn blocking(&self) -> Option<Rc<RuleSet>> {
        if self.looser(ui::Member::Blocking) { None } else { self.lists.borrow().clone() }
    }
}
```

A rule store is what governs a web view's content rules: the store holds
the lists' rules it was given (`lists`), none while the browser is
trusted or before any lists are ready. A page opened from another page
is governed by its root opener's store, on both systems (WR-P2, as
ruled; `wrapper/linux.md`, `wrapper/macos.md`), so it is given
its opener's, and keeps hold of it for as long as it lives, after its
opener has closed too; a page opened from that page gets the same. A
store is freed once no living view holds it: every page holds its own
(`PageView::_store`, `Born::store`), and the browser holds the stores only
weakly.

```rust
struct Store {
    rules: wrapper::RuleStore,
    lists: RefCell<Option<Rc<RuleSet>>>,
}
```

`store_for` is the store that governs a view just made, given the view's
own rule store, `own`: its opener's, by the opener's page id, while the
opener's store lives; otherwise a new one, the view's own, given the lists'
rules a view made now takes (`blocking`), and kept, weakly, in `stores`.

```rust
impl Maker {
    fn store_for(&self, own: wrapper::RuleStore, opener: Option<&str>) -> Rc<Store> {
        let governed = opener.and_then(|o| self.governing.borrow().get(o).and_then(std::rc::Weak::upgrade));
        if let Some(store) = governed {
            return store;
        }
        let lists = self.blocking();
        if let Some(lists) = &lists {
            lists.add_to(&own);
        }
        let store = Rc::new(Store { rules: own, lists: RefCell::new(lists) });
        self.stores.borrow_mut().push(Rc::downgrade(&store));
        store
    }
}
```

`refresh_blocking` swaps the set in force into every store that governs a
living web view, a closed opener's that still governs a page it opened
included, when a newer set comes into force (D154's one change inside a
living view). It does nothing while blocking takes its looser form: every
living web view was then made without the lists (a flip, and a change of
the blocking setting that changes its form, ends every web page), and is
left alone, as our own views always are. A view made before the first set had
none, and is blocked from its next request. In each store the new set is
added before the old is taken off, so blocking never lifts: every list of
the new set is added (`RuleSet::add_to`), then every list of the old is
taken off. So for the moment of the swap a view holds both sets, each whole
or arriving list by list after the other, never one list of the new set
in place of the old set's: WebKit applies each list on its own, and a load
is blocked or an element hidden if any list says so, so the moment holds at
least what either set holds. No store
already holds the new set: it has just come into force (`lists_loaded`,
the one caller), and no store has been made since. Stores no longer held
by any view are dropped from the list as it goes.

```rust
impl Browser {
    fn refresh_blocking(&mut self) {
        let Some(new) = self.maker.blocking() else { return };
        self.maker.stores.borrow_mut().retain(|weak| {
            let Some(store) = weak.upgrade() else { return false };
            let mut on = store.lists.borrow_mut();
            new.add_to(&store.rules);
            if let Some(old) = on.take() {
                old.remove_from(&store.rules);
            }
            *on = Some(new.clone());
            true
        });
    }
}
```

### When the lists are checked

The lists' check runs at three triggers: launch and every wake, for which
it is registered with the lifecycle triggers (D108, `start_lifecycle`),
and every page load (D150, `page_load`). Every trigger runs the same
check. Each list is judged by its own check (`list_due`):

- A list whose header states an expiry ("! Expires: 4 days (update
  frequency)" in EasyList today) is due once that much time has passed
  since its last good check, the stated value taken as it is. A failed
  check doesn't restart it, so the list stays due, and the next trigger
  asks again.
- A list with no readable expiry, or with no text in force (never
  downloaded, or its folder lost), is due at every trigger.

The lists that are due are asked about in one round (`fetch_lists`),
unless a round is under way (above). The check logs the trigger, the
lists that were due, and those it asked about (`blocklist-update`):
`asked` is empty when nothing was due, or when a round under way meant
nothing was asked. Time passing is not a trigger (D57): a list that
expires while the browser is idle is asked about at the next page load,
wake or launch.

```rust
impl Browser {
    fn check_lists(&mut self, trigger: &'static str) {
        let now = self.lists.lists_now();
        let due: Vec<usize> =
            (0..LIST_NAMES.len()).filter(|&list| list_due(self.lists.checks[list].as_ref(), now)).collect();
        let asked = self.fetch_lists(&due);
        let names = |lists: &[usize]| lists.iter().map(|&list| LIST_NAMES[list]).collect::<Vec<&str>>();
        let asked = if asked { names(&due) } else { Vec::new() };
        testlog::event!("blocklist-update", { "trigger": trigger, "due": names(&due), "asked": asked });
    }
}
```

`list_due` is the rule above, for one list's check at time `now` (seconds
on the lists' clock).

```rust
fn list_due(check: Option<&ListCheck>, now: f64) -> bool {
    match check.and_then(|c| c.checked.zip(c.expires)) {
        Some((checked, expires)) => now >= checked + expires as f64,
        None => true,
    }
}
```

`list_expiry` reads the expiry a list's header states, in seconds: a
comment line `! Expires: N days` (or `day`, `hour`, `hours`), whatever
follows, among the lines before its first filter. Anything else, or none,
is no readable expiry.

```rust
fn list_expiry(text: &[u8]) -> Option<u64> {
    text.split(|&b| b == b'\n')
        .map(|line| String::from_utf8_lossy(line).trim().to_string())
        .take_while(|line| line.is_empty() || line.starts_with('!') || line.starts_with('['))
        .find_map(|line| {
            let (key, value) = line.strip_prefix('!')?.split_once(':')?;
            if !key.trim().eq_ignore_ascii_case("expires") {
                return None;
            }
            let mut words = value.split_whitespace();
            let n: u64 = words.next()?.parse().ok()?;
            match words.next()?.to_ascii_lowercase().as_str() {
                "day" | "days" => n.checked_mul(86_400),
                "hour" | "hours" => n.checked_mul(3_600),
                _ => None,
            }
        })
}
```

### The lists' clock

The lists' expiry is judged by the wall clock, since it must span a
relaunch, read through the browser's one clock (`ui::Clock`, D138);
`lists_now` is the time on it, in seconds since the Unix epoch, the same
clock for recording a check and for judging an expiry. In a test-hooks
build it is moved on by `offset`: `MAKO_TEST_LISTS_CLOCK` seconds from
launch (`lists_clock_start`), and the `lists-clock` step's from then on,
so a test can stand for days passing, or a relaunch days later. A plain
build reads no hook, and `offset` stays 0.

```rust
impl Lists {
    fn lists_now(&self) -> f64 {
        ui::Clock::unix_secs() + self.offset
    }
}
```

```rust
fn lists_clock_start() -> f64 {
    #[cfg(feature = "test-hooks")]
    if let Some(offset) = std::env::var("MAKO_TEST_LISTS_CLOCK").ok().and_then(|s| s.parse::<f64>().ok()) {
        return offset;
    }
    0.0
}
```

### Downloading

`fetch_lists` starts a round that asks about the lists in `due`, each at
once, with the validators of its text in force, if any, so a list
already downloaded is asked about with a conditional request, and a list
never downloaded is simply downloaded. Each answer is sent to the event
loop. It returns whether it asked: not with nothing due, nor while a
round is under way (D153).

```rust
impl Browser {
    fn fetch_lists(&mut self, due: &[usize]) -> bool {
        if due.is_empty() || !matches!(self.lists.stage, Stage::Idle) {
            return false;
        }
        let answers =
            (0..LIST_NAMES.len()).map(|list| if due.contains(&list) { Answer::Asked } else { Answer::NotAsked }).collect();
        self.lists.stage = Stage::Downloading(answers);
        let base = list_base();
        for &list in due {
            let validators = self.lists.checks[list].as_ref().map(ListCheck::validators).unwrap_or_default();
            let proxy = self.proxy.clone();
            wrapper::fetch(&format!("{base}{}", LIST_NAMES[list]), &validators, move |result| {
                let _ = proxy.send_event(AppEvent::Lists(ListsEvent::Fetched { list, result }));
            });
        }
        true
    }
}
```

`handle_lists` passes each step of a round to its handler, and then the
Settings window is sent its state, which shows whether a round is
under way and when the lists last updated (D180, "The settings"): so it
follows each answer as it comes, with no timer.

```rust
impl Browser {
    fn handle_lists(&mut self, event: ListsEvent) {
        match event {
            ListsEvent::Fetched { list, result } => self.list_fetched(list, result),
            ListsEvent::HelperEnded { pid, set, status, output } => self.helper_ended(pid, set, status, &output),
            ListsEvent::Loaded => self.lists_loaded(),
            ListsEvent::StoreListed(identifiers) => self.store_listed(identifiers),
        }
        self.push_settings();
    }
}
```

`list_fetched` takes one list's answer. Answers come only while their
round is downloading: a round starts only when none is under way (D153),
it stops downloading only once every list it asked about has answered,
and each download answers once (`wrapper::fetch`). So the stage is the
only check, and it is there to reach the round's answers. A 304 restarts that list's expiry
at once, and is kept (`save_checks`) and logged (`blocklist-unchanged`):
its text in force stays, and nothing is downloaded or compiled for it. A
304 for a list with no text in force can't be used, and counts as a
failure. A changed list is held with its new check (its validators, the
time, and the expiry its new header states) until its set is in force;
only then is the check kept, so a set that never goes in force leaves the
list due, and asked about again at the next trigger. A failure leaves the
list's check as it was, so its expiry isn't restarted, and the next
trigger asks again. Once every list
asked about has answered, the round goes on (`round_answered`).

```rust
impl Browser {
    fn list_fetched(&mut self, list: usize, result: Result<wrapper::Fetched, String>) {
        let now = self.lists.lists_now();
        let Stage::Downloading(answers) = &mut self.lists.stage else { return };
        answers[list] = match result {
            Err(error) => Answer::Failed(error),
            Ok(wrapper::Fetched::Unchanged) => match self.lists.checks[list].as_mut() {
                Some(check) => {
                    check.checked = Some(now);
                    Answer::Unchanged
                }
                None => Answer::Failed("the server answered 304 for a list with no text in force".into()),
            },
            Ok(wrapper::Fetched::Changed { body, validators }) => {
                let expires = list_expiry(&body);
                let check = ListCheck {
                    etag: validators.etag,
                    last_modified: validators.last_modified,
                    checked: Some(now),
                    expires,
                };
                Answer::Changed(body, check)
            }
        };
        let unchanged = matches!(answers[list], Answer::Unchanged);
        let answered = (!answers.iter().any(|a| matches!(a, Answer::Asked))).then(|| std::mem::take(answers));
        if unchanged {
            self.lists.save_checks();
            testlog::event!("blocklist-unchanged", { "list": LIST_NAMES[list] });
        }
        if let Some(answers) = answered {
            self.round_answered(answers);
        }
    }
}
```

`save_checks` keeps the checks of the texts in force, in the folder of the
set in force; one that can't be written is reported, and the checks still
hold for this run.

```rust
impl Lists {
    fn save_checks(&self) {
        let Some(kept) = self.kept else { return };
        if let Err(e) = write_checks(&lists_dir(&self.dir, kept.set), &self.checks) {
            eprintln!("the block lists' checks couldn't be recorded: {e}");
        }
    }
}
```

`round_answered` decides what the answers come to. With no list changed,
the round ends: nothing is compiled, and a failure is logged as kept
(`download-failed`). With a list changed, a new set is compiled from the
changed lists' new texts and the others' texts in force, even if another
list's check failed: the change goes in, and the failed list keeps its
text, and so its rules, and is asked about again at the next trigger,
since its expiry wasn't restarted. The failure is reported on standard
error. A list with no text in force that wasn't downloaded (at a first
launch, one list failing) leaves nothing to compile the set with, and the
round ends as kept (`download-failed`). The new texts are written to the
`block-lists` folder for the helper; the texts in force are given to it
from their own folder, where they stay.

```rust
impl Browser {
    fn round_answered(&mut self, answers: Vec<Answer>) {
        let failed: Vec<String> = LIST_NAMES
            .iter()
            .zip(&answers)
            .filter_map(|(name, answer)| match answer {
                Answer::Failed(error) => Some(format!("{name}: {error}")),
                _ => None,
            })
            .collect();
        if !answers.iter().any(|a| matches!(a, Answer::Changed(..))) {
            if failed.is_empty() {
                self.lists.stage = Stage::Idle;
            } else {
                self.lists_kept("download-failed", failed.join("; "));
            }
            return;
        }
        if !failed.is_empty() {
            eprintln!("the block lists' changes go in without these checks: {}", failed.join("; "));
        }
        let in_force = self.lists.kept.map(|k| lists_dir(&self.lists.dir, k.set));
        let mut files = Vec::new();
        let mut new = Vec::new();
        let not_written = |e: std::io::Error| ("helper-not-started", e.to_string());
        let mut written = std::fs::create_dir_all(&self.lists.dir).map_err(not_written);
        for ((name, answer), check) in LIST_NAMES.iter().zip(answers).zip(&self.lists.checks) {
            match (answer, &in_force, check) {
                (Answer::Changed(text, check), _, _) => {
                    let file = self.lists.dir.join(name);
                    written = written.and_then(|()| std::fs::write(&file, text).map_err(not_written));
                    files.push(file);
                    new.push(Some(check));
                }
                (_, Some(folder), Some(_)) => {
                    files.push(folder.join(name));
                    new.push(None);
                }
                _ => written = written.and(Err(("download-failed", format!("{name} has no text to compile with")))),
            }
        }
        match written {
            Ok(()) => self.start_helper(files, new),
            Err((reason, error)) => self.lists_kept(reason, error),
        }
    }
}
```

### Compiling

`start_helper` starts the helper with the lists' files (`round_answered`
has written the new ones): the browser's own program, run again with the
helper's argument, the folder, the new set's identifier, and the files
("The compile helper"). The round's new checks wait with it. The helper inherits the browser's environment, and so, in a
test-hooks build, the hooks it reads. Its process id is logged. A thread
(`reap`) reads what it writes and waits for it to end, then reaps it and
sends its exit status and its output to the event loop. A wait that fails
sends no status, and counts as a crash. A helper still running when the
browser quits is ended with it (`Helper::end`, D153), and the next
launch, finding nothing new in `installed.toml`, uses what that names.

```rust
impl Browser {
    fn start_helper(&mut self, files: Vec<PathBuf>, new: Vec<Option<ListCheck>>) {
        let set = self.lists.kept.map_or(1, |k| k.set + 1);
        let dir = self.lists.dir.clone();
        let spawned = std::env::current_exe().and_then(|exe| {
            std::process::Command::new(exe)
                .arg(HELPER_ARG)
                .arg(&dir)
                .arg(set_id(set))
                .args(&files)
                .stdin(std::process::Stdio::null())
                .stdout(std::process::Stdio::piped())
                .spawn()
        });
        let child = match spawned {
            Ok(child) => child,
            Err(e) => return self.lists_kept("helper-not-started", e.to_string()),
        };
        let pid = child.id();
        testlog::event!("blocklist-helper", { "pid": pid });
        let reaped = std::sync::Arc::new(std::sync::Mutex::new(false));
        self.lists.stage = Stage::Compiling(Helper { pid, reaped: reaped.clone() }, new);
        let proxy = self.proxy.clone();
        std::thread::spawn(move || {
            let (status, output) = reap(child, &reaped);
            let _ = proxy.send_event(AppEvent::Lists(ListsEvent::HelperEnded { pid, set, status, output }));
        });
    }
}
```

The helper's answer is one short line, so what it writes is capped
(`HELPER_OUTPUT_MAX`): past that it is read and thrown away, so the helper
never blocks on a full pipe, and the answer counts as unreadable.

```rust
const HELPER_OUTPUT_MAX: usize = 64 * 1024;
```

`reap` reads the helper's output to its end (`start_helper` piped it, so
it is there), then waits for the helper to
end without reaping it (`waitid` with `WNOWAIT`), and only then, holding
the flag's lock, reaps it and marks it reaped: so while the flag is false
under the lock, the process id is still the helper's. If the browser has
already reaped it (`Helper::end`, at quit), there is nothing to reap and
no status.

```rust
fn reap(mut child: std::process::Child, reaped: &std::sync::Mutex<bool>) -> (Option<std::process::ExitStatus>, Vec<u8>) {
    use std::io::Read;
    let mut output = Vec::new();
    let mut out = child.stdout.take().expect("the helper's output is piped");
    let read = (&mut out).take(HELPER_OUTPUT_MAX as u64 + 1).read_to_end(&mut output);
    if read.is_err() || output.len() > HELPER_OUTPUT_MAX {
        output.clear();
    }
    let _ = std::io::copy(&mut out, &mut std::io::sink());
    let mut info: libc::siginfo_t = unsafe { std::mem::zeroed() };
    while unsafe { libc::waitid(libc::P_PID, child.id() as libc::id_t, &mut info, libc::WEXITED | libc::WNOWAIT) } != 0
        && std::io::Error::last_os_error().kind() == std::io::ErrorKind::Interrupted
    {}
    let mut done = reaped.lock().unwrap_or_else(|e| e.into_inner());
    if *done {
        return (None, output);
    }
    *done = true;
    (child.wait().ok(), output)
}
```

`end`, at quit, kills a helper that hasn't been reaped (SIGKILL) and
reaps it at once, waiting
for the process (which SIGKILL has ended) rather than for the thread, so
the browser leaves no helper behind.

```rust
impl Helper {
    fn end(&self) {
        let mut reaped = self.reaped.lock().unwrap_or_else(|e| e.into_inner());
        if !*reaped {
            unsafe {
                libc::kill(self.pid as libc::pid_t, libc::SIGKILL);
                libc::waitpid(self.pid as libc::pid_t, std::ptr::null_mut(), 0);
            }
            *reaped = true;
        }
    }
}
```

When the browser ends, its `Lists` are dropped with it (see "The
program"), and a helper still compiling is ended. The downloaded lists
are deleted with it, and so are those of a set still loading.

```rust
impl Drop for Lists {
    fn drop(&mut self) {
        match &self.stage {
            Stage::Compiling(helper, _) => {
                helper.end();
                self.drop_list_files();
            }
            Stage::Loading(..) => self.drop_list_files(),
            Stage::Idle | Stage::Downloading(_) => {}
        }
    }
}
```

The downloaded lists are deleted from the `block-lists` folder once their
round is over, however it ended: those of a set put in force are moved to
its folder of texts first (`keep_texts`), and those of a failed set
mustn't be read by mistake later. The texts in force, in their own folder,
are never touched here.

```rust
impl Lists {
    fn drop_list_files(&self) {
        for name in LIST_NAMES {
            let _ = std::fs::remove_file(self.dir.join(name));
        }
    }
}
```

`helper_ended` logs the helper's end, with its process id. A helper ends
only while its round is compiling: one is started only as a round starts
compiling (`start_helper`), and nothing but the helper's end leaves that
stage, except the quit, which ends the helper itself (`Helper::end`). So
the stage is the only check, and it is there to reach the round's new
checks. The helper's answer is read, written only by a helper that exits with status 0
("The compile helper"). Anything else (a signal, a non-zero exit, an
answer it can't read) is a crash. Rules WebKit accepted are loaded from
the store, and the downloaded lists wait for them to be in force; every
other answer keeps what is in force, and the downloaded lists are deleted.

```rust
impl Browser {
    fn helper_ended(&mut self, pid: u32, set: u64, status: Option<std::process::ExitStatus>, output: &[u8]) {
        use std::os::unix::process::ExitStatusExt;
        let (code, signal) = (status.and_then(|s| s.code()), status.and_then(|s| s.signal()));
        testlog::event!("blocklist-helper-ended", { "pid": pid, "code": code, "signal": signal });
        let Stage::Compiling(_, new) = &mut self.lists.stage else { return };
        let new = std::mem::take(new);
        self.lists.stage = Stage::Idle;
        let answer = status
            .filter(|s| s.success())
            .and_then(|_| serde_json::from_slice::<Outcome>(output.trim_ascii()).ok());
        match answer {
            None => self.lists_kept("helper-crashed", format!("exit status {code:?}, signal {signal:?}")),
            Some(Outcome::Empty) => self.lists_kept("empty", "the lists gave no rules".into()),
            Some(Outcome::TooMany { list, rules }) => {
                self.lists_kept("too-many", format!("{rules} {list} rules, over WebKit's {MAX_RULES} in a list"))
            }
            Some(Outcome::Refused(error)) => self.lists_kept("refused", error),
            Some(Outcome::Compiled { blocking, hiding }) => self.load_set(Kept { set, blocking, hiding }, new),
        }
    }
}
```

`lists_kept` ends a round that changes nothing: the rules in force stay,
and the round's downloaded lists, if it wrote any, are deleted
(`drop_list_files`). It is reported on standard error and logged with its
reason.

```rust
impl Browser {
    fn lists_kept(&mut self, reason: &str, error: String) {
        self.lists.stage = Stage::Idle;
        self.lists.drop_list_files();
        eprintln!("the block lists weren't updated ({reason}): {error}");
        testlog::event!("blocklist-kept", { "reason": reason, "error": error });
    }
}
```

### Putting a set in force

`load_set` asks WebKit to load each list of the set the helper compiled.
The browser doesn't wait: each of WebKit's answers is left in its slot
(`Loads`), and once every slot holds one, `ListsEvent::Loaded` tells the
event loop they are there. A load that can't be started ends the round as
kept; an answer to a list it had already started then comes to a round no
longer loading, and is dropped with its slots. In a test-hooks build,
`load_fail_hook` can answer the second list's load itself, as a failure.

```rust
impl Browser {
    fn load_set(&mut self, new: Kept, checks: Vec<Option<ListCheck>>) {
        let lists = new.lists();
        let slot: Loads = Rc::new(RefCell::new(lists.iter().map(|_| None).collect()));
        let id = set_id(new.set);
        for (i, (kind, _)) in lists.iter().enumerate() {
            let (answers, proxy) = (slot.clone(), self.proxy.clone());
            let answer = move |outcome| {
                let mut answers = answers.borrow_mut();
                answers[i] = Some(outcome);
                if answers.iter().all(Option::is_some) {
                    let _ = proxy.send_event(AppEvent::Lists(ListsEvent::Loaded));
                }
            };
            if i == 1 && load_fail_hook(&self.lists.dir) {
                answer(Err("the test hook failed this list's load".into()));
                continue;
            }
            let started = wrapper::load_content_rules_later(&self.lists.dir, &list_id(&id, kind), answer);
            if let Err(e) = started {
                return self.lists_kept("not-loaded", e);
            }
        }
        self.lists.stage = Stage::Loading(new, checks, slot);
    }
}
```

`lists_loaded` puts the loaded set in force, once every list of it has an
answer, and only if every answer is a list: one WebKit couldn't load ends
the round as kept, the whole set with it, so blocking from one set never
goes with hiding from another. First its texts are kept in
its own folder, with their checks (`keep_texts`). Then it is written to
`installed.toml` (through a new file renamed over the old, so a crash
leaves one or the other), and becomes the rules every content view made
from then on takes while blocking takes its safer form (by default,
untrusted; `Maker::blocking`), and is swapped into every living view that
blocks (`refresh_blocking`, D154).
Then every other compiled list is removed from the store (`sweep_store`),
the set it replaced and anything else, and the old set's texts, and the
new set is logged, with each list's rule count. If `installed.toml`
couldn't be written, the new set is still in force for this run, and the
store and the old set's texts are left as they are for the next launch,
which the file still names.

```rust
impl Browser {
    fn lists_loaded(&mut self) {
        let Stage::Loading(_, _, slot) = &self.lists.stage else { return };
        if !slot.borrow().iter().all(Option::is_some) {
            return;
        }
        let Stage::Loading(new, checks, slot) = std::mem::replace(&mut self.lists.stage, Stage::Idle) else { return };
        let outcomes: Vec<_> = slot.borrow_mut().drain(..).flatten().collect();
        let rules = match outcomes.into_iter().collect::<Result<Vec<_>, _>>() {
            Ok(lists) => RuleSet(lists),
            Err(e) => return self.lists_kept("not-loaded", e),
        };
        let checks = self.lists.keep_texts(new.set, checks);
        let saved = save_kept(&self.lists.dir, new);
        if let Err(e) = &saved {
            eprintln!("the block lists in force couldn't be recorded: {e}");
        }
        *self.lists.installed.borrow_mut() = Some(Rc::new(rules));
        let old = self.lists.kept.replace(new);
        self.lists.checks = checks;
        self.refresh_blocking();
        if saved.is_ok() {
            self.sweep_store();
            if let Some(old) = old {
                let _ = std::fs::remove_dir_all(lists_dir(&self.lists.dir, old.set));
            }
        }
        testlog::event!("blocklist-installed", { "rules": new.rules(), "lists": new.lists() });
    }
}
```

`sweep_store` is the store's half of a set going in force: the store is
made to hold only the set in force, whatever the set before it was or
what its record said. It isn't the old set's lists that are removed, but
every compiled list of the block lists' that isn't the set in force's: so
a record from before the split (`rules = N`, which names no list: its
compiled list is `block-lists-N`, some 52 MB with today's lists), a list a
refused compile left (the helper's `Refused`, below), or one a crash left
between a compile and its record, is removed at the first set in force
after it. The store is asked which lists it holds
(`wrapper::content_rule_identifiers`), and its answer comes as
`ListsEvent::StoreListed`.

```rust
impl Browser {
    fn sweep_store(&self) {
        let proxy = self.proxy.clone();
        wrapper::content_rule_identifiers(&self.lists.dir, move |identifiers| {
            let _ = proxy.send_event(AppEvent::Lists(ListsEvent::StoreListed(identifiers)));
        });
    }
}
```

`store_listed` removes each list the store holds, by its identifier,
that is a block list's (`SET_PREFIX`, `set_id`'s: on macOS the store is shared
with the local-network guard's rules, which are never touched) and isn't
part of the set in force (`unused_lists`, below). The set in force is read when the answer comes,
not when it was asked for. If a round has started since, compiling or
loading, the set it is making (the next number) is kept too, since the
helper may be writing it; a round only downloading has no helper yet, and
nothing it makes is in the store, so it is judged as idle (the removal is
WebKit's, done before a download, a conversion and a compile could finish;
were it not, the round's load would fail and the set in force stay).

```rust
impl Browser {
    fn store_listed(&mut self, identifiers: Vec<String>) {
        let Some(kept) = self.lists.kept else { return };
        let ids = |set: u64, kinds: &[&str]| kinds.iter().map(|kind| list_id(&set_id(set), kind)).collect::<Vec<_>>();
        let in_force: Vec<&str> = kept.lists().iter().map(|(kind, _)| *kind).collect();
        let mut keep = ids(kept.set, &in_force);
        if matches!(self.lists.stage, Stage::Compiling(..) | Stage::Loading(..)) {
            keep.extend(ids(kept.set + 1, &["blocking", "hiding"]));
        }
        for id in unused_lists(&identifiers, &keep) {
            wrapper::forget_content_rules(&self.lists.dir, id);
        }
    }
}
```

`unused_lists` is that decision alone: of the identifiers a store holds,
the block lists' that aren't in `keep`. It is the tests' (`main.tests.md`)
as well as the sweep's. The sweep is the same on both systems: the block
lists' store is the data folder's own on macOS too (`storeWithURL:` at
the folder, `wrapper/macos.md`, "The store"), as on Linux, so the lists
an old set left are removed there by this path. The browser keeps nothing
in WebKit's default store on macOS (D175: builds before M5 T21's review
did, and what they left there is removed by hand, once).

```rust
fn unused_lists<'a>(identifiers: &'a [String], keep: &[String]) -> Vec<&'a str> {
    identifiers.iter().filter(|id| id.starts_with(SET_PREFIX) && !keep.contains(id)).map(String::as_str).collect()
}
```

`keep_texts` makes the new set's folder of texts: each changed list's
download is moved there, and each other list's text in force is copied
from the old set's folder, and their checks are written beside them (the
new checks of the changed lists, and the others' as they are). It returns
the checks now in force. If the folder can't be made whole, it is
removed and reported, and no list has a check: the set is still in force
for this run, and the next trigger downloads both lists afresh, since no
text of theirs is kept to compile a later change with.

```rust
impl Lists {
    fn keep_texts(&self, set: u64, new: Vec<Option<ListCheck>>) -> Vec<Option<ListCheck>> {
        let to = lists_dir(&self.dir, set);
        let from = self.kept.map(|k| lists_dir(&self.dir, k.set));
        let checks: Vec<Option<ListCheck>> =
            new.iter().zip(&self.checks).map(|(new, old)| new.clone().or_else(|| old.clone())).collect();
        let kept = std::fs::create_dir_all(&to)
            .and_then(|()| {
                LIST_NAMES.iter().zip(&new).try_for_each(|(name, new)| match (new, &from) {
                    (Some(_), _) => std::fs::rename(self.dir.join(name), to.join(name)),
                    (None, Some(from)) => std::fs::copy(from.join(name), to.join(name)).map(drop),
                    (None, None) => Err(std::io::Error::other(format!("no text of {name} in force"))),
                })
            })
            .and_then(|()| write_checks(&to, &checks));
        match kept {
            Ok(()) => checks,
            Err(e) => {
                eprintln!("the block lists' texts couldn't be kept: {e}");
                self.drop_list_files();
                let _ = std::fs::remove_dir_all(&to);
                vec![None; LIST_NAMES.len()]
            }
        }
    }
}
```

```rust
fn save_kept(dir: &Path, kept: Kept) -> std::io::Result<()> {
    let text = toml::to_string(&kept).map_err(std::io::Error::other)?;
    let new = dir.join(format!("{KEPT_FILE}.new"));
    std::fs::write(&new, text)?;
    std::fs::rename(&new, dir.join(KEPT_FILE))
}
```

## The compile helper

The block lists' rules are compiled in a short-lived process of the
browser's own program (D137): `main` hands over to `compile_helper` before
anything else, and the helper is the browser started with `HELPER_ARG`,
then the store's folder, the set's identifier, and the lists' files. It
reads the lists, converts them into the set's two rule lists, has WebKit
compile each list that has rules into the store, under the set's
identifier and its kind (`list_id`), writes its answer on standard output as one line of JSON, and exits
with status 0. A helper started with anything missing exits with status 2,
and one that can't read a list with status 1, writing why on standard
error; the browser takes either for a crash. Run without `HELPER_ARG`,
the program is the browser (`compile_helper` returns `None`). The helper
is in every build, since blocking is a feature of the browser, not of its
tests.

```rust
const HELPER_ARG: &str = "--compile-block-lists";
```

The answer (`Outcome`) is one of:

- `Compiled`: WebKit accepted every list, now in the store, with each
  one's rule count (none for a list with no rules, which isn't compiled);
- `Empty`: the lists gave no rules, and nothing was handed to WebKit
  (WebKit refuses an empty list, D120);
- `TooMany`: one rule list has more rules than WebKit takes in one list
  (`MAX_RULES`), so nothing was handed to it (D145);
- `Refused`: WebKit refused a list, with its error. A list compiled before
  it stays in the store under its identifier, which no record names; the
  next round takes the same set number and so writes over it, and the next
  set in force removes it if not (`sweep_store`).

```rust
#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "kebab-case")]
enum Outcome {
    Compiled { blocking: Option<usize>, hiding: Option<usize> },
    Empty,
    TooMany { list: String, rules: usize },
    Refused(String),
}
```

WebKit's limit on the rules in one list (its `maxRuleCount`), which holds
for each list of a set on its own. The lists of 20 Nov 2026 give 134,928
rules: 110,337 in the blocking list, 39,663 under the limit, and 24,591 in
the hiding list, 125,409 under it (`tests/blocklists.sh`).

```rust
const MAX_RULES: usize = 150_000;
```

```rust
fn compile_helper() -> Option<i32> {
    let mut args = std::env::args_os().skip(1);
    if args.next()? != HELPER_ARG {
        return None;
    }
    let (Some(store), Some(identifier)) = (args.next(), args.next().and_then(|a| a.into_string().ok())) else {
        eprintln!("usage: {HELPER_ARG} STORE IDENTIFIER LIST...");
        return Some(2);
    };
    let mut texts = Vec::new();
    for file in args {
        match std::fs::read(&file) {
            Ok(bytes) => texts.push(String::from_utf8_lossy(&bytes).into_owned()),
            Err(e) => {
                eprintln!("the list {} couldn't be read: {e}", Path::new(&file).display());
                return Some(1);
            }
        }
    }
    let answer = compile_lists(&texts, Path::new(&store), &identifier);
    println!("{}", serde_json::to_string(&answer).expect("an answer serializes"));
    Some(0)
}
```

`compile_lists` converts the lists into the set's two rule lists and
hands each that has rules to WebKit, unless both are empty or one is too
large, checked for both before either is compiled. The compile waits for WebKit's
answer (`wrapper::compile_content_rules`), which is all the helper is for.
The rule count is that of the rules converted from the lists.

```rust
fn compile_lists(texts: &[String], store: &Path, identifier: &str) -> Outcome {
    crash_hook(texts);
    hang_hook(texts);
    let lists: Vec<&str> = texts.iter().map(String::as_str).collect();
    let converted = viewer::blocklist::convert(&lists);
    let kinds = [("blocking", &converted.blocking), ("hiding", &converted.hiding)];
    let kinds: Vec<_> = kinds.into_iter().filter(|(_, rules)| !rules.is_empty()).collect();
    if kinds.is_empty() {
        return Outcome::Empty;
    }
    if let Some((kind, rules)) = kinds.iter().find(|(_, rules)| rules.len() > MAX_RULES) {
        return Outcome::TooMany { list: kind.to_string(), rules: rules.len() };
    }
    let mut counts = HashMap::new();
    for (i, (kind, rules)) in kinds.iter().enumerate() {
        let mut json = serde_json::to_value(rules).expect("rules serialize");
        if i == 0 {
            refuse_hook(texts, &mut json);
        }
        if let Err(e) = wrapper::compile_content_rules(&json.to_string(), store, &list_id(identifier, kind)) {
            return Outcome::Refused(format!("the {kind} list: {e}"));
        }
        counts.insert(*kind, rules.len());
    }
    Outcome::Compiled { blocking: counts.get("blocking").copied(), hiding: counts.get("hiding").copied() }
}
```

In a test-hooks build three hooks stand in for lists the tests can't
write, and a fourth for a store that can't load a list. With `MAKO_TEST_HELPER_CRASH_ON`, a helper whose lists hold that text
aborts (SIGABRT), as one whose compile crashed or ran out of memory would
end. With `MAKO_TEST_HELPER_HANG_ON`, it never ends by itself, as one whose
compile hangs. With `MAKO_TEST_RULES_REFUSE_ON`, a helper whose lists hold that
text adds one rule WebKit can't compile to the set's first list: a `url-filter` of
`(`, an unbalanced group, which WebKitGTK refuses with the whole set, as
it would a hostile line the converter let through. A plain build has
none of them.

```rust
fn crash_hook(texts: &[String]) {
    #[cfg(feature = "test-hooks")]
    if let Ok(mark) = std::env::var("MAKO_TEST_HELPER_CRASH_ON") {
        if !mark.is_empty() && texts.iter().any(|t| t.contains(&mark)) {
            std::process::abort();
        }
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = texts;
}
```

```rust
fn hang_hook(texts: &[String]) {
    #[cfg(feature = "test-hooks")]
    if let Ok(mark) = std::env::var("MAKO_TEST_HELPER_HANG_ON") {
        if !mark.is_empty() && texts.iter().any(|t| t.contains(&mark)) {
            loop {
                std::thread::park();
            }
        }
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = texts;
}
```

With `MAKO_TEST_LOAD_FAIL_ON`, the browser's load of a new set's second
list (`load_set`) fails, without asking WebKit, when a list the round
downloaded (in the `block-lists` folder until the set is in force) holds
that text: as a store that compiled a set but can't load one of its lists
would answer, so that the round's end with one list failed can be tested.

```rust
fn load_fail_hook(dir: &Path) -> bool {
    #[cfg(feature = "test-hooks")]
    if let Ok(mark) = std::env::var("MAKO_TEST_LOAD_FAIL_ON") {
        return !mark.is_empty()
            && LIST_NAMES.iter().any(|name| std::fs::read_to_string(dir.join(name)).is_ok_and(|t| t.contains(&mark)));
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = dir;
    false
}
```

```rust
fn refuse_hook(texts: &[String], rules: &mut serde_json::Value) {
    #[cfg(feature = "test-hooks")]
    if let (Ok(mark), Some(rules)) = (std::env::var("MAKO_TEST_RULES_REFUSE_ON"), rules.as_array_mut()) {
        if !mark.is_empty() && texts.iter().any(|t| t.contains(&mark)) {
            rules.push(serde_json::json!({ "trigger": { "url-filter": "(" }, "action": { "type": "block" } }));
        }
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = (texts, rules);
}
```

## Test hooks

The integration tests (`tests/integration/run.py`) drive the real browser.
They can't click inside a web view or read a page's cookies from outside, so
the browser offers them a few hooks, each read from an environment variable.
What the browser did is reported through `testlog`.

The hooks are built only with the Cargo feature `test-hooks`, which the
integration tests build with. A plain build has none of them: it doesn't
read their variables (their names aren't in the binary at all), runs no
script, never exits by itself, and never wakes on a clock. So `Hooks` has a
plain stand-in that does nothing, and each other hook the rest of this file
calls is one function whose statements under
`#[cfg(feature = "test-hooks")]` are left out of a plain build, where it
does nothing. The callers are the same in both builds. (The data folder's
variable, `MAKO_DATA_DIR`, is not a hook: it is read in normal use too.)

### The hooks at start and on the clock

`Hooks` holds the hooks that run on a clock: the script, and the time the
browser is to exit.

```rust
#[cfg(feature = "test-hooks")]
struct Hooks {
    script: Script,
    exit_at: Option<Instant>,
}
```

`Hooks::start` is called once the browser has launched, and runs the hooks
that act at start:

- `MAKO_START_URL` is not read here: it is opened at launch, before the
  empty view's launcher is built (`start_address`, below).
- `MAKO_TEST_CHROME_NAV` is not read here: each of our views is told to load
  it as its page is ready, or a terminal's as it is built (`chrome_nav`,
  under "Our views' navigation").
- `MAKO_EXIT_AFTER_MS`: the browser exits this many milliseconds after start,
  saving first, so a test run ends by itself.
- `MAKO_TEST_STEPS`: a FIFO the tests send live steps through, each run as
  it arrives (`listen_for_steps`, under "Live steps").

`pass` is called at the start of every pass of the event loop, and says how
the loop is to wait next. It runs the script's steps that are due. Once the
exit time has passed, it writes the navigator, logs the exit and returns
`ControlFlow::Exit`. Otherwise the loop sleeps until the earliest deadline
left (the next step, or the exit), or until the next event if there is
none. `wrapper::wake_at` is asked to wake the loop at that deadline too,
because tao's GTK loop doesn't honour the deadline by itself (see
`wrapper/linux.md`).

```rust
#[cfg(feature = "test-hooks")]
impl Hooks {
    fn start(browser: &mut Browser) -> Hooks {
        listen_for_steps(browser.proxy.clone());
        let exit_at = std::env::var("MAKO_EXIT_AFTER_MS")
            .ok()
            .and_then(|ms| ms.parse::<u64>().ok())
            .map(|ms| Instant::now() + std::time::Duration::from_millis(ms));
        Hooks { script: Script::from_env(), exit_at }
    }

    fn pass(&mut self, browser: &mut Browser) -> ControlFlow {
        for (target, message) in self.script.due() {
            run_script_step(browser, &target, message);
        }
        if self.exit_at.is_some_and(|t| Instant::now() >= t) {
            exit_now(browser);
            return ControlFlow::Exit;
        }
        match [self.script.next(), self.exit_at].into_iter().flatten().min() {
            Some(t) => {
                wrapper::wake_at(t);
                ControlFlow::WaitUntil(t)
            }
            None => ControlFlow::Wait,
        }
    }
}
```

A test run's end, timed or sent as a live step (`exit`, under "Live
steps"), saves first and then logs `exit`, so the tests know the
navigator's file is written.

```rust
#[cfg(feature = "test-hooks")]
fn exit_now(browser: &mut Browser) {
    browser.save();
    testlog::event!("exit", {});
}
```

In a plain build, `Hooks` holds nothing, starts nothing, and every pass
waits for the next event.

```rust
#[cfg(not(feature = "test-hooks"))]
struct Hooks;
```

The plain `start` and `pass` keep `main` the same in both builds: `main`
calls them without knowing which build it is in, and in a plain build they
read nothing and never ask the loop to wake on a clock (D57, D59).

```rust
#[cfg(not(feature = "test-hooks"))]
impl Hooks {
    fn start(_browser: &mut Browser) -> Hooks {
        Hooks
    }

    fn pass(&mut self, _browser: &mut Browser) -> ControlFlow {
        ControlFlow::Wait
    }
}
```

`start_address` opens `MAKO_START_URL`, if it is set, as if typed into
the bar at launch, with nothing selected: in a new row of its own,
selected (`navigate_typed`). It runs in `launch`, before the empty view's
launcher would be built, so that is never built for nothing.

```rust
#[cfg(feature = "test-hooks")]
fn start_address(browser: &mut Browser) {
    if let Ok(start) = std::env::var("MAKO_START_URL") {
        browser.handle_chrome(ChromeMessage::Navigate { input: start, selection: None });
    }
}
```

`extra_notice` adds acknowledge-only notices at launch when
`MAKO_TEST_EXTRA_NOTICE` is set, so the tests can see several notices,
sorted, acknowledged one by one and all at once: as many as its number
says (one if it isn't a number, at most seven), each a different refusal
(identical ones would merge into one, "The notices"), added after the
trust-at-launch notice, if any, so the newest, the newest of them the
refusal of a dropped text that isn't an address
(`Refused::NotAnAddress`). It adds no kind. In a plain build it does
nothing and the variable's name isn't in the binary
(`tests/test_hooks.rs`).

```rust
fn extra_notice(ui: &mut ui::Ui) {
    #[cfg(feature = "test-hooks")]
    if let Some(n) = std::env::var_os("MAKO_TEST_EXTRA_NOTICE") {
        use mako::viewer::Reason;
        let kinds = [
            ui::Refused::NotAnAddress,
            ui::Refused::Folder,
            ui::Refused::FromPage,
            ui::Refused::Policy(Reason::Unparseable),
            ui::Refused::Policy(Reason::Credentials),
            ui::Refused::Policy(Reason::Script),
            ui::Refused::Policy(Reason::PlainHttp),
            ui::Refused::Policy(Reason::NewDocument),
        ];
        let n = n.to_str().and_then(|n| n.parse::<usize>().ok()).unwrap_or(1).min(kinds.len());
        for &why in kinds[..n].iter().rev() {
            ui.notices.add(ui::NoticeKind::Refused(why), notice_time());
        }
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = ui;
}
```

### The script

`MAKO_TEST_SCRIPT` is a JSON list of `[ms, target, message]` steps. Each step
is run `ms` milliseconds after start. The script is used only by `Hooks`,
so it has no plain stand-in.

```rust
#[cfg(feature = "test-hooks")]
struct Script {
    start: Instant,
    steps: Vec<(u64, String, serde_json::Value)>,
}
```

A script that isn't valid JSON of that shape is ignored, as if there were
none. `due` takes the steps whose time has come, and `next` says when the
next one is.

```rust
#[cfg(feature = "test-hooks")]
impl Script {
    fn from_env() -> Script {
        let steps = std::env::var("MAKO_TEST_SCRIPT")
            .ok()
            .and_then(|s| serde_json::from_str::<Vec<(u64, String, serde_json::Value)>>(&s).ok())
            .unwrap_or_default();
        Script { start: Instant::now(), steps }
    }

    fn due(&mut self) -> Vec<(String, serde_json::Value)> {
        let elapsed = self.start.elapsed().as_millis() as u64;
        let (due, later): (Vec<_>, Vec<_>) = self.steps.drain(..).partition(|(ms, _, _)| *ms <= elapsed);
        self.steps = later;
        due.into_iter().map(|(_, t, m)| (t, m)).collect()
    }

    fn next(&self) -> Option<Instant> {
        self.steps.iter().map(|(ms, _, _)| self.start + std::time::Duration::from_millis(*ms)).min()
    }
}
```

Each message is sent as raw text through the same validation a real view's
message goes through. The targets are:

- `bar` and `pane`: a message as if from the bar or the pane.
- `pane-rects` and `bar-rects`: log where the pane's or the bar's elements
  are (`log_rects`); `notices-rects` the right pane's, its place added
  (both tabs' elements, the hidden one's not visible).
- `bar-source`: logs the bar's page as it is served (`bar-source`, its
  `html`), its system's icon drawn in (`wrapper::bar_page_source`).
- `notices`: a message as if from the right pane.
- `pane-drag`: makes drags in the pane of the pointer's own events, fired
  in the page, and logs what the pane showed and sent (`pane_drag`).
- `popup`: a message as if from the popup's page (D180), through its
  parser, so a test can send what its page wouldn't (a greyed item's
  command).
- `end-popup`: ends the popup's web process, as WebKit's own call does
  (`wrapper::end_page`), as if it had crashed; its message is ignored.
- `popup-rects`: logs where the popup's elements are (the ☰ menu's or a
  panel's, D180), in the window's coordinates, as `notices-rects` does
  the right pane's.
- `download-cancel`: cancels a download by its id in the list (raw text,
  so its number is read here, `ui::download_id`; any other text does
  nothing), as the list's own cancel control does.
- `ui-rects`: logs where the elements of each of our views on screen are
  (`log_ui_rects`).
- `hold-pane`: with `true`, holds the pane's state back from then on
  (`push_pane`), so a test can act in the pane before Rust's answer to
  its last message reaches it; with `false`, ends the hold and sends the
  latest state, if one was held. Logged as `pane-held` with the value.
- `focus-probe`: logs which view has the keyboard, and what each view's
  page says of its own focus (`log_focus_probe`), so the tests can check
  that only the active viewer has the keyboard and a live caret (D176).
- `paste`, `type`, `screen`, `terminal-options` and `open-link`: act on
  the focused terminal (`drive_terminal`).
- `grid`: logs what the focused table's grid shows (`log_grid`), with the
  message as a label.
- `blocklists-fetch`: both block lists are asked about now, whatever
  their expiry, as a trigger would ask about lists that are due
  (`fetch_lists`), so a test can have a second rule set in one run; like
  a trigger, it does nothing while a round is under way (D153).
- `lists-clock`: moves the lists' clock on by the message's seconds
  (`offset`, "The lists' clock"); it is not a trigger.
- `wake`: a wake from sleep, sent to the event loop exactly as the
  system's wake is (`AppEvent::Wake`, see "Lifecycle triggers"), so every
  registered check runs once. Its message is ignored.
- `find`: a message as if from the find bar's page, validated as its own
  are (`ui::parse_find`) and handled as one (`handle_find`), so a test can
  put the browser's text behind the field's, as a late message does on a
  busy machine.
- `find-probe`: runs a script in the find bar's page and logs
  `find-probe` with the message (a label) once it has run: after
  everything sent to that page before it, a key among them, so a test
  knows the page has answered those keys.
- `watch-keys`: in one of the browser's own views (`view`: `notices`,
  the right pane, or `find`, the find bar), with `read` false, has
  its page note from then on each key it is given (`keydown`, by its
  `key`) and logs `keys-watched` with `keys` null once set; with `read`
  true, logs `keys-watched` with the keys noted so far. So a test can
  see that a view's page never got a key.
- `settings`: a message as if from the Settings window's page (D198),
  validated as its own are (`ui::parse_settings`), open or closed, as a
  message from its page is.
- `settings-rects`: logs where the Settings window's elements are, in
  that window's own coordinates (its page fills it), as
  `notices-rects` does the right pane's in the browser's window;
  open or closed.
- `full-screen-asked`: the page the message names is handled as having
  asked for full screen (`full_screen_changed` with `Asked`), as macOS's
  full-screen watch reports it; Linux never does, so this is how its
  handling is checked there.
- `full-screen-refused`: the page the message names is given the keyboard
  (`wrapper::focus`), as WebKit gives a refused view it on macOS, logged as
  `full-screen-handback` with whether the view then holds it, and is then
  handled as refused full screen (`full_screen_changed` with `Refused`),
  as macOS's watch reports it; Linux never does.
- `editor-rects` and `editor-text`: a Markdown page's editor's elements
  and its text area's text (`editor_probe`, below).
- `bar-dropped`: the message's `item` is handled as dropped on the bar
  from outside the browser's views (`bar_dropped`), as a real drop's
  first item is, without a drag (W5 task 12's review: the question a
  drop over an edited Markdown page asks).
- `clear`: clears what its message names, `history`, `cookies` (with
  site data) or `cache`, as Clear Browsing Data… does (D180, under "Trust"); any other
  message does nothing.
- `devtools-probe`: logs whether each view has the engine's developer
  extras on (`log_devtools`, below), with the message as a label.
- `command`: the browser's command the message names (`ui::Command`'s
  name), as its menu item would send it (`command`), so a Develop item
  with no key can be chosen; it acts only where the item applies, as
  every Develop command does (`act`).

Any other target does nothing.

```rust
#[cfg(feature = "test-hooks")]
fn run_script_step(browser: &mut Browser, target: &str, message: serde_json::Value) {
    let raw = message.to_string();
    match target {
        "bar" => {
            if let Some(m) = mako::ui::parse(&raw) {
                browser.handle_chrome(m);
            }
        }
        "pane" => {
            if let Some((m, seq)) = mako::ui::parse_pane_numbered(&raw) {
                browser.handle_pane(m, seq);
            }
        }
        "pane-rects" => log_rects(&browser.pane, "pane-rects", message.as_str().unwrap_or("").to_string(), None),
        "pane-drag" => pane_drag(browser, message),
        "bar-rects" => log_rects(&browser.bar, "bar-rects", message.as_str().unwrap_or("").to_string(), None),
        "bar-source" => testlog::event!("bar-source", { "html": wrapper::bar_page_source() }),
        "notices" => {
            if let Some(m) = mako::ui::parse_notices(&raw) {
                browser.handle_notices(m);
            }
        }
        "notices-rects" => {
            let (w, h) = size(&browser.window);
            let at = browser.ui.layout(w, h).notices;
            log_rects(&browser.notices, "notices-rects", message.as_str().unwrap_or("").to_string(), at);
        }
        "suggest-rects" => {
            let (w, h) = size(&browser.window);
            let at = browser.ui.layout(w, h).suggest;
            log_rects(&browser.suggest, "suggest-rects", message.as_str().unwrap_or("").to_string(), at);
        }
        "popup" => {
            if let Some(m) = mako::ui::parse_popup(&raw) {
                browser.handle_popup(m);
            }
        }
        "end-popup" => wrapper::end_page(&browser.popup),
        "popup-rects" => {
            let (w, h) = size(&browser.window);
            let at = browser.ui.layout(w, h).popup;
            log_rects(&browser.popup, "popup-rects", message.as_str().unwrap_or("").to_string(), at);
        }
        "bar-dropped" => {
            if let Some(item) = message.get("item").and_then(|i| i.as_str()) {
                browser.bar_dropped(item, false);
            }
        }
        "download-cancel" => {
            if let Some(n) = ui::download_id(message.as_str().unwrap_or("")) {
                browser.downloads.cancel(n);
            }
        }
        "ui-rects" => log_ui_rects(browser, message.as_str().unwrap_or("").to_string()),
        "focus-probe" => log_focus_probe(browser, message.as_str().unwrap_or("").to_string()),
        "grid" => log_grid(browser, message.as_str().unwrap_or("").to_string()),
        "grid-key" => grid_key(browser, &message),
        "grid-post" => grid_post(browser, &message),
        "grid-hold" | "grid-release" => {
            let entry = message.as_str().unwrap_or("").to_string();
            let Some(Running::Table(t)) = browser.running.get(&entry) else {
                testlog::event!(target, { "entry": entry, "table": false });
                return;
            };
            if target == "grid-hold" {
                let held = entry.clone();
                t.reader.hold(move || testlog::event!("grid-held", { "entry": held }));
            } else {
                t.reader.release();
            }
            testlog::event!(target, { "entry": entry, "table": true });
        }
        "hold-pane" => {
            let hold = message.as_bool().unwrap_or(false);
            browser.pane_held.set(hold);
            testlog::event!("pane-held", { "held": hold });
            if !hold && browser.pane_waiting.replace(false) {
                browser.push_pane();
            }
        }
        "paste" if message.is_array() => {
            let units: Vec<u16> = serde_json::from_value(message).unwrap_or_default();
            drive_terminal(browser, target, &format!("String.fromCharCode(...{})", serde_json::json!(units)));
        }
        "web-file-link" => {
            let field = |k: &str| message.get(k).and_then(|v| v.as_str()).unwrap_or_default().to_string();
            let how = message.get("how").and_then(|v| v.as_str()).unwrap_or("p");
            let report = format!("W\t{}\t{}\t0\t{how}\t{}", field("origin"), field("page"), field("url"));
            if let (Some(id), Some(link)) = (browser.focused(), wrapper::web_file_link(&report)) {
                browser.web_file_link(&id, link, String::new());
            }
        }
        "paste" | "type" | "screen" | "terminal-options" | "open-link" => {
            let text = serde_json::to_string(message.as_str().unwrap_or("")).unwrap_or_default();
            drive_terminal(browser, target, &text);
        }
        "blocklists-fetch" => {
            browser.fetch_lists(&(0..LIST_NAMES.len()).collect::<Vec<_>>());
        }
        "lists-clock" => browser.lists.offset += message.as_f64().unwrap_or(0.0),
        "wake" => {
            let _ = browser.proxy.send_event(AppEvent::Wake);
        }
        "find" => {
            if let Some(m) = ui::parse_find(&raw) {
                browser.handle_find(m);
            }
        }
        "watch-keys" => {
            let name = message.get("view").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let view = match name.as_str() {
                "notices" => &browser.notices,
                "find" => &browser.finder,
                _ => return,
            };
            let script = if message.get("read").and_then(|r| r.as_bool()).unwrap_or(false) {
                "window.__makoKeys || []"
            } else {
                "window.__makoKeys = []; addEventListener('keydown', (e) => window.__makoKeys.push(e.key), true); null"
            };
            let _ = view.evaluate_script_with_callback(script, move |json| {
                let keys: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
                testlog::event!("keys-watched", { "view": name, "keys": keys });
            });
        }
        "find-probe" => {
            let label = message.as_str().unwrap_or("").to_string();
            let _ = browser.finder.evaluate_script_with_callback("0", move |_| testlog::event!("find-probe", { "label": label }));
        }
        "settings" => {
            if let Some(m) = ui::parse_settings(&raw) {
                browser.handle_settings(m);
            }
        }
        "settings-rects" => {
            let (w, h) = ui::settings_size(ui::SYSTEM);
            let at = Rect { x: 0, y: 0, width: w, height: h };
            log_rects(&browser.settings_view, "settings-rects", message.as_str().unwrap_or("").to_string(), Some(at));
        }
        "full-screen-asked" => {
            if let Some(id) = message.as_str() {
                browser.full_screen_changed(id, wrapper::FullScreen::Asked);
            }
        }
        "full-screen-refused" => {
            if let Some(id) = message.as_str() {
                if let Some(running) = browser.running.get(id) {
                    wrapper::focus(running.view());
                    testlog::event!("full-screen-handback", { "entry": id, "keyboard": wrapper::has_keyboard(running.view()) });
                }
                browser.full_screen_changed(id, wrapper::FullScreen::Refused);
            }
        }
        "clear" => match message.as_str() {
            Some("history") => browser.clear_history(),
            Some("cookies") => browser.clear_web_data(wrapper::WebData::Cookies),
            Some("cache") => browser.clear_web_data(wrapper::WebData::Cache),
            _ => {}
        },
        "editor-rects" | "editor-text" => editor_probe(browser, target, &message),
        "devtools-probe" => log_devtools(browser, message.as_str().unwrap_or("").to_string()),
        "command" => {
            if let Some(command) = message.as_str().and_then(ui::Command::from_name) {
                browser.command(command);
            }
        }
        _ => {}
    }
}
```

`log_devtools` logs, for every view the browser has, whether the
engine's developer extras are on (`wrapper::developer_extras`): its own
views by name (the bar, the pane, the suggestion list, the popup, the
find bar, the right pane, the Settings window's page, each placeholder
card and error page) and each page's views by the page's id and kind
(a Markdown page's preview and editor both).

```rust
#[cfg(feature = "test-hooks")]
fn log_devtools(browser: &Browser, label: String) {
    let mut views: Vec<(String, &str, &WebView)> = vec![
        ("bar".to_string(), "ours", &browser.bar),
        ("pane".to_string(), "ours", &browser.pane),
        ("suggest".to_string(), "ours", &browser.suggest),
        ("popup".to_string(), "ours", &browser.popup),
        ("finder".to_string(), "ours", &browser.finder),
        ("notices".to_string(), "ours", &browser.notices),
        ("settings".to_string(), "ours", &browser.settings_view),
    ];
    for (i, card) in browser.cards.iter().enumerate() {
        views.push((format!("card {i}"), "ours", &card.view));
    }
    for (slot, error) in &browser.refusals {
        views.push((format!("error {slot}"), "error", &error.view));
    }
    for (id, running) in &browser.running {
        match running {
            Running::Page(p) => views.push((id.clone(), "page", &p.view)),
            Running::Markdown(m) => {
                if let Some(p) = &m.preview {
                    views.push((id.clone(), "markdown", &p.view));
                }
                if let Some(e) = &m.editor {
                    views.push((id.clone(), "editor", &e.view));
                }
            }
            Running::Source(s) => views.push((id.clone(), "source", &s.view)),
            Running::Table(t) => views.push((id.clone(), "table", &t.view)),
            Running::Launcher(l) => views.push((id.clone(), "launcher", &l.view)),
            Running::Terminal(t) => views.push((id.clone(), "terminal", &t.view)),
        }
    }
    let views: Vec<serde_json::Value> = views
        .into_iter()
        .map(|(name, kind, view)| serde_json::json!({ "view": name, "kind": kind, "extras": wrapper::developer_extras(view) }))
        .collect();
    testlog::event!("devtools-probe", { "label": label, "views": views });
}
```

`editor_probe` is the two steps of a Markdown page's editor (W5), named
by `page`, with `label`: `editor-rects` logs where its page's elements
are in the window, as `pane-rects` does (its place is the page's, cut by
its mode, `ui::markdown_places`; off the window, none), and `editor-text`
logs the text its text area holds (`editor-text`, with the label), so a
test can see the page's copy beside Rust's. A page with no editor logs
nothing.

```rust
#[cfg(feature = "test-hooks")]
fn editor_probe(browser: &mut Browser, target: &str, message: &serde_json::Value) {
    let page = message.get("page").and_then(|p| p.as_str()).unwrap_or("");
    let label = message.get("label").and_then(|l| l.as_str()).unwrap_or("").to_string();
    let Some(Running::Markdown(m)) = browser.running.get(page) else { return };
    let Some(e) = &m.editor else { return };
    if target == "editor-text" {
        let _ = e.view.evaluate_script_with_callback("document.getElementById('text').value", move |json| {
            let text: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
            testlog::event!("editor-text", { "label": label, "text": text });
        });
        return;
    }
    let (w, h) = size(&browser.window);
    let a = browser.ui.layout(w, h);
    let shown = browser.ui.rows.shown();
    let at = shown.iter().position(|s| s == page).and_then(|i| a.pages.get(i).copied()).and_then(|r| ui::markdown_places(r, m.mode).0);
    log_rects(&e.view, "editor-rects", label, at);
}
```

### Live steps

A step at a fixed time suits a test whose subject is time; most tests
only need a step to come after something has happened (a terminal is
ready, a page has loaded). So the tests may also send steps as they go:
when `MAKO_TEST_STEPS` names a FIFO, a thread reads it, one JSON
`[target, message]` per line, and sends each step to the event loop as an
`AppEvent::Step`, which runs it as soon as the loop gets to it: no timer,
just the line arriving. The tests send a step once they have seen in the
test log what it must follow. A line that isn't a valid step (not UTF-8,
not JSON, or not a target and a message) is ignored, and the thread ends at
the end of the FIFO's input, or at a read error.

```rust
#[cfg(feature = "test-hooks")]
fn listen_for_steps(proxy: EventLoopProxy<AppEvent>) {
    let Ok(path) = std::env::var("MAKO_TEST_STEPS") else { return };
    std::thread::spawn(move || {
        use std::io::BufRead;
        let Ok(fifo) = std::fs::File::open(path) else { return };
        for line in std::io::BufReader::new(fifo).split(b'\n').map_while(Result::ok) {
            if let Ok((target, message)) = serde_json::from_slice::<(String, serde_json::Value)>(&line) {
                if proxy.send_event(AppEvent::Step(target, message)).is_err() {
                    return;
                }
            }
        }
    });
}
```

A live step has the script's targets, and one more: `exit` ends the
browser as the exit time does, saving first and logging `exit`, so a run
the tests drive ends when they have seen what they need, and is logged as
the timed exit is. It returns whether the browser is to end.

```rust
#[cfg(feature = "test-hooks")]
fn run_live_step(browser: &mut Browser, target: &str, message: serde_json::Value) -> bool {
    if target == "exit" {
        exit_now(browser);
        return true;
    }
    run_script_step(browser, target, message);
    false
}
```

`log_rects` logs where one of our own views' elements are (the pane's for
`pane-rects`, the bar's for `bar-rects`, the right pane's for
`notices-rects`, the Settings window's for `settings-rects`, the event
named as the step), with
the message as a label the tests can wait for, each rectangle in the
view's own coordinates, or in the window's with the view's place `at`
added. A script of the browser's
own, not the view's page's, lists each element the page names: by its id,
or, for an element the page makes many of and gives no id (the pane's rows
and what is in them, the downloads list's controls), by a `data-mako`
attribute; for the bar every button too, so the tests can check the bar's order
of controls (D171). For each it gives its name (the
`data-mako`, or `<tag>#<id>`, as `button#shield`), its rectangle as
`[x, y, width, height]`, whether it can be seen (it has a size, and
neither it nor what holds it is hidden or fully transparent), its
`aria-pressed` (the shield's state, D154), its `aria-current` (the pane's
marks of the active row and page, D176), its `aria-busy` (the pane's list
while a drop it sent is unanswered), its `data-over` (where the pane's
list last saw a drag's motion, as "x,y"), its `aria-label` (`label`)
and its tooltip (`title`; the shield's words are in both, and say when
a member of the trust switch is fixed), its tag, whether it is a
disabled control (`disabled`), whether it
has the page's keyboard focus (`focused`), whether it is a checked box
(`checked`, Clear Browsing Data…'s choices, D180), and for an element the page
marks `data-mako-text` (the bell's badge, the bar's live region, a notice's words) its text,
for a text field its text (`value`, the Settings window's Home field as
the user types, T9b review round 1) and its selection (`sel`, its
`selectionStart` and `selectionEnd`; `dir`, its `selectionDirection`:
the bar's field given back on a cancelled leave, W5 task 12),
and its computed `outline-style` (`ring`), which is `solid` where our
pages draw the keyboard's focus ring (the engine's own ring is `auto`),
its `aria-expanded` (`expanded`: the ☰ button's while its menu is open,
M6 T20), its `aria-selected` and `tabindex` (`selected`, `tabindex`: the
pane's tabs, M6 T36), its `role`, its `aria-haspopup` (`haspopup`:
the ☰ menu's submenu rows), its `aria-checked` (`ariachecked`: the ☰
menu's marked items), whether its content is taller than its box
(`scrolls`: the ☰ menu's, which never is), its computed `background-color` (`ground`: the ☰ button's
grey while its menu is open) and its computed `color-scheme` (`scheme`:
the schemes the engine draws its own parts of it in, a scroll bar's
track among them), and the labelled group it sits in (`group`: the id
of the heading that labels its nearest `role=group`, the Settings
window's groups, M6 T35; null outside one).
Beside the items it gives whether the view itself is hidden, as the
engine tells the page (`document.hidden`: true while the view isn't on
screen, `set_visible(false)`; a view put off the window is still shown),
and whether the engine prefers dark for the page (`dark`: the
`prefers-color-scheme: dark` our pages' style sheets follow, so the
appearance they are drawn in, M6 T34).

```rust
#[cfg(feature = "test-hooks")]
fn log_rects(view: &WebView, event: &'static str, label: String, at: Option<Rect>) {
    let (dx, dy) = at.map_or((0, 0), |r| (r.x, r.y));
    let selector = if event == "bar-rects" { "[data-mako], [id], button" } else { "[data-mako], [id]" };
    let script = format!(
        "({{ hidden: document.hidden, dark: matchMedia('(prefers-color-scheme: dark)').matches, \
           items: [...document.querySelectorAll('{selector}')].map((el) => {{ \
            const r = el.getBoundingClientRect(); \
            const seen = r.width > 0 && r.height > 0 \
                && el.checkVisibility({{ opacityProperty: true, visibilityProperty: true }}); \
            return {{ mako: el.dataset.mako || el.tagName.toLowerCase() + '#' + el.id, \
                      rect: [r.x + {dx}, r.y + {dy}, r.width, r.height], visible: seen, \
                      pressed: el.getAttribute('aria-pressed'), current: el.getAttribute('aria-current'), \
                      busy: el.getAttribute('aria-busy'), over: el.dataset.over || null, \
                      label: el.getAttribute('aria-label'), title: el.getAttribute('title'), \
                      tag: el.tagName.toLowerCase(), \
                      disabled: el.disabled === true, checked: el.checked === true, \
                      ariachecked: el.getAttribute('aria-checked'), \
                      focused: el === document.activeElement, \
                      value: el.tagName === 'INPUT' ? el.value : null, \
                      sel: el.tagName === 'INPUT' ? [el.selectionStart, el.selectionEnd] : null, \
                      dir: el.tagName === 'INPUT' ? el.selectionDirection : null, \
                      ring: getComputedStyle(el).outlineStyle, \
                      expanded: el.getAttribute('aria-expanded'), ground: getComputedStyle(el).backgroundColor, \
                      selected: el.getAttribute('aria-selected'), tabindex: el.getAttribute('tabindex'), \
                      role: el.getAttribute('role'), haspopup: el.getAttribute('aria-haspopup'), \
                      scrolls: el.scrollHeight > el.clientHeight, \
                      scheme: getComputedStyle(el).colorScheme, \
                      group: el.closest('[role=group]')?.getAttribute('aria-labelledby') ?? null, \
                      text: el.hasAttribute('data-mako-text') ? el.textContent : null }}; }}) }})"
    );
    let _ = view.evaluate_script_with_callback(&script, move |json| {
        let answer: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
        testlog::event!(event, { "label": label, "items": answer["items"], "hidden": answer["hidden"], "dark": answer["dark"] });
    });
}
```

`pane_drag` runs the test hooks' drag script in the pane
(`assets/chrome/pane-drag.js`, which says what it does), given the pane's
state as it is now and the step's message, its program of drags, and logs
its answer as a `pane-drag` event with the message's `label`. The pane is
the real one and its messages go through the real IPC; the script keeps
them from Rust except in a run it marks live. The script is the
browser's, in a test-hooks build only, not the pane's page's.

```rust
#[cfg(feature = "test-hooks")]
fn pane_drag(browser: &Browser, message: serde_json::Value) {
    let label = message.get("label").and_then(|l| l.as_str()).unwrap_or("").to_string();
    let state = browser.ui.pane(|id| browser.running.contains_key(id));
    let state = serde_json::to_string(&state).expect("the pane's state serializes");
    let script = format!("{}({state}, {message})", include_str!("../assets/chrome/pane-drag.js"));
    let _ = browser.pane.evaluate_script_with_callback(&script, move |json| {
        let answer: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
        testlog::event!("pane-drag", { "label": label, "answer": answer });
    });
}
```

The `ui-rects` step (below) reads each view's elements with a script of
the browser's own, not the view's page's (`RECTS`): each element the page
names, by its `data-mako` or as `<tag>#<id>`, its rectangle as
`[x, y, width, height]`, whether it can be seen, and its `aria-current`,
as `log_rects` reads them; its `tabindex`, if it sets one; its name
as the page gives it (`name`): its `aria-label`, or else its text outside
any child marked `aria-hidden`, which is what a screen reader reads for
the launcher's cards; whether the engine prefers dark for its page
(`dark`, as `log_rects` gives it for the view); and its computed
`outline-style` (`ring`, as `log_rects` gives it: the launcher's drop
card is outlined, `solid`, while a drag is over the launcher).

```rust
#[cfg(feature = "test-hooks")]
const RECTS: &str = "[...document.querySelectorAll('[data-mako], [id]')].map((el) => { \
    const r = el.getBoundingClientRect(); \
    const seen = r.width > 0 && r.height > 0 \
        && el.checkVisibility({ opacityProperty: true, visibilityProperty: true }); \
    const shown = [...el.childNodes].filter((n) => !(n.nodeType === 1 && n.getAttribute('aria-hidden') === 'true')); \
    return { mako: el.dataset.mako || el.tagName.toLowerCase() + '#' + el.id, rect: [r.x, r.y, r.width, r.height], \
             visible: seen, current: el.getAttribute('aria-current'), tabindex: el.getAttribute('tabindex'), \
             dark: matchMedia('(prefers-color-scheme: dark)').matches, ring: getComputedStyle(el).outlineStyle, \
             name: el.getAttribute('aria-label') || shown.map((n) => n.textContent.trim()).filter(Boolean).join(' ') }; })";
```

`ui-rects` logs these for each of our own views on screen at once (D118):
the bar, the pane while it is open, the right pane while it is open,
the popup while it is
open (D180), and each launcher shown in the selected row or in the empty
view, each named
(`bar`, `pane`, `notices`, `popup`, `launcher`) and its
elements placed in the
window's coordinates, the view's place from the layout added to each
element's rectangle. It logs one `ui-rects` event, with the label, once
every view asked has answered. A view that isn't on screen (the closed
pane, a launcher in a row not shown) isn't asked, so it lists nothing.
Nor is a view whose page hasn't said it is ready: wry keeps a script
sent before a view's page commits and runs it then, but drops its callback,
so such a view would never answer. With no view to ask, the event is
logged at once, with no items. Terminals hold no such elements, and
aren't asked. The callbacks are wry's, which may come from any thread, so
the answers are gathered behind a lock.

```rust
#[cfg(feature = "test-hooks")]
fn log_ui_rects(browser: &mut Browser, label: String) {
    use std::sync::{Arc, Mutex};
    let (w, h) = size(&browser.window);
    let a = browser.ui.layout(w, h);
    let mut asked: Vec<(&'static str, &WebView, Rect)> = Vec::new();
    if browser.bar_ready {
        asked.push(("bar", &browser.bar, a.bar));
    }
    if let Some(r) = a.pane.filter(|_| browser.pane_ready) {
        asked.push(("pane", &browser.pane, r));
    }
    if let Some(r) = a.notices.filter(|_| browser.notices_ready) {
        asked.push(("notices", &browser.notices, r));
    }
    if let Some(r) = a.suggest.filter(|_| browser.suggest_ready) {
        asked.push(("suggest", &browser.suggest, r));
    }
    if let Some(r) = browser.shown_popup(&a).filter(|_| browser.popup_ready) {
        asked.push(("popup", &browser.popup, r));
    }
    let (shown, empty) = (browser.ui.rows.shown(), EMPTY.to_string());
    let places = shown.iter().zip(a.pages.iter().copied()).chain(shown.is_empty().then_some((&empty, a.area)));
    for (id, r) in places {
        if let Some(Running::Launcher(l)) = browser.running.get(id.as_str()) {
            if l.ready {
                asked.push(("launcher", &l.view, r));
            }
        }
    }
    if asked.is_empty() {
        testlog::event!("ui-rects", { "label": label, "items": [] });
        return;
    }
    let answers = Arc::new(Mutex::new((asked.len(), Vec::<serde_json::Value>::new())));
    for (name, view, place) in asked {
        let (answers, label) = (answers.clone(), label.clone());
        let _ = view.evaluate_script_with_callback(RECTS, move |json| {
            let items: Vec<serde_json::Value> = serde_json::from_str(&json).unwrap_or_default();
            let Ok(mut answers) = answers.lock() else { return };
            for mut item in items {
                if let Some([x, y, ..]) = item.get_mut("rect").and_then(|r| r.as_array_mut()).map(Vec::as_mut_slice) {
                    *x = serde_json::json!(x.as_f64().unwrap_or(0.0) + place.x as f64);
                    *y = serde_json::json!(y.as_f64().unwrap_or(0.0) + place.y as f64);
                }
                item["view"] = serde_json::json!(name);
                answers.1.push(item);
            }
            answers.0 -= 1;
            if answers.0 == 0 {
                testlog::event!("ui-rects", { "label": label, "items": answers.1 });
            }
        });
    }
}
```

`focus-probe` logs where the keyboard is (D176): `keyboard` names the one
view the platform says has it (`wrapper::has_keyboard`), by its page's id,
or `bar` or `pane`, or `error <id>` for an error page (D141), or `card
<place>` for a placeholder card (S4; never asked, as it has nothing to
say), or is null when none of ours has it. `views` holds what each view's page says of
itself, asked with a script of the browser's own (`FOCUS`): whether its
document has the focus (`document.hasFocus()`, which is what WebKit draws
a page's caret by), and for a terminal whether xterm.js has the keyboard
(`term`, its `focus` class) and how its block caret is drawn (`block`
solid, `outline` hollow). As for `ui-rects`, only a view whose page can
answer is asked: the bar and the pane once ready, a launcher once ready,
a terminal or a table's grid once its page is ready, and a web page or an error page once
it has an address committed; the event is logged once every view asked
has answered.

```rust
#[cfg(feature = "test-hooks")]
const FOCUS: &str = "(() => { const x = document.querySelector('.xterm'); \
    return { document: document.hasFocus(), term: x ? x.classList.contains('focus') : null, \
             block: !!document.querySelector('.xterm-cursor-block'), \
             outline: !!document.querySelector('.xterm-cursor-outline') }; })()";
```

```rust
#[cfg(feature = "test-hooks")]
fn log_focus_probe(browser: &Browser, label: String) {
    use std::sync::{Arc, Mutex};
    let mut views: Vec<(String, &WebView, bool)> = Vec::new();
    views.push(("bar".to_string(), &browser.bar, browser.bar_ready));
    views.push(("pane".to_string(), &browser.pane, browser.pane_ready));
    for (i, card) in browser.cards.iter().enumerate() {
        views.push((format!("card {i}"), &card.view, false));
    }
    for (id, running) in &browser.running {
        let ready = match running {
            Running::Page(p) => !wrapper::current_url(&p.view).is_empty(),
            Running::Markdown(m) => !wrapper::current_url(m.main()).is_empty(),
            Running::Source(s) => !wrapper::current_url(&s.view).is_empty(),
            Running::Table(t) => t.pending.is_none(),
            Running::Launcher(l) => l.ready,
            Running::Terminal(t) => t.session.is_ready(),
        };
        views.push((id.clone(), running.view(), ready));
    }
    for (slot, error) in &browser.refusals {
        let ready = !wrapper::current_url(&error.view).is_empty();
        views.push((format!("error {slot}"), &error.view, ready));
    }
    let keyboard = views.iter().find(|(_, v, _)| wrapper::has_keyboard(v)).map(|(n, _, _)| n.clone());
    let asked: Vec<(String, &WebView)> = views.into_iter().filter(|(_, _, r)| *r).map(|(n, v, _)| (n, v)).collect();
    if asked.is_empty() {
        testlog::event!("focus-probe", { "label": label, "keyboard": keyboard, "views": {} });
        return;
    }
    let answers = Arc::new(Mutex::new((asked.len(), serde_json::Map::new())));
    for (name, view) in asked {
        let (answers, label, keyboard) = (answers.clone(), label.clone(), keyboard.clone());
        let _ = view.evaluate_script_with_callback(FOCUS, move |json| {
            let answer: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
            let Ok(mut answers) = answers.lock() else { return };
            answers.1.insert(name.clone(), answer);
            answers.0 -= 1;
            if answers.0 == 0 {
                testlog::event!("focus-probe", { "label": label, "keyboard": keyboard, "views": answers.1 });
            }
        });
    }
}
```

`grid-hold`, with a table's entry, arms that table's reader's pause
(`grid::Reader::hold`, `grid.md`, "The reader"): its next stop check
waits, and logs `grid-held` with the entry as it starts to, until
`grid-release` with the same entry, a cancel or the page's closing
lets it go. Each logs itself with the entry and whether it named a
table.

`grid-key` dispatches a keydown on the focused table's filter field,
with the `key`, `keyCode` and `isComposing` (`composing`) given, as an
input method's would come, and logs `grid-key` with what the event
held once dispatched (`result`), so a scenario can see Enter ignored
while composing. A person's keys come through `xdotool`; no input
method runs in the test display.

`grid` logs what the focused table's grid shows (W6), read by a script of
the browser's own (`GRID`), not the grid page's: the bar's cell name,
the filter field's text (`filter`) and rectangle (`filter_rect`, in the
window's coordinates, for the tests to click), the bar's message
(`note`) and whether it is shown whole (`note_whole`: nothing of it cut
or scrolled out of its box), its box (`note_box`: its height, its
maximum height, its line height, its overflow, its Tab index, how far
it is scrolled, where its text starts, and where the field starts), the
texts in it isolated for direction (`note_isolated`: each element in it
but a button whose computed `unicode-bidi` is `isolate`), its buttons' labels
(`note_buttons`) and rectangles (`note_button_rects`), the saved
queries' list (`suggest`: whether it is open, the field's `role`,
`aria-expanded` and `aria-activedescendant`, and each option's id,
text, whether it fits, its reason, `aria-selected`, and the rectangles
of its text and its ×), the grid's top (`grid_top`), and whether it says a
sort or filter is running (`busy`); the
count's status; whether the grid shows its
error page, and that page's heading, file and message; how many elements
in the grid's drawing area are none of the page's own (`strays`: each the
page draws carries `data-mako`, so markup in a cell's text, if it were
ever read as markup, would show here); and each element the page draws
that is on screen (in the pane, and the box `#full` beside it), by its `data-mako` (`cell`, `error-row`,
`row-number`, `letter`; a column's header, `name`, and in it its
`sort-button`, `name-text` and `sort-mark`; the strip that holds the
headers, `heads` and `strip`; and `full`, the box showing the selected
cell's whole value), with its row and column, its text, whether it is
marked cut, selected or banded (`band`: in the selected cell's row or
column), its `aria-sort` (a header's), `aria-label` (a header's button)
and `aria-hidden` (`hidden`), its `role`, its `aria-colindex` and
`aria-colspan` (`colindex`, `colspan`) and the `aria-rowindex` of the row
it is in (`rowindex`), how often the page has
measured it (`measures`: the box's `data-measures`, which a test-hooks
build's setup script keeps, `wrapper/mod.md`, `table_test_hooks`), how many growths it
has finished (`grown`: `data-grown`) and whether one is running
(`growing`), whether it has the focus, its sizes
(`size`: `[scrollWidth, scrollHeight, clientWidth, clientHeight,
scrollTop]`, so a test sees the box scroll), its computed background,
text colour and box shadow (`look`: `background`, `color`, `shadow`), so
a test can compare a row number's highlight with a column letter's, and
its rectangle as `[x, y, width, height]` in
the window's coordinates (the view's place added, as it is to every
rectangle the probe gives), for the tests to click;
whether the page asks for reduced motion (`reduced`); the status
region's text, which a screen reader reads for the selected
cell (`said`), how often the page has measured the box, shown or not
(`boxMeasures`), and how many changes to it a mutation observer has seen
since the first probe of the page installed it (`saidChanges`), so a
test can tell it isn't set again with the same text; the length of the text selected in the page (`chosen`);
the width of a `0` in the box's font (`ch`, measured in a span added to
the page and removed at once), so a test can hold the box's width to the
page's measure of characters;
the pane's size (`view`: `[width, height]`), so a test can tell the box
stays in it;
the grid's tree for assistive technology (`aria`: the pane's `role`,
`aria-rowcount` and `aria-colcount`, and each of its rows shown, with
its role, its `aria-rowindex` and its cells' roles and `aria-colindex`es
in order, `role:index`);
and, for where the keyboard is in the page, the focused element
(`active`: its `data-mako`, else its id or tag) and whether the document
has the focus (`document`), so a focus on a header the strip doesn't show
is still seen.
Every column's header is in the page, in a strip that clips them, so a
header counts as on screen only where the strip shows it.
It logs `grid` with the label, or with `grid` null when the focused page
isn't a table whose page is ready.

```rust
#[cfg(feature = "test-hooks")]
const GRID: &str = "(() => { const q = (s) => document.querySelector(s); \
    const t = (s) => (q(s) ? q(s).textContent : null); const pane = q('#pane'); \
    const box = pane ? pane.getBoundingClientRect() : null; const heads = q('#heads'); \
    const inside = (r, b) => r.width > 0 && r.height > 0 && r.right > b.left && r.left < b.right && r.bottom > b.top && r.top < b.bottom; \
    const items = [...document.querySelectorAll('#pane [data-mako], #full')].filter((el) => { \
        const r = el.getBoundingClientRect(); \
        return inside(r, box) && (el === heads || !heads.contains(el) || inside(r, heads.getBoundingClientRect())); }) \
      .map((el) => { const r = el.getBoundingClientRect(); \
        return { mako: el.dataset.mako, row: el.dataset.row === undefined ? null : Number(el.dataset.row), \
                 col: el.dataset.col === undefined ? null : Number(el.dataset.col), text: el.textContent, \
                 cut: el.classList.contains('cut'), selected: el.classList.contains('selected'), \
                 band: el.classList.contains('band'), \
                 size: [el.scrollWidth, el.scrollHeight, el.clientWidth, el.clientHeight, el.scrollTop], \
                 hidden: el.getAttribute('aria-hidden'), role: el.getAttribute('role'), \
                 colindex: el.getAttribute('aria-colindex'), colspan: el.getAttribute('aria-colspan'), \
                 rowindex: el.closest('[role=row]') ? el.closest('[role=row]').getAttribute('aria-rowindex') : null, \
                 measures: el.dataset.measures === undefined ? null : Number(el.dataset.measures), \
                 grown: el.dataset.grown === undefined ? null : Number(el.dataset.grown), \
                 growing: el.classList.contains('grow'), \
                 sort: el.getAttribute('aria-sort'), label: el.getAttribute('aria-label'), \
                 focused: document.activeElement === el, \
                 look: (({ backgroundColor, color, boxShadow }) => ({ background: backgroundColor, color, shadow: boxShadow }))(getComputedStyle(el)), \
                 rect: [r.x, r.y, r.width, r.height] }; }); \
    return { active: document.activeElement ? (document.activeElement.dataset.mako || document.activeElement.id || document.activeElement.tagName) : null, \
             document: document.hasFocus(), name: t('#name'), filter: q('#filter') ? q('#filter').value : null, \
             filter_rect: q('#filter') ? (({ x, y, width, height }) => [x, y, width, height])(q('#filter').getBoundingClientRect()) : null, \
             note: t('#note'), note_whole: q('#note') ? q('#note').scrollWidth <= q('#note').clientWidth && q('#note').scrollHeight <= q('#note').clientHeight : null, \
             note_box: q('#note') ? { height: q('#note').getBoundingClientRect().height, max: parseFloat(getComputedStyle(q('#note')).maxHeight), \
                                      line: parseFloat(getComputedStyle(q('#note')).lineHeight), overflow: getComputedStyle(q('#note')).overflowY, \
                                      tab: q('#note').getAttribute('tabindex'), scroll: q('#note').scrollTop, left: q('#note').textContent ? Math.round(q('#note').getBoundingClientRect().left + parseFloat(getComputedStyle(q('#note')).paddingLeft)) : null, \
                                      field: q('#filter') ? Math.round(q('#filter').getBoundingClientRect().left) : null } : null, \
             grid_top: q('#grid') ? q('#grid').getBoundingClientRect().top : null, \
             note_buttons: [...document.querySelectorAll('#note button')].map((b) => b.textContent), \
             note_isolated: [...document.querySelectorAll('#note *')].filter((el) => el.tagName !== 'BUTTON' && getComputedStyle(el).unicodeBidi === 'isolate').map((el) => el.textContent), \
             note_button_rects: [...document.querySelectorAll('#note button')].map((b) => (({ x, y, width, height }) => [x, y, width, height])(b.getBoundingClientRect())), \
             suggest: q('#suggest') ? { open: !q('#suggest').hidden, expanded: q('#filter').getAttribute('aria-expanded'), \
                 activedescendant: q('#filter').getAttribute('aria-activedescendant'), role: q('#filter').getAttribute('role'), \
                 items: [...document.querySelectorAll('#suggest [role=option]')].map((li) => ({ id: li.id, \
                   text: li.querySelector('.q-text').textContent, fits: !li.classList.contains('unfit'), \
                   reason: li.querySelector('.q-why') ? li.querySelector('.q-why').textContent : null, \
                   selected: li.getAttribute('aria-selected'), \
                   rect: (({ x, y, width, height }) => [x, y, width, height])(li.querySelector('.q-text').getBoundingClientRect()), \
                   forget: (({ x, y, width, height }) => [x, y, width, height])(li.querySelector('.forget').getBoundingClientRect()) })) } : null, \
             busy: t('#busy'), status: t('#status'), \
             failed: !!q('#failed') && !q('#failed').hidden, heading: t('#failed-heading'), \
             file: t('#failed-file'), message: t('#failed-message'), \
             ways: [...document.querySelectorAll('#failed-ways button')].map((b) => ({ text: b.textContent, mako: b.dataset.mako, \
                 focused: document.activeElement === b, rect: (({ x, y, width, height }) => [x, y, width, height])(b.getBoundingClientRect()) })), \
             said: t('#said'), reduced: matchMedia('(prefers-reduced-motion: reduce)').matches, boxMeasures: q('#full') ? Number(q('#full').dataset.measures) : null, saidChanges: (() => { const s = q('#said'); if (!s) return null; \
                 if (!s.makoCount) { s.makoCount = { n: 0 }; new MutationObserver((m) => { s.makoCount.n += m.length; }) \
                 .observe(s, { childList: true, characterData: true, subtree: true }); } return s.makoCount.n; })(), chosen: String(getSelection()).length, \
             ch: q('#full') ? (() => { const s = document.createElement('span'); const f = getComputedStyle(q('#full')); \
                 for (const k of ['fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'fontStretch']) s.style[k] = f[k]; \
                 s.style.position = 'absolute'; s.style.whiteSpace = 'pre'; s.textContent = '0'.repeat(100); document.body.appendChild(s); \
                 const w = s.getBoundingClientRect().width / 100; s.remove(); return w; })() : null, view: pane ? [pane.clientWidth, pane.clientHeight] : null, \
             strays: pane ? pane.querySelectorAll(':not([data-mako])').length : null, \
             aria: pane ? { role: pane.getAttribute('role'), rowcount: pane.getAttribute('aria-rowcount'), colcount: pane.getAttribute('aria-colcount'), \
                 rows: [...pane.children].filter((r) => !r.hidden).map((r) => ({ role: r.getAttribute('role'), index: r.getAttribute('aria-rowindex'), \
                   cells: [...r.querySelectorAll('[role]')].filter((c) => !c.hidden).map((c) => `${c.getAttribute('role')}:${c.getAttribute('aria-colindex')}`) })) } : null, \
             items }; })()";

#[cfg(feature = "test-hooks")]
fn grid_key(browser: &mut Browser, message: &serde_json::Value) {
    let label = message.get("label").and_then(|l| l.as_str()).unwrap_or("").to_string();
    let init = serde_json::json!({
        "key": message.get("key").and_then(|k| k.as_str()).unwrap_or(""),
        "keyCode": message.get("keyCode").and_then(|k| k.as_u64()).unwrap_or(0),
        "isComposing": message.get("composing").and_then(|c| c.as_bool()).unwrap_or(false),
        "bubbles": true,
        "cancelable": true,
    });
    let Some(Running::Table(t)) = browser.focused().and_then(|id| browser.running.get(&id)) else {
        testlog::event!("grid-key", { "label": label, "sent": false });
        return;
    };
    let script = format!(
        "(() => {{ const f = document.getElementById('filter'); if (!f) return null; \
         const e = new KeyboardEvent('keydown', {init}); const sent = f.dispatchEvent(e); \
         return {{ sent, keyCode: e.keyCode, composing: e.isComposing }}; }})()"
    );
    let _ = t.view.evaluate_script_with_callback(&script, move |done| {
        testlog::event!("grid-key", { "label": label, "sent": true, "result": done });
    });
}

#[cfg(feature = "test-hooks")]
fn grid_post(browser: &mut Browser, message: &serde_json::Value) {
    let Some(Running::Table(t)) = browser.focused().and_then(|id| browser.running.get(&id)) else {
        testlog::event!("grid-post", { "sent": false });
        return;
    };
    let body = serde_json::to_string(&message.get("message").cloned().unwrap_or_default()).unwrap_or_default();
    let script = format!("window.ipc.postMessage(JSON.stringify({body}));");
    let _ = t.view.evaluate_script(&script);
    testlog::event!("grid-post", { "sent": true });
}

#[cfg(feature = "test-hooks")]
fn log_grid(browser: &mut Browser, label: String) {
    let (w, h) = size(&browser.window);
    let a = browser.ui.layout(w, h);
    let shown = browser.ui.rows.shown();
    let found = browser.focused().and_then(|id| {
        let place = shown.iter().position(|s| *s == id).and_then(|i| a.pages.get(i).copied())?;
        match browser.running.get(&id) {
            Some(Running::Table(t)) if t.pending.is_none() => Some((id, &t.view, place)),
            _ => None,
        }
    });
    let Some((id, view, place)) = found else {
        testlog::event!("grid", { "label": label, "grid": null });
        return;
    };
    let _ = view.evaluate_script_with_callback(GRID, move |json| {
        let mut grid: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
        let mut rects: Vec<&mut serde_json::Value> = Vec::new();
        if let Some(map) = grid.as_object_mut() {
            for (key, value) in map.iter_mut() {
                match (key.as_str(), value) {
                    ("filter_rect", rect) => rects.push(rect),
                    ("items" | "ways", serde_json::Value::Array(items)) => rects.extend(items.iter_mut().filter_map(|i| i.get_mut("rect"))),
                    ("note_button_rects", serde_json::Value::Array(list)) => rects.extend(list.iter_mut()),
                    ("suggest", serde_json::Value::Object(suggest)) => {
                        if let Some(serde_json::Value::Array(items)) = suggest.get_mut("items") {
                            for item in items.iter_mut().filter_map(|i| i.as_object_mut()) {
                                rects.extend(item.iter_mut().filter(|(k, _)| *k == "rect" || *k == "forget").map(|(_, v)| v));
                            }
                        }
                    }
                    _ => {}
                }
            }
        }
        for rect in rects {
            if let Some([x, y, ..]) = rect.as_array_mut().map(Vec::as_mut_slice) {
                *x = serde_json::json!(x.as_f64().unwrap_or(0.0) + place.x as f64);
                *y = serde_json::json!(y.as_f64().unwrap_or(0.0) + place.y as f64);
            }
        }
        testlog::event!("grid", { "label": label, "entry": id, "grid": grid });
    });
}
```

The terminal targets act on the focused terminal, and do nothing when the
focused page isn't a terminal:

- `paste`: text pasted into it, as a real paste event in its page, so the
  page's own paste handling runs. The text is a string, or an array of
  UTF-16 code units, which the page makes into its string: that way a test
  can paste what no Rust string can hold, such as a lone surrogate (half
  of a pair with no other half), which a JavaScript string can.
- `type`: keystrokes, sent through its page as the page sends typed input.
- `screen`: logs its text, as the page reports it.
- `web-file-link`: a web page's `file:` link report for the focused
  page, as if its script had sent it, with the `url`, `origin` and
  `page` given and how it was clicked (`how`, as the report writes it,
  `p` by default), read by the report's own reader
  (`wrapper::web_file_link`): so a test can send one whose origin isn't
  the page's, whose address isn't `file:`, or with a modifier no key
  gives here (⌘, which WebKitGTK never reports), which a real page
  can't.
- `open-link`: the address given, sent by the terminal's page as its
  `open-link` message, as a Ctrl-click on a link would send it: so a
  test can ask a second question while the mouse is held on the first
  one's Open, which no real pointer can.
- `terminal-options`: logs xterm.js's font family and size, and its
  columns and rows (`terminal-options`), as the page's test hook reads
  them (`assets/terminal/test-hooks.js`): the font the settings gave
  it, as xterm.js holds it.

`drive_terminal` takes the text as a JavaScript expression, made by the
step (`run_script_step`): a string as its JSON, which is a JavaScript
string literal, or the code units as a call that builds the string.

```rust
#[cfg(feature = "test-hooks")]
fn drive_terminal(browser: &Browser, target: &str, text: &str) {
    let Some(id) = browser.focused() else { return };
    let Some(Running::Terminal(t)) = browser.running.get(&id) else { return };
    match target {
        "paste" => {
            let _ = t.view.evaluate_script(&format!(
                "(() => {{ const dt = new DataTransfer(); dt.setData('text/plain', {text}); \
                 document.querySelector('.xterm-helper-textarea').dispatchEvent(\
                 new ClipboardEvent('paste', {{ clipboardData: dt, bubbles: true, cancelable: true }})); }})();"
            ));
        }
        "type" => {
            let _ = t.view.evaluate_script(&format!(
                "window.ipc.postMessage(JSON.stringify({{ type: 'input', data: {text} }}));"
            ));
        }
        "open-link" => {
            let _ = t.view.evaluate_script(&format!(
                "window.ipc.postMessage(JSON.stringify({{ type: 'open-link', url: {text} }}));"
            ));
        }
        "terminal-options" => {
            let _ = t.view.evaluate_script_with_callback("JSON.stringify(window.mako.options())", move |json| {
                let text: String = serde_json::from_str(&json).unwrap_or_default();
                let options: serde_json::Value = serde_json::from_str(&text).unwrap_or_default();
                testlog::event!("terminal-options", { "entry": id, "options": options });
            });
        }
        _ => {
            let _ = t.view.evaluate_script_with_callback("window.mako.screen()", move |screen| {
                let text: String = serde_json::from_str(&screen).unwrap_or(screen);
                testlog::event!("screen", { "entry": id, "text": text });
            });
        }
    }
}
```

### The test shell

When `MAKO_TEST_SHELL` names a program, every terminal runs it instead of the
user's shell, split on spaces into its arguments. Without the hook, every
terminal runs the user's shell.

```rust
fn test_shell() -> Option<String> {
    #[cfg(feature = "test-hooks")]
    return std::env::var("MAKO_TEST_SHELL").ok();
    #[cfg(not(feature = "test-hooks"))]
    return None;
}
```

### Test checks

When `MAKO_TEST_LIFECYCLE` is a comma-separated list of names, a test check
is registered with the lifecycle triggers for each name, in the list's
order. Each time one runs it logs `lifecycle` with the trigger and its
name, so the order of the log is the order the checks ran. Unset or empty,
no check is registered. A plain build reads nothing and registers nothing,
and the same loop runs over no names.

```rust
fn register_test_checks(lifecycle: &mut Lifecycle<Browser>) {
    #[cfg(feature = "test-hooks")]
    let names = std::env::var("MAKO_TEST_LIFECYCLE").unwrap_or_default();
    #[cfg(not(feature = "test-hooks"))]
    let names = String::new();
    for name in names.split(',').filter(|n| !n.is_empty()).map(str::to_string) {
        lifecycle.register(move |_: &mut Browser, trigger: Trigger| {
            testlog::event!("lifecycle", { "trigger": trigger.name(), "check": name });
        });
    }
}
```

### Our views' navigation

When `MAKO_TEST_CHROME_NAV` names a URL, `chrome_nav` tells one of our own
views (the bar, the pane, a launcher, or a terminal as it is built) to load
it, which the view must refuse (D7), so the tests can check that each
refuses to leave its page. Without the hook, nothing is loaded.

The bar, the pane, the Settings window's page, the
popup, the right pane and a launcher are told once their page has said it is ready (`ready_once`), the first time it does, which also records that it is.
Told before, the view would start the refused load in place of its own
page's, which then never loads: the view would refuse and stay blank, and
the launcher's button would never show. Being ready matters to the test
hooks for one more reason: wry drops the answer to a script sent before a
view's page has committed (`ui-rects`, under "Live steps"). Only the test
hooks read whether a page has said it is ready, so the record and
`ready_once` are in a test-hooks build only (D59), and a plain build's
views are told nothing when their pages are ready.

```rust
#[cfg(feature = "test-hooks")]
fn ready_once(ready: &mut bool, view: &WebView) {
    if !*ready {
        *ready = true;
        chrome_nav(view);
    }
}
```

```rust
fn chrome_nav(view: &WebView) {
    #[cfg(feature = "test-hooks")]
    if let Ok(url) = std::env::var("MAKO_TEST_CHROME_NAV") {
        let _ = wrapper::load_url(view, &url);
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = view;
}
```

### Fake capture devices

When `MAKO_TEST_MOCK_CAPTURE` is `1`, each content view is given the
engine's fake camera and microphone as it is built
(`wrapper::mock_capture`; only on Linux), so the tests can check that a
page asking for a device that exists is refused, rather than failing for
want of one. Without the hook, content views get no fake devices.

```rust
fn mock_capture(view: &WebView) {
    #[cfg(feature = "test-hooks")]
    if std::env::var("MAKO_TEST_MOCK_CAPTURE").as_deref() == Ok("1") {
        wrapper::mock_capture(view);
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = view;
}
```

### An untrusted store's end

`watch_store` logs, in a test-hooks build, an untrusted page's own store
as its view is made (`untrusted-store`, with the page and the store's
number in the run) and again when the engine has freed it
(`untrusted-store-freed`, with the same number), so the tests can see that
a closed row's or a flipped page's cookies are gone with their store, not
only out of sight (D167). The platform watches the store
(`wrapper::on_store_freed`); on macOS it watches nothing, and the view's
own end is logged instead (`view-freed`, `macos.md`), the store being the
view's configuration's. A plain build watches nothing.

```rust
fn watch_store(view: &WebView, id: &str) {
    #[cfg(feature = "test-hooks")]
    {
        use std::sync::atomic::{AtomicU64, Ordering};
        static NEXT: AtomicU64 = AtomicU64::new(1);
        let store = NEXT.fetch_add(1, Ordering::Relaxed);
        testlog::event!("untrusted-store", { "entry": id, "store": store });
        wrapper::on_store_freed(view, move || testlog::event!("untrusted-store-freed", { "store": store }));
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = (view, id);
}
```

### The cookie probe

When `MAKO_TEST_COOKIE_PROBE` names a URL, each finished page load logs the
names of the cookies the page's view, the bar and the pane would send to it.
The bar must never see a page's cookies (D28), and this lets the tests check
that it doesn't. Without the hook, nothing is probed.

```rust
fn probe_cookies(browser: &Browser, id: &str) {
    #[cfg(feature = "test-hooks")]
    if let (Ok(url), Some(running)) = (std::env::var("MAKO_TEST_COOKIE_PROBE"), browser.running.get(id)) {
        let names = |v: &WebView| -> Vec<String> {
            v.cookies_for_url(&url).map(|c| c.iter().map(|c| c.name().to_string()).collect()).unwrap_or_default()
        };
        testlog::event!(
            "cookie-probe",
            { "content": names(running.view()), "chrome": names(&browser.bar), "pane": names(&browser.pane) },
        );
    }
    #[cfg(not(feature = "test-hooks"))]
    let _ = (browser, id);
}
```
