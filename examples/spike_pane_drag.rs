//! The drag source of spike M3 T1 (D45), kept for the integration tests.
//!
//! The spike asked whether a trusted view can take HTML5 drags that start
//! inside it while drops from outside it are still refused; the answer is
//! the browser's own drag guard (`guard_drags`, `src/wrapper/mod.md`). What is
//! left is the spike's source window: `tests/integration/run.py` runs this
//! program as a second process and drags text from it, for a drag from
//! another application. The window, titled `spike-source`, is at (500,0),
//! 400x400; its first item, 40px tall from the top, drags the text
//! `outside-text`. When a drag from it ends, the page reports it through the
//! IPC handler, which prints `IPC source {"ev":"source-dragend",...}` with the
//! drop effect, so the tests can see whether a drop happened. Its page also
//! reports when its script has run (`source-loaded`), so the tests drag
//! from it only once it can be dragged from.
//!
//! Environment: `SPIKE_SECONDS` (default 30) is how long the process runs.

use std::time::{Duration, Instant};

use tao::dpi::LogicalPosition;
use tao::event_loop::{ControlFlow, EventLoop};
use tao::window::WindowBuilder;
use wry::http::{Request, Response};
use wry::{Rect, WebViewBuilder};

#[cfg(target_os = "linux")]
use gtk::prelude::*;
#[cfg(target_os = "linux")]
use tao::platform::unix::WindowExtUnix;
#[cfg(target_os = "linux")]
use wry::WebViewBuilderExtUnix;

const SOURCE_PAGE: &str = r#"<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;padding:0;font:16px sans-serif;background:#ffd}
div,a{display:block;height:40px;line-height:40px;padding:0 8px;box-sizing:border-box;border-bottom:1px solid #999}
</style></head><body>
<div id="s-text" draggable="true">outside text</div>
<div id="s-file" draggable="true">outside file uri</div>
<a id="s-link" href="https://example.invalid/outside">outside link</a>
<script>
document.getElementById("s-text").addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", "outside-text"));
document.getElementById("s-file").addEventListener("dragstart", (e) => {
  e.dataTransfer.setData("text/uri-list", "file:///etc/hostname");
  e.dataTransfer.setData("text/plain", "file:///etc/hostname");
});
document.addEventListener("dragend", (e) => window.ipc.postMessage(JSON.stringify({ ev: "source-dragend", id: e.target.id, dropEffect: e.dataTransfer.dropEffect })));
window.ipc.postMessage(JSON.stringify({ ev: "source-loaded" }));
</script></body></html>"#;

fn main() {
    let seconds: u64 = std::env::var("SPIKE_SECONDS").ok().and_then(|s| s.parse().ok()).unwrap_or(30);
    let event_loop = EventLoop::new();
    let window = WindowBuilder::new()
        .with_title("spike-source")
        .with_position(LogicalPosition::new(500.0, 0.0))
        .with_inner_size(tao::dpi::LogicalSize::new(400.0, 400.0))
        .with_decorations(false)
        .build(&event_loop)
        .unwrap();
    let builder = WebViewBuilder::new()
        .with_incognito(true)
        .with_custom_protocol("app".into(), |_id, _request: Request<Vec<u8>>| {
            Response::builder()
                .header("Content-Type", "text/html")
                .body(std::borrow::Cow::Borrowed(SOURCE_PAGE.as_bytes()))
                .unwrap()
        })
        .with_url("app://localhost/source.html")
        .with_bounds(Rect {
            position: wry::dpi::LogicalPosition::new(0, 0).into(),
            size: wry::dpi::LogicalSize::new(400, 400).into(),
        })
        .with_ipc_handler(|request: Request<String>| println!("IPC source {}", request.body()));
    #[cfg(target_os = "linux")]
    let view = {
        let fixed = gtk::Fixed::new();
        window.default_vbox().unwrap().pack_start(&fixed, true, true, 0);
        fixed.show_all();
        builder.build_gtk(&fixed).unwrap()
    };
    #[cfg(not(target_os = "linux"))]
    let view = builder.build_as_child(&window).unwrap();
    println!("READY");

    let start = Instant::now();
    event_loop.run(move |_event, _, control_flow| {
        let _ = (&window, &view);
        *control_flow = ControlFlow::WaitUntil(Instant::now() + Duration::from_millis(100));
        if start.elapsed() > Duration::from_secs(seconds) {
            *control_flow = ControlFlow::Exit;
        }
    });
}
