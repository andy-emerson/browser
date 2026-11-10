# Main: the window, the views and the event loop

This is the main part of the browser (`WHAT.md`, "The four parts"): the
event loop that connects the user's actions, the UI and the viewers, the
same on every platform.

This is the browser program itself. It opens the window, builds the web
views, and runs tao's event loop, which every click, message and shell
output passes through.

Most decisions are made elsewhere. The navigator (`untitled::ui::Navigator`)
holds the rows, which row is selected and which of its pages has the focus;
this file turns that into views. A page gets a view when the user first
selects its row, or makes it with New: a content view for a web page, or a
terminal view with its own shell. The selected row's pages are placed beside
the menu pane; every other view is moved out of sight and keeps running
(D30). The request policy, the address display, the layout and the paste
check are likewise decided in the UI and the viewer (`ui.md`, `viewer.md`);
this file calls them and acts on the answer.

The document reads in this order:

- **`main`**, the whole program in a few steps: start, then the event loop;
- the **events** the loop receives, and the **state** it works on: the
  `Browser`, with a **running view** for each page that has one;
- **starting** the browser, and **the event loop**, which passes each event
  to its handler;
- **handling** messages from the bar, the pane and the pages' views;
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

The rest of the browser comes from the library crate, `untitled`.

```rust
use std::cell::RefCell;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::rc::Rc;
#[cfg(feature = "test-hooks")]
use std::time::Instant;

use base64::Engine as _;
use tao::dpi::{LogicalSize, PhysicalSize};
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoop, EventLoopBuilder, EventLoopProxy};
use tao::window::{Window, WindowBuilder};
use wry::WebView;

use untitled::ui::{ChromeMessage, ChromeState, PaneMessage, PanePage, PaneRow, PaneState, TerminalMessage};
use untitled::ui::{Content, Rect};
use untitled::ui::ViewNavigator;
use untitled::viewer::{Ended, Pty};
use untitled::ui::{Kind, Side, Typed};
use untitled::{ui, viewer};
```

## The program

`main` catches termination signals, builds the event loop, opens the
window, launches the browser in it, starts the test hooks, and then runs
the loop until the browser ends.

Termination signals (SIGTERM, SIGINT, SIGHUP) are caught first of all
(`wrapper::catch_termination`), so that from the first line of `main` a
signal no longer ends the process outright. (One that arrives before
`main`, while the program is still being loaded, still does.) As soon as
the loop's proxy exists, a signal is made to send `AppEvent::Quit` through
it (`Termination::on`), with no timer or polling (see `wrapper/linux.md`).
A signal that came before that, or comes during the rest of startup (while
the content rules compile, say), is not lost. A signal whose GLib source is
ready before the content rules' wait finishes iterating the main context
has its `Quit` sent there, and it waits in the loop's queue. Otherwise its
source waits until the loop iterates the main context, which dispatches it
and sends `Quit`. Either way the loop handles it in its turn, once startup
is done. Startup then finishes as usual, so quitting saves whatever there
is to save by then and exits with status 0, as at any other time; nothing
is quit half-built.

The browser uses no timer: everything it does is driven by an event, so the
loop sleeps until the next one (`ControlFlow::Wait`). Only the test hooks
work on a clock, and each pass of the loop first gives them their turn
(`Hooks::pass`), which says how the loop is to wait. In a plain build that
is always `Wait`. Once a test run's exit time has passed, the hooks have
written the navigator and the loop ends, without handling the event.
Otherwise the event is handled (`Browser::handle_event`), and the loop ends
if the event ended the browser.

`main` keeps its own handles to the window and the proxy, and gives the
browser clones. The loop never returns, so these handles are never dropped:
when the loop ends, tao drops the closure, and the `Browser` in it, before
the process exits, and the window still lives until the process exits,
after the views and shells have gone.

```rust
fn main() {
    let termination = wrapper::catch_termination();
    let event_loop = EventLoopBuilder::<AppEvent>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    let quit = proxy.clone();
    termination.on(move || {
        let _ = quit.send_event(AppEvent::Quit);
    });
    let window = open_window(&event_loop);
    let mut browser = Browser::launch(window.clone(), proxy.clone());
    let mut hooks = Hooks::start(&mut browser);
    event_loop.run(move |event, _target, control_flow| {
        *control_flow = hooks.pass(&mut browser);
        if *control_flow == ControlFlow::Exit {
            return;
        }
        if browser.handle_event(event) {
            *control_flow = ControlFlow::Exit;
        }
    });
}
```

The window opens at 1200 by 800, and can't be made smaller than the
layout's minimum.

```rust
fn open_window(event_loop: &EventLoop<AppEvent>) -> Rc<Window> {
    Rc::new(
        WindowBuilder::new()
            .with_title("Untitled Browser")
            .with_inner_size(LogicalSize::new(1200.0, 800.0))
            .with_min_inner_size(LogicalSize::new(ui::MIN_WIDTH as f64, ui::MIN_HEIGHT as f64))
            .build(event_loop)
            .expect("window"),
    )
}
```

## Events

Everything that happens in a view arrives at the event loop as an
`AppEvent`: views and shells call back on their own terms, and each callback
sends an event through tao's proxy rather than touching the browser's state
itself. Messages from the bar and the pane have already been validated by
the UI (`ui.md`) before they become events.

An event from a page's view or shell carries that view's *key*
(`wrapper::view_key`): the page's id and the view's generation, a number that
is new for every view the browser builds. A page whose view is dropped and
built again (a typed URL over a terminal) gets a new generation, while
events from the old view may still be queued. `Browser::resolve`, below,
drops any event whose key isn't the page's current view, so an event from a
view already dropped never reaches the view that replaced it.

Two more events come from outside the views: `Divider`, sent on every
motion of a drag of the divider, with the pointer's x in the window; and
`Quit`, sent when the operating system asks the browser to end (a
termination signal; see "The program").

```rust
#[derive(Debug)]
pub enum AppEvent {
    Chrome(ChromeMessage),
    Pane(PaneMessage),
    View { key: String, event: ViewEvent },
    Divider(f64),
    Quit,
}
```

What a page's view or shell reports:

- `Terminal`: a validated message from a terminal view's page.
- `Clicked`: the user pressed a mouse button on the view.
- `PageLoad`: a page's load committed (`started`) or finished. For a
  commit, `user` says whether the navigator took it for the commit of a
  navigation the user started (`ViewNavigator::commit`).
- `Refused`: a navigation, pop-up or download was refused; the notice says
  which.
- `LoadBegan`: a page's main frame started loading. Only Linux sends it,
  and it comes before the commit.
- `UrlChanged`: a page's address or history changed, including changes made
  without loading (`history.pushState`, a hash change).
- `Title`: a page's title changed.
- `FullScreen`: a page went full screen or left it, or a key was pressed
  while it was full screen (`wrapper::FullScreen`).
- `PtyOutput`: a shell wrote output.
- `PtyExited`: a shell ended, or couldn't start.

```rust
#[derive(Debug)]
pub enum ViewEvent {
    Terminal(TerminalMessage),
    Clicked,
    PageLoad { started: bool, user: bool, url: String },
    Refused(&'static str),
    LoadBegan,
    UrlChanged,
    Title(String),
    FullScreen(wrapper::FullScreen),
    PtyOutput(Vec<u8>),
    PtyExited(Ended),
}
```

## The browser's state

`Browser` holds everything the event loop works on:

- the window, the platform container the views are placed in, and the
  compiled content rules;
- the event loop proxy, which every view and shell is given to send events;
- `data`, the data folder;
- the bar and pane views, and whether the pane is open;
- the divider between a pair's pages, `ratio`, the split it was dragged to,
  and `split_of`, the pair that split belongs to: the selected row's id
  followed by its shown pages' ids, left first. The split is not part of
  the navigator, and is never saved (D39);
- `rows`, the navigator, and `running`, the running view of each page that
  has one, by page id;
