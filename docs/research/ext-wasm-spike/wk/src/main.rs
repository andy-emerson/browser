//! Spike: pandoc.wasm inside a WebKitGTK view built the way Mako builds a
//! trusted view (wry 0.57.1 custom protocol "app", a Content-Security-Policy
//! header on every response, the IPC bridge). Prints the page's reports
//! and the web process's peak RSS, then exits.
//!
//! Env: SPIKE_DIR (folder with pandoc.wasm, pandoc-glue.js, readme.md,
//! big.md, filter.lua), SPIKE_CSP (the policy), SPIKE_BIG=1 (also the 1 MB
//! document), SPIKE_SECONDS (timeout, default 900).

use std::borrow::Cow;
use std::time::Instant;
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::platform::unix::WindowExtUnix;
use tao::window::WindowBuilder;
use wry::http::{header, Request, Response};
use wry::{WebViewBuilder, WebViewBuilderExtUnix};

enum Ev {
    Done,
}

/// Peak RSS (VmHWM) of this process's WebKit web processes.
fn web_process_hwm() -> Vec<String> {
    let me = std::process::id().to_string();
    let mut out = vec![];
    for e in std::fs::read_dir("/proc").unwrap().flatten() {
        let s = std::fs::read_to_string(e.path().join("status")).unwrap_or_default();
        let name = s.lines().next().unwrap_or("");
        if !name.contains("WebKitWeb") {
            continue;
        }
        let pp = s.lines().find(|l| l.starts_with("PPid:")).unwrap_or("").split_whitespace().nth(1).unwrap_or("");
        let hwm = s.lines().find(|l| l.starts_with("VmHWM")).unwrap_or("").to_string();
        out.push(format!("{} ppid={} {}{}", name, pp, hwm, if pp == me { " (ours)" } else { "" }));
    }
    out
}

fn main() {
    let dir = std::env::var("SPIKE_DIR").expect("SPIKE_DIR");
    let csp = std::env::var("SPIKE_CSP").expect("SPIKE_CSP");
    let big = std::env::var("SPIKE_BIG").is_ok();
    let secs: u64 = std::env::var("SPIKE_SECONDS").ok().and_then(|s| s.parse().ok()).unwrap_or(900);
    println!("CSP: {csp}");
    let glue = std::fs::read_to_string(format!("{dir}/pandoc-glue.js")).unwrap();
    let page = include_str!("../page.html").replace("/*GLUE*/", &glue);
    let start = Instant::now();

    let event_loop = EventLoopBuilder::<Ev>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    let window = WindowBuilder::new().with_title("ext-wasm spike").build(&event_loop).unwrap();
    let csp2 = csp.clone();
    let out_dir = dir.clone();
    let builder = WebViewBuilder::new()
        .with_incognito(true)
        .with_custom_protocol("app".into(), move |_id, req: Request<Vec<u8>>| {
            let path = req.uri().path().to_string();
            if let Some(name) = path.strip_prefix("/upload/") {
                let n = req.body().len();
                std::fs::write(format!("{dir}/wk-upload-{name}"), req.body()).unwrap();
                println!("host received upload {name}: {} {n} bytes", req.method());
                return Response::builder()
                    .header("Content-Security-Policy", csp2.as_str())
                    .body(Cow::Owned(format!("{n}").into_bytes()))
                    .unwrap();
            }
            let (body, kind): (Vec<u8>, &str) = match path.as_str() {
                "/page.html" => (page.clone().into_bytes(), "text/html; charset=utf-8"),
                "/pandoc.wasm" => (std::fs::read(format!("{dir}/pandoc.wasm")).unwrap(), "application/wasm"),
                "/readme.md" | "/big.md" | "/filter.lua" => (std::fs::read(format!("{dir}{path}")).unwrap(), "text/plain; charset=utf-8"),
                _ => (b"not found".to_vec(), "text/plain"),
            };
            Response::builder()
                .header(header::CONTENT_TYPE, kind)
                .header("Content-Security-Policy", csp2.as_str())
                .body(Cow::Owned(body))
                .unwrap()
        })
        .with_url(if big { "app://localhost/page.html?big" } else { "app://localhost/page.html" })
        .with_ipc_handler(move |req: Request<String>| {
            let at = start.elapsed().as_secs_f64();
            let body = req.body();
            if body.contains("\"k\":\"file\"") {
                use base64::Engine;
                let v: serde_json_lite::V = serde_json_lite::parse(body);
                let bytes = base64::engine::general_purpose::STANDARD.decode(v.b64).unwrap();
                let path = format!("{out_dir}/wk-{}", v.name);
                std::fs::write(&path, &bytes).unwrap();
                println!("[{at:7.1}s] host received file {} ({} bytes, message {} chars) -> {path}", v.name, bytes.len(), body.len());
                return;
            }
            println!("[{at:7.1}s] {body}");
            if body.starts_with("{\"k\":\"done\"") {
                proxy.send_event(Ev::Done).ok();
            }
        });
    let _view = builder.build_gtk(window.default_vbox().unwrap()).unwrap();

    event_loop.run(move |event, _, flow| {
        *flow = ControlFlow::WaitUntil(Instant::now() + std::time::Duration::from_millis(500));
        let quit = match event {
            Event::UserEvent(Ev::Done) => true,
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => true,
            _ => start.elapsed().as_secs() > secs,
        };
        if quit {
            for l in web_process_hwm() {
                println!("web process: {l}");
            }
            println!("total {:.1}s", start.elapsed().as_secs_f64());
            std::process::exit(0);
        }
    });
}

/// Just enough JSON for {"k":"file","name":...,"b64":...}.
mod serde_json_lite {
    pub struct V {
        pub name: String,
        pub b64: String,
    }
    fn field(s: &str, k: &str) -> String {
        let key = format!("\"{k}\":\"");
        let i = s.find(&key).unwrap() + key.len();
        let j = s[i..].find('"').unwrap();
        s[i..i + j].to_string()
    }
    pub fn parse(s: &str) -> V {
        V { name: field(s, "name"), b64: field(s, "b64") }
    }
}
