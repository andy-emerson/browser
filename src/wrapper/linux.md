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
opened, and `on_failed`, what to do when the main frame's load fails.
The view is built, then its downloads followed (`Downloads::watch`, under
"Downloads"; a new page's are its opener's, below) and given the failure
hook, before it loads anything,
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
new page's manager with its opener's: not the same. So each page has its
own rules (D151), with nothing added here.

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
list, so it runs in every page the view shows. No script message
handler is registered, in that world or any other. A view whose user
content manager can't be had is not used (wry's `InitScriptError`).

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

A view given `takes` (the launcher, D118, D143) takes a drop from outside
itself, here, natively, and still never shows it to its page: a drag
offering addresses (`text/uri-list`: files, folders and links) or text is
told it may copy, and its drop asks the source for its data here, as
addresses if it offers them and otherwise as text. GTK delivers the data
in `drag-data-received`, which this handler takes only for the drop it
asked for and then ends, so WebKit's own handler, which would pass the
data to the page, never runs; nothing else of WebKit's asks for data from
outside, since its motion handler never runs. The source is told the drop
succeeded if it carried anything, and `takes` is given the addresses, in
the source's order, or the text as one item, and whether the drag started
in one of the browser's own views (GTK names its source widget only then;
D147). Checking them is main's. A drag offering neither is refused as on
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
        let items = if uris.is_empty() { data.text().map(|t| vec![t.to_string()]).unwrap_or_default() } else { uris };
        ctx.drag_finish(!items.is_empty(), false, time);
        if !items.is_empty() {
            takes(items, from_view.get());
        }
    });
}
```

## Watching drops on a page

A drop on a web page works only on an element that takes it (D97, D144);
a navigation of the content view to exactly the address dropped is
refused, once (`wrapper/mod.md`). `watch_drops` marks that address in the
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
pub fn watch_drops(view: &WebView, nav: Rc<RefCell<untitled::ui::ViewNavigator>>) {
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

`take_drops` is how a view given `takes` is built: on Linux with no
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
(wry builds one per view), so each view carries the lists' filter or not,
by the trust of the page it is loading (`watch_blocking`, D107), alongside
the guard's, which every content view always has. WebKit applies each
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

`add_to` and `remove_from` add the filter to a user content manager and
take it off again; WebKit keeps its own reference while it is added.
`apply` adds it to a view's: `main.rs` calls it with the guard's rules on
every content view before the view loads anything, so no request of the
page escapes them, and gives the page no view if it fails.

```rust
impl ContentRules {
    pub fn apply(&self, view: &WebView) -> Result<(), String> {
        let manager = view.webview().user_content_manager().ok_or("no user content manager")?;
        self.add_to(&manager);
        Ok(())
    }

    fn add_to(&self, manager: &webkit2gtk::UserContentManager) {
        unsafe {
            webkit2gtk_sys::webkit_user_content_manager_add_filter(manager_ptr(manager), self.filter);
        }
    }

