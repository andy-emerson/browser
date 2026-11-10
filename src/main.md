# Main: the window, the views and the event loop

This is the browser program itself. It opens the window, builds the web
views, and runs tao's event loop, which every click, message and shell
output passes through.

Most decisions are made elsewhere. The navigator (`untitled::rows`) holds
the rows, which row is selected and which of its pages has the focus; this
file turns that into views. A page gets a view when the user first selects
its row, or makes it with New: a content view for a web page, or a terminal
view with its own shell. The selected row's pages are placed beside the
menu pane; every other view is moved out of sight and keeps running (D30).
The request policy, the address display, the layout and the paste check are
likewise decided in the library (`lib.md`), and this file calls them and
acts on the answer.

The program is in these parts, in this order:

- the **events** that views and shells send to the event loop;
- the **running views**, one per page that has one, and the **`Browser`**
  that holds them with the rest of the window's state;
- placing the views and the focus (**arranging**), **saving the
  navigator**, **applying** a change to the rows, and **opening** a page's
  view;
- telling the bar and the pane what to show;
- **handling** messages from the bar, the pane and the pages' views;
- the **test hooks** the integration tests drive the browser with, built
  only with the `test-hooks` feature;
- **`main`**: startup, then the event loop.

## Modules and imports

Three modules belong to the binary rather than the library, because they
need the window: `platform` (the engine- and OS-specific code), `testlog`
(events for the integration tests) and `views` (building the web views).
Each is tangled from its Markdown source, so each declaration points at the
generated file. These paths are resolved from the generated `main.rs` in
`tangled/`, and `../tangled/` from there is `tangled/` again, so they name
the same files whichever folder the including file is in (see `lib.md` for
why the crate root lives in `tangled/`).

```rust
#[path = "../tangled/platform/mod.rs"]
mod platform;
#[path = "../tangled/testlog.rs"]
mod testlog;
#[path = "../tangled/views.rs"]
mod views;
```

The rest of the browser comes from the library crate, `untitled`.

```rust
use std::cell::RefCell;
use std::collections::HashMap;
use std::path::PathBuf;
use std::rc::Rc;
#[cfg(feature = "test-hooks")]
use std::time::Instant;

use base64::Engine as _;
use tao::dpi::{LogicalSize, PhysicalSize};
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder, EventLoopProxy};
use tao::window::WindowBuilder;
use wry::WebView;

use untitled::ipc::{ChromeMessage, ChromeState, PaneMessage, PanePage, PaneRow, PaneState, TerminalMessage};
use untitled::layout::{Content, Rect};
use untitled::navigation::Navigator;
use untitled::pty::{Ended, Pty};
use untitled::rows::{self, Kind, Side, Typed};
use untitled::{address, content_rules, layout, paste, policy};
```

## Events

Everything that happens in a view arrives at the event loop as an
`AppEvent`: views and shells call back on their own terms, and each callback
sends an event through tao's proxy rather than touching the browser's state
itself. Messages from the bar and the pane have already been validated by
`ipc` before they become events.

An event from a page's view or shell carries that view's *key*
(`views::view_key`): the page's id and the view's generation, a number that
is new for every view the browser builds. A page whose view is dropped and
built again (a typed URL over a terminal) gets a new generation, while
events from the old view may still be queued. `Browser::resolve`, below,
drops any event whose key isn't the page's current view, so an event from a
view already dropped never reaches the view that replaced it.

Two more events come from outside the views: `Divider`, sent on every
motion of a drag of the divider, with the pointer's x in the window; and
`Quit`, sent when the operating system asks the browser to end (a
termination signal; see "Starting the browser").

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
  navigation the user started (`Navigator::commit`).
- `Refused`: a navigation, pop-up or download was refused; the notice says
  which.
- `LoadBegan`: a page's main frame started loading. Only Linux sends it,
  and it comes before the commit.
- `UrlChanged`: a page's address or history changed, including changes made
  without loading (`history.pushState`, a hash change).
