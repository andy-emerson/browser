//! Spike for M3 T1 (D45): can a trusted view take HTML5 drags that start
//! inside it, while drops from outside it are still refused?
//!
//! The pane view is incognito, with no developer tools, one page on the `app`
//! scheme, navigation locked to that page, new windows denied, and
//! `with_drag_drop_handler(|_| true)` unless `SPIKE_WRY_BLOCK=0`. That is not
//! how the browser's pane is configured now: `src/wrapper/mod.md` returns
//! `false` from the pane's drag-drop handler and refuses outside drags with its
//! own guard (`guard_drags`). The integration tests (`tests/integration/run.py`)
//! use this program only as a drag source, with `SPIKE_ROLE=source`. Its page
//! is a list of draggable items whose drag events are reported through the IPC
//! handler, which prints them to stdout as `IPC {...}`. The drag-drop handler
//! prints `WRY ...` and the navigation handler `NAV ...`.
//!
//! Environment:
//! - `SPIKE_ROLE=pane` (default) shows the pane at (0,0), 400x400. With
//!   `SPIKE_SECOND=1` the same process also opens a second window at
//!   (500,0) holding a drag source page in a plain web view.
//! - `SPIKE_ROLE=source` shows only the drag source window at (500,0): run
//!   it as a second process for a drag from another application.
//! - `SPIKE_GUARD=1` (Linux) adds the candidate fix: a GTK-level guard that
//!   refuses any drag whose source widget is not this view, before WebKit
//!   sees it.
//! - `SPIKE_WRY_BLOCK=0` makes the wry drag-drop handler return `false`
//!   (pass every drag on to WebKit) instead of `true`, this spike's default.
//! - `SPIKE_SECONDS` (default 30) is how long the process runs.

use std::time::{Duration, Instant};

use tao::dpi::LogicalPosition;
use tao::event_loop::{ControlFlow, EventLoop};
use tao::window::WindowBuilder;
use wry::http::{Request, Response};
use wry::{NewWindowResponse, Rect, WebViewBuilder};

#[cfg(target_os = "linux")]
use gtk::prelude::*;
#[cfg(target_os = "linux")]
use tao::platform::unix::WindowExtUnix;
#[cfg(target_os = "linux")]
use wry::{WebViewBuilderExtUnix, WebViewExtUnix};

const PANE_URL: &str = "app://localhost/pane.html";

