//! Building the views (WHY.md D7).
//!
//! Trusted views (the navigation bar, the menu pane and terminals) load only
//! bundled pages, get a validated message bridge, never navigate away from
//! their page, ignore drops, and keep no data on disk (D28). They are all
//! built by `build_trusted_view`, the only place a message bridge is made.
//!
//! Content views are untrusted: no bridge, every navigation goes through the
//! request policy (D20), and all share the persistent site-data store (D26).
//!
//! `tests/no_bridge.rs` reads this file and fails if `build_content_view`
//! ever gains a message handler, or if a bridge is made anywhere else.

use std::borrow::Cow;
use std::cell::RefCell;
use std::rc::Rc;

use tao::event_loop::EventLoopProxy;
use wry::http::{header, Request, Response};
use wry::{NewWindowResponse, PageLoadEvent, WebContext, WebView, WebViewBuilder};

use crate::platform::Container;
use crate::testlog;
use crate::{AppEvent, ViewEvent};
use untitled::navigation::{NavInfo, Navigator};
use untitled::{ipc, layout, policy};

/// The origin bundled pages are served from: the `app` scheme on this host.
/// Macros, so the origin and the terminal's CSP are built from them at
/// compile time.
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

/// The bundled pages trusted views load.
const BAR_PAGE: &str = "/index.html";
const PANE_PAGE: &str = "/pane.html";
const TERMINAL_PAGE: &str = "/terminal.html";

/// Every bundled file, with its type and Content-Security-Policy.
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

fn to_rect(r: layout::Rect) -> wry::Rect {
    wry::Rect {
        position: wry::dpi::LogicalPosition::new(r.x, r.y).into(),
        size: wry::dpi::LogicalSize::new(r.width, r.height).into(),
    }
}

/// Places a view with the size of `r` at `x`, `y`.
fn place_at(view: &WebView, x: i32, y: i32, r: layout::Rect) {
    let rect = wry::Rect {
        position: wry::dpi::LogicalPosition::new(x, y).into(),
        size: wry::dpi::LogicalSize::new(r.width, r.height).into(),
    };
    let _ = view.set_bounds(rect);
    crate::platform::place(view, x, y, r.width as i32, r.height as i32);
}

pub fn set_bounds(view: &WebView, r: layout::Rect) {
    place_at(view, r.x as i32, r.y as i32, r);
}

/// Places a view the size of `r` entirely left of the window, so it keeps
/// running unseen.
pub fn set_bounds_offscreen(view: &WebView, r: layout::Rect) {
    place_at(view, -(r.width as i32) - 100, r.y as i32, r);
}

/// Builds a trusted view on one bundled page. `on_message` turns a raw
/// message into an event, or `None` to drop it; messages from anywhere but
/// that page are dropped. `setup`, if any, is a script run before the
/// page's own.
pub fn build_trusted_view(
    container: &Container,
    page: &'static str,
    bounds: layout::Rect,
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
        .with_bounds(to_rect(bounds))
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
        .with_drag_drop_handler(|_| true)
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny);
    container.build(builder)
}

/// The navigation bar.
pub fn build_bar(container: &Container, bounds: layout::Rect, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    build_trusted_view(container, BAR_PAGE, bounds, proxy, None, |raw| ipc::parse(raw).map(AppEvent::Chrome))
}

/// The menu pane.
pub fn build_pane(container: &Container, bounds: layout::Rect, proxy: EventLoopProxy<AppEvent>) -> wry::Result<WebView> {
    build_trusted_view(container, PANE_PAGE, bounds, proxy, None, |raw| ipc::parse_pane(raw).map(AppEvent::Pane))
}

/// A terminal view; `id` is its view key. The page is given the paste size
/// limit, so it refuses an oversized paste with the limit `ipc` holds to.
pub fn build_terminal(
    container: &Container,
    id: String,
    bounds: layout::Rect,
    proxy: EventLoopProxy<AppEvent>,
) -> wry::Result<WebView> {
    let limits = format!("window.ubLimits = Object.freeze({{ maxPaste: {} }});", ipc::MAX_PASTE_BYTES);
    build_trusted_view(container, TERMINAL_PAGE, bounds, proxy, Some(limits), move |raw| {
        ipc::parse_terminal(raw).map(|message| AppEvent::View { key: id.clone(), event: ViewEvent::Terminal(message) })
    })
}

