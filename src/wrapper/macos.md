# Wrapper: macOS (WKWebView)

This is the wrapper's macOS document (`WHAT.md`, "The four parts"): the
platform code behind the boundary that `wrapper/mod.md` describes, in the
order that document lists it, the same order as `linux.md`.

On macOS the engine is WKWebView, reached through wry and, where wry doesn't
reach, through the `objc2` crates' bindings to WebKit and Foundation. wry
does more of the work here than on Linux: views are children of tao's
window, and wry's `set_bounds` places them with nothing more to do. Content
rules use `WKContentRuleListStore`, which compiles the same JSON as
WebKitGTK's filters (`viewer.md`).

macOS is built and tested by the Human, not by the Agent (D49): this file
isn't compiled where the rest is checked. The parts not yet checked on a
Mac say so.

Nothing follows a content view's main-frame load here: WKWebView's
navigation delegate belongs to wry, which reports only commits and finished
loads (`build_content`).

```rust
use std::cell::RefCell;
use std::ffi::c_void;
use std::path::Path;
use std::ptr::NonNull;
use std::rc::Rc;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::runtime::{AnyObject, NSObject, NSObjectProtocol};
use objc2::{define_class, msg_send, sel, AllocAnyThread, DefinedClass, MainThreadMarker};
use objc2_foundation::{
    ns_string, NSDate, NSDefaultRunLoopMode, NSDictionary, NSError, NSKeyValueChangeKey, NSKeyValueCoding,
    NSKeyValueObservingOptions, NSNumber, NSObjectNSKeyValueObserverRegistration, NSPoint, NSRect, NSRunLoop, NSString,
};
use objc2_web_kit::{WKContentRuleList, WKContentRuleListStore, WKWebView};
use tao::window::Window;
use untitled::ui::Rect;
use wry::{WebView, WebViewBuilder, WebViewExtMacOS};
```

## The container