    fn remove_from(&self, manager: &webkit2gtk::UserContentManager) {
        unsafe {
            webkit2gtk_sys::webkit_user_content_manager_remove_filter(manager_ptr(manager), self.filter);
        }
    }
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

### The lists' rules, by the page's trust

`watch_blocking` keeps a content view's lists filter in step with its
page and with the pages tied to it. `decide` answers, for an address,
which lists' rules a page there gets: `main.rs` gives none for a trusted
origin (level 2, D107) or before any lists are ready, and the rules in
force otherwise.

Pages tied by an opener share one blocking setting (D151): a page opened
from another page shares its opener's web process, and WebKitGTK applies
the opener's user content manager's rules to it, whatever manager wry
gives its own view (the `blocklists-popups` scenario at the M4 merge,
9417d2b). So `main.rs` puts a page and every page opened from it in one
`BlockGroup`, and the group, not the view, holds the setting: blocking is
on unless every page in the group is trusted, and it is decided again
whenever one of them changes page, opens (`watch_blocking`) or closes
(the watch dropped). Every view's manager in the group gets the same
rules, and a closed page's manager is kept and set with the rest: WebKit
goes on applying an opener's manager to the pages it opened after the
opener's view is gone (the same scenario at a301a19: a pop-up whose
opener had closed followed the closed opener's last rules).

Each page counts in its group by the address it is judged by: before it
has shown anything, its view's address, except that a page opened from
another page (one that joins a group that already has a page) counts as
untrusted until its first commit, whatever it is loading (D151); then as
below. A
view's rules can't serve two pages of different trust at once: while a
load is under way the page still showing goes on running, and asking for
things, until the new one commits, and WebKit applies the view's rules to
both. So a page change that changes the group's setting never unblocks an
untrusted page (D149, A narrowed), and never asks for a page twice:

- **An address `main.rs` loads** (one typed, or a saved row selected) is
  known before anything is asked for. `prepare` is called first: whatever
  the view shows and whatever the trust of either page, the old page is
  ended by loading a blank page, the address counts for the page once the
  blank page has finished (and the group's setting is applied), and only
  then is the address loaded, once, by the watch itself (`prepare` returns
  false, so `main.rs` doesn't load it too; D151: no conditions). So the
  old page is gone before the view counts as the new address. If the
  blank page doesn't arrive, the typed address is dropped. A second address asked
  for while the blank page loads takes the first one's place: the blank
  page already loading serves for it, and it is the address loaded once
  the blank page has finished. The new page has the group's rules from its
  first request. Each blank page is logged (`blank-page`, with the address
  it is for), for the tests.
- **Every other page change** (a link, a page's script, back and forward,
  a redirect, a form's POST) is only known to be the main frame's once
  WebKitGTK reports it: WebKitGTK doesn't tell a page's navigation from a
  frame's when it starts. So the page counts by its new address only when
  the new page commits (`load-changed`, `Committed`), and rules are lifted
  no earlier: a trusted page reached this way may lose its first requests
  to the rules still in place, which D149 accepts (the user can reload;
  there is no automatic retry). Rules are added as early as WebKitGTK says
  what is coming: at the main frame's response (`decide-policy`, a
  response decision for the main frame's main resource, with the address
  it finally came from), a page of an untrusted origin counts at once,
  whatever the group's setting then, which only holds back the trusted
  pages still showing, so an untrusted page is blocked from its first
  request, even if the page that kept blocking on goes before it commits.
- **A load that ends without a new page** (a download, a 204, a failure)
  leaves the page showing; once the view stops loading, the page counts by
  the page it shows again (not while the blank page is under way).
- **Back and forward** load the page again: the page cache is off
  (`harden_content_view`), so no page is woken before its rules are set.

Ending the old page means loading a blank page in its place, after
stopping any load (D151): the blank page's commit ends the old document,
as any page change does, and nothing of the old page runs once it has.
No web process is ended: a page opened from another page shares its
opener's process (D126, "Building a content view"), and ending it would
end the other page of the pair too. The blank page is the browser's own
step, not a page change of the user's or the page's, so wry's load
handlers don't hear of it: while it loads, every other handler of the
view's `load-changed` and `load-failed` signals (wry's page-load report
to `main.rs` and its pending-script runner, and `build_content`'s failure
report) is blocked (`g_signal_handlers_block_matched`, by the signal's
id), and this watch's own handlers are left unblocked; they are unblocked
again once it has finished, or once the typed address is dropped. So `main.rs` never sees the
blank page commit: its address and the user's mark stay with the
navigation the user asked for. The bar goes on showing the old page's
address until the new page commits (`ui::ViewNavigator::shown`, which
never shows `about:blank`). It leaves no entry in the view's history
(the `blocklists-back-list` scenario).

A frame's navigation never changes the rules: a frame is judged by its top
page, as the guard judges it. wry's own `decide-policy` handler answers
navigation decisions and leaves response decisions to the next handler,
this one, which only reads them.

`refresh` judges the page the view shows again (the one that last
committed, `for_page`): `main.rs` calls it on
every page's view when new lists are in force (the same trust level, newer
rules) and when the user changes a site's trust, which then holds for the
page and its next load. The handlers get the view from GTK, and the watch
keeps only a weak reference to it, so neither keeps the view alive.

```rust
pub type Decide = Rc<dyn Fn(&str) -> Option<Rc<ContentRules>>>;
```

A group holds `decide`, each page's address it is judged by (by a number
the group gives it), the managers of every view that has been in it, with
the rules attached to each, and the rules it last applied.

