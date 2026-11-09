//! Spike for M3 T3: a draggable divider between two side-by-side content
//! views, and dimming a view natively (by Rust and GTK, not by page script,
//! since content views have no bridge, D7).
//!
//! Linux only: the views sit in a `gtk::Fixed`, placed the way
//! `platform::place` places them. Everything is driven by events; nothing
//! here runs on a clock (D57).
//!
//! Environment:
//! - `SPIKE_DIVIDER`: `native` (a `gtk::EventBox` in the `Fixed`, the
//!   default) or `web` (a narrow trusted-style web view with a bridge).
//! - `SPIKE_DIM`: how SIGUSR1 dims the left view: `opacity`
//!   (`gtk_widget_set_opacity`), `box` (a window-less `gtk::Box` painted
//!   semi-transparent black above the view), `eventbox` (the same with an
//!   input window, `gtk::EventBox`) or `none` (the default).
//! - `SPIKE_ANIMATE`: if set, the left page keeps repainting (a CSS
//!   animation), to check that the dimming survives the page's repaints.
//! - `SPIKE_DIM_BG`: if set, the `Fixed` is painted this CSS colour (for
//!   `opacity`, which fades the view towards whatever is behind it).
//!
//! SIGUSR1 toggles the dimming; SIGTERM, SIGINT or closing the window
//! exits. Everything worth checking is printed to stdout, one line each.

#[cfg(not(target_os = "linux"))]
fn main() {
    eprintln!("spike_divider is Linux only");
}

#[cfg(target_os = "linux")]
fn main() {
    linux::main();
}

#[cfg(target_os = "linux")]
mod linux {
    use std::cell::{Cell, RefCell};
    use std::rc::Rc;

    use gtk::prelude::*;
    use gtk::{gdk, glib};
    use tao::event::{Event, WindowEvent};
    use tao::event_loop::{ControlFlow, EventLoopBuilder};
    use tao::platform::unix::WindowExtUnix;
    use tao::window::WindowBuilder;
    use wry::{WebView, WebViewBuilder, WebViewBuilderExtUnix, WebViewExtUnix};

    const HEIGHT: i32 = 600;
    const WIDTH: i32 = 800;
    const DIVIDER: i32 = 6;
    const MIN_SIDE: i32 = 100;

    const PAGE: &str = "<!doctype html><html><body style='margin:0;background:#ffffff;font:20px sans-serif'>\
        <p style='padding:20px'>__NAME__ content view</p></body></html>";

    /// With `SPIKE_ANIMATE` set, the left page also moves a black square
    /// with a CSS animation, so it repaints all the time: a dimming that the
    /// page's own repaints undo would show up in the screenshots.
    const ANIMATION: &str = "<div style='position:absolute;top:300px;left:20px;width:40px;height:40px;background:#000;\
        animation:slide 2s linear infinite alternate'></div><style>@keyframes slide{to{transform:translateX(300px)}}</style>";

    const DIVIDER_PAGE: &str = r#"<!doctype html><html><body style="margin:0;background:#808080;cursor:col-resize;height:100vh">
<script>
let down = false;
addEventListener('mousedown', e => { down = true; window.ipc.postMessage('down ' + e.screenX); e.preventDefault(); });
addEventListener('mousemove', e => { if (down) window.ipc.postMessage('move ' + e.screenX); });
addEventListener('mouseup', e => { if (down) { down = false; window.ipc.postMessage('up ' + e.screenX); } });
</script></body></html>"#;

    enum User {
        Web(String),
        Quit,
    }

    enum Divider {
        Native(gtk::EventBox),
        Web(WebView),
    }

    enum Dim {
        None,
        Opacity,
        Overlay(gtk::Widget),
    }

    struct Spike {
        fixed: gtk::Fixed,
        left: WebView,
        right: WebView,
        divider: Divider,
        dim: Dim,
        dimmed: Cell<bool>,
        split: Cell<i32>,
        drag: Cell<Option<(f64, i32)>>,
        moves: Cell<u32>,
    }

    fn place_widget(fixed: &gtk::Fixed, widget: &impl IsA<gtk::Widget>, x: i32, w: i32) {
        fixed.move_(widget, x, 0);
        widget.set_size_request(w, HEIGHT);
        widget.queue_resize();
    }

    fn place_view(fixed: &gtk::Fixed, view: &WebView, x: i32, w: i32) {
        let _ = view.set_bounds(wry::Rect {
            position: wry::dpi::LogicalPosition::new(x, 0).into(),
            size: wry::dpi::LogicalSize::new(w, HEIGHT).into(),
        });
        place_widget(fixed, &view.webview(), x, w);
    }

