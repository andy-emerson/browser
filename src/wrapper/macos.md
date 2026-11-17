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
use std::cell::{Cell, RefCell};
use std::ffi::c_void;
use std::path::{Path, PathBuf};
use std::ptr::NonNull;
use std::rc::Rc;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::runtime::{AnyObject, NSObject, NSObjectProtocol, Sel};
use objc2::{define_class, msg_send, sel, AllocAnyThread, DefinedClass, MainThreadMarker, Message};
use objc2_foundation::{
    ns_string, NSDate, NSDefaultRunLoopMode, NSDictionary, NSError, NSHTTPURLResponse, NSKeyValueChangeKey,
    NSKeyValueObservingOptions, NSNumber, NSObjectNSKeyValueCoding, NSObjectNSKeyValueObserverRegistration, NSPoint,
    NSRect, NSRunLoop, NSString, NSURL, NSURLResponse, NSURLSession,
};
use objc2_foundation::{NSData, NSProgress, NSProgressReporting};
use objc2_web_kit::{WKContentRuleList, WKContentRuleListStore, WKDownload, WKWebView};
use tao::window::Window;
use untitled::ui::{DownloadEvent, DownloadState, Rect};
use wry::{WebView, WebViewBuilder, WebViewBuilderExtMacos, WebViewExtMacOS};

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
through which every navigation is checked, and wry's download hooks
(`download_hooks`, under "Downloads"). The view is built, and our piece put
in front of wry's delegates (`front_delegates`, under "In front of wry's
delegates"), so that its downloads are followed and a page closing its
window is heard (`on_close`), a new page's view as well. Then the
anchoring script is added (below), to every view, a new page's too, since
each has a user content controller of its own.
Nothing reports the main frame's failed load, so `on_failed` is never
called, and a failed load leaves the user's mark until the next commit
(`ui.md`, B9). The anchoring script is described in `wrapper/mod.md`
(D127).