```rust
pub struct BlockGroup {
    decide: Decide,
    next: Cell<u64>,
    pages: RefCell<Vec<(u64, String)>>,
    managers: RefCell<Vec<(webkit2gtk::UserContentManager, Option<Rc<ContentRules>>)>>,
    applied: RefCell<Option<Rc<ContentRules>>>,
}
```

`join` adds a page, judged by `address`, and its view's manager, and
applies the group's setting; it says whether the page is tied to others
(the group had a page already). `leave` takes the page out and applies
the setting again; its manager stays while the group has a live page, and
once the last page has left the managers are let go. `answer` is the setting: the first page's
answer that is rules (the lists' rules in force, the same for every
untrusted page), and none only if every page is trusted. With `instead`,
one page is judged by another address, for the setting it would make.

```rust
impl BlockGroup {
    pub fn new(decide: Decide) -> Rc<BlockGroup> {
        Rc::new(BlockGroup {
            decide,
            next: Cell::new(1),
            pages: RefCell::default(),
            managers: RefCell::default(),
            applied: RefCell::default(),
        })
    }

    fn join(&self, address: String, manager: webkit2gtk::UserContentManager) -> (u64, bool) {
        let id = self.next.get();
        self.next.set(id + 1);
        let tied = !self.pages.borrow().is_empty();
        self.pages.borrow_mut().push((id, if tied { String::new() } else { address }));
        let mut managers = self.managers.borrow_mut();
        if !managers.iter().any(|(m, _)| *m == manager) {
            managers.push((manager, None));
        }
        drop(managers);
        self.apply();
        (id, tied)
    }

    fn leave(&self, id: u64) {
        self.pages.borrow_mut().retain(|(p, _)| *p != id);
        if self.pages.borrow().is_empty() {
            self.managers.borrow_mut().clear();
            *self.applied.borrow_mut() = None;
            return;
        }
        self.apply();
    }

    fn answer(&self, instead: Option<(u64, &str)>) -> Option<Rc<ContentRules>> {
        let pages = self.pages.borrow();
        pages.iter().find_map(|(p, address)| match instead {
            Some((id, url)) if id == *p => (self.decide)(url),
            _ => (self.decide)(address),
        })
    }
}
```

`judge` has a page counted by a new address and applies the setting.
`apply` attaches the setting to every manager in the group, taking off
what was attached, and never touches the guard's filter.

```rust
impl BlockGroup {
    fn judge(&self, id: u64, address: &str) {
        if let Some(page) = self.pages.borrow_mut().iter_mut().find(|(p, _)| *p == id) {
            page.1 = address.to_string();
        }
        self.apply();
    }

    fn apply(&self) {
        let want = self.answer(None);
        for (manager, attached) in self.managers.borrow_mut().iter_mut() {
            let same = match (&*attached, &want) {
                (Some(a), Some(b)) => Rc::ptr_eq(a, b),
                (None, None) => true,
                _ => false,
            };
            if same {
                continue;
            }
            if let Some(old) = attached.take() {
                old.remove_from(manager);
            }
            if let Some(new) = &want {
                new.add_to(manager);
            }
            *attached = want.clone();
        }
        *self.applied.borrow_mut() = want;
    }
}
```

The watch: the view, weakly, and its state. Dropping it (the page closed,
or its view dropped) takes the page out of its group.

```rust
pub struct BlockWatch {
    view: glib::WeakRef<webkit2gtk::WebView>,
    state: Rc<Blocking>,
}
```

```rust
impl Drop for BlockWatch {
    fn drop(&mut self) {
        self.state.group.leave(self.state.id);
    }
}
```

