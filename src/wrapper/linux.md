# Wrapper: Linux (WebKitGTK)

This is the wrapper's Linux document (`WHAT.md`, "The four parts"): the
platform code behind the boundary that `wrapper/mod.md` describes, in the
order that document lists it. `macos.md` follows the same order.

On Linux the engine is WebKitGTK, reached through wry and, where wry doesn't
reach, through the `webkit2gtk` crate's bindings. Two things make this the
larger of the platform modules:

- Views are GTK widgets. They sit in a `gtk::Fixed` inside tao's window,
  and wry's `set_bounds` alone doesn't keep them where they are put (see
  `place`).
- Content rules use WebKitGTK's user content filters, which have no safe
  binding in the `webkit2gtk` crate, so a small, contained amount of FFI is
  used here (under "Content rules": `ContentRules`, the store's `start`,
  its callbacks and `finish`, and `forget_content_rules`). The one other
  `unsafe` block is in `harden_content_view`.

The block lists are downloaded with libsoup (`fetch`), the HTTP library
WebKitGTK itself is built on, through the `soup3` crate the `webkit2gtk`
crate already depends on.

WebKitGTK also reports what wry doesn't about a content view's load:
whether it is loading (`is_loading`), and when the main frame's load fails
(`build_content`).

GTK also reports what wry doesn't: which view was clicked (spike T2), and
drags with the widget they started in (spike T1). Focus is GTK's, and the
dimming of an unfocused view is painted by GTK, and the divider of a pair
is a GTK widget (spike T3).

Everything here runs on the GTK main thread, the one tao's event loop runs
on.

```rust
use std::cell::{Cell, RefCell};
use std::collections::{HashMap, HashSet};
use std::ffi::{c_void, CString};
use std::path::{Path, PathBuf};
use std::ptr;
use std::rc::Rc;

use gtk::glib::translate::ToGlibPtr;
use gtk::glib::object::{Cast, ObjectType};
use gtk::prelude::*;
use gtk::{gdk, gio, glib};
use tao::platform::unix::WindowExtUnix;
use tao::window::Window;
use untitled::ui::{DownloadEvent, DownloadState, Rect};
use webkit2gtk::{DownloadExt, SettingsExt, URIResponseExt, WebContextExt, WebViewExt};
use wry::{WebView, WebViewBuilder, WebViewBuilderExtUnix, WebViewExtUnix};

use super::FullScreen;
```

## The container

tao's window on Linux holds a vertical box. The container is a `gtk::Fixed`
packed into it to fill the window: a `Fixed` places each child at an exact
position, which is what the layout (`ui.md`) needs, since it gives every
view its own rectangle and they never overlap. Every view, trusted or
content, is built into this one container.

Besides the views, the container holds the dimming (below) and the view
that holds the focus (under "Keeping the focus").

```rust
pub struct Container {
    fixed: gtk::Fixed,
    dim: Rc<Cell<Option<Rect>>>,
    focused: Focused,
}
```

Making the container puts the `Fixed` in the window, then adds the dimming
to it, and connects the window's handler that keeps the keyboard in the
focused page. Every view is then built into the `Fixed` (`build`).

```rust
impl Container {
    pub fn new(window: &std::rc::Rc<Window>) -> Container {
        let fixed = gtk::Fixed::new();
        let vbox = window.default_vbox().expect("tao provides a default vbox");
        vbox.pack_start(&fixed, true, true, 0);
        fixed.show_all();
        let dim = new_dim(&fixed);
        let focused = hold_focus(window);
        Container { fixed, dim, focused }
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        builder.build_gtk(&self.fixed)
    }
}
```

### Dimming

The dimming (D56) is a rectangle painted 50% black over the unfocused view
of a pair. It is not a widget: the `Fixed`'s own drawing paints it, after
the views have drawn, so it lies over them, and there is nothing under the
pointer but the view. A widget there (until D148 it was a `gtk::Box`)
lets clicks through, having no window of its own (spike T3), but not
drops: GTK finds a drop's widget as the topmost widget under the pointer,
which was the box, and then looks only up its parents, which don't
include the view, so a drop on the dimmed half reached nothing (B42). Now
a drop on either half reaches that half (D148).

`new_dim` connects the painting, after the `Fixed`'s own `draw` handler,
which draws the views, and returns the rectangle it paints, which starts
empty.

```rust
fn new_dim(fixed: &gtk::Fixed) -> Rc<Cell<Option<Rect>>> {
    let dim: Rc<Cell<Option<Rect>>> = Rc::default();
    let over = dim.clone();
    fixed.connect_local("draw", true, move |args| {
        let cr = args[1].get::<gtk::cairo::Context>().expect("draw is given a cairo context");
        if let Some(r) = over.get() {
            cr.set_source_rgba(0.0, 0.0, 0.0, 0.5);
            cr.rectangle(r.x as f64, r.y as f64, r.width as f64, r.height as f64);
            let _ = cr.fill();
        }
        Some(false.to_value())
    });
    dim
}
```

`dim` sets the rectangle to paint, or none, and has the `Fixed` drawn
again where it changed.

```rust
impl Container {
    pub fn dim(&self, over: Option<Rect>) {
        if self.dim.replace(over) != over {
            self.fixed.queue_draw();
        }
    }
}
```

### Placing a view

`wrapper/mod.md` places a view by calling wry's `set_bounds` and then this
function. Inside a `gtk::Fixed`, `set_bounds` only gives the view a
temporary allocation, which GTK's next layout pass undoes, so here the
view's position in the `Fixed` and its size request are set as well, and a
new layout pass is queued. Positions may be negative: a hidden page's view
is placed left of the window (`wrapper/mod.md`).

```rust
pub fn place(view: &WebView, x: i32, y: i32, width: i32, height: i32) {
    let webview = view.webview();
    if let Some(fixed) = webview.parent().and_then(|p| p.downcast::<gtk::Fixed>().ok()) {
        fixed.move_(&webview, x, y);
    }
    webview.set_size_request(width, height);
    webview.queue_resize();
}
```

### The divider

The divider between the two pages of a pair (D39) is a strip in the
container: a GTK widget rather than a web view, which `place` puts over a
rectangle, or hides.

```rust
pub struct Divider {
    fixed: gtk::Fixed,
    strip: gtk::EventBox,
}
```

