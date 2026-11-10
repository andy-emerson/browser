# Platform: Linux (WebKitGTK)

On Linux the engine is WebKitGTK, reached through wry and, where wry doesn't
reach, through the `webkit2gtk` crate's bindings. Two things make this the
larger of the platform modules:

- Views are GTK widgets. They sit in a `gtk::Fixed` inside tao's window,
  and wry's `set_bounds` alone doesn't keep them where they are put (see
  `place`).
- Content rules use WebKitGTK's user content filters, which have no safe
  binding in the `webkit2gtk` crate, so a small, contained amount of FFI is
  used here (in `compile_content_rules`, `on_saved` and `ContentRules`).
  The one other `unsafe` block is in `harden_content_view`.

WebKitGTK also says more about each navigation than wry passes on: whether
it is a redirect, and whether it is a form submission. The request policy
(D20) uses both, so content views are built here, with WebKit's own hooks in
place of wry's navigation handler.

GTK also reports what wry doesn't: which view was clicked (spike T2), and
drags with the widget they started in (spike T1). Focus is GTK's, and the
dimming of an unfocused view and the divider of a pair are GTK widgets
(spike T3).

Everything here runs on the GTK main thread, the one tao's event loop runs
on.

```rust
use std::cell::Cell;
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
use untitled::layout::Rect;
use untitled::navigation::NavInfo;
use webkit2gtk::{
    LoadEvent, NavigationType, BackForwardListExt, BackForwardListItemExt, NavigationPolicyDecision, NavigationPolicyDecisionExt,
    PolicyDecisionExt, PolicyDecisionType, SettingsExt, URIRequestExt, WebViewExt,
};
use wry::{WebView, WebViewBuilder, WebViewBuilderExtUnix, WebViewExtUnix};
```

## The container

tao's window on Linux holds a vertical box. The container is a `gtk::Fixed`
packed into it to fill the window: a `Fixed` places each child at an exact
position, which is what the layout (`layout.md`) needs, since it gives every
view its own rectangle and they never overlap. Every view, trusted or
content, is built into this one container.

The container also holds the dimming (D56): a `gtk::Box` painted 50% black,
which has no window of its own, so it draws over a view and clicks pass
through it to the view (spike T3). `dim` lays it over a rectangle, or hides
it. A `Fixed` draws its children in the order they were put, so the box is
put again, last, above any view built since. `set_no_show_all` keeps the
window's own `show_all` from showing it. The box is shown before it is
sized: sized while hidden, it was seen to keep an old, wider size that made
the window grow, and showing it first fixed that. Why GTK did so is not
confirmed.