A new page's view (`opener`, D126) is built on the configuration WebKit
gave for it, as wry 0.57.1 needs for a view it hands back: it shares the
opener's process and site-data store, which keeps the page's link to its
opener and its logins. It must not share the opener's settings, since
full screen is allowed for the focused page only (`allow_full_screen`).
Unlike Linux, where wry's way of building the view gives it settings of
its own, here the configuration WebKit gives is a copy of the opener's,
and a configuration's copy holds the same preferences object, not a copy
of it (as WebKit's `WKWebViewConfiguration` copies it), so a change to one
page's preferences would reach the other's. So the configuration is given
a copy of its preferences of its own before the view is built. The same
holds of its user content controller, which holds the scripts and the
content rules: a copy of the configuration shares the opener's. The block
lists' rules don't need a controller of the new page's own, since pages
tied by an opener share one blocking setting (D151, applied by their
`BlockGroup` to every controller in the group); the scripts do: shared,
the anchoring script added for every view (D127) would run twice in every
page of both views, and wry would add none of its own to the new view. So
the configuration is given a new, empty user content controller, which
carries the same scripts as any view's: wry adds its
own (its initialization scripts and IPC handler) to a controller no other
view of its uses, the browser adds the local-network guard's rules
(`ContentRules::apply`, from `main.rs`) and the anchoring script, and the
block watch's group the lists' rules. Unchecked on a Mac: that the preferences
are shared without this, and whether WebKit takes a new page's view built
on a configuration with other preferences and another user content
controller, keeping the page's link to its opener.

```rust
pub fn build_content(
    container: &Container,
    builder: WebViewBuilder,
    downloads: &Downloads,
    opener: Option<&wry::NewWindowFeatures>,
    _on_failed: impl Fn() + 'static,
) -> wry::Result<WebView> {
    let builder = match opener {
        None => builder,
        Some(o) => {
            let configuration = o.opener.target_configuration.clone();
            unsafe {
                let shared: Retained<AnyObject> = msg_send![&*configuration, preferences];
                let own: Retained<AnyObject> = msg_send![&*shared, copy];
                let _: () = msg_send![&*configuration, setPreferences: &*own];
                let controller: Retained<AnyObject> = msg_send![objc2::class!(WKUserContentController), new];
                let _: () = msg_send![&*configuration, setUserContentController: &*controller];
            }
            builder.with_webview_configuration(configuration)
        }
    };
    let view = container.build(builder)?;
    front_delegates(&view, downloads);
    add_anchoring(&view)?;
    Ok(view)
}
```

`created` is what WebKit is answered with for a new page's view: the view
itself, as wry hands it back. Unchecked on a Mac.

```rust
pub fn created(view: &WebView) -> wry::NewWindowResponse {
    wry::NewWindowResponse::Create { webview: Retained::into_super(view.webview()) }
}
```

The anchoring script is a `WKUserScript` added to the view's user content
controller (`view.manager()`, wry's handle on it), in a named
`WKContentWorld` (`worldWithName:`), which WebKit keeps apart from the
page's world. It is injected at document start, in every frame (not for
the main frame only: the click guard runs in each, and the script anchors
only in the top-level frame). No script message handler is added, in that
world or any other.

Unchecked on a Mac: this code has not been compiled or run, and needs the
`WKUserScript` and `WKContentWorld` features of `objc2-web-kit`
(`Cargo.toml`). The integration tests that check it are Linux's.

```rust
fn add_anchoring(view: &WebView) -> wry::Result<()> {
    use objc2_web_kit::{WKContentWorld, WKUserScript, WKUserScriptInjectionTime};
    let mtm = MainThreadMarker::new().ok_or(wry::Error::InitScriptError)?;
    unsafe {
        let world = WKContentWorld::worldWithName(&NSString::from_str(super::ANCHORING_WORLD), mtm);
        let script = WKUserScript::initWithSource_injectionTime_forMainFrameOnly_inContentWorld(
            mtm.alloc::<WKUserScript>(),
            &NSString::from_str(super::anchoring_script()),
            WKUserScriptInjectionTime::AtDocumentStart,
            false,
            &world,
        );
        view.manager().addUserScript(&script);
    }
    Ok(())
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
pub fn guard_drags(_view: &WebView, _on_refused: impl Fn() + 'static, _takes: Option<super::Drops>) {}
```

`watch_drops` does nothing on macOS: a drop on a page is seen only through
wry's drag-and-drop handler, which `wrapper/mod.md` gives the content view
for it (`watch_drop`), and no press or key ends the mark. Unchecked on a Mac.

```rust
pub fn watch_drops(_view: &WebView, _nav: Rc<std::cell::RefCell<untitled::ui::ViewNavigator>>) {}
```

A view given `takes` (the launcher, D118, D143) takes drops through wry's
drag-and-drop handler, which on macOS sits in the view's own dragging
methods and returns `true` to keep the drag from WebKit and the page.
At the drop it is given the paths of the files and folders dropped, in
the pasteboard's order, which go to `takes` as `file:` URLs. So, unlike on
Linux, a link or text dropped on the launcher is not taken: wry gives no
more than file paths, and nothing of where the drag started, so a drag
from one of our web pages is taken as one from outside (D147 isn't kept
here yet). All of this is unchecked on a Mac.

```rust
pub fn take_drops<'a>(builder: WebViewBuilder<'a>, takes: &super::Drops) -> WebViewBuilder<'a> {
    let takes = takes.clone();
    builder.with_drag_drop_handler(move |event| {
        if let wry::DragDropEvent::Drop { paths, .. } = event {
            let urls: Vec<String> =
                paths.iter().filter_map(|p| url::Url::from_file_path(p).ok()).map(String::from).collect();
            if !urls.is_empty() {
                takes(urls, false);
            }
        }
        true
    })
}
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

As on Linux (`linux.md`, the same heading), pages tied by an opener share
one blocking setting (D151), held by their `BlockGroup` and applied to
every view's user content controller in the group, a closed page's kept
too; and a page change that changes the group's setting never unblocks an
untrusted page (D149, A narrowed). None of this is checked on a Mac:

- **An address `main.rs` loads** (typed, or a saved row selected) goes
  through `prepare` first. Whatever the view shows and whatever the trust
  of either page (D151: no conditions), the old page is ended, the address
  counts for the page (and the group's setting is applied), and only then
  is it loaded, by the watch itself (`main.rs` is told not to); a second
  address asked for meanwhile takes the first one's place, as on Linux;
  each blank page is logged (`blank-page`). As on Linux (D151), the old
  page is ended by stopping the view's load and loading an empty document
  (`loadHTMLString:baseURL:` with nothing), whose commit ends the old
  document; the address is loaded once the empty page has finished, the
  same point as on Linux. If the empty page doesn't arrive, however its
  load ends, the typed address is dropped, and the view counts by the page
  it shows. No web process is ended, so a page opened from another page,
  which shares its process, keeps its opener. Nothing of the empty page is
  passed on to wry, so `main.rs` never hears of it: not its commit, nor
  its finish or failure (known by its `WKNavigation`), nor the cancelled
  provisional failure of the load `prepare` stopped (hidden from `prepare`
  until the empty page has finished or failed). Whether it stays in the
  view's back list is unchecked on a Mac.
- **Every other page change** counts only at the new page's commit
  (`webView:didCommitNavigation:`), so rules are lifted no earlier, and an
  untrusted page counts at once at the main frame's response
  (`webView:decidePolicyForNavigationResponse:`), whatever the group's
  setting.
- **A load that ends without a page** leaves the page showing; once the
  view stops loading (WKWebView's `loading`, followed by the address
  watch's key-value observation), the page counts by the page it shows
  again.
- **The page cache** can't be turned off: WKWebView has no public setting
  for it (Linux turns it off, `harden_content_view`). A page woken from it
  by back or forward is committed with `webView:didCommitNavigation:`
  (expected, unchecked), so its rules are set there, but it may run for a
  moment before.

wry is the view's navigation delegate and keeps WebKit's commit and
response calls to itself. So, as D124 asks, the view's one piece in front
of wry's delegates (`FrontDelegate`, under "In front of wry's delegates")
handles those two calls first and then passes them on to wry
(`decide_response` and `did_commit` there). `watch_blocking` puts nothing
of its own in front: it finds the view's front piece and gives it the
view's blocking state, as `on_close` gives it its callback. The front
piece holds the state weakly: the state holds the view, and the view
holds its front piece, so a strong hold would keep all three alive.

```rust
pub type Decide = Rc<dyn Fn(&str) -> Option<Rc<ContentRules>>>;
```

The group, as on Linux: `decide`, each page's address it is judged by,
the controllers of every view that has been in it (one controller counted
once), with the rules attached to each, and the rules it last applied.

```rust
pub struct BlockGroup {
    decide: Decide,
    next: Cell<u64>,
    pages: RefCell<Vec<(u64, String)>>,
    managers: RefCell<Vec<(Retained<objc2_web_kit::WKUserContentController>, Option<Rc<ContentRules>>)>>,
    applied: RefCell<Option<Rc<ContentRules>>>,
}
```

`join`, `leave`, `answer`, `judge` and `apply` are Linux's: a page that
joins a group with a page already counts as untrusted until its first
commit, and the managers are let go when the last page leaves.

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

    fn join(&self, address: String, manager: Retained<objc2_web_kit::WKUserContentController>) -> (u64, bool) {
        let id = self.next.get();
        self.next.set(id + 1);
        let tied = !self.pages.borrow().is_empty();
        self.pages.borrow_mut().push((id, if tied { String::new() } else { address }));
        let mut managers = self.managers.borrow_mut();
        if !managers.iter().any(|(m, _)| Retained::as_ptr(m) == Retained::as_ptr(&manager)) {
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
                unsafe { manager.removeContentRuleList(&old.list) };
            }
            if let Some(new) = &want {
                unsafe { manager.addContentRuleList(&new.list) };
            }
            *attached = want.clone();
        }
        *self.applied.borrow_mut() = want;
    }
}
```

The watch: its state, and the address watch that tells it when the view
stops loading. Dropping it takes the page out of its group.

```rust
pub struct BlockWatch {
    state: Rc<Blocking>,
    _watch: UrlWatch,
}
```

```rust
impl Drop for BlockWatch {
    fn drop(&mut self) {
        self.state.group.leave(self.state.id);
    }
}
```

The state: the view, the group, the page's number in it and whether it is
tied to others, the address of the page that last committed, an untrusted
page counted at its response and not yet committed or failed (`answered`,
as on Linux), an address waiting for the old page to end, the empty
page's navigation while it is under way (`blank`), and whether `prepare`
has stopped a load whose cancelled failure is still to be hidden
(`ending`). `blank` and `ending` are cleared when the empty page has
finished or failed, and at the next page's commit at the latest.

```rust
struct Blocking {
    webview: Retained<WKWebView>,
    group: Rc<BlockGroup>,
    id: u64,
    tied: bool,
    committed: RefCell<Option<String>>,
    answered: RefCell<Option<String>>,
    pending: RefCell<Option<String>>,
    blank: RefCell<Option<Retained<objc2_web_kit::WKNavigation>>>,
    blank_committed: Cell<bool>,
    ending: Cell<bool>,
}
```

```rust
pub fn watch_blocking(view: &WebView, group: &Rc<BlockGroup>) -> BlockWatch {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let (id, tied) = group.join(current_address(&webview), view.manager());
    let state = Rc::new(Blocking {
        webview: webview.clone(),
        group: group.clone(),
        id,
        tied,
        committed: RefCell::new(None),
        answered: RefCell::new(None),
        pending: RefCell::new(None),
        blank: RefCell::new(None),
        blank_committed: Cell::new(false),
        ending: Cell::new(false),
    });
    let front = unsafe {
        objc2::ffi::objc_getAssociatedObject(Retained::as_ptr(&webview) as *const AnyObject, FRONT_KEY.as_ptr().cast())
    } as *const FrontDelegate;
    if let Some(front) = unsafe { front.as_ref() } {
        *front.ivars().blocking.borrow_mut() = Rc::downgrade(&state);
    }
    let on_change = state.clone();
    let watch = install_url_watch(view, move || on_change.settled());
    BlockWatch { state, _watch: watch }
}
```

`prepare` returns whether `main.rs` is to load the address itself: never,
since the old page is always ended first and the address is then loaded
from the empty page's finish. Every typed address goes through the empty
page, whatever the view shows (D151: no conditions), as on Linux. If
WebKit doesn't start the empty page (`loadHTMLString:baseURL:` gives no
navigation), the typed address is dropped. `refresh` judges the page that last
committed again.