The container is the window itself: every view is built as a child of it.
It also holds the full-screen notice while one is shown (under "Full
screen").

```rust
pub struct Container {
    window: Rc<Window>,
    notice: RefCell<Option<Retained<AnyObject>>>,
}
```

```rust
impl Container {
    pub fn new(window: &Rc<Window>) -> Container {
        Container { window: window.clone(), notice: RefCell::new(None) }
    }
}
```

Every view is built as a child of the window.

```rust
impl Container {
    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        builder.build_as_child(&*self.window)
    }
}
```

### Dimming

Dimming (D56) is not done on macOS: `dim` does nothing, so the unfocused
view of a pair looks like the focused one. An overlay that lets clicks
through to the view below needs an `NSView` subclass whose `hitTest:`
returns nil, and AppKit's bindings (`objc2-app-kit`) aren't a dependency
yet.

```rust
impl Container {
    pub fn dim(&self, _over: Option<Rect>) {}
}
```

### Placing a view

On macOS wry's `set_bounds` places the view, so there is nothing more to
do. The function exists so that `wrapper/mod.md` can call it on every platform.

```rust
pub fn place(_view: &WebView, _x: i32, _y: i32, _width: i32, _height: i32) {}
```

### The divider

Not done on macOS: the divider of a pair (D39) isn't shown and can't be
dragged, so a pair stays split 50/50. `add_divider` never calls `on_drag`,
and `place` does nothing. Doing it needs an `NSView` subclass with
`mouseDown:`, `mouseDragged:` and `mouseUp:`, and AppKit's bindings aren't
a dependency yet (as for dimming, above). Unchecked on a Mac.

```rust
pub struct Divider;
```

```rust
impl Container {
    pub fn add_divider(&self, _on_drag: impl Fn(f64) + 'static) -> Divider {
        Divider
    }
}
```

```rust
impl Divider {
    pub fn place(&self, _at: Option<Rect>) {}
}
```

## Building a content view

The builder `wrapper/mod.md` hands over already carries wry's navigation handler,
through which every navigation is checked, so the view is only built.
Nothing reports the main frame's load, so `on_load` is never called. So on
macOS the bar shows a page as loading only from its commit, and a failed
load leaves the user's mark until the next commit (`ui.md`).

```rust
pub fn build_content(
    container: &Container,
    builder: WebViewBuilder,
    _on_load: impl Fn(MainLoad) + 'static,
) -> wry::Result<WebView> {
    container.build(builder)
}
```

`MainLoad` is never made here; it exists so that `wrapper/mod.md` is the
same on every platform.

```rust
#[allow(dead_code)]
pub enum MainLoad {
    Started(String),
    Failed,
}
```

## Which view was clicked

A local event monitor sees every mouse press in the browser's windows
before AppKit handles it, and reports the ones inside this view's bounds;
the event goes on unchanged. The monitor holds the view weakly, so a view
that is gone is never reported. The first press after the view is gone
removes the monitor, which then releases its handler; until then the
monitor costs one check per press. `monitor` holds the monitor for its own
handler to remove. Unchecked on a Mac.

```rust
pub fn on_click(view: &WebView, on: impl Fn() + 'static) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let weak = objc2::rc::Weak::from_retained(&webview);
    let monitor: Rc<std::cell::Cell<*mut AnyObject>> = Rc::new(std::cell::Cell::new(std::ptr::null_mut()));
    let mine = monitor.clone();
    let block = RcBlock::new(move |event: NonNull<AnyObject>| -> *mut AnyObject {
        let Some(webview) = weak.load() else {
            let m = mine.replace(std::ptr::null_mut());
            if !m.is_null() {
                let _: () = unsafe { msg_send![objc2::class!(NSEvent), removeMonitor: m] };
            }
            return event.as_ptr();
        };
        unsafe {
            let event_window: *mut AnyObject = msg_send![event.as_ref(), window];
            let view_window: *mut AnyObject = msg_send![&*webview, window];
            let at: NSPoint = msg_send![event.as_ref(), locationInWindow];
            let at: NSPoint = msg_send![&*webview, convertPoint: at, fromView: std::ptr::null::<AnyObject>()];
            let b: NSRect = msg_send![&*webview, bounds];
            let inside = at.x >= b.origin.x
                && at.x < b.origin.x + b.size.width
                && at.y >= b.origin.y
                && at.y < b.origin.y + b.size.height;
            if !event_window.is_null() && event_window == view_window && inside {
                on();
            }
        }
        event.as_ptr()
    });
    let presses: u64 = (1 << 1) | (1 << 3) | (1 << 25);
    monitor.set(unsafe { msg_send![objc2::class!(NSEvent), addLocalMonitorForEventsMatchingMask: presses, handler: &*block] });
}
```

## Keeping the focus

Not done on macOS: `set_focusable` does nothing. Whether a `WKWebView` may
take the keyboard is its `acceptsFirstResponder`, which wry's view class
decides, so Tab may still move the keyboard out of the focused page, to the
other page of a pair or to the bar.

```rust
impl Container {
    pub fn set_focusable(&self, _view: &WebView, _on: bool) {}
}
```

## Refusing drags from outside

Not done on macOS: `guard_drags` does nothing. Refusing a drag by where it
started needs the view's own dragging methods, which wry's view class
decides. wry's drag handler (`wrapper/mod.md`) is expected to block dropped files
on the bar and the terminals, but not text, and not on the pane; that is
unchecked on a Mac.

```rust
pub fn guard_drags(_view: &WebView, _on_refused: impl Fn() + 'static) {}
```

## Content rules

As on Linux, the local-network guard's content-blocking rules (D20, D60,
`viewer.md`) are compiled once at launch and added to every content
view before it loads anything, and the browser exits if they don't compile.

### The compiled rules

Here the compiled form is a `WKContentRuleList`.

```rust
pub struct ContentRules {
    list: Retained<WKContentRuleList>,
}
```

`apply` adds the list to the view's user content controller.
`view.manager()` is wry's handle on the view's live controller.

```rust
impl ContentRules {
    pub fn apply(&self, view: &WebView) -> Result<(), String> {
        unsafe { view.manager().addContentRuleList(&self.list) };
        Ok(())
    }
}
```

### Compiling

