# Views: building the web views, by trust

Every web view in the window is built here, and this is where web content
is kept apart from the browser's trusted code (D7). Views come in two kinds:

- **Trusted views** are the browser's own: the navigation bar, the menu
  pane and the terminals. They load only pages bundled into the browser,
  served from the browser's own `app` scheme with a strict
  Content-Security-Policy. Each gets a message bridge to Rust, and every
  message it sends is validated (by `ipc.rs`) and dropped unless it came
  from the view's own page. They never navigate away from that page, refuse
  drags from outside (D45), open no windows, have no developer tools, and
  keep no data on disk (D28).
- **Content views** show web pages, and are untrusted. They have no message
  bridge of any kind, so no website has a path to the Rust side, the
  toolbar or the shell. Every navigation they make goes through the request
  policy (D20, `navigation.rs` and `policy.rs`), pop-ups and downloads are
  refused, and each has a site-data store of its own, in memory only (D46).

The bridge is made in one place only, `build_trusted_view`, and the bar,
the pane and the terminals are all built through it. `tests/no_bridge.rs`
holds this file to that: it fails if `build_content_view` ever gains a
message handler or a custom scheme, or if a bridge is made anywhere else.

Two more layers sit outside this file. `main.rs` hardens each content view
(`platform::harden_content_view`) and attaches the content-blocking rules
that enforce the request policy for everything a page loads
(`platform::ContentRules`), both before the view loads anything.

This file also places views in the window, names the views of pages by
key, and reports clicks on them.

```rust
use std::borrow::Cow;
use std::cell::RefCell;
use std::rc::Rc;

use tao::event_loop::EventLoopProxy;
use wry::http::{header, Request, Response};
use wry::{NewWindowResponse, PageLoadEvent, WebView, WebViewBuilder};

use crate::platform::{Container, MainLoad};
use crate::testlog;
use crate::{AppEvent, ViewEvent};
use untitled::navigation::{NavInfo, Navigator};
use untitled::{ipc, layout, policy};
```

## The bundled pages

Bundled pages are served from the origin `app://localhost`: the `app`
scheme, which only trusted views register, on the host `localhost`. The host
and the origin are macros rather than constants because `concat!` only
accepts literals, and the terminal's Content-Security-Policy below is built
from the origin at compile time.

```rust
macro_rules! host {
    () => {
        "localhost"
    };
}
macro_rules! origin {
    () => {
        concat!("app://", host!())
    };
}
const ORIGIN: &str = origin!();
```

The three pages trusted views load, by their path on that origin:

```rust
const BAR_PAGE: &str = "/index.html";
const PANE_PAGE: &str = "/pane.html";
const TERMINAL_PAGE: &str = "/terminal.html";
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

Any other path is not a bundled file.

```rust
fn bundled(path: &str) -> Option<(&'static [u8], &'static str, &'static str)> {
    const PAGE_CSP: &str = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'";
    const TERMINAL_CSP: &str =
        concat!("default-src 'none'; style-src ", origin!(), " 'unsafe-inline'; script-src ", origin!(), " 'unsafe-inline'");
    const HTML: &str = "text/html; charset=utf-8";
    Some(match path {
        BAR_PAGE => (include_bytes!("../assets/chrome/index.html"), HTML, PAGE_CSP),
        PANE_PAGE => (include_bytes!("../assets/chrome/pane.html"), HTML, PAGE_CSP),
        TERMINAL_PAGE => (include_bytes!("../assets/terminal/terminal.html"), HTML, TERMINAL_CSP),
        "/terminal/xterm.js" => (include_bytes!("../assets/terminal/vendor/xterm.js"), "text/javascript", TERMINAL_CSP),
        "/terminal/addon-fit.js" => {
            (include_bytes!("../assets/terminal/vendor/addon-fit.js"), "text/javascript", TERMINAL_CSP)
        }
        "/terminal/xterm.css" => (include_bytes!("../assets/terminal/vendor/xterm.css"), "text/css", TERMINAL_CSP),
        _ => return None,
    })
}
```

The `include_bytes!` paths are relative to the file the macro is in. The
generated file is `tangled/views.rs`, one level below the package root just
as `src/views.rs` was, so `../assets/` still names the package's `assets`
folder.

`serve` answers every request on the `app` scheme. A request is served only
if its host is `localhost` and its path is a bundled file; anything else
gets a plain 404. Every response carries a Content-Security-Policy, the 404
included (`default-src 'none'`), so nothing served on the scheme is ever
without one.

```rust
fn serve(request: Request<Vec<u8>>) -> Response<Cow<'static, [u8]>> {
    let ours = request.uri().host() == Some(host!());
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

