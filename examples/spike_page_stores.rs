//! Spike for M3 T4 (decision D46): every content view gets its own site-data
//! store, in memory only.
//!
//! Several content views sit side by side in one window, all loading the same
//! local HTTP origin, served by a tiny server inside this process on
//! `$SPIKE_PORT` (default 18094). The server appends one line per request to
//! `$SPIKE_LOG`, with the path and the `Cookie` header the request carried.
//!
//! `$SPIKE_STORES` picks how the views get their stores:
//! - `per-view` (the claim): each view is built incognito, which on Linux makes
//!   wry give it its own `webkit_web_context_new_ephemeral()`, and on macOS its
//!   own `WKWebsiteDataStore.nonPersistentDataStore()`;
//! - `shared` (the control, today's D26): every view is built on one
//!   `WebContext` whose store lives in `$SPIKE_DATA_DIR`.
//!
//! `$SPIKE_PHASE` is `set` or `check`. In `set`, view A loads `/set`, which sets
//! a server cookie, a script cookie, a localStorage item and an IndexedDB
//! record; once A reports that it is done, every other view loads `/check`. In
//! `check` (the second run, after a restart), every view loads `/check` at
//! once. `/check` reports by `fetch('/report?...')` and by its title what the
//! view can see: `document.cookie`, the localStorage item, and the IndexedDB
//! record. `$SPIKE_VIEWS` is the number of views (default 2, at least 2).
//!
//! When every view has reported, the spike prints how long the views took to
//! build and to report, and on Linux the proportional memory (PSS) of this
//! process and all its descendants (the WebKit web and network processes),
//! then exits.

use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tao::event::Event;
use tao::event_loop::{ControlFlow, EventLoopBuilder, EventLoopProxy};
use tao::window::WindowBuilder;
use wry::{Rect, WebContext, WebView, WebViewBuilder};

#[cfg(target_os = "linux")]
use gtk::prelude::*;
#[cfg(target_os = "linux")]
use tao::platform::unix::WindowExtUnix;
#[cfg(target_os = "linux")]
use wry::WebViewBuilderExtUnix;

/// A report from a page, passed from the server thread to the event loop.
#[derive(Debug)]
struct Report {
    what: String,
    view: String,
}

const SET_PAGE: &str = r#"<!doctype html><title>setting</title><script>
const view = new URLSearchParams(location.search).get("view");
const report = (what, extra) => fetch("/report?" + new URLSearchParams({ what, view, ...extra }));
document.cookie = "js=" + view + "; Max-Age=86400; Path=/";
localStorage.setItem("ls", view);
const r = indexedDB.open("spike", 1);
r.onupgradeneeded = () => r.result.createObjectStore("s");
r.onerror = () => report("set-error", { error: String(r.error) });
r.onsuccess = () => {
  const tx = r.result.transaction("s", "readwrite");
  tx.objectStore("s").put(view, "k");
  tx.oncomplete = () => { document.title = "set " + view; report("set-done", { cookie: document.cookie }); };
  tx.onerror = () => report("set-error", { error: String(tx.error) });
};
</script>"#;

const CHECK_PAGE: &str = r#"<!doctype html><title>checking</title><script>
const view = new URLSearchParams(location.search).get("view");
const out = { what: "check", view, cookie: document.cookie, ls: String(localStorage.getItem("ls")) };
const done = () => { document.title = JSON.stringify(out); fetch("/report?" + new URLSearchParams(out)); };
const r = indexedDB.open("spike", 1);
r.onupgradeneeded = () => { out.idb_existed = "no"; r.result.createObjectStore("s"); };
r.onerror = () => { out.idb = "error: " + r.error; done(); };
r.onsuccess = () => {
  const get = r.result.transaction("s").objectStore("s").get("k");
  get.onsuccess = () => { out.idb = String(get.result); done(); };
  get.onerror = () => { out.idb = "error: " + get.error; done(); };
};
</script>"#;