`on_drag` is called with the pointer's x in the container's coordinates
(the layout's) on every move of a drag. GTK merges motions that queue up,
but each one it delivers has the pointer's current position. Each move
moves the strip under the pointer, and the next move, the one that takes
the pointer off the strip again, comes as a leave event rather than a
motion, so a leave is a move too. Only the first button drags: the strip
acts on a motion or a leave only while that button is held, as the event's
state says, so a pointer passing over it, or a drag with another button,
does nothing.

The x is taken from the pointer's position on the screen, less the
container's, rather than from the event's position in the strip, because
the strip itself moves. The container has no window of its own, so its
allocation is relative to the window's, whose origin is the screen
position.

```rust
impl Container {
    pub fn add_divider(&self, on_drag: impl Fn(f64) + 'static) -> Divider {
        let strip = new_strip();
        let fixed = self.fixed.clone();
        let moved = Rc::new(move |state: gdk::ModifierType, root_x: f64| {
            if !state.contains(gdk::ModifierType::BUTTON1_MASK) {
                return;
            }
            if let Some(window) = fixed.window() {
                let (_, origin_x, _) = window.origin();
                on_drag(root_x - (origin_x + fixed.allocation().x()) as f64);
            }
        });
        let on_motion = moved.clone();
        strip.connect_motion_notify_event(move |_, event| {
            on_motion(event.state(), event.root().0);
            glib::Propagation::Stop
        });
        strip.connect_leave_notify_event(move |_, event| {
            moved(event.state(), event.root().0);
            glib::Propagation::Stop
        });
        strip.set_no_show_all(true);
        self.fixed.put(&strip, 0, 0);
        Divider { fixed: self.fixed.clone(), strip }
    }
}
```

The strip is a `gtk::EventBox`, with a GDK window of its own, so it gets
the pointer's events, and a `col-resize` cursor. A press of any button on
it starts GTK's implicit grab, so the strip keeps getting the pointer's
events until the button is released, even while the pointer is over a
content view (spike T3).

```rust
fn new_strip() -> gtk::EventBox {
    let strip = gtk::EventBox::new();
    strip.set_events(
        gdk::EventMask::BUTTON_PRESS_MASK | gdk::EventMask::BUTTON1_MOTION_MASK | gdk::EventMask::LEAVE_NOTIFY_MASK,
    );
    let css = gtk::CssProvider::new();
    css.load_from_data(b"* { background-color: #c8c8c8; }").expect("valid CSS");
    strip.style_context().add_provider(&css, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
    strip.connect_realize(|strip| {
        if let Some(window) = strip.window() {
            window.set_cursor(gdk::Cursor::from_name(&window.display(), "col-resize").as_ref());
        }
    });
    strip.connect_button_press_event(|_, _| glib::Propagation::Stop);
    strip
}
```

The strip is shown before it is sized, because GTK doesn't pass on a size
request changed while a widget is hidden: the `Fixed` keeps the old
request, and a strip shown at a new place with an old, larger size makes
the window grow. (Checked with a small GTK program, 2026-11-14, for the
dimming when it was a widget: sized while hidden, a box kept its old
900-pixel width and the window grew from 1,200 to 1,800 pixels.)

```rust
impl Divider {
    pub fn place(&self, at: Option<Rect>) {
        let Some(r) = at else {
            self.strip.hide();
            return;
        };
        self.fixed.move_(&self.strip, r.x as i32, r.y as i32);
        self.strip.show();
        self.strip.set_size_request(r.width as i32, r.height as i32);
    }
}
```

## Building a content view

`wrapper/mod.md` hands over a content view's builder, which already carries wry's
navigation handler (every navigation is checked there, the same on every
platform), the downloads to follow, `opener`, given for a new page a page
opened, `nav`, the view's navigator, `_judge`, how a download chosen from
the link menu is judged (unused here: it is for macOS's link menu,
`macos.md`, "Downloading from the link menu"), and `on_failed`, what to do when the main frame's load fails.
The view is built, then its downloads followed (`Downloads::watch`, under
"Downloads"; a new page's are its opener's, below), given the failure
hook, and its drops watched (`watch_drops`, under "Watching drops on a
page"), before it loads anything,
since `main.rs` navigates it only later.

A new page's view is built on its opener's (WebKitGTK's related view,
which wry 0.57.1 needs for a view it hands back to WebKit): it shares the
opener's web process, which keeps the page's link to its opener, and its
site-data store (D126). It has settings of its own, as every view here
must, since full screen is allowed by a setting, for the focused page only
(`allow_full_screen`). WebKitGTK shares the opener's settings object only
with a view made by `webkit_web_view_new_with_related_view`; wry 0.57.1
makes the view with the related view and a content manager of its own,
and no settings, and WebKit then gives it new ones. A probe built both
ways and compared the settings objects: shared for the first, not for
wry's. So nothing is added here. The same holds of its user content
manager, which holds its content rules: wry gives the view a new one
together with the related view, and a probe at the M4 merge compared the
new page's manager with its opener's: not the same. WebKitGTK still
applies the opener's rules to a page it opened, which shares its web
process (`blocklists-popups` at the M4 merge, 9417d2b); with one trust
switch (D154) every view made under the same setting has the same rules,
so nothing is added here: the lists' rules go to the opener's manager,
which governs the new page (`OPENER_GOVERNS`, under "Content rules").

A new page's view shares its opener's WebKit context too: WebKitGTK gives
a related view the related view's context, and wry 0.57.1 then sets no
other (`create_webview` in its `webkitgtk/mod.rs`). The context is what
announces downloads, and the opener's is already followed, so `watch` is
not called again for a new page: a second call would report every
download of that context twice. wry's download hook reaches a new page's
downloads the same way, through the opener's context: wry registers the
new view's own hook on a fresh context the view doesn't use. Read from
wry's source; no scenario downloads from a new page.

wry reports a load only when it commits and when it finishes, not when it
fails (which includes a load the user stopped); then the mark of the
user's navigation ends (`ui.md`). WebKitGTK's `load-failed` signal reports
it, for the main frame only, so there is no frame load to filter out. The
handler returns `false`, which leaves the failure to WebKit's own handling
(its error page) as before.

```rust
pub fn build_content(
    container: &Container,
    builder: WebViewBuilder,
    downloads: &Downloads,
    opener: Option<&wry::NewWindowFeatures>,
    nav: Rc<RefCell<untitled::ui::ViewNavigator>>,
    _judge: impl Fn(String) -> bool + 'static,
    on_failed: impl Fn() + 'static,
) -> wry::Result<WebView> {
    let builder = match opener {
        Some(o) => builder.with_related_view(o.opener.webview.clone()),
        None => builder,
    };
    let view = container.build(builder)?;
    if opener.is_none() {
        downloads.watch(&view);
    }
    view.webview().connect_load_failed(move |_webview, _event, _uri, _error| {
        on_failed();
        false
    });
    add_anchoring(&view)?;
    watch_drops(&view, nav);
    Ok(view)
}
```

`created` is what WebKit is answered with for a new page's view: the view
itself, as wry hands it back.

```rust
pub fn created(view: &WebView) -> wry::NewWindowResponse {
    wry::NewWindowResponse::Create { webview: view.webview() }
}
```

Last the view is given the anchoring script (`wrapper/mod.md`, D127): a
user script of the view's user content manager, made for a named script
world (`webkit_user_script_new_for_world`), which WebKit creates on first
use and keeps apart from the page's own world. It is injected into every
frame (the click guard runs in each; the script itself anchors only in the
top-level frame), at the start of each document, with no allow or block
list, so it runs in every page the view shows. Its one script message
handler, the click guard's, is registered in that world only (below, "The
guard at the widget"). A view whose user content manager can't be had is
not used (wry's `InitScriptError`).

```rust
fn add_anchoring(view: &WebView) -> wry::Result<()> {
    use webkit2gtk::{UserContentInjectedFrames, UserContentManagerExt, UserScript, UserScriptInjectionTime};
    let manager = view.webview().user_content_manager().ok_or(wry::Error::InitScriptError)?;
    let script = UserScript::for_world(
        super::anchoring_script(),
        UserContentInjectedFrames::AllFrames,
        UserScriptInjectionTime::Start,
        super::ANCHORING_WORLD,
        &[],
        &[],
    );
    manager.add_script(&script);
    Ok(())
}
```

## Which view was clicked

Content views have no bridge (D7), so a click in one is reported by GTK:
`button-press-event` on the view's widget, for any mouse button, before
WebKit handles it (spike T2). The press goes on to WebKit as usual.

```rust
pub fn on_click(view: &WebView, on: impl Fn() + 'static) {
    view.webview().connect_button_press_event(move |_, _| {
        on();
        glib::Propagation::Proceed
    });
}
```

## The guard at the widget

The click guard's presses held back before WebKit sees them
(`wrapper/mod.md`, "The guard at the widget", Q37). The script's messages
come through `untitledGuard`, a script message handler of the view's user
content manager (wry gives each view its own) registered in the
anchoring script's world only
(`webkit_user_content_manager_register_script_message_handler_in_world`),
so the page's own world has no `window.webkit` of ours. A message is
`"<copy> 0"`, `"<copy> 1"`, or `"<copy> 1 <x> <y>"`; the copies whose last
message was a 1 are kept, except a 1 for a place at least a pixel from
where the pointer now is on the screen, which was sent before that copy
saw the pointer move. Where the pointer is comes from the widget's own
events: `motion-notify-event`, `enter-notify-event` and `leave-notify-event`, in root
coordinates, as the script's `screenX` and `screenY` are.

A press on the view's widget (`button-press-event`, which GTK emits to
the handlers connected to it before WebKit's own, the class handler:
spike T2), of any button, is held back while any copy is kept; the extra
press GTK adds for a double or triple click, and the release, follow
that press's decision (`HeldPresses`), whatever the copies say by then,
so WebKit gets a press and its release together or neither. WebKit then
sees nothing of a press held back, so the page gets no pointer event, no
click and no context menu from it.

Every copy is forgotten when the pointer moves to a new place: a motion,
or the pointer leaving or coming into the view, at another place than
the last one seen. Every crossing counts, whatever made it: one at the
same place (the view moved or shown under a still pointer, or a grab, a
menu's or a select's popup, starting or ending with the pointer still)
forgets nothing, and one at another place is the pointer having moved,
which the page learns too (WebKit passes the crossing that ends a grab to
the page; the review of M5 T3, round 5, found that leaving out a grab's
crossings left the browser holding the place from before the grab, so
it disregarded every 1 for where the pointer had gone). Every copy is forgotten too at the start of
each load and at its commit (`load-changed`, started and committed): a 1
the old page sent as it went is forgotten with it, since the web process
sends the commit after the old page's messages; a load that swaps the web
process (another site, sometimes) has the old page's messages come on
the old process's connection, which isn't ordered with the commit, and so
one sent as the page went can still hold the new page's first still
press back, until a move. Neither the motion nor the crossing is
stopped, so the script learns from them as before. This is connected
after every other press handler of the view (`wrapper/mod.md`), so a
press held back still reaches those.

```rust
const GUARD_HANDLER: &str = "untitledGuard";

pub fn guard_presses(view: &WebView) {
    use javascriptcore::ValueExt;
    use webkit2gtk::{LoadEvent, UserContentManagerExt};
    let webview = view.webview();
    let Some(manager) = webview.user_content_manager() else {
        return;
    };
    let stopping: Rc<RefCell<HashSet<String>>> = Rc::default();
    let place: Rc<Cell<Option<(f64, f64)>>> = Rc::default();
    manager.register_script_message_handler_in_world(GUARD_HANDLER, super::ANCHORING_WORLD);
    let (told, now) = (stopping.clone(), place.clone());
    manager.connect_script_message_received(Some(GUARD_HANDLER), move |_, result| {
        let Some(text) = result.js_value().map(|value| value.to_str()) else {
            return;
        };
        let words: Vec<&str> = text.split(' ').collect();
        match words[..] {
            [copy, "1", x, y] => {
                let at = x.parse::<f64>().ok().zip(y.parse::<f64>().ok());
                let left = matches!((at, now.get()), (Some((ax, ay)), Some((px, py))) if (ax - px).abs() >= 1.0 || (ay - py).abs() >= 1.0);
                if at.is_some() && !left {
                    told.borrow_mut().insert(copy.to_string());
                }
            }
            [copy, "1"] => {
                told.borrow_mut().insert(copy.to_string());
            }
            [copy, "0"] => {
                told.borrow_mut().remove(copy);
            }
            _ => {}
        }
    });
    let standing_in: Rc<Cell<bool>> = Rc::default();
    let pointer_at = {
        let (stopping, place, standing_in) = (stopping.clone(), place.clone(), standing_in.clone());
        move |at: (f64, f64)| {
            if !standing_in.get() && place.get() != Some(at) {
                place.set(Some(at));
                stopping.borrow_mut().clear();
            }
        }
    };
    let moved = pointer_at.clone();
    webview.connect_motion_notify_event(move |_, event| {
        moved(event.root());
        glib::Propagation::Proceed
    });
    let entered = pointer_at.clone();
    webview.connect_enter_notify_event(move |_, event| {
        entered(event.root());
        glib::Propagation::Proceed
    });
    webview.connect_leave_notify_event(move |_, event| {
        pointer_at(event.root());
        glib::Propagation::Proceed
    });
    let loading = stopping.clone();
    webview.connect_load_changed(move |_, event| {
        if matches!(event, LoadEvent::Started | LoadEvent::Committed) {
            loading.borrow_mut().clear();
        }
    });
    let held: Rc<RefCell<HeldPresses>> = Rc::default();
    let released = held.clone();
    webview.connect_button_press_event(move |webview, event| {
        let first = event.event_type() == gdk::EventType::ButtonPress;
        if held.borrow_mut().press(event.button(), first, !stopping.borrow().is_empty()) {
            if first {
                standing_in.set(true);
                move_to_press(webview, event);
                standing_in.set(false);
            }
            glib::Propagation::Stop
        } else {
            glib::Propagation::Proceed
        }
    });
    webview.connect_button_release_event(move |_, event| {
        if released.borrow_mut().release(event.button()) {
            glib::Propagation::Stop
        } else {
            glib::Propagation::Proceed
        }
    });
}
```

At a press WebKit first updates what is under the pointer, so the
documents there get the engine's boundary events at the still pointer's
place (a frame put under a still pointer learns its place from them, and
the next move teaches it what is under it, as D135 has it). A press held
back never reaches WebKit, so in its place WebKit gets a move to where the
press was, a motion event at the press's place, time and modifiers from
the same device: what is under the pointer is updated as at the press,
and nothing is pressed. `gtk_widget_event` hands it to the view's
handlers at once, the browser's own among them, which pass it by while
it is handed over (`standing_in`), so it never makes the browser forget
anything, whatever place it last saw. The page does see it: a
`mousemove` at the press's place, where a press that reached WebKit would
have given it none. Its `movementX` and `movementY` are 0 when the last
thing WebKit saw was a motion at that place (as WebKit's own after a
scroll under a still pointer); after a grab they carry the jump since
WebKit's last motion (700 in the grab run), since WebKit measures
movement from motions, not crossings (T3 round 6 review). GTK 3 gives no setter for a
motion event's fields, so they are written into the event GDK made, the
one `unsafe` block: the window's reference is the event's own, released
when the event is freed (as `gdk_event_free` does for every event).

```rust
fn move_to_press(webview: &webkit2gtk::WebView, press: &gdk::EventButton) {
    use gtk::glib::translate::{ToGlibPtr, ToGlibPtrMut};
    let Some(window) = press.window() else {
        return;
    };
    let mut motion = gdk::Event::new(gdk::EventType::MotionNotify);
    let (x, y) = press.position();
    let (x_root, y_root) = press.root();
    // SAFETY: `motion` is a GdkEvent of type GDK_MOTION_NOTIFY, so its
    // `motion` member is the one in use; each field written is that
    // member's own, with a value of its type; the window is given a
    // reference of its own, which the event releases when freed.
    unsafe {
        let event: *mut gdk::ffi::GdkEvent = motion.to_glib_none_mut().0;
        let raw = event as *mut gdk::ffi::GdkEventMotion;
        (*raw).window = window.to_glib_full();
        (*raw).send_event = 0;
        (*raw).time = press.time();
        (*raw).x = x;
        (*raw).y = y;
        (*raw).x_root = x_root;
        (*raw).y_root = y_root;
        (*raw).state = press.state().bits();
        (*raw).is_hint = 0;
        (*raw).axes = ptr::null_mut();
    }
    motion.set_device(press.device().as_ref());
    webview.event(&motion);
}
```

Which presses are held back, by button, whatever its number (GTK's have
no upper bound): a click's press decides, and the extra presses of a
double or triple click and the release follow it (tested in
`mod.tests.md`).

```rust
#[derive(Default)]
pub struct HeldPresses {
    held: HashSet<u32>,
}

impl HeldPresses {
    // A press of `button`: `first` for a click's press, not for the extra
    // press GTK adds after it for a double or triple click; `stopping`,
    // what the click guard says now. Whether to hold it back.
    pub fn press(&mut self, button: u32, first: bool, stopping: bool) -> bool {
        if first {
            if stopping {
                self.held.insert(button);
            } else {
                self.held.remove(&button);
            }
        }
        self.held.contains(&button)
    }

    // A release of `button`: whether to hold it back, as its press was.
    pub fn release(&mut self, button: u32) -> bool {
        self.held.remove(&button)
    }
}
```

## Keeping the focus

Keys go only to the focused view (D38). `main.rs` calls `set_focusable` on
every page's view, `on` for the focused one only, and then gives that one
the keyboard. A view with `can-focus` off can't take the keyboard, so GTK
never moves it to another page (spike T2). The container also remembers the
focused view, weakly, so a dropped view is forgotten.

```rust
impl Container {
    pub fn set_focusable(&self, view: &WebView, on: bool) {
        let webview: gtk::Widget = view.webview().upcast();
        webview.set_can_focus(on);
        let mut focused = self.focused.borrow_mut();
        if on {
            *focused = Some(webview.downgrade());
        } else if focused.as_ref().and_then(|f| f.upgrade()) == Some(webview) {
            *focused = None;
        }
    }
}
```

The focused view is held weakly, shared between the container and the
window's `focus` handler below.

```rust
type Focused = Rc<RefCell<Option<glib::WeakRef<gtk::Widget>>>>;
```

Tab mustn't take the keyboard out of the focused page either, to the bar or
the pane, which keep `can-focus` so that a click can still put the keyboard
in them. When a page has no more to move to, GTK moves the focus by asking
the window to (its `focus` signal); while the focused page holds the
keyboard, the handler connected here, when the container is made, stops
it, so the keyboard stays in the page. A click in the bar or the pane gives
them the keyboard directly, without that signal.

```rust
fn hold_focus(window: &Window) -> Focused {
    let focused: Focused = Rc::default();
    let locked = focused.clone();
    window.gtk_window().connect_focus(move |w, _| {
        let held = locked.borrow().as_ref().and_then(|f| f.upgrade());
        if held.is_some() && w.focused_widget() == held {
            glib::Propagation::Stop
        } else {
            glib::Propagation::Proceed
        }
    });
    focused
}
```

## Refusing drags from outside

A trusted view takes no drop that started outside it (D7, D45). GTK
emits `drag-motion` and `drag-drop` to the handlers connected here before
WebKit's own, and one that returns `true` ends the signal, so WebKit, and
the page, never see such a drag. The source is told nothing was dropped.
A drag that started in the view itself goes on as usual (spike T1). wry's
own handlers, where the view has them, were connected when the view was
built and still run first.
`on_refused` is called for every refused motion, which GTK reports each
time the pointer moves over the view, and for a refused drop.

A view given `takes` (the launcher, D118, D143; the bar, M5 T12) takes a
drop from outside itself, here, natively, and still never shows it to its page: a drag
offering addresses (`text/uri-list`: files, folders and links) or text is
told it may copy, and its drop asks the source for its data here, as
addresses if it offers them and otherwise as text. On the bar that is
said of a file too, though the bar then takes no file (`ui::bar_drop`),
and the drop's source is then told nothing was dropped. A list of
addresses can hold links as well as files, and which it holds is in its
data. GTK lets a motion handler ask for the data before the drop and
answer later (`drag-motion`'s documented way; WebKit does it), so the
cursor could show none for files; that isn't built (more state here, and
the source asked for its data at every drag over the bar; recorded as
open work). GTK delivers the data
in `drag-data-received`, which this handler takes only for the drop it
asked for and then ends, so WebKit's own handler, which would pass the
data to the page, never runs; nothing else of WebKit's asks for data from
outside, since its motion handler never runs. `takes` is given the
addresses, in the source's order, or the text as one item, saying which,
and whether the drag started in one of the browser's own views (GTK names
its source widget only then; D147). The source is told the drop succeeded
if it carried anything and `takes` took it (the bar takes no file).
Checking the rest is main's. A drag offering neither is refused as on
any trusted view.

```rust
pub fn guard_drags(view: &WebView, on_refused: impl Fn() + 'static, takes: Option<super::Drops>) {
    let webview = view.webview();
    let me: gtk::Widget = webview.clone().upcast();
    let foreign = Rc::new(move |ctx: &gdk::DragContext| ctx.drag_get_source_widget().as_ref() != Some(&me));
    let on_refused = Rc::new(on_refused);
    let wanted = gtk::TargetList::new(&[]);
    wanted.add_uri_targets(0);
    wanted.add_text_targets(1);
    let target = {
        let takes = takes.is_some();
        Rc::new(move |w: &webkit2gtk::WebView, ctx: &gdk::DragContext| {
            if takes { w.drag_dest_find_target(ctx, Some(&wanted)) } else { None }
        })
    };
    let asked = Rc::new(Cell::new(false));
    let from_view = Rc::new(Cell::new(false));
    let (is_foreign, refused, takes_target) = (foreign.clone(), on_refused.clone(), target.clone());
    webview.connect_drag_motion(move |w, ctx, _, _, time| {
        if !is_foreign(ctx) {
            return false;
        }
        if takes_target(w, ctx).is_some() {
            ctx.drag_status(gdk::DragAction::COPY, time);
        } else {
            refused();
            ctx.drag_status(gdk::DragAction::empty(), time);
        }
        true
    });
    let (asking, from_ours) = (asked.clone(), from_view.clone());
    webview.connect_drag_drop(move |w, ctx, _, _, time| {
        if !foreign(ctx) {
            return false;
        }
        match target(w, ctx) {
            Some(t) => {
                asking.set(true);
                from_ours.set(ctx.drag_get_source_widget().is_some());
                w.drag_get_data(ctx, &t, time);
            }
            None => {
                on_refused();
                ctx.drag_finish(false, false, time);
            }
        }
        true
    });
    let Some(takes) = takes else { return };
    webview.connect_drag_data_received(move |w, ctx, _, _, data, _, time| {
        if !asked.replace(false) {
            return;
        }
        w.stop_signal_emission_by_name("drag-data-received");
        let uris: Vec<String> = data.uris().iter().map(|u| u.to_string()).collect();
        let as_text = uris.is_empty();
        let items = if as_text { data.text().map(|t| vec![t.to_string()]).unwrap_or_default() } else { uris };
        let taken = !items.is_empty() && takes(super::Carried { items, from_view: from_view.get(), as_text });
        ctx.drag_finish(taken, false, time);
    });
}
```

## Watching drops on a page

A drop on a web page works only on an element that takes it (D97, D144);
a navigation of the content view to exactly the address dropped is
refused, once (`wrapper/mod.md`). `watch_drops`, called by
`build_content` for every content view, marks that address in the
view's navigator. GTK hands the view the drag's data in
`drag-data-received` when WebKit asks for it, which it does as the drag
enters, and this handler reads it there before WebKit does, taking
nothing from it: the first address of a `text/uri-list` (a link, or a
file or folder as its `file:` URL), or, if the drag offers no such list,
the first line of a `_NETSCAPE_URL`, the address WebKit would load. At the
drop, before WebKit's own handler, that address is marked; if the data
for this drag hasn't come yet, it is marked when it comes. A drag that
started in the view itself is left alone: WebKit loads nothing for it. Any
input the view gets, a mouse button or a key pressed, ends the mark
(`ViewNavigator::pressed`), so the user can still click or Tab and Return
to a link to the address the page took. None of
these handlers stops the signal, so WebKit and the page see the drag as
before.

```rust
fn watch_drops(view: &WebView, nav: Rc<RefCell<untitled::ui::ViewNavigator>>) {
    let webview = view.webview();
    let me: gtk::Widget = webview.clone().upcast();
    let seen: Rc<RefCell<Option<(gdk::DragContext, String)>>> = Rc::default();
    let waiting: Rc<RefCell<Option<gdk::DragContext>>> = Rc::default();
    let (seen_by, waiting_on, marks) = (seen.clone(), waiting.clone(), nav.clone());
    webview.connect_drag_data_received(move |_, ctx, _, _, data, _, _| {
        let address = match data.target().name().as_str() {
            "text/uri-list" => data.uris().first().map(|u| u.to_string()),
            "_NETSCAPE_URL" if !seen_by.borrow().as_ref().is_some_and(|(c, _)| c == ctx) => {
                String::from_utf8_lossy(&data.data()).lines().next().map(str::to_string)
            }
            _ => None,
        };
        let Some(address) = address.filter(|a| !a.is_empty()) else { return };
        if waiting_on.borrow().as_ref() == Some(ctx) {
            waiting_on.replace(None);
            marks.borrow_mut().dropped(&address);
        } else {
            seen_by.replace(Some((ctx.clone(), address)));
        }
    });
    let marks = nav.clone();
    webview.connect_drag_drop(move |_, ctx, _, _, _| {
        if ctx.drag_get_source_widget().as_ref() == Some(&me) {
            return false;
        }
        match seen.borrow_mut().take() {
            Some((c, address)) if &c == ctx => marks.borrow_mut().dropped(&address),
            _ => {
                waiting.replace(Some(ctx.clone()));
            }
        }
        false
    });
    let keyed = nav.clone();
    webview.connect_button_press_event(move |_, _| {
        nav.borrow_mut().pressed();
        glib::Propagation::Proceed
    });
    webview.connect_key_press_event(move |_, _| {
        keyed.borrow_mut().pressed();
        glib::Propagation::Proceed
    });
}
```

## Taking drops on the launcher and the bar

`take_drops` is how a view given `takes` (the launcher, the bar) is built: on Linux with no
drag-and-drop handler of wry's. The guard above takes its drops, and
wry's handler would only get in the way: it keeps the paths of any
`text/uri-list` the view receives, the guard's own request included, and
at the view's next drop it finishes that drop itself with those old paths,
before the guard's handler can run.

```rust
pub fn take_drops<'a>(builder: WebViewBuilder<'a>, _takes: &super::Drops) -> WebViewBuilder<'a> {
    builder
}
```

## Content rules

The local-network guard (D20, D60) is enforced by WebKit itself: what a
page loads (images, scripts, fetches, WebSockets and frames) is checked
against content-blocking rules that `viewer.md` writes as JSON. On
Linux WebKit compiles that JSON into a user content filter, and the filter
is added to each content view's user content manager. Trusted views never
get it: they load only bundled pages, which their own Content-Security-Policy
restricts (`wrapper/mod.md`).

The guard's rules are compiled once at launch and the one compiled filter
is shared by every content view. If they can't be compiled, `main.rs`
refuses to show any web content and exits, since without them the guard
doesn't hold.

The block lists' rules (D102, D103) are a second filter, compiled by a
helper process into a store in the data folder (D137), and loaded from
there by the browser. Each content view has its own user content manager
(wry builds one per view), and `main.rs` adds the lists' filter to it as
the view is made, while the browser is untrusted (D154), alongside the
guard's, which every content view always has. A newer set of the lists
is swapped into every living untrusted view, added before the older set
is taken off; the guard's filter is never taken off. WebKit applies each
filter on its own: a request is blocked if either filter blocks it, and an
exception in the lists (`ignore-previous-rules`) never undoes the guard.

### The compiled rules

`ContentRules` owns one reference to a compiled filter, and releases it
when dropped; `main.rs` keeps the guard's for the life of the browser, and
the lists' for as long as they are in force.

```rust
pub struct ContentRules {
    filter: *mut webkit2gtk_sys::WebKitUserContentFilter,
}
```

A filter is added to a rule store (`RuleStore`): a user content
manager, held for as long as `main.rs` keeps the store; WebKit keeps its
own reference to the filter while it is added. `main.rs` adds the guard's
rules to every content view's own store (`rule_store`) before the view
loads anything, so no request of the page escapes them, and gives the
page no view if it has no store.

The lists' rules go to the rule store that governs a view.
A page opened from another is governed by its opener's manager, not by
its own (above, "Building a content view"): the `blocklists-popups`
scenario at the M4 merge, 9417d2b, and at a301a19 a pop-up whose opener
had closed followed the closed opener's last rules. So `OPENER_GOVERNS`
tells `main.rs` to give such a page its opener's store, and keep it while
the page lives; a filter added to a closed opener's manager reaches the
pages it governs (the `blocklists-orphan-popups` scenario). `rule_store`
is a view's own manager, as a store. `add_to` and `remove_from` add a
filter to a store and take it off: `main.rs` takes an older set of the
lists off once a newer one has been added (D154). WebKit removes a filter
by its identifier, and each set of the lists has its own (`main.md`,
`set_id`), so the newer set, added first, stays.

```rust
impl ContentRules {
    pub fn add_to(&self, store: &RuleStore) {
        unsafe { webkit2gtk_sys::webkit_user_content_manager_add_filter(manager_ptr(&store.0), self.filter) };
    }

    pub fn remove_from(&self, store: &RuleStore) {
        unsafe { webkit2gtk_sys::webkit_user_content_manager_remove_filter(manager_ptr(&store.0), self.filter) };
    }
}
```

```rust
pub const OPENER_GOVERNS: bool = true;
```

```rust
#[derive(Clone)]
pub struct RuleStore(webkit2gtk::UserContentManager);
```

```rust
pub fn rule_store(view: &WebView) -> Result<RuleStore, String> {
    view.webview().user_content_manager().map(RuleStore).ok_or_else(|| "no user content manager".to_string())
}
```

```rust
fn manager_ptr(manager: &webkit2gtk::UserContentManager) -> *mut webkit2gtk_sys::WebKitUserContentManager {
    ToGlibPtr::<*mut webkit2gtk_sys::WebKitUserContentManager>::to_glib_none(manager).0
}
```

```rust
impl Drop for ContentRules {
    fn drop(&mut self) {
        unsafe { webkit2gtk_sys::webkit_user_content_filter_unref(self.filter) };
    }
}
```

### The store

WebKitGTK compiles rules through a filter store, which keeps compiled
filters in a folder on disk (`main.rs` passes `content-rules` in the
browser's data folder for the guard, and `block-lists` for the lists)
under an identifier. Every operation on it is asynchronous: it returns at
once, and WebKit calls back when it is done.

`start` begins one operation on the store in `store_dir`: saving (that is,
compiling) the JSON it is given, or loading what was saved under the
identifier. `done` is called with the outcome when WebKit calls back,
from the GLib main context, so on the thread that called `start`. The
store and `done` travel to the callback in one box, given to WebKit as the
callback's data and taken back by the callback, which releases the store
once it has the outcome; nothing else holds the box, so nothing can use it
after it is freed. A compile that reports no error but returns no filter
is a failure too.

```rust
type Done = Box<dyn FnOnce(Result<ContentRules, String>)>;
```

```rust
struct Pending {
    store: *mut webkit2gtk_sys::WebKitUserContentFilterStore,
    done: Done,
}
```

```rust
fn start(store_dir: &Path, identifier: &str, save: Option<&str>, done: Done) -> Result<(), String> {
    std::fs::create_dir_all(store_dir).map_err(|e| e.to_string())?;
    let path = CString::new(store_dir.to_string_lossy().as_bytes()).map_err(|e| e.to_string())?;
    let identifier = CString::new(identifier).map_err(|e| e.to_string())?;
    unsafe {
        let store = webkit2gtk_sys::webkit_user_content_filter_store_new(path.as_ptr());
        let pending = Box::into_raw(Box::new(Pending { store, done })) as *mut c_void;
        match save {
            Some(json) => {
                let bytes = glib::Bytes::from(json.as_bytes());
                webkit2gtk_sys::webkit_user_content_filter_store_save(
                    store,
                    identifier.as_ptr(),
                    ToGlibPtr::<*const glib::ffi::GBytes>::to_glib_none(&bytes).0 as *mut _,
                    ptr::null_mut(),
                    Some(on_saved),
                    pending,
                );
            }
            None => webkit2gtk_sys::webkit_user_content_filter_store_load(
                store,
                identifier.as_ptr(),
                ptr::null_mut(),
                Some(on_loaded),
                pending,
            ),
        }
    }
    Ok(())
}
```

The two callbacks finish their operation and hand the outcome to
`finish`.

```rust
unsafe extern "C" fn on_saved(
    source: *mut gtk::glib::gobject_ffi::GObject,
    result: *mut gio::ffi::GAsyncResult,
    user_data: *mut c_void,
) {
    let mut error: *mut glib::ffi::GError = ptr::null_mut();
    let filter = webkit2gtk_sys::webkit_user_content_filter_store_save_finish(
        source as *mut webkit2gtk_sys::WebKitUserContentFilterStore,
        result,
        &mut error,
    );
    finish(user_data, filter, error);
}
```

```rust
unsafe extern "C" fn on_loaded(
    source: *mut gtk::glib::gobject_ffi::GObject,
    result: *mut gio::ffi::GAsyncResult,
    user_data: *mut c_void,
) {
    let mut error: *mut glib::ffi::GError = ptr::null_mut();
    let filter = webkit2gtk_sys::webkit_user_content_filter_store_load_finish(
        source as *mut webkit2gtk_sys::WebKitUserContentFilterStore,
        result,
        &mut error,
    );
    finish(user_data, filter, error);
}
```

`finish` takes the box back, releases the store, and calls `done` with the
filter or WebKit's error message.

```rust
unsafe fn finish(
    user_data: *mut c_void,
    filter: *mut webkit2gtk_sys::WebKitUserContentFilter,
    error: *mut glib::ffi::GError,
) {
    let pending = Box::from_raw(user_data as *mut Pending);
    glib::gobject_ffi::g_object_unref(pending.store as *mut _);
    let outcome = if !error.is_null() {
        let message = std::ffi::CStr::from_ptr((*error).message).to_string_lossy().into_owned();
        glib::ffi::g_error_free(error);
        Err(message)
    } else if filter.is_null() {
        Err("content rules did not compile".into())
    } else {
        Ok(ContentRules { filter })
    };
    (pending.done)(outcome);
}
```

### Compiling and loading

`compile_content_rules` compiles JSON into the store under an identifier,
and `load_content_rules` loads what was compiled there before. Both are
called where nothing can go on without the answer: the guard's compile
and the kept lists' load at launch, before any content view exists, and
the compile in the helper process, whose only job it is. So both block
until WebKit has answered, through `wait`.

```rust
pub fn compile_content_rules(rules_json: &str, store_dir: &Path, identifier: &str) -> Result<ContentRules, String> {
    wait(|done| start(store_dir, identifier, Some(rules_json), done))
}
```

```rust
pub fn load_content_rules(store_dir: &Path, identifier: &str) -> Result<ContentRules, String> {
    wait(|done| start(store_dir, identifier, None, done))
}
```

The wait is driven by WebKit's answer, not by a clock: each turn it takes
the outcome if the callback has left one, and otherwise runs one blocking
iteration of the GLib main context, which sleeps until some event source
is ready and dispatches it. The callback is delivered by such an iteration,
so the loop ends on the turn after it. There is no time limit: WebKit
always calls back, with the filter or an error, and nothing can go on
before then anyway (D57, D60).

```rust
fn wait(begin: impl FnOnce(Done) -> Result<(), String>) -> Result<ContentRules, String> {
    let state: Rc<Cell<Option<Result<ContentRules, String>>>> = Rc::new(Cell::new(None));
    let answer = state.clone();
    begin(Box::new(move |outcome| answer.set(Some(outcome))))?;
    let context = glib::MainContext::default();
    loop {
        if let Some(outcome) = state.take() {
            return outcome;
        }
        context.iteration(true);
    }
}
```

`load_content_rules_later` loads a rule set the helper compiled while the
browser runs: it returns at once, and `done` is called with the outcome
from the event loop's own GLib main context, when WebKit has it. Waiting
here would run the main context inside the event loop's own handler.

```rust
pub fn load_content_rules_later(
    store_dir: &Path,
    identifier: &str,
    done: impl FnOnce(Result<ContentRules, String>) + 'static,
) -> Result<(), String> {
    start(store_dir, identifier, None, Box::new(done))
}
```

`forget_content_rules` removes a rule set from the store once a newer one
is in force, so the folder holds only the set in use. Nothing waits for
it: its callback only releases what the removal held. A filter already
loaded stays as it is, since WebKit maps the file and the mapping outlives
the file's name.

```rust
pub fn forget_content_rules(store_dir: &Path, identifier: &str) {
    let (Ok(path), Ok(identifier)) = (
        CString::new(store_dir.to_string_lossy().as_bytes()),
        CString::new(identifier),
    ) else {
        return;
    };
    unsafe {
        let store = webkit2gtk_sys::webkit_user_content_filter_store_new(path.as_ptr());
        webkit2gtk_sys::webkit_user_content_filter_store_remove(
            store,
            identifier.as_ptr(),
            ptr::null_mut(),
            Some(on_removed),
            store as *mut c_void,
        );
    }
}
```

```rust
unsafe extern "C" fn on_removed(
    source: *mut gtk::glib::gobject_ffi::GObject,
    result: *mut gio::ffi::GAsyncResult,
    user_data: *mut c_void,
) {
    let mut error: *mut glib::ffi::GError = ptr::null_mut();
    webkit2gtk_sys::webkit_user_content_filter_store_remove_finish(
        source as *mut webkit2gtk_sys::WebKitUserContentFilterStore,
        result,
        &mut error,
    );
    if !error.is_null() {
        glib::ffi::g_error_free(error);
    }
    glib::gobject_ffi::g_object_unref(user_data as *mut _);
}
```

## Hardening a content view

`main.rs` calls this on every content view right after building it, before
it loads anything. It changes one thing wry leaves as it is:
`window.close()` can't destroy the view. WebKit emits the view's `close`
signal when a page asks to close its window and may (the page is
script-closable), and wry answers that signal by destroying the view, out
from under the browser. Here every handler of the view's `close` signal is
disconnected, wry's included. This is done through GLib's
`g_signal_handlers_disconnect_matched`, matching on the signal's id alone.
Only handlers connected before this call are removed: the one the browser
connects, which reports the close so that the page goes as if the user had
closed it (D113, `on_close` below), is connected after.

WebKit's page cache is left on, as WebKit sets it: it was turned off only
so that back and forward couldn't wake a page under another page's rules
(D149). With one trust switch no trust change happens inside a living
view, and a newer set of lists is swapped into every living untrusted
view, whatever page it shows (D154). That this reaches a page woken
from the cache is by reading, not tested.

```rust
pub fn harden_content_view(view: &WebView) {
    let webview = view.webview();
    unsafe {
        let instance: *mut gtk::glib::gobject_ffi::GObject = webview.as_ptr() as *mut _;
        let signal = gtk::glib::gobject_ffi::g_signal_lookup(
            c"close".as_ptr(),
            webkit2gtk_sys::webkit_web_view_get_type(),
        );
        gtk::glib::gobject_ffi::g_signal_handlers_disconnect_matched(
            instance as *mut _,
            gtk::glib::gobject_ffi::G_SIGNAL_MATCH_ID,
            signal,
            0,
            ptr::null_mut(),
            ptr::null_mut(),
            ptr::null_mut(),
        );
    }
}
```

## A page closing its window

A page goes when its window goes, however it closes (D113). WebKit decides
whether a page may close its window (the HTML standard's script-closable
rule), and emits the view's `close` signal when it may; WebKit itself then
does nothing more, leaving the view to its owner. `on_close` reports that
signal, and `main.rs` then closes the page as the user would, which drops
the view. It is connected after `harden_content_view` has taken wry's
handler off. The handler lives as long as the view, so, as with
`UrlWatch`, the `CloseWatch` returned is nothing, `()`, as on macOS, where
the view's own front piece hears the close.

```rust
pub type CloseWatch = ();
```

```rust
pub fn on_close(view: &WebView, on: impl Fn() + 'static) -> CloseWatch {
    view.webview().connect_close(move |_| on());
}
```

## Full screen

A page may go full screen (D20), but only the page that is shown and has
the focus: a page out of sight, or the other page of a pair, can't take the
whole window from the one the user is looking at. WebKit grants a request
made within about a second and a half of a click or key in the page, so
without this a page could ask just after the user moved on.

The refusal is WebKit's `enable-fullscreen` setting, which `main.rs`
turns on only for the view of the page that may go full screen
(`allow_full_screen`). With it off, WebKit refuses the page's request
before anything happens, and the page sees an error (the
`fullscreen-focus` integration scenario checks this, and that nothing of
the browser's changes). The page's `requestFullscreen` stays defined, as
it was when the page loaded, so a page can't tell a refusal from any
other.

```rust
pub fn allow_full_screen(view: &WebView, on: bool) {
    if let Some(settings) = WebViewExt::settings(&view.webview()) {
        settings.set_enable_fullscreen(on);
    }
}
```

What `main.rs` hears of full screen is a `FullScreen` (`wrapper/mod.md`).
The handlers live as long as the view, so, as with `UrlWatch`, the
`FullScreenWatch` returned is nothing, `()`; on macOS it holds an observer.
`FULL_SCREEN_OWN_WINDOW` tells `main.rs` that the page stays in the main
window, which goes full screen with it, so `main.rs` lays the window out
for it (`arrange_full_screen`).

```rust
pub type FullScreenWatch = ();
pub const FULL_SCREEN_OWN_WINDOW: bool = false;
```

WebKit does the rest (D66). When a page goes full screen, WebKit emits the
view's `enter-fullscreen` signal; its own handling, which goes on after the
handler connected here, makes tao's window full screen, and
`leave-fullscreen` undoes it. Leaving is WebKit's too: its key handling
leaves full screen on Esc, `f` and `F`, before the page sees the key
(`webkitWebViewBaseKeyPressEvent` in WebKit's `WebKitWebViewBase.cpp`), and
the page may leave by its own `document.exitFullscreen()`.

The setting reaches the page's process a moment after it is changed, so
the handler here asks `allow` again, which `main.rs` answers from what is
on screen. Returning `true` doesn't refuse the page (WebKit has already let
it in; it only keeps the window as it is), so a request `allow` turns down
here is taken out again at once (`exit_full_screen`, below) and not
reported: nothing of the browser's changes. An allowed one is reported as
`Entered`; leaving is reported as `Left`. Both return `false`, so WebKit's
own handling goes on. `main.rs` then gives the page the whole window and
hides everything of the browser's.

```rust
impl Container {
    pub fn watch_full_screen(
        &self,
        view: &WebView,
        allow: impl Fn() -> bool + 'static,
        on: impl Fn(FullScreen) + 'static,
    ) -> FullScreenWatch {
        let webview = view.webview();
        let on = Rc::new(on);
        let on_enter = on.clone();
        webview.connect_enter_fullscreen(move |webview| {
            if !allow() {
                exit_full_screen(webview);
                return true;
            }
            on_enter(FullScreen::Entered);
            false
        });
        webview.connect_leave_fullscreen(move |_| {
            on(FullScreen::Left);
            false
        });
    }
}
```

A page leaves full screen when its document is asked to, by a script in a
world of the browser's own, `untitled-full-screen`, whose
`document.exitFullscreen` a page's script can't replace. With nothing
full screen, `exitFullscreen()` rejects, which the script's `catch` takes.
It is run with
`evaluate_javascript` (WebKitGTK 2.40), which replaced the deprecated
`run_javascript_in_world`.

```rust
fn exit_full_screen(view: &webkit2gtk::WebView) {
    let exit = "void document.exitFullscreen().catch(() => {})";
    view.evaluate_javascript(exit, Some("untitled-full-screen"), None, None::<&gio::Cancellable>, |_| {});
}
```

## Watching the address, history and loading

The navigation bar shows the focused page's address, whether back and
forward are possible, and whether it is loading, so `main.rs` needs to hear
whenever any of these changes. That includes changes a page makes without
loading (`history.pushState`, a hash change), and history changes that
leave the address as it was (a `pushState` to the same address). Three GTK
signals cover these: the view's `uri` and `is-loading` property
notifications, and the back-forward list's `changed` signal. The
`webkit2gtk` crate doesn't bind `changed`, so it is connected by name.

WebKit changes the address and history before it reports the commit that
goes with them. Reporting at once would let the bar show a page that is
still loading as if it had committed. So each change is reported once GTK
is idle, after that report (wry's page-load handler in `wrapper/mod.md`)
has been handled.

```rust
pub fn install_url_watch(view: &WebView, on_change: impl Fn() + 'static) -> UrlWatch {
    let webview = view.webview();
    let on_change = Rc::new(on_change);
    let later = move || {
        let on_change = on_change.clone();
        glib::idle_add_local_once(move || on_change());
    };
    let (on_uri, on_loading) = (later.clone(), later.clone());
    webview.connect_uri_notify(move |_| on_uri());
    webview.connect_is_loading_notify(move |_| on_loading());
    if let Some(list) = webview.back_forward_list() {
        list.connect_local("changed", false, move |_| {
            later();
            None
        });
    }
}
```

The handlers live as long as the view itself, so there is nothing to keep
or to undo: the watch is `()`. `UrlWatch` exists so that both platforms
return the same type: on macOS the watch is an object that must be kept
alive and dropped with the view.

```rust
pub type UrlWatch = ();
```

`current_url` is the view's address, or empty before it has one. wry's
`url()` gives that on Linux; on macOS it panics instead, so the macOS file
reads WebKit itself.

```rust
pub fn current_url(view: &WebView) -> String {
    view.url().unwrap_or_default()
}
```

`load_url` loads an address the browser was asked for. WebKitGTK loads
local files the way it loads any address, so wry's `load_url` does it all;
macOS needs a call of its own for files (`wrapper/macos.md`).

```rust
pub fn load_url(view: &WebView, url: &str) -> wry::Result<()> {
    view.load_url(url)
}
```

`in_own_full_screen_window` is always no on Linux: WebKitGTK makes the
main window full screen and never moves a view out of it (D66).

```rust
pub fn in_own_full_screen_window(_view: &WebView) -> bool {
    false
}
```

`is_loading` is the engine's own answer to whether a view is loading:
from the start of a load until it has finished or failed. `main.rs` asks
it whenever it shows the page.

```rust
pub fn is_loading(view: &WebView) -> bool {
    view.webview().is_loading()
}
```

## Downloads

A download goes where wry puts it, which is the system's Downloads folder
(D94): wry asks the `dirs` crate, which reads the user's XDG setting
(`user-dirs.dirs`). wry also takes the engine's suggested name for the
file, numbers it if a file of that name is already there ("name (1).txt"),
and hands the path to WebKit, which then writes the file. So wry's
download-started hook (`download_hooks`) accepts the path wry chose
(D94: the engine names the file), with two exceptions, both in
`in_downloads_folder` (`wrapper/mod.md`): when the user's settings name no
Downloads folder, or one that doesn't exist, the file goes to
`~/Downloads` instead of wry's working folder (D112); and a path wry put
outside the folder, from a suggested name that isn't a plain file name,
is put back in it as `download` (D123).

```rust
pub fn download_hooks<'a>(builder: WebViewBuilder<'a>, _downloads: &Downloads) -> WebViewBuilder<'a> {
    builder.with_download_started_handler(|_url, path: &mut PathBuf| super::in_downloads_folder(path))
}
```

wry reports nothing more that the downloads list needs: not how much has
arrived, nor which download ended (its completed hook names only the
address, which two downloads can share), nor whether it ended because it
was cancelled, and it has no way to cancel one. WebKitGTK's own download
object has all of these, so `Downloads` follows each download through it.
It holds:

- `next`, the number the next download gets, unique in the run, since one
  `Downloads` follows every content view's downloads;
- `running`, the engine's object for each download not yet ended, by
  number, so that it can be cancelled;
- `cancelled`, the downloads the user cancelled (`cancel`, below): WebKit
  reports one the same way as one wry cancelled because the browser
  refused it (its hook said no, `in_downloads_folder`), which is failed,
  not cancelled;
- `report`, what to do with each event (`main.rs` sends it to the event
  loop).

```rust
#[derive(Clone)]
pub struct Downloads {
    next: Rc<Cell<u64>>,
    running: Rc<RefCell<HashMap<u64, webkit2gtk::Download>>>,
    cancelled: Rc<RefCell<HashSet<u64>>>,
    report: Rc<dyn Fn(u64, DownloadEvent)>,
}
```

`watch` follows a content view's downloads: each view has a WebKit context
of its own (it is incognito, D46), but a new page, which shares its
opener's ("Building a content view"), and the context announces every
download it starts, from the page or from an address loaded in it.

```rust
impl Downloads {
    pub fn new(report: impl Fn(u64, DownloadEvent) + 'static) -> Downloads {
        let (running, cancelled) = (Rc::default(), Rc::default());
        Downloads { next: Rc::new(Cell::new(1)), running, cancelled, report: Rc::new(report) }
    }

    fn watch(&self, view: &WebView) {
        let Some(context) = view.webview().context() else { return };
        let me = self.clone();
        context.connect_download_started(move |_, download| me.follow(download));
    }
}
```

`follow` gives a download its number, reports it started, and reports
from the download's own signals:

- `created-destination`: the file it is saved to, once WebKit has made it.
  WebKitGTK gives it as a `file:` URI, so it is turned back into a path.
- `received-data`: how much has arrived, and how much the response said
  it would be (`promised`, below).
- `failed`: it ended early: cancelled if the user cancelled it (`cancel`,
  below), and failed otherwise.
- `finished`: it ended, after `failed` if it failed. It is finished only if
  it didn't fail and all the bytes the response promised arrived: WebKitGTK
  reports a download whose connection was cut as finished, and such a
  download is failed instead (D128; Linux can't resume it). It is no longer
  running either way.

What the response promised is its length (`Content-Length`; 0 is WebKit's
"not said"), and only when its encoding is plain (`plain_encoding`,
`wrapper/mod.md`, which says why): the length is then the bytes the file
will have. Otherwise no total is shown, and the download ends as WebKit
says. A known limit: a download with no length, or with an encoding that
isn't plain, whose connection is cut can't be told from a whole
one here, and is shown finished, as WebKit reports it.

The handlers hold no reference to the download, which holds them, so
nothing keeps it alive in a cycle: `running` holds it until it ends.

```rust
impl Downloads {
    fn follow(&self, download: &webkit2gtk::Download) {
        let id = self.next.get();
        self.next.set(id + 1);
        self.running.borrow_mut().insert(id, download.clone());
        (self.report)(id, DownloadEvent::Started);
        let report = self.report.clone();
        download.connect_created_destination(move |_, uri| {
            if let Some(path) = gio::File::for_uri(uri).path() {
                report(id, DownloadEvent::Saving(path));
            }
        });
        let report = self.report.clone();
        download.connect_received_data(move |d, _| {
            report(id, DownloadEvent::Progress { received: d.received_data_length(), total: promised(d) });
        });
        let failed = Rc::new(Cell::new(false));
        let (report, failing, asked) = (self.report.clone(), failed.clone(), self.cancelled.clone());
        download.connect_failed(move |_, _error| {
            failing.set(true);
            let cancelled = asked.borrow_mut().remove(&id);
            report(id, DownloadEvent::State(if cancelled { DownloadState::Cancelled } else { DownloadState::Failed }));
        });
        let (report, running) = (self.report.clone(), self.running.clone());
        download.connect_finished(move |d| {
            running.borrow_mut().remove(&id);
            if !failed.get() {
                let short = promised(d).is_some_and(|n| d.received_data_length() < n);
                report(id, DownloadEvent::State(if short { DownloadState::Failed } else { DownloadState::Finished }));
            }
        });
    }
}
```

`promised` reads it from the response: the length, unless there is none
or the response's encoding isn't plain (`plain_encoding`, `wrapper/mod.md`).

```rust
fn promised(download: &webkit2gtk::Download) -> Option<u64> {
    let response = download.response()?;
    let encoding = response.http_headers().and_then(|h| h.one("Content-Encoding"));
    let plain = super::plain_encoding(encoding.as_deref());
    Some(response.content_length()).filter(|n| *n > 0 && plain)
}
```

`cancel` cancels a running download with the engine's own cancel, which
reports it through `failed` and `finished` as above. A download that has
ended, or a number never given, is ignored. The object is copied out of
`running`, and the borrow ended, before it is cancelled, because
cancelling may report at once, and `finished` then changes `running`
itself. Whether the part already
written stays on disk is WebKit's, kept as it is: WebKitGTK writes to
`<name>.wkdownload` beside an empty `<name>`, and removes both when the
download is cancelled. On Linux a download can be cancelled, as on every
platform, and not paused (D101): `CAN_PAUSE` tells the list not to offer
pausing, so `pause` and `resume`, which both platforms have, do nothing
here.

```rust
impl Downloads {
    pub fn cancel(&self, id: u64) {
        let download = self.running.borrow().get(&id).cloned();
        if let Some(d) = download {
            self.cancelled.borrow_mut().insert(id);
            d.cancel();
        }
    }

    pub fn pause(&self, _id: u64) {}

    pub fn resume(&self, _id: u64) {}
}

pub const CAN_PAUSE: bool = false;
```

## Dialogs

WebKitGTK draws a page's alert, confirm and prompt and the HTTP sign-in
box itself, inside the page's own view, and gives them the keyboard
(D114), so there is nothing to do here. `focus`, which gives a view the
keyboard, so gives it to the view: a dialog WebKitGTK shows in it takes
the keyboard there itself. (macOS draws its dialogs itself, D152, and its
`focus` gives a dialog showing over the page the keyboard instead.) wry's
`focus` returns a result but never an error (wry 0.57.1), so it is
dropped.

```rust
pub fn focus(view: &WebView) {
    let _ = view.focus();
}
```

## Downloading

`fetch` downloads one file with the system's networking: libsoup, with
GLib's TLS and the system's certificates, as a session of its own that
shares nothing with the web views (no cookies, no cache, and no
User-Agent of WebKit's). It sends back the list's validators
(`Validators`, `wrapper/mod.md`), as the headers of a conditional request.
It returns at once; `done` is called with what the server gave, or what
went wrong, from the GLib main context.

A 304 Not Modified is the list as it was (`Fetched::Unchanged`): its body,
if any, isn't read. A 200 is a changed list, its body read whole, with the
`ETag` and `Last-Modified` the server gave with it. The session has no
cache, so a 304 is the server's own answer, never one libsoup made up.

Three things make a download fail:

- **A response other than 200 or 304.**
- **A redirect away from HTTPS.** libsoup follows redirects itself, and
  emits `restarted` on the message before it sends the redirected request;
  if that request's address isn't HTTPS, the download is cancelled there,
  so nothing is asked for in the clear, and fails.
- **A body over `MAX_LIST_BYTES`** (`wrapper/mod.md`). The body is read in
  pieces as it arrives (`read_body`), and the download fails as soon as it
  passes the cap, so a server can't make the browser hold more than that.

```rust
pub fn fetch(
    url: &str,
    validators: &super::Validators,
    done: impl FnOnce(Result<super::Fetched, String>) + Send + 'static,
) {
    use soup::prelude::*;
    let message = match soup::Message::new("GET", url) {
        Ok(m) => m,
        Err(e) => return done(Err(e.to_string())),
    };
    if let Some(headers) = message.request_headers() {
        if let Some(etag) = &validators.etag {
            headers.append("If-None-Match", etag);
        }
        if let Some(modified) = &validators.last_modified {
            headers.append("If-Modified-Since", modified);
        }
    }
    let cancel = gio::Cancellable::new();
    let insecure = Rc::new(Cell::new(false));
    let (on_restart, flag) = (cancel.clone(), insecure.clone());
    message.connect_restarted(move |m| {
        if m.uri().is_none_or(|u| u.scheme() != "https") {
            flag.set(true);
            on_restart.cancel();
        }
    });
    let session = soup::Session::new();
    let (kept, asked, reading) = (session.clone(), message.clone(), cancel.clone());
    session.send_async(&message, glib::Priority::DEFAULT, Some(&cancel), move |result| {
        let _session = kept;
        match result {
            _ if insecure.get() => done(Err("a redirect away from HTTPS".into())),
            Err(e) => done(Err(e.to_string())),
            Ok(_) if asked.status() == soup::Status::NotModified => done(Ok(super::Fetched::Unchanged)),
            Ok(_) if asked.status() != soup::Status::Ok => {
                done(Err(format!("the server answered {:?}", asked.status())))
            }
            Ok(stream) => {
                let headers = asked.response_headers();
                let header = |name: &str| headers.as_ref().and_then(|h| h.one(name)).map(|v| v.to_string());
                let validators = super::Validators { etag: header("ETag"), last_modified: header("Last-Modified") };
                let done = move |body: Result<Vec<u8>, String>| {
                    done(body.map(|body| super::Fetched::Changed { body, validators }))
                };
                read_body(stream, reading, Vec::new(), Box::new(done))
            }
        }
    });
}
```

`read_body` reads the next piece of the body, up to 64 KiB, and calls
itself from the piece's callback until the body ends (an empty piece) or
passes the cap. Each call is made from a callback, once GLib has the next
piece: it never waits and never nests.

```rust
fn read_body(
    stream: gio::InputStream,
    cancel: gio::Cancellable,
    mut body: Vec<u8>,
    done: Box<dyn FnOnce(Result<Vec<u8>, String>)>,
) {
    let next = stream.clone();
    stream.read_bytes_async(64 * 1024, glib::Priority::DEFAULT, Some(&cancel.clone()), move |piece| match piece {
        Err(e) => done(Err(e.to_string())),
        Ok(piece) if piece.is_empty() => done(Ok(body)),
        Ok(piece) => {
            body.extend_from_slice(&piece);
            if body.len() > super::MAX_LIST_BYTES {
                cancel.cancel();
                return done(Err(format!("the list is over {} bytes", super::MAX_LIST_BYTES)));
            }
            read_body(next, cancel, body, done)
        }
    });
}
```

## Stopping a load

The bar's stop button ends the focused page's load.

```rust
pub fn stop(view: &WebView) {
    view.webview().stop_loading();
}
```

## Waking the event loop

The event loop sleeps until something happens. Only the test hooks work on
a clock (the script's steps and the timed exit, in a build with the
`test-hooks` feature), and for them `main.rs` asks tao to wake at a deadline
with `ControlFlow::WaitUntil`. tao's GTK loop doesn't honour
that deadline: it blocks in GTK until the next GTK event, which on an idle
window can be seconds away. So `main.rs` also calls `wake_at`, which makes
that event: a one-shot GLib timeout at the deadline.

`main.rs` calls this on every pass of the loop that has a deadline, usually
with the same deadline as last time, so `ARMED` remembers the deadline whose timeout is
armed and hasn't yet fired, and a call for that same deadline adds nothing.

GLib counts timeouts in whole milliseconds, so a timeout can fire just
before the deadline. tao then doesn't call the browser's event handler at
all (the deadline hasn't passed, so it blocks again), and the work would
wait for some later event. Rounding the wait up by one millisecond usually
avoids this, and an early timeout is handled anyway: it arms another for
whatever time remains. When a new deadline replaces the armed one, the old
timeout still fires, sees that `ARMED` holds another deadline, and does
nothing; the replacement has its own timeout.

`wake_at` exists only in a `test-hooks` build: the browser itself has
nothing to wake for.

```rust
#[cfg(feature = "test-hooks")]
pub fn wake_at(deadline: std::time::Instant) {
    use std::time::{Duration, Instant};
    thread_local! {
        static ARMED: Cell<Option<Instant>> = const { Cell::new(None) };
    }
    fn arm(deadline: Instant) {
        let wait = deadline.saturating_duration_since(Instant::now()) + Duration::from_millis(1);
        glib::timeout_add_local_once(wait, move || {
            if ARMED.with(Cell::get) != Some(deadline) {
                return;
            }
            if Instant::now() < deadline {
                arm(deadline);
            } else {
                ARMED.with(|armed| armed.set(None));
            }
        });
    }
    if ARMED.with(|armed| armed.replace(Some(deadline))) == Some(deadline) {
        return;
    }
    arm(deadline);
}
```

## Fake capture devices

In a test-hooks build, `mock_capture` turns on WebKitGTK's
`enable-mock-capture-devices` for a content view, which gives its pages a
fake camera and microphone. The setting is stable (`WEBKIT_API`, not
deprecated, in the 2.52 headers).

```rust
#[cfg(feature = "test-hooks")]
pub fn mock_capture(view: &WebView) {
    if let Some(settings) = WebViewExt::settings(&view.webview()) {
        settings.set_enable_mock_capture_devices(true);
    }
}
```

## Termination signals

When the operating system asks the browser to end, with SIGTERM, SIGINT or
SIGHUP, the browser saves the navigator and exits cleanly, as when its
window is closed. That must hold from the very start, before the event loop
exists or while the content rules compile, so it is set up in two steps:

- `catch_termination` is the first thing `main.rs` does. It installs the
  handlers, so from then on these signals no longer end the process
  outright.
- `Termination::on` is called as soon as there is something to tell:
  `main.rs` passes a function that sends the event loop a quit event, once
  the loop and its proxy exist. If a signal's source ran before then (the
  main context was iterated), the request is remembered, and `on` calls the
  function at once for it; otherwise the source waits, and runs once the
  main context is next iterated.

`Termination` holds what the two steps share: whether a signal has come
with no function to call yet, and the function once there is one.

```rust
#[derive(Default)]
struct TerminationState {
    requested: bool,
    quit: Option<Box<dyn Fn()>>,
}
```

```rust
pub struct Termination {
    state: Rc<std::cell::RefCell<TerminationState>>,
}
```

GLib does the signal handling: `unix_signal_add_local` installs a handler
for the signal that does almost nothing; GLib's own worker thread then marks
the source ready and wakes the main context, and the source's function runs
on the main thread the next time the main context is iterated. Nothing polls
or waits on a clock. What is known to iterate the default main context is
the blocking wait for the content rules (above) and tao's event loop. So a
signal that comes while the rules compile is handled in that wait: the quit
event is queued, and the event loop handles it as soon as it runs. A signal
whose source is still pending when the event loop starts is dispatched by
the loop's first iteration.

Each source is kept (`Continue`), so a second signal calls the function
again, which is harmless.

```rust
pub fn catch_termination() -> Termination {
    let state: Rc<std::cell::RefCell<TerminationState>> = Rc::default();
    for signal in [libc::SIGTERM, libc::SIGINT, libc::SIGHUP] {
        let state = state.clone();
        glib::source::unix_signal_add_local(signal, move || {
            let mut st = state.borrow_mut();
            match &st.quit {
                Some(quit) => quit(),
                None => st.requested = true,
            }
            glib::ControlFlow::Continue
        });
    }
    Termination { state }
}
```

The function is `Send` because the macOS version calls it from another
thread; here it is called on the main thread.

```rust
impl Termination {
    pub fn on(self, quit: impl Fn() + Send + 'static) {
        let mut st = self.state.borrow_mut();
        if st.requested {
            quit();
        }
        st.quit = Some(Box::new(quit));
    }
}
```

## Waking from sleep

On Linux the system's word that it has woken comes from logind: before
the machine sleeps, and again once it has woken, logind sends the signal
`PrepareForSleep` on the system bus, with `true` before sleeping and `false`
on waking. `watch_wake` listens for it through `gio`, which gtk already
brings in, and calls `woke` for each `PrepareForSleep(false)`; going to
sleep calls nothing.

Only logind is listened to. The subscription names logind's bus name,
`org.freedesktop.login1`, as the sender, along with its object path and
interface, so the bus delivers the signal only from the connection that
owns that name, and GDBus checks the sender against the name's current
owner as well (since GLib 2.80.1, or a distribution's build carrying that
fix, for CVE-2024-34397). A program that sends the same signal without
owning the name is ignored.

The bus is reached asynchronously (`gio::bus_get`), so the launch doesn't
wait on it: the connection and then the subscription are made when the
main context is next iterated, by the event loop. The bus is the one GIO
uses: `DBUS_SYSTEM_BUS_ADDRESS` if set, otherwise
`/run/dbus/system_bus_socket`. Without a system bus nothing is subscribed
and `woke` is never called: the browser runs on with wake checks off, and
says why on standard error.

Once subscribed, `listening` is told the source, `logind`, and whether
logind's name has an owner at that moment. GDBus sends the bus the
subscription's match rule without waiting for a reply, so `listening` waits
for the reply to a call made after it, the bus's `NameHasOwner` for
logind's name, which is also how it learns whether there is an owner: the
bus handles a connection's messages in order, so by then the rule is in
place, and a signal sent from then on reaches the browser. With no owner
nothing sends the signal yet; the subscription still follows whoever owns
the name later. The call has no time limit (`i32::MAX`, GDBus's "no
timeout"; D57): the bus always answers, or the connection closes and the
reply is an error, and then `listening` is not told.

The subscription lasts as long as the connection, and GIO holds the
system bus's connection only for as long as someone else does: once the
last reference is dropped, the connection closes, and the subscription with
it. So the browser keeps the connection for the life of the process, and
deliberately never releases it (`forget`).

GIO's shared bus connections also end the process when the bus goes away
(`exit-on-close`, on by default for them: GDBus raises SIGTERM, which
`catch_termination` would turn into a quit). Losing the system bus must not
end the browser, only its wake checks, so that is turned off before the
connection is used. The bus's loss is then only a closed connection: no
wake comes from it again, and the browser runs on.

```rust
pub fn watch_wake(woke: impl Fn() + Send + 'static, listening: impl FnOnce(&'static str, bool) + 'static) {
    gio::bus_get(gio::BusType::System, gio::Cancellable::NONE, move |bus| {
        let bus = match bus {
            Ok(bus) => bus,
            Err(e) => {
                eprintln!("no system bus, so the system waking isn't noticed: {e}");
                return;
            }
        };
        bus.set_exit_on_close(false);
        bus.signal_subscribe(
            Some("org.freedesktop.login1"),
            Some("org.freedesktop.login1.Manager"),
            Some("PrepareForSleep"),
            Some("/org/freedesktop/login1"),
            None,
            gio::DBusSignalFlags::NONE,
            move |_, _, _, _, _, parameters| {
                if parameters.get::<(bool,)>() == Some((false,)) {
                    woke();
                }
            },
        );
        bus.call(
            Some("org.freedesktop.DBus"),
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus",
            "NameHasOwner",
            Some(&("org.freedesktop.login1",).to_variant()),
            Some(glib::VariantTy::new("(b)").unwrap()),
            gio::DBusCallFlags::NONE,
            i32::MAX,
            gio::Cancellable::NONE,
            move |reply| {
                if let Some((owner,)) = reply.ok().and_then(|r| r.get::<(bool,)>()) {
                    listening("logind", owner);
                }
            },
        );
        std::mem::forget(bus);
    });
}
```