WebKit's default rule-list store compiles the JSON asynchronously and calls
a completion block with either the compiled list or an error. As on Linux,
`compile_content_rules` blocks until then, with no clock and no time limit:
each turn it takes the outcome if the completion has left one, and
otherwise runs the main thread's run loop once in its default mode, which
sleeps until an input source (the completion's delivery among them) is
handled. Its limit date is `distantFuture`, so the run loop gives up on no
clock. The store is a main-thread object, so the function refuses to run
anywhere else.

Unchecked on a Mac: that `runMode:beforeDate:` returns
once the completion has been delivered, rather than going on to wait for
another source, is expected from how the main run loop serves the main
dispatch queue, not observed.

`store_dir` is unused on macOS: WebKit keeps compiled lists itself.

```rust
pub fn compile_content_rules(rules_json: &str, _store_dir: &Path) -> Result<ContentRules, String> {
    let mtm = MainThreadMarker::new().ok_or("content rules must be installed on the main thread")?;
    let store = unsafe { WKContentRuleListStore::defaultStore(mtm) }.ok_or("no content rule list store")?;
    let identifier = NSString::from_str("untitled-request-policy");
    let source = NSString::from_str(rules_json);
    let result: Rc<RefCell<Option<Result<Retained<WKContentRuleList>, String>>>> = Rc::new(RefCell::new(None));
    let block: RcBlock<dyn Fn(*mut WKContentRuleList, *mut NSError)> = {
        let result = result.clone();
        RcBlock::new(move |list: *mut WKContentRuleList, error: *mut NSError| {
            let outcome = if let Some(list) = unsafe { Retained::retain(list) } {
                Ok(list)
            } else if let Some(error) = unsafe { error.as_ref() } {
                Err(error.localizedDescription().to_string())
            } else {
                Err("content rules did not compile".to_string())
            };
            *result.borrow_mut() = Some(outcome);
        })
    };
    unsafe {
        store.compileContentRuleListForIdentifier_encodedContentRuleList_completionHandler(
            Some(&identifier),
            Some(&source),
            Some(&*block),
        );
    }
    let run_loop = NSRunLoop::currentRunLoop();
    let forever = NSDate::distantFuture();
    let mode = unsafe { NSDefaultRunLoopMode };
    loop {
        if let Some(outcome) = result.take() {
            return Ok(ContentRules { list: outcome? });
        }
        run_loop.runMode_beforeDate(mode, &forever);
    }
}
```

## Hardening a content view

Nothing is needed on macOS: `harden_content_view` does nothing. wry turns
element full screen on for every view; which page may use it is
`allow_full_screen` (under "Full screen"). The Linux
version stops a page's `window.close()` from destroying the view; nothing
here does the same on macOS.

```rust
pub fn harden_content_view(_view: &WebView) {}
```

## Full screen

A page may go full screen (D20), but only the page that is shown and has
the focus, as on Linux. WebKit does the work: on macOS it moves the page
into a full-screen window of its own, and back when full screen ends. All
of this section is unchecked on a Mac: it was written to match the Linux
version and has never been compiled.

**Only the shown, focused page.** As on Linux, the refusal is the
engine's own setting, element full screen in the view's preferences, which
`main.rs` turns on only for the page that may go full screen
(`allow_full_screen`), the same way wry turns it on: through the public
setter on macOS 12.3 and later, and through the `fullScreenEnabled` key
before that. Whether changing the preferences reached through
`configuration()` after the view is built takes effect, and whether the
page then sees its request refused, is unchecked on a Mac. As a backstop,
when the state shows a page entering or in full screen and `allow` says
no, the page is taken out again at once, with the same exit script Esc
uses (below), and nothing is reported, so `main.rs` changes nothing.

```rust
pub fn allow_full_screen(view: &WebView, on: bool) {
    unsafe {
        let preferences = view.webview().configuration().preferences();
        if preferences.respondsToSelector(sel!(setElementFullscreenEnabled:)) {
            preferences.setElementFullscreenEnabled(on);
        } else {
            let value = NSNumber::numberWithBool(on);
            let value: &objc2::runtime::AnyObject = &value;
            preferences.setValue_forKey(Some(value), ns_string!("fullScreenEnabled"));
        }
    }
}
```

**An unchecked risk in the layout.** While a page is full screen,
`main.rs` sets that view's bounds to the whole window
(`arrange_full_screen`), as on Linux. On macOS WebKit has moved the view
into its own full-screen window by then, and whether setting its frame
there disturbs WebKit's layout, or where the view lands when WebKit puts
it back, is unchecked on a Mac.

What `main.rs` hears of full screen, as on Linux: a page entering it,
leaving it, and, while it is in it, every key other than Esc.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FullScreen {
    Entered,
    Left,
    KeyPressed,
}
```

**Following the state.** WKWebView publishes `fullscreenState` (macOS 13
and later): 0 not full screen, 1 entering, 2 full screen, 3 leaving. It is
followed with KVO, by an observer of the same class the address watch uses
(`UntitledUrlObserver`, below), which reports `Entered` when the state
becomes 2 and `Left` when it becomes 0. `FullScreenWatch` keeps the
observer, and removes it when dropped, as `UrlWatch` does, but only if it
was added: removing an observer that was never added raises an exception.
Before macOS 13 the property doesn't exist, the observer isn't added,
nothing is reported, and the page goes full screen with no notice and
without the shown-and-focused check; that gap is accepted until it is
checked.

```rust
pub struct FullScreenWatch {
    observer: Retained<UrlObserver>,
    added: bool,
}
```

```rust
impl Drop for FullScreenWatch {
    fn drop(&mut self) {
        if !self.added {
            return;
        }
        unsafe {
            self.observer.ivars().webview.removeObserver_forKeyPath(&self.observer, &NSString::from_str("fullscreenState"));
        }
    }
}
```

`watch_full_screen` follows the state, as above, and watches the keys, as
below. At 44 lines it is over the guide of about 40 for a function's
length, and is left unsplit until this file can be compiled on a Mac.

```rust
impl Container {
    pub fn watch_full_screen(
        &self,
        view: &WebView,
        allow: impl Fn() -> bool + 'static,
        on: impl Fn(FullScreen) + 'static,
    ) -> FullScreenWatch {
        let webview: Retained<WKWebView> = Retained::into_super(view.webview());
        let on = Rc::new(on);
        let active = Rc::new(std::cell::Cell::new(false));
        let weak = objc2::rc::Weak::from_retained(&webview);
        let (on_state, state_active) = (on.clone(), active.clone());
        let on_change = move || {
            let Some(webview) = weak.load() else { return };
            let state: isize = unsafe { msg_send![&*webview, fullscreenState] };
            match state {
                1 | 2 if !state_active.get() && !allow() => exit_full_screen(&webview),
                2 if !state_active.get() => {
                    state_active.set(true);
                    on_state(FullScreen::Entered);
                }
                0 if state_active.get() => {
                    state_active.set(false);
                    on_state(FullScreen::Left);
                }
                _ => {}
            }
        };
        let ivars = UrlObserverIvars { webview: webview.clone(), on_change: Box::new(on_change) };
        let observer = UrlObserver::alloc().set_ivars(ivars);
        let observer: Retained<UrlObserver> = unsafe { msg_send![super(observer), init] };
        let added = webview.respondsToSelector(sel!(fullscreenState));
        if added {
            unsafe {
                webview.addObserver_forKeyPath_options_context(
                    &observer,
                    &NSString::from_str("fullscreenState"),
                    NSKeyValueObservingOptions::New,
                    std::ptr::null_mut(),
                );
            }
        }
        watch_keys(&webview, active, on);
        FullScreenWatch { observer, added }
    }
}
```

**Esc always exits.** WebKit's full-screen window leaves full screen on
Esc itself. As on Linux the browser doesn't rely on that alone, nor on
the keyboard being in that page: a local event monitor sees every key
press in any of the browser's windows before AppKit handles it, whichever
view has the keyboard, and on Esc while the page is full screen it also
asks the document to leave full screen (`exit_full_screen`). The key then
goes on unchanged. Every other key pressed while the page is full screen
is reported as `KeyPressed`, the user's action that ends the notice (D57).
The monitor holds the view weakly and removes itself once the view is
gone, as the click monitor does (`on_click`).

```rust
fn watch_keys(webview: &Retained<WKWebView>, active: Rc<std::cell::Cell<bool>>, on: Rc<dyn Fn(FullScreen)>) {
    let weak = objc2::rc::Weak::from_retained(webview);
    let monitor: Rc<std::cell::Cell<*mut AnyObject>> = Rc::new(std::cell::Cell::new(std::ptr::null_mut()));
    let mine = monitor.clone();
    let block = RcBlock::new(move |event: NonNull<AnyObject>| -> *mut AnyObject {
        let Some(webview) = weak.load() else {
            let m = mine.replace(std::ptr::null_mut());
            if !m.is_null() {
                let _: () = unsafe { msg_send![objc2::class!(NSEvent), removeMonitor: m] };
            }
            return event.as_ptr();
        };
        if !active.get() {
            return event.as_ptr();
        }
        let key: u16 = unsafe { msg_send![event.as_ref(), keyCode] };
        if key == 53 {
            exit_full_screen(&webview);
        } else {
            on(FullScreen::KeyPressed);
        }
        event.as_ptr()
    });
    let key_down: u64 = 1 << 10;
    monitor.set(unsafe { msg_send![objc2::class!(NSEvent), addLocalMonitorForEventsMatchingMask: key_down, handler: &*block] });
}
```

A page leaves full screen when its document is asked to, by a script in a
content world of the browser's own, `untitled-full-screen`, whose
`document.exitFullscreen` a page's script can't replace (macOS 11 and
later).

```rust
fn exit_full_screen(webview: &WKWebView) {
    unsafe {
        let world: *mut AnyObject =
            msg_send![objc2::class!(WKContentWorld), worldWithName: &*NSString::from_str("untitled-full-screen")];
        let script = NSString::from_str("void (document.fullscreenElement && document.exitFullscreen().catch(() => {}))");
        let _: () = msg_send![
            webview,
            evaluateJavaScript: &*script,
            inFrame: std::ptr::null::<AnyObject>(),
            inContentWorld: world,
            completionHandler: std::ptr::null::<AnyObject>()
        ];
    }
}
```

### The notice

While a page is full screen, the only thing of the browser's on screen is
a short notice saying Esc exits (D20). On macOS the page is then in
WebKit's own full-screen window, which is the key window, so the notice is
a plain label (`NSTextField`) added to that window's content view, centred
near its top, in the bar's notice colours. `None` removes it. No timer
removes it: `main.rs` does, at the user's next action or when full screen
ends (D57).

```rust
impl Container {
    pub fn full_screen_notice(&self, text: Option<&str>) {
        if let Some(old) = self.notice.borrow_mut().take() {
            let _: () = unsafe { msg_send![&*old, removeFromSuperview] };
        }
        let Some(text) = text else { return };
        unsafe {
            let app: *mut AnyObject = msg_send![objc2::class!(NSApplication), sharedApplication];
            let window: *mut AnyObject = msg_send![app, keyWindow];
            if window.is_null() {
                return;
            }
            let content: *mut AnyObject = msg_send![window, contentView];
            let label: Option<Retained<AnyObject>> =
                msg_send![objc2::class!(NSTextField), labelWithString: &*NSString::from_str(text)];
            let Some(label) = label else { return };
            let colour = |r: f64, g: f64, b: f64| -> *mut AnyObject {
                msg_send![objc2::class!(NSColor), colorWithSRGBRed: r, green: g, blue: b, alpha: 1.0f64]
            };
            let _: () = msg_send![&*label, setDrawsBackground: true];
            let _: () = msg_send![&*label, setBackgroundColor: colour(1.0, 0.957, 0.898)];
            let _: () = msg_send![&*label, setTextColor: colour(0.478, 0.29, 0.0)];
            let _: () = msg_send![&*label, sizeToFit];
            let frame: NSRect = msg_send![&*label, frame];
            let size = frame.size;
            let bounds: NSRect = msg_send![content, bounds];
            let x = ((bounds.size.width - size.width) / 2.0).max(0.0);
            let y = bounds.size.height - size.height - 16.0;
            let _: () = msg_send![&*label, setFrameOrigin: NSPoint::new(x, y)];
            let _: () = msg_send![content, addSubview: &*label];
            *self.notice.borrow_mut() = Some(label);
        }
    }
}
```

`place_full_screen_notice` centres it again across the content view it is
in; the `width` `main.rs` passes is its own window's, not WebKit's
full-screen window's, so it isn't used here.

```rust
impl Container {
    pub fn place_full_screen_notice(&self, _width: u32) {
        let notice = self.notice.borrow();
        let Some(label) = notice.as_ref() else { return };
        unsafe {
            let content: *mut AnyObject = msg_send![&**label, superview];
            if content.is_null() {
                return;
            }
            let frame: NSRect = msg_send![&**label, frame];
            let bounds: NSRect = msg_send![content, bounds];
            let x = ((bounds.size.width - frame.size.width) / 2.0).max(0.0);
            let y = bounds.size.height - frame.size.height - 16.0;
            let _: () = msg_send![&**label, setFrameOrigin: NSPoint::new(x, y)];
        }
    }
}
```

## Watching the address and history

As on Linux, `main.rs` needs to hear whenever a page's address changes,
including changes a page makes without loading (`history.pushState`, a
hash change), and whenever it can newly go back or forward. WKWebView
publishes these as the properties `URL`, `canGoBack` and `canGoForward`,
which can be followed with key-value observation (KVO): the watch
registers an observer (below) for each of the `WATCHED` keys of this view.
Unchecked on a Mac.

```rust
pub fn install_url_watch(view: &WebView, on_change: impl Fn() + 'static) -> UrlWatch {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let observer = UrlObserver::alloc().set_ivars(UrlObserverIvars { webview, on_change: Box::new(on_change) });
    let observer: Retained<UrlObserver> = unsafe { msg_send![super(observer), init] };
    for key in WATCHED {
        unsafe {
            observer.ivars().webview.addObserver_forKeyPath_options_context(
                &observer,
                &NSString::from_str(key),
                NSKeyValueObservingOptions::New,
                std::ptr::null_mut(),
            );
        }
    }
    UrlWatch { observer }
}
```

KVO doesn't retain its observers, so the watch must keep the observer
alive for as long as it is registered. `UrlWatch` holds it, and `main.rs`
keeps the `UrlWatch` beside the view it watches. Dropping the watch
unregisters the observer from every key before the observer itself is
released.

```rust
pub struct UrlWatch {
    observer: Retained<UrlObserver>,
}
```

```rust
impl Drop for UrlWatch {
    fn drop(&mut self) {
        for key in WATCHED {
            unsafe {
                self.observer.ivars().webview.removeObserver_forKeyPath(&self.observer, &NSString::from_str(key));
            }
        }
    }
}
```

```rust
const WATCHED: [&str; 3] = ["URL", "canGoBack", "canGoForward"];
```

KVO reports changes by calling a method on an observer object, so the
watch defines a small Objective-C class, `UntitledUrlObserver`. It holds the
view it watches and the callback, and calls the callback on any change to
any of the properties it is registered for: it is registered for those
keys of that view only, so it doesn't look at which one changed.

```rust
struct UrlObserverIvars {
    webview: Retained<WKWebView>,
    on_change: Box<dyn Fn()>,
}
```

```rust
define_class!(
    #[unsafe(super(NSObject))]
    #[name = "UntitledUrlObserver"]
    #[ivars = UrlObserverIvars]
    struct UrlObserver;

    impl UrlObserver {
        #[unsafe(method(observeValueForKeyPath:ofObject:change:context:))]
        fn observe_value_for_key_path(
            &self,
            _key_path: Option<&NSString>,
            _object: Option<&AnyObject>,
            _change: Option<&NSDictionary<NSKeyValueChangeKey, AnyObject>>,
            _context: *mut c_void,
        ) {
            (self.ivars().on_change)();
        }
    }

    unsafe impl NSObjectProtocol for UrlObserver {}
);
```

## Stopping a load

The bar's stop button ends the focused page's load.

```rust
pub fn stop(view: &WebView) {
    unsafe { view.webview().stopLoading() };
}
```

## Waking the event loop

Nothing to do on macOS: tao's loop wakes itself for
`ControlFlow::WaitUntil`. The function exists so that `main.rs` can call it
on every platform. As on Linux, it exists only in a `test-hooks` build,
since only the test hooks wake the loop at a deadline.

```rust
#[cfg(feature = "test-hooks")]
pub fn wake_at(_deadline: std::time::Instant) {}
```

## Termination signals

As on Linux, SIGTERM, SIGINT and SIGHUP make the browser save and exit
cleanly, from the very start: `catch_termination` installs the handlers
first thing in `main.rs`, and `Termination::on` later gives the function to
call, which sends the event loop a quit event. A signal that came before
`on` is remembered, and `on` calls the function at once for it.

`Termination` holds what the two steps share, as on Linux, behind a mutex,
since here a thread of its own reads the signals (below).

```rust
#[derive(Default)]
struct TerminationState {
    requested: bool,
    quit: Option<Box<dyn Fn() + Send>>,
}
```

```rust
pub struct Termination {
    state: std::sync::Arc<std::sync::Mutex<TerminationState>>,
}
```

There is no GLib here, so this uses a self-pipe. A signal handler may do
almost nothing safely, so the handler only writes one byte to a pipe. A
thread of its own blocks reading the other end and, for each byte, calls
the function (or remembers the request, if there is none yet); the function
only sends an event through the event loop's proxy, which may be done from
any thread. Nothing polls or waits on a clock: the thread sleeps in `read`
until a byte arrives. A read interrupted by a signal is retried; any other
failure ends the thread.

The handler keeps `errno` as it found it, since it interrupts whatever the
thread was doing, and the write end of the pipe is non-blocking, so a
handler can never block on a full pipe (a byte that doesn't fit is not
needed: one already waiting will wake the thread). Both ends are closed on
`exec`, so a shell the browser starts doesn't inherit them. The handler
finds the pipe through `WRITE_END`, set before the handlers are installed.
Installed with `libc::signal`, the handlers restart interrupted system
calls (BSD semantics, as macOS gives).

The `fcntl` calls' results are not checked. They act on descriptors `pipe`
has just returned, so they are expected not to fail.

Unchecked on a Mac, since this file isn't built here: that `fcntl` with
these commands can fail on such descriptors only with `EBADF`, so it
doesn't fail here; that the file compiles
(the `libc` names used, `__error` among them); that a signal sent to the
running browser makes it save and exit with status 0; and that a signal
arriving before the event loop runs works too, which relies on tao queuing
the proxy's event before `NSApp` has finished launching and delivering it
once the loop starts.

At 50 lines `catch_termination` is over the guide of about 40 for a
function's length, and is left unsplit until this file can be compiled on
a Mac.

```rust
pub fn catch_termination() -> Termination {
    use std::sync::atomic::{AtomicI32, Ordering};
    static WRITE_END: AtomicI32 = AtomicI32::new(-1);
    extern "C" fn on_signal(_signal: libc::c_int) {
        let saved = unsafe { *libc::__error() };
        let fd = WRITE_END.load(Ordering::Relaxed);
        if fd >= 0 {
            let byte = 1u8;
            unsafe { libc::write(fd, &byte as *const u8 as *const c_void, 1) };
        }
        unsafe { *libc::__error() = saved };
    }
    let state: std::sync::Arc<std::sync::Mutex<TerminationState>> = Default::default();
    let mut fds = [0 as libc::c_int; 2];
    if unsafe { libc::pipe(fds.as_mut_ptr()) } != 0 {
        eprintln!("termination signals can't be handled: {}", std::io::Error::last_os_error());
        return Termination { state };
    }
    let [read_end, write_end] = fds;
    unsafe {
        libc::fcntl(read_end, libc::F_SETFD, libc::FD_CLOEXEC);
        libc::fcntl(write_end, libc::F_SETFD, libc::FD_CLOEXEC);
        let flags = libc::fcntl(write_end, libc::F_GETFL);
        libc::fcntl(write_end, libc::F_SETFL, flags | libc::O_NONBLOCK);
    }
    WRITE_END.store(write_end, Ordering::Relaxed);
    let handler = on_signal as extern "C" fn(libc::c_int) as libc::sighandler_t;
    for signal in [libc::SIGTERM, libc::SIGINT, libc::SIGHUP] {
        unsafe { libc::signal(signal, handler) };
    }
    let thread_state = state.clone();
    std::thread::spawn(move || {
        let mut byte = 0u8;
        loop {
            let n = unsafe { libc::read(read_end, &mut byte as *mut u8 as *mut c_void, 1) };
            if n == 1 {
                let Ok(mut st) = thread_state.lock() else { return };
                match &st.quit {
                    Some(quit) => quit(),
                    None => st.requested = true,
                }
            } else if n < 0 && std::io::Error::last_os_error().kind() == std::io::ErrorKind::Interrupted {
                continue;
            } else {
                return;
            }
        }
    });
    Termination { state }
}
```

```rust
impl Termination {
    pub fn on(self, quit: impl Fn() + Send + 'static) {
        let Ok(mut st) = self.state.lock() else { return };
        if st.requested {
            quit();
        }
        st.quit = Some(Box::new(quit));
    }
}
```
