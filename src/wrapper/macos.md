# Wrapper: macOS (WKWebView)

This is the wrapper's macOS document (`WHAT.md`, "The four parts"): the
platform code behind the boundary that `wrapper/mod.md` describes, in the
order that document lists it, the same order as `linux.md`.

On macOS the engine is WKWebView, reached through wry and, where wry doesn't
reach, through the `objc2` crates' bindings to WebKit and Foundation. wry
does more of the work here than on Linux: views are children of tao's
window, and wry's `set_bounds` places them with nothing more to do. Content
rules use `WKContentRuleListStore`, which compiles the same JSON as
WebKitGTK's filters (`viewer.md`). The block lists are downloaded with Foundation's
`NSURLSession` (`fetch`).

macOS is built and tested by the Human, not by the Agent (D49): this file
isn't compiled where the rest is checked. The parts not yet checked on a
Mac say so.

Nothing reports a content view's failed main-frame load here: WKWebView's
navigation delegate belongs to wry, which reports only commits and finished
loads (`build_content`). Whether a view is loading is WKWebView's own
`isLoading` (`is_loading`).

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
    ns_string, NSData, NSDate, NSDefaultRunLoopMode, NSDictionary, NSError, NSHTTPURLResponse, NSKeyValueChangeKey,
    NSKeyValueObservingOptions, NSNumber, NSObjectNSKeyValueCoding, NSObjectNSKeyValueObserverRegistration, NSPoint,
    NSRect, NSRunLoop, NSString, NSURL, NSURLResponse, NSURLSession,
};
use objc2_web_kit::{WKContentRuleList, WKContentRuleListStore, WKWebView};
use tao::window::Window;
use untitled::ui::Rect;
use wry::{WebView, WebViewBuilder, WebViewExtMacOS};