```rust
impl BlockWatch {
    pub fn prepare(&self, url: &str) -> bool {
        if let Some(waiting) = self.state.pending.borrow_mut().as_mut() {
            *waiting = url.to_string();
            return false;
        }
        *self.state.pending.borrow_mut() = Some(url.to_string());
        self.state.blank_committed.set(false);
        crate::testlog::event!("blank-page", { "url": url });
        self.state.ending.set(true);
        let blank = unsafe {
            self.state.webview.stopLoading();
            self.state.webview.loadHTMLString_baseURL(ns_string!(""), None)
        };
        if blank.is_none() {
            self.state.ending.set(false);
            self.state.drop_address();
            return false;
        }
        *self.state.blank.borrow_mut() = blank;
        false
    }

    pub fn refresh(&self) {
        self.state.judge_page();
    }
}
```

`judge_page` has the page counted by an untrusted page answered and not
yet committed, if there is one, and otherwise by the page that last
committed (or, before any, the view's address, or none for a page tied to
others); `settled` does it once the view has stopped loading, the answered
page forgotten (its load is over); `committed` handles a commit: while
the empty page is pending, the empty page's own (its navigation is
`blank`) is noted and kept from wry, and any other commit means the empty
page won't arrive: the typed address is dropped and the commit is
handled as any other; `response` keeps the main frame's page as answered
until it commits or fails (`failed`), and an answered page that is
untrusted counts in its view's place meanwhile, whatever the group's
setting or a trust change, as on Linux.

```rust
impl Blocking {
    fn judge_page(&self) {
        let before = || if self.tied { String::new() } else { current_address(&self.webview) };
        let answered = self.answered.borrow().clone().filter(|a| (self.group.decide)(a).is_some());
        let page = answered.or_else(|| self.committed.borrow().clone()).unwrap_or_else(before);
        self.group.judge(self.id, &page);
    }

    fn settled(&self) {
        if !unsafe { self.webview.isLoading() } && self.pending.borrow().is_none() {
            *self.answered.borrow_mut() = None;
            self.judge_page();
        }
    }

    fn committed(&self, navigation: Option<&objc2_web_kit::WKNavigation>) -> bool {
        if self.pending.borrow().is_some() {
            if self.is_blank(navigation) {
                self.blank_committed.set(true);
                *self.committed.borrow_mut() = Some("about:blank".into());
                return true;
            }
            self.drop_address();
        }
        *self.blank.borrow_mut() = None;
        self.ending.set(false);
        *self.answered.borrow_mut() = None;
        *self.committed.borrow_mut() = Some(current_address(&self.webview));
        self.judge_page();
        false
    }

    fn response(&self, url: &str) {
        if self.pending.borrow().is_none() {
            *self.answered.borrow_mut() = Some(url.to_string());
            self.judge_page();
        }
    }

    fn failed(&self) {
        if self.pending.borrow().is_none() && self.answered.borrow_mut().take().is_some() {
            self.judge_page();
        }
    }
}
```

`finished` and `failed_load` say whether a navigation's end is the
browser's own, to be kept from wry, and act on it. The empty page's
finish (known by its navigation), once it has committed, is the one step
that loads the typed address (`blank_finished`), on both systems at the
same point. Any other end of the empty page, its failure (the user's
Stop, Back, a script or meta redirect of the old page, a page tied to it
setting `opener.location`), or a finish without its commit, drops the
typed address (`drop_address`). Either way the navigation is forgotten,
and `ending` with it. While `ending`, a provisional failure that is a
cancel (`NSURLErrorCancelled`) is the load `prepare` stopped, and is kept
from wry too. `is_blank` says whether a navigation is the empty page's.

```rust
impl Blocking {
    fn is_blank(&self, navigation: Option<&objc2_web_kit::WKNavigation>) -> bool {
        match (&*self.blank.borrow(), navigation) {
            (Some(b), Some(n)) => std::ptr::eq(Retained::as_ptr(b), n),
            _ => false,
        }
    }

    fn finished(&self, navigation: Option<&objc2_web_kit::WKNavigation>) -> bool {
        if !self.is_blank(navigation) {
            return false;
        }
        *self.blank.borrow_mut() = None;
        self.ending.set(false);
        if self.blank_committed.replace(false) {
            self.blank_finished();
        } else {
            self.drop_address();
        }
        true
    }

    fn failed_load(&self, navigation: Option<&objc2_web_kit::WKNavigation>, cancelled: bool) -> bool {
        if self.is_blank(navigation) {
            *self.blank.borrow_mut() = None;
            self.ending.set(false);
            self.drop_address();
            return true;
        }
        if self.ending.get() && cancelled {
            return true;
        }
        self.failed();
        false
    }
}
```

`blank_finished` loads the typed address, counted for the page; it is the
only step that does. `drop_address` drops it: the page counts by the page
the view shows.

```rust
impl Blocking {
    fn blank_finished(&self) {
        let Some(url) = self.pending.borrow_mut().take() else { return };
        *self.answered.borrow_mut() = None;
        *self.committed.borrow_mut() = Some(url.clone());
        self.group.judge(self.id, &url);
        load_in(&self.webview, &url);
    }

    fn drop_address(&self) {
        if self.pending.borrow_mut().take().is_some() {
            self.blank_committed.set(false);
            self.judge_page();
        }
    }
}
```

