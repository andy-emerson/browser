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
//!
//! The page's second item drags the URI `file:///etc/hostname` as a web page
//! offers one, which the receiving engine sees as a URI, not a file. For a
//! dropped file (M4 T4, D97), on Linux the program also shows a second
//! window, `spike-file-source`, at (500,420), 400x40, not a web page: one
//! GTK item that drags the file named by `SPIKE_FILE` (an absolute path;
//! default `/etc/hostname`) as a file manager does, its `file://` URI in
//! `text/uri-list` offered to other programs, copy only. When that drag
//! ends, it prints `IPC source {"ev":"source-dragend","id":"s-native-file",
//! "dropEffect":...}` as the page does: `copy` if the drop succeeded with an
//! action, `none` otherwise. (GTK reports a drop refused by the browser's
//! drag guard as succeeded, with no action: so both are read.)
//!
//! For drops on the launcher (M4 T4, D143) the window is 400x120, three
//! items of 40px: below the file, `s-native-files` drags every file named by
//! `SPIKE_FILES` (absolute paths, one per line) at once, in that order, and
//! `s-native-folder` drags the folder `SPIKE_FOLDER` (default `/tmp`), each
//! as the first does. A fourth, `s-native-file-text` (M5 Q10), drags the
//! first file's `file://` URI as text only (`text/plain`), as an editor
//! drags a selection, and prints its end the same way. The window is
//! 400x160, and 40px taller for each of two more: with `SPIKE_TEXT` set,
//! `s-native-text` (W1, D221) drags that text the same way; with
//! `SPIKE_LINK` set, `s-native-link` (W1, the Human's 2026-12-08 addition
//! to D221) then drags that address as `text/uri-list`, as the first does
//! a file's.
//!
//! The page has two more items under its link: text that is an address,
//! `localhost:8080/red` (`s-address`), and a link to
//! `http://localhost:8080/bright` (`s-served-link`); and two a page offers
//! as links (`text/uri-list` and `text/plain`): a `javascript:` URL
//! (`s-js`) and a URL over 8 KiB (`s-long`).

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
<div id="s-address" draggable="true">outside address</div>
<a id="s-served-link" href="http://localhost:8080/bright">outside served link</a>
<div id="s-js" draggable="true">outside javascript link</div>
<div id="s-long" draggable="true">outside long url</div>
<script>
document.getElementById("s-text").addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", "outside-text"));
document.getElementById("s-file").addEventListener("dragstart", (e) => {
  e.dataTransfer.setData("text/uri-list", "file:///etc/hostname");
  e.dataTransfer.setData("text/plain", "file:///etc/hostname");
});
document.getElementById("s-address").addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", "localhost:8080/red"));
for (const [id, uri] of [["s-js", "javascript:void(document.title='dropped')"], ["s-long", "https://a.example/" + "a".repeat(9000)]]) {
  document.getElementById(id).addEventListener("dragstart", (e) => {
    e.dataTransfer.setData("text/uri-list", uri);
    e.dataTransfer.setData("text/plain", uri);
  });
}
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
    #[cfg(target_os = "linux")]
    let _file_source = native_file_source();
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

/// The second window (Linux): native drags of files, as a file manager
/// makes them, from GTK items rather than a web page (see the top).
#[cfg(target_os = "linux")]
fn native_file_source() -> gtk::Window {
    let uri = |path: &str| url::Url::from_file_path(path).expect("an absolute path").to_string();
    let file = std::env::var("SPIKE_FILE").unwrap_or_else(|_| "/etc/hostname".into());
    let files = std::env::var("SPIKE_FILES").unwrap_or_default();
    let folder = std::env::var("SPIKE_FOLDER").unwrap_or_else(|_| "/tmp".into());
    let text = std::env::var("SPIKE_TEXT").ok();
    let link = std::env::var("SPIKE_LINK").ok();
    let win = gtk::Window::new(gtk::WindowType::Toplevel);
    win.set_title("spike-file-source");
    win.set_decorated(false);
    win.set_default_size(400, 160 + 40 * (text.is_some() as i32 + link.is_some() as i32));
    win.move_(500, 420);
    let column = gtk::Box::new(gtk::Orientation::Vertical, 0);
    let items = [
        ("s-native-file", "outside native file", vec![uri(&file)]),
        ("s-native-files", "outside native files", files.lines().filter(|l| !l.is_empty()).map(uri).collect()),
        ("s-native-folder", "outside native folder", vec![uri(&folder)]),
    ];
    for (id, label, uris) in items {
        column.pack_start(&native_item(id, label, uris), false, false, 0);
    }
    column.pack_start(&native_text_item("s-native-file-text", "outside file uri as text", uri(&file)), false, false, 0);
    if let Some(text) = text {
        column.pack_start(&native_text_item("s-native-text", "outside native text", text), false, false, 0);
    }
    if let Some(link) = link {
        column.pack_start(&native_item("s-native-link", "outside native link", vec![link]), false, false, 0);
    }
    win.add(&column);
    win.show_all();
    win
}

/// One item of the second window: 40px tall, dragging `uris` as
/// `text/uri-list`, copy only, and printing its end as the page does.
#[cfg(target_os = "linux")]
fn native_item(id: &'static str, label: &str, uris: Vec<String>) -> gtk::EventBox {
    let item = gtk::EventBox::new();
    item.set_size_request(400, 40);
    item.add(&gtk::Label::new(Some(label)));
    let targets = [gtk::TargetEntry::new("text/uri-list", gtk::TargetFlags::OTHER_APP, 0)];
    item.drag_source_set(gtk::gdk::ModifierType::BUTTON1_MASK, &targets, gtk::gdk::DragAction::COPY);
    item.connect_drag_data_get(move |_, _, data, _, _| {
        let uris: Vec<&str> = uris.iter().map(String::as_str).collect();
        data.set_uris(&uris);
    });
    report_end(&item, id);
    item
}

/// An item of the second window like `native_item`, dragging `text` as
/// text only (`text/plain` and GTK's other text targets), copy only.
#[cfg(target_os = "linux")]
fn native_text_item(id: &'static str, label: &str, text: String) -> gtk::EventBox {
    let item = gtk::EventBox::new();
    item.set_size_request(400, 40);
    item.add(&gtk::Label::new(Some(label)));
    let targets = gtk::TargetList::new(&[]);
    targets.add_text_targets(0);
    item.drag_source_set(gtk::gdk::ModifierType::BUTTON1_MASK, &[], gtk::gdk::DragAction::COPY);
    item.drag_source_set_target_list(Some(&targets));
    item.connect_drag_data_get(move |_, _, data, _, _| {
        data.set_text(&text);
    });
    report_end(&item, id);
    item
}

/// Prints the end of a drag from `item` as the page does.
#[cfg(target_os = "linux")]
fn report_end(item: &gtk::EventBox, id: &'static str) {
    item.connect_drag_end(move |_, ctx| {
        let effect = if ctx.drag_drop_succeeded() && !ctx.selected_action().is_empty() { "copy" } else { "none" };
        println!(r#"IPC source {{"ev":"source-dragend","id":"{id}","dropEffect":"{effect}"}}"#);
    });
}