The state: the group, the page's number in it and whether it is tied to
others, the address of the page that last committed, an untrusted page
counted at its response and not yet committed or failed (`answered`), the
address waiting for the blank page to finish (`pending`), whether the
blank page itself has committed (`blank_committed`), and the watch's own
`load-changed` and `load-failed` handlers, which stay unblocked while the
blank page loads.

```rust
struct Blocking {
    group: Rc<BlockGroup>,
    id: u64,
    tied: bool,
    committed: RefCell<Option<String>>,
    answered: RefCell<Option<String>>,
    pending: RefCell<Option<String>>,
    blank_committed: Cell<bool>,
    dropping: Cell<bool>,
    own: RefCell<Vec<(&'static std::ffi::CStr, glib::SignalHandlerId)>>,
}
```

While the blank page is pending, the view's loads are told apart by whose
they are: the load `prepare` stopped may still report its end (WebKitGTK
reports a stopped load's `Finished`, or its failure, after the stop, and
may report the failure inside `stop_loading` itself), and that is not the
blank page's. So the blank page is known by its own load: its start and
commit, of `about:blank` (`blank_committed`), and then its `Finished`,
which alone leads to loading the typed address (`blank_finished`), the
same step macOS takes at the same point. If the blank page doesn't arrive,
however its load ends, the typed address is dropped (`drop_address`): a
failure of `about:blank` (the user's Stop, Back, a script or meta redirect
of the old page, a page tied to it setting `opener.location`: each cancels
it), a load of anything else starting or committing in its place, or the
web process ending (`web-process-terminated`). Every other load event
while pending is the stopped load's, and is ignored here and hidden from
the other handlers: wry's, and the `load-failed` handler `build_content`
connects, so the stopped load's failure doesn't end the mark of the
navigation the user asked for (`ui.md`). The handlers are hidden before
the load is stopped, so a failure reported inside `stop_loading` is
hidden too.

```rust
pub fn watch_blocking(view: &WebView, group: &Rc<BlockGroup>) -> BlockWatch {
    let webview = view.webview();
    let manager = webview.user_content_manager().expect("a content view has a user content manager");
    let (id, tied) = group.join(webview.uri().map(|u| u.to_string()).unwrap_or_default(), manager);
    let state = Rc::new(Blocking {
        group: group.clone(),
        id,
        tied,
        committed: RefCell::new(None),
        answered: RefCell::new(None),
        pending: RefCell::new(None),
        blank_committed: Cell::new(false),
        dropping: Cell::new(false),
        own: RefCell::new(Vec::new()),
    });
    let (on_response, on_load, on_loading, on_failed) = (state.clone(), state.clone(), state.clone(), state.clone());
    webview.connect_decide_policy(move |webview, decision, kind| {
        if kind == webkit2gtk::PolicyDecisionType::Response {
            on_response.response(webview, decision);
        }
        false
    });
    let changed = webview.connect_load_changed(move |webview, event| {
        if on_load.dropping.get() {
            if event == webkit2gtk::LoadEvent::Finished {
                on_load.dropping.set(false);
                on_load.hide_loads(webview, false);
            }
            return;
        }
        if on_load.pending.borrow().is_some() {
            use webkit2gtk::LoadEvent::{Committed, Finished, Started};
            let blank = webview.uri().as_deref() == Some("about:blank");
            match event {
                Started if blank => return,
                Committed if blank && !on_load.blank_committed.get() => {
                    on_load.blank_committed.set(true);
                    *on_load.committed.borrow_mut() = Some("about:blank".into());
                    return;
                }
                Finished if on_load.blank_committed.get() => return on_load.blank_finished(webview),
                Started | Committed => on_load.drop_address(webview, false),
                _ => return,
            }
        }
        if event == webkit2gtk::LoadEvent::Committed {
            *on_load.answered.borrow_mut() = None;
            *on_load.committed.borrow_mut() = webview.uri().map(|u| u.to_string());
            on_load.judge_page(webview);
        }
    });
    let failed = webview.connect_load_failed(move |webview, _event, uri, _error| {
        if on_failed.pending.borrow().is_some() {
            if uri == "about:blank" {
                on_failed.drop_address(webview, true);
            }
            return false;
        }
        *on_failed.answered.borrow_mut() = None;
        false
    });
    *state.own.borrow_mut() = vec![(c"load-changed", changed), (c"load-failed", failed)];
    let on_ended = state.clone();
    webview.connect_web_process_terminated(move |webview, _reason| {
        if on_ended.pending.borrow().is_some() {
            on_ended.drop_address(webview, false);
        } else if on_ended.dropping.replace(false) {
            on_ended.hide_loads(webview, false);
        }
    });
    webview.connect_is_loading_notify(move |webview| {
        if !webview.is_loading() && on_loading.pending.borrow().is_none() {
            *on_loading.answered.borrow_mut() = None;
            on_loading.judge_page(webview);
        }
    });
    BlockWatch { view: webview.downgrade(), state }
}
```