```rust
fn current_address(webview: &WKWebView) -> String {
    let url = unsafe { webview.URL() };
    url.and_then(|u| u.absoluteString()).map(|s| s.to_string()).unwrap_or_default()
}
```

`load_in` loads an address in the view, as `load_url` does, for the load
that follows the empty page.

```rust
fn load_in(webview: &WKWebView, url: &str) {
    let path = url::Url::parse(url).ok().filter(|u| u.scheme() == "file").and_then(|u| u.to_file_path().ok());
    let Some(address) = NSURL::URLWithString(&NSString::from_str(url)) else { return };
    match path.as_ref().and_then(|p| p.parent()).and_then(|f| f.to_str()) {
        Some(folder) => {
            let folder = NSURL::fileURLWithPath_isDirectory(&NSString::from_str(folder), true);
            unsafe { webview.loadFileURL_allowingReadAccessToURL(&address, &folder) };
        }
        None => {
            let request = objc2_foundation::NSURLRequest::requestWithURL(&address);
            unsafe { webview.loadRequest(&request) };
        }
    }
}
```

## Hardening a content view

Nothing is needed on macOS: `harden_content_view` does nothing. wry turns
element full screen on for every view; which page may use it is
`allow_full_screen` (under "Full screen"). The Linux
version stops a page's `window.close()` from destroying the view; wry on
macOS never answers it (its UI delegate has no `webViewDidClose:`), so
nothing here needs to.

```rust
pub fn harden_content_view(_view: &WebView) {}
```

## A page closing its window

A page goes when its window goes (D113), as on Linux. WKWebView tells its
UI delegate `webViewDidClose:` when a page closes its window and may (it
is script-closable). The UI delegate is wry's, which doesn't implement
that method and is needed for everything else it does (new windows,
permissions). The view's piece in front of wry's delegates answers it
(`FrontDelegate`, under "In front of wry's delegates", D124), so
`on_close` puts nothing of its own in front: it finds the view's front
piece and gives it the callback. The front piece goes with the view, so
`CloseWatch` holds nothing, as on Linux. Unchecked on a Mac: never
compiled.

```rust
pub type CloseWatch = ();
```

```rust
pub fn on_close(view: &WebView, on: impl Fn() + 'static) -> CloseWatch {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let front = unsafe {
        objc2::ffi::objc_getAssociatedObject(Retained::as_ptr(&webview) as *const AnyObject, FRONT_KEY.as_ptr().cast())
    } as *const FrontDelegate;
    if let Some(front) = unsafe { front.as_ref() } {
        *front.ivars().on_close.borrow_mut() = Some(Box::new(on));
    }
}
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

## Downloads

Unchecked on a Mac, and not compiled where the rest is checked (D49):
written to mirror the Linux code.

A download goes where wry puts it, the system's Downloads folder (D94),
named and numbered by wry from WebKit's suggested name, as on Linux, and
WebKit writes the file; with no Downloads folder it goes to `~/Downloads`
(D112), and a name that isn't a plain file name is saved as `download`
(D123), both by `in_downloads_folder` (`wrapper/mod.md`).

wry's macOS code keeps WebKit's `WKDownload` to itself: wry's navigation
delegate hears of each download, and wry's download delegate follows it.
So the piece of our own that sits in front of wry's delegates (under "In
front of wry's delegates", D124) hands each new download to `follow`, and
everything WebKit gives beyond wry's two hooks is read from the
`WKDownload` itself: its progress (`WKDownload.progress`, followed with
KVO), cancel, and pause and resume. WebKit pauses a download by
cancelling it with resume data, and resumes it from that data as a new
`WKDownload`, to the same file, which is given wry's download delegate
again so that wry still reports its end.

Risks to check on the Mac, none verified:

- Two downloads of the same address at once may be mixed up, since wry's
  hooks name a download only by its address.
- A resumed download's progress may count only the bytes since it was
  resumed, if WebKit gives the new `WKDownload` a fresh `NSProgress`.
- KVO on `NSProgress` calls the observer on the thread that changed it,
  which may not be the main thread, where `report` and the list run.
- A pause for which WebKit gives no resume data leaves the download shown
  paused with nothing to resume from; Resume then does nothing.

`Downloads` holds the number the next download gets, the downloads not
yet ended (`running`, oldest first), and what to do with each event.

```rust
#[derive(Clone)]
pub struct Downloads {
    next: Rc<Cell<u64>>,
    running: Rc<RefCell<Vec<Running>>>,
    report: Rc<dyn Fn(u64, DownloadEvent)>,
}
```

A running download: its number, its address (wry's hooks name a download
only by that), whether wry has said where it is saved, whether its
response's length is known to be the file's (`plain`: an HTTP response
with no `Content-Encoding`, as on Linux; D128), WebKit's object for it
(the latest, once resumed), its progress watch while it runs, and its
resume data while it is paused.

```rust
struct Running {
    id: u64,
    url: String,
    saving: bool,
    plain: bool,
    download: Retained<WKDownload>,
    progress: Option<ProgressWatch>,
    paused: Option<Retained<NSData>>,
}
```

```rust
impl Downloads {
    pub fn new(report: impl Fn(u64, DownloadEvent) + 'static) -> Downloads {
        Downloads { next: Rc::new(Cell::new(1)), running: Rc::default(), report: Rc::new(report) }
    }
}
```

`follow` takes a download the front piece was handed, with whether its
response is plain: it gets a number, is reported started, and its
progress is followed.

```rust
impl Downloads {
    fn follow(&self, download: &WKDownload, plain: bool) {
        let id = self.next.get();
        self.next.set(id + 1);
        let url = unsafe { download.originalRequest() }
            .and_then(|r| r.URL())
            .and_then(|u| u.absoluteString())
            .map(|s| s.to_string())
            .unwrap_or_default();
        let progress = Some(self.watch_progress(id, download, plain));
        let download = download.retain();
        self.running.borrow_mut().push(Running { id, url, saving: false, plain, download, progress, paused: None });
        (self.report)(id, DownloadEvent::Started);
    }
}
```

wry's hooks place the download and report its end. wry asks where to save
a download only once, with its address, so the path is taken for the
oldest running download of that address not yet placed. wry's end hook
names it by its address too, so its end is taken for the oldest running
download of that address that isn't paused: one we paused or cancelled
ends in wry's eyes too (as failed), and is passed over. Two downloads of
the same address at once may be told apart wrongly. A download wry calls
finished with fewer bytes than promised is failed (D128); one whose
connection was cut, where WebKit gives resume data, has already been made
paused by the front piece (`interrupted`, below), and is passed over too.

```rust
pub fn download_hooks<'a>(builder: WebViewBuilder<'a>, downloads: &Downloads) -> WebViewBuilder<'a> {
    let (start, end) = (downloads.clone(), downloads.clone());
    builder
        .with_download_started_handler(move |url, path: &mut PathBuf| {
            if !super::in_downloads_folder(path) {
                return false;
            }
            let placed = start.running.borrow_mut().iter_mut().find(|r| r.url == url && !r.saving).map(|r| {
                r.saving = true;
                r.id
            });
            if let Some(id) = placed {
                (start.report)(id, DownloadEvent::Saving(path.clone()));
            }
            true
        })
        .with_download_completed_handler(move |url, _path, ok| {
            let mut running = end.running.borrow_mut();
            let Some(i) = running.iter().position(|r| r.url == url && r.paused.is_none()) else { return };
            let r = running.remove(i);
            drop(running);
            let progress = unsafe { r.download.progress() };
            let short = r.plain
                && progress.totalUnitCount() > 0
                && progress.completedUnitCount() < progress.totalUnitCount();
            let state = if ok && !short { DownloadState::Finished } else { DownloadState::Failed };
            (end.report)(r.id, DownloadEvent::State(state));
        })
}
```

`cancel` cancels a running or paused download: it is reported cancelled
and no longer followed, and WebKit's own cancel stops it. `pause` cancels
it with resume data, which WebKit hands back later; until then, and if it
gives none, the download is reported paused, and stays so (resuming
needs the data). `resume` asks the view that started the download to go
on from the data, and the new `WKDownload` takes the old one's place,
with wry's download delegate and its progress followed. A number not
running is ignored. Whether a cancelled download's part stays on disk is
WebKit's.

```rust
impl Downloads {
    pub fn cancel(&self, id: u64) {
        let mut running = self.running.borrow_mut();
        let Some(i) = running.iter().position(|r| r.id == id) else { return };
        let r = running.remove(i);
        drop(running);
        unsafe { r.download.cancel(None) };
        (self.report)(id, DownloadEvent::State(DownloadState::Cancelled));
    }