## Placing views

The layout (`layout.md`) gives each view a rectangle in logical pixels, and
views are placed in logical pixels too, so the screen's scale factor never
enters the arithmetic. Views are built without bounds, and `main.rs` places
each one before anything is drawn.

`place_at` gives a view the size of `r` at a position that may differ from
`r`'s own. It sets the bounds through wry and then calls `platform::place`,
which on Linux also moves the view in its GTK container, because wry's
bounds alone don't stay put there (`platform/linux.md`); on macOS it does
nothing. An error from wry's `set_bounds` is ignored.

```rust
fn place_at(view: &WebView, x: i32, y: i32, r: layout::Rect) {
    let rect = wry::Rect {
        position: wry::dpi::LogicalPosition::new(x, y).into(),
        size: wry::dpi::LogicalSize::new(r.width, r.height).into(),
    };
    let _ = view.set_bounds(rect);
    crate::platform::place(view, x, y, r.width as i32, r.height as i32);
}
```

`set_bounds` places a view at its rectangle. `set_bounds_offscreen` places
it, at the same size, entirely to the left of the window, with a 100-pixel
margin. That is how hidden pages are hidden: the view is not stopped, so it
keeps running unseen (D30).

```rust
pub fn set_bounds(view: &WebView, r: layout::Rect) {
    place_at(view, r.x as i32, r.y as i32, r);
}

pub fn set_bounds_offscreen(view: &WebView, r: layout::Rect) {
    place_at(view, -(r.width as i32) - 100, r.y as i32, r);
}
```

## Trusted views

`build_trusted_view` builds a view on one bundled page, and is the only
place a message bridge is made. Every part of the builder below is part of
the trusted view's contract (D7):

- **Data.** The view is incognito: it keeps no cookies, storage or cache on
  disk, and shares nothing with the websites' store (D28). Its developer
  tools are off.
- **The page.** It registers the `app` scheme, served by `serve`, and loads
  `page` from it. `setup`, if given, is a script run before the page's own;
  terminals use it to pass the paste limit.
- **The bridge.** Each message is turned into an event by `on_message`,
  which returns `None` to drop it; the callers pass the matching parser from
  `ipc.rs`, which validates the message. An event is sent to the event loop
  only if the message also came from the view's own page: the URL wry
  reports for the sender must be exactly `page`'s URL. Every dropped
  message is logged for the tests with the page and the message's length,
  not its content.
- **Navigation.** The only navigation allowed is to the page's own URL.
  Anything else is refused and logged.
- **Drags.** A drag that starts outside the view is refused before the
  page sees it (`platform::guard_drags`), and logged with `name`, once for
  each refused pointer motion over the view and once for a refused drop. wry's drag-and-drop handler returns `true` on the bar and the
  terminals, which blocks the system's handling of anything dropped from
  inside, too. On the pane it returns `false`, so drags that start in the
  pane reach its page (D45; spike T1).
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
    let lock_url = page_url.clone();
    let mut builder = WebViewBuilder::new();
    if let Some(script) = setup {
        builder = builder.with_initialization_script(script);
    }
    let builder = builder
        .with_incognito(true)
        .with_devtools(false)
        .with_custom_protocol("app".into(), |_id, request| serve(request))
        .with_url(&page_url)
        .with_ipc_handler(move |request: Request<String>| {
            let from_page = request.uri().to_string() == page_url;
            match on_message(request.body()) {
                Some(event) if from_page => {
                    let _ = proxy.send_event(event);
                }
                _ => testlog::event!("ipc-dropped", { "page": page, "len": request.body().len() }),
            }
        })
        .with_navigation_handler(move |url| {
            let allowed = url == lock_url;
            if !allowed {
                testlog::event!("trusted-navigation-refused", { "page": page, "url": url });
            }
            allowed
        })
        .with_drag_drop_handler(move |_| page != PANE_PAGE)
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny);
    let view = container.build(builder)?;
    crate::platform::guard_drags(&view, move || testlog::event!("drag-refused", { "view": name }));
    Ok(view)
}
```

The three trusted views differ only in their page, their name, their
parser, and the event their messages become. The bar's messages become
`AppEvent::Chrome`, the pane's `AppEvent::Pane`.

```rust
pub fn build_bar(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    build_trusted_view(container, BAR_PAGE, "bar", proxy, None, |raw| ipc::parse(raw).map(AppEvent::Chrome))
}