    impl Spike {
        /// Lays the two views out with the divider's left edge at `split`.
        fn layout(&self, split: i32) {
            let split = split.clamp(MIN_SIDE, WIDTH - DIVIDER - MIN_SIDE);
            self.split.set(split);
            let right_x = split + DIVIDER;
            place_view(&self.fixed, &self.left, 0, split);
            place_view(&self.fixed, &self.right, right_x, WIDTH - right_x);
            match &self.divider {
                Divider::Native(b) => place_widget(&self.fixed, b, split, DIVIDER),
                Divider::Web(v) => place_view(&self.fixed, v, split, DIVIDER),
            }
            if let Dim::Overlay(o) = &self.dim {
                place_widget(&self.fixed, o, 0, split);
            }
        }

        fn press(&self, root_x: f64) {
            self.drag.set(Some((root_x, self.split.get())));
            self.moves.set(0);
            println!("drag-start root_x={root_x:.0} split={}", self.split.get());
        }

        fn motion(&self, root_x: f64) {
            let Some((start_x, start_split)) = self.drag.get() else { return };
            // What the pointer was over when the event came: judged against
            // the layout before this event moves anything. The window sits
            // at the screen's origin in the spike, so root x is window x.
            let over = |split: i32| {
                if root_x < split as f64 {
                    "left"
                } else if root_x >= (split + DIVIDER) as f64 {
                    "right"
                } else {
                    "divider"
                }
            };
            let before = over(self.split.get());
            self.layout(start_split + (root_x - start_x).round() as i32);
            self.moves.set(self.moves.get() + 1);
            let split = self.split.get();
            println!(
                "drag-move root_x={root_x:.0} over_before={before} over_after={} left_width={split} right_width={}",
                over(split),
                WIDTH - split - DIVIDER
            );
        }

        fn release(&self, root_x: f64) {
            if self.drag.take().is_some() {
                println!("drag-end root_x={root_x:.0} split={} moves={}", self.split.get(), self.moves.get());
            }
        }

        fn toggle_dim(&self) {
            let on = !self.dimmed.get();
            self.dimmed.set(on);
            match &self.dim {
                Dim::None => {}
                Dim::Opacity => self.left.webview().set_opacity(if on { 0.5 } else { 1.0 }),
                Dim::Overlay(o) => o.set_visible(on),
            }
            println!("dim {}", if on { "on" } else { "off" });
        }
    }