    pub fn pause(&self, id: u64) {
        let download = {
            let mut running = self.running.borrow_mut();
            let Some(r) = running.iter_mut().find(|r| r.id == id && r.paused.is_none()) else { return };
            r.progress = None;
            r.paused = Some(NSData::new());
            r.download.clone()
        };
        let running = self.running.clone();
        let keep = RcBlock::new(move |data: *mut NSData| {
            let Some(data) = (unsafe { Retained::retain(data) }) else { return };
            if let Some(r) = running.borrow_mut().iter_mut().find(|r| r.id == id) {
                r.paused = Some(data);
            }
        });
        unsafe { download.cancel(Some(&keep)) };
        (self.report)(id, DownloadEvent::State(DownloadState::Paused));
    }
}
```

A download WebKit ends early, its connection cut, comes with resume data
when WebKit can go on with it (`download:didFailWithError:resumeData:`,
which the front piece hears before wry does). Then it is never shown
finished or failed, but paused, and Resume goes on from that data (D128).
`interrupted` makes it so; it does nothing for a download no longer
running (one we cancelled), or without resume data, when wry's end hook
reports it failed.

```rust
impl Downloads {
    fn interrupted(&self, download: &WKDownload, data: Option<&NSData>) {
        let Some(data) = data.filter(|d| d.length() > 0) else { return };
        let id = {
            let mut running = self.running.borrow_mut();
            let Some(r) = running.iter_mut().find(|r| std::ptr::eq(&*r.download, download)) else { return };
            r.progress = None;
            r.paused = Some(data.retain());
            r.id
        };
        (self.report)(id, DownloadEvent::State(DownloadState::Paused));
    }
}
```

```rust
impl Downloads {
    pub fn resume(&self, id: u64) {
        let (old, data) = {
            let running = self.running.borrow();
            let Some(r) = running.iter().find(|r| r.id == id) else { return };
            let Some(data) = r.paused.clone().filter(|d| d.length() > 0) else { return };
            (r.download.clone(), data)
        };
        let Some(webview): Option<Retained<WKWebView>> = (unsafe { msg_send![&*old, webView] }) else { return };
        let me = self.clone();
        let resumed = RcBlock::new(move |new: NonNull<WKDownload>| {
            let new = unsafe { new.as_ref() };
            let delegate: Option<Retained<AnyObject>> = unsafe { msg_send![&*old, delegate] };
            let _: () = unsafe { msg_send![new, setDelegate: delegate.as_deref()] };
            let mut running = me.running.borrow_mut();
            if let Some(r) = running.iter_mut().find(|r| r.id == id) {
                let progress = Some(me.watch_progress(id, new, r.plain));
                (r.download, r.progress, r.paused) = (new.retain(), progress, None);
            }
            drop(running);
            (me.report)(id, DownloadEvent::State(DownloadState::Running));
        });
        unsafe { webview.resumeDownloadFromResumeData_completionHandler(&data, &resumed) };
    }
}

pub const CAN_CANCEL: bool = true;
pub const CAN_PAUSE: bool = true;
```

A download's progress is WebKit's `NSProgress` for it: bytes received
(`completedUnitCount`) of the bytes expected (`totalUnitCount`, negative
when the server didn't say). The expected bytes are shown only for a
plain response: with an encoding they are the encoded bytes, not the
file's (D128). `watch_progress` follows `completedUnitCount`
with KVO, reporting both at each change, for as long as the returned
watch is kept; dropping it unregisters the observer, as `UrlWatch` does.

```rust
impl Downloads {
    fn watch_progress(&self, id: u64, download: &WKDownload, plain: bool) -> ProgressWatch {
        let progress = unsafe { download.progress() };
        let report = self.report.clone();
        let on_change = Box::new(move |p: &NSProgress| {
            let total = u64::try_from(p.totalUnitCount()).ok().filter(|_| plain);
            let received = u64::try_from(p.completedUnitCount()).unwrap_or(0);
            report(id, DownloadEvent::Progress { received, total });
        });
        let observer = ProgressObserver::alloc().set_ivars(ProgressObserverIvars { progress, on_change });
        let observer: Retained<ProgressObserver> = unsafe { msg_send![super(observer), init] };
        unsafe {
            observer.ivars().progress.addObserver_forKeyPath_options_context(
                &observer,
                ns_string!("completedUnitCount"),
                NSKeyValueObservingOptions::New,
                std::ptr::null_mut(),
            );
        }
        ProgressWatch { observer }
    }
}
```

```rust
struct ProgressWatch {
    observer: Retained<ProgressObserver>,
}