```rust
pub struct Container {
    fixed: gtk::Fixed,
    dim: gtk::Box,
    notice: gtk::Label,
    focused: Rc<std::cell::RefCell<Option<glib::WeakRef<gtk::Widget>>>>,
    full_screen: Rc<std::cell::RefCell<Option<FullScreenPage>>>,
}

impl Container {
    pub fn new(window: &std::rc::Rc<Window>) -> Container {
        let fixed = gtk::Fixed::new();
        let vbox = window.default_vbox().expect("tao provides a default vbox");
        vbox.pack_start(&fixed, true, true, 0);
        fixed.show_all();
        let dim = gtk::Box::new(gtk::Orientation::Vertical, 0);
        let css = gtk::CssProvider::new();
        css.load_from_data(b"* { background-color: rgba(0, 0, 0, 0.5); }").expect("valid CSS");
        dim.style_context().add_provider(&css, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
        dim.set_no_show_all(true);
        fixed.put(&dim, 0, 0);
        let notice = gtk::Label::new(None);
        let css = gtk::CssProvider::new();
        css.load_from_data(
            b"* { background-color: #fff4e5; color: #7a4a00; padding: 6px 12px; border-radius: 6px; font-size: 15px; }",
        )
        .expect("valid CSS");
        notice.style_context().add_provider(&css, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
        notice.set_no_show_all(true);
        fixed.put(&notice, 0, 0);
        let focused: Rc<std::cell::RefCell<Option<glib::WeakRef<gtk::Widget>>>> = Rc::default();
        let locked = focused.clone();
        window.gtk_window().connect_focus(move |w, _| {
            let held = locked.borrow().as_ref().and_then(|f| f.upgrade());
            if held.is_some() && w.focused_widget() == held {
                glib::Propagation::Stop
            } else {
                glib::Propagation::Proceed
            }
        });
        let full_screen: Rc<std::cell::RefCell<Option<FullScreenPage>>> = Rc::default();
        let held = full_screen.clone();
        window.gtk_window().connect_key_press_event(move |_, key| {
            let page = held.borrow().as_ref().and_then(|p| p.view.upgrade().map(|v| (v, p.on.clone())));
            if let Some((view, on)) = page {
                if key.keyval() == gdk::keys::constants::Escape {
                    exit_full_screen(&view);
                } else {
                    on(FullScreen::KeyPressed);
                }
            }
            glib::Propagation::Proceed
        });
        Container { fixed, dim, notice, focused, full_screen }
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        builder.build_gtk(&self.fixed)
    }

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

## The divider

The divider between the two pages of a pair (D39) is a `gtk::EventBox` in
the container: a GTK widget rather than a web view, with a GDK window of
its own, so it gets the pointer's events, and a `col-resize` cursor. A
press of any button on it starts GTK's implicit grab, so the strip keeps
getting the pointer's events until the button is released, even while the
pointer is over a content view (spike T3). Only the first button drags:
the strip acts on a motion or a leave only while that button is held, as
the event's state says, so a pointer passing over it, or a drag with
another button, does nothing.

`on_drag` is called with the pointer's x in the container's coordinates
(the layout's) on every move of a drag. GTK merges motions that queue up,
but each one it delivers has the pointer's current position. Each move
moves the strip under the pointer, and the next move, the one that takes
the pointer off the strip again, comes as a leave event rather than a
motion, so a leave is a move too. The x is taken from
the pointer's position on the screen, less the container's, rather than
from the event's position in the strip, because the strip itself moves. The
container has no window of its own, so its allocation is relative to the
window's, whose origin is the screen position.

`place` puts the strip over a rectangle, or hides it.

```rust
pub struct Divider {
    fixed: gtk::Fixed,
    strip: gtk::EventBox,
}