```rust
impl BlockWatch {
    pub fn prepare(&self, url: &str) -> bool {
        let Some(webview) = self.view.upgrade() else { return true };
        if let Some(waiting) = self.state.pending.borrow_mut().as_mut() {
            *waiting = url.to_string();
            return false;
        }
        *self.state.pending.borrow_mut() = Some(url.to_string());
        self.state.blank_committed.set(false);
        crate::testlog::event!("blank-page", { "url": url });
        self.state.hide_loads(&webview, true);
        webview.stop_loading();
        webview.load_html("", None);
        false
    }

    pub fn refresh(&self) {
        if let Some(webview) = self.view.upgrade() {
            self.state.judge_page(&webview);
        }
    }
}
```

`response` reads a response decision: the main frame's own page is kept
as answered (`answered`) until it commits or its load ends without a
commit. While it is, an answered page that is untrusted counts in its
view's place, whatever the group's setting and whatever asks for the page
to be judged meanwhile (`refresh`, a trust change): an untrusted page
counts from its response, and a page whose trust is taken away between
its response and its commit counts as untrusted from then on. A trusted
answered page doesn't count before its commit (D149's links lift only at
commit). It never answers the decision, and never lifts rules. While the blank page loads it does
nothing: the page counts once it has finished.

```rust
impl Blocking {
    fn response(&self, webview: &webkit2gtk::WebView, decision: &webkit2gtk::PolicyDecision) {
        use webkit2gtk::{ResponsePolicyDecisionExt, URIResponseExt};
        let Some(decision) = decision.downcast_ref::<webkit2gtk::ResponsePolicyDecision>() else { return };
        if !decision.is_main_frame_main_resource() || self.pending.borrow().is_some() {
            return;
        }
        let Some(url) = decision.response().and_then(|r| r.uri()) else { return };
        *self.answered.borrow_mut() = Some(url.to_string());
        self.judge_page(webview);
    }
}
```

`judge_page` has the page counted by the page the view shows: the one that
last committed, not the view's address, which during a load may already
be the address being loaded. A page ended by `prepare` counts as replaced
by the address it was ended for, which is the only page that can come.
Before anything has committed, it is the view's address, except for a page
tied to others, which counts as untrusted (no address) until then. An
answered page not yet committed counts in its place if it is untrusted.

```rust
impl Blocking {
    fn judge_page(&self, webview: &webkit2gtk::WebView) {
        let before = || if self.tied { None } else { webview.uri().map(|u| u.to_string()) };
        let answered = self.answered.borrow().clone().filter(|a| (self.group.decide)(a).is_some());
        let page = answered.or_else(|| self.committed.borrow().clone()).or_else(before);
        self.group.judge(self.id, &page.unwrap_or_default());
    }
}
```

`blank_finished` is the end of the blank page that ended the old one: the
other handlers hear the view's loads again, the address it was loaded for
counts as the page showing (the only page that can come), the group's
setting is applied, and the address is loaded. What the stopped load was
answered with is forgotten: that load is over.

`drop_address` is every other end of the blank page: it failed (the user's
Stop, Back, a page's script or a page tied to it navigating the view, all
of which cancel it), another navigation started or committed in its
place, or the web process ended. The typed address is dropped and the
page counts by the page the view shows. The other handlers hear the
view's loads again at once, except after the blank page's failure:
WebKitGTK follows a failure with the load's `Finished`, which is the
blank page's too, so they hear them again only after it (`dropping`).