impl Drop for ProgressWatch {
    fn drop(&mut self) {
        let ivars = self.observer.ivars();
        unsafe { ivars.progress.removeObserver_forKeyPath(&self.observer, ns_string!("completedUnitCount")) };
    }
}
```

The observer, `UntitledProgressObserver`, is `UntitledUrlObserver`'s
kind: it holds the progress it watches and the callback, and calls the
callback with it on every change.

```rust
struct ProgressObserverIvars {
    progress: Retained<NSProgress>,
    on_change: Box<dyn Fn(&NSProgress)>,
}
```

```rust
define_class!(
    #[unsafe(super(NSObject))]
    #[name = "UntitledProgressObserver"]
    #[ivars = ProgressObserverIvars]
    struct ProgressObserver;

    impl ProgressObserver {
        #[unsafe(method(observeValueForKeyPath:ofObject:change:context:))]
        fn observe_value_for_key_path(
            &self,
            _key_path: Option<&NSString>,
            _object: Option<&AnyObject>,
            _change: Option<&NSDictionary<NSKeyValueChangeKey, AnyObject>>,
            _context: *mut c_void,
        ) {
            (self.ivars().on_change)(&self.ivars().progress);
        }
    }

    unsafe impl NSObjectProtocol for ProgressObserver {}
);
```

## In front of wry's delegates

D124: wry is a content view's only navigation and UI delegate, and keeps
some of WebKit's calls to itself. One piece of our own, `FrontDelegate`,
sits in front of wry's delegates, answers the calls the browser needs, and
hands every other call on to wry's. Unchecked on a Mac: never compiled.

It also answers the UI delegate's `webViewDidClose:`, a page closing its
window (D113), with the callback `on_close` gives it ("A page closing its
window"); until then, it does nothing with it. And it answers the
navigation delegate's main-frame response and commit for the block lists'
rules, with the view's blocking state `watch_blocking` gives it ("The
lists' rules, by the page's trust"), and then passes both on to wry;
until it has a state, it only passes them on.

It is installed by `build_content`, before the view loads anything, as
both the view's navigation delegate and its UI delegate, holding wry's
two (`navigation`, `ui`); and, once a navigation becomes a download, as
that download's delegate too, in front of wry's download delegate
(`download`, the same for every download). WebKit asks a delegate once, when it is set,
which messages it answers (`respondsToSelector:`), so the answer is "the
ones answered here, and whatever wry's answer"; a message it doesn't
answer itself goes to whichever of wry's answers it
(`forwardingTargetForSelector:`); the navigation and UI protocols share
no message, and neither does the download delegate's. A view holds its delegates weakly, so the view keeps this one
as an associated object, and it goes with the view.

```rust
fn front_delegates(view: &WebView, downloads: &Downloads) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let navigation: Option<Retained<AnyObject>> = unsafe { msg_send![&*webview, navigationDelegate] };
    let ui: Option<Retained<AnyObject>> = unsafe { msg_send![&*webview, UIDelegate] };
    let ivars = FrontDelegateIvars {
        navigation,
        ui,
        download: RefCell::new(None),
        downloads: downloads.clone(),
        on_close: RefCell::new(None),
        blocking: RefCell::new(std::rc::Weak::new()),
    };
    let front = FrontDelegate::alloc().set_ivars(ivars);
    let front: Retained<FrontDelegate> = unsafe { msg_send![super(front), init] };
    unsafe {
        let _: () = msg_send![&*webview, setNavigationDelegate: &*front];
        let _: () = msg_send![&*webview, setUIDelegate: &*front];
        objc2::ffi::objc_setAssociatedObject(
            Retained::as_ptr(&webview) as *mut AnyObject,
            FRONT_KEY.as_ptr().cast(),
            Retained::as_ptr(&front) as *mut AnyObject,
            objc2::ffi::OBJC_ASSOCIATION_RETAIN,
        );
    }
}
```

The associated object's key is the address of this static, which nothing
else uses.

```rust
static FRONT_KEY: [u8; 1] = [0];
```

The front holds wry's two delegates, wry's download delegate once it has
seen one, the downloads it hands new downloads to, what to do when
the page closes its window, once `on_close` has said, and the view's
blocking state, held weakly, once `watch_blocking` has given it.

```rust
struct FrontDelegateIvars {
    navigation: Option<Retained<AnyObject>>,
    ui: Option<Retained<AnyObject>>,
    download: RefCell<Option<Retained<AnyObject>>>,
    downloads: Downloads,
    on_close: RefCell<Option<Box<dyn Fn()>>>,
    blocking: RefCell<std::rc::Weak<Blocking>>,
}
```

`inner_for` is whichever of wry's delegates answers a message, as a new
reference to it; `wry_answers` is wry's navigation delegate, if it answers
a message the front answers itself and passes on (a navigation's finish
or failure, which wry may not answer).

```rust
impl FrontDelegate {
    fn inner_for(&self, selector: Sel) -> Option<Retained<AnyObject>> {
        let ivars = self.ivars();
        let download = ivars.download.borrow().clone();
        [ivars.navigation.clone(), ivars.ui.clone(), download]
            .into_iter()
            .flatten()
            .find(|i| unsafe { msg_send![&**i, respondsToSelector: selector] })
    }

