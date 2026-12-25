# Wrapper: Linux (WebKitGTK)

This is the wrapper's Linux document (`WHAT.md`, "The four parts"): the
platform code behind the boundary that `wrapper/mod.md` describes, in the
order that document lists it. `macos.md` follows the same order.

On Linux the engine is WebKitGTK, reached through wry and, where wry doesn't
reach, through the `webkit2gtk` crate's bindings. Three things make this the
larger of the platform modules:

- Views are GTK widgets. They sit in a `gtk::Fixed` inside tao's window,
  and wry's `set_bounds` alone doesn't keep them where they are put (see
  `place`).
- Content rules use WebKitGTK's user content filters, which have no safe
  binding in the `webkit2gtk` crate, so a small, contained amount of FFI is
  used here (under "Content rules": `ContentRules`, the store's `start`,
  its callbacks and `finish`, `forget_content_rules` and
  `content_rule_identifiers`). The other
  `unsafe` blocks are in `harden_content_view`, in answering a sign-in
  box (`authenticate`, under "Dialogs"), which the crate doesn't bind, and
  in reading a failed load's error code (`error_code`), which glib-rs
  doesn't give.
- The page's dialogs are drawn by the browser (under "Dialogs"), on a
  panel of its own over the page's view.

The block lists are downloaded with libsoup (`fetch`), the HTTP library
WebKitGTK itself is built on, through the `soup3` crate the `webkit2gtk`
crate already depends on.

WebKitGTK also reports what wry doesn't about a content view's load:
whether it is loading (`is_loading`), and when the main frame's load fails
(`build_content`).

GTK also reports what wry doesn't: which view was clicked (spike T2), and
drags with the widget they started in (spike T1). Focus is GTK's, the
active viewer's outline is painted by GTK (D176), and each divider between
a row's pages is a GTK widget (spike T3).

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
use mako::ui::{Chord, Command, DownloadEvent, DownloadFailure, DownloadState, Holder, Key, Mods, Outline, Rect, Route, System};
use mako::viewer::editor::{Question, Unsaved};
use webkit2gtk::{DownloadExt, URIResponseExt, WebContextExt, WebViewExt};
use wry::{WebView, WebViewBuilder, WebViewBuilderExtUnix, WebViewExtUnix};

use super::FullScreen;
```

## The container

tao's window on Linux holds a vertical box. The container is a `gtk::Fixed`
packed into it to fill the window: a `Fixed` places each child at an exact
position, which is what the layout (`ui.md`) needs, since it gives every
view its own rectangle. The views tile the window but for the few the
browser lays over a page (under "Over the others"), which the container
draws above it (under "Drawing in stacking order"). Every view, trusted or
content, is built into this one container.

Besides the views, the container holds the active viewer's outline
(below), the view that holds the focus (under "Keeping the focus"), and
the browser's keys (under "The keys").

```rust
pub struct Container {
    fixed: gtk::Fixed,
    outline: Painted<Outline>,
    clear: Painted<[Option<Rect>; 3]>,
    focused: Focused,
    keys: Rc<Keys>,
}
```

Making the container puts the `Fixed` in the window, then adds the outline's
painting to it, and connects the window's handlers that keep the keyboard in the
focused page and that take the browser's keys. Every view is then built into the `Fixed` (`build`).

```rust
impl Container {
    pub fn new(window: &std::rc::Rc<Window>) -> Container {
        let fixed = gtk::Fixed::new();
        let vbox = window.default_vbox().expect("tao provides a default vbox");
        vbox.pack_start(&fixed, true, true, 0);
        fixed.show_all();
        let (outline, clear) = new_outline(&fixed);
        let focused = hold_focus(window);
        let display = gdk::Display::default().map(|d| d.type_().name().to_string()).unwrap_or_default();
        let keys = Rc::new(Keys { hand_back: hands_back_keys(&display), ..Keys::default() });
        crate::testlog::event!("keys-hand-back", { "display": display, "on": keys.hand_back });
        take_keys(window, keys.clone());
        Container { fixed, outline, clear, focused, keys }
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        builder.build_gtk(&self.fixed)
    }
}
```

### Drawing in stacking order

Each view is a widget with a GDK window of its own, and GDK stacks those
windows: the one on top gets the pointer, and `raise` (under "Over the
others") puts a view's window on top. But in GTK 3 those windows are
GDK's own, not the X server's: the whole window is drawn in one pass,
each container drawing its children in turn, so what is drawn last is
what is seen. `GtkContainer`'s own drawing goes in the windows' stacking
order, lowest first (`gtk_container_draw`), but `GtkFixed` replaces it
with one that goes in the order its children were put. Drawn that way, a
view put in the `Fixed` after a panel, as a page's view is (the panels
are made at launch), is drawn over the panel wherever WebKit's drawing of
the page reaches, while the pointer goes to the panel. How far that is
depends on the sizes, for reasons in WebKit's drawing not looked into:
at 600 by 400 it hides a panel's lower rows, at 1200 by 800 none of
them (the right pane's on-screen check, `downloads-panel` in the
integration tests).

So the container draws its children itself, as `GtkContainer` does: in
the stacking order of their windows, lowest first, and a child without a
window of its own (none here, but GTK's rule covers it) before those
with one. Ties keep the order the children were put. What is drawn on
top is then what gets the pointer, whichever was made first, and `raise`
decides both. `new_outline` calls it from the container's `draw` handler
(below).

```rust
fn draw_stacked(fixed: &gtk::Fixed, cr: &gtk::cairo::Context) {
    let own = fixed.window();
    // Each parent's list of windows, read once per drawing, not once per child.
    let mut lists: Vec<(gtk::gdk::Window, Vec<gtk::gdk::Window>)> = Vec::new();
    let mut depth = |child: &gtk::Widget| match child.window() {
        Some(w) if Some(&w) != own.as_ref() => w
            .parent()
            .and_then(|p| {
                let at = match lists.iter().position(|(q, _)| q == &p) {
                    Some(i) => i,
                    None => {
                        lists.push((p.clone(), p.children()));
                        lists.len() - 1
                    }
                };
                lists[at].1.iter().position(|c| c == &w)
            })
            .map_or(-1, |i| i as i64),
        _ => i64::MAX,
    };
    let mut children: Vec<(i64, gtk::Widget)> = fixed.children().into_iter().map(|c| (depth(&c), c)).collect();
    children.sort_by_key(|(d, _)| std::cmp::Reverse(*d));
    for (_, child) in &children {
        fixed.propagate_draw(child, cr);
    }
}
```

GDK lists a window's children topmost first, so a child's depth is its
place in that list, and the deepest is drawn first. A window GDK doesn't
list under its parent (`-1`, as GTK's own `g_list_index` gives) is drawn
last, as GTK does.

### The outline

The active viewer's outline (D176, `ui::Ui::outline`) is four grey bands,
`ui::OUTLINE_WIDTH` pixels wide, just inside the edges of the active
view's place, in the grey the UI chose from the view's background. It is not a widget: the container's drawing paints it, after
the views have drawn, so it lies over the view's edge, and there is
nothing under the pointer but the view. A widget there would take the
drops meant for the view: GTK finds a drop's widget as the topmost widget
under the pointer and then looks only up its parents (B42, found with the
dimming that was here before, D148). No other view is dimmed (D176).

Painted over the views, it would be painted over the find bar (D139),
the popup (D180) and the right pane (the Human, 2026-12-04 and
2026-12-05), the views that lie over a page: they are
the browser's own, drawn above the page and its outline (the
coordinator's ruling, T3). So while they are shown their places are left
out of the painting (`clear`): a clip of the whole container less those
rectangles, as a cairo region (two may overlap, which a path clipped
by the even-odd rule would paint again), inside a saved state of the
context (`save`, `restore`), so the clip ends with the outline's painting
and nothing drawn after it inherits it.

`new_outline` connects the container's drawing to its `draw` signal: the
views, in stacking order (`draw_stacked`), and then the outline over
them. The handler runs before the `Fixed`'s own and stops the signal
there, so the `Fixed` doesn't draw the views again in the order they were
put. It returns the outline it paints, which starts as none, and the
place it leaves out, none to start.

`Painted` is what the painting reads and the container sets: the outline,
or the place left out, or none.

```rust
type Painted<T> = Rc<Cell<Option<T>>>;

fn new_outline(fixed: &gtk::Fixed) -> (Painted<Outline>, Painted<[Option<Rect>; 3]>) {
    let outline: Painted<Outline> = Rc::default();
    let clear: Painted<[Option<Rect>; 3]> = Rc::default();
    let (shown, kept) = (outline.clone(), clear.clone());
    fixed.connect_draw(move |fixed, cr| {
        draw_stacked(fixed, cr);
        let Some(o) = shown.get() else { return glib::Propagation::Stop };
        let _ = cr.save();
        if let Some(clear) = kept.get() {
            use gtk::cairo::{Region, RectangleInt};
            let a = fixed.allocation();
            let region = Region::create_rectangle(&RectangleInt::new(0, 0, a.width(), a.height()));
            for c in clear.into_iter().flatten() {
                let _ = region.subtract_rectangle(&RectangleInt::new(c.x as i32, c.y as i32, c.width as i32, c.height as i32));
            }
            for i in 0..region.num_rectangles() {
                let r = region.rectangle(i);
                cr.rectangle(r.x() as f64, r.y() as f64, r.width() as f64, r.height() as f64);
            }
            cr.clip();
        }
        cr.set_source_rgb(o.grey, o.grey, o.grey);
        for (x, y, w, h) in bands(o.rect, mako::ui::OUTLINE_WIDTH as f64) {
            cr.rectangle(x, y, w, h);
        }
        let _ = cr.fill();
        let _ = cr.restore();
        glib::Propagation::Stop
    });
    (outline, clear)
}
```

`bands` are the outline's four bands, `b` pixels wide, as `(x, y, width,
height)`: the top and the bottom across the whole place, the left and the
right between them. A place too small for two bands across is all band.

```rust
fn bands(r: Rect, b: f64) -> [(f64, f64, f64, f64); 4] {
    let (x, y, w, h) = (r.x as f64, r.y as f64, r.width as f64, r.height as f64);
    let b = b.min(w / 2.0).min(h / 2.0);
    [(x, y, w, b), (x, y + h - b, w, b), (x, y + b, b, h - 2.0 * b), (x + w - b, y + b, b, h - 2.0 * b)]
}
```

`outline` sets the outline to paint, none for none, and `keep_clear` the
places it leaves out, the shown find bar's, right pane's and popup's,
each or none; `keep_popup_clear` changes the popup's alone (the ☰ menu
resized between arrangements, `main.md`, "The popup"); each has the
`Fixed` drawn again where it changed.

```rust
impl Container {
    pub fn keep_clear(&self, clear: [Option<Rect>; 3]) {
        let clear = clear.iter().any(Option::is_some).then_some(clear);
        if self.clear.get() != clear {
            self.clear.set(clear);
            self.fixed.queue_draw();
        }
    }

    pub fn keep_popup_clear(&self, popup: Option<Rect>) {
        let [find, right, _] = self.clear.get().unwrap_or([None; 3]);
        self.keep_clear([find, right, popup]);
    }

