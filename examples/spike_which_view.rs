//! Spike for M3 T2: with two content views side by side, can Rust learn which
//! one the user clicked last, with no bridge into the page (D7: no IPC
//! handler, no injected scripts)?
//!
//! Two views, built the way `src/wrapper/mod.md` builds content views (no IPC handler,
//! no initialization script, no custom scheme), sit side by side in a
//! `gtk::Fixed`. Each loads a local file with a GET form holding one input.
//! On Linux the spike connects, on each view's WebKitWebView widget:
//!
//! - `button-press-event`, which fires for every click on the view;
//! - `focus-in-event` and `focus-out-event`, which fire when GTK keyboard
//!   focus enters or leaves the widget;
//!
//! and on the toplevel window `set-focus`, which names the widget that now
//! holds the window's focus. Each is logged to stdout as one line,
//! `SPIKE <signal> <view>`. Typed text is checked without any script: pressing
//! Enter submits the form, and the URL the view commits (`?q=...`) is logged
//! as `SPIKE load <view> <url>`.
//!
//! Environment:
//! - `SPIKE_DIR`: folder the two pages are written to (required).
//! - `SPIKE_SCRIPT=1`: give the right page a script of its own that calls
//!   `focus()` on its input after `SPIKE_FOCUS_MS` ms (default 4000), and
//!   `window.focus()` too. A page's own script, not an injected one: it
//!   tests whether a page can move GTK focus by itself.
//! - `SPIKE_LOCK=1`: only the view clicked last may hold GTK focus (the other
//!   has `can-focus` off), and a click grabs focus for the clicked view.
//! - `SPIKE_SECS`: how long to run before exiting (default 20).
//!
//! It was run under `Xvfb :92` with no window manager, driven by xdotool
//! (`mousemove --window W X Y click 1`, `type`, `key Tab`); the window sits at
//! 0,0, the left view's input at about (100, 72), the right's at (500, 72).

use std::time::Duration;

use tao::event::Event;
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::window::WindowBuilder;
use wry::{Rect, WebContext, WebViewBuilder};

#[cfg(target_os = "linux")]
use gtk::prelude::*;
#[cfg(target_os = "linux")]
use tao::platform::unix::WindowExtUnix;
#[cfg(target_os = "linux")]
use wry::{WebViewBuilderExtUnix, WebViewExtUnix};

fn rect(x: u32, w: u32) -> Rect {
    Rect {
        position: wry::dpi::LogicalPosition::new(x, 0).into(),
        size: wry::dpi::LogicalSize::new(w, 600).into(),
    }
}

fn page(name: &str, script: Option<u64>) -> String {
    let script = match script {
        Some(ms) => format!(
            "<script>setTimeout(function () {{ window.focus(); document.getElementById('q').focus(); \
             document.title = '{name} focused itself'; }}, {ms});</script>"
        ),
        None => String::new(),
    };
    format!(
        "<!doctype html><html><head><meta charset=utf-8><title>{name}</title></head>\
         <body style='font: 20px sans-serif'><p>{name}</p>\
         <form><input id=q name=q autocomplete=off><input name=view type=hidden value={name}></form>\
         <p><a href='#'>a link to tab to</a></p>{script}</body></html>"
    )
}

/// The platform hook this spike proposes: `on_activated` is called with the
/// view's key whenever the user presses a mouse button on the view.
#[cfg(target_os = "linux")]
fn install_activation_hook(view: &wry::WebView, key: &'static str, on_activated: impl Fn(&'static str) + 'static) {
    let webview = view.webview();
    webview.connect_button_press_event(move |_, event| {
        println!("SPIKE button-press {key} button={} type={:?}", event.button(), event.event_type());
        on_activated(key);
        gtk::glib::Propagation::Proceed
    });
    // The rest is observation only, to compare with the button press.
    webview.connect_focus_in_event(move |_, _| {
        println!("SPIKE focus-in {key}");
        gtk::glib::Propagation::Proceed
    });
    webview.connect_focus_out_event(move |_, _| {
        println!("SPIKE focus-out {key}");
        gtk::glib::Propagation::Proceed
    });
}

