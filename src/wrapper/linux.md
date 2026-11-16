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
dimming of an unfocused view and the divider of a pair are GTK widgets
(spike T3).

Everything here runs on the GTK main thread, the one tao's event loop runs
on.

```rust
use std::cell::{Cell, RefCell};
use std::ffi::{c_void, CString};
use std::path::Path;
use std::ptr;
use std::rc::Rc;

use gtk::glib::translate::ToGlibPtr;
use gtk::glib::object::{Cast, ObjectType};
use gtk::prelude::*;
use gtk::{gdk, gio, glib};
use tao::platform::unix::WindowExtUnix;
use tao::window::Window;
use untitled::ui::Rect;
use webkit2gtk::{SettingsExt, WebViewExt};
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
    dim: gtk::Box,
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

The dimming (D56) is a `gtk::Box` painted 50% black, which has no window
of its own, so it draws over a view and clicks pass through it to the view
(spike T3). `set_no_show_all` keeps the window's own `show_all` from
showing it.

```rust
fn new_dim(fixed: &gtk::Fixed) -> gtk::Box {
    let dim = gtk::Box::new(gtk::Orientation::Vertical, 0);
    let css = gtk::CssProvider::new();
    css.load_from_data(b"* { background-color: rgba(0, 0, 0, 0.5); }").expect("valid CSS");
    dim.style_context().add_provider(&css, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
    dim.set_no_show_all(true);
    fixed.put(&dim, 0, 0);
    dim
}
```

`dim` lays the box over a rectangle, or hides it. A `Fixed` draws its
children in the order they were put, so the box is put again, last, above
any view built since. The box is shown before it is sized, because GTK
doesn't pass on a size request changed while a widget is hidden: the
`Fixed` keeps the hidden box's old request, and when the box is shown at
its new place with that old, wider size, the `Fixed` needs more room than
the window has and the window grows. Checked with a small GTK program
(2026-11-14): sized while hidden, the box kept its old 900-pixel width and
the window grew from 1,200 to 1,800 pixels; shown first, or sized and then
asked to resize again, it took its new width and the window stayed.

```rust
impl Container {
    pub fn dim(&self, over: Option<Rect>) {
        let Some(r) = over else {
            self.dim.hide();
            return;
        };
        self.fixed.remove(&self.dim);
        self.fixed.put(&self.dim, r.x as i32, r.y as i32);
        self.dim.show();
        self.dim.set_size_request(r.width as i32, r.height as i32);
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

As with the dimming, the strip is shown before it is sized.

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
platform), and `on_failed`, what to do when the main frame's load fails.
The view is built, then given the failure hook, before it loads anything,
since `main.rs` navigates it only later.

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
    on_failed: impl Fn() + 'static,
) -> wry::Result<WebView> {
    let view = container.build(builder)?;
    view.webview().connect_load_failed(move |_webview, _event, _uri, _error| {
        on_failed();
        false
    });
    Ok(view)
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
own handlers were connected when the view was built and still run first.
`on_refused` is called for every refused motion, which GTK reports each
time the pointer moves over the view, and for a refused drop.

```rust
pub fn guard_drags(view: &WebView, on_refused: impl Fn() + 'static) {
    let webview = view.webview();
    let me: gtk::Widget = webview.clone().upcast();
    let foreign = Rc::new(move |ctx: &gdk::DragContext| ctx.drag_get_source_widget().as_ref() != Some(&me));
    let on_refused = Rc::new(on_refused);
    let (is_foreign, refused) = (foreign.clone(), on_refused.clone());
    webview.connect_drag_motion(move |_, ctx, _, _, time| {
        if !is_foreign(ctx) {
            return false;
        }
        refused();
        ctx.drag_status(gdk::DragAction::empty(), time);
        true
    });
    webview.connect_drag_drop(move |_, ctx, _, _, time| {
        if !foreign(ctx) {
            return false;
        }
        on_refused();
        ctx.drag_finish(false, false, time);
        true
    });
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
page. `decide` answers, for an address, which lists' rules a page there
gets: `main.rs` gives none for a trusted origin (level 2, D107) or before
any lists are ready, and the rules in force otherwise.

A view's rules can't serve two pages of different trust at once: while a
load is under way the page still showing goes on running, and asking for
things, until the new one commits, and WebKit applies the view's rules to
both. So a page change that changes the trust level never unblocks an
untrusted page (D149, A narrowed), and never asks for a page twice:

- **An address `main.rs` loads** (one typed, or a saved row selected) is
  known before anything is asked for. `prepare` is called first: if the
  address is of the other trust level, the old page is ended, the rules
  are set for the new one, and then `main.rs` loads it, once (`prepare`
  returns true: here it always leaves the load to `main.rs`; on macOS it
  may load the address itself). The new page
  has its own rules from its first request.
- **Every other page change** (a link, a page's script, back and forward,
  a redirect, a form's POST) is only known to be the main frame's once
  WebKitGTK reports it: WebKitGTK doesn't tell a page's navigation from a
  frame's when it starts. So the rules are lifted only when the new page
  commits (`load-changed`, `Committed`), never earlier: a trusted page
  reached this way may lose its first requests to the rules still in
  place, which D149 accepts (the user can reload; there is no automatic
  retry). Rules are added as early as WebKitGTK says what is coming: at
  the main frame's response (`decide-policy`, a response decision for the
  main frame's main resource, with the address it finally came from), a
  page of an untrusted origin gets the lists' rules at once, which only
  holds back the trusted page still showing, so an untrusted page is
  blocked from its first request.
- **A load that ends without a new page** (a download, a 204, a failure)
  leaves the page showing; once the view stops loading, the rules are set
  again for the page it shows.
- **Back and forward** load the page again: the page cache is off
  (`harden_content_view`), so no page is woken before its rules are set.

Ending the old page means ending its web process
(`webkit_web_view_terminate_web_process`), after stopping any load:
WebKitGTK has no other way to end a document without a commit of another
page, which would show in the history and the bar. wry builds every
content view with a web context of its own (incognito), so the process
holds this view's pages only. The load that follows starts a new
process, which gets the view's rules as they are then. The view's history
stays with the view.

A frame's navigation never changes the view's rules: a frame is judged by
its top page, as the guard judges it. wry's own `decide-policy` handler
answers navigation decisions and leaves response decisions to the next
handler, this one, which only reads them.

`refresh` asks again for the page the view shows (the one that last
committed, `for_page`): `main.rs` calls it on
every page's view when new lists are in force (the same trust level, newer
rules) and when the user changes a site's trust, which then holds for the
page and its next load. The handlers get the view from GTK, and the watch
keeps only a weak reference to it, so neither keeps the view alive.

```rust
pub type Decide = Rc<dyn Fn(&str) -> Option<Rc<ContentRules>>>;
```

```rust
pub struct BlockWatch {
    view: glib::WeakRef<webkit2gtk::WebView>,
    state: Rc<Blocking>,
}
```

```rust
struct Blocking {
    decide: Decide,
    committed: RefCell<Option<String>>,
    attached: RefCell<Option<Rc<ContentRules>>>,
}
```

```rust
pub fn watch_blocking(view: &WebView, decide: Decide) -> BlockWatch {
    let webview = view.webview();
    let state = Rc::new(Blocking { decide, committed: RefCell::new(None), attached: RefCell::new(None) });
    let (on_response, on_load, on_loading) = (state.clone(), state.clone(), state.clone());
    webview.connect_decide_policy(move |webview, decision, kind| {
        if kind == webkit2gtk::PolicyDecisionType::Response {
            on_response.response(webview, decision);
        }
        false
    });
    webview.connect_load_changed(move |webview, event| {
        if event == webkit2gtk::LoadEvent::Committed {
            *on_load.committed.borrow_mut() = webview.uri().map(|u| u.to_string());
            on_load.set(webview, on_load.for_page(webview));
        }
    });
    webview.connect_is_loading_notify(move |webview| {
        if !webview.is_loading() {
            on_loading.set(webview, on_loading.for_page(webview));
        }
    });
    state.set(&webview, (state.decide)(&webview.uri().unwrap_or_default()));
    BlockWatch { view: webview.downgrade(), state }
}
```

```rust
impl BlockWatch {
    pub fn prepare(&self, url: &str) -> bool {
        let Some(webview) = self.view.upgrade() else { return true };
        let want = (self.state.decide)(url);
        if self.state.changes_level(&want) {
            self.state.remove_page(&webview);
            *self.state.committed.borrow_mut() = Some(url.to_string());
        }
        self.state.set(&webview, want);
        true
    }

    pub fn refresh(&self) {
        if let Some(webview) = self.view.upgrade() {
            self.state.set(&webview, self.state.for_page(&webview));
        }
    }
}
```

`response` reads a response decision: for the main frame's own page, an
untrusted one gets the lists' rules now. It never answers the decision,
and never lifts rules.

```rust
impl Blocking {
    fn response(&self, webview: &webkit2gtk::WebView, decision: &webkit2gtk::PolicyDecision) {
        use webkit2gtk::{ResponsePolicyDecisionExt, URIResponseExt};
        let Some(decision) = decision.downcast_ref::<webkit2gtk::ResponsePolicyDecision>() else { return };
        if !decision.is_main_frame_main_resource() {
            return;
        }
        let Some(url) = decision.response().and_then(|r| r.uri()) else { return };
        let want = (self.decide)(&url);
        if want.is_some() && self.attached.borrow().is_none() {
            self.set(webview, want);
        }
    }
}
```

`for_page` is the answer for the page the view shows: the one that last
committed, not the view's address, which during a load may already be
the address being loaded. A page ended by `prepare` counts as replaced by
the address it was ended for, which is the only page that can come.
Before anything has committed, it is the view's address.

```rust
impl Blocking {
    fn for_page(&self, webview: &webkit2gtk::WebView) -> Option<Rc<ContentRules>> {
        let page = self.committed.borrow().clone().or_else(|| webview.uri().map(|u| u.to_string()));
        (self.decide)(&page.unwrap_or_default())
    }
}
```

`changes_level` says whether rules of `want` are of the other trust level
than those attached: lists' rules or none. Newer rules of the same level
are no change of level: `set` swaps them without ending the page.
`remove_page` stops the view's load and ends its web process, if it has
shown anything. `set` attaches what it is given, taking off what was
attached, and never touches the guard's filter.

```rust
impl Blocking {
    fn changes_level(&self, want: &Option<Rc<ContentRules>>) -> bool {
        self.attached.borrow().is_some() != want.is_some()
    }

    fn remove_page(&self, webview: &webkit2gtk::WebView) {
        webview.stop_loading();
        if webview.uri().is_some_and(|u| !u.is_empty()) {
            webview.terminate_web_process();
        }
    }

    fn set(&self, webview: &webkit2gtk::WebView, want: Option<Rc<ContentRules>>) {
        let mut attached = self.attached.borrow_mut();
        let same = match (&*attached, &want) {
            (Some(a), Some(b)) => Rc::ptr_eq(a, b),
            (None, None) => true,
            _ => false,
        };
        if same {
            return;
        }
        let Some(manager) = webview.user_content_manager() else { return };
        if let Some(old) = attached.take() {
            old.remove_from(&manager);
        }
        if let Some(new) = &want {
            new.add_to(&manager);
        }
        *attached = want;
    }
}
```

## Hardening a content view

`main.rs` calls this on every content view right after building it, before
it loads anything. It changes two things wry leaves as they are:

- **`window.close()` can't destroy the view.** WebKit emits the view's
  `close` signal when a page asks to close its window, and wry answers that
  signal by destroying the view. Here every handler of the view's `close`
  signal is disconnected, wry's included, so the request is ignored. This
  is done through GLib's `g_signal_handlers_disconnect_matched`, matching
  on the signal's id alone. Only handlers connected before this call are
  removed; nothing in the browser's code connects one later.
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