    pub fn outline(&self, outline: Option<Outline>) {
        if self.outline.get() != outline {
            self.outline.set(outline);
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
is placed left of the window (`wrapper/mod.md`), and `seen` is false. A
content view's dialog panel, if it has one, is placed with it, and can take
the keyboard only while `seen` (`follow`, under "Dialogs").

```rust
pub fn place(view: &WebView, x: i32, y: i32, width: i32, height: i32, seen: bool) {
    let webview = view.webview();
    if let Some(fixed) = webview.parent().and_then(|p| p.downcast::<gtk::Fixed>().ok()) {
        fixed.move_(&webview, x, y);
    }
    webview.set_size_request(width, height);
    webview.queue_resize();
    if let Some(dialogs) = dialogs_of(&webview) {
        dialogs.follow(x, y, width, height, seen);
    }
}
```

### Over the others

The views tile the window (`ui.md`), all but the ones over the pages:
the find bar, the popup, the suggestion list and the right pane. GTK
stacks a widget's window made later over
its siblings, and a page's view, a dialog's panel and a divider can be
made after a panel's view, which is made at launch, so `raise` puts a
view's window over every sibling's, which puts the view on top both for
the pointer and in the container's drawing (`draw_stacked`, under "The
container"), each time main shows a panel and
each time the outline is set while it is shown (`draw_outline`, in
`main.md`); a raise changes nothing of the keyboard here. A
view not yet realized has no window, and nothing to raise; it is
realized when first shown.

```rust
pub fn raise(view: &WebView) {
    if let Some(window) = view.webview().window() {
        window.raise();
    }
}
```

`raise_dialogs` puts every page's dialog panel (under "Dialogs") over its
siblings in the same way. Main raises the dialogs right after the notice
pane in each arrangement (`raise_over`, in `main.md`): a panel made after
the pane is over it already, but the pane's next raise would put it back
under, and a dialog under the pane couldn't be answered. Every view's
panel is raised, its page shown or not: a panel off the window covers
nothing.

```rust
pub fn raise_dialogs() {
    let panels: Vec<gtk::Layout> =
        DIALOGS.with(|d| d.borrow().values().filter_map(|dialogs| dialogs.panel.borrow().clone()).collect());
    for panel in panels {
        if let Some(window) = panel.window() {
            window.raise();
        }
    }
}
```

`Container::arranging` is told as each arrangement begins, for macOS's
`raise`, which keeps the order of the views raised in one arrangement;
GTK's raise needs no such word, so it does nothing here.

```rust
impl Container {
    pub fn arranging(&self) {}
}
```

### The divider

A divider between two neighbouring pages of a row (D39, D177) is a strip in
the container: a GTK widget rather than a web view, which `place` puts
over a rectangle, or hides. Main makes one for each place a divider can
be, two for rows of three.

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

`on_press` is called for a press of any button on the strip, which moves
nothing (a press alone isn't a drag); main closes the popup on it.

The x is taken from the pointer's position on the screen, less the
container's, rather than from the event's position in the strip, because
the strip itself moves. The container has no window of its own, so its
allocation is relative to the window's, whose origin is the screen
position.

```rust
impl Container {
    pub fn add_divider(&self, on_drag: impl Fn(f64) + 'static, on_press: impl Fn() + 'static) -> Divider {
        let strip = new_strip();
        strip.connect_button_press_event(move |_, _| {
            on_press();
            glib::Propagation::Stop
        });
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
content view (spike T3). The press itself is kept from what is under the
strip (`add_divider` stops it there).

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
    strip
}
```

The strip is shown before it is sized, because GTK doesn't pass on a size
request changed while a widget is hidden: the `Fixed` keeps the old
request, and a strip shown at a new place with an old, larger size makes
the window grow. (Checked with a small GTK program, 2026-11-14, for the
dimming of D56 when it was a widget: sized while hidden, a box kept its old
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

`wrapper/mod.md` hands over a content view's builder, the downloads to follow, `opener`, given for a new page a page
opened, `nav`, the view's navigator, `keeps_site_data`, whether the view
keeps its site data (its sign-in passwords are kept by that, under
"Dialogs"), `navigate`, which judges every navigation,
`behind`, which opens a link in the background, and `on_link`, which
logs a link's action (all under "Navigations"), `judge`, how a download chosen from
the link menu is judged (under "Downloading from the link menu"), `on_failed`, what to do when the main frame's load fails, given the
address that failed, `as_table`, Open as Table from the page's menu, and
`refuse_file`, the notice for a local page's link out of its folder to a
file that isn't a viewer's, which only macOS gives (`macos.md`, "A local
page's links out of its folder"): WebKitGTK follows such a link itself,
so it is unused here. That a Linux local page's clicked link opens an
HTML or other file outside its folder is a known bug (the Human's ruling
of 2026-12-05 06:22: only a viewer's file opens from anywhere), left as
it is for now.
The view is built, its navigations judged (`judge_navigations`, under
"Navigations"), and the browser's keys that the page doesn't take heard
(`keys_after_page`, under "The keys"); then its downloads followed (`Downloads::watch`, under
"Downloads"; a new page's are its opener's, below, and a page that keeps
its site data, the saved store's, which are followed once, as the store is made, under
"The saved store"), given the failure
hook, its drops watched (`watch_drops`, under "Watching drops on a
page"), its dialogs (`watch_dialogs`, under "Dialogs"), its link menu
(`watch_link_menu`) and its inspector (`watch_inspector`, under "The
Develop menu's tools"), before it loads anything,
since `main.rs` navigates it only later.

A new page's view is built on its opener's (WebKitGTK's related view,
which wry 0.57.1 needs for a view it hands back to WebKit): it shares the
opener's web process, which keeps the page's link to its opener, and its
site-data store (D126). It has settings of its own. WebKitGTK shares the opener's settings object only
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
which governs the new page (under "Content rules").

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
fails (which includes a load the user stopped, and one a newer
navigation ended); then the mark of the user's navigation that failed
ends (`ui.md`). WebKitGTK's `load-failed` signal reports
it, for the main frame only, so there is no frame load to filter out,
with the failing address and the engine's `GError`: its domain (a quark,
reported as its text), its code and its message (`LoadFailed`). The load
failed before it committed unless the signal's load event is
`Committed` (it is `Started` or `Redirected` before). The handler
returns what `on_failed` answers: `true` when the browser shows its own
error page for the failure (D174, `wrapper/mod.md`), which stops the
signal there, so WebKit's default handler, which would load WebKit's own
error page into the view at the failed address
(`webkitWebViewLoadFail`), doesn't run, and the page under our error page
stays the one that was there; `false` leaves the failure to WebKit as
before. A bad certificate reaches this signal too: WebKitGTK first
emits `load-failed-with-tls-errors`, which nothing answers, and then
`load-failed` with GLib's TLS error.

`load-failed` stops at the first handler that returns `true`, so this
handler is connected after the dialogs' (`watch_dialogs`, under
"Dialogs"), whose own handler, which ends a sign-in box with its load
(D159) and returns `false`, must run for every failure.

The end of the page's web process (`web-process-terminated`) ends the
browser's own load in the view's navigator (`ViewNavigator::ended`,
`ui.md`, "A page swapped for a blank one"), so a load that ended with
the process is never taken for a swap later.

A view that keeps no site data, and was not opened by another, has a
context of its own, which wry makes ephemeral (incognito). A view that
keeps its site data uses the saved store's context ("The saved store"),
and a new page's is its opener's.

The boundary's one function takes all fourteen things a platform needs to
build the view.

```rust
#[allow(clippy::too_many_arguments)]
pub fn build_content(
    container: &Container,
    builder: WebViewBuilder,
    downloads: &Downloads,
    opener: Option<&wry::NewWindowFeatures>,
    nav: Rc<RefCell<mako::ui::ViewNavigator>>,
    keeps_site_data: bool,
    navigate: impl Fn(String) -> bool + 'static,
    behind: impl Fn(String) + 'static,
    on_link: impl Fn(i64, &str) + 'static,
    judge: impl Fn(String) -> bool + 'static,
    on_failed: impl Fn(super::LoadFailed) -> bool + 'static,
    as_table: impl Fn() + 'static,
    _refuse_file: impl Fn(String) + 'static,
    sent: impl Fn(String, String) + 'static,
) -> wry::Result<WebView> {
    let builder = match opener {
        Some(o) => builder.with_related_view(o.opener.webview.clone()),
        None => builder,
    };
    let view = container.build(builder)?;
    judge_navigations(&view, navigate, behind, on_link);
    container.mark_keyboard(&view, Holder::Page);
    if opener.is_none() && !keeps_site_data {
        downloads.watch(&view);
    }
    add_anchoring(&view)?;
    let ended = nav.clone();
    view.webview().connect_web_process_terminated(move |_, _| ended.borrow_mut().ended());
    watch_dialogs(&view, &container.fixed, keeps_site_data, nav.clone(), Box::new(sent));
    watch_drops(&view, nav);
    view.webview().connect_load_failed(move |_webview, event, uri, error| {
        on_failed(super::LoadFailed {
            url: uri.to_string(),
            domain: error.domain().as_str().to_string(),
            code: error_code(error),
            message: error.message().to_string(),
            peer_trust: false,
            before_commit: event != webkit2gtk::LoadEvent::Committed,
        })
    });
    watch_link_menu(&view, judge, as_table);
    watch_inspector(&view);
    Ok(view)
}
```

`error_code` is a `GError`'s code, which glib-rs gives only through the
error's own struct.

```rust
fn error_code(error: &glib::Error) -> i64 {
    let raw: *const glib::ffi::GError = error.to_glib_none().0;
    i64::from(unsafe { (*raw).code })
}
```

### Navigations

Every navigation of a content view, of the page and of its frames, is
judged here, on WebKitGTK's `decide-policy` signal for a navigation
action, in place of wry's navigation handler (`wrapper/mod.md`): wry's
own handler on that signal decides every navigation and stops the signal
there, so a handler connected after it would never see one, and the
click that made the navigation, which the browser's open-behind needs, is
only in WebKit's navigation action. The decision is as wry's was: the
action's address is judged by `navigate`, and the navigation goes ahead
(`use`) or not (`ignore`), with the judge told whether the action is a
link the user clicked, or one opened behind (`wrapper::judging`, which a
local page's link to a Markdown file needs: `wrapper/mod.md`, `judge`). An action with no
request or no address is left to WebKit's default, which allows it, as
wry left it.

A link the user clicked with the middle button, or with Ctrl
(`ui::opens_behind`, D166), is opened behind instead: only one the user
made, as the engine says (`is_user_gesture`), so a click a page
dispatches itself, with `ctrlKey` set, navigates as the page's own
navigation would (review round 3; `open-behind`'s synthetic page). That
holds whether WebKit asks about the click as a navigation or, for a link that names a new window (`target=_blank`), as
a new window: judged by `navigate` like any navigation of the page, and,
if allowed, handed to `behind` (a local page's link to a Markdown file
is handed on by the judge itself, once it is judged:
`wrapper/mod.md`, `judge`); either way the page doesn't navigate and no
window is made. WebKit's mouse buttons are GDK's: 1 the left, 2 the
middle, and 0 for none. Ctrl+Return on a link that has the keyboard
opens it behind too, as in Chrome: WebKitGTK reports it as a left click
with Ctrl (seen in `open-behind`'s log: button 1, `CONTROL_MASK`), and 0
is taken as a key all the same, should it come. Each
link's action is logged (`on_link`) with its button and its modifiers. MiniBrowser, WebKitGTK's own, opens a middle-clicked link in a
new window the same way, from the action's mouse button; the engine left
alone navigates the page itself (seen: before T4, a middle click left
the page where it was, and a Ctrl-click navigated it). Any other new
window is left to WebKit, which asks for it with `create` (wry's new
window handler, D126), as before.

```rust
fn judge_navigations(
    view: &WebView,
    navigate: impl Fn(String) -> bool + 'static,
    behind: impl Fn(String) + 'static,
    on_link: impl Fn(i64, &str) + 'static,
) {
    use webkit2gtk::{NavigationPolicyDecision, NavigationPolicyDecisionExt, NavigationType, PolicyDecisionExt, PolicyDecisionType, URIRequestExt};
    view.webview().connect_decide_policy(move |_, decision, kind| {
        let new_window = match kind {
            PolicyDecisionType::NavigationAction => false,
            PolicyDecisionType::NewWindowAction => true,
            _ => return false,
        };
        let Some(action) = decision.dynamic_cast_ref::<NavigationPolicyDecision>().and_then(|d| d.navigation_action()) else {
            return false;
        };
        let Some(url) = action.request().and_then(|r| r.uri()).map(|u| u.to_string()) else { return false };
        let button = match action.mouse_button() {
            0 => mako::ui::Button::Keyboard,
            1 => mako::ui::Button::Left,
            2 => mako::ui::Button::Middle,
            _ => mako::ui::Button::Other,
        };
        let state = gdk::ModifierType::from_bits_truncate(action.modifiers());
        let link = action.navigation_type() == NavigationType::LinkClicked && action.is_user_gesture();
        if link {
            on_link(i64::from(action.mouse_button()), &format!("{state:?}"));
        }
        if link && mako::ui::opens_behind(System::Linux, button, mods_of(state)) {
            if super::judging(super::Followed::Behind, || navigate(url.clone())) {
                behind(url);
            }
            decision.ignore();
            return true;
        }
        if new_window {
            return false;
        }
        let followed = if link { super::Followed::Here } else { super::Followed::No };
        if super::judging(followed, || navigate(url)) {
            decision.use_();
        } else {
            decision.ignore();
        }
        true
    });
}
```

`build_markdown` builds the Markdown viewer's view (`wrapper/mod.md`,
"The Markdown viewer") with its navigations judged here as a content
view's are (`judge_navigations`), so a link the user opens behind there
is told apart too. Its judge (`follow_markdown`) never lets a link
opened behind go ahead, and sends what it opens itself, so there is
nothing to hand on (`behind` does nothing).

```rust
pub fn build_markdown(
    container: &Container,
    builder: WebViewBuilder,
    navigate: impl Fn(String) -> bool + 'static,
    on_link: impl Fn(i64, &str) + 'static,
    ended: impl Fn() + 'static,
) -> wry::Result<WebView> {
    let view = container.build(builder)?;
    judge_navigations(&view, navigate, |_| {}, on_link);
    on_process_ended(&view, ended);
    Ok(view)
}
```

### Downloading from the link menu

WebKit's own right-click menu (D142) has Download items: Download Linked
File, Download Image, Download Video and Download Audio. Chosen, WebKitGTK
starts the download itself (`WebPageProxy::contextMenuItemSelected`, which
asks for the download straight away): no navigation is asked about, so the
request policy (D20) never sees it (B61). The `link-menu-download` scenario
showed it before this: a link to a public site over plain HTTP, which a
click can't follow (D9), was fetched and saved from the menu.

So each of those items is replaced, as the menu opens, by one of ours with
WebKit's own label in the same place, as on macOS (D160): chosen, it asks
`judge`, the same judgement a page's navigation gets (`wrapper/mod.md`,
`allowed`: logged, and a refusal's notice shown), and only if it allows the
address does it start the download with WebKitGTK's public call
(`webkit_web_view_download_uri`), which the downloads list then follows
like any other (the context announces it). The address is the one WebKit
would have downloaded: the link's, the image's, or the media's, from the
menu's hit test. An item whose label or address can't be had is removed,
so the menu never shows an item that would skip the policy, nor a dead one.

Each new item's action has a name of its own, from the item's place in
the menu as it opened: WebKitGTK files a menu's actions by name when it
shows the menu, so items whose actions shared a name would all run the
one filed last (B61: over a link wrapping an image, Download Linked File
downloaded the image).

The label is read from the item's `GtkAction`, which WebKitGTK still makes
for every stock item (`webkit_context_menu_item_get_action`, deprecated
since 2.18 but public and present in 2.52), with its mnemonic. The new
item's action holds the view weakly: the menu, which holds the action, is
WebKit's, and outlives nothing of ours.

```rust
fn watch_link_menu(view: &WebView, judge: impl Fn(String) -> bool + 'static, as_table: impl Fn() + 'static) {
    use webkit2gtk::{ContextMenuAction, HitTestResultExt};
    let judge = Rc::new(judge);
    let as_table: Rc<dyn Fn()> = Rc::new(as_table);
    view.webview().connect_context_menu(move |webview, menu, _event, hit| {
        let (judge, view) = (judge.clone(), webview.downgrade());
        let download: Rc<dyn Fn(String)> = Rc::new(move |address| {
            if let Some(view) = view.upgrade().filter(|_| judge(address.clone())) {
                view.download_uri(&address);
            }
        });
        let address_of = |action| match action {
            ContextMenuAction::DownloadLinkToDisk => hit.link_uri(),
            ContextMenuAction::DownloadImageToDisk => hit.image_uri(),
            _ => hit.media_uri(),
        };
        replace_downloads(menu, |action| address_of(action).map(|a| a.to_string()), download);
        if webview.uri().is_some_and(|uri| mako::grid::is_json(&uri)) {
            add_open_as_table(menu, as_table.clone());
        }
        log_menu(menu);
        false
    });
}
```

`add_open_as_table` puts Open as Table at the menu's end, after a line,
over a page whose address is a local JSON file's (`grid::is_json`; the
view's own current address, as WebKit has it): chosen, it does what the
view was given (`as_table`, which sends `ViewEvent::OpenAsTable`, W6), and
main shows the page in the grid. The item's action has a name of its own,
as the Download items' do (B61). The action holds what to do, which holds
the view's sender only, not the view.

```rust
fn add_open_as_table(menu: &webkit2gtk::ContextMenu, as_table: Rc<dyn Fn()>) {
    use webkit2gtk::{ContextMenuExt, ContextMenuItem};
    let action = gio::SimpleAction::new("mako-open-as-table", None);
    action.connect_activate(move |_, _| as_table());
    menu.append(&ContextMenuItem::new_separator());
    menu.append(&ContextMenuItem::from_gaction(&action, "Open as Table", None));
}
```

`watch_table_menu` puts Open as Text at the end of a JSON file's grid's
right-click menu, after a line if WebKit's own items are there: chosen,
it does what the grid view was given (`as_text`, which sends
`ViewEvent::OpenAsText`, W7), and main shows the page as text. The menu
is logged (`log_menu`) as a content view's is, so a scenario can choose
the item by its label; a CSV's grid has no hook, and logs nothing. The
action holds only what to do, as Open as Table's does.

```rust
pub fn watch_table_menu(view: &WebView, as_text: impl Fn() + 'static) {
    use webkit2gtk::{ContextMenuExt, ContextMenuItem};
    let as_text: Rc<dyn Fn()> = Rc::new(as_text);
    view.webview().connect_context_menu(move |_, menu, _event, _hit| {
        let as_text = as_text.clone();
        let action = gio::SimpleAction::new("mako-open-as-text", None);
        action.connect_activate(move |_, _| as_text());
        if menu.n_items() > 0 {
            menu.append(&ContextMenuItem::new_separator());
        }
        menu.append(&ContextMenuItem::from_gaction(&action, "Open as Text", None));
        log_menu(menu);
        false
    });
}
```

`log_menu` tells the test log the menu's items as it will show them, once
the Download items are replaced: each item's label (WebKit's, with its
mnemonic; `null` if it can't be read) and whether it can be chosen, in
order, separators left out. A scenario (`run.py`, `choose_menu_item`)
picks an item by its label from this, not by its place: the items a menu
has change with the build (M5's merge: the Inspect Element item went with
the content views' developer tools, and items counted from the menu's
bottom then chose the wrong ones).

```rust
#[allow(deprecated)]
fn log_menu(menu: &webkit2gtk::ContextMenu) {
    use webkit2gtk::{ContextMenuExt, ContextMenuItemExt};
    if !crate::testlog::enabled() {
        return;
    }
    let items: Vec<serde_json::Value> = menu
        .items()
        .iter()
        .filter(|item| !item.is_separator())
        .map(|item| {
            let action = unsafe { webkit2gtk_sys::webkit_context_menu_item_get_action(item.to_glib_none().0) };
            let enabled = !action.is_null() && unsafe { gtk::ffi::gtk_action_get_sensitive(action.cast()) } != 0;
            serde_json::json!({ "label": stock_label(item), "enabled": enabled })
        })
        .collect();
    crate::testlog::event!("context-menu", { "items": items });
}
```

`replace_downloads` does the replacing in `menu`, given `address_of`, the
address a Download item's stock action would download (from the hit test,
in the browser; given by the unit tests, `linux.tests.md`), and
`download`, what choosing a replacement does with its address.
It walks the items as the menu opened with them; an item removed with
nothing in its place moves every later one a place up, so a replacement
goes in at its item's place less the items removed above it (B61: put
in at its first place, it could land after the item below).

```rust
fn replace_downloads(
    menu: &webkit2gtk::ContextMenu,
    address_of: impl Fn(webkit2gtk::ContextMenuAction) -> Option<String>,
    download: Rc<dyn Fn(String)>,
) {
    use webkit2gtk::{ContextMenuAction, ContextMenuExt, ContextMenuItem, ContextMenuItemExt};
    let mut removed = 0;
    for (index, item) in menu.items().into_iter().enumerate() {
        let action = item.stock_action();
        if !matches!(
            action,
            ContextMenuAction::DownloadLinkToDisk
                | ContextMenuAction::DownloadImageToDisk
                | ContextMenuAction::DownloadVideoToDisk
                | ContextMenuAction::DownloadAudioToDisk
        ) {
            continue;
        }
        if let (Some(address), Some(label)) = (address_of(action), stock_label(&item)) {
            let action = gio::SimpleAction::new(&format!("mako-download-{index}"), None);
            let download = download.clone();
            action.connect_activate(move |_, _| download(address.clone()));
            let position = index - removed;
            menu.insert(&ContextMenuItem::from_gaction(&action, &label, None), position as i32);
        } else {
            removed += 1;
        }
        menu.remove(&item);
    }
}
```

`stock_label` is the label WebKit gave a stock item, or `None`.

```rust
#[allow(deprecated)]
fn stock_label(item: &webkit2gtk::ContextMenuItem) -> Option<String> {
    let action = unsafe { webkit2gtk_sys::webkit_context_menu_item_get_action(item.to_glib_none().0) };
    if action.is_null() {
        return None;
    }
    let label = unsafe { gtk::ffi::gtk_action_get_label(action.cast()) };
    (!label.is_null()).then(|| unsafe { std::ffi::CStr::from_ptr(label) }.to_string_lossy().into_owned())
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

## The saved store

Trusted pages share one WebKit context, whose website-data manager saves
what pages keep in the store's folder (D167): wry's `WebContext` made with
that folder, which gives its manager the folder for both its data and its
cache, and which every trusted view is built on (`wrapper/mod.md`). wry
keeps the context's WebKit object to itself (its `WebContextExt` is
private in wry 0.57.1), and the store needs it: to follow its downloads,
to choose how its cookies are kept, and to clear it, a clear perhaps
coming before any trusted page. So the store makes a view of its own on
the context at once, the anchor, whose WebKit object gives the context's.
The anchor is placed in a container of its own that is in no window, is
never given an address, and so loads nothing and starts no web process; it
has no handlers but wry's download hook (`download_hooks`), and its
developer tools are off, as every view's are. It and its container are
kept with the context to the end.

WebKit keeps a manager's cookies in memory unless told where to save them;
wry tells it, in a text file (`cookies`). The store tells it again, before
any page has loaded: in `cookies.sqlite`, SQLite, WebKit's own default
where it has one (the GTK 4 API's network session). The context announces
every download a trusted page starts, so the store follows them here,
once (`Downloads::watch_context`), and `build_content` doesn't follow a
trusted page's again. wry adds a view's download hook to its context, not
to the view, so the hook is given once too, to the anchor, and not to the
trusted views built on the context (`DOWNLOAD_HOOKS_ON_CONTEXT`,
`wrapper/mod.md`): it answers every download of the context, whichever
view started it.

```rust
pub struct SavedContext {
    wry: wry::WebContext,
    engine: webkit2gtk::WebContext,
    _anchor: WebView,
    _home: gtk::Fixed,
}

pub fn saved_context(dir: &Path, downloads: &Downloads) -> wry::Result<SavedContext> {
    use webkit2gtk::{CookieManagerExt, CookiePersistentStorage, WebsiteDataManagerExt};
    let mut wry = wry::WebContext::new(Some(dir.to_path_buf()));
    let home = gtk::Fixed::new();
    let anchor = WebViewBuilder::new_with_web_context(&mut wry).with_devtools(false);
    let anchor = download_hooks(anchor, downloads).build_gtk(&home)?;
    let engine = anchor.webview().context().ok_or(wry::Error::InitScriptError)?;
    if let Some(cookies) = engine.website_data_manager().and_then(|m| m.cookie_manager()) {
        cookies.set_persistent_storage(&dir.join("cookies.sqlite").to_string_lossy(), CookiePersistentStorage::Sqlite);
    }
    downloads.watch_context(&engine);
    Ok(SavedContext { wry, engine, _anchor: anchor, _home: home })
}
```

`wry` lends wry's context, for a trusted view to be built on. `clear`
asks the manager to clear, of any age (a time span of 0, all of it),
either its cookies and site data (every kind of website data WebKitGTK
names, `ALL`, but the two caches and HSTS, `wrapper/mod.md`) or its cache
(the disk cache and the web processes' memory caches), and calls `done`
with the engine's answer. What WebKit hasn't yet written to the disk
cache when it clears isn't cleared (a known limit, under "Caches"). Clearing cookies also forgets the trusted
pages' kept sign-ins (`forget_sign_ins`, under "Dialogs"), first: that
happens before the engine is asked, and stands even if the clear then
fails. It doesn't make WebKit forget its own copy of a sign-in for the
session (ForSession, "Dialogs"): WebKitGTK 2.52's public API has no call
or website-data type for it, and it is kept as WebKit does it (option C,
under "Dialogs"). The copy is the shared trusted context's, not a
view's, so until quit every trusted page that meets the same protection
space (host, port and realm) is
still sent the credentials after the clear, with no box, views made
after the clear included (`clear-data` checks both).

```rust
impl SavedContext {
    pub fn wry(&mut self) -> &mut wry::WebContext {
        &mut self.wry
    }

    pub fn clear(&self, what: super::WebData, done: impl FnOnce(Result<(), String>) + Send + 'static) {
        use webkit2gtk::{WebsiteDataManagerExtManual, WebsiteDataTypes};
        const CACHES: WebsiteDataTypes = WebsiteDataTypes::DISK_CACHE.union(WebsiteDataTypes::MEMORY_CACHE);
        let types = match what {
            super::WebData::Cookies => {
                forget_sign_ins(true);
                WebsiteDataTypes::ALL - CACHES - WebsiteDataTypes::HSTS_CACHE
            }
            super::WebData::Cache => CACHES,
        };
        match self.engine.website_data_manager() {
            Some(manager) => {
                manager.clear(types, glib::TimeSpan(0), None::<&gio::Cancellable>, move |r| done(r.map_err(|e| e.to_string())))
            }
            None => done(Err("the saved store has no website-data manager".to_string())),
        }
    }
}
```

In a test-hooks build, `on_store_freed` calls `freed` when an untrusted
page's own store is freed: its view's context's website-data manager,
which holds the page's site data (D46), is watched with a weak reference,
which GLib calls as the object is finalized. Main calls it for a view
with a store of its own only (an untrusted page not opened by another).

```rust
#[cfg(feature = "test-hooks")]
pub fn on_store_freed(view: &WebView, freed: impl FnOnce() + 'static) {
    if let Some(manager) = view.webview().context().and_then(|c| c.website_data_manager()) {
        let _ = manager.add_weak_ref_notify_local(freed);
    }
}
```

`DOWNLOAD_HOOKS_ON_CONTEXT` says that wry's download hook belongs to
the context here (wry 0.57.1's `register_download_handler`), so the
trusted views on the saved store's context aren't given it again.

```rust
pub const DOWNLOAD_HOOKS_ON_CONTEXT: bool = true;
```

## Which view was clicked

Content views have no bridge (D7), so a click in one is reported by GTK:
`button-press-event` on the view's widget, for any mouse button, before
WebKit handles it (spike T2). The press goes on to WebKit as usual. A
press on a dialog's panel over a content view is a click on its page too
(`Dialogs`, under "Dialogs"): the panel is given the same handler.

```rust
pub fn on_click(view: &WebView, on: impl Fn() + 'static) {
    let on: Rc<dyn Fn()> = Rc::new(on);
    if let Some(dialogs) = dialogs_of(&view.webview()) {
        *dialogs.clicked.borrow_mut() = Some(on.clone());
    }
    view.webview().connect_button_press_event(move |_, _| {
        on();
        glib::Propagation::Proceed
    });
}
```

`quiet_tooltips` keeps a press in the pane from showing a tooltip that
no longer holds. WebKit reads an element's `title` only as the pointer
moves, and answers each move later, from its web process. GTK hides a
tooltip on a press, until the pointer moves again. But when the press
comes right after the pointer arrives, WebKit's answer for the arrival
comes after the press, and GTK then shows that answer. By then the press
may have changed what is under the pointer. A click on an unloaded
lane's pill selects it and starts it running, and a running pill has no
tooltip (`ui.md`, PanePage's `tooltip`). The press would still bring up
the old address, which stays until the pointer moves or a key is
pressed (W2: `fullscreen-focus`'s hidden case, whose click in the pane
left the address's tooltip up as a second top-level window). So from a
press until the pointer next moves, the view's `query-tooltip` is
stopped before WebKit's own handler can answer it, and no tooltip shows.
The next move is answered from the page as it is by then.

```rust
pub fn quiet_tooltips(view: &WebView) {
    let webview = view.webview();
    let pressed: Rc<Cell<bool>> = Rc::default();
    let (press, moved, asked) = (pressed.clone(), pressed.clone(), pressed);
    webview.connect_button_press_event(move |_, _| {
        press.set(true);
        glib::Propagation::Proceed
    });
    webview.connect_motion_notify_event(move |_, _| {
        moved.set(false);
        glib::Propagation::Proceed
    });
    webview.connect_query_tooltip(move |w, _, _, _, _| {
        if asked.get() {
            w.stop_signal_emission_by_name("query-tooltip");
        }
        false
    });
}
```

`watch_menus` follows a view's own menus (WebKit's, for our views):
whether one is up. Its right-click menu, from WebKit's `context-menu` (as
it is about to show; returning `false` lets it show) to
`context-menu-dismissed`; and a list's menu (a `<select>`'s), from
`show-option-menu` (returning `false`
lets WebKit show its own) to that menu's `close`. Each menu takes GTK's grab, and the window is then reported as having
lost the keyboard (tao's `Focused(false)`; seen in T3's review, round 3,
on a right-click in D172's downloads panel, and in M6 T8 on a `<select>`'s
list in a view over the page), so main asks this before it
takes a focus loss for the user leaving the window. The dismissal is
logged (`menu-dismissed`) with whether the window is active then
(`gtk::Window::is_active`). That can't tell the user leaving for another
app while the menu was up from the user staying: on X11 (Xvfb, T3's
review, round 4) the window is still inactive when the menu's dismissal
comes even when the user stays, the focus coming back only after the
grab ends, so closing the panel on it would close it after every
right-click. It is logged, not acted on.

```rust
pub fn watch_menus(view: &WebView) -> Rc<Cell<bool>> {
    let up: Rc<Cell<bool>> = Rc::default();
    let (shown, gone) = (up.clone(), up.clone());
    let webview = view.webview();
    webview.connect_context_menu(move |_, _, _, _| {
        shown.set(true);
        false
    });
    let (listed, unlisted) = (up.clone(), up.clone());
    webview.connect_show_option_menu(move |_, menu, _, _| {
        use webkit2gtk::OptionMenuExt;
        listed.set(true);
        let closed = unlisted.clone();
        menu.connect_close(move |_| closed.set(false));
        false
    });
    webview.connect_context_menu_dismissed(move |webview| {
        gone.set(false);
        let active = webview.toplevel().and_then(|t| t.downcast::<gtk::Window>().ok()).is_some_and(|w| w.is_active());
        crate::testlog::event!("menu-dismissed", { "active": active });
    });
    up
}
```

`on_dialog` gives a content view's dialogs what to call each time the
page asks one (`push`), once it is queued and the panel settled. Every
content view has its dialogs (`watch_dialogs`, which `build_content`
runs for each, trusted or not); our own views have none, so for one of
them `on_dialog` sets nothing, and none is ever asked.

```rust
pub fn on_dialog(view: &WebView, on: impl Fn() + 'static) {
    if let Some(dialogs) = dialogs_of(&view.webview()) {
        *dialogs.asked.borrow_mut() = Some(Rc::new(on));
    }
}
```

## The guard at the widget

The click guard's presses held back before WebKit sees them
(`wrapper/mod.md`, "The guard at the widget", Q37). The script's messages
come through `makoGuard`, a script message handler of the view's user
content manager (wry gives each view its own) registered in the
anchoring script's world only
(`webkit_user_content_manager_register_script_message_handler_in_world`),
so the page's own world has no `window.webkit` of ours. A message is
`"<copy> 0"`, `"<copy> 1"`, or `"<copy> 1 <x> <y>"`. A link the pointer is
on is `"L"` then a tab, the link's address, a tab and its text (D218):
that is kept for the lane opened behind, and is not a copy's report. A
web page's `file:` link the user clicked is `"W"` and its fields
(`wrapper::web_file_link`, `mod.md`): handed on (`file_link`, as
`ViewEvent::WebFileLink`) only if the view shows an `http:` or `https:`
page and the report names that page's address
(`web_report_heard`, below), logged (`file-link`, how `web`), and not
a copy's report either. WebKitGTK's script message doesn't say which
frame sent it, so the script's own top-level check is backed here by
the address: a frame's report names the frame's address, not the
view's (the macOS handler asks for the main frame itself). The copies whose last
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

`web_report_heard` is this handler's own check of a web page's `file:`
link report (`wrapper::WebFileLink`), before main's: the view shows an
`http:` or `https:` page (`view`, the address it shows: `ShownAddress`),
and the report names that page, fragments aside, so a report from a
frame, which names the frame's own address, or from a page the view has
left, isn't heard. It is Linux's alone, since WebKitGTK doesn't say
which frame sent a message; the macOS handler asks for the main frame
itself.

The page a report is checked against is the one the view shows
(`ShownAddress`), not WebKitGTK's address (`uri`), which can name a
navigation that hasn't committed while the old page is still shown and
can be clicked. The rule: an address of a navigation that hasn't
committed is never taken. In WebKitGTK's order (probed):

- A load the browser asks for (an address typed, Back, Reload) moves
  the address at the request, with the view already loading, long
  before its `Started`. Main tells the view first (`navigation_asked`,
  from `user_navigates`), so the request is known as a navigation. If
  the old page hadn't finished loading, WebKitGTK finishes its load then
  (`Finished`), with the address already the requested one, so a finish
  says nothing of the page shown.
- A load the page starts (a link, a script) moves the address only with
  its `Committed`; a redirect's target comes after the load's `Started`,
  and before its `Redirected`.

So a navigation is under way from the request or its `Started` until
its `Committed`, or until the view stops loading (refused, failed,
stopped), and no change of the address is taken meanwhile. With none
under way, a change made while the view loads is the page's own
(`pushState` while it still loads): heard, and the page shown once the
view stops loading (`stopped`). A change with the view not loading is
the page shown at once: a change within the page (`pushState`, a
fragment), or a failed load's address going back, which
WebKitGTK sends once the view has stopped loading.

A limit, on Linux only, which fails closed: a change of the address that
comes while the view loads after a navigation was marked, and before it
commits or the view stops loading, is never kept, though no navigation
commits. That happens when main marks a navigation that turns out to
change the page only within itself (Back or Forward to a `pushState` or
fragment entry, asked while the page still loads), when main marks one
and the engine starts nothing, and when a navigation the page started
becomes a download. The page then shows an address the check doesn't
know, and a report naming it isn't heard until the next change of the
address or the next commit, which may be never; the link then does
nothing, with no question.

```rust
#[derive(Default)]
struct ShownAddress {
    shown: String,
    own: Option<String>,
    navigating: bool,
}

impl ShownAddress {
    fn asked(&mut self) {
        self.navigating = true;
        self.own = None;
    }

    fn load(&mut self, event: webkit2gtk::LoadEvent, uri: &str) {
        use webkit2gtk::LoadEvent;
        match event {
            LoadEvent::Started => {
                self.navigating = true;
                self.own = None;
            }
            LoadEvent::Committed => {
                self.shown = uri.to_string();
                self.navigating = false;
                self.own = None;
            }
            _ => {}
        }
    }

    fn moved(&mut self, uri: &str, loading: bool) {
        if !loading {
            self.shown = uri.to_string();
            self.own = None;
        } else if !self.navigating {
            self.own = Some(uri.to_string());
        }
    }

    fn stopped(&mut self) {
        self.navigating = false;
        if let Some(uri) = self.own.take() {
            self.shown = uri;
        }
    }

    fn pages(&self) -> impl Iterator<Item = &str> {
        std::iter::once(self.shown.as_str()).chain(self.own.as_deref())
    }
}

type ShownOf = (glib::WeakRef<webkit2gtk::WebView>, std::rc::Weak<RefCell<ShownAddress>>);

thread_local! {
    static SHOWN_ADDRESSES: RefCell<Vec<ShownOf>> = const { RefCell::new(Vec::new()) };
}

pub fn navigation_asked(view: &WebView) {
    let webview = view.webview();
    SHOWN_ADDRESSES.with(|all| {
        let mut all = all.borrow_mut();
        all.retain(|(v, shown)| v.upgrade().is_some() && shown.strong_count() > 0);
        if let Some(shown) = all.iter().find(|(v, _)| v.upgrade().as_ref() == Some(&webview)).and_then(|(_, s)| s.upgrade()) {
            shown.borrow_mut().asked();
        }
    });
}
```

```rust
fn web_report_heard(link: &super::WebFileLink, view: &str) -> bool {
    let without_fragment = |u: &str| u.split('#').next().unwrap_or_default().to_string();
    (view.starts_with("http:") || view.starts_with("https:")) && without_fragment(&link.page) == without_fragment(view)
}
```

```rust
const GUARD_HANDLER: &str = "makoGuard";

pub fn guard_presses(view: &WebView, note: impl Fn(&str, &str) + 'static, file_link: impl Fn(super::WebFileLink) + 'static) {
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
    let shown: Rc<RefCell<ShownAddress>> = Rc::default();
    SHOWN_ADDRESSES.with(|all| {
        let mut all = all.borrow_mut();
        all.retain(|(v, shown)| v.upgrade().is_some() && shown.strong_count() > 0);
        all.push((webview.downgrade(), Rc::downgrade(&shown)));
    });
    let page_shown = shown.clone();
    manager.connect_script_message_received(Some(GUARD_HANDLER), move |_, result| {
        let Some(text) = result.js_value().map(|value| value.to_str()) else {
            return;
        };
        if let Some(rest) = text.strip_prefix("L\t") {
            if let Some((href, title)) = rest.split_once('\t') {
                note(href, title);
            }
            return;
        }
        if text.starts_with("W\t") {
            let Some(link) = super::web_file_link(&text) else { return };
            let heard = page_shown.borrow().pages().any(|page| web_report_heard(&link, page));
            crate::testlog::event!("file-link", { "url": link.url, "how": "web", "heard": heard });
            if heard {
                file_link(link);
            }
            return;
        }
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
    let loads = shown.clone();
    webview.connect_load_changed(move |view, event| {
        if matches!(event, LoadEvent::Started | LoadEvent::Committed) {
            loading.borrow_mut().clear();
        }
        let uri = view.uri().map(|u| u.to_string()).unwrap_or_default();
        loads.borrow_mut().load(event, &uri);
    });
    let moves = shown.clone();
    webview.connect_uri_notify(move |view| {
        let uri = view.uri().map(|u| u.to_string()).unwrap_or_default();
        moves.borrow_mut().moved(&uri, view.is_loading());
    });
    webview.connect_is_loading_notify(move |view| {
        if !view.is_loading() {
            shown.borrow_mut().stopped();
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
never moves it to another page (spike T2). A content view with a dialog's
panel over it can't take the keyboard either, focused or not, so no key
reaches the page under a box, by Tab or otherwise: its `Dialogs` keeps what
`main.rs` asked for and applies it only once the panel has gone
(`Dialogs::set_focusable`, under "Dialogs"). The container also remembers the
focused view, weakly, so a dropped view is forgotten.

The suggestion list (D216) never takes the keyboard: the address field
keeps it. WebKit turns `can-focus` back on when a view is realized, so
`pin_unfocused` puts it back whenever something sets it, and a click on
the list does not focus it either. A focused list would be one of the
browser's own views, and Ctrl+W there is Close row.

```rust
pub fn pin_unfocused(view: &WebView) {
    let webview = view.webview();
    let pin = |w: &webkit2gtk::WebView| {
        w.set_can_focus(false);
        w.set_focus_on_click(false);
    };
    pin(&webview);
    webview.connect_notify_local(Some("can-focus"), move |w, _| {
        if w.can_focus() {
            pin(w);
        }
    });
}
```

```rust
impl Container {
    pub fn set_focusable(&self, view: &WebView, on: bool) {
        match dialogs_of(&view.webview()) {
            Some(dialogs) => dialogs.set_focusable(on),
            None => view.webview().set_can_focus(on),
        }
        let webview: gtk::Widget = view.webview().upcast();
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

## Find, zoom and printing

WebKitGTK's own find, zoom and printing (D139), as Epiphany, its own
browser, uses them. The zoom is wry's (`WebView::zoom`, which is
`webkit_web_view_set_zoom_level`), so nothing of it is here.

**Find** is the view's `WebKitFindController`. `Finder::new` connects
its three answers: `found-text` (the text was found, and the engine has
moved to the match and selected it), `failed-to-find-text` and
`counted-matches` (how many there are), and sends each as the view's
`Found`, naming the text the controller was finding then
(`search_text`; `ui::FindAnswer`), so main can drop an answer for a text
since replaced. WebKit answers in the order asked
(`FindController::findString`), so an answer read while a newer search
is already asked is labelled with the newer text, and the newer
search's own answer follows it and has the last word. Nothing is kept
here to pair answers with requests, so a request never answered (a
page's web process gone mid-search) can't put later answers out of step
(review round 2). Each controller is the view's own, so a page's answers
never reach another's bar.

`search` asks the engine to count the text's matches, up to
`ui::MAX_FIND_MATCHES` (WebKit answers `u32::MAX` past it), and then to
find it, case-insensitive and wrapping round at the page's end, as
browsers' find bars do (`CASE_INSENSITIVE`, `WRAP_AROUND`). WebKit
starts a search at the page's selection (`Page::findString` asks
`StartInSelection`), so text typed on stays on the match it has. The
count comes first, as Epiphany asks: counting takes WebKit's highlights
of the matches off the page (`countStringMatches` unmarks them), and the
search then marks them again (review round 1, J). `step` moves to the next or
the previous match of the text being searched (`search_next`,
`search_previous`, which keep the search's options), from the page's
selection, wherever it is now (WebKit moves it by itself at times; the
bar claims no place, `ui::FindState`). `end` ends the find: the
engine takes its highlights off the page (`search_finish`); the match it
moved to stays selected, as in Epiphany. `selected_text` reads the page's
selection in a script world of the browser's own (`mako-find`), whose
`getSelection` a page's script can't replace, and sends its text as the
view's `Selection`.

```rust
pub struct Finder {
    on_text: Rc<dyn Fn(String)>,
}

impl Finder {
    pub fn new(view: &WebView, on: impl Fn(mako::ui::FindAnswer) + 'static, on_text: impl Fn(String) + 'static) -> Finder {
        use mako::ui::FindAnswer;
        use webkit2gtk::FindControllerExt;
        if let Some(controller) = view.webview().find_controller() {
            let on: Rc<dyn Fn(FindAnswer)> = Rc::new(on);
            let text = |c: &webkit2gtk::FindController| c.search_text().map(|t| t.to_string()).unwrap_or_default();
            let (found, failed) = (on.clone(), on.clone());
            controller.connect_found_text(move |c, _| found(FindAnswer::Found { text: text(c), found: true }));
            controller.connect_failed_to_find_text(move |c| failed(FindAnswer::Found { text: text(c), found: false }));
            controller.connect_counted_matches(move |c, count| on(FindAnswer::Counted { text: text(c), count }));
        }
        Finder { on_text: Rc::new(on_text) }
    }

    pub fn search(&self, view: &WebView, text: &str) {
        use webkit2gtk::{FindControllerExt, FindOptions};
        let webview = view.webview();
        let Some(controller) = webview.find_controller() else { return };
        let options = (FindOptions::CASE_INSENSITIVE | FindOptions::WRAP_AROUND).bits();
        controller.count_matches(text, options, mako::ui::MAX_FIND_MATCHES);
        controller.search(text, options, mako::ui::MAX_FIND_MATCHES);
    }

    pub fn step(&self, view: &WebView, _text: &str, forward: bool) {
        use webkit2gtk::FindControllerExt;
        let Some(controller) = view.webview().find_controller() else { return };
        if forward {
            controller.search_next();
        } else {
            controller.search_previous();
        }
    }

    pub fn end(&self, view: &WebView) {
        use webkit2gtk::FindControllerExt;
        if let Some(controller) = view.webview().find_controller() {
            controller.search_finish();
        }
    }

    pub fn selected_text(&self, view: &WebView) {
        use javascriptcore::ValueExt;
        let on = self.on_text.clone();
        view.webview().evaluate_javascript("getSelection().toString()", Some(FIND_WORLD), None, None::<&gio::Cancellable>, move |answer| {
            if let Ok(value) = answer {
                on(value.to_str().to_string());
            }
        });
    }
}
```

The browser's own script world, for reading the page's selection.

```rust
const FIND_WORLD: &str = "mako-find";
```

**Printing** is the view's `WebKitPrintOperation`, run with GTK's print
dialog (`run_dialog`), over the browser's window, as Epiphany prints: the
dialog chooses the printer and the pages, and the engine then prints the
page as it lays it out for paper. `run_dialog` runs the dialog modally,
in a main loop of its own, and returns once it is answered. It is started
from an idle callback, after the event the command came in has been
handled, rather than inside tao's handling of that event. While the
dialog is up only GTK's and WebKit's own work runs (the dialog, the
pages' drawing and loading, and other idle callbacks); tao's events, the
browser's commands among them, wait in tao's queue, and are handled once
the dialog returns. Two Prints handled before the first callback ran
(two presses of Ctrl+P in quick succession) have queued two callbacks,
and the second would run inside the first's dialog: so one dialog at a
time (`PRINTING`, set while a dialog is up), and a callback that finds
one up does nothing (review round 2), as the Mac's Print does while its
sheet is up.

The callback holds the page's view only weakly, and builds the print
operation only then: a row closed between the command and the callback
(Ctrl+P and Ctrl+W pressed together: GTK takes the second key before an
idle callback runs) has had its view destroyed, unparented, perhaps
freed, and its page is not printed (review round 1, C). The test log has
`print-dialog` as it is run (`open`), as it returns (`closed`, with the
engine's answer), or as it is not run (`skipped`).

```rust
thread_local! {
    static PRINTING: Cell<bool> = const { Cell::new(false) };
}

pub fn print(view: &WebView, id: &str) {
    use webkit2gtk::PrintOperationExt;
    let weak = view.webview().downgrade();
    let id = id.to_string();
    glib::idle_add_local_once(move || {
        let webview = weak.upgrade().filter(|w| w.parent().is_some());
        let Some(webview) = webview.filter(|_| !PRINTING.with(Cell::get)) else {
            crate::testlog::event!("print-dialog", { "entry": id, "state": "skipped" });
            return;
        };
        let parent = webview.toplevel().and_then(|w| w.downcast::<gtk::Window>().ok());
        let operation = webkit2gtk::PrintOperation::new(&webview);
        crate::testlog::event!("print-dialog", { "entry": id, "state": "open" });
        PRINTING.with(|p| p.set(true));
        let response = operation.run_dialog(parent.as_ref());
        PRINTING.with(|p| p.set(false));
        let response = match response {
            webkit2gtk::PrintOperationResponse::Print => "print",
            webkit2gtk::PrintOperationResponse::Cancel => "cancel",
            _ => "other",
        };
        crate::testlog::event!("print-dialog", { "entry": id, "state": "closed", "response": response });
    });
}
```

## The Settings window

The Settings window (D198, a window since the Human's ruling of
2026-11-25) is a second tao window, which main describes
(`main.md`, "The settings") and this makes: transient for the browser's
window (`with_transient_for`), as GNOME's preferences windows are, so
the window manager keeps it over the browser's window and puts it by
it, and it goes when the browser does. Its one view is built into the
window's own vertical box, which wry fills with it
(`build_gtk` on a `gtk::Box` packs it to fill). It holds no outline and
no focus lock. It does take the keys that close it (`on_close_key`,
Escape and Ctrl+W, `ui::closes_settings`), before the page and before
WebKit: the page answers a key by a message, and closing then gives the
browser's window the keyboard back while WebKit may still be handing
that same key on (`PageClientImpl::doneWithKeyEvent` gives it to
whatever is focused then). On the browser's window that key is Close
row (`Route::Now`), so the lane would close. Taken here, the key never
reaches WebKit, the page, or the browser's window. Every other key
still goes to the page, which passes on anything else that may close
the window.

`show` puts the window at `at`, if given, in GTK's own coordinates,
which are logical pixels, before it is mapped, so it never appears
where the window manager would put it and then jumps; then shows it
and gives it the keyboard, GTK's own way (`present`, which also brings
back a minimized window), at once: tao's `set_visible` and `set_focus` are requests
it carries out later, and its `set_focus` does nothing to a window not
yet visible, so the two in a row left the window shown without the
keyboard (seen under Xvfb, M6 T25). With no window manager, GDK gives it
the X server's input focus itself.

```rust
pub struct ViewWindow {
    window: Window,
}

impl ViewWindow {
    pub fn new(
        event_loop: &tao::event_loop::EventLoopWindowTarget<super::AppEvent>,
        builder: tao::window::WindowBuilder,
        parent: &Window,
    ) -> ViewWindow {
        use tao::platform::unix::WindowBuilderExtUnix;
        let window = builder.with_transient_for(parent.gtk_window()).build(event_loop).expect("settings window");
        ViewWindow { window }
    }

    pub fn window(&self) -> &Window {
        &self.window
    }

    // Escape and Ctrl+W close the window (`ui::closes_settings`). The
    // handler runs on the window, before the focused view, so WebKit
    // never sees the key and cannot hand it to the browser's window.
    // `on` is given the key and its modifiers; main sends the same
    // `SettingsMessage::Key` the page would have.
    pub fn on_close_key(&self, on: impl Fn(mako::ui::SettingsKey, mako::ui::Mods) + 'static) {
        self.window.gtk_window().connect_key_press_event(move |_w, event| {
            let Some(chord) = chord_of(event.keyval(), event.hardware_keycode(), event.state()) else {
                return glib::Propagation::Proceed;
            };
            if !mako::ui::closes_settings(mako::ui::System::Linux, chord) {
                return glib::Propagation::Proceed;
            }
            let key = match chord.key {
                mako::ui::Key::Escape => mako::ui::SettingsKey::Escape,
                mako::ui::Key::Char('w') => mako::ui::SettingsKey::W,
                _ => return glib::Propagation::Proceed,
            };
            on(key, chord.mods);
            glib::Propagation::Stop
        });
    }

    pub fn show(&self, at: Option<tao::dpi::LogicalPosition<i32>>) {
        let window = self.window.gtk_window();
        if let Some(at) = at {
            window.move_(at.x, at.y);
        }
        window.show_all();
        window.present_with_time(gdk::ffi::GDK_CURRENT_TIME as u32);
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        builder.build_gtk(self.window.default_vbox().expect("tao provides a default vbox"))
    }
}
```

### Its folder chooser

The settings' Downloads folder (D180) is chosen with GTK's own folder
chooser (`GtkFileChooserDialog`, choosing a folder, with a button to make
a new one), over the Settings window and modal to it, as a GTK app asks
for a folder. It is shown, not run: `show`, not `run`, so it needs no
main loop of its own, and the browser's events go on being handled while
it is up (unlike print's `run_dialog`). Its answer comes through its
`response` signal: the folder chosen for Select, or, when what was
selected has no local path (a network place GVfs shows, which the
chooser gives no file name for), that it isn't local, which main refuses
with a notice (review round 1); a cancel for Cancel, Escape or the window
closed; it is destroyed then, and the answer handed on
(`done`). One at a time: a second Choose… while one is up does nothing
(`CHOOSING`), and logs that it was skipped. The test log has
`folder-chooser` as it shows (`open`), and as it is answered (`closed`,
with the folder's path, or none).

```rust
thread_local! {
    static CHOOSING: Cell<bool> = const { Cell::new(false) };
}

impl ViewWindow {
    pub fn choose_folder(&self, title: &str, start: Option<&Path>, done: impl Fn(mako::ui::FolderChoice) + 'static) {
        use mako::ui::FolderChoice;
        if CHOOSING.with(Cell::get) {
            crate::testlog::event!("folder-chooser", { "state": "skipped" });
            return;
        }
        let parent: &gtk::Window = self.window.gtk_window().upcast_ref();
        let dialog = gtk::FileChooserDialog::with_buttons(
            Some(title),
            Some(parent),
            gtk::FileChooserAction::SelectFolder,
            &[("_Cancel", gtk::ResponseType::Cancel), ("_Select", gtk::ResponseType::Accept)],
        );
        dialog.set_modal(true);
        dialog.set_create_folders(true);
        if let Some(start) = start {
            dialog.set_current_folder(start);
        }
        dialog.connect_response(move |d, response| {
            let folder = match (response == gtk::ResponseType::Accept, d.filename()) {
                (false, _) => FolderChoice::Cancelled,
                (true, Some(path)) => FolderChoice::Folder(path),
                (true, None) => FolderChoice::NotLocal,
            };
            let path = match &folder {
                FolderChoice::Folder(p) => Some(p.display().to_string()),
                _ => None,
            };
            crate::testlog::event!("folder-chooser", { "state": "closed", "path": path, "answer": format!("{folder:?}") });
            CHOOSING.with(|c| c.set(false));
            // SAFETY: the dialog is ours, made above, and nothing reads it after.
            unsafe { d.destroy() };
            done(folder);
        });
        CHOOSING.with(|c| c.set(true));
        dialog.show();
        crate::testlog::event!("folder-chooser", { "state": "open" });
    }
}
```

## The file picker

The launcher's drop card (W4) opens GTK's own file chooser
(`GtkFileChooserDialog`, opening one file), over the browser's window and
modal to it, as a GTK app asks for a file to open. As the folder chooser
above, it is shown, not run, so the browser's events go on being handled
while it is up. It shows local files only (GTK's default, `local-only`),
so a file chosen always has a path. Its answer comes through its
`response` signal: the file's path for Open, none for Cancel, Escape or
the window closed; it is destroyed then, and the answer handed on
(`done`). One at a time: a second click while one is up does nothing
(`PICKING`), and logs that it was skipped. Given extensions (`only`, the
Table card's, W6), it shows only files named with one of them, in any
case (`only_these`: `Data.Csv` as well as `data.csv` and `DATA.CSV`);
given none, any file. The test log has
`file-chooser` as it shows (`open`, with `only`), and as it is answered (`closed`,
with the file's path, or none).

```rust
thread_local! {
    static PICKING: Cell<bool> = const { Cell::new(false) };
}

impl Container {
    pub fn choose_file(&self, title: &str, only: &[&str], done: impl Fn(Option<PathBuf>) + 'static) {
        if PICKING.with(Cell::get) {
            crate::testlog::event!("file-chooser", { "state": "skipped" });
            return;
        }
        let parent = self.fixed.toplevel().and_then(|t| t.downcast::<gtk::Window>().ok());
        let dialog = gtk::FileChooserDialog::with_buttons(
            Some(title),
            parent.as_ref(),
            gtk::FileChooserAction::Open,
            &[("_Cancel", gtk::ResponseType::Cancel), ("_Open", gtk::ResponseType::Accept)],
        );
        dialog.set_modal(true);
        dialog.set_select_multiple(false);
        if !only.is_empty() {
            dialog.set_filter(&only_these(only));
        }
        dialog.connect_response(move |d, response| {
            let file = if response == gtk::ResponseType::Accept { d.filename() } else { None };
            let path = file.as_ref().map(|p| p.display().to_string());
            crate::testlog::event!("file-chooser", { "state": "closed", "path": path });
            PICKING.with(|c| c.set(false));
            // SAFETY: the dialog is ours, made above, and nothing reads it after.
            unsafe { d.destroy() };
            done(file);
        });
        PICKING.with(|c| c.set(true));
        dialog.show();
        crate::testlog::event!("file-chooser", { "state": "open", "only": only });
    }
}
```

`only_these` is the picker's filter for `only`: a GTK pattern is matched
with case (GTK 3's `add_pattern`; `add_suffix`, which isn't, is GTK 4's),
so each extension's letters are written as a class of both cases
(`any_case`: `csv` is `*.[cC][sS][vV]`).

```rust
fn only_these(only: &[&str]) -> gtk::FileFilter {
    let filter = gtk::FileFilter::new();
    for ext in only {
        filter.add_pattern(&format!("*.{}", any_case(ext)));
    }
    filter
}

fn any_case(text: &str) -> String {
    text.chars()
        .map(|c| {
            if c.is_ascii_alphabetic() {
                format!("[{}{}]", c.to_ascii_lowercase(), c.to_ascii_uppercase())
            } else {
                c.to_string()
            }
        })
        .collect()
}
```

## The save panel

A Markdown page's Save As… (`main.md`, "Save As") opens GTK's own file
chooser for saving (`GtkFileChooserDialog`, `FileChooserAction::Save`),
over the browser's window and modal to it, as a GNOME app's Save As asks:
in `folder` (the downloads folder from Settings), with `name` (the file's
own name) in its name field, any file shown, and its own question before
it replaces a file already there (`do-overwrite-confirmation`). As the
file picker above, it is shown, not run. Its answer comes through its
`response` signal: the file's path for Save, none for Cancel, Escape or
the window closed; it is destroyed then, and the answer handed on
(`done`). One at a time (`SAVING`): a second Save As while one is up does
nothing, logs that it was skipped, and says so (`false`). The test log has
`save-panel` as it shows (`open`, with the folder and the name) and as it
is answered (`closed`, with the file's path, or none).

```rust
thread_local! {
    static SAVING: Cell<bool> = const { Cell::new(false) };
}

impl Container {
    pub fn choose_save(&self, title: &str, folder: Option<&Path>, name: &str, done: impl Fn(Option<PathBuf>) + 'static) -> bool {
        if SAVING.with(Cell::get) {
            crate::testlog::event!("save-panel", { "state": "skipped" });
            return false;
        }
        let parent = self.fixed.toplevel().and_then(|t| t.downcast::<gtk::Window>().ok());
        let dialog = gtk::FileChooserDialog::with_buttons(
            Some(title),
            parent.as_ref(),
            gtk::FileChooserAction::Save,
            &[("_Cancel", gtk::ResponseType::Cancel), ("_Save", gtk::ResponseType::Accept)],
        );
        dialog.set_modal(true);
        dialog.set_do_overwrite_confirmation(true);
        dialog.set_create_folders(true);
        if let Some(folder) = folder {
            dialog.set_current_folder(folder);
        }
        dialog.set_current_name(name);
        dialog.connect_response(move |d, response| {
            let file = if response == gtk::ResponseType::Accept { d.filename() } else { None };
            let path = file.as_ref().map(|p| p.display().to_string());
            crate::testlog::event!("save-panel", { "state": "closed", "path": path });
            SAVING.with(|c| c.set(false));
            // SAFETY: the dialog is ours, made above, and nothing reads it after.
            unsafe { d.destroy() };
            done(file);
        });
        SAVING.with(|c| c.set(true));
        dialog.show();
        crate::testlog::event!("save-panel", { "state": "open", "folder": folder.map(|f| f.display().to_string()), "name": name });
        true
    }
}
```

## The keys

The browser's keys (D166) are read here, from GTK's key presses: each
press is made a `Chord` (`chord_of`), and the UI says whether it is a
command and where it goes (`ui::routed`), by what holds the keyboard. A command is handed to the
container's `on_command`, which `main.rs` gives (`Container::on_command`),
and acted on there.

What holds the keyboard is read from GTK's own focus, at each key: the
view with GTK's focus is a web page's or a terminal's if it was marked so
as it was made (`mark_keyboard`: `build_content` marks each content view,
`wrapper/mod.md` each Markdown page's two views, the preview and the
editor's page, and `main.rs` each terminal); a view marked as a page is
given the handler for the keys a page hears first (`keys_after_page`,
below), so every view marked a page has it, a Markdown page's too, whose
Reload key never reached the browser before W5 for want of it; anything else (the bar, the pane, the
launcher, an error page, a dialog's panel over the page) is one of the
browser's own (`Holder::Ours`). It isn't what `main.rs` last arranged: a
click moves GTK's focus at once, before the browser hears of the click
and arranges the views for it, so a key pressed in between (a click on a
terminal and Ctrl+W at once) goes where the keyboard really is (review
round 2; the `keys-click-terminal` scenario). The marks are held weakly,
and views gone are dropped from them at the next mark.

`OnCommand` is what `main.rs` gives to act on a command.

```rust
type OnCommand = Rc<dyn Fn(Command)>;
```

```rust
#[derive(Default)]
struct Keys {
    marked: RefCell<Vec<(glib::WeakRef<gtk::Widget>, Holder)>>,
    on: RefCell<Option<OnCommand>>,
    hand_back: bool,
    sent: RefCell<mako::ui::KeysInFlight<usize>>,
    views: RefCell<HashMap<usize, glib::WeakRef<gtk::Widget>>>,
}

impl Keys {
    fn send(&self, command: Command) {
        let on = self.on.borrow().clone();
        if let Some(on) = on {
            on(command);
        }
    }

    fn holder_of(&self, widget: Option<&gtk::Widget>) -> Holder {
        let Some(widget) = widget else { return Holder::Ours };
        self.marked
            .borrow()
            .iter()
            .find(|(w, _)| w.upgrade().as_ref() == Some(widget))
            .map_or(Holder::Ours, |(_, h)| *h)
    }
}

impl Container {
    pub fn on_command(&self, on: impl Fn(Command) + 'static) {
        *self.keys.on.borrow_mut() = Some(Rc::new(on));
    }

    pub fn mark_keyboard(&self, view: &WebView, holder: Holder) {
        let widget: gtk::Widget = view.webview().upcast();
        let mut marked = self.keys.marked.borrow_mut();
        marked.retain(|(w, _)| w.upgrade().is_some());
        marked.push((widget.downgrade(), holder));
        drop(marked);
        if holder == Holder::Page {
            keys_after_page(view, self.keys.clone());
        }
    }
}
```

GTK gives a key press to the window first, before the widget with the
focus, and the window's handler connected here runs before GTK's own
(which passes the key on to that widget): so a command whose key goes to
it at once (`Route::Now`) is taken here, and the press stops, so the view
never sees it. A web page can't take a reserved key that way: WebKit,
and the page in it, never hear of it. Every other press goes on as
before: to the page first (`Route::AfterPage`), or to the view
(`Route::Pass`, a terminal's every key but the way out). The way out of
a terminal, Ctrl+Page Down and Ctrl+Page Up (`ui::second_key`, G33), is
`Route::Now` wherever the keyboard is, so it is taken here before the
terminal's page, or a web page, hears of it.

```rust
fn take_keys(window: &Window, keys: Rc<Keys>) {
    let released = keys.clone();
    window.gtk_window().connect_key_release_event(move |w, event| {
        let seen = key_seen(event, true);
        match released.pass(w.focused_widget(), event, seen) {
            Pass::HandedBack => return glib::Propagation::Stop,
            Pass::First => Keys::remember(&released, w.focused_widget(), seen),
            Pass::Second => {}
        }
        glib::Propagation::Proceed
    });
    window.gtk_window().connect_key_press_event(move |w, event| {
        let seen = key_seen(event, false);
        let pass = keys.pass(w.focused_widget(), event, seen);
        if pass == Pass::HandedBack {
            return glib::Propagation::Stop;
        }
        let route = chord_of(event.keyval(), event.hardware_keycode(), event.state())
            .and_then(|chord| mako::ui::routed(System::Linux, keys.holder_of(w.focused_widget().as_ref()), chord));
        if let Some((command, Route::Now)) = route {
            keys.send(command);
            return glib::Propagation::Stop;
        }
        if pass == Pass::First {
            Keys::remember(&keys, w.focused_widget(), seen);
        }
        glib::Propagation::Proceed
    });
}
```

A key that goes to the page first is the browser's only if the page
doesn't take it (`preventDefault`), as in Chrome. WebKitGTK sends each
key to the page's web process and stops the press; when the page didn't
take it, WebKit sends the same press through GTK again
(`PageClientImpl::doneWithKeyEvent`), and the view's own handler then
lets it go by, to GTK's default handling, which leaves it unhandled. So
a handler run after the view's own (`connect_local`'s `after`) hears a
press only when the page didn't take it, and only then is the command
the browser's. The window's handler above sees that second press too,
and passes it on again, as the first time. This is how a page's Escape
that a page doesn't use stops a load, while a page's own use of Escape
(closing its own dialog, say) keeps it.

```rust
fn keys_after_page(view: &WebView, keys: Rc<Keys>) {
    view.webview().connect_local("key-press-event", true, move |args| {
        let command = args
            .get(1)
            .and_then(|a| a.get::<gdk::Event>().ok())
            .and_then(|e| e.downcast_ref::<gdk::EventKey>().and_then(|k| chord_of(k.keyval(), k.hardware_keycode(), k.state())))
            .and_then(|c| mako::ui::routed(System::Linux, Holder::Page, c))
            .filter(|&(_, r)| r == Route::AfterPage)
            .map(|(c, _)| c);
        if let Some(command) = command {
            keys.send(command);
        }
        Some(command.is_some().to_value())
    });
}
```

WebKitGTK's second pass of a key has a flaw the browser must make up
for. The view marks itself to let the next key it is given go by (its
`shouldForwardNextKeyEvent`, one flag for presses and releases: from
memory of WebKit's code; the behaviour is what the `find-late-key` and
`keys-late-page` scenarios show) and gives the key to GTK again, which
hands it to whatever has the focus *then*. If the keyboard moved between
the key and the page's answer, as it does when a key opens a panel or a
click moves to another view and the page answers late (a busy machine),
another view gets that key, and the first view's flag stays set: the
next key the user gives that view is let go by, and never reaches its
page. Seen in the `find` scenario under CPU load: Ctrl+J in the find bar,
whose Ctrl the bar's page answered only after J had opened the
downloads panel (now the right pane) and given it the keyboard; once it
closed, the
Escape that should close the find bar was lost (M6 T31). The other view
got a key that wasn't its own, too: a page's late Return could reach a
terminal the user had clicked meanwhile, and run its line.

So each key the window passes on to a web view is remembered with that
view (`ui::KeysInFlight`, by the widget's address, with the view held
weakly: `ui.md`, "Keys in flight", says how the keys are matched, kept in
order per view and dropped, and why a key with time 0 is left alone).
When a key comes round while another widget has the focus, it is given
to the view it was first given to (`gtk_widget_event`), which uses its
flag on it, and nothing else gets it (logged as `key-handed-back`, with
the key's name). Its second pass is then as it would have been with the
keyboard kept: a key the page didn't take reaches the view's own
handlers after WebKit's (`keys_after_page`). A key coming round to the
view with the focus goes on as before (`Pass::Second`). A view's keys
are dropped when it is destroyed, so a later view at its address starts
afresh (logged as `key-view-ended`, with how many were waiting).

What this leaves as it was:

- A command from a key handed back (a page's Reload, say, that the page
  didn't take) is sent as any command is, and acts on the active viewer
  now, not on the view the key came from: no worse than before, when the
  key went to whatever had the focus.
- Keys typed on after a shortcut that opens a panel, before the page
  has answered the shortcut (type-ahead), went to the page, as it still
  had the keyboard. Those it didn't take come round once the panel has
  the keyboard, and are now given back to the page, where they end,
  rather than reaching the panel as before: a key typed at the page
  never acts in the panel.
- On Wayland the hand-back is off (`hands_back_keys`), and every key goes
  as it did before it, the flaw included: a known gap there. GTK 3's
  Wayland backend makes a held key's repeats itself, and gives each the
  time of the last real key event (`gdkdevice-wayland.c` in 3.24.41,
  which the build links: `keyboard_handle_key` sets `seat->keyboard_time
  = time`, and each repeat is `deliver_key_event (seat,
  seat->keyboard_time, seat->repeat_key, 1, TRUE)`, whose event's
  `key.time = time_`), and GTK 3's event says nothing of a repeat. So a
  repeat is the same press, by every field kept, as the key held and as
  WebKit's copy of it: held in one view with another clicked, the other's
  repeats would be handed back to the first, and a repeat in the first
  would match its own key and drop its keys still waiting. On X11 each
  repeat is the X server's, with a time of its own. The hand-back is on
  only on X11's display (`GdkX11Display`); any other backend, or none
  known, takes the old way. Logged at start (`keys-hand-back`, with the
  display's type).
- While a GTK grab is up (WebKit's own right-click menu, a list's menu,
  the modal folder chooser), GTK gives every key to the grab's widget,
  so a second pass then never reaches the window's handlers and goes to
  the grab, and the first view's flag stays set as before: a known gap,
  unfixed. GTK's way to see keys before a grab, its key snoopers, is
  deprecated.

```rust
#[derive(Clone, Copy, PartialEq, Eq)]
enum Pass {
    First,
    Second,
    HandedBack,
}

fn key_seen(event: &gdk::EventKey, release: bool) -> mako::ui::KeySeen {
    mako::ui::KeySeen {
        release,
        time: event.time(),
        keycode: event.hardware_keycode(),
        keyval: *event.keyval(),
        state: event.state().bits(),
    }
}

fn hands_back_keys(display: &str) -> bool {
    display == "GdkX11Display"
}

impl Keys {
    fn pass(&self, focus: Option<gtk::Widget>, event: &gdk::EventKey, seen: mako::ui::KeySeen) -> Pass {
        if !self.hand_back {
            return Pass::First;
        }
        let Some(id) = self.sent.borrow_mut().came_round(seen) else { return Pass::First };
        let first = self.views.borrow().get(&id).and_then(|v| v.upgrade());
        let Some(first) = first.filter(|f| Some(f) != focus.as_ref()) else {
            return Pass::Second;
        };
        crate::testlog::event!("key-handed-back", { "key": event.keyval().name().map(|n| n.to_string()), "release": seen.release });
        first.event(event);
        Pass::HandedBack
    }

    fn remember(keys: &Rc<Keys>, focus: Option<gtk::Widget>, seen: mako::ui::KeySeen) {
        let Some(view) = focus.filter(|f| keys.hand_back && f.is::<webkit2gtk::WebView>()) else { return };
        let id = view.as_ptr() as usize;
        if !keys.views.borrow().contains_key(&id) {
            keys.views.borrow_mut().insert(id, view.downgrade());
            let gone = Rc::downgrade(keys);
            view.connect_destroy(move |_| {
                if let Some(keys) = gone.upgrade() {
                    let waiting = keys.sent.borrow().waiting(&id);
                    crate::testlog::event!("key-view-ended", { "waiting": waiting });
                    keys.sent.borrow_mut().ended(&id);
                    keys.views.borrow_mut().remove(&id);
                }
            });
        }
        keys.sent.borrow_mut().sent(id, seen);
    }
}
```

`chord_of` is the chord of the key GTK reports: the named keys the
commands use (X reports Shift+Tab as `ISO_Left_Tab`, which is Tab with
Shift here; the keypad's Page Up and Page Down, without Num Lock, are
those keys), or the key's character, with the modifiers (`mods_of`):
Ctrl, Shift, Alt (GDK's Mod1) and Super (GDK's Super, or Mod4, where X
puts it), and none of the others (Num Lock, Caps Lock, the pointer's
buttons), which don't change what a key is. A key that types nothing the
commands name (a modifier alone, a function key) is none.

The character is chosen so the keys work on every layout (review rounds
2 and 3):

- an ASCII character the layout gives (a Latin letter, in its lower
  case, a digit, punctuation) is that character, by its keysym, wherever
  its key is, as GTK's own accelerators match: Dvorak's T is T, and
  Dvorak's `,`, at the US W, is `,`, never Close row; Shift+`[` is `{`
  with Shift, which no command uses;
- a character that isn't ASCII (a Cyrillic or Greek letter) is the one
  at its key's place on a US keyboard without Shift, by its hardware
  keycode (`us_key`), so Ctrl and the key where T is are New row on a
  Cyrillic layout. Chromium's X11 key conversion falls back to the US
  layout in a like way when a keysym gives no ASCII character; that is
  from memory of its code, not checked here;
- a non-ASCII character with no US place known here keeps itself;
- the key left of 1 (`BACKTICK_KEYCODE`, the US `` ` ``) is `` ` `` by
  its place whatever it types, Shift or not, since Open Terminal's
  Ctrl+Shift+`` ` `` (`ui.md`, "Keys") is a key by its place, as D166
  maps commands by physical key: with Shift it types `~` on a US
  layout, `¬` on a UK one, `°` on a German one and `|` on an Italian
  one, and no command is any of those.

```rust
fn chord_of(keyval: gdk::keys::Key, keycode: u16, state: gdk::ModifierType) -> Option<Chord> {
    use gdk::keys::constants as k;
    let key = if keyval == k::Tab || keyval == k::ISO_Left_Tab || keyval == k::KP_Tab {
        Key::Tab
    } else if keyval == k::Escape {
        Key::Escape
    } else if keyval == k::Left || keyval == k::KP_Left {
        Key::Left
    } else if keyval == k::Right || keyval == k::KP_Right {
        Key::Right
    } else if keyval == k::Home || keyval == k::KP_Home {
        Key::Home
    } else if keyval == k::Page_Up || keyval == k::KP_Page_Up {
        Key::PageUp
    } else if keyval == k::Page_Down || keyval == k::KP_Page_Down {
        Key::PageDown
    } else if keycode == BACKTICK_KEYCODE {
        Key::Char('`')
    } else {
        let typed = keyval.to_lower().to_unicode().filter(|c| !c.is_control() && !c.is_whitespace())?;
        Key::Char(if typed.is_ascii() { typed } else { us_key(keycode).unwrap_or(typed) })
    };
    Some(Chord { key, mods: mods_of(state) })
}
```

`us_key` is the character a key types on a US keyboard without Shift, by
its X keycode (the Linux evdev code plus 8), for the letters, the digits
and the punctuation keys of the main block.

```rust
const BACKTICK_KEYCODE: u16 = 49;

fn us_key(keycode: u16) -> Option<char> {
    const ROWS: [(u16, &str); 4] = [(10, "1234567890-="), (24, "qwertyuiop[]"), (38, "asdfghjkl;'`"), (52, "zxcvbnm,./")];
    if keycode == 51 {
        return Some('\\');
    }
    ROWS.iter().find_map(|&(first, keys)| keycode.checked_sub(first).and_then(|i| keys.chars().nth(usize::from(i))))
}
```

`mods_of` is the four modifiers the commands use.

```rust
fn mods_of(state: gdk::ModifierType) -> Mods {
    use gdk::ModifierType as M;
    Mods {
        ctrl: state.contains(M::CONTROL_MASK),
        shift: state.contains(M::SHIFT_MASK),
        alt: state.contains(M::MOD1_MASK),
        command: state.intersects(M::SUPER_MASK | M::MOD4_MASK),
    }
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
time the pointer moves over the view, and for a refused drop; `on_over`
for every motion a view given `takes` is told it may copy, so the tests
can tell a drag has reached the view before they release it (GTK sends a
view a drag's motions late under load, and a release drops where the last
one sent was: B45, T19).

A view given `takes` (the launcher, D118, D143; the bar, M5 T12; a
terminal, D221) takes a drop from outside itself, here, natively, and still never shows it to its page: a drag
offering addresses (`text/uri-list`: files, folders and links) or text is
told at every motion that it may copy, so the cursor shows the drop would
be taken, and its drop asks the source for its data here, as addresses if
it offers them and otherwise as text, and says which (`Carried::text`). These views take a file as anything
else with an address (on the bar M5 Q10, the Human, which ended Q18's
refusal of a file at motion), so nothing in the data changes the answer
at motion, and the motion never asks for it; only `takes`, at the drop,
can still refuse what came (a terminal, a drop of only white space). GTK delivers the data in
`drag-data-received`, which this handler takes only for the drop it asked
for, by its drag, and then ends, so WebKit's own handler, which would pass
the data to the page, never runs; nothing else of WebKit's asks for data
from outside, since its motion handler never runs. Data that comes for any
other drag (a drop whose data never came, replaced by a newer drop's
request) is left to WebKit's handler. GTK can deliver the data inside the
request itself (a drag from one of our own views, in this process), so no
borrow of this state is held across a request. `takes` is given the
addresses, in the source's order, or the text as one item, and whether
the drag started in one of the browser's own views (GTK names its source
widget only then; D147). The source is told the drop succeeded if it
carried anything and `takes` took it. Checking the rest is main's. A drag
offering neither is refused as on any trusted view.

Such a view is told when a drag it would take is over it (`Takes::over`,
W4): `true` at the first motion it is told it may copy, and `false` when
that drag leaves it (`drag-leave`), which GTK also emits just before the
drop, so a drop ends it too. The leave handler returns nothing, so WebKit's
own still runs; WebKit saw no motion of the drag, so it has nothing to end.

```rust
pub fn guard_drags(
    view: &WebView,
    on_refused: impl Fn() + 'static,
    on_over: impl Fn() + 'static,
    takes: Option<super::Takes>,
) {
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
    // The drag whose drop asked for data, at most one.
    let asked: Rc<RefCell<Option<gdk::DragContext>>> = Rc::default();
    // Whether a drag it would take is over the view now, told to `over`.
    let hovering = Rc::new(Cell::new(false));
    let hover: Option<Rc<dyn Fn(bool)>> = takes.as_ref().map(|t| t.over.clone());
    let (is_foreign, refused, takes_target) = (foreign.clone(), on_refused.clone(), target.clone());
    let (entered, enter) = (hovering.clone(), hover.clone());
    webview.connect_drag_motion(move |w, ctx, _, _, time| {
        if !is_foreign(ctx) {
            return false;
        }
        if takes_target(w, ctx).is_some() {
            on_over();
            if let Some(enter) = enter.as_ref().filter(|_| !entered.replace(true)) {
                enter(true);
            }
            ctx.drag_status(gdk::DragAction::COPY, time);
        } else {
            refused();
            ctx.drag_status(gdk::DragAction::empty(), time);
        }
        true
    });
    let asking = asked.clone();
    webview.connect_drag_drop(move |w, ctx, _, _, time| {
        if !foreign(ctx) {
            return false;
        }
        match target(w, ctx) {
            Some(t) => {
                asking.replace(Some(ctx.clone()));
                w.drag_get_data(ctx, &t, time);
            }
            None => {
                on_refused();
                ctx.drag_finish(false, false, time);
            }
        }
        true
    });
    if let Some(hover) = hover {
        webview.connect_drag_leave(move |_, _, _| {
            if hovering.replace(false) {
                hover(false);
            }
        });
    }
    let Some(takes) = takes.map(|t| t.take) else { return };
    webview.connect_drag_data_received(move |w, ctx, _, _, data, _, time| {
        let ours = asked.borrow().as_ref() == Some(ctx);
        if !ours {
            return;
        }
        asked.replace(None);
        w.stop_signal_emission_by_name("drag-data-received");
        let uris: Vec<String> = data.uris().iter().map(|u| u.to_string()).collect();
        let text = uris.is_empty();
        let items = if text { data.text().map(|t| vec![t.to_string()]).unwrap_or_default() } else { uris };
        let from_view = ctx.drag_get_source_widget().is_some();
        let taken = !items.is_empty() && takes(super::Carried { items, text, from_view });
        ctx.drag_finish(taken, false, time);
    });
}
```

## The primary selection

`read_selection` reads the primary selection, what a middle-click pastes
(D222), and hands what it holds to `done` when GTK has it: first as
`UTF8_STRING`, whose bytes are the text if they are UTF-8 and otherwise
`NotText`; if the owner offers no `UTF8_STRING` (an older program's
`STRING` only), as any text GTK can convert; nothing if there is no
selection, or none GTK can read as text.

```rust
pub fn read_selection(done: impl FnOnce(Option<mako::viewer::Selection>) + 'static) {
    use mako::viewer::Selection;
    let primary = gtk::Clipboard::get(&gdk::SELECTION_PRIMARY);
    primary.clone().request_contents(&gdk::Atom::intern("UTF8_STRING"), move |_, data| {
        if data.length() >= 0 {
            let bytes = data.data();
            return done(match String::from_utf8(bytes) {
                Ok(text) => Some(Selection::Text(text)),
                Err(_) => Some(Selection::NotText),
            });
        }
        primary.request_text(move |_, text| done(text.map(|t| Selection::Text(t.to_string()))));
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
fn watch_drops(view: &WebView, nav: Rc<RefCell<mako::ui::ViewNavigator>>) {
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

## Taking drops on the launcher, the bar and the terminals

`take_drops` is how a view given `takes` (the launcher, the bar, a terminal) is built: on Linux with no
drag-and-drop handler of wry's. The guard above takes its drops, and
wry's handler would only get in the way: it keeps the paths of any
`text/uri-list` the view receives, the guard's own request included, and
at the view's next drop it finishes that drop itself with those old paths,
before the guard's handler can run.

```rust
pub fn take_drops<'a>(builder: WebViewBuilder<'a>, _takes: &super::Takes) -> WebViewBuilder<'a> {
    builder
}
```

`LOADS_FOLDERS` says whether the engine shows a folder's `file:` address:
WebKitGTK shows its listing, so a folder dropped on the launcher or the
bar, or typed as a `file:` address, opens (`ui::refuses_folder`; M5 Q26).

```rust
pub const LOADS_FOLDERS: bool = true;
```

`behind_in_folder` says whether a local page's link opened behind to a
file that is neither Markdown nor a table must lie in the page's folder
or below (`wrapper/mod.md`, `judge`). Not on Linux: WebKitGTK follows a
click on such a link out of the folder in place, so behind opens it
too, as a click would (the known bug of the Human's ruling of 2026-12-05
06:22, left as it is for now). A test-hooks build with
`MAKO_TEST_BEHIND_IN_FOLDER` set takes macOS's rule, so the tests can
run on Linux the judging, the lane's note and its check at load that
macOS relies on.

```rust
pub fn behind_in_folder() -> bool {
    #[cfg(feature = "test-hooks")]
    if std::env::var_os("MAKO_TEST_BEHIND_IN_FOLDER").is_some() {
        return true;
    }
    false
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

The block lists' rules (D102, D103) are two more filters, the blocking
list and the hiding list of one set (T21 part C), compiled by a helper
process into a store in the data folder (D137), and loaded from there by
the browser. Each content view has its own user content manager (wry
builds one per view), and `main.rs` adds the lists' filters to it as
the view is made, while blocking takes its safer form (by default,
while untrusted: D154; `main.md`, `Maker::blocking`), alongside the
guard's, which every content view always has. A newer set of the lists
is swapped into every living view that blocks, added before the older set
is taken off; the guard's filter is never taken off. WebKit applies each
filter on its own: a request is blocked if any filter blocks it, and an
exception (`ignore-previous-rules`) in one filter never undoes another's
rules: one of the lists never undoes the guard, and the hiding list's
never undo the blocking list's.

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
had closed followed the closed opener's last rules. So `main.rs` gives
such a page its opener's store, and keeps it while the page lives, on
both systems (WR-P2); a filter added to a closed opener's manager reaches the
pages it governs (the `blocklists-orphan-popups` scenario). `rule_store`
is a view's own manager, as a store. `add_to` and `remove_from` add a
filter to a store and take it off: `main.rs` takes an older set of the
lists off once a newer one has been added (D154). WebKit removes a filter
by its identifier, and each list of each set has its own (`main.md`,
`list_id`), so the newer set, added first, stays.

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

`forget_content_rules` removes one compiled list from the store: each the
store holds that isn't part of the set in force, once a set goes in force
(`main.md`, "Putting a set in force"), and the local-network guard's list
from before the name, at launch (`main.md`, "Starting the browser").
Nothing waits for it: its callback only releases what the removal held. A
filter already loaded stays as it is, since WebKit maps the file and the
mapping outlives the file's name.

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

`content_rule_identifiers` asks the store which lists it holds, and calls
`done` with their identifiers from the event loop's own GLib main context
once WebKit answers (`webkit_user_content_filter_store_fetch_identifiers`),
or at once with none if the folder's path can't be handed to WebKit. An
answer WebKit gives as nothing is no identifiers, so nothing is removed for
it. The callback releases the store this made.

```rust
pub fn content_rule_identifiers(store_dir: &Path, done: impl FnOnce(Vec<String>) + 'static) {
    let Ok(path) = CString::new(store_dir.to_string_lossy().as_bytes()) else {
        return done(vec![]);
    };
    let done: Box<Box<dyn FnOnce(Vec<String>)>> = Box::new(Box::new(done));
    unsafe {
        let store = webkit2gtk_sys::webkit_user_content_filter_store_new(path.as_ptr());
        webkit2gtk_sys::webkit_user_content_filter_store_fetch_identifiers(
            store,
            ptr::null_mut(),
            Some(on_identifiers),
            Box::into_raw(done) as *mut c_void,
        );
    }
}
```

```rust
unsafe extern "C" fn on_identifiers(
    source: *mut gtk::glib::gobject_ffi::GObject,
    result: *mut gio::ffi::GAsyncResult,
    user_data: *mut c_void,
) {
    let done = Box::from_raw(user_data as *mut Box<dyn FnOnce(Vec<String>)>);
    let store = source as *mut webkit2gtk_sys::WebKitUserContentFilterStore;
    let list = webkit2gtk_sys::webkit_user_content_filter_store_fetch_identifiers_finish(store, result);
    let mut identifiers = vec![];
    if !list.is_null() {
        let mut at = list;
        while !(*at).is_null() {
            identifiers.push(std::ffi::CStr::from_ptr(*at).to_string_lossy().into_owned());
            at = at.add(1);
        }
        glib::ffi::g_strfreev(list);
    }
    glib::gobject_ffi::g_object_unref(source);
    done(identifiers);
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
view (a flip, or a change of a Trust setting that alters what a view
takes, ends every web page), and a newer set of lists is swapped into
every living view that blocks, whatever page it shows (D154). That this reaches a page woken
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

## The Markdown viewer's switches

`no_scripts` turns JavaScript off in the Markdown viewer's view
(`wrapper/mod.md`, "The Markdown viewer") before it loads anything: both
of WebKitGTK's switches, `enable-javascript`, which runs no script at
all, the browser's own included, and `enable-javascript-markup`, which
stops the page's `script` elements, event handlers and `javascript:`
addresses even if the first were turned on again. Seen in the
`markdown-viewer` scenario: with the page served with no policy at all,
its script and its `onerror` handler didn't run. With both switches left
on by hand (one-off runs, 2026-12-01), they ran with no policy, and
didn't with the policy: each of the two holds on its own here. The view's settings are
its own: wry gives a view built with no related view a settings object
of its own (`build_content`, above), so no other view's switches change.

```rust
pub fn no_scripts(view: &WebView) {
    use webkit2gtk::SettingsExt;
    if let Some(settings) = WebViewExt::settings(&view.webview()) {
        settings.set_enable_javascript(false);
        settings.set_enable_javascript_markup(false);
    }
}
```

`respond_from_thread` hands the Markdown viewer's answer, made on a
thread of its own, to the engine. wry's asynchronous responder already
hands it to GLib's main context, where WebKitGTK takes it
(`MainContext::invoke`, in its `webkitgtk/web_context.rs`), so this only
calls it.

```rust
pub fn respond_from_thread(responder: wry::RequestAsyncResponder, response: wry::http::Response<std::borrow::Cow<'static, [u8]>>) {
    responder.respond(response);
}
```

## The Develop menu's tools

The Develop menu's inspector items act on web pages only, never on one
of the browser's own views (D220, D293, D294). WebKitGTK's inspector is
part of a view only while its settings' `enable-developer-extras` is on:
then `webkit_web_inspector_show` opens it, and WebKit's right-click menu
gains Inspect Element. wry turns the setting on only with its developer
tools, which every view of ours is built without (`with_devtools(false)`,
`tests/no_devtools.rs`), so every view starts with it off.
`set_developer_extras` switches it on a content view, the only kind main
calls it for (`main.md`, "The Develop menu"; `tests/devtools_pages_only.rs`
holds the call to the content views' code): on every content view as
Show Develop menu turns on, and off again as it turns off, and on each
content view made while it is on, a new page's too, whose settings are
its own (above, "Building a content view"). Inspect Element is then in a
web page's right-click menu while Develop is on, and in no other view's.

`show_inspector` opens the view's inspector, where WebKit opens it: the
first time attached to the view, inside it (`attach`; seen in the
`inspector` scenario), or in a window of its own once the user has
detached it (`open-window`). WebKitGTK can't open the inspector
at a chosen tab (D294), so Show JavaScript Console opens it as it is, as
Show Web Inspector does (`console` is unused here). It is logged as
`inspector-shown`, with whether the inspector then has its page
(`frontend`: `web_view`, which WebKit makes as it opens) and whether it
is attached.

`watch_inspector` logs the inspector opening, attached or in its window
(`attach`, `open-window`: `inspector-opened`, with which), and being
brought to the front (`bring-to-front`, `inspector-front`) and closed
(`closed`, `inspector-closed`), whoever asked: so a test can count the opens that a key makes. Each handler
answers `false`, leaving WebKit to do as it does. Ctrl+Shift+I is Show
Web Inspector's key (`ui.md`), which the browser reads after the page
(`keys_after_page`); with developer extras on, it opened the inspector
once, by the browser's command, and WebKit did nothing more with it
(the `inspector` scenario), so the key acts once.

```rust
pub fn set_developer_extras(view: &WebView, on: bool) {
    use webkit2gtk::SettingsExt;
    if let Some(settings) = WebViewExt::settings(&view.webview()) {
        settings.set_enable_developer_extras(on);
    }
}

pub fn show_inspector(view: &WebView, _console: bool) {
    use webkit2gtk::WebInspectorExt;
    let Some(inspector) = view.webview().inspector() else { return };
    inspector.show();
    crate::testlog::event!("inspector-shown", { "frontend": inspector.web_view().is_some(), "attached": inspector.is_attached() });
}

fn watch_inspector(view: &WebView) {
    use webkit2gtk::WebInspectorExt;
    let Some(inspector) = view.webview().inspector() else { return };
    inspector.connect_attach(|_| {
        crate::testlog::event!("inspector-opened", { "how": "attached" });
        false
    });
    inspector.connect_open_window(|_| {
        crate::testlog::event!("inspector-opened", { "how": "window" });
        false
    });
    inspector.connect_bring_to_front(|_| {
        crate::testlog::event!("inspector-front", {});
        false
    });
    inspector.connect_closed(|_| crate::testlog::event!("inspector-closed", {}));
}
```

In a test-hooks build, `developer_extras` reads the setting back, for
any view, so a test can see that none of the browser's own views has it.

```rust
#[cfg(feature = "test-hooks")]
pub fn developer_extras(view: &WebView) -> bool {
    use webkit2gtk::SettingsExt;
    WebViewExt::settings(&view.webview()).is_some_and(|s| s.enables_developer_extras())
}
```

`page_source` hands `done` the bytes of the page's main resource as
WebKit received them (`webkit_web_view_get_main_resource`, then
`webkit_web_resource_get_data`, which answers on the main thread once
the data is had), for Show Page Source (D294): the document as the
server sent it, not the page as its scripts have changed it. A resource
whose response says it is over `max` bytes isn't read at all
(`TooLarge`); one with no length said is read by WebKit, and refused if
it is over `max`, before it is copied anywhere else. A view with no main
resource, or whose data can't be had, gives `None`.

```rust
pub fn page_source(view: &WebView, max: u64, done: impl FnOnce(Result<Vec<u8>, mako::ui::SourceMissing>) + 'static) {
    use mako::ui::SourceMissing;
    use webkit2gtk::WebResourceExt;
    let Some(resource) = view.webview().main_resource() else { return done(Err(SourceMissing::None)) };
    if resource.response().is_some_and(|r| r.content_length() > max) {
        return done(Err(SourceMissing::TooLarge));
    }
    WebResourceExt::data(&resource, None::<&gio::Cancellable>, move |data| {
        done(match data {
            Ok(bytes) if bytes.len() as u64 > max => Err(SourceMissing::TooLarge),
            Ok(bytes) => Ok(bytes),
            Err(_) => Err(SourceMissing::None),
        })
    })
}
```

### Caches

Empty Caches (D295) clears the caches of every store: the saved store's
by `SavedContext::clear` (under "The saved store", as Clear Browsing
Data… clears it), and each view's own by `clear_view_caches`, the disk
and memory caches of the view's context's website-data manager, as
`clear` names them. An untrusted page's context is its own, made by wry
for the view (incognito, D46), and its cache is in memory only; so is a
Markdown view's; a trusted page's context is the saved store's, cleared
twice over, which costs nothing. A view whose context or manager can't
be had calls `done` with the error.

A known limit, WebKit's: the saved store's disk cache keeps what WebKit
has written of it when the clear runs. WebKit writes a resource to that
cache some time after it was loaded, and a write still queued when the
clear answers lands after it, so that resource is served from the cache
again. Seen in the `caches` scenario under load (four runs at once):
with the clear asked for at once after the loads, the trusted page's
next load came from the cache in each; with the scenario waiting for
WebKit's record of the resource to be on disk first, the clear removed
it, and the next load asked the server. The scenario waits so, and so
checks only what was written; a clear right after a load may miss that
load's resources. Untrusted stores, in memory only, showed no such gap.

Disable Caches (D295) is WebKitGTK's cache model
(`webkit_web_context_set_cache_model`): `DocumentViewer`, which WebKitGTK
documents as disabling the cache completely, while caches are off, and
`WebBrowser`, WebKitGTK's default, otherwise. The model is one setting
for the whole process, not each context's, whatever context it is set
through: WebKitGTK's documentation says "all web views follow the cache
model", and a probe (2026-12-25) set it through one page's context and
read it back from a context made afterwards for another page, which had
it. So `set_caches_disabled` sets it once, through the default context
(`webkit_web_context_get_default`), and every view follows, those made
later included, the browser's own views too: they load only the
browser's own pages, from its own schemes, so they lose nothing that
matters. `DocumentViewer` also turns off WebKit's back and forward page
cache, so while caches are off Back and Forward load a page again rather
than waking it (from WebKit's documentation of the model; unchecked
here). That `DocumentViewer` keeps the network's disk cache from serving
a page's resources, and not only the memory cache, is seen in the
`caches` scenario: with caches off, every load asked the server again,
trusted and untrusted, a page made while caches were off included.
`CAN_DISABLE_CACHES` says the platform can do it.

```rust
pub const CAN_DISABLE_CACHES: bool = true;

pub fn clear_view_caches(view: &WebView, done: impl FnOnce(Result<(), String>) + Send + 'static) {
    use webkit2gtk::{WebsiteDataManagerExtManual, WebsiteDataTypes};
    let caches = WebsiteDataTypes::DISK_CACHE.union(WebsiteDataTypes::MEMORY_CACHE);
    match view.webview().context().and_then(|c| c.website_data_manager()) {
        Some(manager) => manager.clear(caches, glib::TimeSpan(0), None::<&gio::Cancellable>, move |r| done(r.map_err(|e| e.to_string()))),
        None => done(Err("the view's store has no website-data manager".to_string())),
    }
}

pub fn set_caches_disabled(off: bool) {
    let model = if off { webkit2gtk::CacheModel::DocumentViewer } else { webkit2gtk::CacheModel::WebBrowser };
    if let Some(context) = webkit2gtk::WebContext::default() {
        context.set_cache_model(model);
    }
}
```

### The user agent

`set_user_agent` sets the view's WebKitSettings `user-agent`, for the
Develop menu's User Agent (D295): a string of `viewer::agent_string`, or
`None` for Default, which WebKitGTK takes as its own user agent again.
The view's settings are its own (above, "Building a content view"), so
only that page changes; main reloads it. Both the requests' header and
the page's `navigator.userAgent` follow the setting (the `user-agent`
scenario).

```rust
pub fn set_user_agent(view: &WebView, agent: Option<&str>) {
    use webkit2gtk::SettingsExt;
    if let Some(settings) = WebViewExt::settings(&view.webview()) {
        settings.set_user_agent(agent);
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
the focus: a page out of sight, or another page of its row, can't take the
whole window from the one the user is looking at. WebKit grants a request
made within about a second and a half of a click or key in the page, so
without this a page could ask just after the user moved on.

WebKit's `enable-fullscreen` setting stays on (its default) for every
view, so a page always sees full screen as supported
(`document.fullscreenEnabled`), whichever page had the focus as it read
it: a page that reads it once, as it loads (as YouTube's player seems to:
inferred, unchecked), and is told no never offers full screen. The
browser refuses a page that isn't the shown, focused page when it asks
(`watch_full_screen`, below), by taking it straight out: the page sees
full screen begin and end. WebKitGTK 2.52.6 has no public way to refuse
before the page is in: `enter-fullscreen` is emitted after the page is
full screen. The `fullscreen-focus` integration scenario checks that a
page asking without the focus ends out of full screen, that its refusal
is logged once and nothing of it is reported, that the main window never
goes full screen, and that a page loaded without the focus goes full
screen once it has it.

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

The handler here asks `allow`, which `main.rs` answers from what is
on screen; WebKit emits `enter-fullscreen` once per request, so `allow` is
asked, and a refusal logged, once. Returning `true` doesn't refuse the
page (WebKit has already let it in; it only keeps the window as it is), so
a request `allow` turns down here is taken out again at once
(`exit_full_screen`, below) and not reported: the view stays where it is
in the main window, and nothing of the browser's changes (WebKit then
emits `leave-fullscreen` for it, which isn't reported either). An allowed one is
reported as `Entered`; leaving it is reported as `Left`. Both return `false`, so WebKit's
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
        let active = Rc::new(std::cell::Cell::new(false));
        let entered = active.clone();
        webview.connect_enter_fullscreen(move |webview| {
            if !allow() {
                exit_full_screen(webview);
                return true;
            }
            entered.set(true);
            on_enter(FullScreen::Entered);
            false
        });
        webview.connect_leave_fullscreen(move |_| {
            if active.replace(false) {
                on(FullScreen::Left);
            }
            false
        });
    }
}
```

A page leaves full screen when its document is asked to, by a script in a
world of the browser's own, `mako-full-screen`, whose
`document.exitFullscreen` a page's script can't replace. With nothing
full screen, `exitFullscreen()` rejects, which the script's `catch` takes.
It is run with
`evaluate_javascript` (WebKitGTK 2.40), which replaced the deprecated
`run_javascript_in_world`.

`leave_full_screen` takes a page out of full screen the same way, for
`main.rs`: before it asks about unsaved edits over another page, which
the full-screen page would hide (W5 task 12's review).

```rust
fn exit_full_screen(view: &webkit2gtk::WebView) {
    let exit = "void document.exitFullscreen().catch(() => {})";
    view.evaluate_javascript(exit, Some("mako-full-screen"), None, None::<&gio::Cancellable>, |_| {});
}

pub fn leave_full_screen(view: &WebView) {
    exit_full_screen(&view.webview());
}
```

## A view's background

The outline's grey is chosen from the background of the view it outlines
(`ui.md`, "The active viewer's outline"). `read_background` asks the
view's page for it, with a script (`BACKGROUND`) in a world of the
browser's own, `mako-background`, whose `getComputedStyle`, canvas and
`matchMedia` a page's script can't replace:

- the root element's background colour, as the canvas takes it, else the
  body's, painted to a one-pixel canvas and read back, so a colour
  written in any space the engine knows (`oklch()`, `lab()`, `color()`)
  comes back as sRGB, with its alpha; a colour the canvas doesn't take
  leaves the pixel transparent;
- whether the page asks for a dark scheme: its root's computed
  `color-scheme`, or, where that is `normal` (the page's style sets none),
  its `<meta name="color-scheme">`, holds `dark`, and either not `light`
  or the system prefers dark. What WebKitGTK paints under such a page
  with no background of its own is `ui::DARK_CANVAS`, #1e1e1e: read from
  the screen under Xvfb (dimming prints it; T1 round 4, the meta tag
  alone: (30, 30, 30)). Not checked for a page whose style alone sets
  the scheme.

`ui::page_background` lays that colour over the view's own background
(WebKitGTK's `background-color`, white for a web view), or over the
engine's dark ground for a dark-scheme page, and `then` is given the
result; with no answer, the view's own background.

The page's answer can change while it stays loaded. The one change
caught is the system's light or dark preference: the script listens for
`prefers-color-scheme` changing (once per document, in its world) and
then posts to a handler of the browser's in that world
(`makoBackground`), which reads the background again and gives it to the
last `then` given for that view (`READERS`, forgotten with the view).
Not caught: a page changing its own background later (a single-page app
switching its theme by script or class, an animation), which is read
again only at the next load.

```rust
const BACKGROUND_WORLD: &str = "mako-background";
const BACKGROUND_HANDLER: &str = "makoBackground";

const BACKGROUND: &str = "(() => { \
    if (!window.makoWatching) { window.makoWatching = true; \
      matchMedia('(prefers-color-scheme: dark)').addEventListener('change', \
        () => window.webkit.messageHandlers.makoBackground.postMessage('')); } \
    const root = document.documentElement; \
    const style = root ? getComputedStyle(root).colorScheme || '' : ''; \
    const meta = document.querySelector('meta[name=\"color-scheme\"]'); \
    const scheme = style && style !== 'normal' ? style : (meta ? meta.content || '' : ''); \
    const dark = /\\bdark\\b/.test(scheme) \
      && (!/\\blight\\b/.test(scheme) || matchMedia('(prefers-color-scheme: dark)').matches); \
    const canvas = document.createElement('canvas'); canvas.width = canvas.height = 1; \
    const g = canvas.getContext('2d', { willReadFrequently: true }); \
    for (const el of [root, document.body]) { \
      if (!el) continue; \
      g.clearRect(0, 0, 1, 1); g.fillStyle = 'rgba(0, 0, 0, 0)'; \
      g.fillStyle = getComputedStyle(el).backgroundColor; g.fillRect(0, 0, 1, 1); \
      const p = g.getImageData(0, 0, 1, 1).data; \
      if (p[3] > 0) return JSON.stringify({ rgba: [p[0], p[1], p[2], p[3]], dark }); } \
    return JSON.stringify({ rgba: null, dark }); })()";

type Reader = Rc<dyn Fn([u8; 3])>;

thread_local! {
    static READERS: RefCell<HashMap<usize, Reader>> = RefCell::default();
}

#[derive(serde::Deserialize)]
struct Answer {
    rgba: Option<[u8; 4]>,
    dark: bool,
}

pub fn read_background(view: &WebView, then: impl Fn([u8; 3]) + 'static) {
    let webview = view.webview();
    let key = webview.as_ptr() as usize;
    let first = READERS.with(|r| r.borrow_mut().insert(key, Rc::new(then)).is_none());
    if first {
        watch_scheme(&webview, key);
    }
    ask_background(&webview, key);
}

fn ask_background(webview: &webkit2gtk::WebView, key: usize) {
    use javascriptcore::ValueExt;
    let c = webview.background_color();
    let own = [c.red(), c.green(), c.blue()].map(|v| (v * 255.0).round().clamp(0.0, 255.0) as u8);
    webview.evaluate_javascript(BACKGROUND, Some(BACKGROUND_WORLD), None, None::<&gio::Cancellable>, move |answer| {
        let answer = answer.ok().and_then(|v| serde_json::from_str::<Answer>(&v.to_str()).ok());
        let rgb = answer.map_or(own, |a| mako::ui::page_background(a.rgba, a.dark, own));
        if let Some(then) = READERS.with(|r| r.borrow().get(&key).cloned()) {
            then(rgb);
        }
    });
}

fn watch_scheme(webview: &webkit2gtk::WebView, key: usize) {
    use webkit2gtk::UserContentManagerExt;
    if let Some(manager) = webview.user_content_manager() {
        manager.register_script_message_handler_in_world(BACKGROUND_HANDLER, BACKGROUND_WORLD);
        let weak = webview.downgrade();
        manager.connect_script_message_received(Some(BACKGROUND_HANDLER), move |_, _| {
            if let Some(w) = weak.upgrade() {
                ask_background(&w, key);
            }
        });
    }
    webview.connect_destroy(move |_| {
        READERS.with(|r| r.borrow_mut().remove(&key));
    });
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

`read_title` reads the title of the document a view shows now,
`document.title`, in a script world of the browser's own (`TITLE_WORLD`),
so the page's script can't change what it reads, and gives it to `then`
when the engine answers; a read that fails (the view gone, or the page
replaced mid-read) gives nothing. Unlike the engine's title property,
which follows its title reports and can lag the page, this is the
document's own: the `<title>` the parser read, or the page's script set.

```rust
pub fn read_title(view: &WebView, then: impl Fn(String) + 'static) {
    use javascriptcore::ValueExt;
    view.webview().evaluate_javascript("document.title", Some(TITLE_WORLD), None, None::<&gio::Cancellable>, move |answer| {
        if let Ok(value) = answer {
            then(value.to_str().to_string());
        }
    });
}

const TITLE_WORLD: &str = "mako-title";
```

## No page icons

Mako shows no page icons and fetches none (D170, reopened: the Human
chose none, 2026-12-19). WebKitGTK fetches a page's icon only into a
context's favicon database, which it has only once it is given a folder
for it, and no context here is given one. So no icon is asked for and
none is written, trusted or not: the `no-page-icons` scenario checks
that no icon request reaches the server and no icon file is on disk.
The icons earlier versions kept in the saved store's folder are deleted
at launch and by Clear history (`wrapper/mod.md`,
`SavedStore::forget_old_icons`).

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
    builder.with_download_started_handler(|_url, path: &mut PathBuf| super::in_downloads_folder(path, None))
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

`watch` follows a content view's downloads: each untrusted view has a
WebKit context of its own (it is incognito, D46), but a new page, which
shares its opener's ("Building a content view"), and the context
announces every download it starts, from the page or from an address
loaded in it. `watch_context` follows a context's, given the context:
the saved store's, which every trusted view shares, is followed so, once
("The saved store").

```rust
impl Downloads {
    pub fn new(report: impl Fn(u64, DownloadEvent) + 'static) -> Downloads {
        let (running, cancelled) = (Rc::default(), Rc::default());
        Downloads { next: Rc::new(Cell::new(1)), running, cancelled, report: Rc::new(report) }
    }

    fn watch(&self, view: &WebView) {
        if let Some(context) = view.webview().context() {
            self.watch_context(&context);
        }
    }

    fn watch_context(&self, context: &webkit2gtk::WebContext) {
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
  below), and failed otherwise, with its reason when WebKitGTK's error is
  one the list says in words (`ui::DownloadFailure::from_webkitgtk`: the
  file couldn't be made or written, `WEBKIT_DOWNLOAD_ERROR_DESTINATION`).
  One that failed as it started never had its file made, so
  `created-destination` never came: the file it was to be is reported
  from the download's destination
  (`destination`, what wry set), so the list names what failed rather
  than showing it starting. wry 0.57.1 sets it as a plain path, where
  WebKitGTK documents a `file:` URI, so either is read (the
  `download-unwritable` scenario saw the path). In a test-hooks build each failure's
  error is logged (`download-failed`: its domain, its code when the
  domain is WebKitDownloadError's, the only one read here, and its
  message), for the `download-unwritable` scenario.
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

`number` takes the next number, for `follow`.

```rust
impl Downloads {
    fn number(&self) -> u64 {
        let id = self.next.get();
        self.next.set(id + 1);
        id
    }

    fn follow(&self, download: &webkit2gtk::Download) {
        let id = self.number();
        self.running.borrow_mut().insert(id, download.clone());
        (self.report)(id, DownloadEvent::Started);
        let (report, placed) = (self.report.clone(), Rc::new(Cell::new(false)));
        let placing = placed.clone();
        download.connect_created_destination(move |_, uri| {
            if let Some(path) = gio::File::for_uri(uri).path() {
                placing.set(true);
                report(id, DownloadEvent::Saving(path));
            }
        });
        let report = self.report.clone();
        download.connect_received_data(move |d, _| {
            report(id, DownloadEvent::Progress { received: d.received_data_length(), total: promised(d) });
        });
        let failed = Rc::new(Cell::new(false));
        let (report, failing, asked) = (self.report.clone(), failed.clone(), self.cancelled.clone());
        download.connect_failed(move |d, error| {
            failing.set(true);
            let domain = error.domain().as_str().to_string();
            let code = error.kind::<webkit2gtk::DownloadError>().map(glib::translate::IntoGlib::into_glib);
            crate::testlog::event!("download-failed", { "id": id, "domain": domain, "code": code, "message": error.message() });
            if asked.borrow_mut().remove(&id) {
                return report(id, DownloadEvent::State(DownloadState::Cancelled));
            }
            let Some(failure) = code.and_then(|code| DownloadFailure::from_webkitgtk(&domain, code)) else {
                return report(id, DownloadEvent::State(DownloadState::Failed));
            };
            if !placed.get() {
                let path = d.destination().and_then(|to| {
                    if to.starts_with('/') { Some(PathBuf::from(to.as_str())) } else { gio::File::for_uri(&to).path() }
                });
                if let Some(path) = path {
                    report(id, DownloadEvent::Saving(path));
                }
            }
            report(id, DownloadEvent::Failed(failure));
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

Linux has no privacy protection that refuses the browser a folder, as
macOS's does (`wrapper/macos.md`, "The folder's permission"), so no
notice offers the place to allow it, and
`open_files_and_folders_settings`, that notice's button, does nothing
here.

```rust
pub fn open_files_and_folders_settings() {}
```

## Dialogs

The browser draws a page's alert, confirm and prompt, its "leave this
page?" question (`beforeunload`), and the HTTP sign-in box itself, inside
the page's own view, as on macOS (D152): a box over the page, with the
page dimmed under it, made of GTK's standard widgets. (One thing differs:
a frame's dialog is headed with its page's host here, below.) WebKitGTK would draw
its own, but a host has no public way to take WebKit's box down
(`webkit_script_dialog_close` answers the page and leaves the box on
screen, and WebKit closes none when a navigation starts), so the
navigations the user starts couldn't end the page's dialogs (D159,
`end_page_dialogs` below). The Human chose one rule for both systems over
reaching WebKit's private widget (Q20, 2026-11-19, provisional).

WebKitGTK asks through two signals of the view: `script-dialog` for the
page's dialogs and `authenticate` for a sign-in. wry 0.57.1 connects
neither (read from its `webkitgtk/mod.rs`). The handlers here return
`true`, so WebKit's own handler, which would draw its box, doesn't run,
and keep WebKit's object for the dialog until it is answered: a
`ScriptDialog` held by a reference of its own (`webkit_script_dialog_ref`,
the documented way to answer later), and an `AuthenticationRequest`, a
GObject held like any other.

The box belongs to its view. It sits on a panel (`gtk::Layout`) that
covers exactly the view's rectangle in the container, above the view. A
`Layout` asks for no size of its own (it is a scrollable area), so the
`Fixed` gives it exactly the size it is set to, the view's, and its
window clips what it holds to that: a box larger than the page is cut off
at the page's edge, never drawn over the next page or the bar. `place`,
the one way a view is moved or sized, moves and sizes its panel with it,
so the box follows the view when the layout changes, and goes off the
window with it when its row isn't shown (`wrapper/mod.md`, D30), seen
again when the row is. The other rows, the other pages of its row, the bar
and the pane are not under the panel, and stay usable; only that page is
held.

Two other ways were weighed. A `gtk::Overlay` around the view would have
to take wry's view out of the `Fixed` it was built into and put it in the
overlay: wry places a view built into a `Fixed` in the `Fixed`'s
coordinates (its `set_bounds`), and `place` moves the view within its
`Fixed` parent, so both would have to change. A window of its own, without
decorations, over the view, is a new window on the display (the
`dialogs` scenario checks there is none), isn't clipped to the view, and
must be moved by hand with the browser's window. The panel needs neither:
it is a sibling of the view in the same `Fixed`, as the divider is.

The heading of a page's dialog is the host of the page committed in the
view, the page whose script asked or which holds the frame that did; for
a sign-in box, the host of the server that asked. A page with no host (a
`file:` page, `about:blank`) is named "This page".

The committed page is read at each commit (`load-changed`, `Committed`)
and kept (`Dialogs`' `page_host`), as WebKit's own box read the page's
committed address (`pageLoadState().url()`, `webkitWebViewScriptDialog`
in `WebKitWebViewGtk.cpp`). Not the view's current address (`uri`): it
is a navigation's destination from its start, and after a server's
redirect the redirect's destination, before anything commits, while the
page being left can still run its script and ask; a page on one site
could then ask under another's name.

A known limit, where macOS does more: WebKitGTK's public API doesn't say
which frame asked (its `ScriptDialog` carries the kind, the message and
the default text only, and the UI process has no public frame object),
so a dialog from a frame of another site is headed with the page's host,
as WebKit's own box named the page (on macOS, the frame's own host,
which WebKit gives there).

```rust
fn dialog_title(host: Option<&str>) -> String {
    host.filter(|h| !h.is_empty()).unwrap_or("This page").to_string()
}
```

`page_host` is the host of the view's address, read at a commit.

```rust
fn page_host(webview: &webkit2gtk::WebView) -> Option<String> {
    let uri = webview.uri()?;
    url::Url::parse(&uri).ok()?.host_str().map(str::to_string)
}
```

### What is asked, and the answer

`Reply` is WebKit's object for one dialog, which is answered through it,
and, for a sign-in, what its password is kept under (`SignInKey`, below);
or, for the browser's own question about unsaved edits (`ask_unsaved`,
below), what to call with its answer.

```rust
enum Reply {
    Script(webkit2gtk::ScriptDialog),
    SignIn(webkit2gtk::AuthenticationRequest, SignInKey),
    Unsaved(Box<dyn FnOnce(Unsaved)>),
}
```

`Pressed` is how a dialog was answered: OK (its default button, or
Return), Cancel (or Escape), or its third button, which only the
question about unsaved edits has (Discard).

```rust
#[derive(Clone, Copy, PartialEq)]
enum Pressed {
    Ok,
    Cancel,
    Other,
}
```

`give` answers it, once, with how it was answered and what was typed into
its fields, through WebKitGTK's calls for each kind (the fields count
only for OK; anything else is a cancel):

- an alert just goes on (`webkit_script_dialog_close`);
- a confirm, and the leave question, answer whether OK (Leave) was
  pressed (`webkit_script_dialog_confirm_set_confirmed`, then `close`);
  for the leave question true leaves the page, as WebKit's own Leave
  button answers;
- a prompt answers its field (`webkit_script_dialog_prompt_set_text`, then
  `close`), or, cancelled, nothing is set and the page gets `null`;
- a sign-in answers a credential made from its two fields
  (`webkit_authentication_request_authenticate`), which is also kept
  (`SignInKey::keep`), or, cancelled,
  no credential: the load goes on without one and the server's own 401
  page shows, as WebKit's own Cancel does (`WebKitAuthenticationDialog.cpp`);
- the question about unsaved edits calls its answer: Save As… for OK,
  Discard for the third button, Cancel for Cancel.

The `ScriptDialog` is released when the reply goes; WebKit holds no
reference of its own once its signal has returned. A sign-in's credential
has persistence ForSession: WebKit keeps it in memory, in the view's
site-data store, so the page's own requests don't each ask again. An
untrusted view's store is its own and goes with it (D46, D126); a
trusted view's is the saved store all trusted views share (D167, "The
saved store"), so WebKit's copy of a trusted sign-in reaches every
trusted page until quit, and a clear of cookies doesn't end it. The
browser keeps it too: a trusted one beyond the view, until quit or such
a clear; an untrusted one as long as the view's store (M5 T18, R1;
"Kept", below).

```rust
impl Reply {
    fn give(self, pressed: Pressed, typed: Vec<String>) {
        use webkit2gtk::ScriptDialogType;
        let typed = (pressed == Pressed::Ok).then_some(typed);
        match self {
            Reply::Script(dialog) => {
                match dialog.dialog_type() {
                    ScriptDialogType::Confirm | ScriptDialogType::BeforeUnloadConfirm => {
                        dialog.confirm_set_confirmed(typed.is_some())
                    }
                    ScriptDialogType::Prompt => {
                        if let Some(text) = typed.as_ref().and_then(|t| t.first()) {
                            dialog.prompt_set_text(text);
                        }
                    }
                    _ => {}
                }
                dialog.close();
            }
            Reply::SignIn(request, key) => {
                let credential = match typed.as_deref() {
                    Some([name, password]) => {
                        key.keep(name, password);
                        Some(webkit2gtk::Credential::new(
                            name,
                            password,
                            webkit2gtk::CredentialPersistence::ForSession,
                        ))
                    }
                    _ => None,
                };
                authenticate(&request, credential.as_ref());
            }
            Reply::Unsaved(answered) => answered(match pressed {
                Pressed::Ok => Unsaved::SaveAs,
                Pressed::Other => Unsaved::Discard,
                Pressed::Cancel => Unsaved::Cancel,
            }),
        }
    }
}
```

The `webkit2gtk` crate doesn't bind `webkit_authentication_request_authenticate`,
so it is called through `webkit2gtk-sys`. The credential, if any, is only
read during the call (WebKit copies it).

```rust
fn authenticate(request: &webkit2gtk::AuthenticationRequest, credential: Option<&webkit2gtk::Credential>) {
    let request = ToGlibPtr::<*mut webkit2gtk_sys::WebKitAuthenticationRequest>::to_glib_none(request).0;
    let credential = credential.map_or(ptr::null_mut(), |c| {
        ToGlibPtr::<*const webkit2gtk_sys::WebKitCredential>::to_glib_none(c).0 as *mut _
    });
    unsafe { webkit2gtk_sys::webkit_authentication_request_authenticate(request, credential) };
}
```

`FieldSpec` is one text field a dialog asks for: whether it hides what is
typed (a password), what it holds to begin with, and its placeholder.

```rust
struct FieldSpec {
    secure: bool,
    text: String,
    placeholder: Option<&'static str>,
}
```

`Asked` is one dialog: its kind (for the test log), heading, words,
fields, the titles of its buttons (an alert has OK only; only the
question about unsaved edits has a third, `other`), and its reply until
it is given.

```rust
struct Asked {
    kind: &'static str,
    heading: String,
    text: String,
    fields: Vec<FieldSpec>,
    ok: &'static str,
    cancel: Option<&'static str>,
    other: Option<&'static str>,
    reply: Option<Reply>,
}
```

Every reply is given exactly once. `answer` gives it and takes it out, so
it can't be given again; a dialog dropped unanswered gives it as
cancelled (`Drop`), which is how a dialog ended with its page or load is
answered (`end_dialogs`, below). `forget` takes the reply out without
giving it, for a dialog WebKit has answered itself: a sign-in it cancelled
(`withdraw`), or every dialog of a view being destroyed (WebKit closes its
script dialog as the view goes, and cancels a sign-in when its last
reference does, `WebKitWebView.cpp` and `WebKitAuthenticationRequest.cpp`).

```rust
impl Asked {
    fn answer(mut self, pressed: Pressed, typed: Vec<String>) {
        if let Some(reply) = self.reply.take() {
            reply.give(pressed, typed);
        }
    }

    fn forget(mut self) {
        self.reply = None;
    }

    fn is_request(&self, request: &webkit2gtk::AuthenticationRequest) -> bool {
        matches!(&self.reply, Some(Reply::SignIn(r, _)) if r == request)
    }
}
```

```rust
impl Drop for Asked {
    fn drop(&mut self) {
        if let Some(reply) = self.reply.take() {
            reply.give(Pressed::Cancel, Vec::new());
        }
    }
}
```

A page's dialog is asked as WebKit gives it, headed with the committed
page's host (`host`), its message and a prompt's default text capped
(`ui::dialog_text`, M5's Q34 and Q38). The leave question's words
are WebKit's own ("Are you sure you want to leave this page?"), with the
page's message, if any, below them, and its buttons are WebKit's: Leave
Page and Stay on Page. A kind WebKit adds later is shown as an alert, OK
only, and answered as WebKit's defaults answer it.

```rust
fn script_asked(host: Option<&str>, dialog: &webkit2gtk::ScriptDialog) -> Asked {
    use webkit2gtk::ScriptDialogType;
    let message = dialog.message().map(|m| crate::ui::dialog_text(&m)).unwrap_or_default();
    let (kind, text, fields, ok, cancel) = match dialog.dialog_type() {
        ScriptDialogType::Confirm => ("confirm", message, Vec::new(), "OK", Some("Cancel")),
        ScriptDialogType::Prompt => {
            let text = dialog.prompt_get_default_text().map(|t| crate::ui::dialog_text(&t)).unwrap_or_default();
            ("prompt", message, vec![FieldSpec { secure: false, text, placeholder: None }], "OK", Some("Cancel"))
        }
        ScriptDialogType::BeforeUnloadConfirm => {
            let question = "Are you sure you want to leave this page?";
            let text = if message.is_empty() { question.to_string() } else { format!("{question}\n\n{message}") };
            ("leave", text, Vec::new(), "Leave Page", Some("Stay on Page"))
        }
        _ => ("alert", message, Vec::new(), "OK", None),
    };
    let heading = dialog_title(host);
    Asked { kind, heading, text, fields, ok, cancel, other: None, reply: Some(Reply::Script(dialog.clone())) }
}
```

A sign-in box says the server's realm (its own name for what is behind
the box) under the heading, and fills in a name WebKit proposes (from an
earlier try).

```rust
fn sign_in_asked(request: &webkit2gtk::AuthenticationRequest, key: SignInKey) -> Asked {
    use webkit2gtk::AuthenticationRequestExt;
    let host = request.host().map(|h| h.to_string());
    let realm = request.realm().map(|r| crate::ui::dialog_text(&r)).unwrap_or_default();
    let name = request.proposed_credential().and_then(|mut c| c.username()).map(|n| n.to_string()).unwrap_or_default();
    let fields = vec![
        FieldSpec { secure: false, text: name, placeholder: Some("Name") },
        FieldSpec { secure: true, text: String::new(), placeholder: Some("Password") },
    ];
    Asked {
        kind: "sign-in",
        heading: dialog_title(host.as_deref()),
        text: realm,
        fields,
        ok: "OK",
        cancel: Some("Cancel"),
        other: None,
        reply: Some(Reply::SignIn(request.clone(), key)),
    }
}
```

The box is drawn for every challenge WebKit's own handler would draw its
name-and-password box for (`webkitWebViewAuthenticate` in
`WebKitWebViewGtk.cpp`): every scheme but a client certificate or its
PIN, which WebKit answers itself, with no credential, and which are left
to it (`false`).

```rust
fn is_sign_in(request: &webkit2gtk::AuthenticationRequest) -> bool {
    use webkit2gtk::{AuthenticationRequestExt, AuthenticationScheme};
    !matches!(
        request.scheme(),
        AuthenticationScheme::ClientCertificateRequested | AuthenticationScheme::ClientCertificatePinRequested
    )
}
```

**Kept** (M5 T18; the review's R1): a name and password entered in a
sign-in box are used again for the same server and realm, with no box,
by the rule written once for both systems (`mod.md`, "The kept
sign-ins"): a trusted view's until quit, in any trusted view, but that
clearing cookies forgets them; an untrusted view's only on its own
store, and so at the first of its row closing, quit and a flip, as its
cookies go. They are never written anywhere. WebKit's own keeping
(ForSession) is the view's store's: an untrusted view's goes with it
(D46), a trusted view's is the shared saved store's (D167) and lasts
until quit for every trusted view.

What is kept here is the key and the credential. The key's protection
space (`Space`) is read from WebKit's request: the server's protocol,
host and port, its realm, the sign-in scheme, and whether it is a proxy.
Where it may be answered is whether the view keeps its site data (`Dialogs`' `keeps_site_data`, which
never changes in a living view, D154) and, when it keeps nothing, its store: the
view's WebKit context (`Store`, held weakly), the view's own
(wry makes an ephemeral one for each), which a pop-up built on its
opener shares (WebKitGTK's related view).

Within one view, WebKit also sends a password it has been given before
any box, on its own (ruled by the Human, 2026-11-21, F5: kept as
WebKit does it). Answered with ForSession persistence, WebKit keeps a
copy in the view's store and attaches it, without waiting to be asked,
to every request whose path is in the signed-in page's folder or below,
whatever realm that page's server names: signed in at `/auth`, a first
request to `/auth-strict` on the same server carries it. So "for that
server and realm" is what our keeping means across views; inside one
view WebKit's own goes further, within the one server. Seen at M5's Mac
session of 2026-11-21 (F5); no test here holds it, on either system.

```rust
#[derive(Clone, PartialEq)]
struct Space {
    protocol: Option<String>,
    host: Option<String>,
    port: u32,
    realm: Option<String>,
    scheme: webkit2gtk::AuthenticationScheme,
    proxy: bool,
}

type Store = glib::WeakRef<webkit2gtk::WebContext>;
type SignInKey = super::SignInKey<Space, Store>;

impl super::SignInSpace for Space {
    fn same_as(&self, other: &Self) -> bool {
        self == other
    }
}

impl super::SignInStore for Store {
    fn alive(&self) -> bool {
        self.upgrade().is_some()
    }

    fn same_as(&self, other: &Self) -> bool {
        matches!((self.upgrade(), other.upgrade()), (Some(a), Some(b)) if a == b)
    }
}

thread_local! {
    static KEPT_SIGN_INS: super::KeptSignIns<Space, Store, (String, String)> = const { super::KeptSignIns::new() };
}
```

`sign_in_key` is a request's key in `webview`, for a view that keeps its site data or not (`keeps_site_data`); `keep`
keeps a name and password the user gave in a box; `answer_from_kept` is
the credential the request is answered with, if one is kept (`mod.md`'s
`answer`): a request that comes after a failure (WebKit's `is_retry`)
is taken as the kept one's failure if WebKit proposes that very
credential, or none (then which one failed can't be told).
`forget_sign_ins` is `mod.md`'s `forget`, for the saved store's clear
("The saved store"). WebKit's own copy of a sign-in for the session is
not ours to forget, and stays until quit (the coordinator's option C,
2026-11-23, following F5: kept as WebKit does it), so every trusted page
meeting the same protection space, a view made after the clear
included, is still sent the credentials, with no box: a documented
limit on Linux, which `clear-data` checks as it is.

```rust
fn sign_in_key(request: &webkit2gtk::AuthenticationRequest, webview: &webkit2gtk::WebView, keeps_site_data: bool) -> SignInKey {
    use webkit2gtk::{AuthenticationRequestExt, WebViewExt};
    let text = |s: Option<glib::GString>| s.map(|s| s.to_string());
    let holder = if keeps_site_data {
        super::SignInHolder::Trusted
    } else {
        super::SignInHolder::Untrusted(webview.context().map(|c| c.downgrade()).unwrap_or_default())
    };
    let space = Space {
        protocol: request.security_origin().and_then(|o| text(o.protocol())),
        host: text(request.host()),
        port: request.port(),
        realm: text(request.realm()),
        scheme: request.scheme(),
        proxy: request.is_for_proxy(),
    };
    super::SignInKey { holder, space }
}

impl SignInKey {
    fn keep(self, name: &str, password: &str) {
        KEPT_SIGN_INS.with(|k| k.keep(self, (name.to_string(), password.to_string())));
    }

    fn answer_from_kept(&self, request: &webkit2gtk::AuthenticationRequest) -> Option<webkit2gtk::Credential> {
        use webkit2gtk::AuthenticationRequestExt;
        let failed = |(name, password): &(String, String)| {
            let proposes_kept = |mut c: webkit2gtk::Credential| {
                c.username().is_some_and(|u| u == name.as_str()) && c.password().is_some_and(|p| p == password.as_str())
            };
            request.is_retry() && request.proposed_credential().is_none_or(proposes_kept)
        };
        let (name, password) = KEPT_SIGN_INS.with(|k| k.answer(self, failed))?;
        Some(webkit2gtk::Credential::new(&name, &password, webkit2gtk::CredentialPersistence::ForSession))
    }
}

pub fn forget_sign_ins(trusted: bool) {
    KEPT_SIGN_INS.with(|k| k.forget(trusted));
}
```

`answer_typed` is the name and password typed in the address the view is
loading, if the request is the first for a sign-in from the origin they
were typed for (`ViewNavigator::typed_sign_in`): its protocol, host and
port as WebKit reports them, never a proxy's, and not after a failure
(`is_retry`). An answer is logged (`typed-sign-in`, with the host), never
with the name or password.

```rust
fn answer_typed(request: &webkit2gtk::AuthenticationRequest, nav: &RefCell<mako::ui::ViewNavigator>) -> Option<mako::ui::TypedSignIn> {
    use webkit2gtk::AuthenticationRequestExt;
    if request.is_for_proxy() {
        return None;
    }
    let scheme = request.security_origin().and_then(|o| o.protocol()).map(|p| p.to_string()).unwrap_or_default();
    let host = request.host().map(|h| h.to_string()).unwrap_or_default();
    let port = u16::try_from(request.port()).ok().filter(|p| *p != 0);
    let typed = nav.borrow_mut().typed_sign_in(&scheme, &host, port, request.is_retry());
    if typed.is_some() {
        crate::testlog::event!("typed-sign-in", { "host": host });
    }
    typed
}
```

A known limit, as on macOS: two requests for the same key that come
before the first is answered (two protected images at once) show two
boxes, one after the other; one that comes after the first box's OK is
answered from what it kept.

### A view's dialogs

`Dialogs` is one content view's: the view (weakly: the view's own
handlers hold the `Dialogs`), the container it is in, where it was last
placed (`at`, the `Fixed`'s coordinates and the view's size) and whether
on the window (`seen`: its row is shown), the dialogs
in the order they were asked, the panel while any is queued, the shown
dialog's widgets, the view's click handler (`on_click`), which a press
on the panel calls as a press on the page would, what to call when a
dialog is asked (`on_dialog`), and whether `main.rs`
wants the view able to take the keyboard (`focusable`; it can only while
no panel is over it), the committed page's host (`page_host`), and the
whether the view keeps its site data (`keeps_site_data`, under which its sign-in passwords are kept). The first dialog is
shown, the rest wait behind it: WebKit asks one page dialog at a time
(the page's process waits in it), but a sign-in box can come while one
shows, or another sign-in.

```rust
struct Dialogs {
    webview: glib::WeakRef<webkit2gtk::WebView>,
    fixed: gtk::Fixed,
    at: Cell<(i32, i32, i32, i32)>,
    seen: Cell<bool>,
    queue: RefCell<std::collections::VecDeque<Asked>>,
    panel: RefCell<Option<gtk::Layout>>,
    shown: RefCell<Option<Shown>>,
    clicked: RefCell<Option<Rc<dyn Fn()>>>,
    asked: RefCell<Option<Rc<dyn Fn()>>>,
    focusable: Cell<bool>,
    page_host: RefCell<Option<String>>,
    keeps_site_data: bool,
}
```

`Shown` is the shown dialog's widgets: the box, the scrolled area its
words are in (`fit` sizes it), its fields, read when it is answered, and
its buttons' row.

```rust
struct Shown {
    dialog: gtk::Box,
    message: Option<gtk::ScrolledWindow>,
    fields: Vec<gtk::Entry>,
    buttons: gtk::ButtonBox,
}
```

Each content view's `Dialogs` is found from the view by its address
(`DIALOGS`): `end_page_dialogs`, `focus`, `place` and `on_click` are given
only the view. The entry is made with the view (`watch_dialogs`) and taken
out when the view is destroyed, so an address is never reused while its
entry is there. Of our own views only a Markdown page's two have one
(`watch_questions`, below).

```rust
thread_local! {
    static DIALOGS: RefCell<HashMap<usize, Rc<Dialogs>>> = RefCell::default();
}
```

```rust
fn dialogs_key(webview: &webkit2gtk::WebView) -> usize {
    webview.as_ptr() as usize
}
```

```rust
fn dialogs_of(webview: &webkit2gtk::WebView) -> Option<Rc<Dialogs>> {
    DIALOGS.with(|d| d.borrow().get(&dialogs_key(webview)).cloned())
}
```

`watch_dialogs`, called by `build_content` for every content view, makes
the view's `Dialogs` and connects:

- `script-dialog` and `authenticate`, which queue the dialog (`push`) and
  return `true`, so WebKit draws nothing (a sign-in whose password is kept
  is answered with it at once, no box: `answer_from_kept`, below); a
  sign-in typed in the address for that origin (`ViewNavigator`'s
  `typed_sign_in`, from `nav`, the view's navigator) is answered first,
  with no box, kept as one typed in the box is (`answer_typed`, below),
  and told at once to main for its notice (`sent`, with the site and the
  user name, never the password); a sign-in's request is watched
  for WebKit cancelling it (`cancelled`: WebKit cancels the view's
  unanswered request when its load starts, finishes or fails,
  `webkitWebViewCompleteAuthenticationRequest`), which takes its box down
  (`withdraw`);
- the endings of D159 (`Gone`, below): the start of a main-frame load and
  its commit (`load-changed`, where the committed page's host is kept too), a failed load (`load-failed`, which returns
  `false`, so the failure goes on to the handler `build_content` connects
  after this one, and from there to our error page or WebKit's own), and the end of the
  page's process (`web-process-terminated`);
- the view's `destroy`, which takes the entry out and the panel off
  (`new_dialogs`).

The handlers hold the `Dialogs` weakly; the entry holds it strongly.

```rust
fn watch_dialogs(
    view: &WebView,
    fixed: &gtk::Fixed,
    keeps_site_data: bool,
    nav: Rc<RefCell<mako::ui::ViewNavigator>>,
    sent: Box<dyn Fn(String, String)>,
) {
    let webview = view.webview();
    let dialogs = new_dialogs(&webview, fixed, keeps_site_data);
    let me = Rc::downgrade(&dialogs);
    webview.connect_script_dialog(move |_, dialog| {
        if let Some(me) = me.upgrade() {
            let host = me.page_host.borrow().clone();
            me.push(script_asked(host.as_deref(), dialog));
        }
        true
    });
    let me = Rc::downgrade(&dialogs);
    webview.connect_authenticate(move |webview, request| {
        use webkit2gtk::AuthenticationRequestExt;
        let Some(dialogs) = me.upgrade().filter(|_| is_sign_in(request)) else { return false };
        let key = sign_in_key(request, webview, dialogs.keeps_site_data);
        if let Some(typed) = answer_typed(request, &nav) {
            key.keep(&typed.name, &typed.password);
            let credential = webkit2gtk::Credential::new(&typed.name, &typed.password, webkit2gtk::CredentialPersistence::ForSession);
            authenticate(request, Some(&credential));
            sent(typed.site(), typed.name_shown());
            return true;
        }
        if let Some(credential) = key.answer_from_kept(request) {
            authenticate(request, Some(&credential));
            return true;
        }
        let withdrawn = me.clone();
        request.connect_cancelled(move |request| {
            if let Some(me) = withdrawn.upgrade() {
                me.withdraw(request);
            }
        });
        dialogs.push(sign_in_asked(request, key));
        true
    });
    let me = Rc::downgrade(&dialogs);
    webview.connect_load_changed(move |webview, event| {
        let Some(me) = me.upgrade() else { return };
        if event == webkit2gtk::LoadEvent::Committed {
            *me.page_host.borrow_mut() = page_host(webview);
        }
        if matches!(event, webkit2gtk::LoadEvent::Started | webkit2gtk::LoadEvent::Committed) {
            me.end_dialogs(Gone::Page);
        }
    });
    let me = Rc::downgrade(&dialogs);
    webview.connect_load_failed(move |_, _, _, _| {
        if let Some(me) = me.upgrade() {
            me.end_dialogs(Gone::Load);
        }
        false
    });
    let me = Rc::downgrade(&dialogs);
    webview.connect_web_process_terminated(move |_, _| {
        if let Some(me) = me.upgrade() {
            me.end_dialogs(Gone::Page);
        }
    });
}
```

`new_dialogs` makes a view's `Dialogs`, enters it, and takes it out when
the view is destroyed.

```rust
fn new_dialogs(webview: &webkit2gtk::WebView, fixed: &gtk::Fixed, keeps_site_data: bool) -> Rc<Dialogs> {
    let (width, height) = webview.size_request();
    let dialogs = Rc::new(Dialogs {
        webview: webview.downgrade(),
        fixed: fixed.clone(),
        at: Cell::new((0, 0, width, height)),
        seen: Cell::new(true),
        queue: RefCell::default(),
        panel: RefCell::new(None),
        shown: RefCell::new(None),
        clicked: RefCell::new(None),
        asked: RefCell::new(None),
        focusable: Cell::new(webview.can_focus()),
        page_host: RefCell::new(None),
        keeps_site_data,
    });
    DIALOGS.with(|d| d.borrow_mut().insert(dialogs_key(webview), dialogs.clone()));
    style_dialogs();
    webview.connect_destroy(|webview| {
        if let Some(me) = DIALOGS.with(|d| d.borrow_mut().remove(&dialogs_key(webview))) {
            me.forget_all();
        }
    });
    dialogs
}
```

**The browser's own question.** A Markdown page's two views, its editor's
page and its preview, are ours, and ask nothing of their own; but the
browser asks about a file's unsaved edits over one of them (`main.md`,
"Closing with unsaved edits"). `watch_questions`, called as each is built
(`wrapper/mod.md`), gives the view a `Dialogs` with none of WebKit's
signals connected, so nothing of the page's loads ends its dialog: a
preview's render is a reload of its page. It is placed, focused and
clicked as a content view's (`place`, `focus`, `on_click`).

`ask_unsaved` shows the question in the view's box: the heading and
words given, Save As… as OK (Return), Cancel (Escape), and Discard, the
third button, at the box's other end, which no key answers (as on the
Mac, where ⌘D answers Don't Save, a key this box doesn't take:
unchecked as a choice). The answer is given to `answered`, once; if the
view is destroyed first, never (`forget_all`), and the view's page has
gone with it. It says whether it was asked: a view not watched has no
box.

```rust
pub fn watch_questions(container: &Container, view: &WebView) {
    new_dialogs(&view.webview(), &container.fixed, false);
}

pub fn ask_unsaved(view: &WebView, question: &Question, answered: Box<dyn FnOnce(Unsaved)>) -> bool {
    let Some(dialogs) = dialogs_of(&view.webview()) else { return false };
    dialogs.push(Asked {
        kind: "unsaved",
        heading: question.heading.clone(),
        text: question.text.clone(),
        fields: Vec::new(),
        ok: mako::viewer::editor::SAVE_AS,
        cancel: Some(mako::viewer::editor::CANCEL),
        other: Some(mako::viewer::editor::DISCARD),
        reply: Some(Reply::Unsaved(answered)),
    });
    true
}
```

### The panel

The panel dims the page under it and holds the box, and it takes the
page's place for input while it is there:

- It is drawn dimmed (black at a third, so grey), under the box. A
  `Layout` has two windows, its own and the one its children are on, and
  is asked to draw for each; the dimming is drawn once, on the second.
- A press on it (anywhere, the box's buttons and fields aside, which take
  their own) is the page's click (`clicked`, so `main.rs` moves the focus
  to the page, D38), and gives the dialog the keyboard. The pointer's
  presses, releases, moves and the wheel stop at it. They never reach the
  page's view, which is its sibling, not its parent: GTK passes an event
  a window doesn't take to the window's parent, the container's.
- A drop on it reaches no one: GTK finds a drop's widget as the topmost
  under the pointer, the panel, which takes no drops, and then looks only
  up its parents, which don't include the page's view (as for the dimming
  when it was a widget, B42). So a file dropped on a dialog isn't opened
  by the page (D97).
- Return answers OK and Escape Cancel: in a field, its `activate` is OK,
  and every key a field doesn't use comes on to the panel, its parent,
  where Escape is Cancel; an alert or a confirm has no field, so the panel
  takes the keyboard itself (it can be focused) and reads Return (and the
  keypad's Enter) and Escape. Tab and Shift+Tab move between the fields,
  in a ring, so the keyboard stays in the dialog. Every other key that
  reaches the panel stops there, so GTK's own handling of the window
  (arrows and Tab moving the focus) can't take the keyboard out of the
  dialog. The buttons can't be focused, so Return is always OK.

```rust
fn new_panel(me: &Rc<Dialogs>) -> gtk::Layout {
    let panel = gtk::Layout::new(None::<&gtk::Adjustment>, None::<&gtk::Adjustment>);
    panel.set_can_focus(true);
    panel.add_events(
        gdk::EventMask::BUTTON_PRESS_MASK
            | gdk::EventMask::BUTTON_RELEASE_MASK
            | gdk::EventMask::POINTER_MOTION_MASK
            | gdk::EventMask::SCROLL_MASK
            | gdk::EventMask::SMOOTH_SCROLL_MASK
            | gdk::EventMask::KEY_PRESS_MASK
            | gdk::EventMask::KEY_RELEASE_MASK,
    );
    panel.connect_draw(|panel, cr| {
        if !panel.bin_window().is_some_and(|w| gtk::cairo_should_draw_window(cr, &w)) {
            return glib::Propagation::Proceed;
        }
        cr.set_source_rgba(0.0, 0.0, 0.0, DIMMING);
        cr.rectangle(0.0, 0.0, panel.allocated_width() as f64, panel.allocated_height() as f64);
        let _ = cr.fill();
        glib::Propagation::Proceed
    });
    let pressed = Rc::downgrade(me);
    panel.connect_button_press_event(move |_, _| {
        if let Some(me) = pressed.upgrade() {
            let clicked = me.clicked.borrow().clone();
            if let Some(clicked) = clicked {
                clicked();
            }
            me.take_focus();
        }
        glib::Propagation::Stop
    });
    panel.connect_button_release_event(|_, _| glib::Propagation::Stop);
    panel.connect_motion_notify_event(|_, _| glib::Propagation::Stop);
    panel.connect_scroll_event(|_, _| glib::Propagation::Stop);
    log_focus(me, panel.upcast_ref());
    let keyed = Rc::downgrade(me);
    panel.connect_key_press_event(move |_, event| {
        use gdk::keys::constants as key;
        let Some(me) = keyed.upgrade() else { return glib::Propagation::Stop };
        let k = event.keyval();
        if k == key::Escape {
            me.answer(Pressed::Cancel);
        } else if k == key::Return || k == key::KP_Enter || k == key::ISO_Enter {
            me.answer(Pressed::Ok);
        } else if k == key::Tab || k == key::KP_Tab || k == key::ISO_Left_Tab {
            let back = k == key::ISO_Left_Tab || event.state().contains(gdk::ModifierType::SHIFT_MASK);
            me.tab(back);
        }
        glib::Propagation::Stop
    });
    panel
}
```

The dimming's darkness, as on macOS.

```rust
const DIMMING: f64 = 0.33;
```

A box is only ever shown for the first dialog in the queue. So one rule
sets the panel right after any change to the queue (`settle`): with no
dialog queued, the panel goes (`close`); with one queued and none shown,
the first is laid out and shown, on a panel made if there is none, and
takes the keyboard if `focus` says so; otherwise nothing changes. A dialog
is pushed (`push`), answered (`answer`), withdrawn by WebKit (`withdraw`)
or ended with its page or load (`end_dialogs`), and each then settles the
panel, and only then is any reply given.

```rust
impl Dialogs {
    fn settle(self: &Rc<Self>, focus: bool) {
        let next = match self.queue.borrow().front() {
            None => None,
            Some(asked) if self.shown.borrow().is_none() => Some(lay_out(self, asked)),
            Some(_) => return,
        };
        let Some(shown) = next else { return self.close(focus) };
        let panel = self.panel();
        panel.put(&shown.dialog, 0, 0);
        shown.dialog.show_all();
        *self.shown.borrow_mut() = Some(shown);
        self.centre();
        if focus {
            self.take_focus();
        }
    }
}
```

`panel` is the view's panel, made if there is none: put in the container
where the view was last placed, at its size, and shown. The view can't
take the keyboard while the panel is over it (`can-focus` off): Tab from
the bar, or the page's own `focus()`, would otherwise give the page the
keys under the box. GTK leaves the keyboard where it is when `can-focus`
goes off, so a view that has it keeps it until the dialog takes it
(`push`, `take_focus`). A panel made after
the view is above it: GTK stacks a window made later over its siblings.
A panel made while its view is off the window can't take input (`follow`
says why).

```rust
impl Dialogs {
    fn panel(self: &Rc<Self>) -> gtk::Layout {
        if let Some(panel) = &*self.panel.borrow() {
            return panel.clone();
        }
        let panel = new_panel(self);
        if let Some(webview) = self.webview.upgrade() {
            webview.set_can_focus(false);
        }
        let (x, y, width, height) = self.at.get();
        panel.set_size_request(width, height);
        panel.set_sensitive(self.seen.get());
        self.fixed.put(&panel, x, y);
        panel.show();
        *self.panel.borrow_mut() = Some(panel.clone());
        panel
    }
}
```

`push` queues a dialog (telling the test log its kind) and settles the
panel, which shows it if none is showing, and then says a dialog was
asked (`on_dialog`). The keyboard goes into it only if it was in its page already: a
dialog from a row that isn't shown, or from another page of the row,
doesn't take the keyboard from the page the user is in. It gets the
keyboard when its page is focused (`focus`).

```rust
impl Dialogs {
    fn push(self: &Rc<Self>, asked: Asked) {
        crate::testlog::event!("dialog-asked", {
            "kind": asked.kind,
            "chars": asked.text.chars().count(),
            "ends": asked.text.chars().last().map(String::from),
            "field": asked.fields.first().map(|f| f.text.chars().count()),
        });
        self.queue.borrow_mut().push_back(asked);
        let focused = self.webview.upgrade().is_some_and(|w| w.is_focus()) || self.holds_focus();
        self.settle(focused);
        let asked = self.asked.borrow().clone();
        if let Some(asked) = asked {
            asked();
        }
    }
}
```

`follow` is `place`'s: the view was put at `x`, `y`, at `width` by
`height`, so its panel is too, and the box is put in the middle again.

A panel whose view is off the window (`seen` false: its row isn't shown)
takes no input, by GTK's own switch for that, sensitivity
(`set_sensitive`): an insensitive widget and everything in it can't take
the keyboard, by Tab (`gtk_widget_child_focus` passes it by) or by
`grab_focus` (which does nothing), nor get the pointer's events. A
panel moved off the window isn't unmapped, so without this Tab from the
bar reached a hidden row's box and typed into it unseen (M5 Q20's review,
round 3). Sensitivity is set on the panel alone and holds for the box,
its fields and its buttons, whichever dialog is shown, where `can-focus`
would have to be set on each field as it is made; and, unlike hiding the
panel (`set_visible`), it leaves the panel and its box laid out as they
are, as the view stays, running, off the window (D30). Shown again, the
panel takes input again, and the keyboard goes into the box when its page
is focused (`focus`), as before. `place` is the one way a view is shown or
hidden, so no path misses it.

```rust
impl Dialogs {
    fn follow(&self, x: i32, y: i32, width: i32, height: i32, seen: bool) {
        self.at.set((x, y, width, height));
        self.seen.set(seen);
        let Some(panel) = self.panel.borrow().clone() else { return };
        self.fixed.move_(&panel, x, y);
        panel.set_size_request(width, height);
        panel.set_sensitive(seen);
        self.centre();
    }
}
```

`set_focusable` is `Container::set_focusable`'s for a content view: it
keeps what `main.rs` wants, and lets the view take the keyboard only while
no panel is over it.

```rust
impl Dialogs {
    fn set_focusable(&self, on: bool) {
        self.focusable.set(on);
        if let Some(webview) = self.webview.upgrade() {
            webview.set_can_focus(on && self.panel.borrow().is_none());
        }
    }
}
```

`centre` sizes the box to the page (`fit`) and puts it in the middle of
the panel: when it is shown, and each time the view is placed (`follow`).
A box still taller than the page (a page too short for even its heading,
fields and buttons) is put at the page's bottom and cut off at its top,
so its buttons stay in sight. Each time, the test log is told where the
box, the panel and the view are, in the container's coordinates (the
window's: the container fills it).

```rust
impl Dialogs {
    fn centre(&self) {
        let Some(panel) = self.panel.borrow().clone() else { return };
        let shown = self.shown.borrow();
        let Some(shown) = shown.as_ref() else { return };
        let (px, py, width, height) = self.at.get();
        let (w, h) = fit(shown, width, height);
        let x = ((width - w) / 2).max(0);
        let y = if h <= height { (height - h) / 2 } else { height - h };
        panel.move_(&shown.dialog, x, y);
        crate::testlog::event!("dialog-box", {
            "kind": self.queue.borrow().front().map_or("", |a| a.kind),
            "heading": self.queue.borrow().front().map_or("", |a| a.heading.as_str()),
            "box": [px + x, py + y, w, h],
            "panel": [px, py, width, height],
            "view": self.webview.upgrade().map(|w| { let a = w.allocation(); [a.x(), a.y(), a.width(), a.height()] }),
        });
    }
}
```

`fit` sizes the box to a page `width` by `height`, as WebKit's own box
kept to its share of the view (`webkitWebViewScriptDialog`: 80% of it):

- Its width is `BOX_WIDTH`, or the page's if the page is narrower, so OK
  and Cancel are always inside it. The words and the heading wrap to it,
  and the buttons go one above the other if they don't fit side by side.
- Its height is what it holds, at most four fifths of the page's. The
  page's words are in a scrolled area (`message`), which takes what is
  left once the heading, the fields and the buttons have theirs, and
  scrolls; so however long the words, the heading is at the top of the
  box and the buttons at its bottom. It keeps at least
  `MIN_MESSAGE_HEIGHT` for the words.

The box is measured with nothing set from before (its own height, the
area's), then given its size (`set_size_request`), which the panel gives
it: a `Layout` gives each child its smallest size, and the box's smallest
height would otherwise be one with the scrolled area squeezed shut.

```rust
fn fit(shown: &Shown, width: i32, height: i32) -> (i32, i32) {
    let w = BOX_WIDTH.min(width).max(1);
    let inner = (w - 2 * (PADDING + BORDER)).max(1);
    shown.buttons.set_orientation(gtk::Orientation::Horizontal);
    if shown.buttons.preferred_width().0 > inner {
        shown.buttons.set_orientation(gtk::Orientation::Vertical);
    }
    if let Some(message) = &shown.message {
        message.set_min_content_height(-1);
        message.set_max_content_height(-1);
    }
    shown.dialog.set_size_request(w, -1);
    let (_, full) = shown.dialog.preferred_height_for_width(w);
    let cap = height * 4 / 5;
    let mut h = full;
    if let (true, Some(message)) = (full > cap, &shown.message) {
        let (_, words) = message.preferred_height_for_width(inner);
        let rest = full - words;
        let room = (cap - rest).max(MIN_MESSAGE_HEIGHT);
        message.set_max_content_height(room);
        message.set_min_content_height(room);
        h = rest + room;
    }
    shown.dialog.set_size_request(w, h);
    (w, h)
}
```

`take_focus` gives the keyboard to the shown dialog's first field, or to
the panel if it has none, unless a field has it already: then it stays
where it is, in the field the user was typing into. (The panel itself
having the keyboard doesn't count: an alert just answered leaves it
there, and the next dialog's field must get it.)

```rust
impl Dialogs {
    fn take_focus(&self) {
        let shown = self.shown.borrow();
        let Some(shown) = shown.as_ref() else { return };
        if shown.fields.iter().any(|f| f.is_focus()) {
            return;
        }
        match (shown.fields.first(), self.panel.borrow().as_ref()) {
            (Some(field), _) => field.grab_focus(),
            (None, Some(panel)) => panel.grab_focus(),
            (None, None) => {}
        }
    }
}
```

`tab` moves the keyboard to the next field, or the one before, in a ring.
A dialog with no field keeps it where it is.

```rust
impl Dialogs {
    fn tab(&self, back: bool) {
        let shown = self.shown.borrow();
        let Some(fields) = shown.as_ref().map(|s| &s.fields).filter(|f| !f.is_empty()) else { return };
        let n = fields.len();
        let next = match fields.iter().position(|f| f.is_focus()) {
            Some(i) if back => (i + n - 1) % n,
            Some(i) => (i + 1) % n,
            None => 0,
        };
        fields[next].grab_focus();
    }
}
```

`holds_focus` says whether the keyboard is in the panel or anything on it.

```rust
impl Dialogs {
    fn holds_focus(&self) -> bool {
        let Some(panel) = self.panel.borrow().clone() else { return false };
        let window = panel.toplevel().and_then(|t| t.downcast::<gtk::Window>().ok());
        window.and_then(|w| w.focused_widget()).is_some_and(|f| f == panel.clone().upcast::<gtk::Widget>() || f.is_ancestor(&panel))
    }
}
```

`answer` answers the shown dialog, by the button pressed: it reads the fields,
takes the box off the panel and the dialog out of the queue, and settles
the panel, which shows the next, or, with none left, takes the panel off
its view's container; if the keyboard was in the panel, it goes back to
the page, or to the next dialog. Only then is the reply given: the panel
is right before WebKit hears of the answer, and nothing is borrowed while
it does, so a dialog WebKit or the page asks in reply is queued on the
panel as it now is. This runs inside a handler of the box's (a button, a
field) or the panel's (a key); GTK holds a reference to a widget for as
long as it delivers an event or a signal to it, so the widgets taken off
here are freed only afterwards.

```rust
impl Dialogs {
    fn answer(self: &Rc<Self>, pressed: Pressed) {
        let focused = self.holds_focus();
        let Some(shown) = self.shown.borrow_mut().take() else { return };
        let typed = shown.fields.iter().map(|f| f.text().to_string()).collect();
        self.take_down(&shown);
        let asked = self.queue.borrow_mut().pop_front();
        self.settle(focused);
        if let Some(asked) = asked {
            asked.answer(pressed, typed);
        }
    }
}
```

`take_down` takes a box off the panel.

```rust
impl Dialogs {
    fn take_down(&self, shown: &Shown) {
        if let Some(panel) = &*self.panel.borrow() {
            panel.remove(&shown.dialog);
        }
    }
}
```

`close` takes the panel off the container, lets the view take the
keyboard again if `main.rs` wants it to, and gives the keyboard back to
the page if the panel had it (`focused`, read before anything was taken
down).

```rust
impl Dialogs {
    fn close(&self, focused: bool) {
        let Some(panel) = self.panel.borrow_mut().take() else { return };
        self.fixed.remove(&panel);
        let Some(webview) = self.webview.upgrade() else { return };
        webview.set_can_focus(self.focusable.get());
        if focused {
            webview.grab_focus();
        }
    }
}
```

A dialog ends with what it belongs to (D159), as on macOS (`macos.md`,
"The panel", which says why): a page's dialog (alert, confirm, prompt, the
leave question) at the start of a main-frame load in its view, at the
commit of one, or when the web process ends, and not when a load fails; a
sign-in box at each of these and when a load fails (Stop among the
reasons). `Gone` says which has gone, a load or the page with its loads,
and `ends_with` which dialogs end with it. The navigations the user starts
end the page's dialogs themselves, first (`end_page_dialogs`), since
WebKit doesn't start a load while a page's dialog holds its process.

```rust
#[derive(Clone, Copy, PartialEq)]
enum Gone {
    Load,
    Page,
}
```

```rust
impl Asked {
    fn is_sign_in(&self) -> bool {
        matches!(self.reply, Some(Reply::SignIn(..)))
    }

    fn ends_with(&self, gone: Gone) -> bool {
        gone == Gone::Page || self.is_sign_in()
    }
}
```

`end_dialogs` takes every dialog of the view that ends with what has gone
out of the queue (the shown one's box taken down if it is one of them),
settles the panel, and only then answers each as cancelled, in the order
asked, by dropping it: an alert goes on, a confirm is answered false, a
prompt `null`, the leave question Stay, and a sign-in goes on without a
credential, as Cancel does. The rest stay, in their order.

```rust
impl Dialogs {
    fn end_dialogs(self: &Rc<Self>, gone: Gone) {
        let focused = self.holds_focus();
        let front_ends = self.queue.borrow().front().is_some_and(|a| a.ends_with(gone));
        if front_ends {
            if let Some(shown) = self.shown.borrow_mut().take() {
                self.take_down(&shown);
            }
        }
        let ended: Vec<Asked> = {
            let mut queue = self.queue.borrow_mut();
            let (ended, kept): (Vec<Asked>, Vec<Asked>) = queue.drain(..).partition(|a| a.ends_with(gone));
            *queue = kept.into();
            ended
        };
        self.settle(focused);
        drop(ended);
    }
}
```

`withdraw` takes down the sign-in box of a request WebKit has cancelled
itself, and forgets it: WebKit has answered it, and answering it again
would complete its challenge twice. WebKit holds, and so cancels, only the
view's newest request (`priv->authenticationRequest`, replaced by each new
one): an older one still asked, say a second protected image's while the
first's box shows, is cancelled by no one but the browser, at the failed
load (`end_dialogs(Gone::Load)`; the `dialog-box` scenario's two sign-ins,
which fail with that ending taken out).

```rust
impl Dialogs {
    fn withdraw(self: &Rc<Self>, request: &webkit2gtk::AuthenticationRequest) {
        let focused = self.holds_focus();
        let at = self.queue.borrow().iter().position(|a| a.is_request(request));
        let Some(at) = at else { return };
        if at == 0 {
            if let Some(shown) = self.shown.borrow_mut().take() {
                self.take_down(&shown);
            }
        }
        let withdrawn = self.queue.borrow_mut().remove(at);
        self.settle(focused);
        if let Some(asked) = withdrawn {
            asked.forget();
        }
    }
}
```

`forget_all` is for a view being destroyed: its panel is taken off and
every dialog forgotten, since WebKit answers what it held as the view
goes.

```rust
impl Dialogs {
    fn forget_all(&self) {
        self.shown.borrow_mut().take();
        let all: Vec<Asked> = self.queue.borrow_mut().drain(..).collect();
        self.close(false);
        for asked in all {
            asked.forget();
        }
    }
}
```

`end_page_dialogs` is how `main.rs` ends them when the user navigates the
page (Reload, Back, Forward, an address typed), before it asks WebKit to
navigate (D159): a page's dialog holds its web process, so the navigation
would otherwise wait behind it. The page is being left, so everything it
shows or has queued goes, sign-in boxes too, as at a load's start. A
dialog the page asks after this, before its process reaches the
navigation (a script's `alert(2)` right after the `alert(1)` ended here),
is shown, and the navigation waits behind it: a known limit (M5 T17, to
the Human).

```rust
pub fn end_page_dialogs(view: &WebView) {
    if let Some(dialogs) = dialogs_of(&view.webview()) {
        dialogs.end_dialogs(Gone::Page);
    }
}
```

`focus` gives a view the keyboard, as `main.rs` asks for whenever a page
is focused. If a dialog shows on the view, the dialog takes the keyboard
instead, and the page's view is never given it; a row selected again
goes straight back to its dialog. wry's `focus` returns a result but
never an error (wry 0.57.1), so it is dropped.

```rust
pub fn focus(view: &WebView) {
    match dialogs_of(&view.webview()).filter(|d| d.shown.borrow().is_some()) {
        Some(dialogs) => dialogs.take_focus(),
        None => {
            let _ = view.focus();
        }
    }
}
```

`has_keyboard` says whether a view has the keyboard, for main's ready
terminal (`main.md`, "Terminal messages") and the tests' focus probe
("Live steps"): whether the view, or a dialog's box over it, is its
window's focus widget. That is GTK's record of where keys go, whether or
not the window itself is active on the display.

```rust
pub fn has_keyboard(view: &WebView) -> bool {
    let webview = view.webview();
    let window = webview.toplevel().and_then(|t| t.downcast::<gtk::Window>().ok());
    let focus = window.and_then(|w| w.focused_widget());
    let panel = dialogs_of(&webview).and_then(|d| d.panel.borrow().clone());
    focus.is_some_and(|f| f == webview.clone().upcast::<gtk::Widget>() || panel.is_some_and(|p| f.is_ancestor(&p)))
}
```

### The box

The box is sized by `fit` and put in the middle of the panel by `centre`.
From the top: the heading in bold, the page's words wrapped to the box's
width in a scrolled area (left out if there are none), the fields, and at
the bottom right OK, with Cancel to its left; a third button (Discard,
which only the question about unsaved edits has) apart from them, where
the Mac's save question puts Don't Save: leftmost, at the bottom left,
when the buttons are side by side (a button box puts a secondary child
at the far end), and first, at the top, when a page too narrow for them
stacks them (`fit`). A button box makes
its buttons one width, the widest's; three of Save As…'s width don't fit
side by side in the box, so with a third button each is as wide as its
own title. Its look is
greys only (the Human's standing rule): `style_dialogs` gives the box,
its fields and its buttons grey backgrounds, borders, focus and
selection, in place of the theme's, whose focus and selection are
coloured.

```rust
const BOX_WIDTH: i32 = 360;
const GAP: i32 = 8;
const BUTTON_MIN_WIDTH: i32 = 72;
const MIN_MESSAGE_HEIGHT: i32 = 40;
```

The box's padding and border, as `DIALOG_CSS` sets them (16 px, 1 px):
what is inside it is narrower by twice each.

```rust
const PADDING: i32 = 16;
const BORDER: i32 = 1;
```

```rust
fn lay_out(me: &Rc<Dialogs>, asked: &Asked) -> Shown {
    let dialog = gtk::Box::new(gtk::Orientation::Vertical, GAP);
    dialog.set_widget_name("mako-dialog");
    let heading = wrapped_label(&asked.heading);
    heading.style_context().add_class("heading");
    dialog.pack_start(&heading, false, false, 0);
    let message = (!asked.text.is_empty()).then(|| words_area(me, &asked.text));
    if let Some(area) = &message {
        dialog.pack_start(area, true, true, 0);
    }
    let fields: Vec<gtk::Entry> = asked.fields.iter().map(|spec| text_field(me, spec)).collect();
    for field in &fields {
        dialog.pack_start(field, false, false, 0);
    }
    let buttons = gtk::ButtonBox::new(gtk::Orientation::Horizontal);
    buttons.set_layout(gtk::ButtonBoxStyle::End);
    buttons.set_spacing(GAP);
    if let Some(title) = asked.other {
        let other = button(me, title, Pressed::Other);
        buttons.add(&other);
        buttons.set_child_secondary(&other, true);
    }
    if let Some(title) = asked.cancel {
        buttons.add(&button(me, title, Pressed::Cancel));
    }
    buttons.add(&button(me, asked.ok, Pressed::Ok));
    if asked.other.is_some() {
        for b in buttons.children() {
            buttons.set_child_non_homogeneous(&b, true);
        }
    }
    dialog.pack_end(&buttons, false, false, 0);
    let (parts, row) = (fields.clone(), buttons.clone());
    dialog.connect_size_allocate(move |d, _| log_parts(d.upcast_ref(), &heading, &parts, &row));
    Shown { dialog, message, fields, buttons }
}
```

`log_parts` tells the test log where the box, its heading, fields and
buttons are, in the window's coordinates, each time the box is laid out
(after GTK has placed them, as `size-allocate` runs after its own
handler): the scenarios read the box's own pixels there. It tells too
the heading's text and the size its lines are drawn at (its Pango
layout's), and whether they are ellipsized, so a scenario can see the
heading is shown whole, inside its place.

```rust
fn log_parts(dialog: &gtk::Widget, heading: &gtk::Label, fields: &[gtk::Entry], buttons: &gtk::ButtonBox) {
    if !crate::testlog::enabled() {
        return;
    }
    let rect = |w: &gtk::Widget| -> Option<[i32; 4]> {
        let top = w.toplevel()?;
        let (x, y) = w.translate_coordinates(&top, 0, 0)?;
        let a = w.allocation();
        Some([x, y, a.width(), a.height()])
    };
    let fields: Vec<[i32; 4]> = fields.iter().filter_map(|f| rect(f.upcast_ref())).collect();
    let children = buttons.children();
    let labels: Vec<String> =
        children.iter().map(|b| b.downcast_ref::<gtk::Button>().and_then(|b| b.label()).map_or_else(String::new, |l| l.to_string())).collect();
    let buttons: Vec<[i32; 4]> = children.iter().filter_map(rect).collect();
    let layout = heading.layout();
    let drawn = layout.as_ref().map(|l| {
        let (w, h) = l.pixel_size();
        [w, h]
    });
    let ellipsized = layout.as_ref().is_some_and(|l| l.is_ellipsized());
    crate::testlog::event!("dialog-parts", {
        "box": rect(dialog), "heading": rect(heading.upcast_ref()), "heading_text": heading.text().to_string(),
        "heading_drawn": drawn, "heading_ellipsized": ellipsized,
        "fields": fields, "buttons": buttons, "labels": labels,
    });
}
```

`words_area` is the page's words, in a scrolled area that `fit` sizes.
They are a text view's, read-only and with no caret, not a label's: GTK
lays out a wrapped label's whole text again for each size it is asked
(as wide as it can be, as narrow, and at the width given), which for a
page's 1 MB alert kept the browser busy for minutes (WebKit's own box,
a label too, the same: M5 Q20's review, round 2), where a text view lays
out each line once, at the width it has. A line's layout still grows
faster than the line, so the words go in broken into lines of at most
`ui::DIALOG_LINE_MAX` characters, each ending after its last space or
`/`, after the cap (`fill_words`).
This is the only place a page's words go into a text view (a message, a
leave question's, a sign-in's realm); a prompt's default text goes into
its field, one line, and is not broken. The view can't take the
keyboard, so Tab stays among the fields. A text view finds its height as
it lays its lines out, after it is shown, so each time the area's height
changes (its adjustment's `upper`) the box is fitted again, once GTK is
idle (not inside the layout that changed it), and only for a new height,
so fitting, which lays the box out again, can't go round in a loop.

```rust
fn words_area(me: &Rc<Dialogs>, text: &str) -> gtk::ScrolledWindow {
    let area = gtk::ScrolledWindow::new(None::<&gtk::Adjustment>, None::<&gtk::Adjustment>);
    area.set_policy(gtk::PolicyType::Never, gtk::PolicyType::Automatic);
    area.set_propagate_natural_height(true);
    let words = gtk::TextView::new();
    words.set_editable(false);
    words.set_cursor_visible(false);
    words.set_can_focus(false);
    words.set_wrap_mode(gtk::WrapMode::WordChar);
    if let Some(buffer) = words.buffer() {
        fill_words(&buffer, text);
    }
    area.add(&words);
    let seen = Cell::new(-1.0);
    let me = Rc::downgrade(me);
    area.vadjustment().connect_changed(move |adjustment| {
        if seen.replace(adjustment.upper()) == adjustment.upper() {
            return;
        }
        let me = me.clone();
        glib::idle_add_local_once(move || {
            if let Some(me) = me.upgrade() {
                me.centre();
            }
        });
    });
    area
}
```

`fill_words` puts a page's words in the view's buffer broken into lines
(`ui::dialog_lines`), and cuts nothing: the page's words were cut to the
cap where they came in (`script_asked`, `sign_in_asked`), and what the box
adds to them, the leave question in front of a page's message, is not
the page's, so cutting the whole again here would take the end of the
page's own words off. The breaks are never counted in the cap.

```rust
fn fill_words(buffer: &gtk::TextBuffer, text: &str) {
    buffer.set_text(&crate::ui::dialog_lines(text));
}
```

`wrapped_label` is a label wrapped to the box's width, at word or, for a
word longer than the line, character boundaries, set to the left.

```rust
fn wrapped_label(text: &str) -> gtk::Label {
    let label = gtk::Label::new(Some(text));
    label.set_line_wrap(true);
    label.set_line_wrap_mode(gtk::pango::WrapMode::WordChar);
    label.set_xalign(0.0);
    label
}
```

`text_field` makes one of a dialog's fields, holding its first text,
narrow enough at its smallest for the narrowest page (`fit`);
Return in it (`activate`) answers OK.

```rust
fn text_field(me: &Rc<Dialogs>, spec: &FieldSpec) -> gtk::Entry {
    let field = gtk::Entry::new();
    field.set_width_chars(4);
    field.set_text(&spec.text);
    field.set_placeholder_text(spec.placeholder);
    if spec.secure {
        field.set_visibility(false);
        field.set_input_purpose(gtk::InputPurpose::Password);
    }
    log_focus(me, field.upcast_ref());
    let me = Rc::downgrade(me);
    field.connect_activate(move |_| {
        if let Some(me) = me.upgrade() {
            me.answer(Pressed::Ok);
        }
    });
    field
}
```

`log_focus` tells the test log each time the keyboard goes into the
panel or a field (`focus-in-event`), with the shown dialog's kind: the
scenarios check where it went, whichever way it got there (a click, Tab,
`take_focus`).

```rust
fn log_focus(me: &Rc<Dialogs>, widget: &gtk::Widget) {
    let me = Rc::downgrade(me);
    widget.connect_focus_in_event(move |_, _| {
        if let Some(me) = me.upgrade() {
            crate::testlog::event!("dialog-focused", { "kind": me.queue.borrow().front().map_or("", |a| a.kind) });
        }
        glib::Propagation::Proceed
    });
}
```

`button` makes one of the box's buttons, which answers as `pressed`, and
can't take the keyboard.

```rust
fn button(me: &Rc<Dialogs>, title: &str, pressed: Pressed) -> gtk::Button {
    let button = gtk::Button::with_label(title);
    button.set_can_focus(false);
    button.set_size_request(BUTTON_MIN_WIDTH, -1);
    let me = Rc::downgrade(me);
    button.connect_clicked(move |_| {
        if let Some(me) = me.upgrade() {
            me.answer(pressed);
        }
    });
    button
}
```

`style_dialogs` adds the boxes' style sheet to the screen, once: every
rule is under the box's name, `#mako-dialog`, so nothing else is
touched. Every colour in it is a grey.

```rust
fn style_dialogs() {
    thread_local! {
        static STYLED: Cell<bool> = const { Cell::new(false) };
    }
    if STYLED.with(|s| s.replace(true)) {
        return;
    }
    let Some(screen) = gdk::Screen::default() else { return };
    let css = gtk::CssProvider::new();
    css.load_from_data(DIALOG_CSS.as_bytes()).expect("valid CSS");
    gtk::StyleContext::add_provider_for_screen(&screen, &css, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
}
```

```rust
const DIALOG_CSS: &str = "
#mako-dialog { background-color: #f0f0f0; color: #202020; border: 1px solid #a0a0a0; padding: 16px; }
#mako-dialog .heading { font-weight: bold; }
#mako-dialog entry { background-color: #ffffff; background-image: none; color: #202020; caret-color: #202020;
  border: 1px solid #a0a0a0; box-shadow: none; outline-color: #808080; }
#mako-dialog entry:focus { border-color: #404040; box-shadow: inset 0 0 0 1px #404040; }
#mako-dialog entry selection { background-color: #c0c0c0; color: #202020; }
#mako-dialog button { background-color: #e0e0e0; background-image: none; color: #202020;
  border: 1px solid #a0a0a0; box-shadow: none; text-shadow: none; -gtk-icon-shadow: none; }
#mako-dialog button:hover { background-color: #d4d4d4; }
#mako-dialog button:active { background-color: #c0c0c0; }
#mako-dialog scrolledwindow, #mako-dialog textview, #mako-dialog textview text { background-color: #f0f0f0;
  background-image: none; color: #202020; border: none; }
#mako-dialog textview text selection { background-color: #c0c0c0; color: #202020; }
#mako-dialog scrollbar { background-color: #e8e8e8; border: none; }
#mako-dialog scrollbar slider { background-color: #a0a0a0; border: none; }
";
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

## Ending a page at once

When the trust switch flips, every web page ends (D154), and from then on
it must ask for nothing. Dropping a view isn't enough: WebKit closes the
page in its web process only when that process handles the close, and
until then the page runs on (T19's measurement: a page asking every 5 ms
asked for 31 requests after its view was dropped, up to 53 ms after, in 9
flips of 20). WebKit's own call that ends a page's activity at once is
`webkit_web_view_terminate_web_process`: it kills the view's web process,
so no script of the page runs again (the same measurement: none asked for
after the drop, in 20 flips). `webkit_web_view_stop_loading` ends
only loads, not scripts (102 late requests in 20 flips, as without it), and
a load of `about:blank` replaces the page only when it commits, after the
view is gone. A pop-up shares its opener's process (related views,
"Building a content view"), so this is only for when every web page ends
at once: closing one page must not end another. A request the page asked
for before, with keepalive, may still reach its server: it was asked for
under the old setting, and is the network process's, not the page's.
Nothing listens for a content view's process's end
(`web-process-terminated`) but its dialogs (`watch_dialogs`), so nothing
else follows; the view is dropped next. (The popup's view, one of ours,
is listened to: `on_process_ended`, below.)

```rust
pub fn end_page(view: &WebView) {
    view.webview().terminate_web_process();
}
```

`on_process_ended` calls `ended` when a view's web process ends
(`web-process-terminated`: it crashed, ran out of memory or was ended,
`end_page`), which the popup's view needs (`main.md`, "The popup"): a
view whose process has gone shows nothing and answers nothing until its
page is loaded again.

```rust
pub fn on_process_ended(view: &WebView, ended: impl Fn() + 'static) {
    view.webview().connect_web_process_terminated(move |_, _| ended());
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
        webkit2gtk::SettingsExt::set_enable_mock_capture_devices(&settings, true);
    }
}
```

## Freed views

In a test-hooks build macOS logs each content view's `view-built` and
`view-freed`, so the manual check can see that an ended page's view is
freed (`macos.md`, "Freed views"). On Linux the trust flip's page ends
with its web process (`end_page`, measured by `trust-switch-loads`), and
no view's end is logged; an untrusted page's own store's end is
(`on_store_freed`, under "The saved store").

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

## The appearance

The appearance the user chose (`ui::Appearance`, M6 T34) is GTK's
`gtk-application-prefer-dark-theme`, the application's own, which GTK
draws its widgets by (Adwaita's dark variant) and WebKitGTK gives every
view's page as its `prefers-color-scheme` (measured: the `appearance`
scenario). It is one setting for the whole process, so it can't be one
window's or one view's: the window passed is unused here (the Mac's
setting is the application's too).

The system's is the value the setting held before this browser first
set it (`SYSTEM_DARK`, read once): what GTK read from the desktop, or
what tao set from the desktop portal's colour scheme as each of the
browser's windows was made (tao 0.37, its `dbus` feature), which is why
main sets it only once both windows exist. While the browser runs, tao
also listens for the portal's colour scheme changing, and on each
change sets the setting to it itself, over the user's choice, then
reports `ThemeChanged` (`main.md`, `system_theme_changed`).
`system_appearance_changed` takes that: the system's is now the
portal's new value, and the user's choice is given again, so Light and
Dark hold (after a moment at the system's, between tao's write and the
event reaching the loop, which the tests don't look for) and the system's follows. Only the portal's change is
followed: GTK 3 itself follows nothing of it, and a desktop without the
portal tells nothing. A theme named dark by the user
(`GTK_THEME=Adwaita:dark`) is dark whatever the setting.

`appearance_is_dark` is the setting as GTK holds it now, for the log.

```rust
thread_local! {
    static SYSTEM_DARK: Cell<Option<bool>> = const { Cell::new(None) };
}

pub fn set_appearance(_window: &Window, appearance: mako::ui::Appearance) {
    let Some(settings) = gtk::Settings::default() else { return };
    let system = SYSTEM_DARK.with(|s| {
        let dark = s.get().unwrap_or_else(|| settings.is_gtk_application_prefer_dark_theme());
        s.set(Some(dark));
        dark
    });
    settings.set_gtk_application_prefer_dark_theme(appearance.dark(system));
}

pub fn system_appearance_changed(window: &Window, dark: bool, appearance: mako::ui::Appearance) {
    SYSTEM_DARK.with(|s| s.set(Some(dark)));
    set_appearance(window, appearance);
}

pub fn appearance_is_dark(_window: &Window) -> bool {
    gtk::Settings::default().is_some_and(|s| s.is_gtk_application_prefer_dark_theme())
}
```

## The installed monospace fonts

`monospace_families` lists the installed font families pango marks
monospace, for the Settings window's Terminal font (`ui::font_families`).
Pango's families on Linux are fontconfig's, so these are the
families fontconfig gives a mono spacing, the ones `fc-list
:spacing=mono` lists; a family named for its emoji may be among them,
as fontconfig marks it. A label's pango context reaches the default font
map, which GTK set up; it is asked on the main thread, as the window
opens, and no cache is kept, so a font installed since the last opening
is listed.

```rust
pub fn monospace_families() -> Vec<String> {
    use gtk::pango::prelude::FontFamilyExt;
    let context = gtk::Label::new(None).pango_context();
    context.list_families().iter().filter(|f| f.is_monospace()).map(|f| f.name().to_string()).collect()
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

## The menu bar

Linux has no menu bar (D180): its menu is the ☰ menu, at the bar's right end (where the Mac's bar has ☰ for Settings, `ui::MenuButton`), a view of the browser's own (`main.md`, "The popup").
The browser's keys are taken by the container itself (under "The keys"),
and the keyboard's copy, paste and select-all need no menu here:
WebKitGTK takes Ctrl+C, Ctrl+V and the rest itself. So `menu_bar` makes
nothing, `show` shows nothing, and `muda` is not in the Linux build
(`Cargo.toml` names it for macOS only). They exist so that `main.rs`
makes the same calls on every platform (`macos.md`, "The menu bar").

```rust
#[derive(Clone)]
pub struct MenuBar;

pub fn menu_bar(_name: &str, _proxy: tao::event_loop::EventLoopProxy<super::AppEvent>) -> MenuBar {
    MenuBar
}

impl MenuBar {
    pub fn show(&self, _items: &[mako::ui::MenuItemState], _develop: bool) {}
}
```
