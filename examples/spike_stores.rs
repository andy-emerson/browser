//! Spike for assumption A3 (M1 T3): a content view with a persistent store
//! and a trusted-style view with a never-on-disk store, side by side in one
//! window, configured the way `src/wrapper/mod.md` configures them.
//!
//! The persistent view loads `$SPIKE_PERSISTENT_URL` and the never-on-disk
//! view loads `$SPIKE_PRIVATE_URL`. Run twice with the same data folder (first
//! to set a cookie, then to check it); the test server's log shows which
//! cookies each request carried.

use std::time::{Duration, Instant};

use tao::event::Event;
use tao::event_loop::{ControlFlow, EventLoop};
use tao::window::WindowBuilder;
use wry::{Rect, WebContext, WebViewBuilder};

#[cfg(target_os = "linux")]
use gtk::prelude::*;
#[cfg(target_os = "linux")]
use tao::platform::unix::WindowExtUnix;
#[cfg(target_os = "linux")]
use wry::WebViewBuilderExtUnix;

fn rect(x: u32, w: u32) -> Rect {
    Rect {
        position: wry::dpi::LogicalPosition::new(x, 0).into(),
        size: wry::dpi::LogicalSize::new(w, 600).into(),
    }
}

fn main() {
    let event_loop = EventLoop::new();
    let window = WindowBuilder::new().with_title("A3 spike").build(&event_loop).unwrap();
    let data_dir = std::env::var("SPIKE_DATA_DIR").expect("SPIKE_DATA_DIR");
    let persistent_url = std::env::var("SPIKE_PERSISTENT_URL").expect("SPIKE_PERSISTENT_URL");
    let private_url = std::env::var("SPIKE_PRIVATE_URL").expect("SPIKE_PRIVATE_URL");
    let mut context = WebContext::new(Some(std::path::PathBuf::from(data_dir)));

    #[cfg(target_os = "linux")]
    let fixed = {
        let fixed = gtk::Fixed::new();
        window.default_vbox().unwrap().pack_start(&fixed, true, true, 0);
        fixed.show_all();
        fixed
    };
    let persistent = WebViewBuilder::new_with_web_context(&mut context)
        .with_bounds(rect(0, 400))
        .with_url(&persistent_url);
    let private = WebViewBuilder::new().with_incognito(true).with_bounds(rect(400, 400)).with_url(&private_url);
    #[cfg(target_os = "linux")]
    let (_p, _q) = (persistent.build_gtk(&fixed).unwrap(), private.build_gtk(&fixed).unwrap());
    #[cfg(target_os = "macos")]
    let (_p, _q) = (persistent.build_as_child(&window).unwrap(), private.build_as_child(&window).unwrap());

    let start = Instant::now();
    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::WaitUntil(Instant::now() + Duration::from_millis(100));
        let _ = &window;
        if start.elapsed() > Duration::from_secs(3) {
            *control_flow = ControlFlow::Exit;
        }
        if let Event::LoopDestroyed = event {}
    });
}
