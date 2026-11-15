//! A drop target in another program, for the integration tests (M4 T6, D99).
//!
//! D99 leaves dragging out of a page to the engine. To see a drag out
//! reach another program, `tests/integration/run.py` (the `drag-out`
//! scenario) runs this as a second process and drags text, a link and an
//! image from a page in the browser onto it. It is plain GTK, not a web
//! view, so what it receives is what the system's drag and drop carried
//! between the two programs, with no page of ours at the receiving end.
//!
//! The window, titled `drop-receiver`, is at (900,300), 400x400, with no
//! decorations. It takes drops only from other programs (`OTHER_APP`). For
//! each drop it prints one line, `DROP {...}`, with the targets the source
//! offered, the one GTK chose (the first of ours, in the order below, that
//! the source offers), and what it carried: the bytes as text, or, for an
//! image, their length and whether they start as a PNG does. The drop is
//! then finished as a success (`DestDefaults::ALL`), so the source is told
//! the drop happened.
//!
//! Environment: `RECEIVER_SECONDS` (default 60) is how long the process
//! runs, so a harness that dies can't leave it behind for long.

#[cfg(target_os = "linux")]
fn main() {
    use gtk::prelude::*;
    use gtk::{gdk, glib};

    gtk::init().expect("gtk init");
    let seconds: u32 = std::env::var("RECEIVER_SECONDS").ok().and_then(|s| s.parse().ok()).unwrap_or(60);
    let window = gtk::Window::new(gtk::WindowType::Toplevel);
    window.set_title("drop-receiver");
    window.set_decorated(false);
    window.set_default_size(400, 400);
    window.move_(900, 300);
    window.add(&gtk::Label::new(Some("drop here")));
    // An image first, so an image drag gives its pixels rather than its
    // address; then a URI list (a link); then text.
    let names = ["image/png", "text/uri-list", "UTF8_STRING", "text/plain;charset=utf-8", "text/plain"];
    let targets: Vec<gtk::TargetEntry> = names
        .iter()
        .enumerate()
        .map(|(i, n)| gtk::TargetEntry::new(n, gtk::TargetFlags::OTHER_APP, i as u32))
        .collect();
    window.drag_dest_set(
        gtk::DestDefaults::ALL,
        &targets,
        gdk::DragAction::COPY | gdk::DragAction::MOVE | gdk::DragAction::LINK,
    );
    window.connect_drag_data_received(|_, ctx, _, _, data, _, _| {
        let offered: Vec<String> = ctx.list_targets().iter().map(|a| a.name().to_string()).collect();
        let target = data.target().name().to_string();
        let bytes = data.data();
        let report = if target.starts_with("image/") {
            serde_json::json!({ "offered": offered, "target": target, "length": bytes.len(),
                                "png": bytes.starts_with(b"\x89PNG") })
        } else {
            serde_json::json!({ "offered": offered, "target": target,
                                "text": String::from_utf8_lossy(&bytes) })
        };
        println!("DROP {report}");
    });
    window.connect_destroy(|_| gtk::main_quit());
    window.show_all();
    println!("READY");
    glib::timeout_add_seconds_local(seconds, || {
        gtk::main_quit();
        glib::ControlFlow::Break
    });
    gtk::main();
}

// The receiver is for the Linux integration suite only; elsewhere the
// example builds (as `cargo test` builds every example) and does nothing.
#[cfg(not(target_os = "linux"))]
fn main() {}