pub fn build_pane(container: &Container, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    build_trusted_view(container, PANE_PAGE, "pane", proxy, None, |raw| ipc::parse_pane(raw).map(AppEvent::Pane))
}
```

There can be several terminals, so a terminal's messages carry its view key
(below), `key`, to tell `main.rs` which terminal sent them. Clicks on it are
reported like a content view's.

The terminal page is told the paste size limit by its setup script, which
defines a frozen `window.ubLimits` before the page runs. The page then
refuses an oversized paste itself, with the same limit `ipc.rs` holds the
messages to (`ipc::MAX_PASTE_BYTES`), so the two can't disagree.

In a test-hooks build the setup script also carries the terminal's test
hook, `assets/terminal/test-hooks.js`, which gives the page a
`window.ub.screen()` for the integration tests to read the terminal's text
with. The shipped page has no such function, and a plain build doesn't
include the file. That file's own comments say how it reaches the
terminal from outside the page.

```rust
#[cfg(feature = "test-hooks")]
fn terminal_test_hooks() -> &'static str {
    include_str!("../assets/terminal/test-hooks.js")
}

#[cfg(not(feature = "test-hooks"))]
fn terminal_test_hooks() -> &'static str {
    ""
}

pub fn build_terminal(container: &Container, key: String, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    let limits = format!("window.ubLimits = Object.freeze({{ maxPaste: {} }});", ipc::MAX_PASTE_BYTES);
    let setup = format!("{limits}\n{}", terminal_test_hooks());
    let id = key.clone();
    let view = build_trusted_view(container, TERMINAL_PAGE, "terminal", proxy.clone(), Some(setup), move |raw| {
        ipc::parse_terminal(raw).map(|message| AppEvent::View { key: id.clone(), event: ViewEvent::Terminal(message) })
    })?;
    report_clicks(&view, key, proxy);
    Ok(view)
}
```

## View keys

Each view a page gets has a key, `PAGE#GENERATION`, and every event from
the view carries it. A page whose view is dropped and built again gets a
new generation, so an event still arriving from the dropped view can be
told apart from the new view's, and ignored. `main.rs` hands out the
generations.

```rust
pub fn view_key(page: &str, gen: u64) -> String {
    format!("{page}#{gen}")
}

pub fn parse_view_key(key: &str) -> Option<(&str, u64)> {
    let (page, gen) = key.split_once('#')?;
    Some((page, gen.parse().ok()?))
}
```

The test log names pages without the generation.

```rust
fn entry_of(key: &str) -> &str {
    parse_view_key(key).map_or(key, |(page, _)| page)
}
```

## Clicks

A click on a content view or a terminal is reported by the platform
(`platform::on_click`) and sent to the event loop as `Clicked`, with the
view's key, so `main.rs` can move the focus to it (D38).

```rust
fn report_clicks(view: &WebView, key: String, proxy: EventLoopProxy<AppEvent>) {
    crate::platform::on_click(view, move || {
        let _ = proxy.send_event(AppEvent::View { key: key.clone(), event: ViewEvent::Clicked });
    });
}
```

## Judging a content view's navigation

`judge` is called for every navigation of a content view. It asks the
view's navigator (`navigation.rs`) to decide, logs the outcome for the
tests, and returns whether the navigation may go ahead. A refusal is also
sent to the event loop with its reason, so the bar can say why the page
didn't go where it tried to.

```rust
fn judge(id: &str, nav: &RefCell<Navigator>, proxy: &EventLoopProxy<AppEvent>, url: String, info: NavInfo) -> bool {
    let judgement = nav.borrow_mut().decide(&url, info);
    testlog::event!(
        "navigation",
        {
            "entry": entry_of(id), "url": url, "user": judgement.user, "redirect": info.is_redirect, "form": info.is_form,
            "decision": format!("{:?}", judgement.decision),
        },
    );
    match judgement.decision {
        policy::Decision::Allow => true,
        policy::Decision::Refuse(reason) => {
            let event = ViewEvent::Refused(crate::reason_text(reason));
            let _ = proxy.send_event(AppEvent::View { key: id.to_string(), event });
            false
        }
    }
}
```

