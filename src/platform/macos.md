# Platform: macOS (WKWebView)

On macOS the engine is WKWebView, reached through wry and, where wry doesn't
reach, through the `objc2` crates' bindings to WebKit and Foundation. wry
does more of the work here than on Linux: views are children of tao's
window, and wry's `set_bounds` places them with nothing more to do. Content
rules use `WKContentRuleListStore`, which compiles the same JSON as
WebKitGTK's filters (`content_rules.rs`).

macOS is built and tested by the Human, not by the Agent (D49): this file
isn't compiled where the rest is checked. Four parts below are marked as not
yet checked on a Mac.

This module offers no navigation hook or main-load hook. On macOS
`views.rs` uses wry's navigation handler instead, which reports the URL
alone, so the request policy works without redirect or form information
(`navigation.rs` describes how it stays conservative without them).

```rust
use std::cell::RefCell;
use std::ffi::c_void;
use std::path::Path;
use std::rc::Rc;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::runtime::{AnyObject, NSObject, NSObjectProtocol};
use objc2::{define_class, msg_send, sel, AllocAnyThread, DefinedClass, MainThreadMarker};
use objc2_foundation::{
    ns_string, NSDate, NSDefaultRunLoopMode, NSDictionary, NSError, NSKeyValueChangeKey, NSKeyValueCoding,
    NSKeyValueObservingOptions, NSNumber, NSObjectNSKeyValueObserverRegistration, NSRunLoop, NSString,
};
use objc2_web_kit::{WKContentRuleList, WKContentRuleListStore, WKWebView};
use tao::window::Window;
use wry::{WebView, WebViewBuilder, WebViewExtMacOS};
```

## The container

The container is the window itself: every view is built as a child of it.

```rust
pub struct Container {
    window: Rc<Window>,
}

impl Container {
    pub fn new(window: &Rc<Window>) -> Container {
        Container { window: window.clone() }
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        builder.build_as_child(&*self.window)
    }
}
```

## Hardening a content view

D20 refuses pages' requests to go full screen. wry turns element full
screen on for every view, so this turns it off again, the same way wry set
it: through the public setter on macOS 12.3 and later, and through the
`fullScreenEnabled` key before that.

Unchecked on a Mac: whether the preferences reached through
`configuration()` are the view's live ones, so that changing them after the
view is built has an effect. The manual check covers it.

The Linux version also stops a page's `window.close()` from destroying the
view; nothing here does the same on macOS.

```rust
pub fn harden_content_view(view: &WebView) {
    let webview = view.webview();
    unsafe {
        let preferences = webview.configuration().preferences();
        if preferences.respondsToSelector(sel!(setElementFullscreenEnabled:)) {
            preferences.setElementFullscreenEnabled(false);
        } else {
            let no = NSNumber::numberWithBool(false);
            let no: &objc2::runtime::AnyObject = &no;
            preferences.setValue_forKey(Some(no), ns_string!("fullScreenEnabled"));
        }
    }
}
```

## Where back and forward would go

As on Linux: the URL back or forward would load, from WebKit's own
per-view history (D50), or `None` if there is nowhere to go.

```rust
pub fn history_url(view: &WebView, back: bool) -> Option<String> {
    unsafe {
        let list = view.webview().backForwardList();
        let item = if back { list.backItem() } else { list.forwardItem() }?;
        Some(item.URL().absoluteString()?.to_string())
    }
}
```

## Placing a view

On macOS wry's `set_bounds` places the view, so there is nothing more to
do. The function exists so that `views.rs` can call it on every platform.

```rust
pub fn place(_view: &WebView, _x: i32, _y: i32, _width: i32, _height: i32) {}
```

## Watching the address and history

As on Linux, `main.rs` needs to hear whenever a page's address changes,
including changes a page makes without loading (`history.pushState`, a
hash change), and whenever it can newly go back or forward. WKWebView
publishes these as the properties `URL`, `canGoBack` and `canGoForward`,
which can be followed with key-value observation (KVO). Unchecked on a Mac.

KVO reports changes by calling a method on an observer object, so the
watch defines a small Objective-C class, `UntitledUrlObserver`. It holds the
view it watches and the callback, and calls the callback on any change to
any of the `WATCHED` properties: it is registered for those keys of that
view only, so it doesn't look at which one changed.

```rust
const WATCHED: [&str; 3] = ["URL", "canGoBack", "canGoForward"];

struct UrlObserverIvars {
    webview: Retained<WKWebView>,
    on_change: Box<dyn Fn()>,
}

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

KVO doesn't retain its observers, so the watch must keep the observer
alive for as long as it is registered. `UrlWatch` holds it, and `main.rs`
keeps the `UrlWatch` beside the view it watches. Dropping the watch
unregisters the observer from every key before the observer itself is
released.

```rust
pub struct UrlWatch {
    observer: Retained<UrlObserver>,
}

impl Drop for UrlWatch {
    fn drop(&mut self) {
        for key in WATCHED {
            unsafe {
                self.observer.ivars().webview.removeObserver_forKeyPath(&self.observer, &NSString::from_str(key));
            }
        }
    }
}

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
has just returned, so the only failure they document for these commands,
`EBADF`, can't happen; and if one failed anyway, the cost would be a
descriptor inherited by a shell or a handler that could block, not a lost
signal.

Unchecked on a Mac, since this file isn't built here: that it compiles
(the `libc` names used, `__error` among them); that a signal sent to the
running browser makes it save and exit with status 0; and that a signal
arriving before the event loop runs works too, which relies on tao queuing
the proxy's event before `NSApp` has finished launching and delivering it
once the loop starts.

```rust
#[derive(Default)]
struct TerminationState {
    requested: bool,
    quit: Option<Box<dyn Fn() + Send>>,
}

pub struct Termination {
    state: std::sync::Arc<std::sync::Mutex<TerminationState>>,
}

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

## Stopping a load

```rust
pub fn stop(view: &WebView) {
    unsafe { view.webview().stopLoading() };
}
```

## Content rules

As on Linux, the request policy's content-blocking rules (D20,
`content_rules.rs`) are compiled once at launch and added to every content
view before it loads anything, and the browser exits if they don't compile.
Here the compiled form is a `WKContentRuleList`, added to the view's user
content controller. `view.manager()` is wry's handle on the view's live
controller.

```rust
pub struct ContentRules {
    list: Retained<WKContentRuleList>,
}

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
