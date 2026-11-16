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
  sized inside it, the dimming of an unfocused view, and the divider
  between the two pages of a pair;
- **building a content view**, with the engine's report of the main
  frame's load where it gives one, and the anchoring script in the
  engine's isolated world (D127);
- which view was **clicked**, keeping the **focus** on one view, and
  refusing **drags** from outside a trusted view;
- the **content rules**: compiling the local-network guard's
  content-blocking rules (see `viewer.md`) and attaching them to a
  content view;
- **engine settings** wry doesn't expose, which harden a content view;
- a page going **full screen** (only the shown, focused page, D20) and
  leaving it, the engine's own way (D66);
- following a view's **address and history**;
- **stopping a load**, and, in a test-hooks build, waking the event loop at
  a deadline and giving a content view fake capture devices;
- **termination signals** (SIGTERM, SIGINT, SIGHUP), turned into a call the
  event loop hears about, so the browser can save and exit cleanly.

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
its `build`, `dim`, `add_divider`, `set_focusable` and
`watch_full_screen`), `place`, `Divider`
(with its `place`), `build_content`, `on_click`, `guard_drags`,
`ContentRules` and `compile_content_rules`, `harden_content_view`,
`allow_full_screen`, `FullScreenWatch`, `FULL_SCREEN_OWN_WINDOW`,
`in_own_full_screen_window`,
`install_url_watch` and
`UrlWatch`, `current_url`, `load_url`, `is_loading`, `stop`, only when the `test-hooks` feature is on `wake_at` and
`mock_capture`, and
`catch_termination` (with its `Termination`). Where a platform can't do
what an item asks, the item does less, and its file says so. What the
platforms report back of full screen, `FullScreen`, is the same on both,
so it is defined once, below.

