//! A drop target in another program, for the integration tests (M4 T6, D99).
//!
//! D99 leaves dragging out of a page to the engine. To see a drag out
//! reach another program, `tests/integration/run.py` (the `drag-out`
//! scenario) runs this as a second process and drags text, a link and an
//! image from a page in the browser onto it. It is plain GTK, not a web
//! view, so what it receives is what the system's drag and drop carried
//! between the two programs, with no page of ours at the receiving end.
//!
//! The window, titled `drop-receiver`, is at (1210,250), 180x400, with no
//! decorations: on the suite's 1400x900 screen, right of the browser's
//! 1200x800 window, so with no window manager to stack them a drop on it
//! can't land in the browser instead. It takes drops only from other
//! programs (`OTHER_APP`).
//!
//! Each motion of a drag over it is answered (the drag's status: accepted,
//! with the action the source suggests, if the source offers one of our
//! targets), the answer flushed on this program's own connection to the X
//! server, and only then reported as `MOTION <x> <y>` (window coordinates).
//! So once the harness has read such a line, the answer has been written
//! to the X server's socket before the harness sends its release (through
//! xdotool, on another connection). That is all this guarantees: the X
//! server doesn't promise to handle requests from two connections in the
//! order they were written, so the release could still, in principle, reach
//! the source first. In practice it removed the refused drops seen when the
//! release was sent without waiting (M4 T6: 3 of 36 drags before, 0 of 36
//! after).
//!
//! For each drop it prints one line, `DROP {...}`, with the targets the
//! source offered, the one GTK chose (the first of ours, in the order
//! below, that the source offers), and what it carried: the bytes as text,
//! or, for an image, their length, whether they start as a PNG does, and
//! the width and height in its header. The drop is then finished as a
//! success (`DestDefaults::ALL`), so the source is told the drop happened.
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
    window.set_default_size(180, 400);
    window.move_(1210, 250);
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
    window.connect_drag_motion(|w, ctx, x, y, time| {
        let action = if w.drag_dest_find_target(ctx, None).is_some() { ctx.suggested_action() } else { gdk::DragAction::empty() };
        ctx.drag_status(action, time);
        w.display().flush();
        println!("MOTION {x} {y}");
        true
    });
    window.connect_drag_data_received(|_, ctx, _, _, data, _, _| {
        let offered: Vec<String> = ctx.list_targets().iter().map(|a| a.name().to_string()).collect();
        let target = data.target().name().to_string();
        let bytes = data.data();
        let report = if target.starts_with("image/") {
            // A PNG's header chunk (IHDR) follows its 8-byte signature and
            // the chunk's length and type: width, then height, big-endian.
            let png = bytes.starts_with(b"\x89PNG\r\n\x1a\n") && bytes.len() >= 24 && &bytes[12..16] == b"IHDR";
            let size = |at: usize| png.then(|| u32::from_be_bytes([bytes[at], bytes[at + 1], bytes[at + 2], bytes[at + 3]]));
            serde_json::json!({ "offered": offered, "target": target, "length": bytes.len(),
                                "png": png, "width": size(16), "height": size(20) })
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
