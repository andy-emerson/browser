//! Building the views (WHY.md D7).
//!
//! The chrome view is trusted: it loads only the bundled page, gets a
//! validated message bridge, never navigates away, ignores drops, and keeps
//! no data on disk (D28). The content view is untrusted: it has no bridge,
//! its navigations go through the request policy (D20), and it uses the
//! shared persistent site-data store (D26).
//!
//! `tests/no_bridge.rs` reads this file and fails if `build_content_view`
//! ever gains a message handler.

use std::borrow::Cow;
use std::cell::RefCell;
use std::rc::Rc;

use tao::event_loop::EventLoopProxy;
use wry::http::{header, Request, Response};
use wry::{NewWindowResponse, PageLoadEvent, WebContext, WebView, WebViewBuilder};

use crate::platform::Container;
use crate::testlog;
use crate::AppEvent;
use untitled::{ipc, layout, policy};

/// Where the chrome view's bundled page is served from.
pub const CHROME_URL: &str = "app://localhost/index.html";
const CHROME_ORIGIN: &str = "app://localhost/";

const CHROME_HTML: &[u8] = include_bytes!("../assets/chrome/index.html");

/// What the content view's navigation check needs to know.
#[derive(Default)]
pub struct NavState {
    /// The page currently shown, if any: the initiator of the next navigation.
    pub current: Option<String>,
    /// Set when the user asks for a page; cleared once that navigation is allowed.
    pub user_pending: bool,
}

fn to_rect(r: layout::Rect) -> wry::Rect {
    wry::Rect {
        position: wry::dpi::LogicalPosition::new(r.x, r.y).into(),
        size: wry::dpi::LogicalSize::new(r.width, r.height).into(),
    }
}

pub fn set_bounds(view: &WebView, r: layout::Rect) {
    let _ = view.set_bounds(to_rect(r));
}

fn serve_chrome(request: Request<Vec<u8>>) -> Response<Cow<'static, [u8]>> {
    let path = request.uri().path();
    let (status, body): (u16, &'static [u8]) = match path {
        "/" | "/index.html" => (200, CHROME_HTML),
        _ => (404, b"not found"),
    };
    Response::builder()
        .status(status)
        .header(header::CONTENT_TYPE, "text/html; charset=utf-8")
        .header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'",
        )
        .body(Cow::Borrowed(body))
        .expect("valid response")
}

/// The trusted navigation bar.
pub fn build_chrome_view(
    container: &Container,
    bounds: layout::Rect,
    proxy: EventLoopProxy<AppEvent>,
) -> wry::Result<WebView> {
    let builder = WebViewBuilder::new()
        .with_incognito(true)
        .with_devtools(false)
        .with_custom_protocol("app".into(), |_id, request| serve_chrome(request))
        .with_url(CHROME_URL)
        .with_bounds(to_rect(bounds))
        .with_ipc_handler(move |request: Request<String>| {
            // Only the bundled page may speak, and only in the closed set.
            let from_chrome = request.uri().to_string().starts_with(CHROME_ORIGIN);
            match ipc::parse(request.body()) {
                Some(message) if from_chrome => {
                    let _ = proxy.send_event(AppEvent::Chrome(message));
                }
                _ => testlog::event("ipc-dropped", serde_json::json!({ "len": request.body().len() })),
            }
        })
        .with_navigation_handler(|url| {
            let allowed = url.starts_with(CHROME_ORIGIN);
            if !allowed {
                testlog::event("chrome-navigation-refused", serde_json::json!({ "url": url }));
            }
            allowed
        })
        .with_drag_drop_handler(|_| true)
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny);
    container.build(builder)
}

/// The untrusted content view. It must never get a message handler.
pub fn build_content_view(
    container: &Container,
    context: &mut WebContext,
    bounds: layout::Rect,
    nav: Rc<RefCell<NavState>>,
    proxy: EventLoopProxy<AppEvent>,
) -> wry::Result<WebView> {
    let load_proxy = proxy.clone();
    let window_proxy = proxy.clone();
    let builder = WebViewBuilder::new_with_web_context(context)
        .with_bounds(to_rect(bounds))
        .with_navigation_handler(move |url| {
            let mut state = nav.borrow_mut();
            let kind = policy::Kind::TopLevel { user_initiated: state.user_pending || state.current.is_none() };
            let decision = policy::classify(&url, kind, state.current.as_deref());
            testlog::event("navigation", serde_json::json!({ "url": url, "decision": format!("{decision:?}") }));
            match decision {
                policy::Decision::Allow => {
                    state.user_pending = false;
                    true
                }
                policy::Decision::Refuse(reason) => {
                    state.user_pending = false;
                    let _ = proxy.send_event(AppEvent::Refused { url, reason });
                    false
                }
            }
        })
        .with_new_window_req_handler(move |url, _| {
            // Pop-ups are refused until the banner arrives (M7, D12).
            testlog::event("new-window-refused", serde_json::json!({ "url": url }));
            let _ = window_proxy.send_event(AppEvent::PopupRefused);
            NewWindowResponse::Deny
        })
        .with_on_page_load_handler(move |event, url| {
            let started = matches!(event, PageLoadEvent::Started);
            let _ = load_proxy.send_event(AppEvent::PageLoad { started, url });
        });
    container.build(builder)
}