Both platforms compile the content rules by handing them to WebKit and
waiting for its answer. The browser shows no web content before the rules
are in place (`main.rs` exits if they don't compile), so the launch waits
for that answer, however long it takes: the wait is woken by WebKit's
callback, with no clock and no time limit (D57).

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

### What the platforms report

`FullScreen` is what `main.rs` hears of full screen: a page entering it,
and leaving it.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FullScreen {
    Entered,
    Left,
}
```

## Events

Every view and shell reports to `main.md`'s event loop as an `AppEvent`,
sent through tao's proxy. They are defined here, beside the views that send
them, so the wrapper never names anything of `main`'s. An event from a
page's view or shell carries its view key (under "View keys").

Besides the views' own, two events come from outside them: `Divider`, sent on every
motion of a drag of the divider, with the pointer's x in the window; and
`Quit`, sent when the operating system asks the browser to end (a
termination signal; see "The program" in `main.md`). A test-hooks build
has one more, `Step`: a step of the tests' live script (`main.md`, "Live
steps"), a target and its message; a plain build has no such event.

```rust
#[derive(Debug)]
pub enum AppEvent {
    Chrome(ChromeMessage),
    Pane(PaneMessage),
    View { key: ViewKey, event: ViewEvent },
    Divider(f64),
    Quit,
    #[cfg(feature = "test-hooks")]
    Step(String, serde_json::Value),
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
- `UrlChanged`: a page's address, its history, or whether it is loading
  changed, including changes made without loading (`history.pushState`, a
  hash change).
- `Title`: a page's title changed.
- `FullScreen`: a page went full screen or left it (`FullScreen`, above).
- `PtyOutput`: a shell wrote output.
- `PtyExited`: a shell ended, or couldn't start.

```rust
#[derive(Debug)]
pub enum ViewEvent {
    Terminal(TerminalMessage),
    Clicked,
    PageLoad { started: bool, user: bool, url: String },
    Refused(&'static str),
    UrlChanged,
    Title(String),
    FullScreen(FullScreen),
    PtyOutput(Vec<u8>),
    PtyExited(Ended),
}
```

## Views: building the web views, by trust

Every web view in the window is built here, and this is where web content
is kept apart from the browser's trusted code (D7). Views come in two kinds:

- **Trusted views** are the browser's own: the navigation bar, the menu
  pane and the terminals. They load only pages bundled into the browser,
  served from the browser's own `app` scheme with a strict
  Content-Security-Policy. Each gets a message bridge to Rust, and every
  message it sends is validated (by `ui.md` for the bar and the pane, by
  `viewer.md` for a terminal) and dropped if it isn't valid. They never navigate away from that page, refuse
  drags from outside (D45), open no windows, have no developer tools, and
  keep no data on disk (D28).
- **Content views** show web pages, and are untrusted. They have no message
  bridge of any kind, so no website has a path to the Rust side, the
  toolbar or the shell. Every navigation they make goes through the request
  policy (D20, `viewer.md`), pop-ups and downloads are refused, and each has
  a site-data store of its own, in memory only (D46).

The bridge is made in one place only, `build_trusted_view`, and the bar,
the pane and the terminals are all built through it. `tests/no_bridge.rs`
holds this section to that: it fails if `build_content_view` ever gains a
message handler or a custom scheme, or if a bridge is made anywhere else.
So every setting a content view's builder is given stays in the body of
`build_content_view` itself, where that test reads it. The handlers' own
work doesn't: it lives in `refuse_new_window`, `refuse_download`,
`pass_title` and `record_page_load`, and the bridge's
in `deliver`. The test follows the calls: it reads `build_content_view`,
each platform's `build_content`, and every function in the same file that
they call, directly or through each other, so that work is checked too.

Two more layers sit outside this section. `main.rs` hardens each content view
(`wrapper::harden_content_view`) and attaches the content-blocking rules
that keep a public page's own requests off the local network
(`wrapper::ContentRules`, D60), both before the view loads anything.

After the trusted views and the content views, the section names the
views of pages by key, reports clicks on them, and last places views in
the window. These are the outside names it uses: wry's builder and its
handlers' types, the event loop's events, the test log, and the UI's and
the viewer's checks.

```rust
use std::borrow::Cow;
use std::cell::RefCell;
use std::path::PathBuf;
use std::rc::Rc;

use tao::event_loop::EventLoopProxy;
use wry::http::{header, Request, Response};
use wry::{NewWindowFeatures, NewWindowResponse, PageLoadEvent, WebView, WebViewBuilder};

use crate::testlog;
use untitled::ui::{ChromeMessage, PaneMessage, ViewNavigator};
use untitled::viewer::{Ended, TerminalMessage};
use untitled::{ui, viewer};
```

### Trusted views

`build_trusted_view` builds a view on one bundled page, and is the only
place a message bridge is made. Every part of the builder below is part of
the trusted view's contract (D7):

- **Data.** The view is incognito: it keeps no cookies, storage or cache on
  disk, and shares nothing with the websites' store (D28). Its developer
  tools are off.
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
  wry's drag-and-drop handler returns `true` on the bar and the terminals,
  which blocks the system's handling of anything dropped from inside, too.
  On the pane it returns `false`, so drags that start in the pane reach its
  page (D45; spike T1).
- **New windows** are denied.

```rust
pub fn build_trusted_view(
    container: &Container,
    page: &'static str,
    name: &'static str,
    proxy: EventLoopProxy<AppEvent>,
    setup: Option<String>,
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
        .with_drag_drop_handler(move |_| page != PANE_PAGE)
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny);
    let view = container.build(builder)?;
    crate::wrapper::guard_drags(&view, move || testlog::event!("drag-refused", { "view": name }));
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

The three trusted views differ only in their page, their name, their
parser, and the event their messages become. The bar's messages become
`AppEvent::Chrome`, the pane's `AppEvent::Pane`.

```rust
pub fn build_bar(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    build_trusted_view(container, BAR_PAGE, "bar", proxy, None, |raw| ui::parse(raw).map(AppEvent::Chrome))
}

pub fn build_pane(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    build_trusted_view(container, PANE_PAGE, "pane", proxy, None, |raw| ui::parse_pane(raw).map(AppEvent::Pane))
}
```

There can be several terminals, so a terminal's messages carry its view key
(below), through `to`, to tell `main.rs` which terminal sent them. Clicks
on it are reported like a content view's.

The terminal page is told the paste size limit by its setup script, which
defines a frozen `window.ubLimits` before the page runs. The page then
refuses an oversized paste itself, with the same limit the viewer holds the
messages to (`viewer::MAX_PASTE_BYTES`), so the two can't disagree.

```rust
pub fn build_terminal(container: &Container, to: &ViewSender) -> wry::Result<WebView> {
    let limits = format!("window.ubLimits = Object.freeze({{ maxPaste: {} }});", viewer::MAX_PASTE_BYTES);
    let setup = format!("{limits}\n{}", terminal_test_hooks());
    let me = to.clone();
    let view = build_trusted_view(container, TERMINAL_PAGE, "terminal", to.proxy.clone(), Some(setup), move |raw| {
        viewer::parse_terminal(raw).map(|message| me.event(ViewEvent::Terminal(message)))
    })?;
    report_clicks(&view, to);
    Ok(view)
}
```

In a test-hooks build the setup script also carries the terminal's test
hook, `assets/terminal/test-hooks.js`, which gives the page a
`window.ub.screen()` for the integration tests to read the terminal's text
with. The shipped page has no such function, and a plain build doesn't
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

The three pages trusted views load, by their path on that origin:

```rust
const BAR_PAGE: &str = "/index.html";
const PANE_PAGE: &str = "/pane.html";
const TERMINAL_PAGE: &str = "/terminal.html";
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
the browser with `include_bytes!`, so nothing is read from disk at run time.
Each file comes with its content type and the Content-Security-Policy it is
served with:

- The bar and the pane are single, self-contained pages. Their policy,
  `PAGE_CSP`, allows nothing to load (`default-src 'none'`) except the
  styles and scripts written inline in the page itself.
- The terminal page loads the vendored xterm.js, its fit add-on and its
  stylesheet (`assets/terminal/vendor/`) from the same origin, so its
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
        BAR_PAGE => (include_bytes!("../../assets/chrome/index.html"), HTML, PAGE_CSP),
        PANE_PAGE => (include_bytes!("../../assets/chrome/pane.html"), HTML, PAGE_CSP),
        TERMINAL_PAGE => (include_bytes!("../../assets/terminal/terminal.html"), HTML, TERMINAL_CSP),
        "/terminal/xterm.js" => (include_bytes!("../../assets/terminal/vendor/xterm.js"), "text/javascript", TERMINAL_CSP),
        "/terminal/addon-fit.js" => {
            (include_bytes!("../../assets/terminal/vendor/addon-fit.js"), "text/javascript", TERMINAL_CSP)
        }
        "/terminal/xterm.css" => (include_bytes!("../../assets/terminal/vendor/xterm.css"), "text/css", TERMINAL_CSP),
        _ => return None,
    })
}
```

### Content views

`build_content_view` builds one content view; `to` sends its events with
its view key, and `nav` is the navigator it shares with `main.rs`. It must never get a message
handler.

The view is built incognito, which gives it a site-data store of its own,
in memory only (D46; spike T4). It is built with no URL: nothing loads
until `main.rs` navigates it, after it has hardened the view and attached
the content rules, and after the hooks below are in place.

The builder is given, in order, the handlers below: new windows and
downloads refused, titles passed on, page loads recorded, and every
navigation judged. Every navigation, of the page and of its frames (the
engine doesn't tell them apart), goes through wry's navigation handler to
`judge`, except one WebKit reports with no request or no URL: wry 0.57.1
then leaves the decision to WebKit's default, which allows it.

Then the platform builds the view (`wrapper::build_content`), with what to
do when the main frame's load fails, where the platform reports that
(Linux): the failure is logged, and ends the mark of the user's navigation
in the navigator (`ui.md`). The platform also gives the view the anchoring
script, in an isolated world (below). Last, clicks on the view are reported.

```rust
pub fn build_content_view(container: &Container, to: &ViewSender, nav: Rc<RefCell<ViewNavigator>>) -> wry::Result<WebView> {
    let judged = to.clone();
    let builder = WebViewBuilder::new()
        .with_incognito(true)
        .with_new_window_req_handler(refuse_new_window(to))
        .with_download_started_handler(refuse_download(to))
        .with_document_title_changed_handler(pass_title(to))
        .with_on_page_load_handler(record_page_load(to, &nav))
        .with_navigation_handler(move |url| judge(&judged, url));
    let failed = to.clone();
    let view = crate::wrapper::build_content(container, builder, move || {
        testlog::event!("main-load-failed", { "entry": failed.key.page });
        nav.borrow_mut().cancel();
    })?;
    report_clicks(&view, to);
    Ok(view)
}
```

A new window is refused, the event loop is told so that the bar can say
why, and the refusal is logged. A pop-up stays refused until allowed
pop-ups arrive (D12, G2: the view in M4, the banner in M5).

```rust
fn refuse_new_window(to: &ViewSender) -> impl Fn(String, NewWindowFeatures) -> NewWindowResponse + 'static {
    let to = to.clone();
    move |url, _| {
        testlog::event!("new-window-refused", { "entry": to.key.page, "url": url });
        to.send(ViewEvent::Refused("Refused: the page tried to open a new window"));
        NewWindowResponse::Deny
    }
}
```

A download is refused the same way, until open decision G9 settles where
downloads go (milestone M4).

```rust
fn refuse_download(to: &ViewSender) -> impl Fn(String, &mut PathBuf) -> bool + 'static {
    let to = to.clone();
    move |url, _path: &mut PathBuf| {
        testlog::event!("download-refused", { "entry": to.key.page, "url": url });
        to.send(ViewEvent::Refused("Refused: downloads aren't available yet"));
        false
    }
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