fn serve(port: u16, log: PathBuf, proxy: EventLoopProxy<Report>) {
    let listener = TcpListener::bind(("127.0.0.1", port)).expect("bind the test port");
    let log = Arc::new(Mutex::new(log));
    let proxy = Arc::new(Mutex::new(proxy));
    for stream in listener.incoming().flatten() {
        let (log, proxy) = (log.clone(), proxy.clone());
        std::thread::spawn(move || handle(stream, &log, &proxy));
    }
}

fn handle(mut stream: TcpStream, log: &Mutex<PathBuf>, proxy: &Mutex<EventLoopProxy<Report>>) {
    let mut reader = BufReader::new(stream.try_clone().unwrap());
    let mut line = String::new();
    if reader.read_line(&mut line).is_err() {
        return;
    }
    let target = line.split_whitespace().nth(1).unwrap_or("/").to_string();
    let mut cookie = String::new();
    loop {
        let mut header = String::new();
        if reader.read_line(&mut header).unwrap_or(0) == 0 || header.trim().is_empty() {
            break;
        }
        if let Some((name, value)) = header.split_once(':') {
            if name.eq_ignore_ascii_case("cookie") {
                cookie = value.trim().to_string();
            }
        }
    }
    let url = url::Url::parse(&format!("http://x{target}")).unwrap();
    let query = |key: &str| url.query_pairs().find(|(k, _)| k == key).map(|(_, v)| v.into_owned()).unwrap_or_default();
    {
        let path = log.lock().unwrap();
        let mut file = std::fs::OpenOptions::new().create(true).append(true).open(&*path).unwrap();
        let entry = serde_json::json!({
            "path": url.path(),
            "query": url.query_pairs().into_owned().collect::<std::collections::BTreeMap<String, String>>(),
            "cookie": cookie,
        });
        writeln!(file, "{entry}").unwrap();
    }
    let (body, extra) = match url.path() {
        "/set" => (SET_PAGE, format!("Set-Cookie: srv={}; Max-Age=86400; Path=/\r\n", query("view"))),
        "/check" => (CHECK_PAGE, String::new()),
        "/report" => {
            let _ = proxy.lock().unwrap().send_event(Report { what: query("what"), view: query("view") });
            ("ok", String::new())
        }
        _ => ("<!doctype html><title>ok</title>", String::new()),
    };
    let _ = write!(
        stream,
        "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nCache-Control: no-store\r\n{extra}Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
}

fn rect(i: usize, width: u32) -> Rect {
    Rect {
        position: wry::dpi::LogicalPosition::new(i as u32 * width, 0).into(),
        size: wry::dpi::LogicalSize::new(width, 300).into(),
    }
}

fn view_name(i: usize) -> String {
    ((b'A' + i as u8) as char).to_string()
}

/// PSS in KiB of `pid` and all its descendants, and those processes' names.
#[cfg(target_os = "linux")]
fn tree_pss(pid: u32) -> (u64, Vec<String>) {
    let mut parents: Vec<(u32, u32)> = Vec::new();
    for entry in std::fs::read_dir("/proc").unwrap().flatten() {
        let Ok(child) = entry.file_name().to_string_lossy().parse::<u32>() else { continue };
        let Ok(stat) = std::fs::read_to_string(format!("/proc/{child}/stat")) else { continue };
        let after = &stat[stat.rfind(')').unwrap() + 2..];
        let ppid = after.split_whitespace().nth(1).unwrap().parse().unwrap();
        parents.push((child, ppid));
    }
    let mut tree = vec![pid];
    let mut i = 0;
    while i < tree.len() {
        let p = tree[i];
        tree.extend(parents.iter().filter(|(_, pp)| *pp == p).map(|(c, _)| *c));
        i += 1;
    }
    let pss = tree
        .iter()
        .filter_map(|p| std::fs::read_to_string(format!("/proc/{p}/smaps_rollup")).ok())
        .filter_map(|s| s.lines().find(|l| l.starts_with("Pss:")).map(|l| l.split_whitespace().nth(1).unwrap().parse::<u64>().unwrap()))
        .sum();
    let names = tree.iter().filter_map(|p| std::fs::read_to_string(format!("/proc/{p}/comm")).ok()).map(|n| n.trim().to_string()).collect();
    (pss, names)
}

fn main() {
    let started = Instant::now();
    let env = |k: &str| std::env::var(k).unwrap_or_else(|_| panic!("{k} is not set"));
    let data_dir = PathBuf::from(env("SPIKE_DATA_DIR"));
    let log = PathBuf::from(env("SPIKE_LOG"));
    let stores = env("SPIKE_STORES");
    let phase = env("SPIKE_PHASE");
    let port: u16 = std::env::var("SPIKE_PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(18094);
    let count: usize = std::env::var("SPIKE_VIEWS").ok().and_then(|n| n.parse().ok()).unwrap_or(2).max(2);
    assert!(stores == "per-view" || stores == "shared", "SPIKE_STORES is per-view or shared");
    assert!(phase == "set" || phase == "check", "SPIKE_PHASE is set or check");

    let event_loop = EventLoopBuilder::<Report>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    std::thread::spawn(move || serve(port, log, proxy));
    let window = WindowBuilder::new().with_title("T4 spike").build(&event_loop).unwrap();
    let origin = format!("http://127.0.0.1:{port}");

    #[cfg(target_os = "linux")]
    let fixed = {
        let fixed = gtk::Fixed::new();
        window.default_vbox().unwrap().pack_start(&fixed, true, true, 0);
        fixed.show_all();
        fixed
    };
    // Only the shared control makes a context on the data folder: merely
    // making one writes salts, an HSTS database and a cache folder there,
    // even if no view is built on it. A per-view view is built incognito, and
    // wry then ignores any context it is given.
    let mut shared = (stores == "shared").then(|| WebContext::new(Some(data_dir.clone())));
    let build_started = Instant::now();
    let views: Vec<WebView> = (0..count)
        .map(|i| {
            let name = view_name(i);
            let builder = if let Some(shared) = shared.as_mut() {
                WebViewBuilder::new_with_web_context(shared)
            } else {
                WebViewBuilder::new().with_incognito(true)
            };
            let first = if phase == "set" && i > 0 { "about:blank".to_string() } else {
                format!("{origin}/{}?view={name}", if phase == "set" { "set" } else { "check" })
            };
            let builder = builder
                .with_bounds(rect(i, 1600 / count as u32))
                .with_url(&first)
                .with_document_title_changed_handler(move |title| println!("title {name}: {title}"));
            #[cfg(target_os = "linux")]
            let view = builder.build_gtk(&fixed).unwrap();
            #[cfg(target_os = "macos")]
            let view = builder.build_as_child(&window).unwrap();
            view
        })
        .collect();
    let built = build_started.elapsed();
    println!("stores={stores} phase={phase} views={count}: built in {built:?}");

    let mut checked = 0;
    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::WaitUntil(Instant::now() + Duration::from_millis(200));
        let _ = &window;
        match event {
            Event::UserEvent(report) => {
                println!("report {}: {}", report.view, report.what);
                if report.what == "set-done" {
                    for (i, view) in views.iter().enumerate().skip(1) {
                        view.load_url(&format!("{origin}/check?view={}", view_name(i))).unwrap();
                    }
                } else if report.what == "set-error" {
                    println!("FAILED: view A could not set its data");
                    *control_flow = ControlFlow::Exit;
                } else if report.what == "check" {
                    checked += 1;
                    let expected = if phase == "set" { count - 1 } else { count };
                    if checked == expected {
                        println!("all reported {:?} after start", started.elapsed());
                        #[cfg(target_os = "linux")]
                        {
                            let (pss, procs) = tree_pss(std::process::id());
                            println!("memory: {pss} KiB PSS across {} processes: {procs:?}", procs.len());
                        }
                        *control_flow = ControlFlow::Exit;
                    }
                }
            }
            _ if started.elapsed() > Duration::from_secs(30) => {
                println!("FAILED: timed out with {checked} reports");
                *control_flow = ControlFlow::Exit;
            }
            _ => {}
        }
    });
}
