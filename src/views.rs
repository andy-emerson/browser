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
use untitled::navigation::{NavInfo, Navigator};
use untitled::{ipc, layout, policy};

/// Where the chrome view's bundled page is served from.
pub const CHROME_URL: &str = "app://localhost/index.html";
const CHROME_ORIGIN: &str = "app://localhost/";

const CHROME_HTML: &[u8] = include_bytes!("../assets/chrome/index.html");

fn to_rect(r: layout::Rect) -> wry::Rect {
    wry::Rect {
        position: wry::dpi::LogicalPosition::new(r.x, r.y).into(),
        size: wry::dpi::LogicalSize::new(r.width, r.height).into(),
    }
}

pub fn set_bounds(view: &WebView, r: layout::Rect) {
    let _ = view.set_bounds(to_rect(r));
    crate::platform::place(view, r.x as i32, r.y as i32, r.width as i32, r.height as i32);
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

/// Judges one navigation of the content view and reports it.
fn judge(
    nav: &RefCell<Navigator>,
    proxy: &EventLoopProxy<AppEvent>,
    url: String,
    info: NavInfo,
) -> bool {
    let judgement = nav.borrow_mut().decide(&url, info, std::time::Instant::now());
    testlog::event(
        "navigation",
        serde_json::json!({
            "url": url, "user": judgement.user, "redirect": info.is_redirect, "form": info.is_form,
            "decision": format!("{:?}", judgement.decision),
        }),
    );
    match judgement.decision {
        policy::Decision::Allow => true,
        policy::Decision::Refuse(reason) => {
            let _ = proxy.send_event(AppEvent::Refused { url, reason });
            false
        }
    }
}

/// The untrusted content view. It must never get a message handler.
///
/// Every navigation, of the page and of its frames (the engine doesn't tell
/// them apart), goes through `judge`. On Linux WebKit's own policy hook is
/// used, because it says whether a navigation is a redirect; on macOS,
/// wry's hook, which reports only the URL.
pub fn build_content_view(
    container: &Container,
    context: &mut WebContext,
    bounds: layout::Rect,
    nav: Rc<RefCell<Navigator>>,
    proxy: EventLoopProxy<AppEvent>,
) -> wry::Result<WebView> {
    let load_proxy = proxy.clone();
    let window_proxy = proxy.clone();
    let download_proxy = proxy.clone();
    let builder = WebViewBuilder::new_with_web_context(context)
        .with_bounds(to_rect(bounds))
        .with_new_window_req_handler(move |url, _| {
            // Pop-ups are refused until the banner arrives (M7, D12).
            testlog::event("new-window-refused", serde_json::json!({ "url": url }));
            let _ = window_proxy.send_event(AppEvent::PopupRefused);
            NewWindowResponse::Deny
        })
        .with_download_started_handler(move |url, _path| {
            // Downloads are refused until G9 decides where they go (M5).
            testlog::event("download-refused", serde_json::json!({ "url": url }));
            let _ = download_proxy.send_event(AppEvent::DownloadRefused);
            false
        })
        // Started is reported when a load commits, on both platforms. The
        // commit is recorded here, inside the engine's callback, so no
        // navigation is ever judged against the page before it.
        .with_on_page_load_handler({
            let nav = nav.clone();
            move |event, url| {
                let started = matches!(event, PageLoadEvent::Started);
                if started {
                    nav.borrow_mut().commit(&url);
                }
                let _ = load_proxy.send_event(AppEvent::PageLoad { started, url });
            }
        });
    #[cfg(not(target_os = "linux"))]
    let builder = {
        let nav = nav.clone();
        builder.with_navigation_handler(move |url| judge(&nav, &proxy, url, NavInfo::default()))
    };
    let view = container.build(builder)?;
    #[cfg(target_os = "linux")]
    {
        let hook_nav = nav.clone();
        let hook_proxy = proxy.clone();
        crate::platform::install_navigation_hook(&view, move |url, info| judge(&hook_nav, &hook_proxy, url, info));
        crate::platform::install_main_load_hook(&view, move |event| {
            use crate::platform::MainLoad;
            match event {
                MainLoad::Started(url) => {
                    testlog::event("main-load-started", serde_json::json!({ "url": url }));
                    nav.borrow_mut().main_load_started(&url);
                    let _ = proxy.send_event(AppEvent::LoadBegan);
                }
                MainLoad::Redirected(url) => {
                    testlog::event("main-redirected", serde_json::json!({ "url": url }));
                    nav.borrow_mut().main_redirected(&url)
                }
            }
        });
    }
    Ok(view)
}