impl Container {
    pub fn add_divider(&self, on_drag: impl Fn(f64) + 'static) -> Divider {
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

## Hardening a content view

`main.rs` calls this on every content view right after building it, before
it loads anything. It changes one thing wry leaves as it is:

- **`window.close()` can't destroy the view.** WebKit emits the view's
  `close` signal when a page asks to close its window, and wry answers that
  signal by destroying the view. Here every handler of the view's `close`
  signal is disconnected, wry's included, so the request is ignored. This
  is done through GLib's `g_signal_handlers_disconnect_matched`, matching
  on the signal's id alone. Only handlers connected before this call are
  removed; nothing in the browser's code connects one later.

```rust
pub fn harden_content_view(view: &WebView) {
    let webview = view.webview();
    unsafe {
        let instance: *mut gtk::glib::gobject_ffi::GObject = webview.as_ptr() as *mut _;
        let signal = gtk::glib::gobject_ffi::g_signal_lookup(
            b"close\0".as_ptr() as *const _,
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

WebKit does the rest. When a page goes full screen, WebKit emits the
view's `enter-fullscreen` signal; its own handler, which runs after the one
connected here, makes tao's window full screen, and `leave-fullscreen`
undoes it. The setting reaches the page's process a moment after it is
changed, so the handler here asks `allow` again, which `main.rs` answers
from what is on screen. Returning `true` doesn't refuse the page (WebKit
has already let it in; it only keeps the window as it is), so a request
`allow` turns down here is taken out again at once (`exit_full_screen`,
below) and not reported: nothing of the browser's changes. An allowed one
is recorded as the container's full-screen page and reported as
`Entered`; leaving is reported as `Left`. Both return `false`, so WebKit's
own handling goes on. `main.rs` then gives the page the whole window and hides
everything of the browser's but the notice below.

**Esc always exits.** WebKitGTK's own key handling leaves full screen on
Esc when the full-screen page has the keyboard, before the page sees the
key, so the page can't cancel it (the `fullscreen` scenario checks this,
with a page that cancels Esc and asks again). The browser doesn't rely on
that alone, nor on the keyboard being in that page: the window's own
`key-press-event` handler, connected in `Container::new`, sees every key
before the view that has the keyboard does. While a page is full screen,
on Esc it asks that page's document to leave full screen
(`exit_full_screen`), by a script in a world of the browser's own,
`untitled-full-screen`, whose `document.exitFullscreen` a page's script
can't replace. The key then goes on as usual. A page asking again after
Esc is judged like any request: WebKit refuses it unless the user clicked
or pressed a key in the page recently, and the page must still be the
shown, focused one.

Every other key pressed while a page is full screen is reported to it as
`KeyPressed`: the user's action that ends the notice (D57).

The handlers live as long as the view, so, as with `UrlWatch`, the
`FullScreenWatch` returned holds nothing; on macOS it holds an observer.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FullScreen {
    Entered,
    Left,
    KeyPressed,
}

pub struct FullScreenWatch;

struct FullScreenPage {
    view: glib::WeakRef<webkit2gtk::WebView>,
    on: Rc<dyn Fn(FullScreen)>,
}

fn exit_full_screen(view: &webkit2gtk::WebView) {
    let exit = "void (document.fullscreenElement && document.exitFullscreen().catch(() => {}))";
    view.run_javascript_in_world(exit, "untitled-full-screen", None::<&gio::Cancellable>, |_| {});
}

impl Container {
    pub fn watch_full_screen(
        &self,
        view: &WebView,
        allow: impl Fn() -> bool + 'static,
        on: impl Fn(FullScreen) + 'static,
    ) -> FullScreenWatch {
        let webview = view.webview();
        let on: Rc<dyn Fn(FullScreen)> = Rc::new(on);
        let (held, on_enter) = (self.full_screen.clone(), on.clone());
        webview.connect_enter_fullscreen(move |webview| {
            if !allow() {
                exit_full_screen(webview);
                return true;
            }
            *held.borrow_mut() = Some(FullScreenPage { view: webview.downgrade(), on: on_enter.clone() });
            on_enter(FullScreen::Entered);
            false
        });
        let held = self.full_screen.clone();
        webview.connect_leave_fullscreen(move |webview| {
            let mine = held.borrow().as_ref().and_then(|p| p.view.upgrade()).as_ref() == Some(webview);
            if mine {
                *held.borrow_mut() = None;
            }
            on(FullScreen::Left);
            false
        });
        FullScreenWatch
    }
}
```

### The notice

While a page is full screen, the only thing of the browser's on screen is
a short notice saying Esc exits (D20). It is a `gtk::Label` in the
container, plain like the bar's notices, centred near the top of the
window. Like the dimming, it has no window of its own, so it draws over
the page and a click on it reaches the page.

`full_screen_notice` shows it with its text, or hides it with `None`. It
is put again, last, so it is above every view. No timer hides it:
`main.rs` hides it at the user's next action, or when full screen ends
(D57). `place_full_screen_notice` centres it, if it is shown, across a
window `width` wide; `main.rs` calls it each time it arranges the views for
full screen, which includes every resize, since under a window manager the
window grows only after the page has gone full screen. The width is
`main.rs`'s, not the container's allocation, which a resize hasn't yet
reached when the views are arranged for it.

```rust
impl Container {
    pub fn full_screen_notice(&self, text: Option<&str>) {
        let Some(text) = text else {
            self.notice.hide();
            return;
        };
        self.notice.set_text(text);
        self.fixed.remove(&self.notice);
        self.fixed.put(&self.notice, 0, 0);
        self.notice.show();
    }

    pub fn place_full_screen_notice(&self, width: u32) {
        if !self.notice.is_visible() {
            return;
        }
        let (_, notice_width) = self.notice.preferred_width();
        let x = (width as i32 - notice_width).max(0) / 2;
        self.fixed.move_(&self.notice, x, 16);
    }
}
```

## Building a content view

`views.rs` hands over a content view's builder, the check every navigation
goes through, and what to do as the main frame loads. The view is built,
then given the two hooks below. Both are installed before the view loads
anything, since `main.rs` navigates it only later.

```rust
pub fn build_content(
    container: &Container,
    builder: WebViewBuilder,
    check: impl Fn(String, NavInfo) -> bool + 'static,
    on_load: impl Fn(MainLoad) + 'static,
) -> wry::Result<WebView> {
    let view = container.build(builder)?;
    install_navigation_hook(&view, check);
    install_main_load_hook(&view, on_load);
    Ok(view)
}
```

## The navigation hook

The request policy judges every navigation of a content view (D20,
`navigation.rs`). wry's navigation handler reports only the URL, but the
policy needs to know whether a navigation is a redirect (a redirect is
judged against the server that answered with it) and whether it is a form
submission (a form is never taken as the user's own action). WebKit's
`decide-policy` signal says both, so the browser's check goes there instead
of in wry's handler.

The hook handles only navigation actions, which covers the navigations of
every frame, not only the main frame. Other kinds of decision return
`false`, which leaves them to WebKit's default handling: a new-window
request then reaches wry's new-window handler (which `views.rs` uses to
refuse it). Returning `true` after deciding a navigation stops the signal
there, so nothing else decides it again.

The check is given the URL and a `NavInfo` with both fields filled in. A
navigation WebKit doesn't fully describe (no navigation action, no request
or no URI) is refused without asking the check: the policy can't judge what
it can't see.

```rust
fn install_navigation_hook(view: &WebView, check: impl Fn(String, NavInfo) -> bool + 'static) {
    view.webview().connect_decide_policy(move |_webview, decision, kind| {
        if kind != PolicyDecisionType::NavigationAction {
            return false;
        }
        let navigation = || {
            let mut action = decision.dynamic_cast_ref::<NavigationPolicyDecision>()?.navigation_action()?;
            let uri = action.request().and_then(|r| r.uri())?;
            let is_form = matches!(
                action.navigation_type(),
                NavigationType::FormSubmitted | NavigationType::FormResubmitted
            );
            Some((uri.to_string(), NavInfo { is_redirect: Some(action.is_redirect()), is_form: Some(is_form) }))
        };
        if navigation().map_or(false, |(uri, info)| check(uri, info)) {
            decision.use_();
        } else {
            decision.ignore();
        }
        true
    });
}
```

## Following the main frame's load

To judge a redirect against the server that sent it, the navigator follows
the main frame's load in flight: the URL it started loading, and each URL it
was redirected to. WebKitGTK's `load-changed` signal reports these for the
main frame only, so there is no frame load to filter out. The navigator
also needs to hear when that load fails (which includes a load the user
stopped), since a failure ends the user's pending action: WebKitGTK's
`load-failed` signal reports it, again for the main frame only.

`MainLoad` carries the three events the navigator uses, the first two with
the view's URL at the time. When a page starts a navigation, that URL is
still the old page's at the start, so the navigator uses it only as a
fallback (`navigation.rs`). The other load events (committed, finished)
reach the browser through wry's page-load handler instead. The failure
handler returns `false`, which leaves the failure to WebKit's own handling
(its error page) as before.

```rust
pub enum MainLoad {
    Started(String),
    Redirected(String),
    Failed,
}

fn install_main_load_hook(view: &WebView, on: impl Fn(MainLoad) + 'static) {
    let on = Rc::new(on);
    let on_failed = on.clone();
    view.webview().connect_load_changed(move |webview, event| {
        let uri = webview.uri().map(|u| u.to_string()).unwrap_or_default();
        match event {
            LoadEvent::Started => on(MainLoad::Started(uri)),
            LoadEvent::Redirected => on(MainLoad::Redirected(uri)),
            _ => {}
        }
    });
    view.webview().connect_load_failed(move |_webview, _event, _uri, _error| {
        on_failed(MainLoad::Failed);
        false
    });
}
```

## Where back and forward would go

Back and forward use WebKit's own per-view history (D50). `main.rs` asks
for the URL back or forward would load before going there, so it can be
recorded as the user's own action and judged as one. `None` means there is
nowhere to go.

```rust
pub fn history_url(view: &WebView, back: bool) -> Option<String> {
    let list = view.webview().back_forward_list()?;
    let item = if back { list.back_item() } else { list.forward_item() }?;
    item.uri().map(|u| u.to_string())
}
```

## Placing a view

`views.rs` places a view by calling wry's `set_bounds` and then this
function. Inside a `gtk::Fixed`, `set_bounds` only gives the view a
temporary allocation, which GTK's next layout pass undoes, so here the
view's position in the `Fixed` and its size request are set as well, and a
new layout pass is queued. Positions may be negative: a hidden page's view
is placed left of the window (`views.rs`).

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

Tab mustn't take the keyboard out of the focused page either, to the bar or
the pane, which keep `can-focus` so that a click can still put the keyboard
in them. When a page has no more to move to, GTK moves the focus by asking
the window to (its `focus` signal); while the focused page holds the
keyboard, the handler `new` connects to that signal stops it, so the
keyboard stays in the page. A click in the bar or the pane gives them the
keyboard directly, without that signal.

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

## Refusing drags from outside

A trusted view takes no drop that started outside it (D7, D45, B15). GTK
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

## Watching the address and history

The navigation bar shows the focused page's address and whether back and
forward are possible, so `main.rs` needs to hear whenever either changes.
That includes changes a page makes without loading (`history.pushState`, a
hash change), and history changes that leave the address as it was (a
`pushState` to the same address). Two GTK signals cover these: the view's
`uri` property notification, and the back-forward list's `changed` signal.
The `webkit2gtk` crate doesn't bind `changed`, so it is connected by name.

WebKit changes the address and history before it reports the load start or
commit that goes with them. Reporting at once would let the bar show a page
that is still loading as if it had committed. So each change is reported
once GTK is idle, after those reports (`install_main_load_hook` above, and
wry's page-load handler in `views.rs`) have been handled.

The handlers live as long as the view itself, so there is nothing to keep
or to undo. `UrlWatch` exists so that both platforms return the same type:
on macOS the watch is an object that must be kept alive and dropped with
the view.

```rust
pub struct UrlWatch;

pub fn install_url_watch(view: &WebView, on_change: impl Fn() + 'static) -> UrlWatch {
    let webview = view.webview();
    let on_change = Rc::new(on_change);
    let later = move || {
        let on_change = on_change.clone();
        glib::idle_add_local_once(move || on_change());
    };
    let on_uri = later.clone();
    webview.connect_uri_notify(move |_| on_uri());
    if let Some(list) = webview.back_forward_list() {
        list.connect_local("changed", false, move |_| {
            later();
            None
        });
    }
    UrlWatch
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

GLib does the signal handling: `unix_signal_add_local` installs a handler
for the signal that does almost nothing; GLib's own worker thread then marks
the source ready and wakes the main context, and the source's function runs
on the main thread the next time the main context is iterated. Nothing polls
or waits on a clock. What is known to iterate the default main context is
the blocking wait for the content rules (below) and tao's event loop. So a
signal that comes while the rules compile is handled in that wait: the quit
event is queued, and the event loop handles it as soon as it runs. A signal
whose source is still pending when the event loop starts is dispatched by
the loop's first iteration.

Each source is kept (`Continue`), so a second signal calls the function
again, which is harmless. The function is `Send` because the macOS version
calls it from another thread; here it is called on the main thread.

```rust
#[derive(Default)]
struct TerminationState {
    requested: bool,
    quit: Option<Box<dyn Fn()>>,
}

pub struct Termination {
    state: Rc<std::cell::RefCell<TerminationState>>,
}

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

## Stopping a load

```rust
pub fn stop(view: &WebView) {
    view.webview().stop_loading();
}
```

## Content rules

The request policy (D20) is enforced in two places. Top-level navigations
go through the navigation hook above. Everything a page loads (images,
scripts, fetches, WebSockets and frames) is checked by WebKit itself,
against content-blocking rules that `content_rules.rs` writes as JSON. On
Linux WebKit compiles that JSON into a user content filter, and the filter
is added to each content view's user content manager. Trusted views never
get it: they load only bundled pages, which their own Content-Security-Policy
restricts (`views.rs`).

The rules are compiled once at launch and the one compiled filter is
shared by every content view. If they can't be compiled, `main.rs` refuses
to show any web content and exits, since without them the policy doesn't
hold for anything a page loads.

### Compiling

WebKitGTK compiles rules through a filter store, which keeps compiled
filters in a folder on disk (`main.rs` passes `content-rules` in the
browser's data folder) under an identifier. The compile is asynchronous:
`webkit_user_content_filter_store_save` returns at once, and WebKit calls
back when it is done. The browser can't build any content view until it has
the filter, so `compile_content_rules` blocks until then, running the GLib
main context itself so the callback can be delivered.

The callback, `on_saved`, receives a pointer to a `SaveState` through
GLib's `user_data`, and leaves there either the compiled filter or WebKit's
error message.

```rust
type SaveState = Cell<Option<Result<*mut webkit2gtk_sys::WebKitUserContentFilter, String>>>;

unsafe extern "C" fn on_saved(
    source: *mut gtk::glib::gobject_ffi::GObject,
    result: *mut gio::ffi::GAsyncResult,
    user_data: *mut c_void,
) {
    let state = &*(user_data as *const SaveState);
    let mut error: *mut glib::ffi::GError = ptr::null_mut();
    let filter = webkit2gtk_sys::webkit_user_content_filter_store_save_finish(
        source as *mut webkit2gtk_sys::WebKitUserContentFilterStore,
        result,
        &mut error,
    );
    let outcome = if error.is_null() {
        Ok(filter)
    } else {
        let message = std::ffi::CStr::from_ptr((*error).message).to_string_lossy().into_owned();
        glib::ffi::g_error_free(error);
        Err(message)
    };
    state.set(Some(outcome));
}
```

### The compiled rules

`ContentRules` owns one reference to the compiled filter, and releases it
when dropped; `main.rs` keeps it for the life of the browser. `apply` adds
the filter to a view's user content manager. `main.rs` calls it on every
content view before the view loads anything, so no request of the page
escapes the rules, and gives the page no view if it fails.

```rust
pub struct ContentRules {
    filter: *mut webkit2gtk_sys::WebKitUserContentFilter,
}

impl ContentRules {
    pub fn apply(&self, view: &WebView) -> Result<(), String> {
        let manager = view.webview().user_content_manager().ok_or("no user content manager")?;
        unsafe {
            webkit2gtk_sys::webkit_user_content_manager_add_filter(
                ToGlibPtr::<*mut webkit2gtk_sys::WebKitUserContentManager>::to_glib_none(&manager).0,
                self.filter,
            );
        }
        Ok(())
    }
}

impl Drop for ContentRules {
    fn drop(&mut self) {
        unsafe { webkit2gtk_sys::webkit_user_content_filter_unref(self.filter) };
    }
}
```

### Waiting for the compile

The wait is driven by WebKit's answer, not by a clock: each turn it takes
the outcome if the callback has left one, and otherwise runs one blocking
iteration of the GLib main context, which sleeps until some event source
is ready and dispatches it. The callback is delivered by such an iteration,
so the loop ends on the turn after it. There is no time limit: WebKit
always calls back, with the filter or an error, and the browser can't show
web content before then anyway (D10, D26). The state is kept in an `Rc`,
and WebKit is given its address; since the wait ends only once the callback
has run, nothing can write to it after it is freed.

A compile that reports no error but returns no filter is also treated as a
failure.

```rust
pub fn compile_content_rules(rules_json: &str, store_dir: &Path) -> Result<ContentRules, String> {
    std::fs::create_dir_all(store_dir).map_err(|e| e.to_string())?;
    let path = CString::new(store_dir.to_string_lossy().as_bytes()).map_err(|e| e.to_string())?;
    let identifier = CString::new("untitled-request-policy").unwrap();
    let bytes = glib::Bytes::from(rules_json.as_bytes());
    let state: Rc<SaveState> = Rc::new(Cell::new(None));
    unsafe {
        let store = webkit2gtk_sys::webkit_user_content_filter_store_new(path.as_ptr());
        webkit2gtk_sys::webkit_user_content_filter_store_save(
            store,
            identifier.as_ptr(),
            ToGlibPtr::<*const glib::ffi::GBytes>::to_glib_none(&bytes).0 as *mut _,
            ptr::null_mut(),
            Some(on_saved),
            Rc::as_ptr(&state) as *mut c_void,
        );
        let context = glib::MainContext::default();
        let outcome = loop {
            if let Some(outcome) = state.take() {
                break outcome;
            }
            context.iteration(true);
        };
        glib::gobject_ffi::g_object_unref(store as *mut _);
        let filter = outcome?;
        if filter.is_null() {
            return Err("content rules did not compile".into());
        }
        Ok(ContentRules { filter })
    }
}
```