    fn css(widget: &impl IsA<gtk::Widget>, rule: &str) {
        let provider = gtk::CssProvider::new();
        provider.load_from_data(rule.as_bytes()).expect("valid CSS");
        widget.style_context().add_provider(&provider, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
    }

    pub fn main() {
        let divider_kind = std::env::var("SPIKE_DIVIDER").unwrap_or_else(|_| "native".into());
        let dim_kind = std::env::var("SPIKE_DIM").unwrap_or_else(|_| "none".into());
        let event_loop = EventLoopBuilder::<User>::with_user_event().build();
        let proxy = event_loop.create_proxy();
        let window = WindowBuilder::new()
            .with_title("T3 spike")
            .with_inner_size(tao::dpi::LogicalSize::new(WIDTH, HEIGHT))
            .with_resizable(false)
            .build(&event_loop)
            .unwrap();

        let fixed = gtk::Fixed::new();
        window.default_vbox().unwrap().pack_start(&fixed, true, true, 0);
        if let Ok(bg) = std::env::var("SPIKE_DIM_BG") {
            css(&fixed, &format!("* {{ background-color: {bg}; }}"));
            // A Fixed draws no background of its own; the window does.
            css(window.gtk_window(), &format!("* {{ background-color: {bg}; }}"));
        }
        fixed.show_all();

        let build =
            |name: &str| WebViewBuilder::new().with_html(PAGE.replace("__NAME__", name)).build_gtk(&fixed).unwrap();
        let left = if std::env::var_os("SPIKE_ANIMATE").is_some() {
            WebViewBuilder::new()
                .with_html(PAGE.replace("__NAME__", "Left").replace("</body>", &format!("{ANIMATION}</body>")))
                .build_gtk(&fixed)
                .unwrap()
        } else {
            build("Left")
        };
        let right = build("Right");

        let divider = if divider_kind == "web" {
            let proxy = proxy.clone();
            let view = WebViewBuilder::new()
                .with_incognito(true)
                .with_html(DIVIDER_PAGE)
                .with_ipc_handler(move |request| {
                    let _ = proxy.send_event(User::Web(request.body().clone()));
                })
                .build_gtk(&fixed)
                .unwrap();
            Divider::Web(view)
        } else {
            let strip = gtk::EventBox::new();
            strip.set_events(
                gdk::EventMask::BUTTON_PRESS_MASK
                    | gdk::EventMask::BUTTON_RELEASE_MASK
                    | gdk::EventMask::POINTER_MOTION_MASK,
            );
            css(&strip, "* { background-color: #808080; }");
            fixed.put(&strip, 0, 0);
            strip.show();
            Divider::Native(strip)
        };

        // The overlay goes into the Fixed after the views, so it is drawn
        // after them, above the left view.
        let dim = match dim_kind.as_str() {
            "opacity" => Dim::Opacity,
            "box" | "eventbox" => {
                let overlay: gtk::Widget = if dim_kind == "box" {
                    gtk::Box::new(gtk::Orientation::Vertical, 0).upcast()
                } else {
                    let e = gtk::EventBox::new();
                    e.set_events(gdk::EventMask::BUTTON_PRESS_MASK);
                    e.connect_button_press_event(|_, ev| {
                        println!("overlay-click root_x={:.0}", ev.root().0);
                        glib::Propagation::Proceed
                    });
                    e.upcast()
                };
                css(&overlay, "* { background-color: rgba(0,0,0,0.5); }");
                fixed.put(&overlay, 0, 0);
                overlay.set_no_show_all(true);
                overlay.hide();
                Dim::Overlay(overlay)
            }
            _ => Dim::None,
        };

        for (name, view) in [("left", &left), ("right", &right)] {
            view.webview().connect_focus_in_event(move |_, _| {
                println!("focus-in {name}");
                glib::Propagation::Proceed
            });
        }

        let spike = Rc::new(Spike {
            fixed: fixed.clone(),
            left,
            right,
            divider,
            dim,
            dimmed: Cell::new(false),
            split: Cell::new(0),
            drag: Cell::new(None),
            moves: Cell::new(0),
        });
        spike.layout((WIDTH - DIVIDER) / 2);

        if let Divider::Native(strip) = &spike.divider {
            let s = spike.clone();
            strip.connect_button_press_event(move |_, ev| {
                if ev.button() == 1 {
                    s.press(ev.root().0);
                }
                glib::Propagation::Stop
            });
            let s = spike.clone();
            strip.connect_motion_notify_event(move |_, ev| {
                s.motion(ev.root().0);
                glib::Propagation::Stop
            });
            let s = spike.clone();
            strip.connect_button_release_event(move |_, ev| {
                s.release(ev.root().0);
                glib::Propagation::Stop
            });
            // Report the GDK window the strip's events arrive on, and
            // whether it is a native X window, for the report.
            strip.connect_map(|w| {
                if let Some(win) = w.window() {
                    println!("strip-window has_native={}", win.has_native());
                }
            });
        }

        {
            let s = spike.clone();
            glib::unix_signal_add_local(libc::SIGUSR1, move || {
                s.toggle_dim();
                glib::ControlFlow::Continue
            });
        }
        for signal in [libc::SIGTERM, libc::SIGINT] {
            let proxy = proxy.clone();
            glib::unix_signal_add_local(signal, move || {
                let _ = proxy.send_event(User::Quit);
                glib::ControlFlow::Continue
            });
        }

        println!("ready divider={divider_kind} dim={dim_kind} pid={}", std::process::id());
        let cell = RefCell::new(Some(window));
        event_loop.run(move |event, _, control_flow| {
            *control_flow = ControlFlow::Wait;
            match event {
                Event::UserEvent(User::Web(message)) => {
                    let mut parts = message.splitn(2, ' ');
                    let (kind, x) = (parts.next().unwrap_or(""), parts.next().and_then(|x| x.parse::<f64>().ok()));
                    match (kind, x) {
                        ("down", Some(x)) => spike.press(x),
                        ("move", Some(x)) => spike.motion(x),
                        ("up", Some(x)) => spike.release(x),
                        _ => {}
                    }
                }
                Event::UserEvent(User::Quit) | Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => {
                    cell.borrow_mut().take();
                    *control_flow = ControlFlow::Exit;
                }
                _ => {}
            }
        });
    }
}