```rust
fn record_page_load(to: &ViewSender, nav: &Rc<RefCell<ViewNavigator>>) -> impl Fn(PageLoadEvent, String) + 'static {
    let (to, nav) = (to.clone(), nav.clone());
    move |event, url| {
        let started = matches!(event, PageLoadEvent::Started);
        let user = started && nav.borrow_mut().commit(&url);
        to.send(ViewEvent::PageLoad { started, user, url });
    }
}
```

`judge` is called for every navigation of a content view that has a URL,
whoever started it. It checks the URL with the request policy
(`viewer::check`, as not typed), logs the outcome for the tests, and
returns whether the navigation may go ahead. A refusal is also sent to the
event loop with its reason, so the bar can say why the page didn't go
where it tried to.

```rust
fn judge(to: &ViewSender, url: String) -> bool {
    let decision = viewer::check(&url, false);
    testlog::event!("navigation", { "entry": to.key.page, "url": url, "decision": format!("{decision:?}") });
    match decision {
        viewer::Decision::Allow => true,
        viewer::Decision::Refuse(reason) => {
            to.send(ViewEvent::Refused(reason.notice()));
            false
        }
    }
}
```

### Keeping what's under the pointer still

Pages that load in parts move what the user is about to click, sometimes
on purpose, so that the click lands on an ad. WebKit's own scroll
anchoring is experimental, private on macOS, and anchors to what WebKit
picks rather than to the pointer, so the browser does it itself (D127,
refined by D132: if the mouse isn't moving, neither is the thing it's on).
While the pointer is over anything on a page, clickable or not, content
added or resized above it scrolls the page by the same amount, and the
thing stays where it was on screen. Inside a scrolling panel it stays
still whichever changed: content changing above it inside the panel
scrolls the panel, and content changing above the panel scrolls the page.
An embedded frame is one thing on its page, so the frame stays still.
Content below moves nothing, and the user's own scrolling is left alone.
And a click lands only on what was under the pointer when it last moved
(D135): if the page removed, replaced or wrapped that thing under a still
pointer (a button swapped for an ad, with nothing moving), the click is
ignored, and any movement of the pointer learns what is under it again,
as does the user's own scrolling (D140). A legitimate change costs at most
one more click.