use super::FullScreen;
```

## The container

The container is the window itself: every view is built as a child of it.

```rust
pub struct Container {
    window: Rc<Window>,
}
```

```rust
impl Container {
    pub fn new(window: &Rc<Window>) -> Container {
        Container { window: window.clone() }
    }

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
Nothing reports the main frame's failed load, so `on_failed` is never
called, and a failed load leaves the user's mark until the next commit
(`ui.md`, B9).

```rust
pub fn build_content(
    container: &Container,
    builder: WebViewBuilder,
    _on_failed: impl Fn() + 'static,
) -> wry::Result<WebView> {
    container.build(builder)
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
The block lists' rules are compiled by the helper process into the same
store (D137) and attached to each view by the trust of the page it is
loading (`watch_blocking`, D107). Everything under this heading mirrors
`linux.md` and is unchecked on a Mac.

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

### The store

`store_dir` is unused on macOS: WebKit keeps compiled lists itself, in
the app's default store, which the helper, the same program, shares. The
store is a main-thread object. `outcome` turns WebKit's answer, a list or
an error, into a result.

```rust
fn store() -> Result<Retained<WKContentRuleListStore>, String> {
    let mtm = MainThreadMarker::new().ok_or("content rules must be handled on the main thread")?;
    unsafe { WKContentRuleListStore::defaultStore(mtm) }.ok_or_else(|| "no content rule list store".to_string())
}
```

```rust
fn outcome(list: *mut WKContentRuleList, error: *mut NSError) -> Result<ContentRules, String> {
    if let Some(list) = unsafe { Retained::retain(list) } {
        Ok(ContentRules { list })
    } else if let Some(error) = unsafe { error.as_ref() } {
        Err(error.localizedDescription().to_string())
    } else {
        Err("content rules did not compile".to_string())
    }
}
```

`start` begins a compile (with `save`) or a load of the identifier's
list, and calls `done` with the outcome from WebKit's completion block,
which WebKit calls on the main thread. The block may be called only once,
so `done` is taken out of it the first time.

```rust
fn start(identifier: &str, save: Option<&str>, done: Box<dyn FnOnce(Result<ContentRules, String>)>) -> Result<(), String> {
    let store = store()?;
    let identifier = NSString::from_str(identifier);
    let done = RefCell::new(Some(done));
    let block: RcBlock<dyn Fn(*mut WKContentRuleList, *mut NSError)> =
        RcBlock::new(move |list: *mut WKContentRuleList, error: *mut NSError| {
            if let Some(done) = done.borrow_mut().take() {
                done(outcome(list, error));
            }
        });
    unsafe {
        match save {
            Some(json) => store.compileContentRuleListForIdentifier_encodedContentRuleList_completionHandler(
                Some(&identifier),
                Some(&NSString::from_str(json)),
                Some(&*block),
            ),
            None => store.lookUpContentRuleListForIdentifier_completionHandler(Some(&identifier), Some(&*block)),
        }
    }
    Ok(())
}
```

### Compiling and loading

As on Linux, `compile_content_rules` and `load_content_rules` block until
WebKit answers, through `wait`.

```rust
pub fn compile_content_rules(rules_json: &str, _store_dir: &Path, identifier: &str) -> Result<ContentRules, String> {
    wait(|done| start(identifier, Some(rules_json), done))
}
```

```rust
pub fn load_content_rules(_store_dir: &Path, identifier: &str) -> Result<ContentRules, String> {
    wait(|done| start(identifier, None, done))
}
```

The wait has no clock and no time limit: each turn it takes the outcome if
the completion has left one, and otherwise runs the main thread's run loop
once in its default mode, which sleeps until an input source (the
completion's delivery among them) is handled. Its limit date is
`distantFuture`, so the run loop gives up on no clock.

Unchecked on a Mac: that `runMode:beforeDate:` returns
once the completion has been delivered, rather than going on to wait for
another source, is expected from how the main run loop serves the main
dispatch queue, not observed; and that the helper, a process with no
window, has a store and a run loop that serve it.

```rust
fn wait(begin: impl FnOnce(Box<dyn FnOnce(Result<ContentRules, String>)>) -> Result<(), String>) -> Result<ContentRules, String> {
    let result: Rc<RefCell<Option<Result<ContentRules, String>>>> = Rc::new(RefCell::new(None));
    let answer = result.clone();
    begin(Box::new(move |outcome| *answer.borrow_mut() = Some(outcome)))?;
    let run_loop = NSRunLoop::currentRunLoop();
    let forever = NSDate::distantFuture();
    let mode = unsafe { NSDefaultRunLoopMode };
    loop {
        if let Some(outcome) = result.take() {
            return outcome;
        }
        run_loop.runMode_beforeDate(mode, &forever);
    }
}
```

`load_content_rules_later` loads a list without waiting, and
`forget_content_rules` removes one from the store, as on Linux.

```rust
pub fn load_content_rules_later(
    _store_dir: &Path,
    identifier: &str,
    done: impl FnOnce(Result<ContentRules, String>) + 'static,
) -> Result<(), String> {
    start(identifier, None, Box::new(done))
}
```

```rust
pub fn forget_content_rules(_store_dir: &Path, identifier: &str) {
    let Ok(store) = store() else { return };
    let block: RcBlock<dyn Fn(*mut NSError)> = RcBlock::new(|_error: *mut NSError| {});
    unsafe { store.removeContentRuleListForIdentifier_completionHandler(Some(&NSString::from_str(identifier)), Some(&*block)) };
}
```

### The lists' rules, by the page's trust

As on Linux, `watch_blocking` keeps a view's lists' rules in step with
its address, asking `decide` on every change and swapping the list it
attached when the answer differs; `refresh` asks again. The address is
WKWebView's `URL`, followed by the same key-value observation as the
address watch (`install_url_watch`), which reports synchronously, as the
change happens. Unchecked on a Mac: that `URL` changes when a load starts,
before the page's subresources are requested, as WebKitGTK's `uri` does.
Not yet mirrored: Linux keeps the rules of the page still showing until
the new one commits (`linux.md`), which needs the commit, and here that is
reported only to wry's delegate; until the Mac session adds it, an
untrusted page here is judged by the address being loaded alone, so a
typed trusted address unblocks it before the new page commits.

```rust
pub type Decide = Rc<dyn Fn(&str) -> Option<Rc<ContentRules>>>;
```

```rust
pub struct BlockWatch {
    state: Rc<Blocking>,
    _watch: UrlWatch,
}
```

```rust
struct Blocking {
    webview: Retained<WKWebView>,
    manager: Retained<objc2_web_kit::WKUserContentController>,
    decide: Decide,
    attached: RefCell<Option<Rc<ContentRules>>>,
}
```

```rust
pub fn watch_blocking(view: &WebView, decide: Decide) -> BlockWatch {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let state = Rc::new(Blocking { webview, manager: view.manager(), decide, attached: RefCell::new(None) });
    let on_change = state.clone();
    let watch = install_url_watch(view, move || on_change.update());
    state.update();
    BlockWatch { state, _watch: watch }
}
```

```rust
impl BlockWatch {
    pub fn refresh(&self) {
        self.state.update();
    }
}
```

```rust
impl Blocking {
    fn update(&self) {
        let url = unsafe { self.webview.URL() };
        let url = url.and_then(|u| u.absoluteString()).map(|s| s.to_string()).unwrap_or_default();
        let want = (self.decide)(&url);
        let mut attached = self.attached.borrow_mut();
        let same = match (&*attached, &want) {
            (Some(a), Some(b)) => Rc::ptr_eq(a, b),
            (None, None) => true,
            _ => false,
        };
        if same {
            return;
        }
        if let Some(old) = attached.take() {
            unsafe { self.manager.removeContentRuleList(&old.list) };
        }
        if let Some(new) = &want {
            unsafe { self.manager.addContentRuleList(&new.list) };
        }
        *attached = want;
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
the focus, as on Linux. WebKit does the work (D66): on macOS it moves the
page's view into a full-screen window of its own, and back when full
screen ends, and leaves full screen on Esc itself. The browser adds
nothing to that but the check below and telling `main.rs`. All of this
section is unchecked on a Mac: it was written to match the Linux version
and has never been compiled.

**Only the shown, focused page.** As on Linux, the refusal is the
engine's own setting, element full screen in the view's preferences, which
`main.rs` turns on only for the page that may go full screen
(`allow_full_screen`), the same way wry turns it on: through the public
setter on macOS 12.3 and later, and through the `fullScreenEnabled` key
before that. Whether changing the preferences reached through
`configuration()` after the view is built takes effect, and whether the
page then sees its request refused, is unchecked on a Mac. As a backstop,
when the state shows a page entering or in full screen and `allow` says
no, the page is taken out again at once (`exit_full_screen`, below), and
nothing is reported, so `main.rs` changes nothing.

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

**Following the state.** WKWebView publishes `fullscreenState` (macOS 13
and later): 0 not full screen, 1 entering, 2 full screen, 3 leaving. It is
followed with KVO, by an observer of the same class the address watch uses
(`UntitledUrlObserver`, below), which reports `Entered` when the state
leaves 0 (entering or full screen) and `Left` when it is back to 0. From
the moment WebKit starts moving the page into its full-screen window until
it has put it back, the page's view is WebKit's, and while it moves it is
in no window at all; reporting the whole span keeps `main.rs` from placing
it then. Placing it then is what quit the browser in the first macOS check:
a page that left full screen and at once asked again was placed while it
belonged to no window, and wry's `set_bounds` panics on that. `FullScreenWatch` keeps the
observer, and removes it when dropped, as `UrlWatch` does, but only if it
was added: removing an observer that was never added raises an exception.
Before macOS 13 the property doesn't exist, the observer isn't added,
nothing is reported, and the page goes full screen without the backstop;
that gap is accepted until it is checked.

`FULL_SCREEN_OWN_WINDOW` tells `main.rs` that WebKit moves the page to a
window of its own, so `main.rs` leaves the main window's layout as it is
and doesn't touch that page's view while it is full screen. Unchecked on a
Mac: that arranging the other views meanwhile, and again when full screen
ends, doesn't disturb where WebKit puts the view back.

```rust
pub const FULL_SCREEN_OWN_WINDOW: bool = true;
```

`in_own_full_screen_window` is WebKit's answer, at the moment it is asked,
to whether it holds a view for full screen: entering, in, or leaving it.
`main.rs` asks it before placing or focusing a view, rather than going by
the last `FullScreen` event it handled, because events arrive through the
event loop's queue and can be out of date by then. In the first macOS
check a page left full screen and at once asked to go back in; by the time
`main.rs` handled the `Left`, WebKit had already taken the view out of the
window again, and placing it made wry's `set_bounds` panic. Before macOS
13, where there is no `fullscreenState`, it says no.

```rust
pub fn in_own_full_screen_window(view: &WebView) -> bool {
    let webview = view.webview();
    if !webview.respondsToSelector(sel!(fullscreenState)) {
        return false;
    }
    let state: isize = unsafe { msg_send![&*webview, fullscreenState] };
    state != 0
}
```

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

```rust
impl Container {
    pub fn watch_full_screen(
        &self,
        view: &WebView,
        allow: impl Fn() -> bool + 'static,
        on: impl Fn(FullScreen) + 'static,
    ) -> FullScreenWatch {
        let webview: Retained<WKWebView> = Retained::into_super(view.webview());
        let active = std::cell::Cell::new(false);
        let weak = objc2::rc::Weak::from_retained(&webview);
        let on_change = move || {
            let Some(webview) = weak.load() else { return };
            let state: isize = unsafe { msg_send![&*webview, fullscreenState] };
            match state {
                1 | 2 if !active.get() && !allow() => exit_full_screen(&webview),
                1 | 2 if !active.get() => {
                    active.set(true);
                    on(FullScreen::Entered);
                }
                0 if active.get() => {
                    active.set(false);
                    on(FullScreen::Left);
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
        FullScreenWatch { observer, added }
    }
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

## Watching the address, history and loading

As on Linux, `main.rs` needs to hear whenever a page's address changes,
including changes a page makes without loading (`history.pushState`, a
hash change), whenever it can newly go back or forward, and whenever it
starts or stops loading. WKWebView publishes these as the properties
`URL`, `canGoBack`, `canGoForward` and `loading` (read as `isLoading`),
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
const WATCHED: [&str; 4] = ["URL", "canGoBack", "canGoForward", "loading"];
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

`current_url` is the view's address as WebKit has it, or empty before its
first page has committed, when WKWebView has none. It reads WKWebView's
own `URL` rather than wry's `url()`, which panics on a view with no
address (wry 0.57.1, `url_from_webview`); that panic quit the browser in
the first macOS check whenever the bar asked before a new page's first
commit.

```rust
pub fn current_url(view: &WebView) -> String {
    let url = unsafe { view.webview().URL() };
    url.and_then(|url| url.absoluteString()).map(|s| s.to_string()).unwrap_or_default()
}
```

`load_url` loads an address the browser was asked for. wry loads every
address with `loadRequest`, which WKWebView doesn't use for local files: a
typed `file:` address did nothing in the first macOS check. A `file:`
address is loaded with `loadFileURL:allowingReadAccessToURL:` instead,
letting the page read the folder it is in and everything below it, so a
local page shows its own images, stylesheets and scripts (the Human,
2026-11-14). An address that isn't a local file path goes to wry.

```rust
pub fn load_url(view: &WebView, url: &str) -> wry::Result<()> {
    let path = url::Url::parse(url).ok().filter(|u| u.scheme() == "file").and_then(|u| u.to_file_path().ok());
    let Some(folder) = path.as_ref().and_then(|p| p.parent()).and_then(|f| f.to_str()) else {
        return view.load_url(url);
    };
    let Some(file) = NSURL::URLWithString(&NSString::from_str(url)) else { return view.load_url(url) };
    let folder = NSURL::fileURLWithPath_isDirectory(&NSString::from_str(folder), true);
    unsafe { view.webview().loadFileURL_allowingReadAccessToURL(&file, &folder) };
    Ok(())
}
```

`is_loading` is the engine's own answer to whether a view is loading.
Unchecked on a Mac.

```rust
pub fn is_loading(view: &WebView) -> bool {
    unsafe { view.webview().isLoading() }
}
```

## Downloading

`fetch` downloads one file with the system's networking: Foundation's
shared `NSURLSession`, which keeps nothing of the web views' and sends no
WebKit User-Agent. It sends back the list's validators (`Validators`,
`wrapper/mod.md`) as the headers of a conditional request, and the request
ignores any copy the session's cache holds, so that a 304 is the server's
own answer and reaches `done` as one, rather than being answered from the
cache (expected of the URL loading system for a request that carries its
own conditional headers; unchecked).
It returns at once; `done` is called with what the server gave, or what
went wrong, from the session's own queue, which is why it must be `Send`
(it only sends an event to the event loop). A 304 is the list as it was
(`Fetched::Unchanged`); a 200 is a changed list, with the `ETag` and
`Last-Modified` the server gave. Any other response is a failure, and so
are, as on Linux, a response whose final address isn't HTTPS and a body
over `MAX_LIST_BYTES`. Both are judged once the task has ended, so unlike
on Linux a redirect to HTTP has been followed by then and an oversized
body has been held whole; stopping either sooner needs a session
delegate, left for the Mac session. The completion block may be called
only once, so `done` is taken out of it the first time. Unchecked on a
Mac, the conditional request included.

```rust
pub fn fetch(
    url: &str,
    validators: &super::Validators,
    done: impl FnOnce(Result<super::Fetched, String>) + Send + 'static,
) {
    let Some(address) = NSURL::URLWithString(&NSString::from_str(url)) else {
        return done(Err(format!("not an address: {url}")));
    };
    let request = objc2_foundation::NSMutableURLRequest::requestWithURL(&address);
    request.setCachePolicy(objc2_foundation::NSURLRequestCachePolicy::ReloadIgnoringLocalCacheData);
    if let Some(etag) = &validators.etag {
        request.setValue_forHTTPHeaderField(Some(&NSString::from_str(etag)), ns_string!("If-None-Match"));
    }
    if let Some(modified) = &validators.last_modified {
        request.setValue_forHTTPHeaderField(Some(&NSString::from_str(modified)), ns_string!("If-Modified-Since"));
    }
    let done = std::sync::Mutex::new(Some(done));
    let block: RcBlock<dyn Fn(*mut NSData, *mut NSURLResponse, *mut NSError)> =
        RcBlock::new(move |data: *mut NSData, response: *mut NSURLResponse, error: *mut NSError| {
            let Some(done) = done.lock().ok().and_then(|mut d| d.take()) else { return };
            let response = unsafe { response.as_ref() };
            let http = response.and_then(|r| r.downcast_ref::<NSHTTPURLResponse>());
            let status = http.map(|r| r.statusCode());
            let header = |name: &NSString| http.and_then(|r| r.valueForHTTPHeaderField(name)).map(|v| v.to_string());
            let https = response
                .and_then(|r| unsafe { r.URL() })
                .and_then(|u| u.scheme())
                .is_some_and(|s| s.to_string() == "https");
            done(match (unsafe { data.as_ref() }, unsafe { error.as_ref() }, status) {
                (_, Some(error), _) => Err(error.localizedDescription().to_string()),
                _ if !https => Err("a redirect away from HTTPS".to_string()),
                (_, None, Some(304)) => Ok(super::Fetched::Unchanged),
                (Some(data), None, Some(200)) if data.len() > super::MAX_LIST_BYTES => {
                    Err(format!("the list is over {} bytes", super::MAX_LIST_BYTES))
                }
                (Some(data), None, Some(200)) => Ok(super::Fetched::Changed {
                    body: data.to_vec(),
                    validators: super::Validators {
                        etag: header(ns_string!("ETag")),
                        last_modified: header(ns_string!("Last-Modified")),
                    },
                }),
                (_, None, status) => Err(format!("the server answered {status:?}")),
            });
        });
    let task = unsafe { NSURLSession::sharedSession().dataTaskWithRequest_completionHandler(&request, &*block) };
    task.resume();
}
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

## Fake capture devices

Not done on macOS: WKWebView has no public setting for fake capture
devices, so `mock_capture` does nothing. It exists, as `wake_at` does, only
in a test-hooks build.

```rust
#[cfg(feature = "test-hooks")]
pub fn mock_capture(_view: &WebView) {}
```

## Termination signals

As on Linux, SIGTERM, SIGINT and SIGHUP make the browser save and exit
cleanly, from the very start: `catch_termination` installs the handlers
first thing in `main.rs`, and `Termination::on` later gives the function to
call, which sends the event loop a quit event. A signal that came before
`on` is remembered, and `on` calls the function at once for it.

`Termination` holds what the two steps share, as on Linux, behind a mutex,
since here the signals are handled on another thread (below).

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

There is no GLib here, so each signal gets a dispatch signal source
(`dispatch2`), which libdispatch serves from the kernel's own signal
events, outside any signal handler. Following Apple's rule for such
sources, each signal's own action is first set to ignored, so the signal
no longer ends the process, and the source still sees it. That is done
first thing in `main`, so from then on these signals no longer end the
browser outright (D58). An ignored signal stays ignored in a program the
browser starts, but the shells don't inherit it: portable-pty resets
these signals to their default action before it starts a shell.

Each source's handler runs on a global dispatch queue, another thread. It
calls the function, or remembers the request if there is none yet; the
function only sends an event through the event loop's proxy, which may be
done from any thread. Nothing polls or waits on a clock. A source is
created suspended, so it is resumed once its handler is set. The sources
are kept for the life of the process, so each is deliberately never
released (`forget`).

One gap remains. libdispatch registers a resumed source with the kernel
asynchronously, on a thread of its own, so for a moment after a signal is
set to ignored its source may not yet see it: a signal in that moment, at
the very start of `main`, is ignored, neither ending the browser nor
quitting it. Nothing has changed by then that a save would write, but the
browser then goes on running rather than exiting with status 0. Closing
the gap would take a wait for the registration, which dispatch sources
don't report.

Unchecked on a Mac, since this file isn't built here: that it compiles
(the `dispatch2` 0.3 names used); that a signal sent to the running
browser makes it save and exit with status 0; and that a signal arriving
before the event loop runs works too, which relies on tao queuing the
proxy's event before `NSApp` has finished launching and delivering it once
the loop starts.

```rust
pub fn catch_termination() -> Termination {
    use dispatch2::{DispatchObject, DispatchSource};
    let state: std::sync::Arc<std::sync::Mutex<TerminationState>> = Default::default();
    for signal in [libc::SIGTERM, libc::SIGINT, libc::SIGHUP] {
        let shared = state.clone();
        let handler: RcBlock<dyn Fn()> = RcBlock::new(move || {
            let Ok(mut st) = shared.lock() else { return };
            match &st.quit {
                Some(quit) => quit(),
                None => st.requested = true,
            }
        });
        unsafe {
            libc::signal(signal, libc::SIG_IGN);
            let kind = (&raw const dispatch2::_dispatch_source_type_signal).cast_mut();
            let source = DispatchSource::new(kind, signal as usize, 0, None);
            source.set_event_handler_with_block(RcBlock::as_ptr(&handler));
            source.resume();
            std::mem::forget(source);
        }
    }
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

## Waking from sleep

On macOS the system's word that it has woken is the workspace's
`NSWorkspaceDidWakeNotification`, posted on `NSWorkspace`'s own
notification center (not the default one). `watch_wake` observes it and
calls `woke` for each one; nothing is called on going to sleep. The
observer is added on the main queue, so `woke` runs on the main thread;
it is `Send` all the same, as Apple asks of an observer's block. The
observer is kept for the life of the process, so it is deliberately never
removed (`forget`).

There is no bus to wait for here: once the observer is added, the wake
reaches the browser, and `listening` is told the source, `nsworkspace`,
and that it has a sender, always: the system posts the notification
itself.

The AppKit bindings come from `objc2-app-kit`, already in the tree through
tao, with its `NSWorkspace` feature turned on (Cargo.toml); that feature
only adds the bindings of AppKit's `NSWorkspace.h`, and neither it,
`NSWorkspace`'s `notificationCenter`, nor the notification is deprecated.

Unchecked on a Mac, since this file isn't built here: that it compiles
(the `objc2-app-kit` 0.3 names used); and that waking a Mac from sleep
runs each registered check once.

```rust
pub fn watch_wake(woke: impl Fn() + Send + 'static, listening: impl FnOnce(&'static str, bool) + 'static) {
    use objc2_app_kit::{NSWorkspace, NSWorkspaceDidWakeNotification};
    use objc2_foundation::{NSNotification, NSOperationQueue};
    let block: RcBlock<dyn Fn(NonNull<NSNotification>)> = RcBlock::new(move |_| woke());
    let center = NSWorkspace::sharedWorkspace().notificationCenter();
    let observer = unsafe {
        center.addObserverForName_object_queue_usingBlock(
            Some(NSWorkspaceDidWakeNotification),
            None,
            Some(&NSOperationQueue::mainQueue()),
            &block,
        )
    };
    std::mem::forget(observer);
    listening("nsworkspace", true);
}
```