/// The pane page: four items, each 40px tall, from the top of the view. The
/// fourth sets `text/uri-list` on its drag, as dragging a link would.
/// `inside` is set by `dragstart` and cleared by `dragend`, so the page can
/// tell its own drags from foreign ones.
const PANE_PAGE: &str = r#"<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;padding:0;font:16px sans-serif;background:#fff}
ul{list-style:none;margin:0;padding:0}
li{height:40px;line-height:40px;padding:0 8px;box-sizing:border-box;border-bottom:1px solid #999;background:#eef}
#rest{height:240px;background:#fee}
</style></head><body>
<ul id="list">
<li id="a" draggable="true">Item A</li>
<li id="b" draggable="true">Item B</li>
<li id="c" draggable="true">Item C</li>
<li id="d" draggable="true" data-uri="1">Item D (uri-list)</li>
</ul><div id="rest">not a drop target</div>
<script>
const log = (m) => window.ipc.postMessage(JSON.stringify(m));
let inside = null, overs = 0;
document.addEventListener("dragstart", (e) => {
  inside = e.target.id; overs = 0;
  e.dataTransfer.setData("text/plain", "pane:" + e.target.id);
  if (e.target.dataset.uri) e.dataTransfer.setData("text/uri-list", "https://example.invalid/" + e.target.id);
  e.dataTransfer.effectAllowed = "move";
  log({ ev: "dragstart", id: e.target.id });
});
document.addEventListener("dragenter", (e) => log({ ev: "dragenter", target: e.target.id || e.target.tagName, inside, types: [...e.dataTransfer.types] }));
document.addEventListener("dragover", (e) => {
  if (overs++ === 0) log({ ev: "dragover", target: e.target.id || e.target.tagName, inside });
  e.preventDefault();
});
document.addEventListener("drop", (e) => {
  e.preventDefault();
  const types = [...e.dataTransfer.types];
  log({ ev: "drop", target: e.target.id || e.target.tagName, inside, overs, types,
        text: e.dataTransfer.getData("text/plain"), files: e.dataTransfer.files.length });
});
document.addEventListener("dragend", (e) => { log({ ev: "dragend", id: e.target.id, dropEffect: e.dataTransfer.dropEffect }); inside = null; });
log({ ev: "ready", url: location.href });
</script></body></html>"#;

/// The source page: text, a fake file URI, a plain link and a file link, each
/// 40px tall from the top of its view.
const SOURCE_PAGE: &str = r#"<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;padding:0;font:16px sans-serif;background:#ffd}
div,a{display:block;height:40px;line-height:40px;padding:0 8px;box-sizing:border-box;border-bottom:1px solid #999}
</style></head><body>
<div id="s-text" draggable="true">outside text</div>
<div id="s-file" draggable="true">outside file uri</div>
<a id="s-link" href="https://example.invalid/outside">outside link</a>
<a id="s-filelink" href="file:///etc/hostname">outside file link</a>
<script>
document.getElementById("s-text").addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", "outside-text"));
document.getElementById("s-file").addEventListener("dragstart", (e) => {
  e.dataTransfer.setData("text/uri-list", "file:///etc/hostname");
  e.dataTransfer.setData("text/plain", "file:///etc/hostname");
});
document.addEventListener("dragend", (e) => window.ipc.postMessage(JSON.stringify({ ev: "source-dragend", id: e.target.id, dropEffect: e.dataTransfer.dropEffect })));
</script></body></html>"#;

fn serve(request: Request<Vec<u8>>) -> Response<std::borrow::Cow<'static, [u8]>> {
    let body: &'static str = if request.uri().path() == "/pane.html" { PANE_PAGE } else { SOURCE_PAGE };
    Response::builder()
        .header("Content-Type", "text/html")
        .body(std::borrow::Cow::Borrowed(body.as_bytes()))
        .unwrap()
}

fn bounds() -> Rect {
    Rect { position: wry::dpi::LogicalPosition::new(0, 0).into(), size: wry::dpi::LogicalSize::new(400, 400).into() }
}

/// A trusted-style view, configured as `wrapper::build_trusted_view` is.
fn pane_builder<'a>(block: bool) -> WebViewBuilder<'a> {
    WebViewBuilder::new()
        .with_incognito(true)
        .with_devtools(false)
        .with_custom_protocol("app".into(), |_id, request| serve(request))
        .with_url(PANE_URL)
        .with_bounds(bounds())
        .with_ipc_handler(|request: Request<String>| println!("IPC pane {}", request.body()))
        .with_navigation_handler(|url| {
            let allowed = url == PANE_URL;
            println!("NAV pane {url} allowed={allowed}");
            allowed
        })
        .with_drag_drop_handler(move |event| {
            println!("WRY pane {event:?} -> {block}");
            block
        })
        .with_new_window_req_handler(|url, _| {
            println!("NEWWINDOW pane {url} denied");
            NewWindowResponse::Deny
        })
}

/// A plain view on the source page, standing in for a website.
fn source_builder<'a>() -> WebViewBuilder<'a> {
    WebViewBuilder::new()
        .with_incognito(true)
        .with_custom_protocol("app".into(), |_id, request| serve(request))
        .with_url("app://localhost/source.html")
        .with_bounds(bounds())
        .with_ipc_handler(|request: Request<String>| println!("IPC source {}", request.body()))
        .with_navigation_handler(|url| {
            println!("NAV source {url}");
            true
        })
}

/// The candidate fix (Linux): refuse a drag at the GTK level unless it started
/// in this same widget. GTK emits `drag-motion` and `drag-drop` to handlers
/// connected by the application before WebKit's own class handler, and a
/// handler that returns `true` stops the emission, so WebKit, and the page,
/// never see a foreign drag. wry's own handlers were connected first, at
/// build time, and still run.
#[cfg(target_os = "linux")]
fn guard_foreign_drags(view: &wry::WebView) {
    use gtk::gdk;
    let wk = view.webview();
    let me: gtk::Widget = wk.clone().upcast();
    let is_own = move |ctx: &gdk::DragContext| ctx.drag_get_source_widget().as_ref() == Some(&me);
    let own = is_own.clone();
    wk.connect_drag_motion(move |_, ctx, x, y, time| {
        if own(ctx) {
            return false;
        }
        println!("GUARD motion refused at ({x},{y})");
        ctx.drag_status(gdk::DragAction::empty(), time);
        true
    });
    wk.connect_drag_drop(move |_, ctx, x, y, time| {
        if is_own(ctx) {
            return false;
        }
        println!("GUARD drop refused at ({x},{y})");
        ctx.drag_finish(false, false, time);
        true
    });
}

fn main() {
    let role = std::env::var("SPIKE_ROLE").unwrap_or_else(|_| "pane".into());
    let second = std::env::var("SPIKE_SECOND").is_ok_and(|v| v == "1");
    let guard = std::env::var("SPIKE_GUARD").is_ok_and(|v| v == "1");
    let block = std::env::var("SPIKE_WRY_BLOCK").map_or(true, |v| v != "0");
    let seconds: u64 = std::env::var("SPIKE_SECONDS").ok().and_then(|s| s.parse().ok()).unwrap_or(30);

    let event_loop = EventLoop::new();
    let mut windows = Vec::new();
    let mut views = Vec::new();
    let wants_pane = role == "pane";
    let wants_source = role == "source" || second;
    for (name, x, is_pane) in [("spike-pane", 0.0, true), ("spike-source", 500.0, false)] {
        if (is_pane && !wants_pane) || (!is_pane && !wants_source) {
            continue;
        }
        let window = WindowBuilder::new()
            .with_title(name)
            .with_position(LogicalPosition::new(x, 0.0))
            .with_inner_size(tao::dpi::LogicalSize::new(400.0, 400.0))
            .with_decorations(false)
            .build(&event_loop)
            .unwrap();
        let builder = if is_pane { pane_builder(block) } else { source_builder() };
        #[cfg(target_os = "linux")]
        let view = {
            let fixed = gtk::Fixed::new();
            window.default_vbox().unwrap().pack_start(&fixed, true, true, 0);
            fixed.show_all();
            builder.build_gtk(&fixed).unwrap()
        };
        #[cfg(not(target_os = "linux"))]
        let view = builder.build_as_child(&window).unwrap();
        #[cfg(target_os = "linux")]
        if is_pane && guard {
            guard_foreign_drags(&view);
        }
        let _ = guard;
        windows.push(window);
        views.push(view);
    }
    println!("READY role={role} second={second} guard={guard} wry_block={block}");

    let start = Instant::now();
    event_loop.run(move |_event, _, control_flow| {
        let _ = (&windows, &views);
        *control_flow = ControlFlow::WaitUntil(Instant::now() + Duration::from_millis(100));
        if start.elapsed() > Duration::from_secs(seconds) {
            *control_flow = ControlFlow::Exit;
        }
    });
}