```rust
impl Blocking {
    fn drop_address(&self, webview: &webkit2gtk::WebView, failed: bool) {
        if self.pending.borrow_mut().take().is_none() {
            return;
        }
        self.blank_committed.set(false);
        if failed {
            self.dropping.set(true);
        } else {
            self.hide_loads(webview, false);
        }
        self.judge_page(webview);
    }
}
```

```rust
impl Blocking {
    fn blank_finished(&self, webview: &webkit2gtk::WebView) {
        let Some(url) = self.pending.borrow_mut().take() else { return };
        self.blank_committed.set(false);
        self.hide_loads(webview, false);
        *self.answered.borrow_mut() = None;
        *self.committed.borrow_mut() = Some(url.clone());
        self.group.judge(self.id, &url);
        webview.load_uri(&url);
    }
}
```

`hide_loads` blocks, or unblocks, every handler of the view's
`load-changed` and `load-failed` signals but the watch's own. GLib blocks
by count, so the watch's own handler is blocked along with the rest and
then unblocked by itself when hiding, and blocked by itself again before
the rest are unblocked, leaving every count as it was.

```rust
impl Blocking {
    fn hide_loads(&self, webview: &webkit2gtk::WebView, hide: bool) {
        for (name, own) in self.own.borrow().iter() {
            hide_signal(webview, name, own, hide);
        }
    }
}
```

`hide_signal` does it for one signal, by its id
(`g_signal_handlers_block_matched` and its unblocking twin).

```rust
fn hide_signal(webview: &webkit2gtk::WebView, name: &std::ffi::CStr, own: &glib::SignalHandlerId, hide: bool) {
    let instance = webview.as_ptr() as *mut gtk::glib::gobject_ffi::GObject;
    let matching = |block: bool| unsafe {
        let signal = gtk::glib::gobject_ffi::g_signal_lookup(name.as_ptr(), webkit2gtk_sys::webkit_web_view_get_type());
        let all = if block {
            gtk::glib::gobject_ffi::g_signal_handlers_block_matched
        } else {
            gtk::glib::gobject_ffi::g_signal_handlers_unblock_matched
        };
        all(
            instance as *mut _,
            gtk::glib::gobject_ffi::G_SIGNAL_MATCH_ID,
            signal,
            0,
            ptr::null_mut(),
            ptr::null_mut(),
            ptr::null_mut(),
        );
    };
    if hide {
        matching(true);
        webview.unblock_signal(own);
    } else {
        webview.block_signal(own);
        matching(false);
    }
}
```

## Hardening a content view

`main.rs` calls this on every content view right after building it, before
it loads anything. It changes two things wry leaves as they are:

- **`window.close()` can't destroy the view.** WebKit emits the view's
  `close` signal when a page asks to close its window and may (the page is
  script-closable), and wry answers that signal by destroying the view,
  out from under the browser. Here every handler of the view's `close`
  signal is disconnected, wry's included. This is done through GLib's
  `g_signal_handlers_disconnect_matched`, matching on the signal's id
  alone. Only handlers connected before this call are removed: the one the
  browser connects, which reports the close so that the page goes as if
  the user had closed it (D113, `on_close` below), is connected after.
- **No page cache.** WebKit keeps a page the user leaves, running state and
  all, and wakes it on back or forward without loading it; a page woken so
  runs before its commit, which is when the block lists' rules follow a
  page change (D149, "The lists' rules, by the page's trust"), so an
  untrusted page could run for a moment under a trusted page's rules.
  With the cache off (`enable-page-cache`), back and forward load the page
  again, as any other page change, by the Human's priority: "I'd rather
  not trust a trusted site than trust an untrusted one, even for a couple
  of milliseconds."