- `full_screen`, the page that is full screen, if one is (D20), and
  `may_full_screen`, the one page that may go full screen now: the shown,
  focused page, kept by `arrange`. It is shared with each page's
  full-screen watch, which asks it when the page requests full screen;
- `pane_notice`, a notice for the pane (a damaged navigator file, or a save
  that failed), kept until the user acts in the pane;
- `last_bar`, the last state sent to the bar, so an unchanged state isn't
  sent again;
- `next_gen`, the generation the next view gets;
- the saving state, described under "Saving the navigator": `saved` (the
  navigator as the file last held it, read at launch or written since, so
  an unchanged navigator is never rewritten), `no_save` (the navigator file
  couldn't be moved aside, so it isn't written over) and
  `save_failure_reported`.

```rust
struct Browser {
    window: Rc<Window>,
    container: wrapper::Container,
    rules: wrapper::ContentRules,
    proxy: EventLoopProxy<AppEvent>,
    data: PathBuf,
    bar: WebView,
    pane: WebView,
    pane_open: bool,
    divider: wrapper::Divider,
    ratio: f64,
    split_of: Vec<String>,
    rows: ui::Navigator,
    running: HashMap<String, Running>,
    full_screen: Option<String>,
    may_full_screen: Rc<RefCell<Option<String>>>,
    pane_notice: String,
    last_bar: String,
    next_gen: u64,
    saved: Option<String>,
    no_save: bool,
    save_failure_reported: bool,
}
```

### Running views

A page's running view is either a web page's or a terminal's.

```rust
enum Running {
    Page(PageView),
    Terminal(TerminalView),
}
```

Most of the browser doesn't care which kind a view is: routing an event
needs its generation (see "Events"), placing it needs its web view, and
focusing it needs both kinds handled alike. `focus` gives the view the
keyboard; a terminal's page is also told to focus the terminal inside it,
since the page having the keyboard doesn't put it in the terminal.

```rust
impl Running {
    fn gen(&self) -> u64 {
        match self {
            Running::Page(p) => p.gen,
            Running::Terminal(t) => t.gen,
        }
    }

    fn view(&self) -> &WebView {
        match self {
            Running::Page(p) => &p.view,
            Running::Terminal(t) => &t.view,
        }
    }

    fn focus(&self) {
        let _ = self.view().focus();
        if let Running::Terminal(t) = self {
            t.focus_terminal();
        }
    }
}
```

A web page's running view holds:

- `gen`, the view's generation;
- the web view;
- its `ViewNavigator` (`untitled::ui`), which holds the committed page
  and the mark of a navigation the user started;
- `loading`, whether a load is under way;
- `requested`, set once an address was asked for, so the page isn't an
  empty new page even before anything commits;
- `_watch`, which reports the view's address and history changes for as
  long as it is kept, and `_full_screen`, which reports the page going full
  screen and leaving it (D20).

```rust
struct PageView {
    gen: u64,
    view: WebView,
    nav: Rc<RefCell<ViewNavigator>>,
    loading: bool,
    requested: bool,
    _watch: wrapper::UrlWatch,
    _full_screen: wrapper::FullScreenWatch,
}
```

`shown_url` is the address the bar shows for the page: the committed page,
or the engine's current URL when that has the same origin as the committed
one, which is a page changing its own address with `history.pushState`. The
engine's URL is not used while a load is under way, so a URL still loading,
or one that was refused, is never shown as if it were the page. Before
anything commits, the engine's URL is shown, except for `about:blank`, which
shows as an empty address.

```rust
impl PageView {
    fn shown_url(&self) -> String {
        let engine = self.view.url().unwrap_or_default();
        let committed = self.nav.borrow().committed().map(str::to_string);
        match committed {
            None => {
                if engine == "about:blank" {
                    String::new()
                } else {
                    engine
                }
            }
            Some(c) => {
                let origin = |u: &str| url::Url::parse(u).ok().map(|u| u.origin());
                if !self.loading && origin(&engine).is_some() && origin(&engine) == origin(&c) {
                    engine
                } else {
                    c
                }
            }
        }
    }
}
```

A terminal's running view holds its generation, the web view, and the
shell. `pty` is `None` if the shell couldn't start; the terminal closes when
the `PtyExited` event sent for that (see "Opening a page's view") arrives.

The terminal's page can't be written to until it has loaded and said it is
ready, so shell output is held in `pending` until then, and `pending` is
`None` once the page is ready. This needs no limit of its own: the shell
pauses once `viewer::MAX_IN_FLIGHT` bytes are unacknowledged by the page, which
bounds what can pile up.

```rust
struct TerminalView {
    gen: u64,
    view: WebView,
    pty: Option<Pty>,
    pending: Option<Vec<u8>>,
}
```

Output reaches the page as base64 text passed to the page's `window.ub.write`;
base64 has no character that could end the script's string, whatever bytes
the shell writes. `focus_terminal` tells the page to give the keyboard to
the terminal inside it.

```rust
impl TerminalView {
    fn write(&self, bytes: &[u8]) {
        let b64 = base64::engine::general_purpose::STANDARD.encode(bytes);
        let _ = self.view.evaluate_script(&format!("window.ub.write('{b64}');"));
    }

    fn focus_terminal(&self) {
        let _ = self.view.evaluate_script("window.ub && window.ub.focus();");
    }
}
```

## Starting the browser

`launch` gets everything the browser needs before it shows anything, in
this order: the container for the views, the data folder with the old
site-data folder deleted, the content rules, and the navigator from its
file. Then it builds the bar, the pane and the divider, which sends each
motion of a drag to the event loop. Generations start at 1.

At launch nothing is selected and nothing runs: the empty view (D54). If
reading the navigator left a notice, the pane opens so that the user sees
it. The views are placed; the bar and the pane are sent their state when
their pages say they are ready.

```rust
impl Browser {
    fn launch(window: Rc<Window>, proxy: EventLoopProxy<AppEvent>) -> Browser {
        let container = wrapper::Container::new(&window);
        let data = data_dir();
        delete_old_site_data(&data);
        let rules = content_rules(&data);
        let saved = SavedNavigator::read(&data);
        let bar = wrapper::build_bar(&container, proxy.clone()).expect("navigation bar");
        let pane = wrapper::build_pane(&container, proxy.clone()).expect("menu pane");
        let drag = proxy.clone();
        let divider = container.add_divider(move |x| {
            let _ = drag.send_event(AppEvent::Divider(x));
        });
        let mut browser = Browser {
            window,
            container,
            rules,
            proxy,
            data,
            bar,
            pane,
            pane_open: !saved.notice.is_empty(),
            divider,
            ratio: 0.5,
            split_of: Vec::new(),
            rows: saved.rows,
            running: HashMap::new(),
            full_screen: None,
            may_full_screen: Rc::default(),
            pane_notice: saved.notice,
            last_bar: String::new(),
            next_gen: 1,
            saved: saved.text,
            no_save: saved.no_save,
            save_failure_reported: false,
        };
        browser.arrange();
        browser
    }
}
```

The browser keeps its files (the navigator and the compiled content rules)
in the platform's data folder, under `untitled-browser`, or in the folder
`UB_DATA_DIR` names. The integration tests set it so that each run starts
from a folder of its own. Pages keep nothing there (D46).