/// The key of an entry's view: `<entry>#<generation>`. Each view an entry
/// gets has a new generation, so events can be told from a stopped view's.
pub fn view_key(entry: &str, gen: u64) -> String {
    format!("{entry}#{gen}")
}

/// The entry id and generation of a view key.
pub fn parse_view_key(key: &str) -> Option<(&str, u64)> {
    let (entry, gen) = key.split_once('#')?;
    Some((entry, gen.parse().ok()?))
}

/// The entry id of a view key, for logs.
fn entry_of(key: &str) -> &str {
    parse_view_key(key).map_or(key, |(entry, _)| entry)
}

/// Judges one navigation of a content view and reports it.
fn judge(id: &str, nav: &RefCell<Navigator>, proxy: &EventLoopProxy<AppEvent>, url: String, info: NavInfo) -> bool {
    let judgement = nav.borrow_mut().decide(&url, info, std::time::Instant::now());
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

/// A content view; `id` is its view key. It must never get a message handler.
///
/// Every navigation, of the page and of its frames (the engine doesn't tell
/// them apart), goes through `judge`. On Linux WebKit's own policy hook is
/// used, because it says whether a navigation is a redirect; on macOS,
/// wry's hook, which reports only the URL.
pub fn build_content_view(
    container: &Container,
    context: &mut WebContext,
    id: String,
    bounds: layout::Rect,
    nav: Rc<RefCell<Navigator>>,
    proxy: EventLoopProxy<AppEvent>,
) -> wry::Result<WebView> {
    let builder = WebViewBuilder::new_with_web_context(context)
        .with_bounds(to_rect(bounds))
        .with_new_window_req_handler({
            let (id, proxy) = (id.clone(), proxy.clone());
            move |url, _| {
                // Pop-ups are refused until the banner arrives (M7, D12).
                testlog::event!("new-window-refused", { "entry": entry_of(&id), "url": url });
                let event = ViewEvent::Refused("Refused: the page tried to open a new window");
                let _ = proxy.send_event(AppEvent::View { key: id.clone(), event });
                NewWindowResponse::Deny
            }
        })
        .with_download_started_handler({
            let (id, proxy) = (id.clone(), proxy.clone());
            move |url, _path| {
                // Downloads are refused until G9 decides where they go (M5).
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
        // Started is reported when a load commits, on both platforms. The
        // commit is recorded here, inside the engine's callback, so no
        // navigation is ever judged against the page before it.
        .with_on_page_load_handler({
            let (id, proxy, nav) = (id.clone(), proxy.clone(), nav.clone());
            move |event, url| {
                let started = matches!(event, PageLoadEvent::Started);
                if started {
                    nav.borrow_mut().commit(&url);
                }
                let _ = proxy.send_event(AppEvent::View { key: id.clone(), event: ViewEvent::PageLoad { started, url } });
            }
        });
    #[cfg(not(target_os = "linux"))]
    let builder = {
        let (id, nav, proxy) = (id.clone(), nav.clone(), proxy.clone());
        builder.with_navigation_handler(move |url| judge(&id, &nav, &proxy, url, NavInfo::default()))
    };
    let view = container.build(builder)?;
    #[cfg(target_os = "linux")]
    {
        let (hook_id, hook_nav, hook_proxy) = (id.clone(), nav.clone(), proxy.clone());
        crate::platform::install_navigation_hook(&view, move |url, info| judge(&hook_id, &hook_nav, &hook_proxy, url, info));
        crate::platform::install_main_load_hook(&view, move |event| {
            use crate::platform::MainLoad;
            match event {
                MainLoad::Started(url) => {
                    testlog::event!("main-load-started", { "entry": entry_of(&id), "url": url });
                    nav.borrow_mut().main_load_started(&url);
                    let _ = proxy.send_event(AppEvent::View { key: id.clone(), event: ViewEvent::LoadBegan });
                }
                MainLoad::Redirected(url) => nav.borrow_mut().main_redirected(&url),
            }
        });
    }
    Ok(view)
}