```rust
pub fn harden_content_view(view: &WebView) {
    let webview = view.webview();
    if let Some(settings) = WebViewExt::settings(&webview) {
        settings.set_enable_page_cache(false);
    }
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
other. The setting is only changed when it differs.

```rust
pub fn allow_full_screen(view: &WebView, on: bool) {
    if let Some(settings) = WebViewExt::settings(&view.webview()) {
        if settings.enables_fullscreen() != on {
            settings.set_enable_fullscreen(on);
        }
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
`document.exitFullscreen` a page's script can't replace. It is run with
`evaluate_javascript` (WebKitGTK 2.40), which replaced the deprecated
`run_javascript_in_world`.

```rust
fn exit_full_screen(view: &webkit2gtk::WebView) {
    let exit = "void (document.fullscreenElement && document.exitFullscreen().catch(() => {}))";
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
- `failed`: it ended early: cancelled if the error says it was cancelled
  and the user cancelled it (`cancel`, below), and failed otherwise.
- `finished`: it ended, after `failed` if it failed. It is finished only if
  it didn't fail and all the bytes the response promised arrived: WebKitGTK
  reports a download whose connection was cut as finished, and such a
  download is failed instead (D128; Linux can't resume it). It is no longer
  running either way.

What the response promised is its length (`Content-Length`; 0 is WebKit's
"not said"), and only when it has no `Content-Encoding`: the length is
then the bytes the file will have. With an encoding (gzip, say) it is the
length of the encoded bytes, while WebKit counts and writes the decoded
ones, so it says nothing about the file: no total is shown, and the
download ends as WebKit says. A known limit: a download with no length,
or with an encoding, whose connection is cut can't be told from a whole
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
        download.connect_failed(move |_, error| {
            failing.set(true);
            let cancelled =
                error.matches(webkit2gtk::DownloadError::CancelledByUser) && asked.borrow_mut().remove(&id);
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
or the response has a `Content-Encoding` other than `identity`.

```rust
fn promised(download: &webkit2gtk::Download) -> Option<u64> {
    let response = download.response()?;
    let encoding = response.http_headers().and_then(|h| h.one("Content-Encoding"));
    let encoded = encoding.is_some_and(|e| !e.trim().is_empty() && !e.trim().eq_ignore_ascii_case("identity"));
    Some(response.content_length()).filter(|n| *n > 0 && !encoded)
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
download is cancelled. On Linux a download can be cancelled, and not
paused (D101): `CAN_CANCEL` tells the list to offer cancelling, and
`CAN_PAUSE` not to offer pausing, so `pause` and `resume`, which both
platforms have, do nothing here.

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

pub const CAN_CANCEL: bool = true;
pub const CAN_PAUSE: bool = false;
```

## Downloading

`fetch` downloads one file with the system's networking: libsoup, with
GLib's TLS and the system's certificates, as a session of its own that
shares nothing with the web views (no cookies, no cache, and no
User-Agent of WebKit's). It returns at once; `done` is called with the
body, or what went wrong, from the GLib main context.

Three things make a download fail:

- **A response other than 200.**
- **A redirect away from HTTPS.** libsoup follows redirects itself, and
  emits `restarted` on the message before it sends the redirected request;
  if that request's address isn't HTTPS, the download is cancelled there,
  so nothing is asked for in the clear, and fails.
- **A body over `MAX_LIST_BYTES`** (`wrapper/mod.md`). The body is read in
  pieces as it arrives (`read_body`), and the download fails as soon as it
  passes the cap, so a server can't make the browser hold more than that.

```rust
pub fn fetch(url: &str, done: impl FnOnce(Result<Vec<u8>, String>) + Send + 'static) {
    use soup::prelude::*;
    let message = match soup::Message::new("GET", url) {
        Ok(m) => m,
        Err(e) => return done(Err(e.to_string())),
    };
    let cancel = gio::Cancellable::new();
    let insecure = Rc::new(Cell::new(false));
    let (on_restart, flag) = (cancel.clone(), insecure.clone());
    message.connect_restarted(move |m| {
        if m.uri().map_or(true, |u| u.scheme() != "https") {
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
            Ok(_) if asked.status() != soup::Status::Ok => {
                done(Err(format!("the server answered {:?}", asked.status())))
            }
            Ok(stream) => read_body(stream, reading, Vec::new(), Box::new(done)),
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