fn main() {
    let dir = std::path::PathBuf::from(std::env::var("SPIKE_DIR").expect("SPIKE_DIR"));
    let secs: u64 = std::env::var("SPIKE_SECS").ok().and_then(|s| s.parse().ok()).unwrap_or(20);
    let focus_ms: Option<u64> = (std::env::var("SPIKE_SCRIPT").as_deref() == Ok("1"))
        .then(|| std::env::var("SPIKE_FOCUS_MS").ok().and_then(|s| s.parse().ok()).unwrap_or(4000));
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::write(dir.join("left.html"), page("left", None)).unwrap();
    std::fs::write(dir.join("right.html"), page("right", focus_ms)).unwrap();
    let url = |name: &str| format!("file://{}", dir.join(name).display());

    let event_loop = EventLoopBuilder::<()>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    let window = WindowBuilder::new()
        .with_title("T2 spike")
        .with_inner_size(tao::dpi::LogicalSize::new(800, 600))
        .build(&event_loop)
        .unwrap();
    let mut context = WebContext::new(Some(dir.join("data")));

    #[cfg(target_os = "linux")]
    let fixed = {
        let fixed = gtk::Fixed::new();
        window.default_vbox().unwrap().pack_start(&fixed, true, true, 0);
        fixed.show_all();
        fixed
    };
    // Content-style views: no IPC handler, no initialization script, no
    // custom scheme. `with_focused(false)`: by default wry grabs GTK focus for
    // every view it builds, so the last one built would start focused.
    fn content<'a>(context: &'a mut WebContext, x: u32, name: &str, url: String) -> WebViewBuilder<'a> {
        let (key, title_key) = (name.to_string(), name.to_string());
        WebViewBuilder::new_with_web_context(context)
            .with_focused(false)
            .with_bounds(rect(x, 400))
            .with_url(url)
            .with_document_title_changed_handler(move |title| println!("SPIKE title {title_key} {title}"))
            .with_on_page_load_handler(move |event, url| {
                let event = if matches!(event, wry::PageLoadEvent::Started) { "started" } else { "finished" };
                println!("SPIKE load {key} {event} {url}");
            })
    }
    let left = content(&mut context, 0, "left", url("left.html"));
    #[cfg(target_os = "linux")]
    let left = left.build_gtk(&fixed).unwrap();
    #[cfg(target_os = "macos")]
    let left = left.build_as_child(&window).unwrap();
    let right = content(&mut context, 400, "right", url("right.html"));
    #[cfg(target_os = "linux")]
    let right = right.build_gtk(&fixed).unwrap();
    #[cfg(target_os = "macos")]
    let right = right.build_as_child(&window).unwrap();

    let last_clicked = std::rc::Rc::new(std::cell::Cell::new(""));
    #[cfg(target_os = "linux")]
    {
        // With SPIKE_LOCK=1 only the clicked view can take GTK focus, so
        // keyboard focus can't leave it by Tab.
        let lock = std::env::var("SPIKE_LOCK").as_deref() == Ok("1");
        let (l, r) = (left.webview(), right.webview());
        if lock {
            l.set_can_focus(false);
            r.set_can_focus(false);
        }
        for (view, key) in [(&left, "left"), (&right, "right")] {
            let last = last_clicked.clone();
            let (l, r) = (l.clone(), r.clone());
            install_activation_hook(view, key, move |key| {
                last.set(key);
                println!("SPIKE activated {key}");
                if lock {
                    let (on, off) = if key == "left" { (&l, &r) } else { (&r, &l) };
                    off.set_can_focus(false);
                    on.set_can_focus(true);
                    on.grab_focus();
                }
            });
        }
        let (l, r) = (left.webview(), right.webview());
        window.gtk_window().connect_set_focus(move |_, widget| {
            let name = match widget {
                Some(w) if *w == l.clone().upcast::<gtk::Widget>() => "left",
                Some(w) if *w == r.clone().upcast::<gtk::Widget>() => "right",
                Some(_) => "other",
                None => "none",
            };
            println!("SPIKE set-focus {name}");
        });
        gtk::glib::timeout_add_local_once(Duration::from_secs(secs), move || {
            let _ = proxy.send_event(());
        });
    }

    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::Wait;
        let _ = (&window, &left, &right, &last_clicked);
        if let Event::UserEvent(()) = event {
            println!("SPIKE exit last-clicked={}", last_clicked.get());
            *control_flow = ControlFlow::Exit;
        }
    });
}