It is done by a small script of the browser's,
`assets/content/anchoring.js`, which every content view runs in every
frame, from the start of each document, never in a trusted view: the
click guard in every frame, the anchoring in the top-level frame only. It
runs in the engine's isolated world, not the page's: on Linux a named
WebKitGTK script world, on macOS a named `WKContentWorld`. The two worlds
share the DOM, and nothing else: the page's scripts can't see the
script's names, and anything the page puts on `window` or on the DOM's
prototypes (its own wrappers of `getBoundingClientRect` or `scrollBy`, say)
isn't what the script calls. The script has no message handler and sends
nothing to the browser; it only reads the page's layout, scrolls it, and
stops pointer events. This is the one exception to D7's "nothing of ours
in a web page", and the reason it is narrow.

Every listener of the script's is on the window, in the capture phase, so
it runs before any listener of the page's. A page that rewrites itself
with `document.open()` takes those listeners away, and WebKit then runs the
script afresh for the rewritten document, so the script needs nothing of
its own for it (the anchoring scenario's runs after `document.open()` show
it; a copy that put its listeners back as well made two copies anchor,
scrolling twice as far).

How the anchoring works, all of it on the engine's own callbacks, with no
clock:

- When the pointer reaches an element (`mouseover`), the script holds that
  element, whatever it is (an `iframe` element included), and takes its
  places: one for each scrolling element around it (an element whose
  `overflow-y` lets it scroll: `auto`, `scroll`, `hidden` or `overlay`),
  innermost first, and one for the page. Each place is where the element,
  or the next scrolling element out that holds it, sits in that scroller's
  content: its top less the scroller's, plus the scroller's own scroll
  (for the page, its top in the viewport plus the window's scroll). A
  scroll doesn't change that; a change of layout above it, inside that
  scroller, does.
- After any change to the page (a `MutationObserver` on the whole document,
  called as soon as the script that made the change has finished, and so
  before the engine draws the change), after any change of size of an
  element before the held one (a `ResizeObserver` on every earlier sibling
  of the element and of each of its ancestors, called after the engine
  lays out and before it draws: a CSS transition or animation, a web font,
  an image or video taking its size, none of which changes the DOM), and
  after any resource of the page finishes loading, each scroller,
  innermost first, is scrolled by as much as its place moved, and the
  places are taken again. So a change inside a panel scrolls the panel,
  and one above the panel scrolls the page. A change made in the page's
  own `mouseover` of the element is caught the same way, since the places
  were taken before the page's listener ran. The `ResizeObserver` watches
  only what it hasn't yet, so its first call for each element, which it
  always makes, comes once.
- After any scroll, the page's or an element's, the places are taken
  again, so no scroll is undone by the next change. When the pointer
  leaves the page, or the held element is no longer in the page, nothing
  is held.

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
  swapped in). A frame starts that way. So does a page the engine runs the
  script in again after `document.open()`: the script leaves a mark on its
  world's window, which the rewrite keeps and the page can't see, and
  finding it means a restart, not a load (the anchoring scenario's run
  under a never-moving pointer fails without it). A top-level page that
  has just loaded can't know where the pointer stopped, so its first event
  stands in for the stop and teaches what it reports.