    fn wry_answers(&self, selector: Sel) -> Option<Retained<AnyObject>> {
        let wry = self.ivars().navigation.clone()?;
        let answers: bool = unsafe { msg_send![&*wry, respondsToSelector: selector] };
        answers.then_some(wry)
    }
}
```

`take_download` puts the front in front of the delegate wry just gave a
new download, keeping wry's, then hands the download to
`Downloads::follow`, with whether its response is plain.

```rust
impl FrontDelegate {
    fn take_download(&self, download: &WKDownload, plain: bool) {
        let wry: Option<Retained<AnyObject>> = unsafe { msg_send![download, delegate] };
        let me: *const AnyObject = (self as *const FrontDelegate).cast();
        if let Some(wry) = wry.filter(|d| !std::ptr::eq(Retained::as_ptr(d), me)) {
            *self.ivars().download.borrow_mut() = Some(wry);
        }
        let _: () = unsafe { msg_send![download, setDelegate: self] };
        self.ivars().downloads.follow(download, plain);
    }
}
```

`plain_response` says whether a navigation's response is HTTP with no
`Content-Encoding` (or `identity`), so that its length is the file's. A
download that became one from a navigation's action has no response yet,
and counts as not plain: no total is shown for it, and it ends as WebKit
says.

```rust
fn plain_response(navigation_response: &AnyObject) -> bool {
    let response: Option<Retained<AnyObject>> = unsafe { msg_send![navigation_response, response] };
    let Some(response) = response else { return false };
    let http: bool = unsafe { msg_send![&*response, respondsToSelector: sel!(valueForHTTPHeaderField:)] };
    if !http {
        return false;
    }
    let encoding: Option<Retained<NSString>> =
        unsafe { msg_send![&*response, valueForHTTPHeaderField: ns_string!("Content-Encoding")] };
    encoding.is_none_or(|e| {
        let e = e.to_string();
        e.trim().is_empty() || e.trim().eq_ignore_ascii_case("identity")
    })
}
```

The calls answered here are WebKit telling the navigation delegate that a
navigation became a download, from its response or from its action, a
download's delegate that it ended early, and the UI delegate that the page
closed its window. A new download is passed on to
wry's first, which gives the download wry's download delegate, and then
the front takes the download's delegate and follows it (`take_download`).
A download ended early is made paused if WebKit gave resume data
(`Downloads::interrupted`), before wry hears of it, so that wry's end hook
passes it over; wry hears of it either way. A page closing its window
runs the callback `on_close` gave, if it has given one; wry's UI delegate
doesn't answer that call, so it isn't passed on.

The main frame's response and a commit go to the view's blocking state
first, if `watch_blocking` has given one and it is still there. At a
response for a page the view will show (the main frame's, of a type it can
show), an untrusted page counts in its group at once (`Blocking::response`);
the call is then
passed on to wry's navigation delegate, or, with none, the response is
allowed. A commit has the page counted by the page that committed and is
passed on to wry, except the empty page's own, which ends the old page
(`Blocking::committed`); any other commit while it is pending drops the
typed address and is passed on as usual. A provisional failure not
kept from wry also ends an answered page's count (`Blocking::failed`). A navigation's finish,
failure and provisional failure are passed on to wry, if wry answers them,
except those `Blocking::finished` and `Blocking::failed_load` keep: the empty page's, and the cancel of
the load `prepare` stopped.

```rust
define_class!(
    #[unsafe(super(NSObject))]
    #[name = "UntitledFrontDelegate"]
    #[ivars = FrontDelegateIvars]
    struct FrontDelegate;

    impl FrontDelegate {
        #[unsafe(method(webView:navigationResponse:didBecomeDownload:))]
        fn response_became_download(&self, webview: &AnyObject, response: &AnyObject, download: &WKDownload) {
            if let Some(wry) = &self.ivars().navigation {
                let _: () = unsafe { msg_send![&**wry, webView: webview, navigationResponse: response, didBecomeDownload: download] };
            }
            self.take_download(download, plain_response(response));
        }

        #[unsafe(method(webView:navigationAction:didBecomeDownload:))]
        fn action_became_download(&self, webview: &AnyObject, action: &AnyObject, download: &WKDownload) {
            if let Some(wry) = &self.ivars().navigation {
                let _: () = unsafe { msg_send![&**wry, webView: webview, navigationAction: action, didBecomeDownload: download] };
            }
            self.take_download(download, false);
        }

        #[unsafe(method(download:didFailWithError:resumeData:))]
        fn download_failed(&self, download: &WKDownload, error: &NSError, data: Option<&NSData>) {
            self.ivars().downloads.interrupted(download, data);
            let wry = self.ivars().download.borrow().clone();
            if let Some(wry) = wry {
                let _: () = unsafe { msg_send![&*wry, download: download, didFailWithError: error, resumeData: data] };
            }
        }

        #[unsafe(method(webView:decidePolicyForNavigationResponse:decisionHandler:))]
        fn decide_response(
            &self,
            webview: &WKWebView,
            response: &objc2_web_kit::WKNavigationResponse,
            handler: &block2::DynBlock<dyn Fn(objc2_web_kit::WKNavigationResponsePolicy)>,
        ) {
            let state = self.ivars().blocking.borrow().upgrade();
            if let Some(state) = state {
                if unsafe { response.isForMainFrame() && response.canShowMIMEType() } {
                    if let Some(url) = unsafe { response.response() }.URL().and_then(|u| u.absoluteString()) {
                        state.response(&url.to_string());
                    }
                }
            }
            match &self.ivars().navigation {
                Some(wry) => unsafe {
                    let _: () = msg_send![&**wry, webView: webview, decidePolicyForNavigationResponse: response, decisionHandler: handler];
                },
                None => handler.call((objc2_web_kit::WKNavigationResponsePolicy::Allow,)),
            }
        }

        #[unsafe(method(webView:didCommitNavigation:))]
        fn did_commit(&self, webview: &WKWebView, navigation: Option<&objc2_web_kit::WKNavigation>) {
            let state = self.ivars().blocking.borrow().upgrade();
            if state.is_some_and(|s| s.committed(navigation)) {
                return;
            }
            if let Some(wry) = &self.ivars().navigation {
                let _: () = unsafe { msg_send![&**wry, webView: webview, didCommitNavigation: navigation] };
            }
        }

        #[unsafe(method(webView:didFinishNavigation:))]
        fn did_finish(&self, webview: &WKWebView, navigation: Option<&objc2_web_kit::WKNavigation>) {
            let state = self.ivars().blocking.borrow().upgrade();
            if state.is_some_and(|s| s.finished(navigation)) {
                return;
            }
            if let Some(wry) = self.wry_answers(sel!(webView:didFinishNavigation:)) {
                let _: () = unsafe { msg_send![&*wry, webView: webview, didFinishNavigation: navigation] };
            }
        }

        #[unsafe(method(webView:didFailNavigation:withError:))]
        fn did_fail(&self, webview: &WKWebView, navigation: Option<&objc2_web_kit::WKNavigation>, error: &NSError) {
            let state = self.ivars().blocking.borrow().upgrade();
            if state.is_some_and(|s| s.failed_load(navigation, false)) {
                return;
            }
            if let Some(wry) = self.wry_answers(sel!(webView:didFailNavigation:withError:)) {
                let _: () = unsafe { msg_send![&*wry, webView: webview, didFailNavigation: navigation, withError: error] };
            }
        }

        #[unsafe(method(webView:didFailProvisionalNavigation:withError:))]
        fn did_fail_provisional(
            &self,
            webview: &WKWebView,
            navigation: Option<&objc2_web_kit::WKNavigation>,
            error: &NSError,
        ) {
            let state = self.ivars().blocking.borrow().upgrade();
            if state.is_some_and(|s| s.failed_load(navigation, error.code() == -999)) {
                return;
            }
            if let Some(wry) = self.wry_answers(sel!(webView:didFailProvisionalNavigation:withError:)) {
                let _: () = unsafe {
                    msg_send![&*wry, webView: webview, didFailProvisionalNavigation: navigation, withError: error]
                };
            }
        }

        #[unsafe(method(webViewDidClose:))]
        fn web_view_did_close(&self, _webview: &AnyObject) {
            if let Some(on) = &*self.ivars().on_close.borrow() {
                on();
            }
        }

        #[unsafe(method(respondsToSelector:))]
        fn responds_to_selector(&self, selector: Sel) -> bool {
            let own: bool = unsafe { msg_send![super(self), respondsToSelector: selector] };
            own || self.inner_for(selector).is_some()
        }

        #[unsafe(method(forwardingTargetForSelector:))]
        fn forwarding_target_for_selector(&self, selector: Sel) -> *mut AnyObject {
            // The pointer stays good after `i` is dropped: the ivars hold it.
            self.inner_for(selector).map_or(std::ptr::null_mut(), |i| Retained::as_ptr(&i) as *mut AnyObject)
        }
    }

    unsafe impl NSObjectProtocol for FrontDelegate {}
);
```

## Downloading

`fetch` downloads one file with the system's networking: an ephemeral
`NSURLSession` of its own, which keeps nothing of the web views' and
sends no WebKit User-Agent. It returns at once; `done` is called with the
body, or what went wrong, from the session's own queue, which is why it
must be `Send` (it only sends an event to the event loop). As on Linux,
the session's delegate (`ListFetch`) refuses a redirect to anything but
HTTPS before it is followed, refuses a response other than 200, and reads
the body as it arrives, cancelling the task as soon as it passes
`MAX_LIST_BYTES`. The session keeps its delegate until it is invalidated,
which `finishTasksAndInvalidate` does once the task has ended. Unchecked
on a Mac.

```rust
pub fn fetch(url: &str, done: impl FnOnce(Result<Vec<u8>, String>) + Send + 'static) {
    let Some(address) = NSURL::URLWithString(&NSString::from_str(url)) else {
        return done(Err(format!("not an address: {url}")));
    };
    let fetch = ListFetch::alloc().set_ivars(FetchIvars {
        state: std::sync::Mutex::new(Fetch { body: Vec::new(), failed: None, done: Some(Box::new(done)) }),
    });
    let fetch: Retained<ListFetch> = unsafe { msg_send![super(fetch), init] };
    let configuration = objc2_foundation::NSURLSessionConfiguration::ephemeralSessionConfiguration();
    let session = unsafe {
        NSURLSession::sessionWithConfiguration_delegate_delegateQueue(
            &configuration,
            Some(objc2::runtime::ProtocolObject::from_ref(&*fetch)),
            None,
        )
    };
    session.dataTaskWithURL(&address).resume();
    session.finishTasksAndInvalidate();
}
```

What a download has so far: the body, why it failed if it has, and
`done`, taken out once the task ends.

```rust
struct Fetch {
    body: Vec<u8>,
    failed: Option<String>,
    done: Option<Box<dyn FnOnce(Result<Vec<u8>, String>) + Send>>,
}
```

```rust
struct FetchIvars {
    state: std::sync::Mutex<Fetch>,
}
```

```rust
impl ListFetch {
    fn fail(&self, why: String) {
        if let Ok(mut state) = self.ivars().state.lock() {
            state.failed.get_or_insert(why);
        }
    }
}
```

```rust
define_class!(
    #[unsafe(super(NSObject))]
    #[name = "UntitledListFetch"]
    #[ivars = FetchIvars]
    struct ListFetch;

    unsafe impl NSObjectProtocol for ListFetch {}

    unsafe impl objc2_foundation::NSURLSessionDelegate for ListFetch {}

    unsafe impl objc2_foundation::NSURLSessionTaskDelegate for ListFetch {
        #[unsafe(method(URLSession:task:willPerformHTTPRedirection:newRequest:completionHandler:))]
        unsafe fn redirect(
            &self,
            _session: &NSURLSession,
            _task: &objc2_foundation::NSURLSessionTask,
            _response: &NSHTTPURLResponse,
            request: &objc2_foundation::NSURLRequest,
            handler: &block2::DynBlock<dyn Fn(*mut objc2_foundation::NSURLRequest)>,
        ) {
            let https = request.URL().and_then(|u| u.scheme()).is_some_and(|s| s.to_string() == "https");
            if https {
                handler.call((request as *const _ as *mut _,));
            } else {
                self.fail("a redirect away from HTTPS".to_string());
                handler.call((std::ptr::null_mut(),));
            }
        }

        #[unsafe(method(URLSession:task:didCompleteWithError:))]
        fn completed(&self, _session: &NSURLSession, _task: &objc2_foundation::NSURLSessionTask, error: Option<&NSError>) {
            let Ok(mut state) = self.ivars().state.lock() else { return };
            let Some(done) = state.done.take() else { return };
            let outcome = match (state.failed.take(), error) {
                (Some(why), _) => Err(why),
                (None, Some(error)) => Err(error.localizedDescription().to_string()),
                (None, None) => Ok(std::mem::take(&mut state.body)),
            };
            drop(state);
            done(outcome);
        }
    }

    unsafe impl objc2_foundation::NSURLSessionDataDelegate for ListFetch {
        #[unsafe(method(URLSession:dataTask:didReceiveResponse:completionHandler:))]
        unsafe fn response(
            &self,
            _session: &NSURLSession,
            _task: &objc2_foundation::NSURLSessionDataTask,
            response: &NSURLResponse,
            handler: &block2::DynBlock<dyn Fn(objc2_foundation::NSURLSessionResponseDisposition)>,
        ) {
            let status = response.downcast_ref::<NSHTTPURLResponse>().map(|r| r.statusCode());
            if status == Some(200) {
                handler.call((objc2_foundation::NSURLSessionResponseDisposition::Allow,));
            } else {
                self.fail(format!("the server answered {status:?}"));
                handler.call((objc2_foundation::NSURLSessionResponseDisposition::Cancel,));
            }
        }

        #[unsafe(method(URLSession:dataTask:didReceiveData:))]
        fn data(&self, _session: &NSURLSession, task: &objc2_foundation::NSURLSessionDataTask, data: &NSData) {
            let Ok(mut state) = self.ivars().state.lock() else { return };
            if state.body.len() + data.len() > super::MAX_LIST_BYTES {
                state.failed.get_or_insert(format!("the list is over {} bytes", super::MAX_LIST_BYTES));
                drop(state);
                task.cancel();
                return;
            }
            state.body.extend_from_slice(&data.to_vec());
        }
    }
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