- `Title`: a page's title changed.
- `FullScreen`: a page went full screen or left it, or a key was pressed
  while it was full screen (`platform::FullScreen`).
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
    FullScreen(platform::FullScreen),
    PtyOutput(Vec<u8>),
    PtyExited(Ended),
}
```

## Small pieces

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
(D65), and nothing else is touched. It is looked at without following a
link: if `site-data` is a link, only the link is removed, never what it
points to, and `remove_dir_all` doesn't follow links inside the folder
either. A folder that can't be deleted is reported on standard error and
left; the next launch tries again. Anything else named `site-data`, a file
or a link, is removed too: nothing of the browser's has that name.

```rust
fn delete_old_site_data(data: &std::path::Path) {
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

Each reason the request policy gives for refusing an address the user asked
for has a sentence for the bar.

```rust
fn reason_text(reason: policy::Reason) -> &'static str {
    use policy::Reason::*;
    match reason {
        Unparseable => "Not a valid address",
        Credentials => "Refused: address contains a username or password",
        File => "Refused: local files can't be opened",
        DataOrJavascript => "Refused: data and script addresses can't be opened",
        OtherScheme => "Refused: this kind of link opens another app",
        PlainHttp => "Refused: plain HTTP is only allowed for local apps",
        LocalFromPublic => "Refused: a website tried to reach your local network",
    }
}
```

The test log writes a rectangle as `[x, y, width, height]`, or `null`.

```rust
fn rect_json(r: Option<Rect>) -> serde_json::Value {
    serde_json::json!(r.map(|r| [r.x, r.y, r.width, r.height]))
}
```

## Running views

### Pages

A web page's running view holds:

- `gen`, the view's generation (see "Events");
- the web view;
- its `Navigator` (`untitled::navigation`), which the view's navigation
  callbacks consult and which records what the user asked for;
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
    nav: Rc<RefCell<Navigator>>,
    loading: bool,
    requested: bool,
    _watch: platform::UrlWatch,
    _full_screen: platform::FullScreenWatch,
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

### Terminals

A terminal's running view holds its generation, the web view, and the
shell. `pty` is `None` if the shell couldn't start; the terminal closes when
the `PtyExited` event sent for that (see "Opening a page's view") arrives.

The terminal's page can't be written to until it has loaded and said it is
ready, so shell output is held in `pending` until then, and `pending` is
`None` once the page is ready. This needs no limit of its own: the shell
pauses once `pty::MAX_IN_FLIGHT` bytes are unacknowledged by the page, which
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

### Either

`focus` gives a view the keyboard; a terminal's page is also told to focus
the terminal inside it.

```rust
enum Running {
    Page(PageView),
    Terminal(TerminalView),
}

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
    window: Rc<tao::window::Window>,
    container: platform::Container,
    rules: platform::ContentRules,
    proxy: EventLoopProxy<AppEvent>,
    data: PathBuf,
    bar: WebView,
    pane: WebView,
    pane_open: bool,
    divider: platform::Divider,
    ratio: f64,
    split_of: Vec<String>,
    rows: rows::Navigator,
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

The window's inner size, in logical pixels, is what the layout is computed
from.

```rust
fn size(window: &tao::window::Window) -> (u32, u32) {
    let s: LogicalSize<u32> = window.inner_size().to_logical(window.scale_factor());
    (s.width, s.height)
}
```

## What is on screen

`shown` is the pages of the selected row, left first: none, one or two.
`focused` is the focused page's id.

```rust
impl Browser {
    fn shown(&self) -> Vec<String> {
        let selected = self.rows.selected();
        let row = self.rows.rows().iter().find(|r| Some(r.id.as_str()) == selected);
        row.map_or(Vec::new(), |r| r.pages().map(|p| p.id.clone()).collect())
    }

    fn focused(&self) -> Option<String> {
        self.rows.focused_page().map(|p| p.id.clone())
    }
```

## Arranging the views

`arrange` places every view, for the window's current size, whether the
pane is open, and the selected row (`layout::arrange`): the bar; the pane
if open (hidden if not); the selected row's page, full width, or its two
pages side by side at `ratio`, with the divider between them (D37, D39).
The split starts at 50/50, and goes back to it whenever what is shown
changes: the selected row, or its pages or their order. So selecting
another row and this one again resets it, as does a pair formed again in
the same row, or a restart. Every other running view is
moved off the window to the left rather than hidden: WebKit throttles a
hidden page until it all but stops, and hidden pages must keep running
(D30). A position left of the window doesn't make GTK's container ask for a
larger window.

Then the focus (D38). Every view but the focused page's is made unable to
take the keyboard, and the focused one is given it; Tab can't take it out
of that page, to another page or to the bar or the pane
(`Container::set_focusable`). The focused page is the only one that may go
full screen (`may_full_screen`, D20). In a pair, the other page is dimmed
(D56); otherwise nothing is.

While a page of the selected row is full screen, the views are arranged
for that instead (`arrange_full_screen`, below).

```rust
    fn arrange(&mut self) {
        let shown = self.shown();
        if let Some(page) = self.full_screen.clone().filter(|p| shown.contains(p)) {
            self.arrange_full_screen(&page);
            return;
        }
        let split_of: Vec<String> = self.rows.selected().map(str::to_string).into_iter().chain(shown.clone()).collect();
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
        let a = layout::arrange(w, h, self.pane_open, content);
        views::set_bounds(&self.bar, a.bar);
        let _ = self.bar.set_visible(true);
        self.divider.place(a.divider);
        match a.pane {
            Some(r) => {
                views::set_bounds(&self.pane, r);
                let _ = self.pane.set_visible(true);
            }
            None => {
                let _ = self.pane.set_visible(false);
            }
        }
        let places = [a.left, a.right];
        let focus = self.focused();
        for (id, running) in &self.running {
            match shown.iter().position(|s| s == id).and_then(|i| places[i]) {
                Some(r) => views::set_bounds(running.view(), r),
                None => views::set_bounds_offscreen(running.view(), a.area),
            }
            self.container.set_focusable(running.view(), Some(id) == focus.as_ref());
        }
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
```

## Full screen

A page may go full screen (D20), and while it is, it has the whole window
and nothing else of the browser's is on screen but the notice that Esc
exits: the bar, the pane, the divider and the dimming are hidden, and every
other view, the other page of a pair included, is moved off the window as
hidden pages are. The page keeps the keyboard, stays the one page that may
be full screen, and the notice is centred across the window as it now is.
Leaving full screen arranges
the views as before (`arrange`), since nothing about the layout was changed
but where the views were put: the pane's state, the selected row and the
split are as they were.

```rust
    fn arrange_full_screen(&mut self, page: &str) {
        let (w, h) = size(&self.window);
        let whole = Rect { x: 0, y: 0, width: w, height: h };
        let _ = self.bar.set_visible(false);
        let _ = self.pane.set_visible(false);
        self.divider.place(None);
        self.container.dim(None);
        for (id, running) in &self.running {
            if id == page {
                views::set_bounds(running.view(), whole);
            } else {
                views::set_bounds_offscreen(running.view(), whole);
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
```

`allow_full_screen` records the one page that may go full screen, and
turns full screen on in the engine for that page's view alone
(`platform::allow_full_screen`), and for the page that is full screen now,
if another: turning it off there would keep that page from leaving. A
page whose view has it off is refused at once by the engine when it asks,
and sees an error, as for any refused request. The engine's setting is the
refusal; the full-screen watch checks `may_full_screen` again when a
request arrives, in case one comes before the engine has the new setting.

```rust
    fn allow_full_screen(&mut self, page: Option<String>) {
        for (id, running) in &self.running {
            if let Running::Page(p) = running {
                let on = page.as_ref() == Some(id) || self.full_screen.as_ref() == Some(id);
                platform::allow_full_screen(&p.view, on);
            }
        }
        *self.may_full_screen.borrow_mut() = page;
    }
```

`full_screen_changed` acts on what the page's view reported. Only the page
`may_full_screen` names gets as far as `Entered`: the platform refuses any
other's request. Going full screen records the page, shows the notice and
arranges the views for it;
leaving it hides the notice and arranges the views as before. The notice
has no timer (D57): it stays until the user's next action, a key or a click
in the page, or until full screen ends. Esc is handled by the platform
(`Container::watch_full_screen`), which always leaves full screen on it,
wherever the keyboard is.

```rust
    fn full_screen_changed(&mut self, id: &str, change: platform::FullScreen) {
        match change {
            platform::FullScreen::Entered => {
                self.full_screen = Some(id.to_string());
                self.container.full_screen_notice(Some("Press Esc to exit full screen"));
                self.arrange();
            }
            platform::FullScreen::Left => {
                if self.full_screen.as_deref() == Some(id) {
                    self.full_screen = None;
                    self.container.full_screen_notice(None);
                    self.arrange();
                    self.push_bar("");
                }
            }
            platform::FullScreen::KeyPressed => self.container.full_screen_notice(None),
        }
    }
```

## Dragging the divider

Each motion of a drag moves the split so the divider is centred on the
pointer, as far as both pages keep their minimum width (`layout::ratio_at`),
and the views are arranged again, which logs `arrange`. A motion that
leaves the ratio as it was arranges nothing. The split is not saved, so
nothing is written (D39).

```rust
    fn drag_divider(&mut self, x: f64) {
        if self.shown().len() != 2 {
            return;
        }
        let (w, _) = size(&self.window);
        let ratio = layout::ratio_at(w, self.pane_open, x);
        if ratio != self.ratio {
            self.ratio = ratio;
            self.arrange();
        }
    }
```

## Routing a page's events

`resolve` turns an event's view key back into a page id, but only if the
view that sent it is still that page's running view: the page has one, and
it has the key's generation. Otherwise the event is stale, and it is logged
and dropped.

```rust
    fn resolve(&self, key: &str) -> Option<String> {
        let (id, gen) = views::parse_view_key(key)?;
        match self.running.get(id) {
            Some(r) if r.gen() == gen => Some(id.to_string()),
            _ => {
                testlog::event!("stale-event", { "key": key });
                None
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
set. The file is written whole to a temporary file beside it, synced, then
renamed over the old file, so a crash leaves the old file or the new one,
never part of one.

A write that fails is reported in the pane, once per run, and the change
stays unsaved in memory; the next save tries again.

```rust
    fn save(&mut self) {
        if self.no_save {
            return;
        }
        let text = self.rows.to_toml();
        if self.saved.as_ref() == Some(&text) {
            return;
        }
        let path = self.data.join("navigator.toml");
        let tmp = self.data.join(format!("navigator.toml.tmp-{}", std::process::id()));
        let write = || -> std::io::Result<()> {
            use std::io::Write as _;
            std::fs::create_dir_all(&self.data)?;
            let mut f = std::fs::File::create(&tmp)?;
            f.write_all(text.as_bytes())?;
            f.sync_all()?;
            std::fs::rename(&tmp, &path)
        };
        match write() {
            Ok(()) => {
                self.saved = Some(text);
                testlog::event!("navigator-saved", {});
            }
            Err(e) => {
                let _ = std::fs::remove_file(&tmp);
                eprintln!("navigator couldn't be saved: {e}");
                testlog::event!("navigator-save-failed", { "error": e.to_string() });
                if !self.save_failure_reported {
                    self.save_failure_reported = true;
                    self.pane_notice = format!("The navigator couldn't be saved ({e}).");
                    self.push_pane();
                }
            }
        }
    }
```

## Applying a change to the rows

Every user action on the rows comes through `apply`, after the navigator
has made the change. The views follow the rows: a page that is gone (closed,
D41) has its view dropped, and dropping a view destroys it; dropping a
terminal's ends its shell. A shown page without a view gets one now. If it
couldn't be built the bar says so, and the next action that shows the page
tries again. A page that was full screen when its view is dropped leaves
full screen with it, and so does the window.

Then the views are arranged, the navigator saved, and the bar and the pane
told what changed. So every user action is saved at once.

```rust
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
```

## Opening a page's view

`open` starts a page's view, with a new generation. It returns false if the
view couldn't be built.

```rust
    fn open(&mut self, id: &str) -> bool {
        let Some(page) = self.rows.page(id).cloned() else { return false };
        let gen = self.next_gen;
        self.next_gen += 1;
        let key = views::view_key(id, gen);
        match page.kind {
```

A web page gets its own `Navigator` and a content view built by
`views::build_content_view`. Before the view loads anything it is hardened
(`platform::harden_content_view`) and given the content rules; a view the
rules can't be applied to is not used. It gets a URL watch that sends
`UrlChanged` with its key, and a full-screen watch
(`Container::watch_full_screen`) that lets the page go full screen only
while `may_full_screen` names it, and logs each change and sends it as
`FullScreen`.

A page that already has an address (a saved page being selected, or a typed
one) loads it at once, as an address the user asked for: selecting a saved
page is the user asking for it.

```rust
            Kind::Page => {
                let nav = Rc::new(RefCell::new(Navigator::default()));
                let view = match views::build_content_view(&self.container, key.clone(), nav.clone(), self.proxy.clone()) {
                    Ok(v) => v,
                    Err(e) => {
                        eprintln!("content view failed: {e}");
                        testlog::event!("entry-open-failed", { "entry": id });
                        return false;
                    }
                };
                platform::harden_content_view(&view);
                if let Err(e) = self.rules.apply(&view) {
                    eprintln!("content rules failed to apply: {e}");
                    testlog::event!("entry-open-failed", { "entry": id });
                    return false;
                }
                let (proxy, url_key) = (self.proxy.clone(), key.clone());
                let watch = platform::install_url_watch(&view, move || {
                    let _ = proxy.send_event(AppEvent::View { key: url_key.clone(), event: ViewEvent::UrlChanged });
                });
                let (may, me) = (self.may_full_screen.clone(), id.to_string());
                let allow = move || may.borrow().as_deref() == Some(me.as_str());
                let (proxy, page_id) = (self.proxy.clone(), id.to_string());
                let full_screen = self.container.watch_full_screen(&view, allow, move |change| {
                    testlog::event!("full-screen", { "entry": page_id, "change": format!("{change:?}") });
                    let _ = proxy.send_event(AppEvent::View { key: key.clone(), event: ViewEvent::FullScreen(change) });
                });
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
                if !page.url.is_empty() {
                    self.navigate_user(id, &page.url);
                }
            }
```

A terminal gets a terminal view and a shell. The shell is the user's own,
unless a test hook names another program (`test_shell`, under "Test hooks"),
which the integration tests use to run a known shell or a test program. It
starts at 80 by 24; the page reports its real size as soon as it has
loaded, and again whenever it changes. The shell's output and its end are
sent as events with the view's key.

A shell that couldn't start ends its terminal as one that ended by itself
does: a `PtyExited` event is sent at once, and handled once the terminal is
running, like any other.

```rust
            Kind::Terminal => {
                let view = match views::build_terminal(&self.container, key.clone(), self.proxy.clone()) {
                    Ok(v) => v,
                    Err(e) => {
                        eprintln!("terminal view failed: {e}");
                        testlog::event!("entry-open-failed", { "entry": id });
                        return false;
                    }
                };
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
                let pty = match pty {
                    Ok(p) => Some(p),
                    Err(e) => {
                        eprintln!("shell failed to start: {e}");
                        testlog::event!("shell-failed", { "entry": id, "error": e.to_string() });
                        let how = Ended::CouldntStart(e.to_string());
                        let _ = self.proxy.send_event(AppEvent::View { key, event: ViewEvent::PtyExited(how) });
                        None
                    }
                };
                self.running
                    .insert(id.to_string(), Running::Terminal(TerminalView { gen, view, pty, pending: Some(Vec::new()) }));
                testlog::event!("entry-opened", { "entry": id, "kind": "terminal" });
            }
        }
        true
    }
```

## Telling the bar and the pane

`focused_view` is the focused page's running web page view, if the focused
page is a web page with one.

```rust
    fn focused_view(&self) -> Option<&PageView> {
        match self.running.get(&self.focused()?)? {
            Running::Page(p) => Some(p),
            _ => None,
        }
    }
```

`push_bar` sends the bar its state (`ipc::ChromeState`): the focused page's
address, split for display by `untitled::address`, whether it is loading,
whether back and forward are possible, a notice, whether the pane is open,
and whether the focused page is a terminal. Two states are for when there
is no address to show:

- `empty_page`: the focused page is an empty new page. It has no address,
  isn't loading, and was never asked for one. The bar then opens its
  address field, ready for typing.
- `nothing_shown`: no row is selected, the empty view (D54). The bar then
  shows a hint instead of an address.

A state that is the same as the last one sent, with no notice, isn't sent
again. A notice is always sent, so the same notice twice still shows.

```rust
    fn push_bar(&mut self, notice: &str) {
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
        let d = address::display(&url);
        let state = ChromeState {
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
        };
        let Ok(json) = serde_json::to_string(&state) else { return };
        if notice.is_empty() && json == self.last_bar {
            return;
        }
        testlog::event!(
            "address",
            { "url": state.url, "domain": state.domain, "notice": notice, "terminal": terminal },
        );
        self.last_bar = json.clone();
        let _ = self.bar.evaluate_script(&format!("window.ub && window.ub.update({json});"));
    }
```

`push_pane` sends the pane its state (`ipc::PaneState`): every row, with its
folder, whether it is selected, and its pages, each with its title, a
detail line (the page's host, "Empty" for a page with no host, or
"Terminal") and whether it has a running view; and the pane's notice.

```rust
    fn push_pane(&self) {
        let page = |p: &rows::Page| PanePage {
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
        };
        let rows = self
            .rows
            .rows()
            .iter()
            .map(|r| PaneRow {
                id: r.id.clone(),
                folder: r.folder.clone(),
                selected: Some(r.id.as_str()) == self.rows.selected(),
                left: page(&r.left),
                right: r.right.as_ref().map(page),
            })
            .collect();
        let state = PaneState { rows, notice: self.pane_notice.clone() };
        testlog::event!("pane", state);
        if let Ok(json) = serde_json::to_string(&state) {
            let _ = self.pane.evaluate_script(&format!("window.ub && window.ub.update({json});"));
        }
    }
```

## Loading what the user asked for

`refused_for_user` checks an address the user asked for against the request
policy, and if the policy refuses it, the bar says why. It is checked before
loading, because some addresses (`javascript:`) never reach the engine's
navigation check. What the user asked for doesn't depend on the page it
replaces, so there is no initiator.

```rust
    fn refused_for_user(&mut self, page: Option<&str>, url: &str) -> bool {
        let decision = policy::classify(url, policy::Kind::TopLevel { user_initiated: true }, None);
        let policy::Decision::Refuse(reason) = decision else { return false };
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
```

`navigate_user` checks and loads an address in a web page's view;
`load_user` loads one already checked. Loading records the address with the
page's navigator as a user action, so the navigator treats the navigation
that follows as the user's, and marks the page as having been asked for an
address.

```rust
    fn navigate_user(&mut self, id: &str, url: &str) {
        if matches!(self.running.get(id), Some(Running::Page(_))) && !self.refused_for_user(Some(id), url) {
            self.load_user(id, url);
        }
    }

    fn load_user(&mut self, id: &str, url: &str) {
        let Some(Running::Page(page)) = self.running.get_mut(id) else { return };
        page.nav.borrow_mut().user_action(url);
        page.requested = true;
        let _ = page.view.load_url(url);
    }
```

## Messages from the bar

When the bar's page says it is ready, it is sent its state, even if that is
the same as the last one sent. Toggling the pane rearranges the views.

An address typed in the bar is normalized (`address::normalize_input`) and
checked first: an address the policy refuses never reaches a page. The
navigator then says which page it goes to (`rows::Navigator::typed`): the
focused page, or with nothing selected a new page in a new row. A web page
that has a view loads it there. Any other page is given a new view by
`apply`, which loads the address the navigator gave it; so a terminal's view
is dropped first, which ends its shell (D42).

Back, forward and reload act on the focused page, and are the user's own
actions, so each is recorded with the page's navigator before the view
acts. Stop stops the load in the navigator and in the engine. The page
stays `loading` until the engine reports the stopped load finished, as
for any load: until then the engine may still give the stopped address as
its URL, which `shown_url` would otherwise take for the page's own change
(D8).

```rust
    fn handle_chrome(&mut self, message: ChromeMessage) {
        testlog::event!("chrome-message", { "message": format!("{message:?}") });
        match message {
            ChromeMessage::Ready => {
                self.last_bar.clear();
                self.push_bar("");
            }
            ChromeMessage::TogglePane => {
                self.pane_open = !self.pane_open;
                self.arrange();
                self.push_bar("");
                if self.pane_open {
                    self.push_pane();
                }
            }
            ChromeMessage::Navigate { input } => match address::normalize_input(&input) {
                Some(url) => {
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
                None => self.push_bar("Not an address. Type a web address, such as example.com"),
            },
            ChromeMessage::Back => self.go(true),
            ChromeMessage::Forward => self.go(false),
            ChromeMessage::Reload => {
                let Some(page) = self.focused_view() else { return };
                let url = page.shown_url();
                page.nav.borrow_mut().user_action(&url);
                let _ = page.view.reload();
            }
            ChromeMessage::Stop => {
                let Some(page) = self.focused_view() else { return };
                page.nav.borrow_mut().stop();
                platform::stop(&page.view);
            }
        }
    }
```

`go` goes back (or forward) in the focused page. It asks the engine where
that will go (`platform::history_url`) so the navigator can record it as
the user's action.

```rust
    fn go(&self, back: bool) {
        let Some(page) = self.focused_view() else { return };
        if let Some(url) = platform::history_url(&page.view, back) {
            page.nav.borrow_mut().user_action(&url);
        }
        let _ = if back { page.view.go_back() } else { page.view.go_forward() };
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
was validated by `ipc` like every other.

```rust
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
```

## Events from a page's view

`handle_view` acts on an event whose view `resolve` has already confirmed is
the page's running one.

A click on one of the selected row's views focuses that side (D38), and the
views are arranged again for it. A click in a page that is full screen is
also the user's action that hides the notice. A change of full screen goes
to `full_screen_changed`.

When a shell ends, its terminal closes as its close button would close it,
removing the page (D41, D53); if it ended in an error, the bar says so.

When a page's load commits, its address is the page's new address. If the
commit is of a navigation the user started (an address typed, back,
forward or reload, or a saved page selected), the navigator is saved then;
otherwise the change waits for the next save. The save is made even when
the commit leaves the page's address as it was, because the address may
already have been recorded, unsaved, before the commit: a load to the same
origin as the page showing can change the engine's address first, and
`record_url` takes that for the page's own change (see `shown_url`). A save
with nothing changed writes nothing. An address the page changed while it
loaded is shown only once the load finishes (see `shown_url`), so it is
recorded then. The cookie probe, a test hook below, runs when a load
finishes.

A change of address or history updates the bar, and records the page's
address. A title change is recorded the same way. A refusal is shown in the
bar only if the page it came from is focused.

```rust
    fn handle_view(&mut self, id: &str, event: ViewEvent) {
        match event {
            ViewEvent::Terminal(message) => self.handle_terminal(id, message),
            ViewEvent::PtyOutput(bytes) => self.handle_output(id, bytes),
            ViewEvent::Clicked => {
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
            ViewEvent::PtyExited(how) => {
                testlog::event!("shell-exited", { "entry": id, "how": format!("{how:?}") });
                self.rows.close(id);
                self.apply();
                if let Some(notice) = how.notice() {
                    self.push_bar(&notice);
                }
            }
            ViewEvent::PageLoad { started, user, url } => {
                if let Some(Running::Page(p)) = self.running.get_mut(id) {
                    p.loading = started;
                }
                testlog::event!("page-load", { "entry": id, "started": started, "user": user, "url": url });
                if started {
                    let changed = self.rows.set_url(id, &url);
                    if user {
                        self.save();
                    }
                    if changed {
                        self.push_pane();
                    }
                } else {
                    if self.record_url(id) {
                        self.push_pane();
                    }
                    probe_cookies(self, id);
                }
                self.push_bar("");
            }
            ViewEvent::UrlChanged => {
                self.push_bar("");
                if self.record_url(id) {
                    self.push_pane();
                }
            }
            ViewEvent::LoadBegan => {
                if let Some(Running::Page(p)) = self.running.get_mut(id) {
                    p.loading = true;
                }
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
```

### Terminal messages

When a terminal's page is ready, the output held for it is written, and it
takes the keyboard if it is focused. Keystrokes go to the shell, as do
resizes and acknowledgements of the output the page has written.

A paste is checked first (`untitled::paste`). An accepted paste is written to
the shell and the page told so; a refused one is not written, and the page
shows why.

```rust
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
            TerminalMessage::Paste { data } => match paste::check(&data) {
                Ok(()) => {
                    testlog::event!("paste", { "entry": id, "accepted": true, "bytes": data.len() });
                    if let Some(pty) = &t.pty {
                        let _ = pty.write(data.as_bytes());
                    }
                    let _ = t.view.evaluate_script("window.ub.pasteAccepted();");
                }
                Err(refusal) => {
                    testlog::event!("paste", { "entry": id, "accepted": false, "why": refusal.message() });
                    if let Ok(json) = serde_json::to_string(&refusal.message()) {
                        let _ = t.view.evaluate_script(&format!("window.ub.notice({json});"));
                    }
                }
            },
        }
    }
```

Shell output is held until the page is ready, and written straight to the
page after that.

```rust
    fn handle_output(&mut self, id: &str, bytes: Vec<u8>) {
        let Some(Running::Terminal(t)) = self.running.get_mut(id) else { return };
        match &mut t.pending {
            Some(pending) => pending.extend(bytes),
            None => t.write(&bytes),
        }
    }
```

### Recording a page's address

`record_url` records a web page's shown address (`shown_url`) in its page,
and returns whether that changed it.

```rust
    fn record_url(&mut self, id: &str) -> bool {
        let Some(Running::Page(p)) = self.running.get(id) else { return false };
        let url = p.shown_url();
        !url.is_empty() && self.rows.set_url(id, &url)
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

### The test shell

When `UB_TEST_SHELL` names a program, every terminal runs it instead of the
user's shell, split on spaces into its arguments. Without the hook, every
terminal runs the user's shell.

```rust
#[cfg(feature = "test-hooks")]
fn test_shell() -> Option<String> {
    std::env::var("UB_TEST_SHELL").ok()
}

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

#[cfg(not(feature = "test-hooks"))]
fn probe_cookies(_browser: &Browser, _id: &str) {}
```

### The script

`UB_TEST_SCRIPT` is a JSON list of `[ms, target, message]` steps. Each step
is run `ms` milliseconds after start. A script that isn't valid JSON of that
shape is ignored, as if there were none. `due` takes the steps whose time has
come, and `next` says when the next one is. The script is used only by
`Hooks` below, so it has no plain stand-in.

```rust
#[cfg(feature = "test-hooks")]
struct Script {
    start: Instant,
    steps: Vec<(u64, String, serde_json::Value)>,
}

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
- `paste`: text pasted into the focused terminal, as a real paste event in
  its page, so the page's own paste handling runs.
- `type`: keystrokes to the focused terminal, sent through its page as the
  page sends typed input.
- `screen`: logs the focused terminal's text, as the page reports it.
- `pane-rects`: logs where the pane's elements are, with the message as a
  label the tests can wait for. A script of the browser's own, not the pane
  page's, lists each element with a `data-ub` attribute: the attribute, its
  rectangle as `[x, y, width, height]`, and whether it can be seen (it has a
  size, and neither it nor what holds it is hidden or fully transparent).

`paste`, `type` and `screen` do nothing when the focused page isn't a
terminal.

```rust
#[cfg(feature = "test-hooks")]
fn run_script_step(browser: &mut Browser, target: &str, message: serde_json::Value) {
    let raw = message.to_string();
    match target {
        "bar" => {
            if let Some(m) = untitled::ipc::parse(&raw) {
                browser.handle_chrome(m);
            }
        }
        "pane" => {
            if let Some(m) = untitled::ipc::parse_pane(&raw) {
                browser.handle_pane(m);
            }
        }
        "pane-rects" => {
            const RECTS: &str = "[...document.querySelectorAll('[data-ub]')].map((el) => { \
                const r = el.getBoundingClientRect(); \
                const seen = r.width > 0 && r.height > 0 \
                    && el.checkVisibility({ opacityProperty: true, visibilityProperty: true }); \
                return { ub: el.dataset.ub, rect: [r.x, r.y, r.width, r.height], visible: seen }; })";
            let label = message.as_str().unwrap_or("").to_string();
            let _ = browser.pane.evaluate_script_with_callback(RECTS, move |json| {
                let items: serde_json::Value = serde_json::from_str(&json).unwrap_or_default();
                testlog::event!("pane-rects", { "label": label, "items": items });
            });
        }
        "paste" | "type" | "screen" => {
            let Some(id) = browser.focused() else { return };
            let Some(Running::Terminal(t)) = browser.running.get(&id) else { return };
            let text = serde_json::to_string(message.as_str().unwrap_or("")).unwrap_or_default();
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
                    let id = id.clone();
                    let _ = t.view.evaluate_script_with_callback("window.ub.screen()", move |screen| {
                        let text: String = serde_json::from_str(&screen).unwrap_or(screen);
                        testlog::event!("screen", { "entry": id, "text": text });
                    });
                }
            }
        }
        _ => {}
    }
}
```

### The hooks at start and on the clock

`Hooks` holds the hooks that run on a clock: the script, and the time the
browser is to exit. `Hooks::start` is called once the browser has launched,
and runs the hooks that act at start:

- `UB_START_URL`: an address loaded at start, as if typed into the bar.
- `UB_TEST_CHROME_NAV`: a URL the bar's own view is told to load, so the
  tests can check that the bar refuses to leave its page.
- `UB_EXIT_AFTER_MS`: the browser exits this many milliseconds after start,
  saving first, so a test run ends by itself.

```rust
#[cfg(feature = "test-hooks")]
struct Hooks {
    script: Script,
    exit_at: Option<Instant>,
}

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
```

`pass` is called at the start of every pass of the event loop, and says how
the loop is to wait next. It runs the script's steps that are due. Once the
exit time has passed, it writes the navigator, logs the exit and returns
`ControlFlow::Exit`. Otherwise the loop sleeps until the earliest deadline
left (the next step, or the exit), or until the next event if there is
none. `platform::wake_at` is asked to wake the loop at that deadline too,
because tao's GTK loop doesn't honour the deadline by itself (see
`platform/linux.md`).

```rust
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
                platform::wake_at(t);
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

## Starting the browser

First of all, `main` catches termination signals (SIGTERM, SIGINT, SIGHUP;
`platform::catch_termination`), so that from the first line of `main` a
signal no longer ends the process outright. (One that arrives before
`main`, while the program is still being loaded, still does.) Then it builds the event loop, and as
soon as the loop's proxy exists, a signal is made to send `AppEvent::Quit`
through it (`Termination::on`), with no timer or polling (see
`platform/linux.md`). A signal that came before that, or comes during the
rest of startup (while the content rules compile, say), is not lost. A
signal whose GLib source is ready before the content rules' wait finishes
iterating the main context has its `Quit` sent there, and it waits in the
loop's queue. Otherwise its source waits until the loop iterates the main
context, which dispatches it and sends `Quit`. Either
way the loop handles it in its turn, once startup is done. Startup then finishes as usual, so quitting saves
whatever there is to save by then and exits with status 0, as at any other
time; nothing is quit half-built.

Then `main` builds the window, at 1200 by 800 and no smaller than the
layout's minimum.

```rust
fn main() {
    let termination = platform::catch_termination();
    let event_loop = EventLoopBuilder::<AppEvent>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    let quit = proxy.clone();
    termination.on(move || {
        let _ = quit.send_event(AppEvent::Quit);
    });
    let window = Rc::new(
        WindowBuilder::new()
            .with_title("Untitled Browser")
            .with_inner_size(LogicalSize::new(1200.0, 800.0))
            .with_min_inner_size(LogicalSize::new(layout::MIN_WIDTH as f64, layout::MIN_HEIGHT as f64))
            .build(&event_loop)
            .expect("window"),
    );
    let container = platform::Container::new(&window);
    let data = data_dir();
```

The old site-data folder is deleted before anything else is read or written
(`delete_old_site_data`, under "Small pieces").

```rust
    delete_old_site_data(&data);
```

The content rules are compiled once, into the data folder. Without them the
request policy can't hold for what pages load (their subresources), so the
browser refuses to show web content rather than run without them: it exits.

```rust
    let rules = match platform::compile_content_rules(&content_rules::rules_json(), &data.join("content-rules")) {
        Ok(r) => r,
        Err(e) => {
            eprintln!("content rules failed to compile: {e}");
            testlog::event!("content-rules-failed", { "error": e });
            std::process::exit(2);
        }
    };
    testlog::event!("content-rules-installed", {});
```

### Reading the navigator

The navigator is read from its file (`rows::Navigator::from_toml`, which
also reads version 1), along with what the file holds as the navigator
would write it, so an unchanged navigator is never rewritten. No file is an
empty navigator. A file that can't be read, or can't be parsed, is
kept aside, not lost (D31): it is renamed with a timestamp, the navigator
starts empty, and the pane says so. If it can't even be moved aside, the
navigator is never saved this run, so the file is never written over.

```rust
    let path = data.join("navigator.toml");
    let mut pane_notice = String::new();
    let mut no_save = false;
    let read = match std::fs::read_to_string(&path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok((rows::Navigator::new(), None)),
        Err(e) => Err(e.to_string()),
        Ok(text) => rows::Navigator::from_toml(&text)
            .map(|rows| {
                let saved = rows.to_toml();
                (rows, Some(saved))
            })
            .map_err(|damaged| damaged.0),
    };
    let (rows, saved) = match read {
        Ok(read) => read,
        Err(why) => {
            let stamp = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(0);
            let kept = data.join(format!("navigator.toml.damaged-{stamp}"));
            let kept_name = kept.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
            pane_notice = match std::fs::rename(&path, &kept) {
                Ok(()) => format!(
                    "Your saved navigator couldn't be read ({why}). It was kept as {kept_name}, and the navigator starts empty."
                ),
                Err(e) => {
                    no_save = true;
                    format!(
                        "Your saved navigator couldn't be read ({why}) or moved aside ({e}). \
                         The navigator starts empty, and changes won't be saved until the browser restarts."
                    )
                }
            };
            testlog::event!("navigator-damaged", { "kept": kept, "saving": !no_save });
            (rows::Navigator::new(), None)
        }
    };
```

### The views and the state

The bar and the pane are built, and the divider, which sends each motion of
a drag to the event loop; they are placed, and the pane hidden unless it is
open, at launch below. Generations start at 1.

```rust
    let bar = views::build_bar(&container, proxy.clone()).expect("navigation bar");
    let pane = views::build_pane(&container, proxy.clone()).expect("menu pane");
    let drag = proxy.clone();
    let divider = container.add_divider(move |x| {
        let _ = drag.send_event(AppEvent::Divider(x));
    });
    let mut browser = Browser {
        window: window.clone(),
        container,
        rules,
        proxy: proxy.clone(),
        data,
        bar,
        pane,
        pane_open: false,
        divider,
        ratio: 0.5,
        split_of: Vec::new(),
        rows,
        running: HashMap::new(),
        full_screen: None,
        may_full_screen: Rc::default(),
        pane_notice,
        last_bar: String::new(),
        next_gen: 1,
        saved,
        no_save,
        save_failure_reported: false,
    };
```

At launch nothing is selected and nothing runs: the empty view (D54). If
reading the navigator left a notice, the pane opens so that the user sees
it. The views are placed; the bar and the pane are sent their state when
their pages say they are ready. Then the test hooks start (in a plain
build, nothing happens).

```rust
    browser.pane_open = !browser.pane_notice.is_empty();
    browser.arrange();
    let mut hooks = Hooks::start(&mut browser);
```

## The event loop

The browser uses no timer: everything it does is driven by an event, so the
loop sleeps until the next one (`ControlFlow::Wait`). A termination signal
(SIGTERM, SIGINT or SIGHUP) becomes one of those events too, `AppEvent::Quit`
(see "Starting the browser"). Only the test hooks
work on a clock, and each pass of the loop first gives them their turn
(`Hooks::pass`), which says how the loop is to wait. In a plain build that
is always `Wait`. Once a test run's exit time has passed, the hooks have
written the navigator and the loop ends, without handling the event.

```rust
    event_loop.run(move |event, _target, control_flow| {
        *control_flow = hooks.pass(&mut browser);
        if *control_flow == ControlFlow::Exit {
            return;
        }
```

The events themselves:

- Closing the window writes the navigator, including any change a page made
  that no save has written yet, and ends the loop.
- `Quit` does the same: so a termination signal saves the navigator and
  ends the browser with status 0, as closing the window does.
- A resize rearranges the views, and logs the window's size with the
  bounds the bar and the selected row's left (or only) view actually got,
  for the tests.
- Messages from the bar and the pane go to their handlers, and a motion
  of the divider to `drag_divider`.
- An event from a page's view or shell is resolved by its key, and
  dropped if stale.

```rust
        match event {
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => {
                browser.save();
                *control_flow = ControlFlow::Exit
            }
            Event::WindowEvent { event: WindowEvent::Resized(physical), .. } => {
                let physical: PhysicalSize<u32> = physical;
                let logical: LogicalSize<u32> = physical.to_logical(browser.window.scale_factor());
                browser.arrange();
                let applied = |v: &WebView| {
                    v.bounds().ok().map(|b| {
                        let size = b.size.to_logical::<f64>(browser.window.scale_factor());
                        let pos = b.position.to_logical::<f64>(browser.window.scale_factor());
                        serde_json::json!([pos.x, pos.y, size.width, size.height])
                    })
                };
                let left = browser.shown().first().and_then(|id| browser.running.get(id)).and_then(|r| applied(r.view()));
                testlog::event!(
                    "layout",
                    {
                        "width": logical.width, "height": logical.height,
                        "bar": applied(&browser.bar), "content": left,
                    },
                );
            }
            Event::UserEvent(AppEvent::Quit) => {
                browser.save();
                testlog::event!("quit", {});
                *control_flow = ControlFlow::Exit
            }
            Event::UserEvent(AppEvent::Chrome(message)) => browser.handle_chrome(message),
            Event::UserEvent(AppEvent::Pane(message)) => browser.handle_pane(message),
            Event::UserEvent(AppEvent::Divider(x)) => browser.drag_divider(x),
            Event::UserEvent(AppEvent::View { key, event }) => {
                if let Some(id) = browser.resolve(&key) {
                    browser.handle_view(&id, event);
                }
            }
            _ => {}
        }
    });
}
```