## Content views

`build_content_view` builds one content view; `id` is its view key, and
`nav` the navigator it shares with `main.rs`. It must never get a message
handler.

The view is built incognito, which gives it a site-data store of its own,
in memory only (D46; spike T4). It is built with no URL: nothing loads
until `main.rs` navigates it, after it has hardened the view and attached
the content rules, and after the hooks below are in place.

What the builder adds:

- **New windows** are refused, the event loop is told so that the bar can
  say why, and the refusal is logged. A pop-up stays refused until the
  pop-up banner arrives (D12, milestone M7).
- **Downloads** are refused the same way, until open decision G9 settles
  where they go (milestone M5).
- **Titles** are passed on, for the navigator to show.
- **Page loads.** wry reports a load as `Started` when it commits (on
  Linux, from WebKit's committed event), on both platforms. The commit is
  recorded in the navigator right here, inside the engine's callback, not
  later in the event loop, so there is never a moment in which a navigation
  is judged against the page before the one now showing. The event then
  goes to the event loop as well, saying whether the navigator took the
  commit for that of a navigation the user started.

Then the platform builds the view (`platform::build_content`). Every
navigation, of the page and of its frames (the engine doesn't tell them
apart), goes through `judge`, with as much as the platform knows about it:
on Linux, whether it is a redirect or a form.

Where the platform follows the main frame's load (Linux), its start and
redirects update the navigator, so that a redirect is judged against the
server that sent it, and the start is reported to the event loop as
`LoadBegan`, before the commit. Its start and its failure also end the
user's pending action in the navigator (`navigation.rs`, "The user's
action").

Last, clicks on the view are reported.

```rust
pub fn build_content_view(
    container: &Container,
    id: String,
    nav: Rc<RefCell<Navigator>>,
    proxy: EventLoopProxy<AppEvent>,
) -> wry::Result<WebView> {
    let builder = WebViewBuilder::new()
        .with_incognito(true)
        .with_new_window_req_handler({
            let (id, proxy) = (id.clone(), proxy.clone());
            move |url, _| {
                testlog::event!("new-window-refused", { "entry": entry_of(&id), "url": url });
                let event = ViewEvent::Refused("Refused: the page tried to open a new window");
                let _ = proxy.send_event(AppEvent::View { key: id.clone(), event });
                NewWindowResponse::Deny
            }
        })
        .with_download_started_handler({
            let (id, proxy) = (id.clone(), proxy.clone());
            move |url, _path| {
                testlog::event!("download-refused", { "entry": entry_of(&id), "url": url });
                let event = ViewEvent::Refused("Refused: downloads aren't available yet");
                let _ = proxy.send_event(AppEvent::View { key: id.clone(), event });
                false
            }
        })
        .with_document_title_changed_handler({
            let (id, proxy) = (id.clone(), proxy.clone());
            move |title| {
                let _ = proxy.send_event(AppEvent::View { key: id.clone(), event: ViewEvent::Title(title) });
            }
        })
        .with_on_page_load_handler({
            let (id, proxy, nav) = (id.clone(), proxy.clone(), nav.clone());
            move |event, url| {
                let started = matches!(event, PageLoadEvent::Started);
                let user = started && nav.borrow_mut().commit(&url);
                let event = ViewEvent::PageLoad { started, user, url };
                let _ = proxy.send_event(AppEvent::View { key: id.clone(), event });
            }
        });
    let check = {
        let (id, nav, proxy) = (id.clone(), nav.clone(), proxy.clone());
        move |url, info| judge(&id, &nav, &proxy, url, info)
    };
    let on_load = {
        let (id, proxy) = (id.clone(), proxy.clone());
        move |event| match event {
            MainLoad::Started(url) => {
                testlog::event!("main-load-started", { "entry": entry_of(&id), "url": url });
                nav.borrow_mut().main_load_started(&url);
                let _ = proxy.send_event(AppEvent::View { key: id.clone(), event: ViewEvent::LoadBegan });
            }
            MainLoad::Redirected(url) => nav.borrow_mut().main_redirected(&url),
            MainLoad::Failed => {
                testlog::event!("main-load-failed", { "entry": entry_of(&id) });
                nav.borrow_mut().load_failed();
            }
        }
    };
    let view = crate::platform::build_content(container, builder, check, on_load)?;
    report_clicks(&view, id, proxy);
    Ok(view)
}
```