```rust
fn data_dir() -> PathBuf {
    if let Ok(dir) = std::env::var("UB_DATA_DIR") {
        return PathBuf::from(dir);
    }
    dirs::data_dir().unwrap_or_else(|| PathBuf::from(".")).join("untitled-browser")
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

```rust
fn content_rules(data: &Path) -> wrapper::ContentRules {
    match wrapper::compile_content_rules(&viewer::rules_json(), &data.join("content-rules")) {
        Ok(rules) => {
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

### Reading the navigator

What reading the navigator's file gives the browser: the navigator; its
text as the navigator would write it, if a file was read, so an unchanged
navigator is never rewritten; a notice for the pane, empty if all went
well; and whether saving is turned off for this run.

```rust
struct SavedNavigator {
    rows: ui::Navigator,
    text: Option<String>,
    notice: String,
    no_save: bool,
}
```

The navigator is read from `navigator.toml` (`ui::Navigator::from_toml`,
which also reads version 1). No file is an empty navigator. A file that
can't be read, or can't be parsed, is damaged.

```rust
impl SavedNavigator {
    fn read(data: &Path) -> SavedNavigator {
        let path = data.join("navigator.toml");
        let read = match std::fs::read_to_string(&path) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok((ui::Navigator::new(), None)),
            Err(e) => Err(e.to_string()),
            Ok(text) => ui::Navigator::from_toml(&text)
                .map(|rows| {
                    let saved = rows.to_toml();
                    (rows, Some(saved))
                })
                .map_err(|damaged| damaged.0),
        };
        match read {
            Ok((rows, text)) => SavedNavigator { rows, text, notice: String::new(), no_save: false },
            Err(why) => SavedNavigator::damaged(data, &path, &why),
        }
    }
}
```

A damaged file is kept aside, not lost (D31): it is renamed with a
timestamp, the navigator starts empty, and the pane says so. If it can't
even be moved aside, the navigator is never saved this run, so the file is
never written over.

```rust
impl SavedNavigator {
    fn damaged(data: &Path, path: &Path, why: &str) -> SavedNavigator {
        let stamp = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let kept = data.join(format!("navigator.toml.damaged-{stamp}"));
        let kept_name = kept.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
        let (notice, no_save) = match std::fs::rename(path, &kept) {
            Ok(()) => (
                format!(
                    "Your saved navigator couldn't be read ({why}). It was kept as {kept_name}, and the navigator starts empty."
                ),
                false,
            ),
            Err(e) => (
                format!(
                    "Your saved navigator couldn't be read ({why}) or moved aside ({e}). \
                     The navigator starts empty, and changes won't be saved until the browser restarts."
                ),
                true,
            ),
        };
        testlog::event!("navigator-damaged", { "kept": kept, "saving": !no_save });
        SavedNavigator { rows: ui::Navigator::new(), text: None, notice, no_save }
    }
}
```

## The event loop

`handle_event` passes each event to its handler, and says whether the
browser ends:

- Closing the window writes the navigator, including any change a page made
  that no save has written yet, and ends the browser.
- `Quit` does the same: so a termination signal saves the navigator and
  ends the browser with status 0, as closing the window does.
- A resize rearranges the views (`resized`).
- Messages from the bar and the pane go to their handlers, and a motion
  of the divider to `drag_divider`.
- An event from a page's view or shell is resolved by its key, and
  dropped if stale.

```rust
impl Browser {
    fn handle_event(&mut self, event: Event<'_, AppEvent>) -> bool {
        match event {
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => {
                self.save();
                return true;
            }
            Event::WindowEvent { event: WindowEvent::Resized(physical), .. } => self.resized(physical),
            Event::UserEvent(AppEvent::Quit) => {
                self.save();
                testlog::event!("quit", {});
                return true;
            }
            Event::UserEvent(AppEvent::Chrome(message)) => self.handle_chrome(message),
            Event::UserEvent(AppEvent::Pane(message)) => self.handle_pane(message),
            Event::UserEvent(AppEvent::Divider(x)) => self.drag_divider(x),
            Event::UserEvent(AppEvent::View { key, event }) => {
                if let Some(id) = self.resolve(&key) {
                    self.handle_view(&id, event);
                }
            }
            _ => {}
        }
        false
    }
}
```

A resize arranges the views for the window's new size. For the tests, it
also logs that size with the bounds the bar and the selected row's left (or
only) view actually got; that is worked out only when logging is on, so a
plain build, where it never is, does none of it.

```rust
impl Browser {
    fn resized(&mut self, physical: PhysicalSize<u32>) {
        self.arrange();
        if testlog::enabled() {
            let logical: LogicalSize<u32> = physical.to_logical(self.window.scale_factor());
            let left = self
                .shown()
                .first()
                .and_then(|id| self.running.get(id))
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

`resolve` turns an event's view key back into a page id, but only if the
view that sent it is still that page's running view: the page has one, and
it has the key's generation. Otherwise the event is stale, and it is logged
and dropped.

```rust
impl Browser {
    fn resolve(&self, key: &str) -> Option<String> {
        let (id, gen) = wrapper::parse_view_key(key)?;
        match self.running.get(id) {
            Some(r) if r.gen() == gen => Some(id.to_string()),
            _ => {
                testlog::event!("stale-event", { "key": key });
                None
            }
        }
    }
}
```

## Messages from the bar

When the bar's page says it is ready, it is sent its state, even if that is
the same as the last one sent. Toggling the pane rearranges the views. An
address typed in the bar goes to `navigate_typed`; back, forward, reload
and stop act on the focused page.

```rust
impl Browser {
    fn handle_chrome(&mut self, message: ChromeMessage) {
        testlog::event!("chrome-message", { "message": format!("{message:?}") });
        match message {
            ChromeMessage::Ready => {
                self.last_bar.clear();
                self.push_bar("");
            }
            ChromeMessage::TogglePane => self.toggle_pane(),
            ChromeMessage::Navigate { input } => self.navigate_typed(&input),
            ChromeMessage::Back => self.go(true),
            ChromeMessage::Forward => self.go(false),
            ChromeMessage::Reload => self.reload(),
            ChromeMessage::Stop => self.stop_load(),
        }
    }
}
```

Opening or closing the pane changes the layout, so the views are arranged
again, and the bar shows the pane's new state. A pane that opens is sent
its state.

```rust
impl Browser {
    fn toggle_pane(&mut self) {
        self.pane_open = !self.pane_open;
        self.arrange();
        self.push_bar("");
        if self.pane_open {
            self.push_pane();
        }
    }
}
```

An address typed in the bar is normalized (`ui::normalize_input`) and
checked first: an address the policy refuses never reaches a page. The
navigator then says which page it goes to (`ui::Navigator::typed`): the
focused page, or with nothing selected a new page in a new row. A web page
that has a view loads it there. Any other page is given a new view by
`apply`, which loads the address the navigator gave it; so a terminal's view
is dropped first, which ends its shell (D42).

```rust
impl Browser {
    fn navigate_typed(&mut self, input: &str) {
        let Some(url) = ui::normalize_input(input) else {
            self.push_bar("Not an address. Type a web address, such as example.com");
            return;
        };
        if self.refused_for_user(None, &url) {
            return;
        }
        let (Typed::Navigated { page } | Typed::NewRow { page }) = self.rows.typed(&url);
        if matches!(self.running.get(&page), Some(Running::Page(_))) {
            self.load_user(&page, &url);
        } else {
            self.stop(&page);
        }
        self.apply();
    }
}
```

Back, forward and reload are the user's own actions, so each is marked in
the page's navigator before the view acts. `go` goes back (or forward).

```rust
impl Browser {
    fn go(&self, back: bool) {
        let Some(page) = self.focused_view() else { return };
        page.nav.borrow_mut().user_started();
        let _ = if back { page.view.go_back() } else { page.view.go_forward() };
    }
}
```

Reload is marked the same way, so the reloaded page's commit saves the
navigator like any other navigation the user started (D58).

```rust
impl Browser {
    fn reload(&self) {
        let Some(page) = self.focused_view() else { return };
        page.nav.borrow_mut().user_started();
        let _ = page.view.reload();
    }
}
```

Stop clears the user's mark and stops the load in the engine. The page
stays `loading` until the engine reports the stopped load finished, as for
any load: until then the engine may still give the stopped address as its
URL, which `shown_url` would otherwise take for the page's own change (D8).

```rust
impl Browser {
    fn stop_load(&self) {
        let Some(page) = self.focused_view() else { return };
        page.nav.borrow_mut().cancel();
        wrapper::stop(&page.view);
    }
}
```

## Messages from the pane

Each of the pane's actions is an operation on the navigator. One that
changes something is applied; one naming a row or page the navigator
doesn't know changes nothing. Any action other than the pane saying it is
ready is the user acting, so it clears the pane's notice and the bar's: the
bar is told to hide its notice (`window.ub.clearNotice`) before the action
is applied, so a notice the action itself brings (a page that couldn't be
opened) still shows. This adds no message from the bar: the pane's message
was validated by the UI (`ui.md`) like every other.

```rust
impl Browser {
    fn handle_pane(&mut self, message: PaneMessage) {
        testlog::event!("pane-message", { "message": format!("{message:?}") });
        if !matches!(message, PaneMessage::Ready) {
            self.pane_notice.clear();
            let _ = self.bar.evaluate_script("window.ub && window.ub.clearNotice();");
        }
        let changed = match message {
            PaneMessage::Ready => {
                self.push_pane();
                return;
            }
            PaneMessage::Select { row } => self.rows.select(&row),
            PaneMessage::New => {
                self.rows.new_terminal();
                true
            }
            PaneMessage::Move { row, to } => self.rows.move_row(&row, to),
            PaneMessage::Pair { page, row, side } => self.rows.pair(&page, &row, side),
            PaneMessage::Unpair { row } => self.rows.unpair(&row),
            PaneMessage::Close { page } => self.rows.close(&page),
        };
        if changed {
            self.apply();
        }
    }
}
```

## Events from a page's view

`handle_view` acts on an event whose view `resolve` has already confirmed is
the page's running one. The larger cases have steps of their own, below. A
change of address or history updates the bar, and records the page's
address. A page's main frame starting to load marks it loading. A title
change is recorded the same way as an address. A refusal is shown in the
bar only if the page it came from is focused. A change of full screen goes
to `full_screen_changed`.

```rust
impl Browser {
    fn handle_view(&mut self, id: &str, event: ViewEvent) {
        match event {
            ViewEvent::Terminal(message) => self.handle_terminal(id, message),
            ViewEvent::PtyOutput(bytes) => self.handle_output(id, bytes),
            ViewEvent::PtyExited(how) => self.shell_ended(id, how),
            ViewEvent::Clicked => self.clicked(id),
            ViewEvent::PageLoad { started, user, url } => self.page_load(id, started, user, &url),
            ViewEvent::UrlChanged => {
                self.push_bar("");
                if self.record_url(id) {
                    self.push_pane();
                }
            }
            ViewEvent::LoadBegan => {
                self.set_loading(id, true);
                self.push_bar("");
            }
            ViewEvent::FullScreen(change) => self.full_screen_changed(id, change),
            ViewEvent::Title(title) => {
                if self.rows.set_title(id, &title) {
                    self.push_pane();
                }
            }
            ViewEvent::Refused(notice) => {
                if self.focused().as_deref() == Some(id) {
                    self.push_bar(notice);
                }
            }
        }
    }
}
```

A click on one of the selected row's views focuses that side (D38), and the
views are arranged again for it. A click in a page that is full screen is
also the user's action that hides the notice. A click on a view that isn't
shown changes nothing more.

```rust
impl Browser {
    fn clicked(&mut self, id: &str) {
        testlog::event!("view-clicked", { "page": id });
        if self.full_screen.as_deref() == Some(id) {
            self.container.full_screen_notice(None);
        }
        let side = match self.shown().iter().position(|s| s == id) {
            Some(0) => Side::Left,
            Some(_) => Side::Right,
            None => return,
        };
        self.rows.click(side);
        self.arrange();
        self.push_bar("");
    }
}
```

When a shell ends, its terminal closes as its close button would close it,
removing the page (D41, D53); if it ended in an error, the bar says so.

```rust
impl Browser {
    fn shell_ended(&mut self, id: &str, how: Ended) {
        testlog::event!("shell-exited", { "entry": id, "how": format!("{how:?}") });
        self.rows.close(id);
        self.apply();
        if let Some(notice) = how.notice() {
            self.push_bar(&notice);
        }
    }
}
```

A page's load committing or finishing sets whether it is loading, is
logged, and then takes the step for a commit or for a finish. Either way
the bar is updated.

```rust
impl Browser {
    fn page_load(&mut self, id: &str, started: bool, user: bool, url: &str) {
        self.set_loading(id, started);
        testlog::event!("page-load", { "entry": id, "started": started, "user": user, "url": url });
        if started {
            self.committed(id, user, url);
        } else {
            self.finished(id);
        }
        self.push_bar("");
    }
}
```

When a page's load commits, its address is the page's new address. If the
commit is of a navigation the user started (an address typed, back,
forward or reload, or a saved page selected), the navigator is saved then;
otherwise the change waits for the next save. The save is made even when
the commit leaves the page's address as it was, because the address may
already have been recorded, unsaved, before the commit: a load to the same
origin as the page showing can change the engine's address first, and
`record_url` takes that for the page's own change (see `shown_url`). A save
with nothing changed writes nothing.

```rust
impl Browser {
    fn committed(&mut self, id: &str, user: bool, url: &str) {
        let changed = self.rows.set_url(id, url);
        if user {
            self.save();
        }
        if changed {
            self.push_pane();
        }
    }
}
```

An address the page changed while it loaded is shown only once the load
finishes (see `shown_url`), so it is recorded then. The cookie probe, a
test hook, runs when a load finishes.

```rust
impl Browser {
    fn finished(&mut self, id: &str) {
        if self.record_url(id) {
            self.push_pane();
        }
        probe_cookies(self, id);
    }
}
```

Whether a web page's load is under way is what `shown_url` and the bar go
by; a terminal has no loads.

```rust
impl Browser {
    fn set_loading(&mut self, id: &str, loading: bool) {
        if let Some(Running::Page(p)) = self.running.get_mut(id) {
            p.loading = loading;
        }
    }
}
```

`record_url` records a web page's shown address (`shown_url`) in its page,
and returns whether that changed it.

```rust
impl Browser {
    fn record_url(&mut self, id: &str) -> bool {
        let Some(Running::Page(p)) = self.running.get(id) else { return false };
        let url = p.shown_url();
        !url.is_empty() && self.rows.set_url(id, &url)
    }
}
```

### Terminal messages

When a terminal's page is ready, the output held for it is written, and it
takes the keyboard if it is focused. Keystrokes go to the shell, as do
resizes and acknowledgements of the output the page has written. A paste
is checked first (`TerminalView::paste`).

```rust
impl Browser {
    fn handle_terminal(&mut self, id: &str, message: TerminalMessage) {
        let focused = self.focused().as_deref() == Some(id);
        let Some(Running::Terminal(t)) = self.running.get_mut(id) else { return };
        match message {
            TerminalMessage::Ready => {
                if let Some(pending) = t.pending.take().filter(|p| !p.is_empty()) {
                    t.write(&pending);
                }
                if focused {
                    t.focus_terminal();
                }
            }
            TerminalMessage::Input { data } => {
                if let Some(pty) = &t.pty {
                    let _ = pty.write(data.as_bytes());
                }
            }
            TerminalMessage::Resize { cols, rows } => {
                if let Some(pty) = &t.pty {
                    pty.resize(cols, rows);
                }
            }
            TerminalMessage::Ack { bytes } => {
                if let Some(pty) = &t.pty {
                    pty.ack(bytes as usize);
                }
            }
            TerminalMessage::Paste { data } => t.paste(id, &data),
        }
    }
}
```

A paste is checked by the paste guard (`untitled::viewer::check_paste`)
before it reaches the shell. An accepted paste is written to the shell and
the page told so; a refused one is not written, and the page shows why.

```rust
impl TerminalView {
    fn paste(&self, id: &str, data: &str) {
        match viewer::check_paste(data) {
            Ok(()) => {
                testlog::event!("paste", { "entry": id, "accepted": true, "bytes": data.len() });
                if let Some(pty) = &self.pty {
                    let _ = pty.write(data.as_bytes());
                }
                let _ = self.view.evaluate_script("window.ub.pasteAccepted();");
            }
            Err(refusal) => {
                testlog::event!("paste", { "entry": id, "accepted": false, "why": refusal.message() });
                if let Ok(json) = serde_json::to_string(&refusal.message()) {
                    let _ = self.view.evaluate_script(&format!("window.ub.notice({json});"));
                }
            }
        }
    }
}
```

Shell output is held until the page is ready, and written straight to the
page after that.

```rust
impl Browser {
    fn handle_output(&mut self, id: &str, bytes: Vec<u8>) {
        let Some(Running::Terminal(t)) = self.running.get_mut(id) else { return };
        match &mut t.pending {
            Some(pending) => pending.extend(bytes),
            None => t.write(&bytes),
        }
    }
}
```

## Applying a change to the rows

Every user action on the rows comes through `apply`, after the navigator
has made the change. The views follow the rows: a page that is gone (closed,
D41) has its view dropped (`stop`). A shown page without a view gets one
now. If it couldn't be built the bar says so, and the next action that
shows the page tries again.

Then the views are arranged, the navigator saved, and the bar and the pane
told what changed. So every user action is saved at once.

```rust
impl Browser {
    fn apply(&mut self) {
        let gone: Vec<String> = self.running.keys().filter(|id| self.rows.page(id).is_none()).cloned().collect();
        for id in gone {
            self.stop(&id);
        }
        let mut failed = false;
        for id in self.shown() {
            if !self.running.contains_key(&id) && !self.open(&id) {
                failed = true;
            }
        }
        self.arrange();
        self.save();
        self.push_pane();
        self.push_bar(if failed { "This page couldn't be opened. Select its row to try again." } else { "" });
    }
}
```

Dropping a page's view destroys it; dropping a terminal's ends its shell. A
page that was full screen when its view is dropped leaves full screen with
it, and so does the window.

```rust
impl Browser {
    fn stop(&mut self, id: &str) {
        if self.running.remove(id).is_some() {
            testlog::event!("entry-stopped", { "entry": id });
        }
        if self.full_screen.as_deref() == Some(id) {
            self.full_screen = None;
            self.container.full_screen_notice(None);
            self.window.set_fullscreen(None);
        }
    }
}
```

## Opening a page's view

`open` starts a page's view, with a new generation, as a web page's or a
terminal's. It returns false if the view couldn't be built.

```rust
impl Browser {
    fn open(&mut self, id: &str) -> bool {
        let Some(page) = self.rows.page(id).cloned() else { return false };
        let gen = self.next_gen;
        self.next_gen += 1;
        let key = wrapper::view_key(id, gen);
        match page.kind {
            Kind::Page => self.open_page(id, gen, key, &page.url),
            Kind::Terminal => self.open_terminal(id, gen, key),
        }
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

A web page gets its own `ViewNavigator`, a content view, a URL watch and a
full-screen watch. A page that already has an address (a saved page being
selected, or a typed one) loads it at once, as an address the user asked
for: selecting a saved page is the user asking for it.

```rust
impl Browser {
    fn open_page(&mut self, id: &str, gen: u64, key: String, url: &str) -> bool {
        let nav = Rc::new(RefCell::new(ViewNavigator::default()));
        let Some(view) = self.content_view(id, &key, &nav) else { return false };
        let watch = self.url_watch(&view, &key);
        let full_screen = self.full_screen_watch(&view, id, key);
        let running = PageView {
            gen,
            view,
            nav,
            loading: false,
            requested: false,
            _watch: watch,
            _full_screen: full_screen,
        };
        self.running.insert(id.to_string(), Running::Page(running));
        testlog::event!("entry-opened", { "entry": id, "kind": "page" });
        if !url.is_empty() {
            self.navigate_user(id, url);
        }
        true
    }
}
```

The content view is built by `wrapper::build_content_view`. Before it loads
anything it is hardened (`wrapper::harden_content_view`) and given the
content rules; a view the rules can't be applied to is not used.

```rust
impl Browser {
    fn content_view(&self, id: &str, key: &str, nav: &Rc<RefCell<ViewNavigator>>) -> Option<WebView> {
        let view = match wrapper::build_content_view(&self.container, key.to_string(), nav.clone(), self.proxy.clone()) {
            Ok(v) => v,
            Err(e) => {
                open_failed(id, "content view failed", e);
                return None;
            }
        };
        wrapper::harden_content_view(&view);
        if let Err(e) = self.rules.apply(&view) {
            open_failed(id, "content rules failed to apply", e);
            return None;
        }
        Some(view)
    }
}
```

The URL watch sends `UrlChanged` with the view's key whenever the page's
address or history changes, for as long as it is kept.

```rust
impl Browser {
    fn url_watch(&self, view: &WebView, key: &str) -> wrapper::UrlWatch {
        let (proxy, key) = (self.proxy.clone(), key.to_string());
        wrapper::install_url_watch(view, move || {
            let _ = proxy.send_event(AppEvent::View { key: key.clone(), event: ViewEvent::UrlChanged });
        })
    }
}
```

The full-screen watch (`Container::watch_full_screen`) lets the page go
full screen only while `may_full_screen` names it, and logs each change and
sends it as `FullScreen` with the view's key.

```rust
impl Browser {
    fn full_screen_watch(&self, view: &WebView, id: &str, key: String) -> wrapper::FullScreenWatch {
        let (may, me) = (self.may_full_screen.clone(), id.to_string());
        let allow = move || may.borrow().as_deref() == Some(me.as_str());
        let (proxy, page_id) = (self.proxy.clone(), id.to_string());
        self.container.watch_full_screen(view, allow, move |change| {
            testlog::event!("full-screen", { "entry": page_id, "change": format!("{change:?}") });
            let _ = proxy.send_event(AppEvent::View { key: key.clone(), event: ViewEvent::FullScreen(change) });
        })
    }
}
```

### A terminal

A terminal gets a terminal view and a shell. Its output is held until the
page is ready (see "Running views").

```rust
impl Browser {
    fn open_terminal(&mut self, id: &str, gen: u64, key: String) -> bool {
        let view = match wrapper::build_terminal(&self.container, key.clone(), self.proxy.clone()) {
            Ok(v) => v,
            Err(e) => {
                open_failed(id, "terminal view failed", e);
                return false;
            }
        };
        let pty = self.spawn_shell(id, key);
        self.running
            .insert(id.to_string(), Running::Terminal(TerminalView { gen, view, pty, pending: Some(Vec::new()) }));
        testlog::event!("entry-opened", { "entry": id, "kind": "terminal" });
        true
    }
}
```

The shell is the user's own, unless a test hook names another program
(`test_shell`, under "Test hooks"), which the integration tests use to run
a known shell or a test program. It starts at 80 by 24; the page reports
its real size as soon as it has loaded, and again whenever it changes. The
shell's output and its end are sent as events with the view's key.

A shell that couldn't start ends its terminal as one that ended by itself
does: a `PtyExited` event is sent at once, and handled once the terminal is
running, like any other.

```rust
impl Browser {
    fn spawn_shell(&self, id: &str, key: String) -> Option<Pty> {
        let (out_proxy, exit_proxy) = (self.proxy.clone(), self.proxy.clone());
        let (out_key, exit_key) = (key.clone(), key.clone());
        let program = test_shell();
        let argv: Option<Vec<&str>> = program.as_deref().map(|p| p.split(' ').collect());
        let pty = Pty::spawn(
            argv.as_deref(),
            80,
            24,
            move |bytes| {
                let _ = out_proxy.send_event(AppEvent::View { key: out_key.clone(), event: ViewEvent::PtyOutput(bytes) });
            },
            move |how: Ended| {
                let _ = exit_proxy.send_event(AppEvent::View { key: exit_key, event: ViewEvent::PtyExited(how) });
            },
        );
        match pty {
            Ok(p) => Some(p),
            Err(e) => {
                eprintln!("shell failed to start: {e}");
                testlog::event!("shell-failed", { "entry": id, "error": e.to_string() });
                let how = Ended::CouldntStart(e.to_string());
                let _ = self.proxy.send_event(AppEvent::View { key, event: ViewEvent::PtyExited(how) });
                None
            }
        }
    }
}
```

## Loading what the user asked for

`refused_for_user` checks an address the user asked for against the request
policy, as typed, and if the policy refuses it, the bar says why. It is
checked before loading, because some addresses (`javascript:`) never reach
the engine's navigation check.

```rust
impl Browser {
    fn refused_for_user(&mut self, page: Option<&str>, url: &str) -> bool {
        let decision = viewer::check(url, true);
        let viewer::Decision::Refuse(reason) = decision else { return false };
        if testlog::enabled() {
            let mut detail = serde_json::json!({ "url": url, "user": true, "decision": format!("{decision:?}") });
            if let Some(id) = page {
                detail["entry"] = id.into();
            }
            testlog::write("navigation", detail);
        }
        self.push_bar(reason_text(reason));
        true
    }
}
```

Each reason the request policy gives for refusing a navigation has a
sentence for the bar.

```rust
fn reason_text(reason: viewer::Reason) -> &'static str {
    use viewer::Reason::*;
    match reason {
        Unparseable => "Not a valid address",
        Credentials => "Refused: address contains a username or password",
        Script => "Refused: a typed address can't run a script",
        PlainHttp => "Refused: plain HTTP is only allowed on your local network",
    }
}
```

`navigate_user` is for an address a page already holds when its view
opens, such as a saved page being selected. That address may not have been
checked in this run (it was read from the navigator's file), so it is
checked against the policy as the user's own before it loads, and only a
web page's view loads it.

```rust
impl Browser {
    fn navigate_user(&mut self, id: &str, url: &str) {
        if matches!(self.running.get(id), Some(Running::Page(_))) && !self.refused_for_user(Some(id), url) {
            self.load_user(id, url);
        }
    }
}
```

`load_user` loads an address already checked. Loading marks the navigation
as the user's in the page's navigator, so its commit saves the navigator
(D58), and marks the page as having been asked for an address.

```rust
impl Browser {
    fn load_user(&mut self, id: &str, url: &str) {
        let Some(Running::Page(page)) = self.running.get_mut(id) else { return };
        page.nav.borrow_mut().user_started();
        page.requested = true;
        let _ = page.view.load_url(url);
    }
}
```

## Arranging the views

`shown` is what is on screen: the pages of the selected row, left first,
none, one or two. Arranging, routing a click to a side and dragging the
divider all go by it, so they agree on what the user sees.

```rust
impl Browser {
    fn shown(&self) -> Vec<String> {
        let selected = self.rows.selected();
        let row = self.rows.rows().iter().find(|r| Some(r.id.as_str()) == selected);
        row.map_or(Vec::new(), |r| r.pages().map(|p| p.id.clone()).collect())
    }
}
```

`focused` names the page the user's keys and the bar's buttons act on. The
navigator decides which page that is; this file only asks it.

```rust
impl Browser {
    fn focused(&self) -> Option<String> {
        self.rows.focused_page().map(|p| p.id.clone())
    }
}
```

`arrange` places every view, for the window's current size, whether the
pane is open, and the selected row: the layout first (`layout`), then the
bar and the pane, then every page's view. Then the focus (D38): the
focused page is the only one that may go full screen (`may_full_screen`,
D20); in a pair, the other page is dimmed (D56), and otherwise nothing is;
and the focused page is given the keyboard.

While a page of the selected row is full screen, the views are arranged
for that instead (`arrange_full_screen`, under "Full screen").

```rust
impl Browser {
    fn arrange(&mut self) {
        let shown = self.shown();
        if let Some(page) = self.full_screen.clone().filter(|p| shown.contains(p)) {
            self.arrange_full_screen(&page);
            return;
        }
        let a = self.layout(&shown);
        self.place_bar_and_pane(&a);
        let places = [a.left, a.right];
        let focus = self.focused();
        self.place_pages(&shown, places, a.area, focus.as_ref());
        self.allow_full_screen(focus.clone().filter(|f| shown.contains(f)));
        let dimmed = shown.iter().position(|s| shown.len() == 2 && Some(s) != focus.as_ref());
        self.container.dim(dimmed.and_then(|i| places[i]));
        let dimmed = dimmed.map(|i| shown[i].clone());
        testlog::event!(
            "arrange",
            {
                "pane": self.pane_open, "selected": self.rows.selected(), "shown": shown, "focus": focus,
                "dimmed": dimmed, "running": self.running.keys().collect::<Vec<_>>(),
                "area": rect_json(Some(a.area)), "left": rect_json(a.left), "right": rect_json(a.right),
            },
        );
        if let Some((page, running)) = focus.and_then(|f| self.running.get(&f).map(|r| (f, r))) {
            running.focus();
            testlog::event!("focus", { "page": page, "dimmed": dimmed });
        }
    }
}
```

The layout (`ui::arrange`) has the bar, the pane if open, and the selected
row's page, full width, or its two pages side by side at `ratio`, with the
divider between them (D37, D39). The split starts at 50/50, and goes back
to it whenever what is shown changes: the selected row, or its pages or
their order. So selecting another row and this one again resets it, as
does a pair formed again in the same row, or a restart.

```rust
impl Browser {
    fn layout(&mut self, shown: &[String]) -> ui::Arrangement {
        let split_of: Vec<String> = self.rows.selected().map(str::to_string).into_iter().chain(shown.iter().cloned()).collect();
        if split_of != self.split_of {
            self.ratio = 0.5;
            self.split_of = split_of;
        }
        let content = match shown.len() {
            0 => Content::None,
            1 => Content::Single,
            _ => Content::Split { ratio: self.ratio },
        };
        let (w, h) = size(&self.window);
        ui::arrange(w, h, self.pane_open, content)
    }
}
```

The bar is always shown, the divider is placed where the layout puts it
(or hidden), and the pane is shown where the layout puts it, or hidden if
the layout has none.

```rust
impl Browser {
    fn place_bar_and_pane(&self, a: &ui::Arrangement) {
        wrapper::set_bounds(&self.bar, a.bar);
        let _ = self.bar.set_visible(true);
        self.divider.place(a.divider);
        match a.pane {
            Some(r) => {
                wrapper::set_bounds(&self.pane, r);
                let _ = self.pane.set_visible(true);
            }
            None => {
                let _ = self.pane.set_visible(false);
            }
        }
    }
}
```

The selected row's pages go to their places, left then right. Every other
running view is moved off the window to the left rather than hidden:
WebKit throttles a hidden page until it all but stops, and hidden pages
must keep running (D30). A position left of the window doesn't make GTK's
container ask for a larger window.

Every view but the focused page's is made unable to take the keyboard, so
Tab can't take it out of that page, to another page or to the bar or the
pane (`Container::set_focusable`).

```rust
impl Browser {
    fn place_pages(&self, shown: &[String], places: [Option<Rect>; 2], area: Rect, focus: Option<&String>) {
        for (id, running) in &self.running {
            match shown.iter().position(|s| s == id).and_then(|i| places[i]) {
                Some(r) => wrapper::set_bounds(running.view(), r),
                None => wrapper::set_bounds_offscreen(running.view(), area),
            }
            self.container.set_focusable(running.view(), Some(id) == focus);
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

### Dragging the divider

Each motion of a drag moves the split so the divider is centred on the
pointer, as far as both pages keep their minimum width (`ui::ratio_at`),
and the views are arranged again, which logs `arrange`. A motion that
leaves the ratio as it was arranges nothing. The split is not saved, so
nothing is written (D39).

```rust
impl Browser {
    fn drag_divider(&mut self, x: f64) {
        if self.shown().len() != 2 {
            return;
        }
        let (w, _) = size(&self.window);
        let ratio = ui::ratio_at(w, self.pane_open, x);
        if ratio != self.ratio {
            self.ratio = ratio;
            self.arrange();
        }
    }
}
```

### Full screen

A page may go full screen (D20), and while it is, it has the whole window
and nothing else of the browser's is on screen but the notice that Esc
exits: the bar, the pane, the divider and the dimming are hidden, and every
other view, the other page of a pair included, is moved off the window as
hidden pages are. The page keeps the keyboard, stays the one page that may
be full screen, and the notice is centred across the window as it now is.
Leaving full screen arranges the views as before (`arrange`), since nothing
about the layout was changed but where the views were put: the pane's
state, the selected row and the split are as they were.

```rust
impl Browser {
    fn arrange_full_screen(&mut self, page: &str) {
        let (w, h) = size(&self.window);
        let whole = Rect { x: 0, y: 0, width: w, height: h };
        let _ = self.bar.set_visible(false);
        let _ = self.pane.set_visible(false);
        self.divider.place(None);
        self.container.dim(None);
        for (id, running) in &self.running {
            if id == page {
                wrapper::set_bounds(running.view(), whole);
            } else {
                wrapper::set_bounds_offscreen(running.view(), whole);
            }
            self.container.set_focusable(running.view(), id == page);
        }
        self.allow_full_screen(Some(page.to_string()));
        self.container.place_full_screen_notice(w);
        testlog::event!("arrange-full-screen", { "page": page, "area": rect_json(Some(whole)) });
        if let Some(running) = self.running.get(page) {
            running.focus();
        }
    }
}
```

`allow_full_screen` records the one page that may go full screen, and
turns full screen on in the engine for that page's view alone
(`wrapper::allow_full_screen`), and for the page that is full screen now,
if another: turning it off there would keep that page from leaving. A
page whose view has it off is refused at once by the engine when it asks,
and sees an error, as for any refused request. The engine's setting is the
refusal; the full-screen watch checks `may_full_screen` again when a
request arrives, in case one comes before the engine has the new setting.

```rust
impl Browser {
    fn allow_full_screen(&mut self, page: Option<String>) {
        for (id, running) in &self.running {
            if let Running::Page(p) = running {
                let on = page.as_ref() == Some(id) || self.full_screen.as_ref() == Some(id);
                wrapper::allow_full_screen(&p.view, on);
            }
        }
        *self.may_full_screen.borrow_mut() = page;
    }
}
```

`full_screen_changed` acts on what the page's view reported. Only the page
`may_full_screen` names gets as far as `Entered`: the platform refuses any
other's request. Going full screen records the page, shows the notice and
arranges the views for it; leaving it hides the notice and arranges the
views as before. The notice has no timer (D57): it stays until the user's
next action, a key or a click in the page, or until full screen ends. Esc
is handled by the platform (`Container::watch_full_screen`), which always
leaves full screen on it, wherever the keyboard is.

```rust
impl Browser {
    fn full_screen_changed(&mut self, id: &str, change: wrapper::FullScreen) {
        match change {
            wrapper::FullScreen::Entered => {
                self.full_screen = Some(id.to_string());
                self.container.full_screen_notice(Some("Press Esc to exit full screen"));
                self.arrange();
            }
            wrapper::FullScreen::Left => {
                if self.full_screen.as_deref() == Some(id) {
                    self.full_screen = None;
                    self.container.full_screen_notice(None);
                    self.arrange();
                    self.push_bar("");
                }
            }
            wrapper::FullScreen::KeyPressed => self.container.full_screen_notice(None),
        }
    }
}
```

## Telling the bar and the pane

`focused_view` is the focused page's running web page view, if the focused
page is a web page with one.

```rust
impl Browser {
    fn focused_view(&self) -> Option<&PageView> {
        match self.running.get(&self.focused()?)? {
            Running::Page(p) => Some(p),
            _ => None,
        }
    }
}
```

`push_bar` sends the bar its state, with a notice. A state that is the same
as the last one sent, with no notice, isn't sent again. A notice is always
sent, so the same notice twice still shows.

```rust
impl Browser {
    fn push_bar(&mut self, notice: &str) {
        let state = self.bar_state(notice);
        let Ok(json) = serde_json::to_string(&state) else { return };
        if notice.is_empty() && json == self.last_bar {
            return;
        }
        testlog::event!(
            "address",
            { "url": state.url, "domain": state.domain, "notice": notice, "terminal": state.terminal },
        );
        self.last_bar = json.clone();
        let _ = self.bar.evaluate_script(&format!("window.ub && window.ub.update({json});"));
    }
}
```

The bar's state (`ui::ChromeState`) is the focused page's address, split
for display by `untitled::ui::display`, whether it is loading, whether back
and forward are possible, the notice, whether the pane is open, and whether
the focused page is a terminal. Two states are for when there is no address
to show:

- `empty_page`: the focused page is an empty new page. It has no address,
  isn't loading, and was never asked for one. The bar then opens its
  address field, ready for typing.
- `nothing_shown`: no row is selected, the empty view (D54). The bar then
  shows a hint instead of an address.

```rust
impl Browser {
    fn bar_state(&self, notice: &str) -> ChromeState {
        let terminal = self.rows.focused_page().is_some_and(|p| p.kind == Kind::Terminal);
        let nothing_shown = self.rows.selected().is_none();
        let (url, loading, requested, back, forward) = match self.focused_view() {
            Some(p) => (
                p.shown_url(),
                p.loading,
                p.requested,
                p.view.can_go_back().unwrap_or(false),
                p.view.can_go_forward().unwrap_or(false),
            ),
            None => (String::new(), false, false, false, false),
        };
        let d = ui::display(&url);
        ChromeState {
            empty_page: !terminal && !nothing_shown && url.is_empty() && !loading && !requested,
            url,
            before: d.before,
            domain: d.domain,
            after: d.after,
            loading,
            can_go_back: back,
            can_go_forward: forward,
            notice: notice.to_string(),
            pane_open: self.pane_open,
            terminal,
            nothing_shown,
        }
    }
}
```

`push_pane` sends the pane its state (`ui::PaneState`): every row, with its
folder, whether it is selected, and its pages; and the pane's notice.

```rust
impl Browser {
    fn push_pane(&self) {
        let rows = self
            .rows
            .rows()
            .iter()
            .map(|r| PaneRow {
                id: r.id.clone(),
                folder: r.folder.clone(),
                selected: Some(r.id.as_str()) == self.rows.selected(),
                left: self.pane_page(&r.left),
                right: r.right.as_ref().map(|p| self.pane_page(p)),
            })
            .collect();
        let state = PaneState { rows, notice: self.pane_notice.clone() };
        testlog::event!("pane", state);
        if let Ok(json) = serde_json::to_string(&state) {
            let _ = self.pane.evaluate_script(&format!("window.ub && window.ub.update({json});"));
        }
    }
}
```

Each page in the pane has its title, a detail line (the page's host,
"Empty" for a page with no host, or "Terminal") and whether it has a
running view.

```rust
impl Browser {
    fn pane_page(&self, p: &ui::Page) -> PanePage {
        PanePage {
            id: p.id.clone(),
            title: p.title.clone(),
            detail: match p.kind {
                Kind::Terminal => "Terminal".to_string(),
                Kind::Page => url::Url::parse(&p.url)
                    .ok()
                    .and_then(|u| u.host_str().map(str::to_string))
                    .unwrap_or_else(|| "Empty".to_string()),
            },
            running: self.running.contains_key(&p.id),
        }
    }
}
```

## Saving the navigator

The navigator is saved to `navigator.toml` in the data folder, and the
browser uses no timer to save it (D58). `save` writes the rows only when
they changed: what it would write is compared with `saved`, what the file
last held, and an unchanged navigator is never rewritten. It is called
right after each of the user's actions (`apply`), when a navigation the
user started commits, at quit and on a termination signal. A change a page
makes by itself (its address, its title) only changes the rows in memory,
so it is written with the next save. Nothing is written while `no_save` is
set.

```rust
impl Browser {
    fn save(&mut self) {
        if self.no_save {
            return;
        }
        let text = self.rows.to_toml();
        if self.saved.as_ref() == Some(&text) {
            return;
        }
        match write_navigator(&self.data, &text) {
            Ok(()) => {
                self.saved = Some(text);
                testlog::event!("navigator-saved", {});
            }
            Err(e) => self.save_failed(e),
        }
    }
}
```

The file is written whole to a temporary file beside it, then renamed over
the old file (`replace_file`), so a crash leaves the old file or the new
one, never part of one. A temporary file left by a failed write is removed.

```rust
fn write_navigator(data: &Path, text: &str) -> std::io::Result<()> {
    let path = data.join("navigator.toml");
    let tmp = data.join(format!("navigator.toml.tmp-{}", std::process::id()));
    let written = replace_file(data, &tmp, &path, text);
    if written.is_err() {
        let _ = std::fs::remove_file(&tmp);
    }
    written
}
```

The temporary file is synced before the rename, so its contents are on the
disk before it is renamed into place. The folder is not synced, so this
says nothing about whether the rename itself survives a crash.

```rust
fn replace_file(dir: &Path, tmp: &Path, path: &Path, text: &str) -> std::io::Result<()> {
    use std::io::Write as _;
    std::fs::create_dir_all(dir)?;
    let mut f = std::fs::File::create(tmp)?;
    f.write_all(text.as_bytes())?;
    f.sync_all()?;
    std::fs::rename(tmp, path)
}
```

A write that fails is reported in the pane, once per run, and the change
stays unsaved in memory; the next save tries again.

```rust
impl Browser {
    fn save_failed(&mut self, e: std::io::Error) {
        eprintln!("navigator couldn't be saved: {e}");
        testlog::event!("navigator-save-failed", { "error": e.to_string() });
        if !self.save_failure_reported {
            self.save_failure_reported = true;
            self.pane_notice = format!("The navigator couldn't be saved ({e}).");
            self.push_pane();
        }
    }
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
script, never exits by itself, and never wakes on a clock. So each hook the
rest of this file calls is a pair of items: the hook itself, under
`#[cfg(feature = "test-hooks")]`, and a stand-in for the plain build, under
`#[cfg(not(feature = "test-hooks"))]`, that does nothing. The callers are the
same in both builds. (The data folder's variable, `UB_DATA_DIR`, is not a
hook: it is read in normal use too.)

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

- `UB_START_URL`: an address loaded at start, as if typed into the bar.
- `UB_TEST_CHROME_NAV`: a URL the bar's own view is told to load, so the
  tests can check that the bar refuses to leave its page.
- `UB_EXIT_AFTER_MS`: the browser exits this many milliseconds after start,
  saving first, so a test run ends by itself.

```rust
#[cfg(feature = "test-hooks")]
impl Hooks {
    fn start(browser: &mut Browser) -> Hooks {
        if let Ok(start) = std::env::var("UB_START_URL") {
            browser.handle_chrome(ChromeMessage::Navigate { input: start });
        }
        if let Ok(url) = std::env::var("UB_TEST_CHROME_NAV") {
            let _ = browser.bar.load_url(&url);
        }
        let exit_at = std::env::var("UB_EXIT_AFTER_MS")
            .ok()
            .and_then(|ms| ms.parse::<u64>().ok())
            .map(|ms| Instant::now() + std::time::Duration::from_millis(ms));
        Hooks { script: Script::from_env(), exit_at }
    }
}
```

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
    fn pass(&mut self, browser: &mut Browser) -> ControlFlow {
        for (target, message) in self.script.due() {
            run_script_step(browser, &target, message);
        }
        if self.exit_at.map_or(false, |t| Instant::now() >= t) {
            browser.save();
            testlog::event!("exit", {});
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

### The script

`UB_TEST_SCRIPT` is a JSON list of `[ms, target, message]` steps. Each step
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
        let steps = std::env::var("UB_TEST_SCRIPT")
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
- `pane-rects`: logs where the pane's elements are (`log_pane_rects`).
- `paste`, `type` and `screen`: act on the focused terminal
  (`drive_terminal`).

Any other target does nothing.

```rust
#[cfg(feature = "test-hooks")]
fn run_script_step(browser: &mut Browser, target: &str, message: serde_json::Value) {
    let raw = message.to_string();
    match target {
        "bar" => {
            if let Some(m) = untitled::ui::parse(&raw) {
                browser.handle_chrome(m);
            }
        }
        "pane" => {
            if let Some(m) = untitled::ui::parse_pane(&raw) {
                browser.handle_pane(m);
            }
        }
        "pane-rects" => log_pane_rects(browser, message.as_str().unwrap_or("").to_string()),
        "paste" | "type" | "screen" => drive_terminal(browser, target, message.as_str().unwrap_or("")),
        _ => {}
    }
}
```

`pane-rects` logs where the pane's elements are, with the message as a
label the tests can wait for. A script of the browser's own, not the pane
page's, lists each element with a `data-ub` attribute: the attribute, its
rectangle as `[x, y, width, height]`, and whether it can be seen (it has a
size, and neither it nor what holds it is hidden or fully transparent).

```rust
#[cfg(feature = "test-hooks")]
fn log_pane_rects(browser: &Browser, label: String) {
    const RECTS: &str = "[...document.querySelectorAll('[data-ub]')].map((el) => { \
        const r = el.getBoundingClientRect(); \
        const seen = r.width > 0 && r.height > 0 \
            && el.checkVisibility({ opacityProperty: true, visibilityProperty: true }); \
        return { ub: el.dataset.ub, rect: [r.x, r.y, r.width, r.height], visible: seen }; })";
    let _ = browser.pane.evaluate_script_with_callback(RECTS, move |json| {
        let items: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
        testlog::event!("pane-rects", { "label": label, "items": items });
    });
}
```

The terminal targets act on the focused terminal, and do nothing when the
focused page isn't a terminal:

- `paste`: text pasted into it, as a real paste event in its page, so the
  page's own paste handling runs.
- `type`: keystrokes, sent through its page as the page sends typed input.
- `screen`: logs its text, as the page reports it.

```rust
#[cfg(feature = "test-hooks")]
fn drive_terminal(browser: &Browser, target: &str, text: &str) {
    let Some(id) = browser.focused() else { return };
    let Some(Running::Terminal(t)) = browser.running.get(&id) else { return };
    let text = serde_json::to_string(text).unwrap_or_default();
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
        _ => {
            let _ = t.view.evaluate_script_with_callback("window.ub.screen()", move |screen| {
                let text: String = serde_json::from_str(&screen).unwrap_or(screen);
                testlog::event!("screen", { "entry": id, "text": text });
            });
        }
    }
}
```

### The test shell

When `UB_TEST_SHELL` names a program, every terminal runs it instead of the
user's shell, split on spaces into its arguments.

```rust
#[cfg(feature = "test-hooks")]
fn test_shell() -> Option<String> {
    std::env::var("UB_TEST_SHELL").ok()
}
```

Without the hook, every terminal runs the user's shell.

```rust
#[cfg(not(feature = "test-hooks"))]
fn test_shell() -> Option<String> {
    None
}
```

### The cookie probe

When `UB_TEST_COOKIE_PROBE` names a URL, each finished page load logs the
names of the cookies the page's view, the bar and the pane would send to it.
The bar must never see a page's cookies (D28), and this lets the tests check
that it doesn't.

```rust
#[cfg(feature = "test-hooks")]
fn probe_cookies(browser: &Browser, id: &str) {
    let Ok(url) = std::env::var("UB_TEST_COOKIE_PROBE") else { return };
    let names = |v: &WebView| -> Vec<String> {
        v.cookies_for_url(&url).map(|c| c.iter().map(|c| c.name().to_string()).collect()).unwrap_or_default()
    };
    let Some(running) = browser.running.get(id) else { return };
    testlog::event!(
        "cookie-probe",
        { "content": names(running.view()), "chrome": names(&browser.bar), "pane": names(&browser.pane) },
    );
}
```

Without the hook, nothing is probed.

```rust
#[cfg(not(feature = "test-hooks"))]
fn probe_cookies(_browser: &Browser, _id: &str) {}
```