- With the element the script keeps the links, buttons and forms it is
  in (`a`, `area`, `button`, `input`, `select`, `textarea`, `label`,
  `summary`, `form`, itself among them): a page that wraps it in a new
  link or form changes those.
- The user's own action that moves things under a still pointer is a
  scroll they start: a trusted `wheel` turn, or a scrolling key (Page
  Up or Down, the arrows, Home, End, Space; not in a field, nor Space on a
  button), that something it is over can take in its direction (a
  scrolling element whose `overflow-x` or `overflow-y`, by the turn's
  axis, lets it scroll, or the page, with room left), and that the page
  doesn't cancel. Whether the page cancels it is known only after the
  page's own listeners: a listener the script adds while the event is in
  its capture phase runs in the window's bubble phase after every one the
  page had, and looks only at that event. The first `scroll` then begins
  the action, and its `scrollend` ends it: what is under the pointer is
  taken once, at the pointer's place (`elementFromPoint`), and learning
  stops again. A turn or key that comes while the scroll goes on carries
  the action past that `scrollend`, to the scroll it goes on with: WebKit
  can end one scroll of a quick series of turns and then scroll on for
  the next (the anchoring scenario's wheel run saw it, the next scroll
  untaught, in one run of two). A move or a press during that scroll ends nothing of it;
  before any scroll has begun, it ends the waiting, since nothing began.
  A wheel turn that scrolls nothing teaches nothing, since nothing
  moved; nor does a scroll the page makes itself. A key that scrolls
  nothing (typing, or a key the page cancelled) is the user doing
  something too: at its `keyup`, what is under the pointer is taken once
  (a suggestion a field shows as the user types, say), unless the page
  scrolled while the key was held. (The anchoring scenario checks a move during
  the user's scroll in a simulation, `/anchor-sim`, which runs this
  script against stand-in events: WebKit gives the page no pointer
  motion while a wheel scroll it runs goes on.)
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
small move before a click. Between the user's scrolling key or wheel
turn and the first `scroll` it makes, a scroll the page makes is taken as
the user's; so is one the page makes during the user's scroll. And a
change of an
element's own link or handlers, with the element and its links, buttons
and forms the same, still gets the click (the Human to rule).

What it doesn't do, each left open: an element held when it is removed or
replaced is let go for anchoring, not followed to what replaced it (D132
leaves it open; D135's guard covers the click); what moves inside an
embedded frame's own page is not anchored (D132 leaves it for later); and
after a scroll the script holds whatever the engine's own pointer events
next report, nothing more.

`tests/no_timers.rs` reads the script, since it is built in with
`include_bytes!` from this file. The isolated world's name is the same on
both platforms.

```rust
const ANCHORING_WORLD: &str = "untitled-anchoring";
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

A click on a content view or a terminal is reported by the platform
(`wrapper::on_click`) and sent to the event loop as `Clicked`, with the
view's key, so `main.rs` can move the focus to it (D38).

```rust
fn report_clicks(view: &WebView, to: &ViewSender) {
    let to = to.clone();
    crate::wrapper::on_click(view, move || to.send(ViewEvent::Clicked));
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
    place_at(view, r.x as i32, r.y as i32, r);
}
```

```rust
pub fn set_bounds_offscreen(view: &WebView, r: ui::Rect) {
    place_at(view, -(r.width as i32) - 100, r.y as i32, r);
}
```

`place_at` gives a view the size of `r` at a position that may differ from
`r`'s own. It sets the bounds through wry and then calls `wrapper::place`,
which on Linux also moves the view in its GTK container, because wry's
bounds alone don't stay put there (`wrapper/linux.md`); on macOS it does
nothing. wry's `set_bounds` returns a result but never an error on either
platform (wry 0.57.1), so there is nothing to handle, and it is dropped.

```rust
fn place_at(view: &WebView, x: i32, y: i32, r: ui::Rect) {
    let rect = wry::Rect {
        position: wry::dpi::LogicalPosition::new(x, y).into(),
        size: wry::dpi::LogicalSize::new(r.width, r.height).into(),
    };
    let _ = view.set_bounds(rect);
    crate::wrapper::place(view, x, y, r.width as i32, r.height as i32);
}
```
