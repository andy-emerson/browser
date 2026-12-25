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
isn't compiled where the rest is checked. What was seen on a Mac is in
the Agent's record, `docs/archive/plans/M5-mac-sessions.md`, and the Human's
manual-check results, which the notes below cite by session and step.
The whole file, as of M5 part 2's `640cda9`, was built on a Mac (the
record's requests 66 to 69, 2026-11-23: it built, and `cargo test` and
Clippy passed, request 68). So "unchecked" below means built and not
yet seen working on a Mac; a note says so where something was seen.
The parts written after `640cda9` (M5's review fixes: "Small helpers",
the outline below the raised views and `raise`, "Opened behind only
after a press", the full-screen view following WebKit's window and the
dialog shield following the view, the overlays' accessibility hits, the
browser's own menus without web search, and the full-screen frames log)
compiled on a Mac as of `a22de6d` (the record's request 78), `fix_insets`
(under "Full screen") among them; `fix_insets` has been run on a Mac's
screen (request 78, 2026-11-24).

The browser needs macOS 13 (Ventura) or later (D155): this file uses
what macOS 13 has without asking whether it is there (the full-screen
state, under "Full screen"), and nothing older. The build declares it
(`MACOSX_DEPLOYMENT_TARGET`, in `.cargo/config.toml`), which the binary
records, so an older macOS refuses to start it.

A content view's failed main-frame load is reported by the piece put in
front of wry's delegates (`report_failure`, under "In front of wry's
delegates"). Whether a view is loading is WKWebView's own `isLoading`
(`is_loading`).

```rust
use std::cell::{Cell, RefCell};
use std::ffi::c_void;
use std::path::{Path, PathBuf};
use std::ptr::NonNull;
use std::rc::Rc;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::runtime::{AnyObject, NSObject, NSObjectProtocol, Sel};
use objc2::{define_class, msg_send, sel, AllocAnyThread, DefinedClass, MainThreadMarker, MainThreadOnly, Message};
use objc2_foundation::{
    ns_string, NSArray, NSDate, NSDefaultRunLoopMode, NSDictionary, NSError, NSHTTPURLResponse, NSKeyValueChangeKey,
    NSKeyValueObservingOptions, NSObjectNSKeyValueObserverRegistration, NSPoint,
    NSRect, NSRunLoop, NSString, NSURL, NSURLResponse, NSURLSession,
};
use objc2_foundation::{
    NSData, NSProgress, NSProgressReporting, NSURLSessionDataDelegate, NSURLSessionDelegate, NSURLSessionTaskDelegate,
};
use objc2_foundation::{
    NSSize, NSURLAuthenticationChallenge, NSURLAuthenticationMethodHTTPBasic, NSURLAuthenticationMethodHTTPDigest,
    NSURLAuthenticationMethodNTLM, NSURLCredential, NSURLCredentialPersistence, NSURLProtectionSpace, NSURLSessionAuthChallengeDisposition,
};
use objc2_app_kit::{
    NSAutoresizingMaskOptions, NSButton, NSColor, NSCompositingOperation, NSCursor, NSDragOperation, NSEvent, NSFocusRingType, NSFont,
    NSFrameRect, NSFrameRectWithWidth, NSGestureRecognizer, NSPasteboard, NSPasteboardTypeFileURL, NSPasteboardTypeString,
    NSPasteboardTypeURL, NSRectFill, NSRectFillUsingOperation, NSResponder, NSSecureTextField, NSTextField, NSView,
};
use objc2_web_kit::{WKContentRuleList, WKContentRuleListStore, WKDownload, WKWebView};
use tao::platform::macos::WindowExtMacOS;
use tao::window::Window;
use mako::ui::{DownloadEvent, DownloadFailure, DownloadState, Outline, Rect};
use mako::viewer::editor::{Question, Unsaved};
use wry::{WebView, WebViewBuilder, WebViewBuilderExtMacos, WebViewExtMacOS};

use super::FullScreen;
```

## Small helpers

A few calls are made in several places below, each the same way.

`content_view` is the window's content view (tao's `ns_view`), the view
wry builds every web view into, and the one our own views (the outline,
the dividers) are put in.

```rust
fn content_view(window: &Window) -> Option<Retained<NSView>> {
    unsafe { Retained::retain(window.ns_view().cast::<NSView>()) }
}
```

`frame_in` is the AppKit frame, in `parent`'s coordinates, of a
rectangle of the layout's, whose y runs down from the top, as wry's
`set_bounds` places the web views (`window_position` in its
`wkwebview/mod.rs`): in a view that isn't flipped, as tao's content view
isn't, the frame's y is the parent's height less the rectangle's bottom.

```rust
fn frame_in(parent: &NSView, r: Rect) -> NSRect {
    let (x, y, width, height) = (r.x as f64, r.y as f64, r.width as f64, r.height as f64);
    let y = if parent.isFlipped() { y } else { parent.bounds().size.height - y - height };
    NSRect::new(NSPoint::new(x, y), NSSize::new(width, height))
}
```

`hold` makes `object` hold `value` (an associated object, retained,
under the address of `key`, which nothing else uses), so `value` goes
when `object` is freed; `let_go` clears it.

```rust
fn hold<T: Message, U: Message>(object: &T, key: &'static [u8; 1], value: &U) {
    unsafe {
        objc2::ffi::objc_setAssociatedObject(
            (object as *const T).cast::<AnyObject>().cast_mut(),
            key.as_ptr().cast(),
            (value as *const U).cast::<AnyObject>().cast_mut(),
            objc2::ffi::OBJC_ASSOCIATION_RETAIN,
        );
    }
}

fn let_go<T: Message>(object: &T, key: &'static [u8; 1]) {
    unsafe {
        objc2::ffi::objc_setAssociatedObject(
            (object as *const T).cast::<AnyObject>().cast_mut(),
            key.as_ptr().cast(),
            std::ptr::null_mut(),
            objc2::ffi::OBJC_ASSOCIATION_RETAIN,
        );
    }
}
```

`run_in_world` runs a script of the browser's own in a page's main
frame, in a content world of ours, by name (`worldWithName:`), which
WebKit keeps apart from the page's, so the page's own script can't
change what it calls (`evaluateJavaScript:inFrame:inContentWorld:completionHandler:`,
macOS 11), and gives the result to `done`, if any.

```rust
type ScriptDone = block2::DynBlock<dyn Fn(*mut AnyObject, *mut NSError)>;

fn run_in_world(mtm: MainThreadMarker, webview: &WKWebView, world: &str, script: &str, done: Option<&ScriptDone>) {
    unsafe {
        let world = objc2_web_kit::WKContentWorld::worldWithName(&NSString::from_str(world), mtm);
        let _: () = msg_send![
            webview,
            evaluateJavaScript: &*NSString::from_str(script),
            inFrame: std::ptr::null::<AnyObject>(),
            inContentWorld: &*world,
            completionHandler: done
        ];
    }
}
```

## The container

The container is the window itself: every view is built as a child of it.
It also holds the active viewer's outline (below).

### The outline

The active viewer's outline (D176, `ui::Ui::outline`) is a view of our
own, `OutlineView`, laid over the window's views: a frame
`ui::OUTLINE_WIDTH` points wide just inside the edges of the active
view's place, in the grey the UI chose from the view's background
(`colorWithWhite`, greys only).
It takes nothing: `hitTest:` answers none, so presses, the wheel and the
pointer go to the view under it, and it is registered for no dragged
type, so AppKit's drag lookup, which goes by the views' frames and
registered types, passes over it (as for `Over`, below; unchecked on a
Mac). No other view is dimmed (D176); the dimming D56 described was never
built on macOS.

The views main keeps over the others (the find bar, the right pane and
the popup: `raise`, below) are drawn
above the outline (the coordinator's ruling, T3), so there is nothing to
leave out of its drawing (`keep_clear` and `keep_popup_clear`, which
Linux needs, do nothing here). The right pane's place over the pages, and a press on it going
to it rather than to the page beneath, are unchecked on a Mac: written
to match Linux, where they are checked (`notice-float` in the
integration tests).

One outline view is made, the first time there is an outline, in the
window's content view (`content_view`). Each time the outline is set it
is put just above the topmost of the other views that main doesn't keep
over the others (a view built later, a new row's, goes on top), and so
below every view `raise` was given; it is moved only when it isn't
there already, and it is the only view moved for it, so the panel under
the keyboard is never moved as the focus changes (the review's M3). Its
frame is set from the place (`frame_in`). With no outline it is hidden. While the window is resized live, AppKit
moves it with the content view's top edge until the next arrangement
places it again, so it doesn't lag behind the views it outlines: the
margin that flexes is the one away from the top, which is the one below
it (`ViewMinYMargin`) in an unflipped content view, AppKit's default, and
the one above it in numbers (`ViewMaxYMargin`) in a flipped one; the mask
is chosen with y, by the same `isFlipped`. Unchecked on
a Mac: all of this; that a `WKWebView` (layer-backed) is drawn under a
sibling of ours above it, which the outline asks for by being
layer-backed itself (`setWantsLayer`).

```rust
pub struct Container {
    window: Rc<Window>,
    outline: RefCell<Option<Retained<OutlineView>>>,
}
```

Each web view is built off the window (`UNPLACED`, far left of it), and
comes onto it only where main places it. Built with wry's own bounds, a
child view starts at the window's top left, 200 by 200 (wry's default),
in front of every view built before it, and stays there until main
places it: so a view main hasn't placed (or no longer places) lies over
the bar and the pane's top left, and takes the drags there. In M5's Mac
session of 2026-11-23 (the drag diagnostic, `7d5b9b7`) the pane got no
drag event at all in exactly that square, the window's top left 200 by
200, its points 0 to 200 across and to 156 down (the pane starts 44 down,
under the bar): a pill's or a grip's drag was seen only right of it or
below it. Which view lay there was not confirmed.

```rust
const UNPLACED: wry::Rect = wry::Rect {
    position: wry::dpi::Position::Logical(wry::dpi::LogicalPosition { x: -100_000.0, y: 0.0 }),
    size: wry::dpi::Size::Logical(wry::dpi::LogicalSize { width: 200.0, height: 200.0 }),
};
```

Every view in the browser window says what Safari on this Mac says (`viewer.md`, "How a page sees
the browser"): Safari's user agent with the version of the Safari installed,
read once from its bundle's `CFBundleShortVersionString`, by public
Foundation API. With no Safari there, or a version that isn't digits and
dots, the view keeps WKWebView's own user agent, as before. A page's
pop-up is built here too. The Settings window's view (`ViewWindow`) keeps
WKWebView's own: it is our page and asks no site for anything.

```rust
fn user_agent() -> Option<String> {
    static AGENT: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    AGENT
        .get_or_init(|| {
            let bundle = objc2_foundation::NSBundle::bundleWithPath(ns_string!("/Applications/Safari.app"))?;
            let info = bundle.infoDictionary()?;
            let version = info.objectForKey(ns_string!("CFBundleShortVersionString"))?.downcast::<NSString>().ok()?;
            mako::viewer::safari_user_agent(&version.to_string())
        })
        .clone()
}
```

```rust
impl Container {
    pub fn new(window: &Rc<Window>) -> Container {
        Container { window: window.clone(), outline: RefCell::new(None) }
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        let builder = match user_agent() {
            Some(agent) => builder.with_user_agent(agent),
            None => builder,
        };
        builder.with_bounds(UNPLACED).build_as_child(&*self.window)
    }

    pub fn keep_clear(&self, _clear: [Option<Rect>; 3]) {}

    pub fn keep_popup_clear(&self, _popup: Option<Rect>) {}

    pub fn outline(&self, outline: Option<Outline>) {
        let Some(mtm) = MainThreadMarker::new() else { return };
        let Some(parent) = content_view(&self.window) else { return };
        let mut held = self.outline.borrow_mut();
        let Some(o) = outline else {
            if let Some(view) = held.as_ref() {
                view.setHidden(true);
            }
            return;
        };
        let view = held.get_or_insert_with(|| OutlineView::new(mtm)).clone();
        view.setAutoresizingMask(if parent.isFlipped() {
            NSAutoresizingMaskOptions::ViewMaxYMargin
        } else {
            NSAutoresizingMaskOptions::ViewMinYMargin
        });
        view.setFrame(frame_in(&parent, o.rect));
        view.ivars().grey.set(o.grey);
        let ours: &NSView = &view;
        let subviews: Vec<Retained<NSView>> = parent.subviews().iter().collect();
        let under = subviews.iter().rposition(|s| !std::ptr::eq(&**s, ours) && !is_raised(s));
        let in_place = match under {
            Some(i) => subviews.get(i + 1).is_some_and(|s| std::ptr::eq(&**s, ours)),
            None => subviews.first().is_some_and(|s| std::ptr::eq(&**s, ours)),
        };
        if !in_place {
            view.removeFromSuperview();
            match under {
                Some(i) => parent.addSubview_positioned_relativeTo(
                    &view,
                    objc2_app_kit::NSWindowOrderingMode::Above,
                    Some(&*subviews[i]),
                ),
                None => parent.addSubview_positioned_relativeTo(&view, objc2_app_kit::NSWindowOrderingMode::Below, None),
            }
        }
        view.setHidden(false);
        view.setNeedsDisplay(true);
    }
}
```

`OutlineView` draws its frame in its grey within its own bounds, and
answers no hit, nor an accessibility hit (`accessibility_below`).

**Overlays and accessibility.** Three views of ours lie over web views
and answer no hit, so that the pointer reaches the page: the outline,
over the active view's whole place; the drop target, over the whole bar
and each launcher (`DropTarget`); and a dialog's drag shield, over its
page (`DragShield`). None is an accessibility element (an `NSView`'s
default), and none has children. But an assistive app (VoiceOver,
following the pointer or a trackpad touch) asks the window for the
element at a point on the screen (`accessibilityHitTest:`), and AppKit
may answer that by the views' frames, as it finds a drag's destination,
not by `hitTest:`; an overlay with no element of its own would then hand
back only what is above it, a group with nothing to read, in place of
the bar's buttons or the page (M5's F12, where VoiceOver read the bar as
"a group" and found nothing inside it: whether this is its cause is
unchecked). So each overlay answers an accessibility hit with the
answer of the view under it at that point (`accessibility_below`): the
shown sibling below it, in its superview, whose frame holds the point,
or none; over a page with a dialog, the dialog's own panel (a native
view inside the page's view, whose fields and buttons WebKit's own hit
test, which answers for the page's content, could pass over) when the
point is over it. And each overlay is taken out of the accessibility
tree (`hidden_from_assistive`), so that an assistive app going through
the window's elements one by one (VoiceOver's own keys) never meets it
among the window's children. By reading, none of them was in that tree
before (an `NSView` isn't an element by default, and these have no
children to put there), so this makes explicit what was so already,
and isn't expected to be F12's cause: the cause of its "a group" whose
inside can't be reached is still not found by reading. Unchecked on a Mac: all of it.

```rust
fn accessibility_below(own: &NSView, point: NSPoint) -> *mut AnyObject {
    let Some(parent) = (unsafe { own.superview() }) else { return std::ptr::null_mut() };
    let window: *mut AnyObject = unsafe { msg_send![own, window] };
    if window.is_null() {
        return std::ptr::null_mut();
    }
    let in_window: NSPoint = unsafe { msg_send![window, convertPointFromScreen: point] };
    let at = parent.convertPoint_fromView(in_window, None);
    let subviews: Vec<Retained<NSView>> = parent.subviews().iter().collect();
    let Some(mine) = subviews.iter().position(|s| std::ptr::eq(&**s, own)) else { return std::ptr::null_mut() };
    let under = subviews[..mine].iter().rev().find(|s| {
        let f = s.frame();
        let within = at.x >= f.origin.x && at.x < f.origin.x + f.size.width && at.y >= f.origin.y && at.y < f.origin.y + f.size.height;
        !s.isHidden() && within
    });
    let Some(view) = under else { return std::ptr::null_mut() };
    if let Some(panel) = panel_of(view).filter(|p| !p.isHidden()) {
        let on_panel = panel.convertPoint_fromView(in_window, None);
        let b = panel.bounds();
        let within = on_panel.x >= b.origin.x
            && on_panel.x < b.origin.x + b.size.width
            && on_panel.y >= b.origin.y
            && on_panel.y < b.origin.y + b.size.height;
        if within {
            return unsafe { msg_send![&*panel, accessibilityHitTest: point] };
        }
    }
    unsafe { msg_send![&**view, accessibilityHitTest: point] }
}
```

`hidden_from_assistive` takes one of the overlays out of the
accessibility tree: not an element (`setAccessibilityElement:` NO, an
`NSView`'s default, said here so that no later default changes it), and
hidden, with everything under it (`setAccessibilityHidden:` YES), so it
is never one of its superview's accessibility children over the bar or
a page.

```rust
fn hidden_from_assistive(view: &NSView) {
    unsafe {
        let _: () = msg_send![view, setAccessibilityElement: false];
        let _: () = msg_send![view, setAccessibilityHidden: true];
    }
}
```

```rust
pub struct OutlineIvars {
    grey: Cell<f64>,
}

define_class!(
    #[unsafe(super(NSView))]
    #[name = "MakoOutline"]
    #[ivars = OutlineIvars]
    pub struct OutlineView;

    impl OutlineView {
        #[unsafe(method(drawRect:))]
        fn draw_rect(&self, _dirty: NSRect) {
            let b = self.bounds();
            let w = (mako::ui::OUTLINE_WIDTH as f64).min(b.size.width / 2.0).min(b.size.height / 2.0);
            NSColor::colorWithWhite_alpha(self.ivars().grey.get(), 1.0).set();
            NSFrameRectWithWidth(b, w);
        }

        #[unsafe(method(hitTest:))]
        fn hit_test(&self, _point: NSPoint) -> *mut NSView {
            std::ptr::null_mut()
        }

        #[unsafe(method(accessibilityHitTest:))]
        fn accessibility_hit_test(&self, point: NSPoint) -> *mut AnyObject {
            accessibility_below(self, point)
        }
    }
);
```

```rust
impl OutlineView {
    fn new(mtm: MainThreadMarker) -> Retained<OutlineView> {
        let view = mtm.alloc::<OutlineView>().set_ivars(OutlineIvars { grey: Cell::new(mako::ui::OUTLINE_ON_LIGHT) });
        let view: Retained<OutlineView> = unsafe { msg_send![super(view), initWithFrame: NSRect::new(NSPoint::new(0.0, 0.0), NSSize::new(0.0, 0.0))] };
        view.setWantsLayer(true);
        hidden_from_assistive(&view);
        view
    }
}
```

### A view's background

The outline's grey is chosen from the background of the view it outlines
(`ui.md`, "The active viewer's outline"). On macOS that is WebKit's
`underPageBackgroundColor` (public since macOS 12), which by default WebKit
takes from the page's own background, and which always gives a colour.
`read_background` reads it in sRGB and gives it to `then` at once. It is
read at each load (`main.md`) and not watched: a change of the system's
light or dark preference, or a page changing its background later, is
seen at the next load. Unchecked on a Mac whether WebKit's colour follows
those.
Unchecked on a Mac: that it follows the page's colour (a dark page, a
page whose background changes on a new load), and the conversion. A
colour that can't be put in sRGB is taken as white, the web view's own.

```rust
pub fn read_background(view: &WebView, then: impl Fn([u8; 3]) + 'static) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let colour: Option<Retained<NSColor>> = unsafe { msg_send![&*webview, underPageBackgroundColor] };
    let space: Option<Retained<AnyObject>> = unsafe { msg_send![objc2::class!(NSColorSpace), sRGBColorSpace] };
    let srgb: Option<Retained<NSColor>> = match (colour, space) {
        (Some(c), Some(space)) => unsafe { msg_send![&*c, colorUsingColorSpace: &*space] },
        _ => None,
    };
    let rgb = srgb.map(|c| {
        let part = |v: f64| (v * 255.0).round().clamp(0.0, 255.0) as u8;
        let (r, g, b): (f64, f64, f64) =
            unsafe { (msg_send![&*c, redComponent], msg_send![&*c, greenComponent], msg_send![&*c, blueComponent]) };
        [part(r), part(g), part(b)]
    });
    then(rgb.unwrap_or(mako::ui::VIEW_BACKGROUND));
}
```

### Placing a view

On macOS wry's `set_bounds` places the view, so there is nothing more to
do. The function exists so that `wrapper/mod.md` can call it on every platform.

```rust
pub fn place(_view: &WebView, _x: i32, _y: i32, _width: i32, _height: i32, _seen: bool) {}
```

### Over the others

The views tile the window (`ui.md`), all but the ones over the pages:
the right pane, the find bar, the suggestion list and the popup. AppKit draws a view's later subviews over its
earlier ones, and wry adds each web view to the window's content view as
it is built (`build_as_child`), so a page's view built after a panel's,
which is made at launch, would cover it. Main calls `raise` for the
find bar, the right pane, the suggestion list and the popup
each time it arranges the views and each time the outline is set while
one is shown (`draw_outline`, in `main.md`: the outline first, then the
views over the pages in `raise_over`'s order, each over the one before,
the popup last). `raise` remembers each view it is
given (`RAISED`, held weakly), which the outline then stays below
(above), and each view given since the arrangement began
(`THIS_PASS`, emptied by `Container::arranging`, which main calls first
in each arrangement). It moves the view to the front of its superview's
subviews, above all its siblings, only if a sibling above it that is
shown overlaps it and should be under it: a view `raise` was never given
(a view built since, a new row's page, or a drop target laid over a
launcher), or one given before it in this arrangement, which main
wants under it (main raises the same views in the same order again
after the outline is set, which finds them in place). AppKit's `addSubview:positioned:relativeTo:` with no
sibling named, which for a view already there only reorders it. So in
the usual case, the panel open while the focus moves, nothing is moved,
and main's giving the panel the keyboard again after the raise finds it
where it was; only the outline, our own view, moves. A raise that does
move a view may take its first responder, which main gives back. The
drop targets laid over the bar, a launcher and a terminal (`Over`, under
"Dialogs"; "Taking drops on the launcher, the bar and the terminals") are
left where they are,
over their own views. Unchecked on a Mac: that a move keeps the view's
first responder and its page, and that the right pane, the find bar,
the suggestion list and the popup stay over the outline and
the pages, in that order.

```rust
thread_local! {
    static RAISED: RefCell<Vec<objc2::rc::Weak<NSView>>> = const { RefCell::new(Vec::new()) };
    static THIS_PASS: RefCell<Vec<objc2::rc::Weak<NSView>>> = const { RefCell::new(Vec::new()) };
}

fn is_in(list: &[objc2::rc::Weak<NSView>], view: &NSView) -> bool {
    list.iter().any(|r| r.load().is_some_and(|r| std::ptr::eq(&*r, view)))
}

fn is_raised(view: &NSView) -> bool {
    RAISED.with(|raised| is_in(&raised.borrow(), view))
}

pub fn raise(view: &WebView) {
    let webview: Retained<NSView> = Retained::into_super(Retained::into_super(view.webview()));
    let ours: &NSView = &webview;
    RAISED.with(|raised| {
        let mut raised = raised.borrow_mut();
        if !is_in(&raised, ours) {
            raised.retain(|r| r.load().is_some());
            raised.push(objc2::rc::Weak::from_retained(&webview));
        }
    });
    let earlier: Vec<objc2::rc::Weak<NSView>> = THIS_PASS.with(|pass| {
        let mut pass = pass.borrow_mut();
        let at = pass.iter().position(|r| r.load().is_some_and(|r| std::ptr::eq(&*r, ours)));
        let earlier = pass[..at.unwrap_or(pass.len())].to_vec();
        if at.is_none() {
            pass.push(objc2::rc::Weak::from_retained(&webview));
        }
        earlier
    });
    let Some(parent) = (unsafe { webview.superview() }) else { return };
    let frame = webview.frame();
    let covered = parent.subviews().iter().skip_while(|s| !std::ptr::eq(&**s, ours)).skip(1).any(|s| {
        let both = objc2_foundation::NSIntersectionRect(s.frame(), frame);
        let overlaps = !s.isHidden() && both.size.width > 0.0 && both.size.height > 0.0;
        overlaps && (!is_raised(&s) || is_in(&earlier, &s))
    });
    if covered {
        parent.addSubview_positioned_relativeTo(&webview, objc2_app_kit::NSWindowOrderingMode::Above, None);
    }
}

impl Container {
    pub fn arranging(&self) {
        THIS_PASS.with(|pass| pass.borrow_mut().clear());
    }
}
```

`raise_dialogs` does nothing here. A page's dialog panel is a subview of
the page's own view (under "Dialogs"), so it is above or below the
right pane as its page is, and raising it would mean raising the page
over the pane. So on macOS a dialog of a page under the pane is still
covered by it where they overlap: unchecked on a Mac, and left open.

```rust
pub fn raise_dialogs() {}
```

### The divider

A divider between two neighbouring pages of a row (D39, D177) is a strip
in the window's content view, the view the web views are children of
(`build_as_child`): an `NSView` of our own (`DividerStrip`) rather than a
web view, which `place` puts over a rectangle, or hides. Main makes one
for each place a divider can be, two for rows of three. Checked on a
Mac (2026-11-22, the Human): the resize cursor shows over the strip and
dragging it resizes the pages; and rows of three (2026-11-23, the Human,
by hand). Unchecked: full screen, a press in a window that isn't the key
window, a live window resize, and the cursor while the pointer runs
ahead of the strip over a web view.

```rust
pub struct Divider {
    parent: Retained<NSView>,
    strip: Retained<DividerStrip>,
}
```

The strip holds `on_drag`, which it calls with the pointer's x in the
content view's coordinates on every move of a drag (`mouseDragged:`), as
Linux does with the container's: the layout's logical pixels, which are
AppKit's points, from the window's left edge. The x is read from the
event's place in the window (`locationInWindow`) converted to the
content view's (`convertPoint:fromView:`), not from its place in the
strip, because the strip itself moves under the pointer as the split
follows it. A flipped view or not, x runs left to right, so only y needs
turning over, and the strip doesn't use y.

AppKit sends a drag's moves, and its release, to the view the press went
to (`mouseDown:`), wherever the pointer goes, even over a web view or
out of the window, so the strip keeps the drag as GTK's implicit grab
does on Linux. Only the left button drags: `mouseDragged:` is the left
button's alone (the others have `rightMouseDragged:` and
`otherMouseDragged:`, which the strip leaves to AppKit). The press and
the release move nothing, as on Linux, where only motion moves the
divider: a press alone would move the divider up to half its width, to
centre it on the pointer (`ui::Ui::drag_divider`). A press of any button
calls `on_press`, as on Linux, which closes the popup:
the left's (`mouseDown:`), the right's (`rightMouseDown:`) and the
others' (`otherMouseDown:`), which call nothing else, so they never
drag. Every press and its release (`mouseUp:`, `rightMouseUp:`,
`otherMouseUp:`, which do nothing) are kept from the content view, which
would otherwise hear them (a view passes an event it doesn't handle on
to its superview). The strip takes
a press in a window that isn't the key window as well
(`acceptsFirstMouse:`), as GTK does, and never moves the window with one
(`mouseDownCanMoveWindow`).

The strip is filled with about Linux's grey (`#c8c8c8`): a white of
200/255 in AppKit's calibrated grey space, which may draw a shade off
sRGB; a grey, as the colour rule asks (the source check refuses colour
calls such as an sRGB red, green and blue), opaque, in light and dark mode alike. The pointer over it is
AppKit's left-right resize cursor, the counterpart of GTK's `col-resize`:
a cursor rectangle over the strip's bounds (`resetCursorRects`, which
AppKit asks again whenever the strip's frame changes), and set again at
the press and at each move of a drag, so it stays while the pointer runs
ahead of the strip over a web view. The cursor is
`resizeLeftRightCursor`, deprecated since macOS 15 for
`columnResizeCursor`, which macOS 13 and 14 lack (D155), so the
deprecated one is used (`resize_cursor`). Unchecked on a Mac: that the
strip's cursor rectangle wins over the content view's own (tao's view
covers its whole bounds with one), and that WebKit's pointer tracking
doesn't set its own cursor over the strip, which lies beside the web
views rather than over them.

```rust
struct StripIvars {
    on_drag: Box<dyn Fn(f64)>,
    on_press: Box<dyn Fn()>,
}
```

```rust
define_class!(
    #[unsafe(super(NSView))]
    #[name = "MakoDivider"]
    #[ivars = StripIvars]
    struct DividerStrip;

    impl DividerStrip {
        #[unsafe(method(drawRect:))]
        fn draw_rect(&self, dirty: NSRect) {
            NSColor::colorWithWhite_alpha(DIVIDER_GREY, 1.0).set();
            NSRectFill(objc2_foundation::NSIntersectionRect(dirty, self.bounds()));
        }

        #[unsafe(method(isOpaque))]
        fn is_opaque(&self) -> bool {
            true
        }

        #[unsafe(method(resetCursorRects))]
        fn reset_cursor_rects(&self) {
            self.addCursorRect_cursor(self.bounds(), &resize_cursor());
        }

        #[unsafe(method(acceptsFirstMouse:))]
        fn accepts_first_mouse(&self, _event: Option<&NSEvent>) -> bool {
            true
        }

        #[unsafe(method(mouseDownCanMoveWindow))]
        fn mouse_down_can_move_window(&self) -> bool {
            false
        }

        #[unsafe(method(mouseDown:))]
        fn mouse_down(&self, _event: &NSEvent) {
            resize_cursor().set();
            (self.ivars().on_press)();
        }

        #[unsafe(method(mouseDragged:))]
        fn mouse_dragged(&self, event: &NSEvent) {
            resize_cursor().set();
            let Some(parent) = (unsafe { self.superview() }) else { return };
            let at = parent.convertPoint_fromView(event.locationInWindow(), None);
            (self.ivars().on_drag)(at.x);
        }

        #[unsafe(method(mouseUp:))]
        fn mouse_up(&self, _event: &NSEvent) {}

        #[unsafe(method(rightMouseDown:))]
        fn right_mouse_down(&self, _event: &NSEvent) {
            (self.ivars().on_press)();
        }

        #[unsafe(method(otherMouseDown:))]
        fn other_mouse_down(&self, _event: &NSEvent) {
            (self.ivars().on_press)();
        }

        #[unsafe(method(rightMouseUp:))]
        fn right_mouse_up(&self, _event: &NSEvent) {}

        #[unsafe(method(otherMouseUp:))]
        fn other_mouse_up(&self, _event: &NSEvent) {}
    }
);
```

The strip's grey, Linux's `#c8c8c8`.

```rust
const DIVIDER_GREY: f64 = 200.0 / 255.0;
```

```rust
#[allow(deprecated)]
fn resize_cursor() -> Retained<NSCursor> {
    NSCursor::resizeLeftRightCursor()
}
```

`add_divider` makes a strip, hidden until it is placed, and adds it to
the content view. Views added later (the web views built after it) lie
above it in the content view's order, but no view is over a divider's
place (the pages and the dividers tile the area, D30, and hidden rows are
moved off the window), so a press there finds the strip. The strip isn't
moved to the front at each `place`, since taking a view out of its
superview during its own drag could end the drag.

The strip keeps its distance from the top of the content view while the
window is resized (`ViewMinYMargin`), as wry's web views do, so it
doesn't drift until the next `place`.

```rust
impl Container {
    pub fn add_divider(&self, on_drag: impl Fn(f64) + 'static, on_press: impl Fn() + 'static) -> Divider {
        let mtm = MainThreadMarker::new().expect("the dividers are made on the main thread");
        let parent = content_view(&self.window).expect("the window has a content view");
        let strip = mtm.alloc::<DividerStrip>().set_ivars(StripIvars { on_drag: Box::new(on_drag), on_press: Box::new(on_press) });
        let frame = NSRect::new(NSPoint::new(0.0, 0.0), NSSize::new(0.0, 0.0));
        let strip: Retained<DividerStrip> = unsafe { msg_send![super(strip), initWithFrame: frame] };
        strip.setAutoresizingMask(NSAutoresizingMaskOptions::ViewMinYMargin);
        strip.setHidden(true);
        parent.addSubview(&strip);
        Divider { parent, strip }
    }
}
```

`place` sets the strip's frame from the layout's rectangle
(`frame_in`). Then the strip is shown and drawn again; `None` hides it.

```rust
impl Divider {
    pub fn place(&self, at: Option<Rect>) {
        let Some(r) = at else {
            self.strip.setHidden(true);
            return;
        };
        self.strip.setFrame(frame_in(&self.parent, r));
        self.strip.setHidden(false);
        self.strip.setNeedsDisplay(true);
    }
}
```

## Building a content view

The builder `wrapper/mod.md` hands over carries wry's download hooks
(`download_hooks`, under "Downloads"). It is given wry's navigation
handler here, `navigate`, through which every navigation is checked, and
which the front piece also judges a link opened behind with (D166,
D126; "In front of wry's delegates"), handing it to `behind`. The view is built, and our piece put
in front of wry's delegates (`front_delegates`, under "In front of wry's
delegates"), so that its downloads are followed and a page closing its
window is heard (`on_close`), a new page's view as well. The first view
built also hooks the link menu of wry's view class, once for all views
(`hook_link_menu`, under "Downloading from the link menu", if no view
of the browser's own has yet). The front
piece is made with `judge`, how a download chosen from that menu is
judged (there), and with whether the view keeps its site data, which keeps the sign-in
passwords it uses apart ("The sign-in box"). The builder is given wry's
drag-and-drop handler, which marks an address dropped on the page in the
view's navigator, `nav`, and keeps every drag from a page under a dialog
(`watch_drop`, under "Watching drops on a page"), told the view once it
is built (`built`, held weakly).
Then the anchoring script is added (below), to every view but a new page's,
which shares its opener's user content controller, and so its script.
The front piece is given `on_failed` too, which it calls when the main
frame's load fails, before or after its commit, as Linux's `load-failed`
does ("In front of wry's delegates"; D174): so the user's mark of a
failed load ends then, as on Linux, where before O7 it lasted until the
next commit (`ui.md`, B9). The front piece is given the view's navigator
too, which it tells when the page's web process ends (`process_ended`,
under "In front of wry's delegates"; `ViewNavigator::ended`), as Linux
does. The anchoring script is described in `wrapper/mod.md`
(D127).

A new page's view (`opener`, D126) is built on the configuration WebKit
gave for it, as wry 0.57.1 needs for a view it hands back: it shares the
opener's process and site-data store, which keeps the page's link to its
opener and its logins. It has preferences of its own, as on Linux, where
wry's way of building the view gives it settings of its own. Here the
configuration WebKit gives is a copy of the opener's, and a configuration's
copy holds the same preferences object, not a copy of it (as WebKit's
`WKWebViewConfiguration` copies it), so the configuration is given a copy
of its preferences before the view is built. No preference Mako sets
differs between pages (`javaScriptCanOpenWindowsAutomatically` is off on
every view), so the copy guards nothing it sets now; it is kept for now.

The configuration's user content controller, which holds the scripts and
the content rules, is the opener's, and is kept, as on Linux, where a new
page follows its opener's rules (under "Content rules"; WR-P2, as
ruled: one way on both systems). wry 0.57.1 allows for this: it counts the views of each
controller, and for one already in use adds none of its own scripts and
no IPC handler, and takes its handler off only with the controller's last
view (`CONTROLLER_REF_COUNT` in its `wkwebview/mod.rs`); a content view
has neither in any case. The opener's controller already holds the
anchoring script (D127), which runs in every frame of every view the
controller serves, so the new page's view isn't given it again: twice, it
would run twice in every page of both views. The block lists' rules are
the opener's too: `main.rs` gives a page opened from another its opener's
store (D154), and adds no rules of its own to it.

Checked on a Mac by the manual check's pop-up steps, which check WR-P2
(M5's sessions: 70, 103 to 105, 197's pop-up part, 198 and 199 passed
on 2026-11-21, and 69 on 2026-11-22): WebKit takes a new page's view
built on a configuration with other preferences, keeping the page's link
to its opener (step 104: the sign-in pop-up's result reached its opener); the
opener's anchoring script reaches the new page (step 197: the button
held in the pop-up); and adding the local-network guard's rules to the
shared controller once more, as `main.rs` does for every view, broke
none of those steps. Unchecked: that the preferences are shared without
the copy.

A page opens a window only on the user's click (D96). WebKit says so by
a setting of the page's preferences, `javaScriptCanOpenWindowsAutomatically`:
off, a page's `window.open` is honoured only while the user's click or key
press is fresh. Its default is off in WebKitGTK and on iOS, but on in
macOS's WebKit, and in M5's Mac run a `window.open` ten seconds after the
click opened a page. So each content view has it turned off, as Linux has
it by default. (A pop-up's view has its own copy of the preferences,
above, so it is turned off in that copy too.)

`keeps_site_data` is whether the view keeps its site data, which is how
its sign-in passwords are kept ("The sign-in box", M5 T18, R1), by the
rule both systems share (`mod.md`, "The kept sign-ins").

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
    refuse_file: impl Fn(String) + 'static,
    sent: impl Fn(String, String) + 'static,
) -> wry::Result<WebView> {
    let navigate: Rc<dyn Fn(String) -> bool> = Rc::new(navigate);
    let built: Rc<std::cell::OnceCell<objc2::rc::Weak<WKWebView>>> = Rc::default();
    let wry_judges = navigate.clone();
    let ended = nav.clone();
    let builder = builder
        .with_navigation_handler(move |url| wry_judges(url))
        .with_drag_drop_handler(watch_drop(nav, built.clone()));
    let builder = match opener {
        None => builder,
        Some(o) => {
            let configuration = o.opener.target_configuration.clone();
            unsafe {
                let shared: Retained<AnyObject> = msg_send![&*configuration, preferences];
                let own: Retained<AnyObject> = msg_send![&*shared, copy];
                let _: () = msg_send![&*configuration, setPreferences: &*own];
            }
            builder.with_webview_configuration(configuration)
        }
    };
    let view = container.build(builder)?;
    unsafe { view.webview().configuration().preferences().setJavaScriptCanOpenWindowsAutomatically(false) };
    let _ = built.set(objc2::rc::Weak::from_retained(&Retained::into_super(view.webview())));
    #[cfg(feature = "test-hooks")]
    watch_freed(&view);
    hook_link_menu(&view);
    let pressed = Rc::new(mako::ui::PressSeen::default());
    watch_presses(&view, pressed.clone());
    remember_file_links(&view, FileLinks { navigate: navigate.clone(), refuse: Box::new(refuse_file), web: RefCell::default() });
    let behind = Behind { navigate, open: Box::new(behind), log: Box::new(on_link), pressed };
    front_delegates(&view, downloads, keeps_site_data, judge, behind, on_failed, (ended, Box::new(sent)), Box::new(as_table));
    if opener.is_none() {
        add_anchoring(&view)?;
        hear_file_links(&view)?;
    }
    Ok(view)
}
```

`created` is what WebKit is answered with for a new page's view: the view
itself, as wry hands it back. Seen on a Mac (M5's session of
2026-11-21, step 69's first part): a link and a `window.open` each
opened a row.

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
only in the top-level frame). The one script message handler in that
world is added beside it ("A local page's links out of its folder"); none
is added in any other. It needs
the `WKUserScript` and `WKContentWorld` features of `objc2-web-kit`
(`Cargo.toml`).

Checked on a Mac only by hand, at M5's session of 2026-11-22: the script
ran in its own world (a test-hooks trace of its decisions, since removed,
came through a handler that existed only in that world), and the manual
check's step 196 passed, a button in a web component held. The
integration tests that check the script are Linux's.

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

### A local page's links out of its folder

A local page is loaded with its own folder as its read access
(`load_url`), and WebKit drops a link out of that folder before it asks
the navigation delegate anything (the Human's hands-on, manual check step
237). But a link the user clicks on a local page opens a Markdown or
table file wherever it is (the Human's ruling of 2026-12-05 06:22, (a);
any other file only in the page's folder or below, which WebKit's read
access already allows). So the anchoring script, in its own world,
reports a click out of the folder on the top-level page itself and
prevents its default (`assets/content/anchoring.js`, "A local page's
link out of its folder"): a genuine one (`isTrusted`), in the main
frame, of the primary button with no modifier (here) or of the middle
button or with ⌘ (behind), on a `file:` link with no host, out of the
page's folder, with no target naming another window. Its one channel is the click
guard's script message handler, `makoGuard` (one of the two R3 allows),
added in the anchoring script's world only
(`addScriptMessageHandler:contentWorld:name:`, macOS 11), so the page's
own world has no `window.webkit` of ours and its scripts can't send one;
a page's script that clicks a link (`a.click()`) makes an event that
isn't trusted, which the script never reports. The guard's own messages
(a copy's report, a link's text) come on it too and are ignored here:
the guard at the widget is not built on macOS ("The guard at the
widget"). The script sends this message on macOS only
(`navigator.platform`), since WebKitGTK follows such a link itself.

The message is `F`, a tab, `here` or `behind` for a viewer's file by
its name, or `refused` for any other, a tab, and the link's address. It
is judged in the view that sent it, named by the message
itself (`WKScriptMessage`'s `webView`), not the one the handler was
added for: a pop-up's view shares its opener's user content controller
(`build_content`, `opener`), so its script's messages reach the
opener's handler. Every content view, a pop-up's included, is
remembered with its own judge (`FileLinks`, kept weakly by view in
`FILE_LINK_VIEWS`); a message from a view that isn't one of them, or
that isn't showing a `file:` page, or isn't from its main frame, or
names anything but a `file:` address with no host, is ignored.

A link to a Markdown or table file (`markdown::is_markdown`,
`grid::is_table`, the browser's own judgement of the name, whatever the
script said) is judged as a link the user followed (`wrapper::judging`,
`Followed::Here` or `Behind`) by that view's own judge
(`wrapper/mod.md`, `judge`), which opens it itself, judged and checked
again as it opens, as any such link is; it never loads in the view. Any
other is refused with its notice (`FileLinks::refuse`,
`ui::Refused::PageFileLink`, `OutsideFolder`), where WebKit alone would have dropped the
click with no word: a local page's script can steer the user's click (a
link swapped as it is pressed, or an invisible link over the page), so
only a viewer's file, which runs nothing, opens from outside the folder
(the security review of 2026-12-05). Each report is logged
(`file-link`).

The same handler hears a web page's `file:` link: a `W` message,
read by the function both systems share (`wrapper::web_file_link`,
`mod.md`). It is heard only from a remembered content
view's main frame showing an `http:` or `https:` page, logged
(`file-link`, how `web`), and handed to that view's callback (`FileLinks`'
`web`), which `guard_presses` sets: on macOS that is all it does, since
the guard at the widget isn't built here. The callback sends
`ViewEvent::WebFileLink`, as on Linux, and main asks before it opens.
The page judged here is `WKWebView`'s URL, which can be a provisional
load's before it commits; main checks the report's origin against the
address the page has committed, so a report heard during such a load
is credited to the right page or dropped.

What isn't covered: Return on a focused link is reported only if WebKit
makes its click from the key a trusted event (`detail` 0), and ⌘-Return
only if that click carries ⌘; a page's own listener that prevents the
click's default runs after the script's, so such a link is followed
anyway; a link in a frame, one naming another window, or a `file:` link
with a host (`file://server/…`) is left to WebKit, which drops it out
of the folder. The handler's class declares no protocol, as the
navigation delegates here don't, on the reading that WebKit calls its
selector without asking.

```rust
type WebLinkHeard = Box<dyn Fn(super::WebFileLink)>;

struct FileLinks {
    navigate: Rc<dyn Fn(String) -> bool>,
    refuse: Box<dyn Fn(String)>,
    web: RefCell<Option<WebLinkHeard>>,
}

thread_local! {
    static FILE_LINK_VIEWS: RefCell<Vec<(objc2::rc::Weak<WKWebView>, Rc<FileLinks>)>> = const { RefCell::new(Vec::new()) };
}

fn remember_file_links(view: &WebView, links: FileLinks) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    FILE_LINK_VIEWS.with(|views| {
        let mut views = views.borrow_mut();
        views.retain(|(v, _)| v.load().is_some());
        views.push((objc2::rc::Weak::from_retained(&webview), Rc::new(links)));
    });
}

fn file_links_of(webview: &WKWebView) -> Option<Rc<FileLinks>> {
    FILE_LINK_VIEWS.with(|views| {
        views.borrow().iter().find(|(v, _)| v.load().is_some_and(|v| std::ptr::eq(&*v, webview))).map(|(_, l)| l.clone())
    })
}

define_class!(
    #[unsafe(super(NSObject))]
    #[name = "MakoFileLinks"]
    struct FileLinkHandler;

    impl FileLinkHandler {
        #[unsafe(method(userContentController:didReceiveScriptMessage:))]
        fn did_receive(&self, _controller: &AnyObject, message: &AnyObject) {
            let main: bool = unsafe {
                let frame: Option<Retained<AnyObject>> = msg_send![message, frameInfo];
                frame.is_some_and(|f| msg_send![&*f, isMainFrame])
            };
            let body: Option<Retained<AnyObject>> = unsafe { msg_send![message, body] };
            let Some(text) = body.as_deref().and_then(|b| b.downcast_ref::<NSString>()).map(|t| t.to_string()) else { return };
            if text.starts_with("W\t") {
                let Some(link) = super::web_file_link(&text) else { return };
                let sender: Option<Retained<WKWebView>> = unsafe { msg_send![message, webView] };
                let links = sender.as_deref().and_then(file_links_of);
                let page = sender.as_deref().map(current_url_of).unwrap_or_default();
                let heard = main && links.is_some() && (page.starts_with("http:") || page.starts_with("https:"));
                crate::testlog::event!("file-link", { "url": link.url, "how": "web", "heard": heard });
                let Some(links) = links.filter(|_| heard) else { return };
                if let Some(web) = links.web.borrow().as_ref() {
                    web(link);
                }
                return;
            }
            let Some((how, url)) = text.strip_prefix("F\t").and_then(|r| r.split_once('\t')) else { return };
            let followed = match how {
                "here" => Some(super::Followed::Here),
                "behind" => Some(super::Followed::Behind),
                "refused" => None,
                _ => return,
            };
            let sender: Option<Retained<WKWebView>> = unsafe { msg_send![message, webView] };
            let links = sender.as_deref().and_then(file_links_of);
            let page = sender.as_deref().map(current_url_of).unwrap_or_default();
            let heard = main && links.is_some() && page.starts_with("file:") && is_local_file(url);
            crate::testlog::event!("file-link", { "url": url, "how": how, "heard": heard });
            let (Some(links), true) = (links, heard) else { return };
            let viewer = mako::viewer::markdown::is_markdown(url) || mako::grid::is_table(url);
            let Some(followed) = followed.filter(|_| viewer) else {
                (links.refuse)(url.to_string());
                return;
            };
            super::judging(followed, || (links.navigate)(url.to_string()));
        }
    }

    unsafe impl NSObjectProtocol for FileLinkHandler {}
);

fn is_local_file(url: &str) -> bool {
    url::Url::parse(url).is_ok_and(|u| u.scheme() == "file" && u.host_str().is_none_or(str::is_empty) && u.to_file_path().is_ok())
}

fn hear_file_links(view: &WebView) -> wry::Result<()> {
    use objc2_web_kit::WKContentWorld;
    let mtm = MainThreadMarker::new().ok_or(wry::Error::InitScriptError)?;
    let handler: Retained<FileLinkHandler> = unsafe { msg_send![FileLinkHandler::alloc(), init] };
    unsafe {
        let world = WKContentWorld::worldWithName(&NSString::from_str(super::ANCHORING_WORLD), mtm);
        let _: () = msg_send![
            &*view.manager(),
            addScriptMessageHandler: &*handler,
            contentWorld: &*world,
            name: &*NSString::from_str(GUARD_HANDLER)
        ];
    }
    Ok(())
}

const GUARD_HANDLER: &str = "makoGuard";
```

## Which view was clicked

A local event monitor sees every mouse press in the browser's windows
before AppKit handles it, and reports the ones that land on this view:
AppKit's own hit-test of the window's content view at the press
(`hitTest:`, given the point in the content view's superview's
coordinates) finds this view or a view inside it (a dialog's panel). A
press inside the view's bounds that lands on a view over it (the
right pane, the popup or a divider) is that view's, not the page's; the
drop targets over a launcher, the bar and a terminal answer no hit
(`Over`), so a press there still finds the view under them. The event goes on
unchanged. The monitor holds the view weakly, so a view
that is gone is never reported. The first press after the view is gone
removes the monitor, which then releases its handler; until then the
monitor costs one check per press (`watch_events`, which a content
view's count of presses uses too, below). Seen on a Mac (M5's sessions of 2026-11-21 and 22),
with the code before the hit-test: clicks in a page were reported
(`view-clicked` in the test log), and a click into the other half of a
pair moved the focus to it (step 116). Unchecked on a Mac under the
hit-test (the review of T3, round 2): that clicks in a page are still
reported, that step 116's focus move still happens, that a press on the
right pane over a page is not reported as the page's (manual
check, step 90), and the monitor's removal after its view goes.

```rust
pub fn on_click(view: &WebView, on: impl Fn() + 'static) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let presses: u64 = (1 << 1) | (1 << 3) | (1 << 25);
    watch_events(&webview, presses, move |webview, event| {
        if lands_in(webview, event) {
            on();
        }
    });
}
```

`watch_events` adds that monitor, for the events of `mask`, and calls
`seen` with the view and each event while the view lives; the first
event after it is gone removes the monitor.

```rust
fn watch_events(webview: &WKWebView, mask: u64, seen: impl Fn(&WKWebView, &NSEvent) + 'static) {
    let weak = objc2::rc::Weak::from_retained(&webview.retain());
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
        seen(&webview, unsafe { event.cast::<NSEvent>().as_ref() });
        event.as_ptr()
    });
    monitor.set(unsafe { msg_send![objc2::class!(NSEvent), addLocalMonitorForEventsMatchingMask: mask, handler: &*block] });
}
```

`lands_in` says whether a press lands on the view (or a view inside it),
by AppKit's hit-test of the window's content view, as above.

```rust
fn lands_in(webview: &WKWebView, event: &NSEvent) -> bool {
    unsafe {
        let event_window: *mut AnyObject = msg_send![event, window];
        let view_window: *mut AnyObject = msg_send![webview, window];
        if event_window.is_null() || event_window != view_window {
            return false;
        }
        let content: *mut AnyObject = msg_send![event_window, contentView];
        if content.is_null() {
            return false;
        }
        let at = event.locationInWindow();
        let above: *mut AnyObject = msg_send![content, superview];
        let at: NSPoint = if above.is_null() {
            at
        } else {
            msg_send![above, convertPoint: at, fromView: std::ptr::null::<AnyObject>()]
        };
        let hit: *mut AnyObject = msg_send![content, hitTest: at];
        !hit.is_null() && {
            let within: bool = msg_send![hit, isDescendantOf: webview];
            within
        }
    }
}
```

### Opened behind only after a press

WebKit on macOS doesn't say whether the user made a link's action
(`WKNavigationAction` publishes no such word, and its `_isUserInitiated`
is private, D160), so a page's script could otherwise open rows behind
by dispatching a ⌘-click or a middle click on a link itself (the
review's R2; Linux asks the engine, `is_user_gesture`). So, as the Human
ruled (D96, option b), a content view's presses and keys are counted as
AppKit hands them to the browser, before the view and WebKit see them,
by a second local monitor (`watch_presses`): a left press or a middle
press (`buttonNumber` 2) that lands in the view (`lands_in`), a right
press there, and a key down while the view, or a view inside it, has the
window's keyboard (its `firstResponder`). Each is told to the view's
`PressSeen` (`ui.md`) with its button and its modifiers
(`modifierFlags`): a key down as the keyboard's button only if it is
Return or the keypad's Enter (key codes 36 and 76), the key that opens a
focused link, and any other key as a button that opens nothing. Each
⌘-press, middle press or ⌘-Return adds one to the count, and any other
press or key sets it back to none; the view's main frame committing a
new page sets it back to none too (`navigation_committed`, in front of
wry's delegates), so a press left unspent on one page can't be spent by
the next. A link WebKit then reports opened behind (`behind_link`) is
opened only if the count isn't none, and spends one (`PressSeen::take`):
two quick ⌘-clicks on two links open both, even if WebKit asks about
the first after the second press. Otherwise it is logged
(`behind-unpressed`) and goes on as an ordinary navigation of the page,
as Linux lets a page's own ⌘-click navigate (the coordinator's ruling:
a page can navigate itself anyway). Nothing is timed (D57).

What it can tell: that the user pressed, in this view, on this page, a
button or key that opens a link behind, as many times as links are
opened, with no other press or key in the view after them. What it
can't: that WebKit's action came from that press. A page that sees the
user's ⌘-press or middle press (on text, on a link it cancels) can, with
no other press between, dispatch a ⌘-click of its own on a link of its
choosing, and that link opens behind: one per such press left unspent,
never more. Presses in other views (the bar among them), and the
system's own (a menu's), aren't counted for this view; none needs to
be, since the count only ever allows, and clearing it at the commit
covers a press made before the user went elsewhere. A press AppKit
gives the browser and that a view over the page takes (the downloads
panel, a divider) doesn't land in the view, and so isn't counted, nor
does it set the count back. Unchecked on a Mac: all of it; that a real
⌘-click's press comes before WebKit's action for it (AppKit hands the
press to the monitor before the view, and WebKit asks about the action
after the click, which is the press's release), and that a page's
dispatched ⌘-click on a link, with no press, is now refused (the manual
check's synthetic ⌘-click, counting `link-action` and `behind-unpressed`
in the log).

```rust
fn watch_presses(view: &WebView, pressed: Rc<mako::ui::PressSeen>) {
    use mako::ui::{Button, System};
    use objc2_app_kit::NSEventType as T;
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let mask: u64 = (1 << 1) | (1 << 3) | (1 << 10) | (1 << 25);
    watch_events(&webview, mask, move |webview, event| {
        let kind = event.r#type();
        let button = if kind == T::KeyDown {
            if !keys_go_to(webview, event) {
                return;
            }
            if matches!(event.keyCode(), 36 | 76) { Button::Keyboard } else { Button::Other }
        } else {
            if !lands_in(webview, event) {
                return;
            }
            match kind {
                T::LeftMouseDown => Button::Left,
                T::OtherMouseDown if event.buttonNumber() == 2 => Button::Middle,
                _ => Button::Other,
            }
        };
        pressed.saw(System::Mac, button, mods_of(event.modifierFlags()));
    });
}
```

`keys_go_to` says whether a key goes to the view: the event is for the
view's window, and the window's keyboard is the view or a view inside
it (a dialog's field over the page is one).

```rust
fn keys_go_to(webview: &WKWebView, event: &NSEvent) -> bool {
    unsafe {
        let event_window: *mut AnyObject = msg_send![event, window];
        let view_window: *mut AnyObject = msg_send![webview, window];
        if event_window.is_null() || event_window != view_window {
            return false;
        }
        let first: *mut AnyObject = msg_send![event_window, firstResponder];
        if first.is_null() {
            return false;
        }
        let is_view: bool = msg_send![first, isKindOfClass: objc2::class!(NSView)];
        is_view && {
            let within: bool = msg_send![first, isDescendantOf: webview];
            within
        }
    }
}
```

`quiet_tooltips` does nothing on macOS. AppKit hides a view's tooltip on
a press and shows one again only after the pointer moves. Unchecked on a
Mac: that a quick click on an unloaded lane's pill leaves no tooltip up
with its address (on Linux it did, W2).

```rust
pub fn quiet_tooltips(_view: &WebView) {}
```

`watch_menus` says whether one of a view's own menus is up, which on
Linux matters because its grab is reported as the window losing the
keyboard. On macOS a context menu leaves the window key, so a menu's
being up is never asked about here: it answers "none", always (the
window losing key status while a menu is up is an ordinary focus loss
there).
Unchecked on a Mac (T3's review, round 3): that a right-click in the
right pane leaves the popup open. Unchecked on a Mac too (it can't be
compiled here): the right pane's tabs, the bell's progress and the
bar without its Downloads button (the Human, 2026-12-05), written to
match Linux, where the `right-pane` scenario checks them.

```rust
pub fn watch_menus(_view: &WebView) -> Rc<Cell<bool>> {
    Rc::default()
}
```

## The guard at the widget

Not built on macOS yet (`wrapper/mod.md`, "The guard at the widget",
Q37): its handler is registered only to hear a local page's links out of
its folder ("A local page's links out of its folder"), and the guard's
own messages are ignored, so only the script's own guard runs, as before. A link's text (D218) is reported
through that same handler, so on a Mac the lane opened behind keeps an
empty title until the page loads. The design, and what to check on a
Mac, are in the Mac list (M5, "T3 Q37").

```rust
pub fn guard_presses(view: &WebView, _note: impl Fn(&str, &str) + 'static, file_link: impl Fn(super::WebFileLink) + 'static) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    if let Some(links) = file_links_of(&webview) {
        *links.web.borrow_mut() = Some(Box::new(file_link));
    }
}
```

## Keeping the focus

Not done on macOS: `set_focusable` does nothing. Whether a `WKWebView` may
take the keyboard is its `acceptsFirstResponder`, which wry's view class
decides, so Tab may still move the keyboard out of the focused page, to the
other pages of its row or to the bar.

```rust
impl Container {
    pub fn set_focusable(&self, _view: &WebView, _on: bool) {}
}

pub fn pin_unfocused(_view: &WebView) {}
```

## Find, zoom and printing

WKWebView's own find, zoom and printing (D139), by public API only
(D160). The zoom is wry's (`WebView::zoom`, which sets WKWebView's
`pageZoom`, macOS 11), so nothing of it is here.

**Find.** WKWebView has no public find bar of its own on macOS: its find
interaction (`findInteractionEnabled`, `findInteraction`, which shows
UIKit's find navigator) is iOS's and iPadOS's only, and the NSTextFinder
support Safari's find bar is built on is WebKit's private interface
(`_usePlatformFindUI`, the text finder client's asynchronous find). So
the bar is the browser's own, as on Linux (`ui::FindBar`,
`assets/chrome/find.html`), and the engine finds by its public
`findString:withConfiguration:completionHandler:` (macOS 11), with a
`WKFindConfiguration`: case-insensitive, wrapping round, forwards or
backwards. The engine moves to the match and selects it, and answers
whether it found one (`WKFindResult`'s `matchFound`), sent as the
view's `Found` naming the text it was asked for (`ui::FindAnswer`; each
call has its own completion handler); it doesn't count
matches, so the bar says "No matches" or nothing (`ui::FindState`).
`search` and `step` are the same search, `step` backwards for Previous:
each looks from the current selection, which a search leaves on the
match. `end` has nothing to take off the page: the public find draws no
highlights but the selection, which stays, as Safari leaves its last
match selected. `selected_text` reads the page's selection in a content
world of the browser's own (`mako-find`), whose `getSelection` a page's
script can't replace, as the full-screen exit's script runs (macOS 11),
and sends it as the view's `Selection`.

Unchecked on a Mac: all of this; the selectors are WebKit's public ones,
by Apple's documentation.

```rust
pub struct Finder {
    on: Rc<dyn Fn(mako::ui::FindAnswer)>,
    on_text: Rc<dyn Fn(String)>,
}

impl Finder {
    pub fn new(_view: &WebView, on: impl Fn(mako::ui::FindAnswer) + 'static, on_text: impl Fn(String) + 'static) -> Finder {
        Finder { on: Rc::new(on), on_text: Rc::new(on_text) }
    }

    pub fn search(&self, view: &WebView, text: &str) {
        self.find(view, text, false);
    }

    pub fn step(&self, view: &WebView, text: &str, forward: bool) {
        self.find(view, text, !forward);
    }

    pub fn end(&self, _view: &WebView) {}

    fn find(&self, view: &WebView, text: &str, backwards: bool) {
        let webview: Retained<WKWebView> = Retained::into_super(view.webview());
        let (on, asked) = (self.on.clone(), text.to_string());
        let done = RcBlock::new(move |result: *mut AnyObject| {
            let found: bool = !result.is_null() && unsafe { msg_send![result, matchFound] };
            on(mako::ui::FindAnswer::Found { text: asked.clone(), found });
        });
        unsafe {
            let config: Retained<AnyObject> = msg_send![objc2::class!(WKFindConfiguration), new];
            let _: () = msg_send![&*config, setCaseSensitive: false];
            let _: () = msg_send![&*config, setWraps: true];
            let _: () = msg_send![&*config, setBackwards: backwards];
            let _: () = msg_send![
                &*webview,
                findString: &*NSString::from_str(text),
                withConfiguration: &*config,
                completionHandler: &*done
            ];
        }
    }

    pub fn selected_text(&self, view: &WebView) {
        let Some(mtm) = MainThreadMarker::new() else { return };
        let webview: Retained<WKWebView> = Retained::into_super(view.webview());
        let on = self.on_text.clone();
        let done = RcBlock::new(move |value: *mut AnyObject, _error: *mut NSError| {
            if value.is_null() {
                return;
            }
            let text: bool = unsafe { msg_send![value, isKindOfClass: objc2::class!(NSString)] };
            if text {
                let value = unsafe { &*(value as *const NSString) };
                on(value.to_string());
            }
        });
        run_in_world(mtm, &webview, "mako-find", "getSelection().toString()", Some(&*done));
    }
}
```

**Printing** is WKWebView's print operation (`printOperationWithPrintInfo:`,
macOS 11) with the shared print info, run as a sheet on the page's window
(`runOperationModalForWindow:delegate:didRunSelector:contextInfo:`),
AppKit's print panel, as Safari prints. The sheet doesn't block: the
browser goes on while it is up, and its menus with it, so ⌘P could come
again, and the page's row could close (⌘W, or the page closing itself),
while it is up (review round 1). So:

- Print does nothing while the window has a sheet attached
  (`attachedSheet`): one print sheet at a time, as Safari, whose Print
  item is greyed then (`printing`, which main's menus could read; T5
  logs the press as `skipped` instead).
- The sheet's delegate (`PrintDone`) holds the page's web view until the
  sheet and the printing it starts are done (`printOperationDidRun:…`),
  so a page closed while its sheet is up is still there to print; the
  operation keeps its own printing view of it besides, by AppKit's rule
  that an operation keeps its view, but whether WebKit's printing view
  keeps the web view is not public. The delegate is held by the view
  itself, as an associated object, until the sheet ends (AppKit doesn't
  keep a sheet's delegate).
- The operation's view is given the web view's size before it runs
  (`setFrame:`): a WKWebView's print operation run as it comes has been
  reported (wry's and Tauri's users, on the web; not checked here) to
  print blank pages, and giving its view a frame is the fix those
  reports give. wry's own `print` sets the margins to zero and doesn't
  set the frame; here the shared print info's margins are left as the
  user last set them.

The test log has `print-dialog` as it is run (`open`), as it is not run
(`skipped`), and as it ends (`closed`, with whether it printed).
Unchecked on a Mac: all of it.

```rust
pub fn printing(view: &WebView) -> bool {
    let window: *mut AnyObject = unsafe { msg_send![&*view.webview(), window] };
    !window.is_null() && {
        let sheet: *mut AnyObject = unsafe { msg_send![window, attachedSheet] };
        !sheet.is_null()
    }
}

pub fn print(view: &WebView, id: &str) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    if printing(view) {
        crate::testlog::event!("print-dialog", { "entry": id, "state": "skipped" });
        return;
    }
    unsafe {
        let info: *mut AnyObject = msg_send![objc2::class!(NSPrintInfo), sharedPrintInfo];
        let operation: *mut AnyObject = msg_send![&*webview, printOperationWithPrintInfo: info];
        let window: *mut AnyObject = msg_send![&*webview, window];
        if operation.is_null() || window.is_null() {
            crate::testlog::event!("print-dialog", { "entry": id, "state": "skipped" });
            return;
        }
        let printed: *mut AnyObject = msg_send![operation, view];
        if !printed.is_null() {
            let bounds: NSRect = msg_send![&*webview, bounds];
            let _: () = msg_send![printed, setFrame: bounds];
        }
        let done = PrintDone::alloc().set_ivars(PrintIvars { id: id.to_string(), view: RefCell::new(Some(webview.clone())) });
        let done: Retained<PrintDone> = msg_send![super(done), init];
        hold(&*webview, &PRINT_KEY, &*done);
        crate::testlog::event!("print-dialog", { "entry": id, "state": "open" });
        let _: () = msg_send![
            operation,
            runOperationModalForWindow: window,
            delegate: &*done,
            didRunSelector: sel!(printOperationDidRun:success:contextInfo:),
            contextInfo: std::ptr::null_mut::<c_void>()
        ];
    }
}
```

`PrintDone` is the sheet's delegate: it holds the page's web view, and
when the sheet and its printing are done, logs it and lets the view go,
and itself with it (the association is cleared). Clearing the
association may release the delegate's last other hold on itself, in
the middle of its own method: so it holds itself (`_keep`) until the
method returns, and takes the view out of its cell in a statement of its
own, so no borrow of its fields is alive when it may go (review round
2).

```rust
struct PrintIvars {
    id: String,
    view: RefCell<Option<Retained<WKWebView>>>,
}

define_class!(
    #[unsafe(super(NSObject))]
    #[name = "MakoPrintDone"]
    #[ivars = PrintIvars]
    struct PrintDone;

    impl PrintDone {
        #[unsafe(method(printOperationDidRun:success:contextInfo:))]
        fn did_run(&self, _operation: *mut AnyObject, success: objc2::runtime::Bool, _context: *mut c_void) {
            crate::testlog::event!("print-dialog", { "entry": self.ivars().id, "state": "closed", "response": if success.as_bool() { "print" } else { "cancel" } });
            let _keep: Retained<PrintDone> = self.retain();
            let view = self.ivars().view.borrow_mut().take();
            if let Some(view) = view {
                let_go(&*view, &PRINT_KEY);
            }
        }
    }
);

static PRINT_KEY: [u8; 1] = [0];
```

## The Settings window

The Settings window (D198, a window since the Human's ruling of
2026-11-25) is a second tao window, which main describes (`main.md`,
"The settings") and this makes: a window of its own, not a child of the
browser's (a child window moves with its parent, which Safari's
Settings doesn't). Its one view is built as the browser's views are, a
child view of the window (`build_as_child`), placed to fill it once,
since the window isn't resizable: so it is wry's view as every other,
which refuses key equivalents, and the ⌘ keys go to the menu bar as
they do from the browser's window (under "The menu bar"): ⌘C, ⌘V and
the other editing items to the first responder, the Settings page's
field, and the browser's commands to main. tao, wry and AppKit's public
`NSWindow` only; no private API.

Unchecked on a Mac: all of it, written from tao's, wry's and Apple's
documentation and wry's source; among it, whether AppKit lists the
window in the Window menu (Safari's Settings isn't listed), and what
it does over the browser's window full screen.

`show` places it at `at`, if given, before showing it: logical points,
with y down from the top of the primary screen, as tao's positions are,
turned into AppKit's, whose origin is the primary screen's bottom left
with y up (the first of `NSScreen`'s `screens` is the primary; its
height less `at`'s y), and sent straight to the window
(`setFrameTopLeftPoint:`), at once. Not tao's `set_outer_position`,
which on macOS queues that call on the main queue (tao 0.37.2,
`set_frame_top_left_point_async`), so a window shown right after it
appeared at its old place and then moved. Points are the same whatever
a screen's scale, so a second screen at another scale is no matter.
Then it brings it back if it was minimized (it can't be,
`with_minimizable(false)`, but AppKit's Window menu or a script could)
and shows it and makes it the key window: tao's `set_minimized`
(`deminiaturize:`), `set_visible` and `set_focus`, which are calls made
at once; `set_focus` does nothing to a window still minimized, hence
the order.

```rust
pub struct ViewWindow {
    window: Window,
}

impl ViewWindow {
    pub fn new(
        event_loop: &tao::event_loop::EventLoopWindowTarget<super::AppEvent>,
        builder: tao::window::WindowBuilder,
        _parent: &Window,
    ) -> ViewWindow {
        ViewWindow { window: builder.build(event_loop).expect("settings window") }
    }

    pub fn window(&self) -> &Window {
        &self.window
    }

    // Linux takes the window's close keys before the page (`linux.md`).
    // On the Mac, ⌘W is the menu bar's Close row, and Escape does not
    // close Settings (`ui::closes_settings`).
    pub fn on_close_key(&self, _on: impl Fn(mako::ui::SettingsKey, mako::ui::Mods) + 'static) {}

    pub fn show(&self, at: Option<tao::dpi::LogicalPosition<i32>>) {
        if let Some(at) = at {
            let window = self.window.ns_window() as *mut AnyObject;
            // SAFETY: the window is tao's, alive while `self` is; NSScreen's
            // `screens` and `frame` and NSWindow's `setFrameTopLeftPoint:` are
            // public AppKit, called on the main thread, as tao is.
            unsafe {
                let screens: *mut AnyObject = msg_send![objc2::class!(NSScreen), screens];
                let first: *mut AnyObject = if screens.is_null() { std::ptr::null_mut() } else { msg_send![screens, firstObject] };
                if !first.is_null() {
                    let primary: NSRect = msg_send![first, frame];
                    let top_left = NSPoint::new(f64::from(at.x), primary.origin.y + primary.size.height - f64::from(at.y));
                    let _: () = msg_send![window, setFrameTopLeftPoint: top_left];
                }
            }
        }
        self.window.set_minimized(false);
        self.window.set_visible(true);
        self.window.set_focus();
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        let size: wry::dpi::LogicalSize<f64> = self.window.inner_size().to_logical(self.window.scale_factor());
        let bounds = wry::Rect {
            position: wry::dpi::Position::Logical(wry::dpi::LogicalPosition { x: 0.0, y: 0.0 }),
            size: wry::dpi::Size::Logical(size),
        };
        builder.with_bounds(bounds).build_as_child(&self.window)
    }
}
```

### Its folder chooser

The settings' Downloads folder (D180) is chosen with AppKit's own open
panel (`NSOpenPanel`), choosing folders only, one, with New Folder, run
as a sheet on the Settings window (`beginSheetModalForWindow:completionHandler:`),
as Safari asks for its downloads folder. A sheet doesn't block the event
loop. Its answer comes to the completion handler: the folder's URL for
`NSModalResponseOK` (1), a cancel otherwise; its path is handed on
(`done`), or, for a URL that isn't a file's (`isFileURL`) or has no path,
that it isn't local, which main refuses with a notice.
One sheet at a time on the window (`attachedSheet`, as Print's): a second
Choose… while one is up does nothing, logged as skipped. Public API only
(D160): `NSOpenPanel`'s documented calls. The test log has
`folder-chooser` as it shows (`open`) and as it is answered (`closed`,
with the path or none).

Unchecked on a Mac: all of it, written from Apple's documentation.

```rust
impl ViewWindow {
    pub fn choose_folder(&self, title: &str, start: Option<&Path>, done: impl Fn(mako::ui::FolderChoice) + 'static) {
        use mako::ui::FolderChoice;
        let window = self.window.ns_window() as *mut AnyObject;
        let sheet: *mut AnyObject = unsafe { msg_send![window, attachedSheet] };
        if !sheet.is_null() {
            crate::testlog::event!("folder-chooser", { "state": "skipped" });
            return;
        }
        unsafe {
            let panel: Retained<AnyObject> = msg_send![objc2::class!(NSOpenPanel), openPanel];
            let _: () = msg_send![&*panel, setCanChooseFiles: false];
            let _: () = msg_send![&*panel, setCanChooseDirectories: true];
            let _: () = msg_send![&*panel, setCanCreateDirectories: true];
            let _: () = msg_send![&*panel, setAllowsMultipleSelection: false];
            let _: () = msg_send![&*panel, setMessage: &*NSString::from_str(title)];
            if let Some(start) = start {
                let url = NSURL::fileURLWithPath_isDirectory(&NSString::from_str(&start.to_string_lossy()), true);
                let _: () = msg_send![&*panel, setDirectoryURL: &*url];
            }
            let answered = panel.clone();
            let handler = RcBlock::new(move |response: isize| {
                let folder = if response == 1 {
                    let url: *mut NSURL = msg_send![&*answered, URL];
                    let local = url.as_ref().filter(|u| u.isFileURL());
                    match local.and_then(|u| u.path()) {
                        Some(p) => FolderChoice::Folder(PathBuf::from(p.to_string())),
                        None => FolderChoice::NotLocal,
                    }
                } else {
                    FolderChoice::Cancelled
                };
                crate::testlog::event!("folder-chooser", { "state": "closed", "answer": format!("{folder:?}") });
                done(folder);
            });
            let _: () = msg_send![&*panel, beginSheetModalForWindow: window, completionHandler: &*handler];
        }
        crate::testlog::event!("folder-chooser", { "state": "open" });
    }
}
```

## The file picker

Open File… (D290) opens AppKit's own open panel
(`NSOpenPanel`), choosing one file of any kind, no folders, run as a sheet on the
browser's window (`beginSheetModalForWindow:completionHandler:`), as
the folder chooser above is on the Settings window. Its answer comes to
the completion handler: the file's path for `NSModalResponseOK` (1), if
its URL is a file's, none otherwise; it is handed on (`done`). One sheet
at a time on the window (`attachedSheet`): a second Open File… while one
is up does nothing, logged as skipped. Public API only (D160). The test log has
`file-chooser` as it shows (`open`) and as it is answered (`closed`).

Unchecked on a Mac: all of it, written from Apple's documentation.

```rust
impl Container {
    pub fn choose_file(&self, title: &str, done: impl Fn(Option<PathBuf>) + 'static) {
        let window = self.window.ns_window() as *mut AnyObject;
        let sheet: *mut AnyObject = unsafe { msg_send![window, attachedSheet] };
        if !sheet.is_null() {
            crate::testlog::event!("file-chooser", { "state": "skipped" });
            return;
        }
        unsafe {
            let panel: Retained<AnyObject> = msg_send![objc2::class!(NSOpenPanel), openPanel];
            let _: () = msg_send![&*panel, setCanChooseFiles: true];
            let _: () = msg_send![&*panel, setCanChooseDirectories: false];
            let _: () = msg_send![&*panel, setAllowsMultipleSelection: false];
            let _: () = msg_send![&*panel, setMessage: &*NSString::from_str(title)];
            let answered = panel.clone();
            let handler = RcBlock::new(move |response: isize| {
                let file = if response == 1 {
                    let url: *mut NSURL = msg_send![&*answered, URL];
                    url.as_ref().filter(|u| u.isFileURL()).and_then(|u| u.path()).map(|p| PathBuf::from(p.to_string()))
                } else {
                    None
                };
                let path = file.as_ref().map(|p| p.display().to_string());
                crate::testlog::event!("file-chooser", { "state": "closed", "path": path });
                done(file);
            });
            let _: () = msg_send![&*panel, beginSheetModalForWindow: window, completionHandler: &*handler];
        }
        crate::testlog::event!("file-chooser", { "state": "open" });
    }
}
```

## The save panel

A Markdown page's Save As… (`main.md`, "Save As") opens AppKit's own save
panel (`NSSavePanel`), run as a sheet on the browser's window
(`beginSheetModalForWindow:completionHandler:`), as a Mac document app's
Save As does: in `folder` (the downloads folder from Settings,
`setDirectoryURL:`), with `name` (the file's own name,
`setNameFieldStringValue:`), titled (`setTitle:`) but with no message,
as TextEdit's sheet has none, New Folder offered, and no file types set,
so the name is kept as typed. The panel asks itself before it replaces a
file already there. Its answer comes to the completion handler: the
file's path for `NSModalResponseOK` (1), if its URL is a file's, none
otherwise; it is handed on (`done`). One sheet at a time on the window
(`attachedSheet`): a second Save As while one is up does nothing, logged
as skipped, and says so (`false`). Public API only (D160). The test log
has `save-panel` as it shows (`open`) and as it is answered (`closed`).

Unchecked on a Mac: all of it, written from Apple's documentation.

```rust
impl Container {
    pub fn choose_save(&self, title: &str, folder: Option<&Path>, name: &str, done: impl Fn(Option<PathBuf>) + 'static) -> bool {
        let window = self.window.ns_window() as *mut AnyObject;
        let sheet: *mut AnyObject = unsafe { msg_send![window, attachedSheet] };
        if !sheet.is_null() {
            crate::testlog::event!("save-panel", { "state": "skipped" });
            return false;
        }
        unsafe {
            let panel: Retained<AnyObject> = msg_send![objc2::class!(NSSavePanel), savePanel];
            let _: () = msg_send![&*panel, setCanCreateDirectories: true];
            let _: () = msg_send![&*panel, setTitle: &*NSString::from_str(title)];
            let _: () = msg_send![&*panel, setNameFieldStringValue: &*NSString::from_str(name)];
            if let Some(folder) = folder {
                let url = NSURL::fileURLWithPath_isDirectory(&NSString::from_str(&folder.to_string_lossy()), true);
                let _: () = msg_send![&*panel, setDirectoryURL: &*url];
            }
            let answered = panel.clone();
            let handler = RcBlock::new(move |response: isize| {
                let file = if response == 1 {
                    let url: *mut NSURL = msg_send![&*answered, URL];
                    url.as_ref().filter(|u| u.isFileURL()).and_then(|u| u.path()).map(|p| PathBuf::from(p.to_string()))
                } else {
                    None
                };
                let path = file.as_ref().map(|p| p.display().to_string());
                crate::testlog::event!("save-panel", { "state": "closed", "path": path });
                done(file);
            });
            let _: () = msg_send![&*panel, beginSheetModalForWindow: window, completionHandler: &*handler];
        }
        crate::testlog::event!("save-panel", { "state": "open", "folder": folder.map(|f| f.display().to_string()), "name": name });
        true
    }
}
```

## The keys

The browser's keys are its menu items' key equivalents here (under "The
menu bar"), which AppKit hands the menu before any view, so the container
reads no keys: `on_command` and `mark_keyboard` do nothing, and a command
comes from the menu instead. A page can't take any of them first, as
Linux lets it take the unreserved ones (`ui::route`; `linux.md`, "The
keys"); and in a terminal, ⇧⌘] and ⇧⌘[ still change rows, and the
hidden items of Next and Previous row's second keys are greyed
(`ui::MenuItemState::second_key`), so AppKit gives ⌃Tab to the
terminal, which is unchecked on a Mac.

```rust
impl Container {
    pub fn on_command(&self, _on: impl Fn(mako::ui::Command) + 'static) {}

    pub fn mark_keyboard(&self, _view: &WebView, _holder: mako::ui::Holder) {}
}
```

## Refusing drags from outside

Refusing a drag by where it started needs the view's own dragging
methods, which wry's view class decides, so on a view that takes no drop
`guard_drags` does nothing on macOS: wry's drag handler (`wrapper/mod.md`)
is expected to block dropped files on the views whose handler returns
`true`, but not text, and not on the pane; that is unchecked on a Mac. A
view given `takes` (the launcher, the bar and the terminals) is given a
drop target of its own over it, which takes what is dropped natively
(`take_natively`, under "Taking drops on the launcher, the bar and the
terminals"). Every one of the browser's own views is given
the right-click menu's hook here, as it is built (`hook_link_menu`, under
"Downloading from the link menu"), so the bar's menu is the browser's
from the start.

```rust
pub fn guard_drags(
    view: &WebView,
    _on_refused: impl Fn() + 'static,
    _on_over: impl Fn() + 'static,
    takes: Option<super::Takes>,
) {
    hook_link_menu(view);
    if let Some(takes) = takes {
        take_natively(view, takes);
    }
}
```

## The primary selection

The Mac has no primary selection (D222): `read_selection` has nothing to
read.

```rust
pub fn read_selection(done: impl FnOnce(Option<mako::viewer::Selection>) + 'static) {
    done(None);
}
```

## Watching drops on a page

A drop on a web page works only on an element that takes it (D97, D144):
a navigation of the content view to exactly the address dropped is
refused, once (`wrapper/mod.md`), and the address is marked here. wry's
drag-and-drop handler is the only place a drop is seen on macOS, and it
gives only file paths: `watch_drop`, the handler `build_content` gives
every content view, marks the first one's `file:` URL in the view's
navigator, and returns `false`, so the drop goes on to WebKit and the page
as before. So on macOS a dropped link isn't marked, and no press or key
ends a mark (the user's own navigation still does). Seen on a Mac for
files (M5's session of 2026-11-21, steps 145 to 147): a file dropped on
a page's drop zone reached the page, and one dropped where the page
takes no drop was marked and its navigation refused (`Refuse(Dropped)`).
Unchecked on a Mac: that a dropped link isn't marked.

A page under a dialog takes no drop: the drag shield over the page
refuses every drag the page could take ("Dialogs", "The panel"), with no
"+" on the cursor. In M5's Mac run a file dropped on the dimmed area
around an alert was held, and opened in the page once the alert was
answered: the drag reached the page's view, past the panel, then a
subview of the page's view (likely because WKWebView finds a drag's
destination itself). So, should a drag still reach the page's view while
it has a dialog (`panel_of`), its own drag handler keeps it from WebKit
and the page: a drag entering, moving or dropped is answered `true`. That
is not a refusal on screen: wry 0.57.1 (`drag_drop.rs`) answers `true`
with "copy" as a drag enters and moves and with a drop taken, and
`false` with whatever WebKit answers, except that as a drag moves it
turns WebKit's "none" into "copy"; no answer of the handler's makes wry
say "none" while the drag moves. So the cursor may show "+" there, but
the page gets nothing. The drag's leaving is always passed on, so WebKit
never keeps a drag it saw enter (one that entered before the dialog
came). Each is logged (`drop-under-dialog`) for the Mac run, and so is
the address marked for a drop (`page-drop-marked`), for the other open
question there: a file dropped on a loaded page opened it (D97 says it
shouldn't), which means WebKit's load of it wasn't refused, or wasn't to
the address marked (the `navigation` events say which).

```rust
fn watch_drop(
    nav: Rc<RefCell<mako::ui::ViewNavigator>>,
    built: Rc<std::cell::OnceCell<objc2::rc::Weak<WKWebView>>>,
) -> impl Fn(wry::DragDropEvent) -> bool + 'static {
    move |event| {
        let leaving = matches!(event, wry::DragDropEvent::Leave);
        let under_dialog = built.get().and_then(|w| w.load()).is_some_and(|w| panel_of(&w).is_some());
        if under_dialog && !leaving {
            crate::testlog::event!("drop-under-dialog", { "drop": matches!(event, wry::DragDropEvent::Drop { .. }) });
            return true;
        }
        if let wry::DragDropEvent::Drop { paths, .. } = event {
            if let Some(url) = paths.first().and_then(|p| url::Url::from_file_path(p).ok()) {
                crate::testlog::event!("page-drop-marked", { "url": url.as_str() });
                nav.borrow_mut().dropped(url.as_str());
            }
        }
        false
    }
}
```

## Taking drops on the launcher, the bar and the terminals

A view given `takes` (the launcher, D118, D143; the bar, M5 T12; a
terminal, D221) takes a drop from outside itself natively, never showing it to its page, as on
Linux. wry's drag-and-drop handler gives no more than the paths of the
files dropped, and nothing of where the drag started, so a link or text
dropped there was never taken, and a link dropped on the address field
did nothing (M5 Q14). So the view gets a drop target of its own
(`DropTarget`), an AppKit view laid over the whole web view as its
sibling (`Over`, under "Dialogs": a subview of the web view isn't asked
for drags, as the dialog panel showed in M5's Mac run), following its
frame, registered for the pasteboard's URL, file URL and plain-text
types, which reads the drag's pasteboard itself (`take_natively`, below).
A drop on it hands `takes` what it carried, as Linux's does: the
addresses (URLs, a file's or folder's as its `file:` URL), in the
pasteboard's order, or if there are none, the text as one item; and
whether the drag came from one of the browser's own views (`from_view`).
AppKit tells that by the drag's source (`draggingSource`), which it gives
only for a drag that started in this application, and is then the view
it started in (a web page's `WKWebView`, for a link dragged from a page).
So a drag with a source came from one of our views, as on Linux, where
GTK names a source widget only for a drag of this process; and a drag
with none came from another app (Finder, TextEdit, another browser). This
is what keeps D147 on macOS: a page's `file:`, `data:` or `blob:` link
dragged onto the bar or the launcher is refused by `refused_from_page`,
since it comes with `from_view` true; a file from Finder comes with it
false, and opens (M5 Q10). A drag that started in the target's own
view (text dragged within the address field) is refused, as wry's handler
refused it before. What `takes` says it took is the drop's answer: the
bar takes a file as anything else with an address (`bar_drops`,
`wrapper/mod.md`; M5 Q10, the Human), so a file dropped there opens as typed.
As a drag enters and moves, the target answers "copy" for a drag that
carries anything it reads, and "none" otherwise.

The target lets every press, the wheel, a right-click and the pointer
through to the page (`hitTest:` answers none, and AppKit then asks the
views below it, the web view among them), so it changes nothing but
drops. AppKit finds a drag's destination by the views' frames and
registered types, not by `hitTest:` (seen on a Mac: steps 139 and 144,
below). Were it not to
find the target, the drag would go to the web view, where wry's handler
(`take_drops`, below) takes nothing: wry gives it the files' paths and
nothing of where the drag started, so it can't tell a page's `file:`
link from a file from Finder, and taking it as from outside would open a
page's link, past D147 (M5 Q10's risk). So a drop there does nothing,
which is safe and seen: a drag that reaches the target is logged
(`drag-on-drop-target`) and one that reaches wry's handler
(`drop-via-wry`), so the Mac run sees which path a drop took.

Checked on a Mac in part. At M5's session of 2026-11-21: a file dragged
from Finder onto the launcher opened in its row (step 139), and a page's
`data:` link dragged onto the address field reached the target
(`drag-on-drop-target`) and was refused as from a page (step 144). At
the session of 2026-11-22 (a build of `50852f8`): three files dragged
together onto a launcher opened in order, the first in its row (step
140); text from TextEdit dropped on a launcher opened as an address, and
words that aren't one were refused with the notice (step 141); and a
page's web link dragged onto the field opened in the row, while its
`blob:` link was refused as the `data:` one was (step 144). Unchecked:
text and links from another app on the bar, and a page's `file:` link
(its drag didn't start). For the launcher this goes beyond
Q14, which named the bar: the target is given to every view with
`takes`, so on macOS a link or text dropped on the launcher now opens
there too, as D143 says and Linux does (to the Human, M5 T20).

A terminal (D221) has the same target, so on macOS a file from
Finder dropped on a terminal comes as its `file:` URL, and becomes its
quoted path, and text from another app comes as text; a terminal answers
"copy" as the drag moves, for anything it carries. At the drop, one that
makes no text (only white space) types nothing, and one whose name or
link can't be typed exactly for the shell, that holds a path or a link
for a shell Mako doesn't quote for, or that is over the paste limit, is
refused with the terminal's notice (`viewer::dropped_text`); either way
the drag is told nothing was dropped.

wry's handler, still given to the view as it is built, returns `true` to
keep any drag the target doesn't take from WebKit and the page.

`take_natively` lays the target over the view (`Over`), with the
dragged types registered. The target holds `takes` and the view, weakly,
to know a drag of the view's own. The `Over` is kept by the web view
itself, as an associated object (`OverHeld`), so it goes, the target
taken out of the window, when the web view goes (a launcher replaced by
what the user chose): a target left behind would take drops meant for
whatever is put in its place. Until the web view is freed, which WebKit
may put off a little after wry takes it out of the window, the target
takes nothing once its web view is out of the window (`carried`).

```rust
fn take_natively(view: &WebView, takes: super::Takes) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let ivars = DropTargetIvars { takes: takes.take, over: takes.over, view: objc2::rc::Weak::from_retained(&webview) };
    let target = webview.mtm().alloc::<DropTarget>().set_ivars(ivars);
    let target: Retained<DropTarget> = unsafe { msg_send![super(target), initWithFrame: webview.frame()] };
    let types = unsafe { [NSPasteboardTypeURL, NSPasteboardTypeFileURL, NSPasteboardTypeString] };
    target.registerForDraggedTypes(&objc2_foundation::NSArray::from_slice(&types));
    hidden_from_assistive(&target);
    let Some(over) = Over::lay(&webview, Retained::into_super(target)) else { return };
    let held = OverHeld::alloc().set_ivars(over);
    let held: Retained<OverHeld> = unsafe { msg_send![super(held), init] };
    hold(&*webview, &OVER_KEY, &*held);
}
```

`OverHeld` holds an `Over` for the object it is associated with, and
drops it, so the sibling goes, when that object is freed. Its key is the
address of `OVER_KEY`, which nothing else uses.

```rust
define_class!(
    #[unsafe(super(NSObject))]
    #[name = "MakoOverHeld"]
    #[ivars = Over]
    struct OverHeld;
);

static OVER_KEY: [u8; 1] = [0];
```

`DropTarget` is that view. As a drag enters and moves it says "copy" if
it would hand `takes` anything (`carried`), and at the drop it hands it
over and answers whether `takes` took it. A drag it would take entering
tells `over` so (`Takes::over`, the launcher's outline); the drag
leaving it (`draggingExited:`), dropped (`performDragOperation:`) or
ended (`draggingEnded:`) tells it the drag is gone. Unchecked on a Mac:
the outline written from AppKit's documentation of these calls.

```rust
struct DropTargetIvars {
    takes: super::Drops,
    over: Rc<dyn Fn(bool)>,
    view: objc2::rc::Weak<WKWebView>,
}
```

```rust
define_class!(
    #[unsafe(super(NSView))]
    #[name = "MakoDropTarget"]
    #[ivars = DropTargetIvars]
    struct DropTarget;

    impl DropTarget {
        #[unsafe(method(hitTest:))]
        fn hit_test(&self, _point: NSPoint) -> *mut NSView {
            std::ptr::null_mut()
        }

        #[unsafe(method(accessibilityHitTest:))]
        fn accessibility_hit_test(&self, point: NSPoint) -> *mut AnyObject {
            accessibility_below(self, point)
        }

        #[unsafe(method(draggingEntered:))]
        fn dragging_entered(&self, drag: &AnyObject) -> NSDragOperation {
            crate::testlog::event!("drag-on-drop-target", {});
            if self.carried(drag).is_some() {
                (self.ivars().over)(true);
            }
            self.operation(drag)
        }

        #[unsafe(method(draggingExited:))]
        fn dragging_exited(&self, _drag: Option<&AnyObject>) {
            (self.ivars().over)(false);
        }

        #[unsafe(method(draggingEnded:))]
        fn dragging_ended(&self, _drag: Option<&AnyObject>) {
            (self.ivars().over)(false);
        }

        #[unsafe(method(draggingUpdated:))]
        fn dragging_updated(&self, drag: &AnyObject) -> NSDragOperation {
            self.operation(drag)
        }

        #[unsafe(method(performDragOperation:))]
        fn perform_drag(&self, drag: &AnyObject) -> bool {
            (self.ivars().over)(false);
            match self.carried(drag) {
                Some(carried) => (self.ivars().takes)(carried),
                None => false,
            }
        }
    }
);
```

```rust
impl DropTarget {
    fn operation(&self, drag: &AnyObject) -> NSDragOperation {
        if self.carried(drag).is_some() { NSDragOperation::Copy } else { NSDragOperation::None }
    }
}
```

`carried` is what a drag carries, as `takes` is given it, or none for a
drag of the view's own, one that carries nothing it reads, or any once
the web view is gone or out of the window: the
addresses first (`readObjectsForClasses:` with `NSURL`, which reads the
file URLs of Finder's drags and the links of a page's), a file reference
URL (`file:///.file/id=…`) read as the file's path, as wry reads them;
then, with no address, the plain text, unless it is empty.

```rust
impl DropTarget {
    fn carried(&self, drag: &AnyObject) -> Option<super::Carried> {
        let source: *mut AnyObject = unsafe { msg_send![drag, draggingSource] };
        let own = self.ivars().view.load().filter(|v| unsafe { v.superview() }.is_some())?;
        if std::ptr::eq(Retained::as_ptr(&own).cast::<AnyObject>(), source) {
            return None;
        }
        let pasteboard: Retained<NSPasteboard> = unsafe { msg_send![drag, draggingPasteboard] };
        let classes = objc2_foundation::NSArray::from_slice(&[<NSURL as objc2::ClassType>::class()]);
        let read = unsafe { pasteboard.readObjectsForClasses_options(&classes, None) };
        let urls: Vec<String> = read
            .iter()
            .flat_map(|all| all.iter())
            .filter_map(|o| o.downcast::<NSURL>().ok())
            .filter_map(|u| if u.isFileURL() { u.filePathURL() } else { Some(u) })
            .filter_map(|u| u.absoluteString().map(|a| a.to_string()))
            .collect();
        let from_view = !source.is_null();
        if !urls.is_empty() {
            return Some(super::Carried { items: urls, text: false, from_view });
        }
        let text = pasteboard.stringForType(unsafe { NSPasteboardTypeString }).map(|t| t.to_string());
        let text = text.filter(|t| !t.is_empty())?;
        Some(super::Carried { items: vec![text], text: true, from_view })
    }
}
```

`take_drops` is wry's handler for such a view, given as it is built: it
keeps every drag from WebKit and the page, and hands nothing to `takes`
(above: it can't tell where a drag started). A drop that reaches it is
only logged.

```rust
pub fn take_drops<'a>(builder: WebViewBuilder<'a>, _takes: &super::Takes) -> WebViewBuilder<'a> {
    builder.with_drag_drop_handler(move |event| {
        if let wry::DragDropEvent::Drop { paths, .. } = event {
            crate::testlog::event!("drop-via-wry", { "paths": paths.len() });
        }
        true
    })
}
```

`LOADS_FOLDERS` says whether the engine shows a folder's `file:` address.
WKWebView loads none: in M5's Mac run a folder dropped on the launcher
loaded nothing and the row held no address (T20's B53, its probe still to
confirm the error, `NSURLErrorDomain` with a directory code), and a
package (an app, an `.rtfd`), a folder on disk, loads nothing either. So
a folder or a package dropped on the launcher or the bar, or typed as a
`file:` address, is refused with a notice instead
(`ui::refuses_folder`, `ui::user_address`; M5 Q26, the Agent's default,
provisional).

```rust
pub const LOADS_FOLDERS: bool = false;
```

`behind_in_folder` says whether a local page's link opened behind to a
file that is neither Markdown nor a table must lie in the page's folder
or below (`wrapper/mod.md`, `judge`). On macOS it must: a click on such
a link out of the folder opens nothing (the Human's ruling of 2026-12-05
06:22, (a); "A local page's links out of its folder"), so behind opens
nothing either.

```rust
pub fn behind_in_folder() -> bool {
    true
}
```

## The saved store

Trusted pages share WebKit's default website-data store
(`WKWebsiteDataStore.defaultDataStore`, D167), which keeps its data where
WebKit chooses for the app, in its own format: in `~/Library` locations
such as `WebKit`, `HTTPStorages` and `Caches` (unchecked: no Mac session
has looked).
wry 0.57.1 gives a view that store when it is built neither incognito nor
with a store identifier, as every trusted view is (on wry's context,
`wrapper/mod.md`). A store of Mako's own by identifier
(`dataStoreForIdentifier:`) needs macOS 14, and Mako supports 13 (D155),
so the default store is the one. The context is wry's own, holding
nothing the store needs: wry's macOS code reads nothing of it but the
schemes registered on it, and none are. Downloads are followed per view
(`front_delegates`), as for every content view, so nothing is added for
them. The folder is not used.

```rust
pub struct SavedContext {
    wry: wry::WebContext,
}

pub fn saved_context(_dir: &Path, _downloads: &Downloads) -> wry::Result<SavedContext> {
    Ok(SavedContext { wry: wry::WebContext::new(None) })
}
```

`wry` lends wry's context, for a trusted view to be built on. `clear`
asks the default store to remove, modified since the distant past (all of
it), either its cookies and site data (every type WebKit names,
`allWebsiteDataTypes`, but the two caches; macOS has no public type for
HSTS, so it is never cleared, as on Linux) or its cache (the disk cache
and the memory cache). Clearing cookies first forgets the trusted pages'
kept sign-ins (`forget_sign_ins`, under "The sign-in box"); whether
WebKit's own session credentials go with the store's data on macOS is
unchecked. `done` is called when WebKit's completion handler runs; WebKit
reports no failure. Unchecked on a Mac.

```rust
impl SavedContext {
    pub fn wry(&mut self) -> &mut wry::WebContext {
        &mut self.wry
    }

    pub fn clear(&self, what: super::WebData, done: impl FnOnce(Result<(), String>) + Send + 'static) {
        use objc2_foundation::NSSet;
        use objc2_web_kit::{WKWebsiteDataStore, WKWebsiteDataTypeDiskCache, WKWebsiteDataTypeMemoryCache};
        let Some(mtm) = MainThreadMarker::new() else {
            return done(Err("the saved store is cleared on the main thread only".to_string()));
        };
        let caches: [&NSString; 2] = unsafe { [WKWebsiteDataTypeDiskCache, WKWebsiteDataTypeMemoryCache] };
        let types: Retained<NSSet<NSString>> = match what {
            super::WebData::Cookies => {
                forget_sign_ins(true);
                let all = unsafe { WKWebsiteDataStore::allWebsiteDataTypes(mtm) };
                let kept: Vec<Retained<NSString>> = all.iter().filter(|t| !caches.iter().any(|c| **c == **t)).collect();
                NSSet::from_retained_slice(&kept)
            }
            super::WebData::Cache => NSSet::from_slice(&caches),
        };
        let done = Cell::new(Some(done));
        let block = RcBlock::new(move || {
            if let Some(done) = done.take() {
                done(Ok(()));
            }
        });
        let store = unsafe { WKWebsiteDataStore::defaultDataStore(mtm) };
        unsafe { store.removeDataOfTypes_modifiedSince_completionHandler(&types, &NSDate::distantPast(), &block) };
    }
}
```

In a test-hooks build, `on_store_freed` watches nothing on macOS: an
untrusted page's own store is its view's configuration's, and the view's
own end is logged (`view-freed`, below). That the store is freed with
the view, and its cookies with it, is unchecked on macOS.

wry's download hook is given to each view on macOS, as the view's own
navigation delegate answers its downloads, so trusted views are given it
too.

```rust
pub const DOWNLOAD_HOOKS_ON_CONTEXT: bool = false;
```

```rust
#[cfg(feature = "test-hooks")]
pub fn on_store_freed(_view: &WebView, _freed: impl FnOnce() + 'static) {}
```

## Freed views

In a test-hooks build with a test log, each content view logs
`view-built` as it is made and `view-freed` when it is freed, with the
same number (its address), so the manual check (its command V, step 190)
can see that a page whose row is gone, or which the trust switch ended,
is freed ("Ending a page at once"). It is an object associated with the
web view (`FreedWatch`), which goes when the view does, and logs as it
goes.

```rust
#[cfg(feature = "test-hooks")]
struct Watched(usize);

#[cfg(feature = "test-hooks")]
impl Drop for Watched {
    fn drop(&mut self) {
        crate::testlog::event!("view-freed", { "view": self.0 });
    }
}

#[cfg(feature = "test-hooks")]
define_class!(
    #[unsafe(super(NSObject))]
    #[name = "MakoFreedWatch"]
    #[ivars = Watched]
    struct FreedWatch;
);

#[cfg(feature = "test-hooks")]
static FREED_KEY: [u8; 1] = [0];

#[cfg(feature = "test-hooks")]
fn watch_freed(view: &WebView) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let id = Retained::as_ptr(&webview) as usize;
    let watch = FreedWatch::alloc().set_ivars(Watched(id));
    let watch: Retained<FreedWatch> = unsafe { msg_send![super(watch), init] };
    hold(&*webview, &FREED_KEY, &*watch);
    crate::testlog::event!("view-built", { "view": id });
}
```

## Content rules

As on Linux, the local-network guard's content-blocking rules (D20, D60,
`viewer.md`) are compiled once at launch and added to every content
view before it loads anything, and the browser exits if they don't compile.
The block lists' rules, two lists of one set (blocking and hiding, T21
part C), are compiled by the helper process into the same store (D137),
each under its own identifier, and attached to each view as it is made,
while blocking takes its safer form (by default, untrusted: D154;
`main.md`, `Maker::blocking`); a newer set is swapped into every living
view that blocks, added before the older is taken off. A controller
holding several lists applies each on its own, as WebKitGTK's manager
does with its filters (the same `ContentExtensionsBackend`). Everything
under this heading mirrors `linux.md`. Checked on a Mac by the manual
check's blocking steps (M5's session of 2026-11-21: 177 to 187, 189, 191
and 192 passed): both lists of a set apply together (step 183: the
blocking list blocks and the hiding list hides), and each data folder
keeps its own store (step 192). Unchecked:
a newer set swapped into a living view (step 188, not run).

### The compiled rules

Here the compiled form is a `WKContentRuleList`.

```rust
pub struct ContentRules {
    list: Retained<WKContentRuleList>,
}
```

A list is added to a rule store (`RuleStore`), a user content
controller: `main.rs` adds the guard's to every content view's own
(`rule_store`, `view.manager()`, wry's handle on the view's live
controller). The lists' rules go to the rule store that governs a view: a
page opened from another shares its opener's controller (`build_content`),
which so governs it, as on Linux. A pop-up whose opener has closed keeps
that controller, which its view holds, and so the opener's rules.
Checked on a Mac (M5's session of 2026-11-21, step 198): a pop-up's page
was blocked by its opener's lists, also after the opener's row was
closed and the pop-up reloaded.
`add_to` and `remove_from` add a list to a store and take it off:
`main.rs` takes an older set of the lists off once the newer one is added
(D154).

```rust
impl ContentRules {
    pub fn add_to(&self, store: &RuleStore) {
        unsafe { store.0.addContentRuleList(&self.list) };
    }

    pub fn remove_from(&self, store: &RuleStore) {
        unsafe { store.0.removeContentRuleList(&self.list) };
    }
}
```

```rust
#[derive(Clone)]
pub struct RuleStore(Retained<objc2_web_kit::WKUserContentController>);
```

```rust
pub fn rule_store(view: &WebView) -> Result<RuleStore, String> {
    Ok(RuleStore(view.manager()))
}
```

### The store

Each data folder has its own store, at `store_dir`, as on Linux
(WebKit's `storeWithURL:`, public since macOS 10.13), which the helper,
the same program given the same folder, shares. It isn't the app's
default store, which every data folder would share: there one folder's
sweep of the sets not in force (`store_listed` in main) would remove
another's (unchecked on a Mac). So macOS's own store lives in the data
folder and is swept there (`main.md`'s `store_listed` and `unused_lists`),
by the same path as on Linux; the browser keeps nothing in the default
store (D175). The store is a main-thread object. `outcome` turns WebKit's answer, a list or
an error, into a result.

```rust
fn store(store_dir: &Path) -> Result<Retained<WKContentRuleListStore>, String> {
    let mtm = MainThreadMarker::new().ok_or("content rules must be handled on the main thread")?;
    std::fs::create_dir_all(store_dir).map_err(|e| format!("can't make the rule store's folder: {e}"))?;
    let folder = NSURL::fileURLWithPath_isDirectory(&NSString::from_str(&store_dir.to_string_lossy()), true);
    unsafe { WKContentRuleListStore::storeWithURL(Some(&folder), mtm) }.ok_or_else(|| "no content rule list store".to_string())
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
fn start(
    store_dir: &Path,
    identifier: &str,
    save: Option<&str>,
    done: Box<dyn FnOnce(Result<ContentRules, String>)>,
) -> Result<(), String> {
    let store = store(store_dir)?;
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
pub fn compile_content_rules(rules_json: &str, store_dir: &Path, identifier: &str) -> Result<ContentRules, String> {
    wait(|done| start(store_dir, identifier, Some(rules_json), done))
}
```

```rust
pub fn load_content_rules(store_dir: &Path, identifier: &str) -> Result<ContentRules, String> {
    wait(|done| start(store_dir, identifier, None, done))
}
```

The wait has no clock and no time limit: each turn it takes the outcome if
the completion has left one, and otherwise runs the main thread's run loop
once in its default mode, which sleeps until an input source (the
completion's delivery among them) is handled. Its limit date is
`distantFuture`, so the run loop gives up on no clock.

Seen on a Mac (M5's sessions of 2026-11-21 and 22): the browser
launched, so the wait at launch returned once the guard's rules were
compiled, and the helper, a process with no window, compiled the lists
into its store (step 182). That `runMode:beforeDate:` returns because the
completion was delivered, rather than for another source, is expected
from how the main run loop serves the main dispatch queue, not
observed.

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

`load_content_rules_later` loads a list without waiting,
`forget_content_rules` removes one from the store, and
`content_rule_identifiers` answers which lists the store holds
(`getAvailableContentRuleListIdentifiers:`), as on Linux, each in the
store at the folder it is given (`store`, above): `main.md` gives the
block lists' own, apart from the local-network guard's. From the block
lists' store it removes only the block lists' (by their identifiers'
prefix); from the guard's (`content-rules`) it removes only the guard's
list from before the name, `untitled-request-policy`, at launch.
Unchecked on a Mac: that removal, and that the completion comes on the
main thread's run loop, as the other store completions are expected to.

```rust
pub fn load_content_rules_later(
    store_dir: &Path,
    identifier: &str,
    done: impl FnOnce(Result<ContentRules, String>) + 'static,
) -> Result<(), String> {
    start(store_dir, identifier, None, Box::new(done))
}
```

```rust
pub fn forget_content_rules(store_dir: &Path, identifier: &str) {
    let Ok(store) = store(store_dir) else { return };
    let block: RcBlock<dyn Fn(*mut NSError)> = RcBlock::new(|_error: *mut NSError| {});
    unsafe { store.removeContentRuleListForIdentifier_completionHandler(Some(&NSString::from_str(identifier)), Some(&*block)) };
}
```

```rust
pub fn content_rule_identifiers(store_dir: &Path, done: impl FnOnce(Vec<String>) + 'static) {
    let Ok(store) = store(store_dir) else { return done(vec![]) };
    let done = RefCell::new(Some(done));
    let block: RcBlock<dyn Fn(*mut NSArray<NSString>)> = RcBlock::new(move |ids: *mut NSArray<NSString>| {
        if let Some(done) = done.borrow_mut().take() {
            let ids = unsafe { ids.as_ref() }.map(|ids| ids.iter().map(|id| id.to_string()).collect()).unwrap_or_default();
            done(ids);
        }
    });
    unsafe { store.getAvailableContentRuleListIdentifiers(Some(&*block)) };
}
```

## Hardening a content view

Nothing is needed on macOS: `harden_content_view` does nothing. wry turns
element full screen on for every view, and it stays on; which page may use
it is decided when the page asks (under "Full screen"). The Linux
version stops a page's `window.close()` from destroying the view; wry on
macOS never answers it (its UI delegate has no `webViewDidClose:`), so
nothing here needs to.

```rust
pub fn harden_content_view(_view: &WebView) {}
```

## The Markdown viewer's switches

`no_scripts` turns JavaScript off in the Markdown viewer's view
(`wrapper/mod.md`, "The Markdown viewer") before it loads anything, by
both of WebKit's switches on its configuration: the page's content
JavaScript (`WKWebpagePreferences.allowsContentJavaScript`, public since
macOS 11, on the configuration's `defaultWebpagePreferences`), and
JavaScript as a whole (`WKPreferences.javaScriptEnabled`, deprecated
since macOS 11 but still honoured, from Apple's documentation), which
the browser's own scripts in the view need not: it runs none there. A
view's `configuration` is a copy, but its preferences objects are the
view's own, as `build_content` found of `preferences` (above); that the
web-page preferences are shared the same way is unchecked, and is why
the older switch is set too. A view built by wry with no configuration
of ours has preferences of its own, so no other view's switches change.

Unchecked on a Mac: all of it, written from Apple's documentation. Each
answer's policy (`markdown::CSP`, which names no script source) holds
whatever the switches do.

```rust
pub fn no_scripts(view: &WebView) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    unsafe {
        let configuration = webview.configuration();
        let _: () = msg_send![&*configuration.preferences(), setJavaScriptEnabled: false];
        let page: Retained<AnyObject> = msg_send![&*configuration, defaultWebpagePreferences];
        let _: () = msg_send![&*page, setAllowsContentJavaScript: false];
    }
}
```

`respond_from_thread` hands the Markdown viewer's answer, made on a
thread of its own, to the engine on the main thread: WebKit's
`WKURLSchemeTask` is answered there, and wry 0.57.1's responder calls it
on whatever thread it is given (`wkwebview/class/url_scheme_handler.rs`),
so the call is sent to the main queue (`dispatch2`). Unchecked on a Mac.

```rust
pub fn respond_from_thread(responder: wry::RequestAsyncResponder, response: wry::http::Response<std::borrow::Cow<'static, [u8]>>) {
    dispatch2::DispatchQueue::main().exec_async(move || responder.respond(response));
}
```

## The Develop menu's tools

The Develop menu's inspector items act on web pages only, never on one
of the browser's own views (D220). Apple's public call
(`WKWebView.isInspectable`, macOS 13.3) only lets Safari's own Develop
menu inspect an app's page; opening the inspector from the browser's
menu needs two undocumented calls, the ones wry 0.57.1 makes with its
`devtools` feature (`wkwebview/mod.rs`, its builder and
`open_devtools`): the developer extras of `WKPreferences` (wry sets its
`developerExtrasEnabled` key by key-value coding; here its private
setter, `_setDeveloperExtrasEnabled:`, is called instead, since a key a
future macOS drops would throw, and an Objective-C exception can't
unwind through Rust) and `-[WKWebView _inspector]`, whose object `show`s
the inspector. They are private API, used here as an exception
to D160's and D170's rule of public API only (D293, the Human's ruling of
2026-12-24): for the Develop menu's inspector items only, and only on
content views. wry's `devtools` feature stays off, so no view of ours is
built with them (`tests/no_devtools.rs`); `tests/devtools_pages_only.rs`
holds these calls to the content views' code. If Apple changes or
removes them, the items stop working and nothing else does: each call is
made only where the object answers its selector (`respondsToSelector:`),
and none is made while Show Develop menu is off (main never calls
`set_developer_extras` for a view made then).

`set_developer_extras` switches the developer extras on a content view's
preferences, which are the view's own (`build_content`, above), as Show
Develop menu turns on or off and on each content view made while it is
on, as on Linux. It doesn't set the view's public `inspectable`, which
wry sets beside them: that would let Safari's own Develop menu inspect
every page of Mako's, trusted ones included, while Develop is on. Whether
Mako's own inspector opens without it on the macOS 13.3+ SDK is
unchecked (for the Mac's check: if it doesn't, a stop). WebKit's
right-click menu then has Inspect Element on a web page while Develop is
on (unchecked on a Mac).

`show_inspector` asks the view for its inspector and shows it. Show
JavaScript Console (`console`) calls the inspector's `showConsole`,
which `_WKInspector` declares, where it answers that selector; else it
opens the inspector as it is, as Linux does (D294). Unchecked on a Mac:
all of it, written from wry's source and WebKit's `_WKInspector.h`.

```rust
pub fn set_developer_extras(view: &WebView, on: bool) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    unsafe {
        let preferences = webview.configuration().preferences();
        if preferences.respondsToSelector(sel!(_setDeveloperExtrasEnabled:)) {
            let _: () = msg_send![&*preferences, _setDeveloperExtrasEnabled: on];
        }
    }
}

pub fn show_inspector(view: &WebView, console: bool) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    unsafe {
        if !webview.respondsToSelector(sel!(_inspector)) {
            return;
        }
        let inspector: Option<Retained<AnyObject>> = msg_send![&*webview, _inspector];
        let Some(inspector) = inspector else { return };
        let answers = |selector: Sel| -> bool { msg_send![&*inspector, respondsToSelector: selector] };
        if console && answers(sel!(showConsole)) {
            let _: () = msg_send![&*inspector, showConsole];
        } else if answers(sel!(show)) {
            let _: () = msg_send![&*inspector, show];
        }
    }
    crate::testlog::event!("inspector-shown", { "frontend": null, "attached": null });
}
```

`inspector-shown` is logged as on Linux, with its two fields unknown
here (`null`): `_WKInspector` gives no public word of its page or place.

In a test-hooks build, `developer_extras` reads the switch back by its
private getter, where the preferences answer it, else false (unchecked
on a Mac; the scenarios that read it are Linux's).

```rust
#[cfg(feature = "test-hooks")]
pub fn developer_extras(view: &WebView) -> bool {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    unsafe {
        let preferences = webview.configuration().preferences();
        preferences.respondsToSelector(sel!(_developerExtrasEnabled)) && msg_send![&*preferences, _developerExtrasEnabled]
    }
}
```

`page_source` hands `done` the bytes of the page's main resource, for
Show Page Source, the same new lane as on Linux (D294): public API has no
call for a resource's data (objc2-web-kit 0.3 binds none lighter), but
`createWebArchiveDataWithCompletionHandler:` (macOS 11) gives the page
as a web archive, a property list whose `WebMainResource` holds the main
resource's data (`WebResourceData`). The archive is read with
Foundation's property-list reader (`main_resource_data`); an archive
with no main resource's data, or an error, gives `None`, and main says
so in a notice. The archive holds every subresource too, so the whole
of it is made before the main resource's size is known; one whose main
resource is over `max` gives `TooLarge`.

Unchecked on a Mac, for the Agent to check there: that `WebResourceData`
is the bytes as the server sent them, not WebKit's re-serialization of
the document (Safari's own archives suggest the former, unconfirmed);
what a non-HTML page (a plain-text file, an image, JSON) gives, which
WebKit may not archive at all (then the notice says there is no
source); and the cost on a page with large subresources.

```rust
pub fn page_source(view: &WebView, max: u64, done: impl FnOnce(Result<Vec<u8>, mako::ui::SourceMissing>) + 'static) {
    use mako::ui::SourceMissing;
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let done = Cell::new(Some(done));
    let block = RcBlock::new(move |data: *mut NSData, _error: *mut NSError| {
        let Some(done) = done.take() else { return };
        let main = if data.is_null() { None } else { main_resource_data(unsafe { &*data }) };
        done(match main {
            Some(main) if main.length() as u64 > max => Err(SourceMissing::TooLarge),
            Some(main) => Ok(main.to_vec()),
            None => Err(SourceMissing::None),
        });
    });
    unsafe { webview.createWebArchiveDataWithCompletionHandler(&block) };
}

fn main_resource_data(archive: &NSData) -> Option<Retained<NSData>> {
    use objc2_foundation::{NSPropertyListMutabilityOptions, NSPropertyListSerialization};
    unsafe {
        let list = NSPropertyListSerialization::propertyListWithData_options_format_error(
            archive,
            NSPropertyListMutabilityOptions::Immutable,
            std::ptr::null_mut(),
        )
        .ok()?;
        let main = archive_entry(&list, "WebMainResource")?;
        let data = archive_entry(&main, "WebResourceData")?;
        let is_data: bool = msg_send![&*data, isKindOfClass: objc2::class!(NSData)];
        is_data.then(|| Retained::cast_unchecked::<NSData>(data))
    }
}

unsafe fn archive_entry(object: &AnyObject, key: &str) -> Option<Retained<AnyObject>> {
    let is_dictionary: bool = msg_send![object, isKindOfClass: objc2::class!(NSDictionary)];
    if !is_dictionary {
        return None;
    }
    msg_send![object, objectForKey: &*NSString::from_str(key)]
}
```

### Caches

Empty Caches (D295) clears the caches of every store: the default store's
by `SavedContext::clear` (as Clear Browsing Data… clears it), and each
content view's own by `clear_view_caches`, the disk and memory caches of
the view's configuration's `websiteDataStore` (an untrusted page's
non-persistent store; a trusted page's, the default store, cleared twice
over), by the same public call. WebKit reports no failure. Unchecked on
a Mac.

Disable Caches (D295) has no public call on macOS. It uses the private
call Safari's own Develop › Disable Caches was given (WebKit r198476,
2016, the fix for bug 64483, "Disable Caches in Safari's Develop menu
does not disable caches"): `WKPageSetResourceCachingDisabled`, a C
function of WebKit's `WKPagePrivate.h`, which turns WebCore's resource
caching off for one page (its memory cache bypassed and its loads made
without the network cache), on the page's `WKPageRef`, which
`-[WKWebView _pageRefForTransitionToWKWebView]` (`WKWebViewPrivate.h`)
gives. No Objective-C selector of WKWebView, its configuration, its
preferences or its process pool for it was found in the record (the
change moved the setting from `WKPreferences` to `WKPage` on review), so
this one pair is used. It widens D293's exception from the inspector
items to Disable Caches, by the Human's ruling of 2026-12-25, under the
same guards:

- only while Show Develop menu is on: main sets it only from the Develop
  menu's item, on running web pages and on web pages made while caches
  are off (which only Develop can turn off), and back on as the item is
  unchecked or Develop turns off; a view made while caching is on is
  never touched;
- only on content views (`tests/devtools_pages_only.rs` holds the calls
  there), never on the browser's own views;
- only where it answers: the function is looked up at run time
  (`dlsym`), never linked, so a macOS without it still starts, and the
  view must answer `_pageRefForTransitionToWKWebView`
  (`respondsToSelector:`); `can_disable_caches` says whether both are
  there (the class's instances answer the selector, and the function is
  found), and where they aren't the item is greyed (`ui::Ui::menu_items`,
  `caches_available`): it fails safe.

Unlike Linux's, the setting is a page's, so main sets it on each web
page (`set_view_caches_disabled`), and `set_caches_disabled`, the
engine's own, does nothing here. The page reference is typed as WebKit
declares it, a pointer to the opaque `struct OpaqueWKPage`
(`OpaqueWKPage`, a type with no values, only ever behind a pointer;
encoded as objc2's own crates encode an opaque CoreFoundation
reference), so objc2's checks of a message's types in a
debug build accept the selector's answer; a `*const c_void` would be
refused there (objc2 compares `^v` with the method's
`^{OpaqueWKPage=}` and panics, unless its `relax-void-encoding` feature
is on, which Mako doesn't turn on). Unchecked on a Mac: all of it, written
from WebKit's changelog of r198476; that the function and the selector
are still in the macOS that runs it (if not, the item is greyed); that
a reload then asks the server for every resource.

```rust
pub fn can_disable_caches() -> bool {
    caching_switch().is_some() && unsafe { msg_send![objc2::class!(WKWebView), instancesRespondToSelector: sel!(_pageRefForTransitionToWKWebView)] }
}

type CachingSwitch = unsafe extern "C" fn(*const OpaqueWKPage, bool);

enum OpaqueWKPage {}

unsafe impl objc2::encode::RefEncode for OpaqueWKPage {
    const ENCODING_REF: objc2::encode::Encoding =
        objc2::encode::Encoding::Pointer(&objc2::encode::Encoding::Struct("OpaqueWKPage", &[]));
}

fn caching_switch() -> Option<CachingSwitch> {
    static SWITCH: std::sync::OnceLock<Option<usize>> = std::sync::OnceLock::new();
    let found = *SWITCH.get_or_init(|| {
        let symbol = unsafe { libc::dlsym(libc::RTLD_DEFAULT, c"WKPageSetResourceCachingDisabled".as_ptr()) };
        (!symbol.is_null()).then_some(symbol as usize)
    });
    found.map(|address| unsafe { std::mem::transmute::<usize, CachingSwitch>(address) })
}

pub fn set_view_caches_disabled(view: &WebView, off: bool) {
    let Some(switch) = caching_switch() else { return };
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    unsafe {
        if !webview.respondsToSelector(sel!(_pageRefForTransitionToWKWebView)) {
            return;
        }
        let page: *const OpaqueWKPage = msg_send![&*webview, _pageRefForTransitionToWKWebView];
        if !page.is_null() {
            switch(page, off);
        }
    }
}

pub fn set_caches_disabled(_off: bool) {}

pub fn clear_view_caches(view: &WebView, done: impl FnOnce(Result<(), String>) + Send + 'static) {
    use objc2_foundation::NSSet;
    use objc2_web_kit::{WKWebsiteDataTypeDiskCache, WKWebsiteDataTypeMemoryCache};
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let caches: [&NSString; 2] = unsafe { [WKWebsiteDataTypeDiskCache, WKWebsiteDataTypeMemoryCache] };
    let types = NSSet::from_slice(&caches);
    let done = Cell::new(Some(done));
    let block = RcBlock::new(move || {
        if let Some(done) = done.take() {
            done(Ok(()));
        }
    });
    unsafe {
        let store = webview.configuration().websiteDataStore();
        store.removeDataOfTypes_modifiedSince_completionHandler(&types, &NSDate::distantPast(), &block);
    }
}
```

### The user agent

`set_user_agent` sets the view's `customUserAgent` (public, macOS 10.11),
for the Develop menu's User Agent (D295): a string of
`viewer::agent_string`, or for Default the browser's own, D209's Safari
agent (`user_agent`, under "The container"), or WKWebView's own where
there is none (`nil`). It is the property wry sets for every view
(`with_user_agent`), so it is the view's only, and main reloads the page.
Unchecked on a Mac.

```rust
pub fn set_user_agent(view: &WebView, agent: Option<&str>) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let agent = agent.map(str::to_string).or_else(user_agent);
    unsafe { webview.setCustomUserAgent(agent.map(|a| NSString::from_str(&a)).as_deref()) };
}
```

## A page closing its window

A page goes when its window goes (D113), as on Linux. WKWebView tells its
UI delegate `webViewDidClose:` when a page closes its window and may (it
is script-closable). The UI delegate is wry's, which doesn't implement
that method and is needed for everything else it does (new windows,
permissions). The view's piece in front of wry's delegates answers it
(`FrontDelegate`, under "In front of wry's delegates", D124), so
`on_close` puts nothing of its own in front: it finds the view's front
piece and gives it the callback. The front piece goes with wry's view
(under "In front of wry's delegates", "Who holds it"), so `CloseWatch`
holds nothing, as on Linux. Seen on a Mac (M5's session of 2026-11-21,
step 68): a page that closed its window closed its row.

```rust
pub type CloseWatch = ();
```

```rust
pub fn on_close(view: &WebView, on: impl Fn() + 'static) -> CloseWatch {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    if let Some(front) = front_of(&webview) {
        *front.ivars().on_close.borrow_mut() = Some(Box::new(on));
    }
}
```

## Full screen

A page may go full screen (D20), but only the page that is shown and has
the focus, as on Linux. WebKit does the work (D66): on macOS it moves the
page's view into a full-screen window of its own, and back when full
screen ends, and leaves full screen on Esc itself. The browser adds
the check below, telling `main.rs`, and the view's size and insets while
it is in WebKit's window. The manual check's full-screen steps 59 to 61
and 62's Esc passed on a Mac (M5's session of 2026-11-21) with an
earlier refusal, which turned the setting off for pages without the
focus; with the refusal below, 64 passed (request 78's build,
2026-11-24: WebKit refused the unfocused page itself, before entry); 65 (a video's own full screen) has been run with `fix_insets`
(below; the record's request 78, 2026-11-24) and filled the screen in
one stage, twice; and 62's switch to
the main window and 66 have not been run at all.

**Only the shown, focused page.** Element full screen stays on in every
view's preferences (wry turns it on), so a page always sees full screen as
supported (`document.fullscreenEnabled`): a page that reads it once, as
it loads (YouTube's player seems to: inferred, unchecked), and is told no
never offers full screen. The browser refuses a page that isn't the
shown, focused page when it asks, by taking it straight out. WKWebView has
no public way to refuse before the page is in, so the refusal comes as
`fullscreenState` shows the request (below). For a page not already let
in (no `Entered` reported since its last `Left`), each entry into 1
(entering), from whatever state, or into 2 straight from 0, is a request:
`allow` is asked, and a refusal logged, once for each, whatever came of
the request before it, so a page that WebKit takes from leaving (3) back
to entering without passing 0 is asked about again. As the state first
leaves 0 the watch reports `Asked`, before `allow` is asked, so that
`main.rs` notes where the keyboard is before WebKit moves it (below). A
refused page is asked to leave (`exit_full_screen`, below) at each state
of 1 or 2 until the state is back at 0 or a new request is allowed, and
nothing of the refusal is reported as `Entered` or `Left`. Back at 0 the
watch reports `Refused`, and `main.rs` arranges the views again, since
WebKit may have begun moving the view into its full-screen window: the
refused view is placed where its row has it, and the keyboard goes back
to where it was at `Asked` (under "Full screen" in `main.md`). That is
needed because, by reading WebKit's `WKFullScreenWindowController`, WebKit
makes its full-screen window key with the page as its first responder as
it enters, and as it puts the view back makes the page the main window's
first responder and the main window key, so at `Refused` the refused view
nearly always holds the keyboard, wherever the user was. The main
window's first responder, which `has_keyboard` reads, is not changed by
WebKit's window becoming key, so `main.rs`, handling `Asked` through the
event loop's queue, still reads where the user was, provided it does so
before WebKit puts the view back (inferred from AppKit's first responder
being each window's own; unchecked on a Mac).
The page sees full screen begin, and end if WebKit carries out the exit.
Unchecked on a Mac: all of it; whether the refused page shows full screen
on the screen before it is taken out (a flash is possible). An unchecked
risk: the page is asked to leave only as the state changes to 1 or 2. By
reading WebKit's controller, an exit asked while it is still entering is
deferred and carried out once the enter has finished, so that WebKit
ignores the exit at both 1 and 2 is unlikely. What remains is the exit
itself: it is the document's own `exitFullscreen()`, which rejects if the
document isn't full screen yet as it runs. If the exits asked at 1 and at
2 are both rejected so, nothing asks again: the refused page stays full
screen in WebKit's window, and `main.rs`, told nothing of it, leaves it
there until the user leaves full screen (Esc), which brings the state
back to 0 and reports `Refused`.

**Following the state.** WKWebView publishes `fullscreenState` (macOS 13
and later, which the browser needs): 0 not full screen, 1 entering, 2 full screen, 3 leaving. It is
followed with KVO, by an observer of the same class the address watch uses
(`MakoUrlObserver`, below), which reports `Entered` at a request `allow`
lets in and `Left` when the state is back to 0; for a refused page,
`Refused` when it is back to 0. The watch keeps the last state it saw, to
tell a request (above) from a later state of the same one. From
the moment WebKit starts moving the page into its full-screen window until
it has put it back, the page's view is WebKit's, and while it moves it is
in no window at all; reporting the whole span keeps `main.rs` from placing
it then. Placing it then is what quit the browser in the first macOS check:
a page that left full screen and at once asked again was placed while it
belonged to no window, and wry's `set_bounds` panics on that. `FullScreenWatch` keeps the
observer, and removes it when dropped, as `UrlWatch` does. The callback holds the view
strongly, as the observer does: the watch holds both, and is dropped with
the page, and KVO holds neither, so the view is never kept alive by it.

`FULL_SCREEN_OWN_WINDOW` tells `main.rs` that WebKit moves the page to a
window of its own, so `main.rs` leaves the main window's layout as it is
and doesn't touch that page's view while it is full screen. Seen on a
Mac (M5's session of 2026-11-21, step 62): after Esc the page was back in
its pair, with the pane, as before. Unchecked: that arranging the other
views while it is full screen (step 62's switch to the main window, not
run) doesn't disturb where WebKit puts the view back.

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
window again, and placing it made wry's `set_bounds` panic.

```rust
pub fn in_own_full_screen_window(view: &WebView) -> bool {
    let state: isize = unsafe { msg_send![&*view.webview(), fullscreenState] };
    state != 0
}
```

**The view in WebKit's window.** wry builds every view here as a child
of the window with a fixed size (`setAutoresizingMask:` with only
`ViewMinYMargin`, in its `wkwebview/mod.rs`, so that its own
`set_bounds` alone sizes it), and WebKit moves that same view, mask and
all, into its full-screen window, whose frame it then animates from the
page's place on the screen to the whole screen, sizing its content with
the window. A view of a fixed size wouldn't follow. So while WebKit
holds the view in a window of its own (its superview isn't the main
window's content view), it is made to follow its superview's size
(`ViewWidthSizable` and `ViewHeightSizable`), and given that superview's
bounds, once, as it gets there; back in the main window it has wry's
fixed size again (`follow_own_window`), and main places it. This is done
at each change of the state (above), and as WebKit's window begins its
animation into full screen (AppKit's `NSWindowWillEnterFullScreenNotification`
for the view's window, which WebKit's full-screen window posts as it
enters full screen with AppKit's own `toggleFullScreen:`), whichever
finds the view in WebKit's window first: WebKit's source sets the
entering state after the view is moved, but that order isn't
documented. Both follow the engine, and no clock is involved. Seen in
the debug log on a Mac (`full-screen-frames`, below; a video's own full
screen on a 3440 × 1440 screen; the record's request 77, 2026-11-24):
at state 1 and at the notification the
view, in WebKit's window, is [0, 0, 3440, 1440], and so is the window's
frame. As the view gets there it is also given fixed obscured insets
(`fix_insets`, below), meant to keep the page from filling the screen
in two stages (M5's F11; seen in one stage on a Mac's screen, request 78).

A dialog's drag shield (`Over`, under "Dialogs"), a sibling of the
view, follows the view into WebKit's window and back
(`refollow_shield`, at each change of the state, and `follow`, at each
change of the view's frame), so that it stays over the page and isn't
left in the main window, refusing drags over whatever is shown there
(the review's L3).

```rust
pub struct FullScreenWatch {
    observer: Retained<UrlObserver>,
    entering: Retained<objc2::runtime::ProtocolObject<dyn NSObjectProtocol>>,
    frames: Vec<Retained<objc2::runtime::ProtocolObject<dyn NSObjectProtocol>>>,
}
```

```rust
impl Drop for FullScreenWatch {
    fn drop(&mut self) {
        unsafe {
            self.observer.ivars().webview.removeObserver_forKeyPath(&self.observer, &NSString::from_str("fullscreenState"));
            let center = objc2_foundation::NSNotificationCenter::defaultCenter();
            let _: () = msg_send![&*center, removeObserver: &*self.entering];
            for frames in &self.frames {
                let _: () = msg_send![&*center, removeObserver: &**frames];
            }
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
        let main = content_view(&self.window).map(|v| objc2::rc::Weak::from_retained(&v));
        let active = std::cell::Cell::new(false);
        let refusing = std::cell::Cell::new(false);
        let last = std::cell::Cell::new(0isize);
        let watched = webview.clone();
        let main_here = main.clone();
        let on_change = move || {
            let state: isize = unsafe { msg_send![&*watched, fullscreenState] };
            let before = last.replace(state);
            let request = (state == 1 && before != 1) || (state == 2 && before == 0);
            if before == 0 && state != 0 {
                on(FullScreen::Asked);
            }
            if let Some(main) = main_here.as_ref().and_then(|m| m.load()) {
                follow_own_window(&watched, &main);
            }
            refollow_shield(&watched);
            log_frames(&watched, main_here.as_ref().and_then(|m| m.load()).as_deref(), "fullscreenState");
            match state {
                1 | 2 if !active.get() && (request || !refusing.get()) => {
                    if allow() {
                        refusing.set(false);
                        active.set(true);
                        on(FullScreen::Entered);
                    } else {
                        refusing.set(true);
                        exit_full_screen(&watched);
                    }
                }
                1 | 2 if refusing.get() => exit_full_screen(&watched),
                0 if refusing.get() => {
                    refusing.set(false);
                    on(FullScreen::Refused);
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
        unsafe {
            webview.addObserver_forKeyPath_options_context(
                &observer,
                &NSString::from_str("fullscreenState"),
                NSKeyValueObservingOptions::New,
                std::ptr::null_mut(),
            );
        }
        let followed = objc2::rc::Weak::from_retained(&webview);
        let main_frames = main.clone();
        let block = RcBlock::new(move |note: NonNull<objc2_foundation::NSNotification>| {
            let (Some(webview), Some(main)) = (followed.load(), main.as_ref().and_then(|m| m.load())) else { return };
            let window: *mut AnyObject = unsafe { msg_send![&*webview, window] };
            let entering: *mut AnyObject = unsafe { msg_send![note.as_ref(), object] };
            if !window.is_null() && window == entering {
                follow_own_window(&webview, &main);
                log_frames(&webview, Some(&main), "NSWindowWillEnterFullScreenNotification");
            }
        });
        let center = objc2_foundation::NSNotificationCenter::defaultCenter();
        let entering = unsafe {
            center.addObserverForName_object_queue_usingBlock(
                Some(objc2_app_kit::NSWindowWillEnterFullScreenNotification),
                None,
                None,
                &block,
            )
        };
        let frames = if crate::testlog::enabled() { watch_frames(&webview, main_frames) } else { Vec::new() };
        FullScreenWatch { observer, entering, frames }
    }
}
```

**What the log records (F11).** With the test log on, the watch also
records the geometry of each step, as `full-screen-frames`: at each
change of the state, at `NSWindowWillEnterFullScreenNotification`, and,
while the state isn't 0, at each change of the view's frame and each
resize and entry into full screen of the view's window (`watch_frames`,
whose observers are made only when the log is on, and removed with the
watch). Each event (`log_frames`) names what prompted it and gives the
state; whether the view is in the main window; the view's frame,
autoresizing mask, top safe-area inset (`view_safe_top`) and top
obscured inset (`obscured_top`, WebKit's, null where the view doesn't
answer it); its superview's bounds; and its window's number, frame,
content layout rect, full-screen style bit and screen (frame, visible
frame and top safe-area inset), all in AppKit's points, y up. Read in
order from `Asked` to state 2, they show where the page's size comes
from at each step: the view's, its window's, or an inset (F11's cause,
under `fix_insets`, was read from them).

```rust
fn watch_frames(
    webview: &Retained<WKWebView>,
    main: Option<objc2::rc::Weak<NSView>>,
) -> Vec<Retained<objc2::runtime::ProtocolObject<dyn NSObjectProtocol>>> {
    let logged = objc2::rc::Weak::from_retained(webview);
    let block = RcBlock::new(move |note: NonNull<objc2_foundation::NSNotification>| {
        let Some(webview) = logged.load() else { return };
        let state: isize = unsafe { msg_send![&*webview, fullscreenState] };
        if state == 0 {
            return;
        }
        let object: *mut AnyObject = unsafe { msg_send![note.as_ref(), object] };
        let window: *mut AnyObject = unsafe { msg_send![&*webview, window] };
        let me: &AnyObject = &webview;
        if object.is_null() || !(std::ptr::eq(object, me) || object == window) {
            return;
        }
        let name = unsafe { note.as_ref() }.name();
        log_frames(&webview, main.as_ref().and_then(|m| m.load()).as_deref(), &name.to_string());
    });
    let center = objc2_foundation::NSNotificationCenter::defaultCenter();
    let me: &AnyObject = webview;
    let watched = unsafe {
        [
            (objc2_app_kit::NSViewFrameDidChangeNotification, Some(me)),
            (objc2_app_kit::NSWindowDidResizeNotification, None),
            (objc2_app_kit::NSWindowDidEnterFullScreenNotification, None),
        ]
    };
    watched
        .into_iter()
        .map(|(name, object)| unsafe { center.addObserverForName_object_queue_usingBlock(Some(name), object, None, &block) })
        .collect()
}
```

```rust
fn log_frames(webview: &WKWebView, main: Option<&NSView>, why: &str) {
    if !crate::testlog::enabled() {
        return;
    }
    let rect = |f: NSRect| serde_json::json!([f.origin.x, f.origin.y, f.size.width, f.size.height]);
    let state: isize = unsafe { msg_send![webview, fullscreenState] };
    let frame: NSRect = unsafe { msg_send![webview, frame] };
    let mask: usize = unsafe { msg_send![webview, autoresizingMask] };
    let view_safe: objc2_foundation::NSEdgeInsets = unsafe { msg_send![webview, safeAreaInsets] };
    let has_obscured: bool = unsafe { msg_send![webview, respondsToSelector: sel!(obscuredContentInsets)] };
    let obscured_top = has_obscured.then(|| unsafe { webview.obscuredContentInsets() }.top);
    let parent = unsafe { webview.superview() };
    let in_main = matches!((parent.as_deref(), main), (Some(p), Some(m)) if std::ptr::eq(p, m));
    let parent_bounds = parent.as_ref().map(|p| {
        let b: NSRect = unsafe { msg_send![&**p, bounds] };
        rect(b)
    });
    let window: Option<Retained<NSObject>> = unsafe { msg_send![webview, window] };
    let window_detail = window.as_ref().map(|w| {
        let frame: NSRect = unsafe { msg_send![&**w, frame] };
        let layout: NSRect = unsafe { msg_send![&**w, contentLayoutRect] };
        let style: usize = unsafe { msg_send![&**w, styleMask] };
        let number: isize = unsafe { msg_send![&**w, windowNumber] };
        let screen: Option<Retained<NSObject>> = unsafe { msg_send![&**w, screen] };
        let screen = screen.map(|s| {
            let frame: NSRect = unsafe { msg_send![&*s, frame] };
            let visible: NSRect = unsafe { msg_send![&*s, visibleFrame] };
            let safe: objc2_foundation::NSEdgeInsets = unsafe { msg_send![&*s, safeAreaInsets] };
            serde_json::json!({ "frame": rect(frame), "visible": rect(visible), "safe_top": safe.top })
        });
        serde_json::json!({
            "number": number,
            "frame": rect(frame),
            "layout": rect(layout),
            "full": style & (1 << 14) != 0,
            "screen": screen,
        })
    });
    crate::testlog::event!("full-screen-frames", {
        "why": why,
        "state": state,
        "in_main": in_main,
        "view": rect(frame),
        "mask": mask,
        "view_safe_top": view_safe.top,
        "obscured_top": obscured_top,
        "parent": parent_bounds,
        "window": window_detail,
    });
}
```

`follow_own_window` gives the view the size rule for where it is (above):
in the main window's content view (`main`), wry's fixed size; anywhere
else, WebKit's window's size, and the superview's bounds the first time.

```rust
fn follow_own_window(webview: &WKWebView, main: &NSView) {
    let Some(parent) = (unsafe { webview.superview() }) else { return };
    let follows = NSAutoresizingMaskOptions::ViewWidthSizable | NSAutoresizingMaskOptions::ViewHeightSizable;
    if std::ptr::eq(&*parent, main) {
        webview.setAutoresizingMask(NSAutoresizingMaskOptions::ViewMinYMargin);
    } else if webview.autoresizingMask() != follows {
        webview.setAutoresizingMask(follows);
        webview.setFrame(parent.bounds());
        fix_insets(webview);
    }
}
```

`fix_insets` keeps WebKit's own top inset off the page in WebKit's
full-screen window (F11). The cause is in the debug log on a Mac
(`full-screen-frames`, the record's request 77, 2026-11-24: a 3440 × 1440
screen whose menu bar leaves a visible frame 1410 high): at state 1 and at
`NSWindowWillEnterFullScreenNotification`, the view, its superview and
WebKit's window are all [0, 0, 3440, 1440], but the window isn't yet in
full screen, its content layout rect is [0, 0, 3440, 1408], and the
view's top safe-area inset is 32; about half a second later, at
`NSWindowDidEnterFullScreenNotification`, the window is in full screen,
its content layout rect is the whole 1440 and the inset is 0. The page
fills the screen less a 32 pt strip at the top until then. By reading
WebKit, the page isn't laid out in AppKit's safe area, which WebKit
doesn't read on macOS, but below WKWebView's own obscured top inset,
worked out from the same rect: WKWebView adjusts its obscured content
insets automatically unless its owner sets them, and for a view in a
titled window with a full-size content view and a title bar that isn't
transparent, the top inset is how far the window's content layout rect
starts below the view's top (`PageClientImpl::computeAutomaticTopObscuredInset`),
worked out again whenever the content layout rect changes. WebKit's
full-screen window is such a window (`WebViewImpl::fullScreenWindow`;
its title bar is hidden by its alpha, not made transparent), and
WebKit's controller clears the insets as it moves the view in but
leaves the automatic adjustment on, so the inset comes back as 32 until
the window is in full screen.

So, as the view reaches WebKit's window, `fix_insets` sets WKWebView's
public `obscuredContentInsets`, which, by reading WebKit's main branch,
turns the automatic adjustment off (the public header doesn't say so).
The property is WebKit's, which updates with Safari, not with macOS:
WebKit from Safari 26 has it, on macOS 26 and on macOS 14 and 15 with
Safari 26, so `fix_insets` asks the view at run time
(`respondsToSelector:`) rather than the macOS version. The setter
returns without turning the adjustment off when the value is unchanged
(`WKWebView.mm`), and the inset is 0 then, so it sets a 1 pt top inset
and then 0. By reading, only 0 reaches the page: the setter stores a
pending value that WebKit sends to the page on the next turn of the
main run loop (`WebPageProxyMac.mm`), so 1 then 0 in one turn sends
only 0; and `fix_insets` runs at the state's change to 1, which by
reading comes in the same run-loop turn as WebKit moving the view into
its window (`WKFullScreenWindowController`'s
`_continueEnteringFullscreenAfterPostingNotification:`, its completion
handler, then `WebFullScreenManagerProxy::enterFullScreen`), ahead of
WebKit's queued automatic-inset update. That order is read, not run: if
the coroutine that follows the state resumed in a later turn, the page
could still be laid out below 32 pt briefly. Where WebKit lacks the
property (macOS 13, or macOS 14 and 15 without Safari 26), nothing is
set, and the page there is still inset until the window is in full
screen (by reading; unchecked on 14 and 15). Not chosen:
AppKit's `additionalSafeAreaInsets`, since WebKit doesn't read the safe
area; making WebKit's window's title bar transparent, which the same
computation excludes, since that restyles WebKit's window, whose title
bar WebKit shows in full screen; and WebKit's private
`_automaticallyAdjustsContentInsets`.

As full screen ends WebKit puts back the insets it saved at entry, 0 in
the main window. There is no public way to hand the adjustment back to
WebKit, so the view keeps fixed insets of 0 from its first full screen
on. In the main window that is what the adjustment gives: tao's window
has no full-size content view (tao 0.37.2, by reading), so there is no
automatic inset there to lose. Seen on a Mac (request 78, 2026-11-24, a
video's own full screen entered twice on a 3440 × 1440 screen): the page
filled the screen in one stage, sat flush in the main window after Esc,
and did so again on the second entry, as the Human watched; in the
debug log `obscured_top` was 0 at every event of both entries, while
`view_safe_top` was still 32 until `NSWindowDidEnterFullScreenNotification`
(the fix leaves AppKit's safe area as it is), and the main window came
back to the same frame after each exit. The log reads the view's pending
value, so at the state-1 event 0 is by construction; that 32 or 1 never
reached the page is seen on screen, not measured (a probe in the page
recording `innerHeight` at each animation frame would measure it).
Unchecked: macOS 13, 14 and 15.

```rust
fn fix_insets(webview: &WKWebView) {
    let settable: bool = unsafe { msg_send![webview, respondsToSelector: sel!(setObscuredContentInsets:)] };
    if !settable {
        return;
    }
    let inset = |top| objc2_foundation::NSEdgeInsets { top, left: 0.0, bottom: 0.0, right: 0.0 };
    unsafe {
        webview.setObscuredContentInsets(inset(1.0));
        webview.setObscuredContentInsets(inset(0.0));
    }
}
```

`refollow_shield` moves the view's dialog shield, if it has one, to where
the view is (`follow`).

```rust
fn refollow_shield(webview: &WKWebView) {
    let Some(panel) = panel_of(webview) else { return };
    let shield = panel.ivars().shield.borrow();
    if let Some(over) = shield.as_ref() {
        follow(&over.view, webview);
    }
}
```

A page leaves full screen when its document is asked to, by a script in a
content world of the browser's own, `mako-full-screen`, whose
`document.exitFullscreen` a page's script can't replace (macOS 11 and
later). With nothing full screen, `exitFullscreen()` rejects, which the
script's `catch` takes.

`leave_full_screen` takes a page out of full screen the same way, for
`main.rs`: before it asks about unsaved edits over another page, which
the full-screen page would hide (W5 task 12's review; unchecked on a
Mac).

```rust
fn exit_full_screen(webview: &WKWebView) {
    let Some(mtm) = MainThreadMarker::new() else { return };
    run_in_world(mtm, webview, "mako-full-screen", "void document.exitFullscreen().catch(() => {})", None);
}

pub fn leave_full_screen(view: &WebView) {
    exit_full_screen(&view.webview());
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
Seen on a Mac (M5's session of 2026-11-21): a page's own address change
was heard and saved (step 164: `hop.html`'s `?left=…`), and the bar's
button followed the loading (steps 91 and 128: Reload, not Stop, once the
load ended).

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
watch defines a small Objective-C class, `MakoUrlObserver`. It holds the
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
    #[name = "MakoUrlObserver"]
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

`navigation_asked` is told before each navigation the browser asks of a
page's view (`main.md`, `user_navigates`). The Linux handler of a page's
`file:` link reports uses it; here the handler asks WebKit for the
frame, so it does nothing.

```rust
pub fn navigation_asked(_view: &WebView) {}
```

`current_url` is the view's address as WebKit has it, or empty before its
first page has committed, when WKWebView has none. It reads WKWebView's
own `URL` rather than wry's `url()`, which panics on a view with no
address (wry 0.57.1, `url_from_webview`); that panic quit the browser in
the first macOS check whenever the bar asked before a new page's first
commit.

```rust
pub fn current_url(view: &WebView) -> String {
    current_url_of(&view.webview())
}

fn current_url_of(webview: &WKWebView) -> String {
    let url = unsafe { webview.URL() };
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
Seen on a Mac (M5's session of 2026-11-21, steps 91, 117 and 128): the
bar's button was Stop while a page loaded and Reload once it stopped.

```rust
pub fn is_loading(view: &WebView) -> bool {
    unsafe { view.webview().isLoading() }
}
```

`read_title` reads the document's own title, `document.title`, in a
content world of the browser's own (`run_in_world`), and gives it to
`then` when WebKit answers, as on Linux; an answer that isn't a string
(an error) gives nothing. Written by reading, not built here.

```rust
pub fn read_title(view: &WebView, then: impl Fn(String) + 'static) {
    let Some(mtm) = MainThreadMarker::new() else { return };
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let done = RcBlock::new(move |value: *mut AnyObject, _error: *mut NSError| {
        if value.is_null() {
            return;
        }
        let text: bool = unsafe { msg_send![value, isKindOfClass: objc2::class!(NSString)] };
        if text {
            then(unsafe { &*(value as *const NSString) }.to_string());
        }
    });
    run_in_world(mtm, &webview, "mako-title", "document.title", Some(&*done));
}
```

## No page icons

Mako shows no page icons and fetches none (D170, reopened: the Human
chose none, 2026-12-19). WebKit on macOS fetches no icon by itself (M5
part 2's T0 probe, on the Human's Mac: a page's `<link rel=icon>` was
never asked for), so nothing here asks for one. The icons earlier
versions kept in the data folder's `web-data/icons` are deleted at
launch and by Clear history (`wrapper/mod.md`,
`SavedStore::forget_old_icons`). Unchecked on a Mac.

## Downloads

Written to mirror the Linux code. Checked on a Mac by the manual
check's download steps (M5's sessions: 90, 91, 94 and 97 to 99 on
2026-11-21; 95 on 2026-11-22).

A download goes where wry puts it, the system's Downloads folder (D94),
named and numbered by wry from WebKit's suggested name, as on Linux, and
WebKit writes the file; with no Downloads folder it goes to `~/Downloads`
(D112), and a name that isn't a plain file name is saved as `download`
(D123), both by `in_downloads_folder` (`wrapper/mod.md`). Before wry is
asked, Mako's own process looks in that folder, so that macOS asks the
user to allow Mako there, and a refusal fails the download in words
instead of handing WebKit a file it can't write (B134; "The folder's
permission", below).

wry's macOS code keeps WebKit's `WKDownload` to itself: wry's navigation
delegate hears of each download, and wry's download delegate follows it.
So the piece of our own that sits in front of wry's delegates (under "In
front of wry's delegates", D124) hands each new download to `follow`, and
everything WebKit gives beyond wry's two hooks is read from the
`WKDownload` itself: its progress (`WKDownload.progress`, followed with
KVO), cancel, and pause and resume. WebKit pauses a download by
cancelling it with resume data, and resumes it from that data as a new
`WKDownload`, to the same file. wry never sees that one: it didn't come
from a navigation, and wry 0.57.1 names a download by its original
request's address, unwrapping the original request, its URL and its
string (`download.rs`), which a resumed download hasn't got (T13: a
resumed download's end, passed on to wry's download delegate, aborted
the browser in wry's `download_did_finish`, twice). So the front piece
routes a download's end by its phase: the end of a resumed one, and of
any wry can't name (`wry_name`, wry's own precondition), finished or
failed, is heard and reported by the front piece itself (`ends_here`,
`resumed_ended`), and only the rest is passed on to wry.

Risks to check on the Mac, none verified:

- Two downloads of the same address at once may be mixed up, since wry's
  hooks name a download only by its address.
- A resumed download's progress may count only the bytes since it was
  resumed, if WebKit gives the new `WKDownload` a fresh `NSProgress`
  (T13 saw it go on from where it paused, which suggests not).
- WebKit is taken not to ask a resumed download where to save it (it
  goes on in the same file): that call would go on to wry, which unwraps
  the original request's address. T13 saw no abort on resuming, only at
  the end, which fits.
- KVO on `NSProgress` calls the observer on the thread that changed it,
  which may not be the main thread, where `report` and the list run.
- A pause for which WebKit gives no resume data leaves the download shown
  paused with nothing to resume from; Resume then does nothing.

`Downloads` holds the number the next download gets, the downloads not
yet ended (`running`, oldest first), the folder just checked for the
download wry is being asked to place (`checked`, set only for that call;
"The folder's permission"), and what to do with each event.

```rust
#[derive(Clone)]
pub struct Downloads {
    next: Rc<Cell<u64>>,
    running: Rc<RefCell<Vec<Running>>>,
    checked: Rc<RefCell<Option<PathBuf>>>,
    report: Rc<dyn Fn(u64, DownloadEvent)>,
}
```

`wry_name` is the address wry names a download by: its original
request's URL, as a string. wry 0.57.1 unwraps each of the three, so a
download for which this is `None` must never reach wry's download
delegate. A resumed download is taken to be one (T13 saw it twice; which
of the three is missing isn't known).

```rust
fn wry_name(download: &WKDownload) -> Option<String> {
    let request = unsafe { download.originalRequest() }?;
    request.URL().and_then(|u| u.absoluteString()).map(|s| s.to_string())
}
```

A followed download: its number, its address (wry's hooks name a download
only by that), where wry has said it is saved (`saved`, none until then),
whether its
response's length is known to be the file's (`plain`: an HTTP response
whose encoding is plain, `plain_encoding` in `wrapper/mod.md`, as on
Linux; D128), the length the site promised for the whole file
(`promised`, kept when it is first paused or cut off, below), why it
failed, once WebKit has said in an error the list says in words
(`failure`, `Downloads::ended_early`, below), the folder macOS is being
asked about for it while its folder's look waits (`asking`, by the
folder's name; "The folder's permission"), WebKit's object for it
(the latest, once resumed), its delegate, and its phase (`Phase`).

The delegate is the front piece of the view that started the download
(`FrontDelegate`, under "In front of wry's delegates"), which passes the
download's calls on to wry's download delegate. WebKit holds a download's
delegate weakly, and wry's view holds its front piece (through wry's
delegates' ties, "Who holds it"), so once the view is
gone (a flip of the trust switch ends every web page, D154, or the page is
closed) nothing would hold it, and the download's end would reach no one.
So the download's entry holds it, for as long as the download is followed:
until it ends, or is cancelled. The front piece holds wry's download
delegate, which so lives as long too. Checked on a Mac (M5's session of
2026-11-22, a build in which closed rows' views are freed): a download
whose row was closed 2 s in went on to the end (Finished, the whole
file) after its view was freed, with no crash. That WebKit holds the
delegate for the length of each call it makes to it, so that the entry
going in wry's end hook, inside that call, frees nothing still in use,
isn't observed directly: that run's end crashed nothing.

```rust
struct Running {
    id: u64,
    url: String,
    saved: Option<PathBuf>,
    plain: bool,
    promised: Option<u64>,
    failure: Option<DownloadFailure>,
    asking: Option<String>,
    download: Retained<WKDownload>,
    delegate: Retained<NSObject>,
    phase: Phase,
}
```

A download is in one of four phases: running as WebKit started it, from
a navigation or the link menu, with its progress followed; running as
resumed, the `WKDownload` WebKit handed back for a Resume, with its
progress followed; paused, with its resume data once WebKit has given it
(`None` until then, and for good if WebKit gives none); or resuming, from
the moment Resume asks WebKit to go on from that data until WebKit hands
back the new download. Only a running download, of either kind, can be
paused, cut off or ended; only a paused one with data can be resumed; and
only one running as WebKit started it is ever wry's to end (`download_hooks`).
A running phase holds its `ProgressWatch` only so that dropping the phase
ends the watch (its `Drop` removes the observer); nothing reads it, as
`PtyClosing` holds its stream in `unix.md`.

```rust
enum Phase {
    Running(#[allow(dead_code)] ProgressWatch),
    Resumed(#[allow(dead_code)] ProgressWatch),
    Paused(Option<Retained<NSData>>),
    Resuming,
}
```

```rust
impl Downloads {
    pub fn new(report: impl Fn(u64, DownloadEvent) + 'static) -> Downloads {
        Downloads { next: Rc::new(Cell::new(1)), running: Rc::default(), checked: Rc::default(), report: Rc::new(report) }
    }
}
```

`follow` takes a download the front piece was handed, with whether its
response is plain and the front piece itself, its delegate: it gets a
number, is reported started, and its progress is followed.

`number` takes the next number, for `follow`, as on Linux.

```rust
impl Downloads {
    fn number(&self) -> u64 {
        let id = self.next.get();
        self.next.set(id + 1);
        id
    }

    fn follow(&self, download: &WKDownload, plain: bool, delegate: Retained<NSObject>) {
        let id = self.number();
        let url = wry_name(download).unwrap_or_default();
        let phase = Phase::Running(self.watch_progress(id, download, plain));
        let download = download.retain();
        let entry =
            Running { id, url, saved: None, plain, promised: None, failure: None, asking: None, download, delegate, phase };
        self.running.borrow_mut().push(entry);
        (self.report)(id, DownloadEvent::Started);
    }
}
```

wry's hooks place the download and report its end. wry asks where to save
a download only once, with its address, so the path is taken for the
oldest running download of that address not yet placed. wry's end hook
names it by its address too, so its end is taken for the oldest download
of that address that is running as WebKit started it and that wry can
name: one we paused or cancelled ends in wry's eyes too (as failed), and
is passed over, and so is one resuming or resumed since, whose own end
wry never hears (`resumed_ended`, below). Its phase, not wry's name, is
what keeps a resumed download apart: were a resumed `WKDownload` ever
nameable after all, a late end of the paused original, which has the
same address, still couldn't end the resumed row. Two downloads of
the same address at once may be told apart wrongly. A download that ends
with fewer bytes than promised is failed (D128, `end_state`); one whose
connection was cut, where WebKit gives resume data, has already been made
paused by the front piece (`interrupted`, below), and is passed over too.

```rust
pub fn download_hooks<'a>(builder: WebViewBuilder<'a>, downloads: &Downloads) -> WebViewBuilder<'a> {
    let (start, end) = (downloads.clone(), downloads.clone());
    builder
        .with_download_started_handler(move |url, path: &mut PathBuf| {
            let checked = start.checked.borrow().clone();
            if !super::in_downloads_folder(path, checked.as_deref()) {
                return false;
            }
            let placed = start.running.borrow_mut().iter_mut().find(|r| r.url == url && r.saved.is_none()).map(|r| {
                r.saved = Some(path.clone());
                r.id
            });
            if let Some(id) = placed {
                (start.report)(id, DownloadEvent::Saving(path.clone()));
            }
            true
        })
        .with_download_completed_handler(move |url, _path, ok| {
            let mut running = end.running.borrow_mut();
            let ends = |r: &Running| r.url == url && matches!(r.phase, Phase::Running(_)) && wry_name(&r.download).is_some();
            let Some(i) = running.iter().position(ends) else { return };
            let r = running.remove(i);
            drop(running);
            (end.report)(r.id, r.ended(ok));
        })
}
```

`ended` is what a download that has ended is reported as: failed with
its reason, if WebKit's error gave one (`failure`), and otherwise as
`end_state` says. `end_state` is how such a download is shown: finished if the
engine says it finished and, for a plain response, it has every byte the
site promised; otherwise failed (D128). The bytes it has are the saved
file's length on disk, where wry has said where it is saved, and
otherwise WebKit's count (its `NSProgress`); the bytes promised are the
whole file's, as the first download's progress gave them, kept when it
was first paused or cut off (`promised`), and otherwise its progress's
total. A resumed download is a new `WKDownload` whose progress WebKit
may count from the resume (B64: T13 saw it go on from where it paused,
inferred from the shown sizes; WebKit doesn't say), and its total may be
the rest of the file, or the whole: either way it would be judged by
the wrong numbers, short and so failed when it had every byte, or
whole when the rest was cut short. The file and the first promise don't
depend on how WebKit counts. `is_running` says whether the download is
running, of either kind. `keep_promise` keeps the promise, once, as the
download stops running (`pause`, `interrupted`).
Seen on a Mac (M5's sessions, steps 91, 94 and 95): each finished
download's file was whole at the saved path (100,000 and 20,000,000
bytes) when it was shown finished. Were it elsewhere, the count is
used.

```rust
impl Running {
    fn is_running(&self) -> bool {
        matches!(self.phase, Phase::Running(_) | Phase::Resumed(_))
    }

    fn ended(&self, ok: bool) -> DownloadEvent {
        match &self.failure {
            Some(failure) => DownloadEvent::Failed(failure.clone()),
            None => DownloadEvent::State(self.end_state(ok)),
        }
    }

    fn end_state(&self, ok: bool) -> DownloadState {
        let progress = self.download.progress();
        let total = self.promised.or_else(|| u64::try_from(progress.totalUnitCount()).ok()).filter(|t| *t > 0);
        let on_disk = self.saved.as_deref().and_then(|p| std::fs::metadata(p).ok()).map(|m| m.len());
        let received = on_disk.unwrap_or_else(|| u64::try_from(progress.completedUnitCount()).unwrap_or(0));
        let short = self.plain && total.is_some_and(|t| received < t);
        if ok && !short { DownloadState::Finished } else { DownloadState::Failed }
    }

    fn keep_promise(&mut self) {
        if self.promised.is_none() {
            self.promised = u64::try_from(self.download.progress().totalUnitCount()).ok().filter(|t| *t > 0);
        }
    }
}
```

`cancel` cancels a running or paused download: it is reported cancelled
and no longer followed, and WebKit's own cancel stops it. `pause` cancels
it with resume data, which WebKit hands back later; until then, and if it
gives none, the download is reported paused, and stays so (resuming
needs the data). `resume` asks the view that started the download to go
on from the data, and the new `WKDownload` takes the old one's place,
with the same delegate (the front piece the entry holds), its progress
followed, running as resumed, so its end is the front piece's alone
(`ends_here`, `resumed_ended`), whether wry could name it or not. That a
resumed download has no name for wry is T13's finding, not documented:
in a test-hooks build with a test log the block logs `download-resumed`
with the name `wry_name` finds (`null`, as M5's Mac session of
2026-11-21 saw in step 94); were it named, its end would still not go to wry. A download whose view has
gone since it paused can't be resumed: WebKit resumes a download through
a view, and the old download's view is then none, so Resume does nothing
(unchecked on a Mac). A number not
running is ignored. Whether a cancelled download's part stays on disk is
WebKit's.

WebKit hands the new `WKDownload` back later, in the block, so one
resume at a time is under way for a download: `resume` puts the entry in
its resuming phase, and Resume does nothing more until the new download
is handed back, so the same data is never resumed twice into the same
file. Meanwhile the entry isn't running, so Pause does nothing either,
and wry's end hook passes it over. `resume` finds the entry once, and
reads its view and moves it to resuming under that one look; nothing it
calls meanwhile calls back into the list. The block takes the entry's
place only if the entry is still waiting for it (resuming), found once
too, and makes it running as resumed. The only other case is a download cancelled
meanwhile, whose entry `cancel` has dropped, having reported it
cancelled: the new download is then cancelled at once, given no delegate
and reported nothing, so the list stays Cancelled and no download runs
on unfollowed. As one resume at a time is under way, no block can come
for a resume the entry isn't waiting for. Unchecked on a Mac: that WebKit
always calls the block; were it never to, Resume would do nothing for
that download after, and Cancel would still end it.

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
            let Some(r) = running.iter_mut().find(|r| r.id == id && r.is_running() && r.saved.is_some()) else { return };
            r.keep_promise();
            r.phase = Phase::Paused(None);
            r.download.clone()
        };
        let running = self.running.clone();
        let keep = RcBlock::new(move |data: *mut NSData| {
            let Some(data) = (unsafe { Retained::retain(data) }).filter(|d| d.length() > 0) else { return };
            if let Some(r) = running.borrow_mut().iter_mut().find(|r| r.id == id) {
                if let Phase::Paused(kept) = &mut r.phase {
                    *kept = Some(data);
                }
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
`interrupted` makes a running download so, of either kind, and reports
it paused. A download we paused and WebKit hasn't yet given data for
(paused, with none) is given this data instead, and nothing is reported,
since it is shown paused already: WebKit may hand the pause's cancel
block no data and tell of the data here (unchecked on a Mac which it
does), and without it Resume would do nothing. It does nothing for one no
longer followed (one we cancelled), one paused with its data or
resuming already, or one without resume data, when wry's end hook reports
it failed. Nor for one with a failure kept (`failure`: refused its
folder, `refused`; or failed with a start error, which `ended_early`
never hands here): resume data comes with
that too (B134: macOS refusing WebKit the Downloads folder, error -3000),
but nothing was written and a Resume would fail the same way, so it ends
failed, with its reason.

```rust
impl Downloads {
    fn interrupted(&self, download: &WKDownload, data: Option<&NSData>) {
        let Some(data) = data.filter(|d| d.length() > 0) else { return };
        let cut = {
            let mut running = self.running.borrow_mut();
            let Some(r) = running.iter_mut().find(|r| std::ptr::eq(&*r.download, download) && r.failure.is_none()) else {
                return;
            };
            let cut = match r.phase {
                Phase::Running(_) | Phase::Resumed(_) => Some(r.id),
                Phase::Paused(None) => None,
                Phase::Paused(Some(_)) | Phase::Resuming => return,
            };
            r.keep_promise();
            r.phase = Phase::Paused(Some(data.retain()));
            cut
        };
        if let Some(id) = cut {
            (self.report)(id, DownloadEvent::State(DownloadState::Paused));
        }
    }
}
```

`ended_early` takes WebKit's word that a download ended early, with its
error and any resume data, and follows the shared rule
(`ui::ended_early`, tested in `ui.tests.md`): one that ended while its
folder was still being asked about (`asking`) fails as `Unanswered`,
whatever the error, since its file was never decided; an error the list says in
words (`ui::DownloadFailure::from_webkit`: the file couldn't be made or
opened) is kept on the entry, so that its end, wry's or the front
piece's, reports it failed with its reason (`ended`), and nothing
pauses it; only the first is kept. Otherwise resume data makes it paused
(`interrupted`), and with neither it ends as wry or the front piece
reports. In a test-hooks build each error is logged (`download-failed`:
the download's number, its error's domain and code, whether resume
data came with it, and the folder being asked about, if any), for the
manual check on a Mac.

```rust
impl Downloads {
    fn ended_early(&self, download: &WKDownload, error: &NSError, data: Option<&NSData>) {
        let domain = error.domain().to_string();
        let code = error.code() as i64;
        let resumable = data.is_some_and(|d| d.length() > 0);
        let found = self.running.borrow().iter().find(|r| std::ptr::eq(&*r.download, download)).map(|r| (r.id, r.asking.clone()));
        let (id, asking) = found.unzip();
        let asking = asking.flatten();
        crate::testlog::event!("download-failed", { "id": id, "domain": domain, "code": code, "resume-data": resumable, "asking": asking });
        match mako::ui::ended_early(asking.as_deref(), DownloadFailure::from_webkit(&domain, code), resumable) {
            mako::ui::EndedEarly::Failed(failure) => {
                if let Some(r) = self.running.borrow_mut().iter_mut().find(|r| std::ptr::eq(&*r.download, download)) {
                    r.failure.get_or_insert(failure);
                }
            }
            mako::ui::EndedEarly::Paused => self.interrupted(download, data),
            mako::ui::EndedEarly::AsReported => {}
        }
    }
}
```

```rust
impl Downloads {
    pub fn resume(&self, id: u64) {
        let (webview, data) = {
            let mut running = self.running.borrow_mut();
            let Some(r) = running.iter_mut().find(|r| r.id == id) else { return };
            let Phase::Paused(Some(data)) = &r.phase else { return };
            let data = data.clone();
            let Some(webview): Option<Retained<WKWebView>> = (unsafe { msg_send![&*r.download, webView] }) else { return };
            r.phase = Phase::Resuming;
            (webview, data)
        };
        let me = self.clone();
        let resumed = RcBlock::new(move |new: NonNull<WKDownload>| {
            let new = unsafe { new.as_ref() };
            let mut running = me.running.borrow_mut();
            let Some(r) = running.iter_mut().find(|r| r.id == id && matches!(r.phase, Phase::Resuming)) else {
                drop(running);
                return unsafe { new.cancel(None) };
            };
            let _: () = unsafe { msg_send![new, setDelegate: &*r.delegate] };
            let watch = me.watch_progress(id, new, r.plain);
            (r.download, r.phase) = (new.retain(), Phase::Resumed(watch));
            drop(running);
            crate::testlog::event!("download-resumed", { "id": id, "wry-name": wry_name(new) });
            (me.report)(id, DownloadEvent::State(DownloadState::Running));
        });
        unsafe { webview.resumeDownloadFromResumeData_completionHandler(&data, &resumed) };
    }
}

pub const CAN_PAUSE: bool = true;
```

`ends_here` says whether a download's end is the front piece's alone, and
so never passed on to wry: it is, when the entry found by pointer is
running as resumed, or when wry can't name the download (`wry_name`, wry's
precondition). Its phase is what routes it, not wry's name alone: a
resumed download is never wry's, nameable or not (DX-P1's premise, that
no resumed `WKDownload` is nameable, is T13's finding, not documented),
so its row can't be left Running by wry's end hook passing it over. And
a download wry can't name never reaches wry, whatever its phase, since
wry 0.57.1 unwraps that name. Nor does a download no longer followed
(cancelled, or failed by a refusal of its folder, both of which report
it and drop its entry themselves): wry's end hook names a download only
by its address, so passing that end on could end another download of
the same address still running; here it finds no entry and reports
nothing. Anything else, the original download running as WebKit started
it among them, goes to wry.

```rust
impl Downloads {
    fn ends_here(&self, download: &WKDownload) -> bool {
        let resumed = self
            .running
            .borrow()
            .iter()
            .any(|r| std::ptr::eq(&*r.download, download) && matches!(r.phase, Phase::Resumed(_)));
        resumed || wry_name(download).is_none() || !self.follows(download)
    }
}
```

`resumed_ended` takes the end of a download whose end is the front
piece's (`ends_here`), which the front piece never passes on to wry: if it is still
followed and running (not just made paused by `interrupted`, its
connection cut, with resume data), it is reported finished or failed
(`end_state`) and no longer followed. One the user cancelled has already
been reported cancelled, and one paused waits for Resume. It is called by
the front piece inside WebKit's call to it, and the entry may hold the
last reference to the front piece (its view gone), so the entry is
dropped only once `report` has run, and the front piece keeps itself
alive for the call (`download_finished`).

```rust
impl Downloads {
    fn resumed_ended(&self, download: &WKDownload, ok: bool) {
        let ended = {
            let mut running = self.running.borrow_mut();
            let i = running.iter().position(|r| std::ptr::eq(&*r.download, download) && r.is_running());
            i.map(|i| running.remove(i))
        };
        if let Some(r) = &ended {
            (self.report)(r.id, r.ended(ok));
        }
        drop(ended);
    }
}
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
        let progress = download.progress();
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

The observer, `MakoProgressObserver`, is `MakoUrlObserver`'s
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
    #[name = "MakoProgressObserver"]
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

### The folder's permission

macOS guards the Downloads, Desktop and Documents folders, and removable
and network volumes, with its privacy protection (TCC): an app may use
one only once the user has allowed it, and macOS asks the user the
first time the app's own process reaches in. WebKit writes a download in
its network process, which can't ask: the app has to give it a sandbox
extension for the file, and macOS refuses that while the app itself
hasn't been allowed the folder. So a download to `~/Downloads` from Mako
started as an app failed (B134, seen on a Mac on 2026-12-24:
`sandbox_extension_issue_file failed ... Operation not permitted`, then
`didFail` with -3000), while macOS's question for Mako (logged as
`AUTHREQ_PROMPTING`, the app its subject) waited unanswered or had been
refused; once Allow was clicked the same download went through, and
started from Terminal it worked, Terminal lending its own permission. A
Markdown page's Save As… writes into the folder without this question
because AppKit's save panel grants the app access to the file the user
chose there (D281); a download has no panel, so nothing grants it.

So before WebKit is told where a download goes, Mako's own process
looks in the folder it goes to (`downloads_folder`, `wrapper/mod.md`, the
folder `in_downloads_folder` then puts it in) by listing it
(`may_save_in`). If macOS hasn't asked yet, that is what asks, for Mako,
as for any app; once answered, or for a folder that isn't guarded, it
answers at once. The look is made for every download, whatever the
folder, so that no list of guarded folders has to be kept, and a
removable volume asks too. It runs on a thread of its own, since the
listing waits while macOS's question is on screen and the event loop
must not; its answer comes back on the main queue (`dispatch2`, as
`respond_from_thread`), where everything else here runs:

- **Allowed** (or any answer but a refusal, such as a folder the account
  can't read, or one gone since): the download goes on to wry's own
  answer (`download_hooks`), in the folder checked (`checked`, which
  `in_downloads_folder` is given in place of reading the Settings choice
  again), and WebKit writes it; were it still unable to make the file,
  the list says so (`ended_early`).
- **Refused** (`EPERM`, `ui::DownloadFailure::from_folder_check`): WebKit
  is told no file (its completion is given nil, which cancels the
  download), wry isn't asked, and the download is reported failed with
  the reason, "Mako isn't allowed to save to" and the folder's name
  ("…to save to Downloads." for the Downloads folder; `refused`,
  below), which main also says in a notice whose button opens System
  Settings there (`open_files_and_folders_settings`).
- **Cancelled or ended meanwhile** (`answered`): the user cancelled the
  download while the look waited (its entry is gone), or WebKit ended it
  (its entry keeps a failure, below), so whatever the answer, nothing
  more is reported and wry isn't asked; WebKit's completion, which it
  gave to be called once, is called with no file, which for a download
  already ended or cancelled should change nothing (unchecked on a Mac).
- **Ended by WebKit while the look waits**: WebKit doesn't wait for an
  answer that isn't coming: with nobody answering macOS's question, it
  times the download out after about a minute (`NSURLErrorDomain` -1001,
  no resume data; seen on a Mac on 2026-12-24). Such an end is
  `Unanswered` (`ended_early`): Failed, "The download ended while macOS
  was asking whether Mako may save to" and the folder's name (Downloads,
  say), under the name the
  site suggested, with a notice offering Open System Settings
  (`main.md`; `ui.md`, `DownloadUnanswered`, says why that notice).

The download's entry is in the list from the start (`follow`), so a
download waiting on macOS's question shows under the site's suggested
name (`asking`), with no file yet, and says "Waiting for macOS's
permission to save to" and the folder's name ("…to save to
Downloads…" for the Downloads folder) in place of its bytes (the Downloads
tab, from the item's `waiting`). Its row offers Cancel and no Pause: Pause applies only once wry has
placed the file (`pause` asks for `saved`, and the Downloads tab greys it
while the item has no path, `ui.md`), since pausing a download with no
file would leave a Paused row nothing could resume. While macOS's
question stays unanswered the row stays so, with Cancel, until it is
answered or WebKit gives up on the download (above); the interface stays usable, and only the look's
thread waits. With no folder to look in at all (no home folder, the one
case `downloads_folder` gives none), WebKit is told no file at once, as
`in_downloads_folder` would have had wry say.

Unchecked on a Mac: that listing the folder from Mako's own process is
what makes macOS ask for Mako (and so that allowing it then lets
WebKit's sandbox extension through), that a refusal is `EPERM`, that
WebKit, given nil, ends the download through
`download:didFailWithError:resumeData:` (its end is then wry's, as any
failure's, and changes nothing in the list, already failed), and that
the main queue is served while the event loop runs (as the Markdown
viewer's answers need too). The code builds on a Mac (the Agent's job
142, 2026-12-24).

`refused` makes a download whose folder was refused failed, with the
reason, and drops its entry then, as `cancel` does, rather than waiting
for WebKit to end it (that WebKit ends a download whose completion was
given no file is unchecked): a later end from WebKit finds nothing and
goes nowhere (`ends_here`), and no later download of the same address
can be taken for it by wry's address-named hooks. The list has had the
name the site suggested since the look began (`asking`, below). The
entry is dropped only once `report` has run, as in `resumed_ended`,
since it may hold the last reference to the front piece. `follows` says
whether a download is still followed.

`asking` marks a download whose folder's look has begun: its entry keeps
the folder's name, so that WebKit ending it meanwhile fails it as
`Unanswered` (`ended_early`), and the list is told the name the site
suggested, or `download` for a name that isn't a plain one (D123), with
the folder it waits on (`Asking`): a name and no path, since no file is
decided for it yet (in the folder, that name may be another file's), and
a row that says in words that it waits for macOS's permission, since
macOS's question may be behind a window. `answered` takes the look's answer
for a download: it is still waiting, so it is told, only while it is
followed (not cancelled since) and has no failure kept (not ended by
WebKit meanwhile, which keeps one, `ended_early`); then it is no longer
asking, and the answer goes on. Otherwise nothing more is reported and
wry isn't asked.

```rust
impl Downloads {
    fn asking(&self, download: &WKDownload, folder: &Path, name: &str) {
        let id = {
            let mut running = self.running.borrow_mut();
            let Some(r) = running.iter_mut().find(|r| std::ptr::eq(&*r.download, download)) else { return };
            r.asking = Some(DownloadFailure::folder_name(folder));
            r.id
        };
        let name = if mako::ui::plain_file_name(std::ffi::OsStr::new(name)) { name } else { "download" };
        (self.report)(id, DownloadEvent::Asking { name: name.to_string(), folder: DownloadFailure::folder_name(folder) });
    }

    fn follows(&self, download: &WKDownload) -> bool {
        self.running.borrow().iter().any(|r| std::ptr::eq(&*r.download, download))
    }

    fn answered(&self, download: &WKDownload) -> bool {
        let mut running = self.running.borrow_mut();
        let Some(r) = running.iter_mut().find(|r| std::ptr::eq(&*r.download, download) && r.failure.is_none()) else {
            return false;
        };
        r.asking = None;
        true
    }

    fn refused(&self, download: &WKDownload, failure: DownloadFailure) {
        let ended = {
            let mut running = self.running.borrow_mut();
            let i = running.iter().position(|r| std::ptr::eq(&*r.download, download));
            i.map(|i| running.remove(i))
        };
        if let Some(r) = &ended {
            (self.report)(r.id, DownloadEvent::Failed(failure));
        }
        drop(ended);
    }
}
```

`may_save_in` lists `folder` on a thread of its own, opening it and
reading its first entry, so the folder's contents are read and not only
its directory opened, and calls `then` on the main thread with the
refusal, if macOS refused either, or `None`. `then` is kept on the main
thread (`MainThreadBound`): only the answer crosses threads. Were no
thread to be had, it is called at once with `None`, and the download
goes ahead unchecked. Called off the main
thread (never, from a delegate), it does the same.

```rust
fn may_save_in(folder: PathBuf, then: impl FnOnce(Option<DownloadFailure>) + 'static) {
    type Then = Rc<RefCell<Option<Box<dyn FnOnce(Option<DownloadFailure>)>>>>;
    let Some(mtm) = MainThreadMarker::new() else { return then(None) };
    let then: Box<dyn FnOnce(Option<DownloadFailure>)> = Box::new(then);
    let kept: Then = Rc::new(RefCell::new(Some(then)));
    let bound = dispatch2::MainThreadBound::new(kept.clone(), mtm);
    let look = move || {
        let listed = std::fs::read_dir(&folder).and_then(|mut entries| entries.next().transpose());
        let refused = listed.err().and_then(|e| DownloadFailure::from_folder_check(&folder, &e));
        dispatch2::DispatchQueue::main().exec_async(move || {
            let Some(mtm) = MainThreadMarker::new() else { return };
            let then = bound.into_inner(mtm).borrow_mut().take();
            if let Some(then) = then {
                then(refused);
            }
        });
    };
    if std::thread::Builder::new().name("download-folder".into()).spawn(look).is_err() {
        let then = kept.borrow_mut().take();
        if let Some(then) = then {
            then(None);
        }
    }
}
```

`open_files_and_folders_settings` opens System Settings at Privacy &
Security's Files and Folders, where the user allows an app a guarded
folder, for the notice's button (`main.md`). The address is the one
Apple's own apps and many others use, not documented by Apple; unchecked
on a Mac that it opens that pane on the macOS versions Mako runs on
(were it not to, it opens System Settings, or nothing).

```rust
pub fn open_files_and_folders_settings() {
    let address = ns_string!("x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders");
    if let Some(url) = NSURL::URLWithString(address) {
        let _ = objc2_app_kit::NSWorkspace::sharedWorkspace().openURL(&url);
    }
}
```

## In front of wry's delegates

D124: wry is a content view's only navigation and UI delegate, and keeps
some of WebKit's calls to itself. One piece of our own, `FrontDelegate`,
sits in front of wry's delegates, answers the calls the browser needs, and
hands every other call on to wry's. Run on a Mac in M5's sessions; what
each part does is checked there by the manual check's steps that name
it, and unchecked where they don't.

It also answers the UI delegate's `webViewDidClose:`, a page closing its
window (D113), with the callback `on_close` gives it ("A page closing its
window"); until then, it does nothing with it. And it draws the page's
alert, confirm and prompt and the HTTP sign-in box (D152) inside the
page's own view, which neither WebKit nor wry draws here ("Dialogs",
below).

It is installed by `build_content`, before the view loads anything, as
both the view's navigation delegate and its UI delegate, holding wry's
two (`navigation`, `ui`); and, once a navigation becomes a download, as
that download's delegate too, in front of wry's download delegate
(`download`, the same for every download). WebKit asks a delegate once, when it is set,
which messages it answers (`respondsToSelector:`), so the answer is "the
ones answered here, and whatever wry's answer"; a message it doesn't
answer itself goes to whichever of wry's answers it
(`forwardingTargetForSelector:`); the navigation and UI protocols share
no message, and neither does the download delegate's.

**Who holds it.** A view holds its delegates weakly, and wry's two are
held by wry's `WebView` (its `InnerWebView`), so they go when `main.rs`
drops that. The front piece holds wry's two delegates only weakly, and is
held by each of them, through a `Tie`: an associated object of wry's
delegate that holds the front piece and the view. The first of wry's
delegates to go drops its tie, and the tie, before it lets go, ends
the view's dialogs (as a page that goes ends them, `end_dialogs_of`) and
takes the front piece off the view as its navigation and UI delegate.
From then on WebKit calls no delegate of the view's, as with wry's own
delegates gone: none of the calls the front piece said it answers (WebKit
asks once, when a delegate is set) can reach it with wry's delegate gone,
which `forwardingTargetForSelector:` would have no answer for, and so
abort the browser. The front piece holds nothing that holds the view, so
the view is freed as soon as the ties and `main.rs` let go of it, and
WebKit then closes its page ("Ending a page at once").

A download the front piece started that is still followed keeps the front
piece alive past that (`Downloads::follow`): it is still that download's
delegate, which WebKit holds weakly. WebKit calls a download's delegate
only with the download delegate's calls (`WKDownloadDelegate`; taken from
the protocol, unchecked in WebKit's code): those it answers
itself (the download's end), or forwards to wry's download delegate,
which it holds (`download`), so every one has an answer. It is no longer
the view's delegate, so no call of the view's reaches it.

The dialogs end in the tie, not as the view is freed, so that each is
answered while its page is still open, and the panel's drag shield, a
sibling of the view in the window (`Over`), goes with the panel
(`close`), not when AppKit frees the view. Freed with the view, the panel
would answer them from the view's `dealloc`, after WebKit has closed the
page (a reply WebKit is then expected to drop; unchecked),
and the shield would stay over the view's place, refusing drags meant
for whatever is shown there, until the view went. When the tie runs, wry
has taken the view out of the window, so the panel's close moves the
keyboard nowhere (`close` finds no window).

The front piece must not hold wry's navigation delegate strongly, nor
be held by the view: wry's navigation delegate holds the view strongly
(wry 0.57.1, `WryNavigationDelegate::new`: the page-load handler's
closure keeps the `WryWebView` it is given, for the address it reports;
`build_content_view` gives every content view a page-load handler), so
the view would hold itself (view → front piece → wry's navigation
delegate → the page-load closure → view) and never be freed, which a
Mac run showed (F8: a page whose view a trust flip replaced, D154, went
on asking for requests until quit). wry alone has no such loop, since
only its `WebView` holds its delegates.

wry 0.57.1 always gives a view a navigation delegate; were there none,
the view would get no front piece, and run on wry's delegates alone.

```rust
type SignIns = (Rc<RefCell<mako::ui::ViewNavigator>>, Box<dyn Fn(String, String)>);

#[allow(clippy::too_many_arguments)]
fn front_delegates(
    view: &WebView,
    downloads: &Downloads,
    keeps_site_data: bool,
    judge: impl Fn(String) -> bool + 'static,
    behind: Behind,
    on_failed: impl Fn(super::LoadFailed) -> bool + 'static,
    (nav, sent): SignIns,
    as_table: Box<dyn Fn()>,
) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let navigation: Option<Retained<AnyObject>> = unsafe { msg_send![&*webview, navigationDelegate] };
    let Some(navigation) = navigation else { return };
    let ui: Option<Retained<AnyObject>> = unsafe { msg_send![&*webview, UIDelegate] };
    let ivars = FrontDelegateIvars {
        navigation: objc2::rc::Weak::from_retained(&navigation),
        ui: ui.as_ref().map(objc2::rc::Weak::from_retained),
        download: RefCell::new(None),
        downloads: downloads.clone(),
        on_close: RefCell::new(None),
        download_next: Cell::new(false),
        judge: Box::new(judge),
        keeps_site_data,
        behind,
        on_failed: Box::new(on_failed),
        nav,
        sent,
        as_table,
    };
    let front = FrontDelegate::alloc().set_ivars(ivars);
    let front: Retained<FrontDelegate> = unsafe { msg_send![super(front), init] };
    unsafe {
        let _: () = msg_send![&*webview, setNavigationDelegate: &*front];
        let _: () = msg_send![&*webview, setUIDelegate: &*front];
    }
    for wry in std::iter::once(navigation).chain(ui) {
        let tie = Tied::alloc().set_ivars(Tie { front: front.clone(), view: webview.clone() });
        let tie: Retained<Tied> = unsafe { msg_send![super(tie), init] };
        hold(&*wry, &TIE_KEY, &*tie);
    }
}
```

`Tie` is what a tie holds, and what it does as it goes (above); `Tied`
is the object that holds it, associated with one of wry's delegates by
the address of `TIE_KEY`, which nothing else uses. Ending the dialogs and
setting the delegates to nil are each done once, by the first tie to go:
the second finds no panel and no delegate.

```rust
struct Tie {
    #[allow(dead_code)]
    front: Retained<FrontDelegate>,
    view: Retained<WKWebView>,
}

impl Drop for Tie {
    fn drop(&mut self) {
        end_dialogs_of(&self.view, Gone::Page);
        unsafe {
            let _: () = msg_send![&*self.view, setNavigationDelegate: std::ptr::null::<AnyObject>()];
            let _: () = msg_send![&*self.view, setUIDelegate: std::ptr::null::<AnyObject>()];
        }
    }
}

define_class!(
    #[unsafe(super(NSObject))]
    #[name = "MakoTie"]
    #[ivars = Tie]
    struct Tied;
);

static TIE_KEY: [u8; 1] = [0];
```

`front_of` is a view's front piece: its navigation delegate, if that is
one. None for a view `front_delegates` never saw (the browser's own
views), or once wry's `WebView` has gone.

```rust
fn front_of(webview: &WKWebView) -> Option<Retained<FrontDelegate>> {
    let delegate: Option<Retained<AnyObject>> = unsafe { msg_send![webview, navigationDelegate] };
    delegate?.downcast::<FrontDelegate>().ok()
}
```

The front holds wry's two delegates (weakly, above), wry's download delegate once it has
seen one, the downloads it hands new downloads to, what to do when
the page closes its window, once `on_close` has said, and whether the next
new window WebKit asks for is a download the user chose from the link menu
(`download_next`), and how such a download is judged (`judge`, given
when the front piece is made; both under "Downloading from the link
menu"), and whether the view keeps its site data (`keeps_site_data`), which never changes in a living view
(D154), for the sign-in passwords ("The sign-in box"), and what to do when
the main frame's load fails (`on_failed`, from `build_content`), and how a link opened in the
background is judged and opened (`behind`, below), and the view's
navigator, told when the page's web process ends (`nav`), and what to
tell when a sign-in typed in an address is sent (`sent`, from
`build_content`).

```rust
struct FrontDelegateIvars {
    navigation: objc2::rc::Weak<AnyObject>,
    ui: Option<objc2::rc::Weak<AnyObject>>,
    download: RefCell<Option<Retained<AnyObject>>>,
    downloads: Downloads,
    on_close: RefCell<Option<Box<dyn Fn()>>>,
    download_next: Cell<bool>,
    judge: Box<dyn Fn(String) -> bool>,
    keeps_site_data: bool,
    behind: Behind,
    on_failed: Box<dyn Fn(super::LoadFailed) -> bool>,
    nav: Rc<RefCell<mako::ui::ViewNavigator>>,
    sent: Box<dyn Fn(String, String)>,
    as_table: Box<dyn Fn()>,
}
```

`Behind` is how a link opened in the background is judged and opened
(D166, D126): the view's navigation judge, the same one wry's handler
calls, what opens it, and what logs each link's action for the tests
(`link-action`, with WebKit's `buttonNumber` and `modifierFlags`), all
from `build_content`, and the presses seen in the view
(`pressed`, "Opened behind only after a press").

```rust
// What logs a link's action: WebKit's `buttonNumber` and `modifierFlags`.
type LinkLog = Box<dyn Fn(i64, &str)>;

struct Behind {
    navigate: Rc<dyn Fn(String) -> bool>,
    open: Box<dyn Fn(String)>,
    log: LinkLog,
    pressed: Rc<mako::ui::PressSeen>,
}
```

`inner_for` is whichever of wry's delegates answers a message, as a new
reference to it. `navigation` and `ui` are wry's two, while they live.

```rust
impl FrontDelegate {
    fn navigation(&self) -> Option<Retained<AnyObject>> {
        self.ivars().navigation.load()
    }

    fn ui(&self) -> Option<Retained<AnyObject>> {
        self.ivars().ui.as_ref().and_then(|u| u.load())
    }

    fn inner_for(&self, selector: Sel) -> Option<Retained<AnyObject>> {
        let download = self.ivars().download.borrow().clone();
        [self.navigation(), self.ui(), download]
            .into_iter()
            .flatten()
            .find(|i| unsafe { msg_send![&**i, respondsToSelector: selector] })
    }
}
```

`navigation_answering` is wry's navigation delegate, if it answers
`selector`, for a call the front hears and then passes on.

```rust
impl FrontDelegate {
    fn navigation_answering(&self, selector: Sel) -> Option<Retained<AnyObject>> {
        self.navigation().filter(|n| unsafe { msg_send![&**n, respondsToSelector: selector] })
    }
}
```

`take_download` puts the front in front of the delegate wry just gave a
new download, keeping wry's, then hands the download to
`Downloads::follow`, with whether its response is plain and itself, which
the download's entry keeps alive (WebKit holds a download's delegate only
weakly).

```rust
impl FrontDelegate {
    fn take_download(&self, download: &WKDownload, plain: bool) {
        let wry: Option<Retained<AnyObject>> = unsafe { msg_send![download, delegate] };
        if let Some(wry) = wry {
            *self.ivars().download.borrow_mut() = Some(wry);
        }
        let _: () = unsafe { msg_send![download, setDelegate: self] };
        self.ivars().downloads.follow(download, plain, Retained::into_super(self.retain()));
    }
}
```

`plain_response` says whether a navigation's response is HTTP with a
plain encoding (`plain_encoding`, `wrapper/mod.md`), so that its length
is the file's. A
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
    super::plain_encoding(encoding.map(|e| e.to_string()).as_deref())
}
```

The calls answered here are WebKit telling the navigation delegate that a navigation became a download, from its response or from its action, asking a
download's delegate where to save it, telling it that it finished or ended early, and the UI delegate that the page
closed its window. Where to save a download is asked of wry's
download delegate only once Mako's own process has looked in the folder
it goes to (`may_save_in`, under "The folder's permission"), so that
macOS asks the user for Mako; WebKit's completion is kept until then,
and called with no file, wry not asked, if macOS refused (B134). With no
downloads folder at all, or no wry delegate, it is called with no file
at once. A new download is passed on to
wry's first, which gives the download wry's download delegate, and then
the front takes the download's delegate and follows it (`take_download`).
A download ended early is made paused if WebKit gave resume data
(`Downloads::interrupted`), before wry hears of it, so that wry's end hook
passes it over, unless WebKit's error says the file couldn't be made
(`Downloads::ended_early`, read first), which ends it failed, with its
reason. A download's end, finished or failed, is routed by its
phase (`Downloads::ends_here`): a resumed one, which wry never saw, and
any whose end wry 0.57.1 can't take (it unwraps the original request's
address, which a resumed download hasn't got, and aborted the browser in
T13), is ended here alone (`Downloads::resumed_ended`); every other is
passed on to wry's download delegate. For a failure the route is read
before `interrupted` runs, since that may change the phase: a resumed
download cut off is made paused there, and its end is still not wry's. Each of the two keeps the front piece
alive until the call is over (an autoreleased reference), since ending a
download can drop the last other reference to it. wry's download
delegate declares the failure's resume data as never nil (its method takes
`&NSData`, wry 0.57.1), where WebKit passes nil when it has none, which
would make a null reference in wry's code (B66; wry never reads it): it
is given an empty `NSData` instead. A page closing its window
runs the callback `on_close` gave, if it has given one; wry's UI delegate
doesn't answer that call, so it isn't passed on. The page's three dialogs
and the navigation's sign-in challenge are answered here alone ("Dialogs",
below): wry 0.57.1's delegates answer none of the four (its UI delegate
answers only the file chooser and the microphone and camera, its
navigation delegate no challenge), so nothing is handled twice, and
nothing is passed on. And the front hears five calls that end dialogs
("Dialogs", `end_dialogs`), and says what each means has gone (`Gone`):
a main-frame navigation starting (a new address, Back or Forward, a
reload) means the page is being left; a main-frame load failing before it
commits (Stop among the reasons), or, once committed, failing (Stop while
a page's images still load) each end a load; a load committing (the old
page replaced by the new) and the web process ending each end the page,
and its loads with it (the commit also sets the view's count of presses
back to none, "Opened behind only after a press"). Each is then passed on to wry's navigation delegate if it
answers it, which in wry 0.57.1 it does for the commit (where it reports
the load started and runs its scripts) and the process ending. The three
load calls other than the commit are logged for the manual check too
(`log_load`). The two failures are reported to `on_failed`
(`report_failure`, "What the engine says of a page's loads"), the first
as before the commit, the second as after it; WebKit draws no error page
of its own on macOS, so what `on_failed` answers changes nothing here.
The web process ending also ends the browser's own load in the view's
navigator (`ViewNavigator::ended`). Whether a commit is WebKit swapping
a page for a blank one is decided from what the browser asked and the
commit, the same on both systems (`ui.md`, "A page swapped for a blank
one"), with nothing read here. Unchecked on a Mac: that WebKit swaps a
page on a port it won't load from (`http://localhost:9/`) for
`about:blank` with no failure, as WebKitGTK does, and so shows the error
page, rather than failing its load (WebKit's "restricted port" error,
103 of `WebKitErrorDomain`, which would show the error page as any
failure of kind `Other` does, with the engine's message). The UI delegate's request for a new window is answered
here too: when the link menu's Download item asked for it, it becomes a
download and no window (`download_instead`); otherwise it is passed on to
wry's UI delegate, which answers it as before (D126). And the menu's
Download items, ours since `hook_link_menu`, send their action,
`downloadFromMenu:`, to the front piece (both under "Downloading from the
link menu", below). The navigation's action
(`webView:decidePolicyForNavigationAction:decisionHandler:`) is heard
here first: a link opened behind (`behind_link`, below), after a press
in the view that could have made it, is judged with the view's own
navigation judge and, if allowed, opened behind, and the page's
navigation cancelled; every other action is passed on to wry's,
which judges it as before (wry 0.57.1 answers it, its navigation
handler). Were wry's delegate gone, or not answering, the action is
judged here with the same judge, and cancelled if it has no address or
is refused: never allowed unjudged (review round 2).
The judge is told how the link was followed (`wrapper::judging`: a local
page's link to a Markdown file needs it; `wrapper/mod.md`, `judge`): a
link opened behind as one (`Followed::Behind`, as on Linux, whatever
frame it names), and around the rest of the decision whether the action
is a link activated in the main frame (`followed_in_page`); unchecked,
not yet built or run on macOS. Every other call, the
navigation's response among them, goes straight to wry's
(`forwardingTargetForSelector:`).

```rust
define_class!(
    #[unsafe(super(NSObject))]
    #[name = "MakoFrontDelegate"]
    #[ivars = FrontDelegateIvars]
    struct FrontDelegate;

    impl FrontDelegate {
        #[unsafe(method(webView:navigationResponse:didBecomeDownload:))]
        fn response_became_download(&self, webview: &AnyObject, response: &AnyObject, download: &WKDownload) {
            if let Some(wry) = self.navigation() {
                let _: () = unsafe { msg_send![&*wry, webView: webview, navigationResponse: response, didBecomeDownload: download] };
            }
            self.take_download(download, plain_response(response));
        }

        #[unsafe(method(webView:navigationAction:didBecomeDownload:))]
        fn action_became_download(&self, webview: &AnyObject, action: &AnyObject, download: &WKDownload) {
            if let Some(wry) = self.navigation() {
                let _: () = unsafe { msg_send![&*wry, webView: webview, navigationAction: action, didBecomeDownload: download] };
            }
            self.take_download(download, false);
        }

        #[unsafe(method(download:decideDestinationUsingResponse:suggestedFilename:completionHandler:))]
        fn decide_destination(
            &self,
            download: &WKDownload,
            response: &AnyObject,
            name: &NSString,
            decide: &block2::DynBlock<dyn Fn(*const NSURL)>,
        ) {
            let wry = self.ivars().download.borrow().clone();
            let (Some(wry), Some(folder)) = (wry, super::downloads_folder()) else { return decide.call((std::ptr::null(),)) };
            let (download, response, name, decide) = (download.retain(), response.retain(), name.retain(), decide.copy());
            let downloads = self.ivars().downloads.clone();
            downloads.asking(&download, &folder, &name.to_string());
            may_save_in(folder.clone(), move |refused| match refused {
                _ if !downloads.answered(&download) => decide.call((std::ptr::null(),)),
                None => {
                    *downloads.checked.borrow_mut() = Some(folder);
                    let _: () = unsafe {
                        msg_send![&*wry, download: &*download, decideDestinationUsingResponse: &*response, suggestedFilename: &*name, completionHandler: &*decide]
                    };
                    downloads.checked.borrow_mut().take();
                }
                Some(failure) => {
                    downloads.refused(&download, failure);
                    decide.call((std::ptr::null(),));
                }
            });
        }

        #[unsafe(method(downloadDidFinish:))]
        fn download_finished(&self, download: &WKDownload) {
            let _kept = Retained::autorelease_ptr(self.retain());
            if self.ivars().downloads.ends_here(download) {
                return self.ivars().downloads.resumed_ended(download, true);
            }
            let wry = self.ivars().download.borrow().clone();
            if let Some(wry) = wry {
                let _: () = unsafe { msg_send![&*wry, downloadDidFinish: download] };
            }
        }

        #[unsafe(method(download:didFailWithError:resumeData:))]
        fn download_failed(&self, download: &WKDownload, error: &NSError, data: Option<&NSData>) {
            let _kept = Retained::autorelease_ptr(self.retain());
            let downloads = &self.ivars().downloads;
            let ours = downloads.ends_here(download);
            downloads.ended_early(download, error, data);
            if ours {
                return downloads.resumed_ended(download, false);
            }
            let wry = self.ivars().download.borrow().clone();
            if let Some(wry) = wry {
                let none = NSData::new();
                let data: &NSData = data.unwrap_or(&*none);
                let _: () = unsafe { msg_send![&*wry, download: download, didFailWithError: error, resumeData: data] };
            }
        }

        #[unsafe(method(webView:decidePolicyForNavigationAction:decisionHandler:))]
        fn decide_navigation(&self, webview: &AnyObject, action: &AnyObject, decide: &block2::DynBlock<dyn Fn(isize)>) {
            let behind = &self.ivars().behind;
            if let Some(url) = behind_link(action, &*behind.log) {
                if behind.pressed.take() {
                    if super::judging(super::Followed::Behind, || (behind.navigate)(url.clone())) {
                        (behind.open)(url);
                    }
                    return decide.call((WK_NAVIGATION_ACTION_POLICY_CANCEL,));
                }
                crate::testlog::event!("behind-unpressed", { "url": url.as_str() });
            }
            let followed = if followed_in_page(action) { super::Followed::Here } else { super::Followed::No };
            super::judging(followed, || {
                match self.navigation_answering(sel!(webView:decidePolicyForNavigationAction:decisionHandler:)) {
                    Some(wry) => {
                        let _: () = unsafe { msg_send![&*wry, webView: webview, decidePolicyForNavigationAction: action, decisionHandler: decide] };
                    }
                    None => {
                        let allowed = action_url(action).is_some_and(|url| (behind.navigate)(url));
                        let policy = if allowed { WK_NAVIGATION_ACTION_POLICY_ALLOW } else { WK_NAVIGATION_ACTION_POLICY_CANCEL };
                        decide.call((policy,));
                    }
                }
            })
        }

        #[unsafe(method(webViewDidClose:))]
        fn web_view_did_close(&self, _webview: &AnyObject) {
            if let Some(on) = &*self.ivars().on_close.borrow() {
                on();
            }
        }

        #[unsafe(method(webView:runJavaScriptAlertPanelWithMessage:initiatedByFrame:completionHandler:))]
        fn alert_panel(&self, webview: &WKWebView, message: &NSString, frame: &AnyObject, done: &block2::DynBlock<dyn Fn()>) {
            ask(webview, Asked::new(frame_host(frame), message, Vec::new(), Reply::Alert(done.copy())));
        }

        #[unsafe(method(webView:runJavaScriptConfirmPanelWithMessage:initiatedByFrame:completionHandler:))]
        fn confirm_panel(
            &self,
            webview: &WKWebView,
            message: &NSString,
            frame: &AnyObject,
            done: &block2::DynBlock<dyn Fn(objc2::runtime::Bool)>,
        ) {
            ask(webview, Asked::new(frame_host(frame), message, Vec::new(), Reply::Confirm(done.copy())));
        }

        #[unsafe(method(webView:runJavaScriptTextInputPanelWithPrompt:defaultText:initiatedByFrame:completionHandler:))]
        fn text_input_panel(
            &self,
            webview: &WKWebView,
            prompt: &NSString,
            default_text: Option<&NSString>,
            frame: &AnyObject,
            done: &block2::DynBlock<dyn Fn(*mut NSString)>,
        ) {
            let text = default_text.map_or_else(NSString::new, capped);
            let fields = vec![FieldSpec { secure: false, text, placeholder: None }];
            ask(webview, Asked::new(frame_host(frame), prompt, fields, Reply::Prompt(done.copy())));
        }

        #[unsafe(method(webView:didReceiveAuthenticationChallenge:completionHandler:))]
        fn authentication_challenge(
            &self,
            webview: &WKWebView,
            challenge: &NSURLAuthenticationChallenge,
            done: &block2::DynBlock<dyn Fn(NSURLSessionAuthChallengeDisposition, *mut NSURLCredential)>,
        ) {
            if !is_sign_in(challenge) {
                return done.call((NSURLSessionAuthChallengeDisposition::PerformDefaultHandling, std::ptr::null_mut()));
            }
            let key = sign_in_key(webview, self.ivars().keeps_site_data, challenge);
            if let Some((typed, credential)) = answer_typed(challenge, &self.ivars().nav) {
                key.keep(&credential);
                done.call((NSURLSessionAuthChallengeDisposition::UseCredential, Retained::as_ptr(&credential) as *mut NSURLCredential));
                return (self.ivars().sent)(typed.site(), typed.name_shown());
            }
            if let Some(kept) = key.answer_from_kept(challenge) {
                return done.call((NSURLSessionAuthChallengeDisposition::UseCredential, Retained::as_ptr(&kept) as *mut NSURLCredential));
            }
            let realm = key.space.realm().unwrap_or_default();
            let name = challenge.proposedCredential().and_then(|c| c.user()).unwrap_or_else(NSString::new);
            let fields = vec![
                FieldSpec { secure: false, text: name, placeholder: Some(ns_string!("Name")) },
                FieldSpec { secure: true, text: NSString::new(), placeholder: Some(ns_string!("Password")) },
            ];
            let host = Some(key.space.host());
            ask(webview, Asked::new(host, &realm, fields, Reply::SignIn(done.copy(), key)));
        }

        #[unsafe(method(webView:didStartProvisionalNavigation:))]
        fn navigation_started(&self, webview: &WKWebView, navigation: Option<&AnyObject>) {
            log_load(webview, "started", None);
            end_dialogs_of(webview, Gone::Page);
            if let Some(wry) = self.navigation_answering(sel!(webView:didStartProvisionalNavigation:)) {
                let _: () = unsafe { msg_send![&*wry, webView: webview, didStartProvisionalNavigation: navigation] };
            }
        }

        #[unsafe(method(webView:didFailProvisionalNavigation:withError:))]
        fn provisional_failed(&self, webview: &WKWebView, navigation: Option<&AnyObject>, error: &NSError) {
            log_load(webview, "provisional-failed", Some(error));
            end_dialogs_of(webview, Gone::Load);
            self.report_failure(error, true);
            if let Some(wry) = self.navigation_answering(sel!(webView:didFailProvisionalNavigation:withError:)) {
                let _: () = unsafe { msg_send![&*wry, webView: webview, didFailProvisionalNavigation: navigation, withError: error] };
            }
        }

        #[unsafe(method(webView:didCommitNavigation:))]
        fn navigation_committed(&self, webview: &WKWebView, navigation: Option<&AnyObject>) {
            self.ivars().behind.pressed.clear();
            end_dialogs_of(webview, Gone::Page);
            if let Some(wry) = self.navigation_answering(sel!(webView:didCommitNavigation:)) {
                let _: () = unsafe { msg_send![&*wry, webView: webview, didCommitNavigation: navigation] };
            }
        }

        #[unsafe(method(webView:didFailNavigation:withError:))]
        fn navigation_failed(&self, webview: &WKWebView, navigation: Option<&AnyObject>, error: &NSError) {
            log_load(webview, "failed", Some(error));
            end_dialogs_of(webview, Gone::Load);
            self.report_failure(error, false);
            if let Some(wry) = self.navigation_answering(sel!(webView:didFailNavigation:withError:)) {
                let _: () = unsafe { msg_send![&*wry, webView: webview, didFailNavigation: navigation, withError: error] };
            }
        }

        #[unsafe(method(webViewWebContentProcessDidTerminate:))]
        fn process_ended(&self, webview: &WKWebView) {
            end_dialogs_of(webview, Gone::Page);
            self.ivars().nav.borrow_mut().ended();
            if let Some(wry) = self.navigation_answering(sel!(webViewWebContentProcessDidTerminate:)) {
                let _: () = unsafe { msg_send![&*wry, webViewWebContentProcessDidTerminate: webview] };
            }
        }

        #[unsafe(method_id(webView:createWebViewWithConfiguration:forNavigationAction:windowFeatures:))]
        fn create_web_view(
            &self,
            webview: &WKWebView,
            configuration: &AnyObject,
            action: &AnyObject,
            features: &AnyObject,
        ) -> Option<Retained<AnyObject>> {
            let wry = self.ui();
            let marked = self.ivars().download_next.replace(false);
            let kind: isize = unsafe { msg_send![action, navigationType] };
            if marked && kind == WK_NAVIGATION_TYPE_OTHER {
                self.download_instead(webview, action);
                None
            } else if let Some(wry) = wry {
                unsafe {
                    msg_send![&*wry, webView: webview, createWebViewWithConfiguration: configuration, forNavigationAction: action, windowFeatures: features]
                }
            } else {
                None
            }
        }

        #[unsafe(method(downloadFromMenu:))]
        fn download_from_menu(&self, item: Option<&AnyObject>) {
            if let Some(item) = item {
                self.download_with(item);
            }
        }

        #[unsafe(method(openAsTable:))]
        fn open_as_table(&self, _item: Option<&AnyObject>) {
            (self.ivars().as_table)();
        }

        #[unsafe(method(respondsToSelector:))]
        fn responds_to_selector(&self, selector: Sel) -> bool {
            let own: bool = unsafe { msg_send![super(self), respondsToSelector: selector] };
            own || self.inner_for(selector).is_some()
        }

        #[unsafe(method(forwardingTargetForSelector:))]
        fn forwarding_target_for_selector(&self, selector: Sel) -> *mut AnyObject {
            // Handed to the autorelease pool, so it stays good for the call
            // forwarded to it: the front holds wry's delegates only weakly.
            self.inner_for(selector).map_or(std::ptr::null_mut(), Retained::autorelease_ptr)
        }
    }

    unsafe impl NSObjectProtocol for FrontDelegate {}
);
```

`behind_link` is the address of a link the user opened in the background
(D166, D126), if the action is one: a link activated (`navigationType`
0, `WKNavigationTypeLinkActivated`) by a middle click, or a click or
Return with ⌘ (`modifierFlags`), as `ui::opens_behind` says. WebKit's
`buttonNumber` here is a mask of the buttons, not AppKit's event number
(`WebEventFactory::toNSButtonNumber`, as the review read it): 0 for none
(a key), 1 the left, 2 the right, 4 the middle. Each link's action is
logged (`log`) with the mask and the flags, so a Mac run shows what
WebKit gives. `action_url` is an action's address, and `mods_of` an
event's or an action's modifiers as the UI takes them. WebKit on macOS
has no public word for whether the user made the action, so the front
piece opens the link behind only after a press in the view that could
have made it (`Behind::pressed`, "Opened behind only after a press");
with none, the action goes on as any other. Middle clicks reach WebKit
through wry's view, which turns `otherMouseDown:` into `mouseDown:` for
the middle button (wry 0.57.1, `synthetic_mouse_events.rs`), so the mask
of 4 relies on WebKit taking the button from the event's own button
number, not from the method it came by (unchecked on a Mac). It reads
the action by its selectors, without the `WKNavigationAction` feature. A ⌘-click on a
link that names a new window comes here too, before WebKit asks the UI
delegate for a window (WebKit's order, unchecked on a Mac). Unchecked on a Mac
altogether: built only from Apple's documentation of the class.

```rust
const WK_NAVIGATION_TYPE_LINK_ACTIVATED: isize = 0;
const WK_NAVIGATION_ACTION_POLICY_CANCEL: isize = 0;
const WK_NAVIGATION_ACTION_POLICY_ALLOW: isize = 1;

fn behind_link(action: &AnyObject, log: &dyn Fn(i64, &str)) -> Option<String> {
    use objc2_app_kit::NSEventModifierFlags as F;
    let kind: isize = unsafe { msg_send![action, navigationType] };
    if kind != WK_NAVIGATION_TYPE_LINK_ACTIVATED {
        return None;
    }
    let number: isize = unsafe { msg_send![action, buttonNumber] };
    let flags: F = unsafe { msg_send![action, modifierFlags] };
    log(number as i64, &format!("{flags:?}"));
    let button = match number {
        0 => mako::ui::Button::Keyboard,
        1 => mako::ui::Button::Left,
        4 => mako::ui::Button::Middle,
        _ => mako::ui::Button::Other,
    };
    if !mako::ui::opens_behind(mako::ui::System::Mac, button, mods_of(flags)) {
        return None;
    }
    action_url(action)
}

fn mods_of(flags: objc2_app_kit::NSEventModifierFlags) -> mako::ui::Mods {
    use objc2_app_kit::NSEventModifierFlags as F;
    mako::ui::Mods {
        ctrl: flags.contains(F::Control),
        shift: flags.contains(F::Shift),
        alt: flags.contains(F::Option),
        command: flags.contains(F::Command),
    }
}

fn followed_in_page(action: &AnyObject) -> bool {
    let kind: isize = unsafe { msg_send![action, navigationType] };
    let frame: Option<Retained<AnyObject>> = unsafe { msg_send![action, targetFrame] };
    kind == WK_NAVIGATION_TYPE_LINK_ACTIVATED && frame.is_some_and(|f| unsafe { msg_send![&*f, isMainFrame] })
}

fn action_url(action: &AnyObject) -> Option<String> {
    let request: Option<Retained<AnyObject>> = unsafe { msg_send![action, request] };
    let url: Option<Retained<NSURL>> = request.and_then(|r| unsafe { msg_send![&*r, URL] });
    url.and_then(|u| u.absoluteString()).map(|s| s.to_string())
}
```

### In front of the Markdown viewer's navigations

`build_markdown` builds the Markdown viewer's view (`wrapper/mod.md`,
"The Markdown viewer") with wry's navigation handler as its judge, and
puts a smaller front piece, `MarkdownFront`, in front of wry's
navigation delegate only, so that a link the user opens behind there
(D166, D218) is told apart as on a content view: after a press in the
view that could have made it (`watch_presses`, "Opened behind only after
a press"), `behind_link` names it, and it is judged with the view's
judge told so (`Followed::Behind`) and cancelled. The judge
(`follow_markdown`) sends what it opens itself, so `open` does nothing.
Every other action is passed on to wry's delegate, around which the
judge is told whether it is a link activated in the main frame, as
`FrontDelegate` does; were wry's gone, it is judged here and cancelled
unless allowed. Every other call goes to wry's
(`forwardingTargetForSelector:`), but the web content process ending
(`webViewWebContentProcessDidTerminate:`), which is told to `ended` too
(W5: it ends a split preview's render, `wrapper/mod.md`, `Rendered`), and
then passed on. The view has no downloads, dialogs or window of its own
to answer for, so nothing else of `FrontDelegate` is needed.

It is held as `FrontDelegate` is ("Who holds it", above): weakly by the
view, and by wry's navigation delegate through a tie (`MarkdownTie`),
which takes it off the view when wry's delegate goes. Unchecked: not
yet built or run on macOS.

```rust
pub fn build_markdown(
    container: &Container,
    builder: WebViewBuilder,
    navigate: impl Fn(String) -> bool + 'static,
    on_link: impl Fn(i64, &str) + 'static,
    ended: impl Fn() + 'static,
) -> wry::Result<WebView> {
    let navigate: Rc<dyn Fn(String) -> bool> = Rc::new(navigate);
    let wry_judges = navigate.clone();
    let view = container.build(builder.with_navigation_handler(move |url| wry_judges(url)))?;
    let pressed = Rc::new(mako::ui::PressSeen::default());
    watch_presses(&view, pressed.clone());
    let behind = Behind { navigate, open: Box::new(|_| {}), log: Box::new(on_link), pressed };
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let navigation: Option<Retained<AnyObject>> = unsafe { msg_send![&*webview, navigationDelegate] };
    let Some(navigation) = navigation else { return Ok(view) };
    let ivars = MarkdownFrontIvars { navigation: objc2::rc::Weak::from_retained(&navigation), behind, ended: Box::new(ended) };
    let front = MarkdownFront::alloc().set_ivars(ivars);
    let front: Retained<MarkdownFront> = unsafe { msg_send![super(front), init] };
    unsafe {
        let _: () = msg_send![&*webview, setNavigationDelegate: &*front];
    }
    let tie = MarkdownTied::alloc().set_ivars(MarkdownTie { front, view: webview });
    let tie: Retained<MarkdownTied> = unsafe { msg_send![super(tie), init] };
    hold(&*navigation, &MARKDOWN_TIE_KEY, &*tie);
    Ok(view)
}

struct MarkdownFrontIvars {
    navigation: objc2::rc::Weak<AnyObject>,
    behind: Behind,
    ended: Box<dyn Fn()>,
}

define_class!(
    #[unsafe(super(NSObject))]
    #[name = "MakoMarkdownFront"]
    #[ivars = MarkdownFrontIvars]
    struct MarkdownFront;

    impl MarkdownFront {
        #[unsafe(method(webView:decidePolicyForNavigationAction:decisionHandler:))]
        fn decide_navigation(&self, webview: &AnyObject, action: &AnyObject, decide: &block2::DynBlock<dyn Fn(isize)>) {
            let behind = &self.ivars().behind;
            if let Some(url) = behind_link(action, &*behind.log) {
                if behind.pressed.take() {
                    super::judging(super::Followed::Behind, || (behind.navigate)(url));
                    return decide.call((WK_NAVIGATION_ACTION_POLICY_CANCEL,));
                }
                crate::testlog::event!("behind-unpressed", { "url": url.as_str() });
            }
            let followed = if followed_in_page(action) { super::Followed::Here } else { super::Followed::No };
            let selector = sel!(webView:decidePolicyForNavigationAction:decisionHandler:);
            super::judging(followed, || match self.navigation_answering(selector) {
                Some(wry) => {
                    let _: () = unsafe { msg_send![&*wry, webView: webview, decidePolicyForNavigationAction: action, decisionHandler: decide] };
                }
                None => {
                    let allowed = action_url(action).is_some_and(|url| (behind.navigate)(url));
                    let policy = if allowed { WK_NAVIGATION_ACTION_POLICY_ALLOW } else { WK_NAVIGATION_ACTION_POLICY_CANCEL };
                    decide.call((policy,));
                }
            })
        }

        #[unsafe(method(webViewWebContentProcessDidTerminate:))]
        fn process_ended(&self, webview: &AnyObject) {
            (self.ivars().ended)();
            if let Some(wry) = self.navigation_answering(sel!(webViewWebContentProcessDidTerminate:)) {
                let _: () = unsafe { msg_send![&*wry, webViewWebContentProcessDidTerminate: webview] };
            }
        }

        #[unsafe(method(respondsToSelector:))]
        fn responds_to_selector(&self, selector: Sel) -> bool {
            let own: bool = unsafe { msg_send![super(self), respondsToSelector: selector] };
            own || self.navigation_answering(selector).is_some()
        }

        #[unsafe(method(forwardingTargetForSelector:))]
        fn forwarding_target_for_selector(&self, selector: Sel) -> *mut AnyObject {
            // Handed to the autorelease pool, so it stays good for the call
            // forwarded to it: the front holds wry's delegate only weakly.
            self.navigation_answering(selector).map_or(std::ptr::null_mut(), Retained::autorelease_ptr)
        }
    }

    unsafe impl NSObjectProtocol for MarkdownFront {}
);

impl MarkdownFront {
    fn navigation_answering(&self, selector: Sel) -> Option<Retained<AnyObject>> {
        self.ivars().navigation.load().filter(|n| unsafe { msg_send![&**n, respondsToSelector: selector] })
    }
}

struct MarkdownTie {
    #[allow(dead_code)]
    front: Retained<MarkdownFront>,
    view: Retained<WKWebView>,
}

impl Drop for MarkdownTie {
    fn drop(&mut self) {
        unsafe {
            let _: () = msg_send![&*self.view, setNavigationDelegate: std::ptr::null::<AnyObject>()];
        }
    }
}

define_class!(
    #[unsafe(super(NSObject))]
    #[name = "MakoMarkdownTie"]
    #[ivars = MarkdownTie]
    struct MarkdownTied;
);

static MARKDOWN_TIE_KEY: [u8; 1] = [0];
```

### What the engine says of a page's loads

For the manual check (T13 found a page on macOS still loading, and
ignoring link clicks, after a link became a download; its cause is not
yet known): in a test-hooks build with a test log, the three load calls
the front piece hears are logged as `engine-load`, with the call, the
error's domain and code for a failure (a navigation that became a
download fails with WebKit's "frame load interrupted", 102), and whether
the view says it is loading as the call comes. Nothing is logged
otherwise (`testlog`).

```rust
fn log_load(webview: &WKWebView, call: &str, error: Option<&NSError>) {
    let domain = error.map(|e| e.domain().to_string());
    let code = error.map(|e| e.code());
    let loading = unsafe { webview.isLoading() };
    crate::testlog::event!("engine-load", { "call": call, "domain": domain, "code": code, "loading": loading });
}
```

`report_failure` tells `on_failed` of a main-frame load that failed, as
Linux's `load-failed` does (`LoadFailed`, `wrapper/mod.md`; D174): the
address that failed, the error's domain, code and message as WebKit gave
them (`NSError`'s `domain`, `code` and `localizedDescription`), and
whether it failed before the commit. The address is the one the error
names, under `NSURLErrorFailingURLErrorKey` in its `userInfo`, which
WebKit fills from the failing request for the errors it makes (the
content blocker's among them) and the URL loading system for its own;
the older string key (`NSErrorFailingURLStringKey`, the same key's text
under its deprecated name) is read if that is missing. Whether the error
carries the server's trust that failed, under
`NSURLErrorFailingURLPeerTrustErrorKey` (a `SecTrust`, only looked for,
never read), is passed on as `peer_trust`: with -1200 it is what tells a
refused certificate from another TLS failure (F10, `ui.md`'s `failure`).
Seen on a Mac (2026-11-23, M5's F10): self-signed, expired and
wrong-host certificates each came as -1200 with the key, and showed the
bad-certificate page. The view's own
`URL` isn't: by the time of a provisional failure it is the old page's
again (M5's Mac session, step 187: the field went back). With neither,
the address is empty, and `wrapper/mod.md` then shows no error page.
Unchecked on a Mac: that the key is filled for a content blocker's
failure (WebKit's `ResourceError` conversion adds it whenever the error
has a URL).

```rust
impl FrontDelegate {
    fn report_failure(&self, error: &NSError, before_commit: bool) {
        let info = error.userInfo();
        let key = unsafe { objc2_foundation::NSURLErrorFailingURLErrorKey };
        let url = info
            .objectForKey(key)
            .and_then(|u| u.downcast::<NSURL>().ok())
            .and_then(|u| u.absoluteString())
            .or_else(|| info.objectForKey(ns_string!("NSErrorFailingURLStringKey")).and_then(|u| u.downcast::<NSString>().ok()))
            .map(|u| u.to_string())
            .unwrap_or_default();
        (self.ivars().on_failed)(super::LoadFailed {
            url,
            domain: error.domain().to_string(),
            code: error.code() as i64,
            message: error.localizedDescription().to_string(),
            peer_trust: info.objectForKey(unsafe { objc2_foundation::NSURLErrorFailingURLPeerTrustErrorKey }).is_some(),
            before_commit,
        });
    }
}
```

## Downloading from the link menu

The right-click menu is WebKit's own (D142), but on macOS three of its
items do nothing by themselves: "Download Linked File", "Download Image",
and the item that downloads a video or audio element (WebKit's Download
Media).
WebKit starts that download itself and tells the app of it only
through a private navigation-delegate call, which nobody answers here, so
WebKit cancels it. The browser uses no private Apple call. So, as the
Human decided (2026-11-18, option E), and as iCab does
(<https://icab.de/blog/?p=119>), the three items stay where WebKit puts
them, with WebKit's titles, but do the browser's work, with public calls
only:

1. As the menu opens, each Download item is pointed at the front piece's
   own action (`take_download_items`).
2. When it is chosen, the view is marked, "the next new window asked for
   is a download", and the item's partner, WebKit's "Open Link in New
   Window", "Open Image in New Window" or its Open Media in New Window,
   is made to do its own action (`download_with`). WebKit then
   asks the UI delegate for a new window, with the link's, the image's or
   the media's request, as for any new page.
3. The front piece hears that request first. Marked, it clears the mark,
   judges the request as a navigation is judged (the request policy, D20),
   and, if it is allowed, asks the same view to download it with the public
   `startDownloadUsingRequest:completionHandler:` (macOS 11.3 and later;
   the browser needs 13), and answers WebKit with no window, so no row is
   made (`download_instead`). The download is then followed as any other.

Checked on a Mac by the manual check's step 100 (M5's session of
2026-11-21): Download Linked File and Download Image each downloaded,
with no new row, and a refused link downloaded nothing; so the partner's
action, done from our item's action after the menu has closed, still
makes WebKit ask for a new window (iCab does it so; WebKit's source shows
its menu items' target, `WKMenuTarget`, keeps the menu's owner after the
menu closes, which fits). Download Media is unchecked: the test pages
have no media.

A content view's front piece is made with the request policy's check
(`judge`), from `wrapper/mod.md`, where the policy is, which
`build_content` is given and hands to `front_delegates`.

**The hook.** The menu is heard with NSView's public
`willOpenMenu:withEvent:`, which AppKit sends the view a context menu
opens over. The view is wry's class, `WryWebView` (a WKWebView subclass
of wry's), which can't be subclassed or patched here; wry 0.57.1 doesn't
define the method. So it is added to wry's class with the public
Objective-C runtime (`class_addMethod`), once, when the first content
view is built. The class is the one that view answers to `class`: wry's
runtime name for it is made up by `objc2` (its module path and version),
and the view's runtime class may be one Key-Value Observing makes for it
(wry observes the view's title), which answers `class` with the class it
was made from. `class_addMethod` adds a method only to a class
that has none of its own by that name: one inherited from WKWebView is
overridden, but if a later wry defines the method itself, it is kept, and
the menu is left as WebKit made it (its Download items doing nothing
again), since replacing wry's own method could break what wry does with
it. Whether it was added is logged for the manual check
(`link-menu-hooked`). The added method takes the view, the selector, the
menu and the event, with the type encoding `v@:@@`, which is the method's
in NSView. The hook is on wry's class, so it runs for the browser's own
views too; they have no front piece, and their Download items are
removed. It is added as the first view of either kind is built (the
bar, at launch: `guard_drags`; a content view: `build_content`), before
the call returns and the view is shown, so every menu is hooked. That
`class` names wry's class was seen on a Mac (step 100: `link-menu-hooked`
said `"added": true`, and the items downloaded).

```rust
fn hook_link_menu(view: &WebView) {
    static HOOKED: std::sync::Once = std::sync::Once::new();
    HOOKED.call_once(|| {
        let class: &objc2::runtime::AnyClass = unsafe { msg_send![&*view.webview(), class] };
        let hook: unsafe extern "C-unwind" fn(&WKWebView, Sel, &AnyObject, *mut AnyObject) = link_menu_will_open;
        let added = unsafe {
            objc2::ffi::class_addMethod(
                (class as *const objc2::runtime::AnyClass).cast_mut(),
                sel!(willOpenMenu:withEvent:),
                std::mem::transmute::<unsafe extern "C-unwind" fn(&WKWebView, Sel, &AnyObject, *mut AnyObject), objc2::runtime::Imp>(hook),
                c"v@:@@".as_ptr(),
            )
        };
        crate::testlog::event!("link-menu-hooked", { "added": added.as_bool() });
    });
}
```

The added method first does what the view would have done without it:
WKWebView's own `willOpenMenu:withEvent:` (or NSView's, if WKWebView
inherits it), reached by sending the message to the view as an instance
of WKWebView (`super`). Then it takes the menu's Download items.

```rust
unsafe extern "C-unwind" fn link_menu_will_open(view: &WKWebView, _cmd: Sel, menu: &AnyObject, event: *mut AnyObject) {
    let _: () = unsafe { msg_send![super(view, objc2::class!(WKWebView)), willOpenMenu: menu, withEvent: event] };
    take_download_items(view, menu);
    match front_of(view) {
        None => drop_web_search(menu),
        Some(front) => add_open_as_table(view, menu, &front),
    }
}
```

**Open as Table.** Over a content view whose address is a local JSON
file's (`grid::is_json`, from WKWebView's own `URL`), the menu gets
Open as Table at its end, after a line (W6), as on Linux: an
`NSMenuItem` whose target is the view's front piece and whose action,
`openAsTable:`, does what `build_content` was given (`as_table`, which
sends `ViewEvent::OpenAsTable`), and main shows the page in the grid. A
menu item holds its target weakly; the front piece lives as long as the
view is wry's (above). Unchecked: not yet built or run on macOS.

```rust
fn add_open_as_table(view: &WKWebView, menu: &AnyObject, front: &FrontDelegate) {
    let url = unsafe { view.URL() }.and_then(|url| url.absoluteString()).map(|s| s.to_string());
    if !url.is_some_and(|url| mako::grid::is_json(&url)) {
        return;
    }
    unsafe {
        let line: Retained<AnyObject> = msg_send![objc2::class!(NSMenuItem), separatorItem];
        let _: () = msg_send![menu, addItem: &*line];
        let item: Retained<AnyObject> = msg_send![objc2::class!(NSMenuItem), new];
        let _: () = msg_send![&*item, setTitle: &*NSString::from_str("Open as Table")];
        let _: () = msg_send![&*item, setTarget: front];
        let _: () = msg_send![&*item, setAction: sel!(openAsTable:)];
        let _: () = msg_send![menu, addItem: &*item];
    }
}
```

**The items.** WebKit names its menu items with `identifier` strings, which
are labels, not calls: undocumented, but iCab has relied on them. Each
Download item is paired with the item that opens the same thing in a new
window, whose request it borrows; the three pairs are one table, and every
pair is treated alike. The strings are iCab's. WebKit's source
(`WebContextMenuProxyMac.mm`) maps each of the six menu actions to a
constant of the same name with a leading underscore
(`_WKMenuItemIdentifierDownloadLinkedFile`, ...), and the one definition
seen (in WebKit bug 151272's patch) is that name without the underscore,
`@"WKMenuItemIdentifierDownloadLinkedFile"`; the other five strings are
taken to follow it. On a Mac (step 100) the link's and the image's pairs
worked, so their four strings are right; the media pair's are unchecked.

```rust
const LINK_MENU_DOWNLOADS: [(&str, &str); 3] = [
    ("WKMenuItemIdentifierDownloadLinkedFile", "WKMenuItemIdentifierOpenLinkInNewWindow"),
    ("WKMenuItemIdentifierDownloadImage", "WKMenuItemIdentifierOpenImageInNewWindow"),
    ("WKMenuItemIdentifierDownloadMedia", "WKMenuItemIdentifierOpenMediaInNewWindow"),
];
```

`take_download_items` points each Download item in the menu at the front
piece's `downloadFromMenu:`, keeping its title and place, and gives it its
partner (`representedObject`, which holds it). A menu never shows an item
that does nothing: a Download item whose partner isn't there, or in a view
with no front piece, is removed. A menu with neither is left alone. WebKit
makes the items afresh for every menu, so nothing is undone afterwards.

The mark is set only when the item is chosen, never as the menu opens, so
a menu closed without a choice leaves no mark, and nothing is done to the
mark when a menu opens or closes (no `didCloseMenu:withEvent:`). iCab clears its mark when the menu
closes, but only after a delay, since AppKit's order of the menu closing
and the chosen item's action, and WebKit's later request for the window,
isn't documented; clearing it at once could clear it before the request
comes, and the browser has no timers (D57).

The front piece is the items' target: a menu item holds its target
weakly, and wry's navigation delegate holds the front piece, which so
lives as long as the view is wry's, and the menu can be used.

```rust
fn take_download_items(view: &WKWebView, menu: &AnyObject) {
    let front = front_of(view);
    for (download, partner) in LINK_MENU_DOWNLOADS {
        let Some(item) = item_with(menu, download) else { continue };
        match (front.as_deref(), item_with(menu, partner)) {
            (Some(front), Some(partner)) => unsafe {
                let _: () = msg_send![&*item, setTarget: front];
                let _: () = msg_send![&*item, setAction: sel!(downloadFromMenu:)];
                let _: () = msg_send![&*item, setRepresentedObject: &*partner];
            },
            _ => unsafe {
                let _: () = msg_send![menu, removeItem: &*item];
            },
        }
    }
}
```

**No web search from the browser's own views.** Over selected text, and
in a text field such as the bar's address field, WebKit's menu has
"Search with …" (the system's search engine, by a macOS service), with
macOS's own Look Up, Translate, Writing Tools, Services and Share. Mako
has no web search from the field (D180's settings: "searching from the
field (Mako doesn't search)"), so in the browser's own views that one
item is removed as the menu opens (`drop_web_search`), and logged
(`menu-search-removed`, with whether it was there) for the manual
check. The item is found by its `identifier`, a label WebKit gives its
items, not a public constant: undocumented, matched as the Download
items' are above (D160's option E, iCab's way), taken to be
`WKMenuItemIdentifierSearchWeb`, the name of WebKit's private
`_WKMenuItemIdentifierSearchWeb` without the underscore. Were the label
to differ or change, nothing is removed and the menu is WebKit's, as
before. It is removed in all of the browser's own views (any view with
no front piece: the bar, the pane, the popup, the find bar, the
Settings window's page, a launcher), not only the bar's: none of them is a page
of the web, and Mako searches the web from none of its own interface,
so the item would be the same offer, out of place, wherever its text
can be selected; the field is only the place it was seen. The system's own items stay, as in Safari's field (Familiarity),
and so does Writing Tools. In a web page the item stays, as WebKit
gives it: it searches with the system's search engine in the user's
default browser, as the system's other services do. Unchecked on a Mac:
that the label is WebKit's (if it isn't, the log says `false` and the
item stays, as before).

```rust
fn drop_web_search(menu: &AnyObject) {
    let item = item_with(menu, "WKMenuItemIdentifierSearchWeb");
    crate::testlog::event!("menu-search-removed", { "found": item.is_some() });
    if let Some(item) = item {
        let _: () = unsafe { msg_send![menu, removeItem: &*item] };
    }
}
```

`item_with` is the menu's item with that identifier, if it has one. The
items are at the menu's top level in WebKit's menus, so submenus aren't
searched.

```rust
fn item_with(menu: &AnyObject, identifier: &str) -> Option<Retained<AnyObject>> {
    let count: isize = unsafe { msg_send![menu, numberOfItems] };
    (0..count).find_map(|i| {
        let item: Option<Retained<AnyObject>> = unsafe { msg_send![menu, itemAtIndex: i] };
        let item = item?;
        let id: Option<Retained<NSString>> = unsafe { msg_send![&*item, identifier] };
        id.is_some_and(|id| id.to_string() == identifier).then_some(item)
    })
}
```

**The choice.** `download_with` is the Download item's action: it marks
the view, then sends the partner item's own action to the partner's own
target, from the partner, through the application (`sendAction:to:from:`,
which also finds a target if the item names none), as AppKit would had the
user chosen the partner. If the partner has no action, or nothing takes
it, the mark is cleared and nothing happens. WebKit asks for the window
later, from the page's process; whatever new window is asked for next in
this view is taken for it. Unchecked on a Mac: that a page can't ask for a
window of its own between the two (one needs the user's click, D20); and
that WebKit always asks: were it not to, the mark would stay until the
next new window asked for in this view, which, if it is of type "other"
(below), would become a download, judged as any.

```rust
impl FrontDelegate {
    fn download_with(&self, item: &AnyObject) {
        let partner: Option<Retained<AnyObject>> = unsafe { msg_send![item, representedObject] };
        let Some(partner) = partner else { return };
        let action: Option<Sel> = unsafe { msg_send![&*partner, action] };
        let Some(action) = action else { return };
        let target: Option<Retained<AnyObject>> = unsafe { msg_send![&*partner, target] };
        let app: Retained<AnyObject> = unsafe { msg_send![objc2::class!(NSApplication), sharedApplication] };
        self.ivars().download_next.set(true);
        let sent: bool = unsafe { msg_send![&*app, sendAction: action, to: target.as_deref(), from: &*partner] };
        if !sent {
            self.ivars().download_next.set(false);
        }
    }
}
```

**The download.** `download_instead` first judges the new window's
request with the request policy, as every navigation is judged (D20), by
the check the front piece was made with (`wrapper/mod.md`'s `allowed`,
which a clicked link's navigation passes through `judge`), so the menu is
no way around it: a refused one isn't downloaded, and the bar says why, as
for a refused click. An allowed one is downloaded
in the view that asked, with WebKit's public `startDownloadUsingRequest:`,
so the download is the page's request, made with the page's own
configuration (its site-data store, its content rules: D154's blocking
and the local-network guard, as for any request from that page; unchecked
on a Mac that WebKit applies content rules to a download started this way).
WebKit hands the new `WKDownload` to the block, before it asks the
download anything, and the download is then given to the front piece
exactly as one that a navigation's action became
(`webView:navigationAction:didBecomeDownload:`, above): wry's navigation
delegate gives it wry's download delegate, which names it and saves it in
the Downloads folder by the same rules as every download
(`download_hooks`, `in_downloads_folder`), and the front piece follows it
(`take_download`), listed, with its progress, pause, resume and cancel. wry
0.57.1's navigation delegate looks only at the download, not at the view
or the action. Its request is its original request, so wry's hooks, which
name a download by that address, know it. Like any download from a
navigation's action, it has no response yet, so it counts as not plain.
Only the request is judged: as for a download a navigation became, a
redirect during the download isn't (wry answers no download redirect).

A new window is taken as the menu's download only when it is both marked
and of WebKit's navigation type "other" (`WKNavigationTypeOther`, -1),
the type a request made by a menu item carries; a link the user clicks
carries "link activated". So if a mark were ever left behind (WebKit
not asking for the window after all), a clicked `target=_blank` link
still opens as a new row: the mark is cleared and the request goes on as
a pop-up. A page's own `window.open` is also "other", so a page racing
the menu, or a page's next `window.open` after a mark left behind, could
have its request taken as the download (it is judged first, as above).
That the menu's request carries "other" was seen on a Mac (step 100: the
Download items downloaded, which they do only for "other").

```rust
const WK_NAVIGATION_TYPE_OTHER: isize = -1;

impl FrontDelegate {
    fn download_instead(&self, webview: &WKWebView, action: &AnyObject) {
        let request: Option<Retained<objc2_foundation::NSURLRequest>> = unsafe { msg_send![action, request] };
        let Some(request) = request else { return };
        let url = request.URL().and_then(|u| u.absoluteString()).map(|s| s.to_string()).unwrap_or_default();
        if !(self.ivars().judge)(url) {
            return;
        }
        let (me, view, action) = (self.retain(), webview.retain(), action.retain());
        let started = RcBlock::new(move |download: NonNull<WKDownload>| {
            let download = unsafe { download.as_ref() };
            let _: () = unsafe { msg_send![&*me, webView: &*view, navigationAction: &*action, didBecomeDownload: download] };
        });
        unsafe { webview.startDownloadUsingRequest_completionHandler(&request, &started) };
    }
}
```

## Dialogs

D152: on macOS WebKit leaves a page's `alert`, `confirm` and `prompt`, and
the HTTP sign-in box (a Basic, Digest or NTLM challenge), to the app, and wry
draws none of them (B49). So the front piece (under "In front of wry's
delegates") has them drawn inside the page's own view, as the browser
draws them on Linux too (`linux.md`, "Dialogs"; Q20): a panel of our
own (`DialogPanel`) is laid over the page's `WKWebView`, covering its area, with the page dimmed under it and the
dialog in the middle, made of AppKit's standard controls: a heading, the
page's words, a text field for a prompt, a name and a password field for
a sign-in, and OK and Cancel (an alert has OK only).

The panel belongs to its view, as a subview of it. A row that isn't shown
has its views moved off the window (`wrapper/mod.md`, D30), so its dialog
goes with it, unseen, and is seen when the row is shown again; the other
rows, and the other pages of its row, stay usable meanwhile. Nothing in the
panel is modal: WebKit's answer, its completion handler, is kept (a copy
of the block) until the user answers.

The heading is the host of the frame that asked (its security origin),
as Safari names the site; for a sign-in box, the host of the server that
asked. The address stays in the bar; the heading names only the host. A
page whose origin has no host (a `file:` page, `about:blank`) is named
"This page". The page's own words go below the heading, never in it.

```rust
fn dialog_title(host: Option<Retained<NSString>>) -> Retained<NSString> {
    host.filter(|h| h.length() > 0).unwrap_or_else(|| NSString::from_str("This page"))
}
```

`frame_host` is the host of a frame's security origin, through the
`WKFrameInfo` WebKit gives with each dialog.

```rust
fn frame_host(frame: &AnyObject) -> Option<Retained<NSString>> {
    let origin: Option<Retained<AnyObject>> = unsafe { msg_send![frame, securityOrigin] };
    origin.and_then(|o| unsafe { msg_send![&*o, host] })
}
```

### What is asked, and the answer

`Reply` is WebKit's completion handler for one dialog, of the type its
kind needs; or, for the browser's own question about unsaved edits
(`ask_unsaved`, below), what to call with its answer.

```rust
enum Reply {
    Alert(RcBlock<dyn Fn()>),
    Confirm(RcBlock<dyn Fn(objc2::runtime::Bool)>),
    Prompt(RcBlock<dyn Fn(*mut NSString)>),
    SignIn(RcBlock<dyn Fn(NSURLSessionAuthChallengeDisposition, *mut NSURLCredential)>, SignInKey),
    Unsaved(Box<dyn FnOnce(Unsaved)>),
}
```

`Pressed` is how a dialog was answered, as on Linux: OK (or Return),
Cancel (or Esc), or the third button only the question about unsaved
edits has (Discard).

```rust
#[derive(Clone, Copy, PartialEq)]
enum Pressed {
    Ok,
    Cancel,
    Other,
}
```

`give` calls it, once, with how it was answered and what was typed into
the dialog's fields (which count only for OK; anything else is a
cancel): an alert just goes on; a confirm answers whether OK was
pressed; a prompt answers its field, or `null` if cancelled; a sign-in
answers a credential made from its two fields; the question about
unsaved edits is answered Save As… for OK, Discard for the third button,
Cancel for Cancel.

A sign-in's name and password are kept in the browser's memory only,
never on disk (M5 T18; saving them is M6): a trusted one until quit, an
untrusted one as long as its view's store (the review's R1). The browser
keeps the credential for its protection space, and answers that space's
next challenge from it, in a view of the same trust (untrusted, on the
same store), before a box is shown (`SignInKey`, under "The sign-in
box"). The credential also has persistence
ForSession, so WebKit keeps a copy in the view's own site-data store, in
memory, and the page's own requests (its images, a reload) don't each
ask: WebKit's copy goes with the view (a trust flip, D154, or a row
reloaded), the browser's stays.

A cancelled sign-in is answered `RejectProtectionSpace`, so that the load
goes on without a credential and the server's own 401 page shows, as on
Linux (step 122 of `docs/manual-check.md`). Not
`CancelAuthenticationChallenge`: WebKit hands that to Foundation's
session, which then cancels the whole request (Apple's documentation of
`NSURLSessionAuthChallengeDisposition`), so the 401 page would not show.
WebKit maps `RejectProtectionSpace` to its own
`RejectProtectionSpaceAndContinue` (`AuthenticationChallengeDispositionCocoa.mm`).

```rust
const SIGN_IN_CANCELLED: NSURLSessionAuthChallengeDisposition = NSURLSessionAuthChallengeDisposition::RejectProtectionSpace;
```

```rust
impl Reply {
    fn give(self, pressed: Pressed, typed: Vec<Retained<NSString>>) {
        let typed = (pressed == Pressed::Ok).then_some(typed);
        match self {
            Reply::Alert(done) => done.call(()),
            Reply::Confirm(done) => done.call((objc2::runtime::Bool::new(typed.is_some()),)),
            Reply::Prompt(done) => {
                let text = typed.as_ref().and_then(|t| t.first());
                done.call((text.map_or(std::ptr::null_mut(), |t| Retained::as_ptr(t) as *mut NSString),));
            }
            Reply::SignIn(done, key) => match typed.as_deref() {
                Some([name, password]) => {
                    let credential = NSURLCredential::credentialWithUser_password_persistence(
                        name,
                        password,
                        NSURLCredentialPersistence::ForSession,
                    );
                    key.keep(&credential);
                    done.call((
                        NSURLSessionAuthChallengeDisposition::UseCredential,
                        Retained::as_ptr(&credential) as *mut NSURLCredential,
                    ));
                }
                _ => done.call((SIGN_IN_CANCELLED, std::ptr::null_mut())),
            },
            Reply::Unsaved(answered) => answered(match pressed {
                Pressed::Ok => Unsaved::SaveAs,
                Pressed::Other => Unsaved::Discard,
                Pressed::Cancel => Unsaved::Cancel,
            }),
        }
    }
}
```

`FieldSpec` is one text field a dialog asks for: whether it is secure
(showing dots for what is typed), what it holds to begin with, and its
placeholder.

```rust
struct FieldSpec {
    secure: bool,
    text: Retained<NSString>,
    placeholder: Option<&'static NSString>,
}
```

`Asked` is one dialog: its heading, its words, its fields, the titles of
its OK button and its third, if it has one (`other`: only the question
about unsaved edits does), and its reply until it is given. Every dialog
but an alert can be cancelled (`cancellable`). Its words are the page's message (or a sign-in's realm),
capped as WebKit hands them over (`capped`, below), so a huge one never
reaches AppKit's layout.

```rust
struct Asked {
    heading: Retained<NSString>,
    text: Retained<NSString>,
    fields: Vec<FieldSpec>,
    ok: &'static str,
    other: Option<&'static str>,
    reply: Option<Reply>,
}
```

```rust
impl Asked {
    fn new(host: Option<Retained<NSString>>, text: &NSString, fields: Vec<FieldSpec>, reply: Reply) -> Asked {
        Asked { heading: dialog_title(host), text: capped(text), fields, ok: "OK", other: None, reply: Some(reply) }
    }

    fn cancellable(&self) -> bool {
        !matches!(self.reply, Some(Reply::Alert(_)))
    }

    fn answer(mut self, pressed: Pressed, typed: Vec<Retained<NSString>>) {
        if let Some(reply) = self.reply.take() {
            reply.give(pressed, typed);
        }
    }
}
```

`capped` is a dialog's words (its message, a sign-in's realm, a prompt's
default text) cut by the one rule both systems follow, `ui::dialog_text`
(2,000 characters, then "…"; M5's Q34 and Q38). It hands that rule only
the start of the `NSString`: at most twice the cap plus two UTF-16 units,
which hold more characters than the cap whenever the text is longer than
that, so a huge text is never copied whole. The units are read as they
are (`getCharacters:range:`) and made a Rust string with
`String::from_utf16_lossy`, not through `UTF8String`, which may give
nothing for text that isn't valid Unicode, a lone surrogate
(`alert("\uD800")`), which a page can make: such a unit is shown as
U+FFFD instead. A surrogate pair parted at the end of the start read is
past the cut.

```rust
fn capped(text: &NSString) -> Retained<NSString> {
    let take = text.length().min(2 * (mako::ui::DIALOG_TEXT_MAX + 1));
    let mut units = vec![0u16; take];
    if let Some(buffer) = NonNull::new(units.as_mut_ptr()) {
        // SAFETY: `units` holds `take` units, the range's length, and
        // the range is inside the string (`take` <= its length).
        unsafe { text.getCharacters_range(buffer, objc2_foundation::NSRange::new(0, take)) };
    }
    NSString::from_str(&mako::ui::dialog_text(&String::from_utf16_lossy(&units)))
}
```

Every reply is given exactly once. `answer` gives it and takes it out, so
it can't be given again; and a dialog dropped unanswered gives it as
cancelled. That is how a dialog whose view goes away first (its row
closed, or every web page ended by a trust flip, D154) is answered: the
view's panel is its subview, so it goes when the view does, and with it
every dialog it holds, shown or queued. So is every dialog whose page or
load goes while its view stays (`end_dialogs`, below).

```rust
impl Drop for Asked {
    fn drop(&mut self) {
        if let Some(reply) = self.reply.take() {
            reply.give(Pressed::Cancel, Vec::new());
        }
    }
}
```

`ask` puts a dialog on its view's panel, making the panel if the view has
none showing. A view is an AppKit object of the main thread, so the
main thread's marker, which AppKit's calls need, is taken from it.

Then it says a dialog was asked, if `on_dialog` gave the view something
to call (`ASKED`).

```rust
fn ask(webview: &WKWebView, asked: Asked) {
    let panel = panel_of(webview).unwrap_or_else(|| DialogPanel::new(webview.mtm(), webview));
    panel.push(asked);
    let key = webview as *const WKWebView as usize;
    let on = ASKED.with(|a| {
        a.borrow().get(&key).filter(|(view, _)| view.load().is_some_and(|v| std::ptr::eq(&*v, webview))).map(|(_, on)| on.clone())
    });
    if let Some(on) = on {
        on();
    }
}
```

`on_dialog` gives a content view what to call each time its page asks a
dialog (`ask`), as Linux's does. What to call is kept by the view's
address with the view held weakly, so an entry left by a view that is
gone, whose address a later view may take, is never called for it; the
later view's own entry replaces it as that view is built. Entries are not
taken out when their view goes: one small entry per content view built
in the run. Unchecked on a Mac.

`Asking` is the map: what to call when a view's page asks a dialog, by
the view's address, with the view held weakly.

```rust
type Asking = std::collections::HashMap<usize, (objc2::rc::Weak<WKWebView>, Rc<dyn Fn()>)>;

thread_local! {
    static ASKED: RefCell<Asking> = RefCell::default();
}

pub fn on_dialog(view: &WebView, on: impl Fn() + 'static) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let key = &*webview as *const WKWebView as usize;
    let entry = (objc2::rc::Weak::from_retained(&webview), Rc::new(on) as Rc<dyn Fn()>);
    ASKED.with(|a| a.borrow_mut().insert(key, entry));
}
```

`panel_of` is a view's panel, if it has one: a panel is only ever a
subview of its own view.

```rust
fn panel_of(webview: &NSView) -> Option<Retained<DialogPanel>> {
    webview.subviews().iter().find_map(|v| v.downcast::<DialogPanel>().ok())
}
```

### The panel

The panel holds its view's dialogs in the order they were asked; the
first is shown, and the rest wait behind it (a page that asks again
before it is answered, or a sign-in box while a prompt shows), and the
page view's gesture recognizers it has turned off for as long as it is
over the page (`held`, below), and the page view's pointer tracking it
has taken off (`tracking`, below). `Shown` is the shown dialog's controls:
the box that holds them, and its fields, read when it is answered.

```rust
struct Shown {
    dialog: Retained<NSView>,
    fields: Vec<Retained<NSTextField>>,
}
```

```rust
struct PanelIvars {
    queue: RefCell<std::collections::VecDeque<Asked>>,
    shown: RefCell<Option<Shown>>,
    held: RefCell<Vec<Retained<NSGestureRecognizer>>>,
    tracking: RefCell<Vec<Retained<AnyObject>>>,
    shield: RefCell<Option<Over>>,
}
```

The panel is an `NSView` of our own, because it must draw the dimming and
the box, take the keys and swallow every other event:

- It draws the page dimmed (black at a third, so grey) and the box in the
  system's window background, framed by the system's separator colour,
  and a grey frame around the field that has the keyboard: greys only, in
  light and dark mode alike.
- Return answers OK and Esc answers Cancel. In a text field, the field's
  delegate (the panel) is asked for each command
  (`control:textView:doCommandBySelector:`): a new line is OK, and
  `cancelOperation:` (Esc) is Cancel; an alert or a confirm has no field,
  so the panel takes the keyboard itself (`acceptsFirstResponder`) and
  reads Return (and the keypad's Enter) and Esc by their key codes. Tab
  moves between the fields, in a ring (`nextKeyView`); a prompt's one
  field is its own next view, so Tab is expected to stay in it, inside
  the dialog (unchecked on a Mac: what AppKit's Tab does with a field
  that is its own next key view).
- Every other event the panel or its fields don't use is swallowed: a
  view passes an event it doesn't handle on to its superview, which here
  is the page's view, and the page would see it. So the panel answers
  every key and pointer event with nothing: key presses and releases
  (`keyUp:`, which a field passes on: without it a page under a sign-in
  box could log each typed character from its `keyup` events), modifier
  keys (`flagsChanged:`), the pointer's presses, releases, drags and
  moves, the wheel, and the trackpad's gestures (magnify, smart magnify,
  swipe, rotate, pressure). A press in the dimmed area gives the dialog
  the keyboard if it hasn't got it, and leaves it in the field that has
  it if it has.
- Look Up (a force click or a three-finger tap, `quickLookWithEvent:`)
  is swallowed too, like the gestures. But a force click on a link or a
  word is acted on mostly by a gesture recognizer WebKit puts on the
  page's view (its immediate-action recognizer, `WebViewImpl.mm`), and a
  view's recognizers see every event hit in the view and in its
  subviews, the panel among them, before the panel does. So while the
  panel is over its page, the page view's recognizers are turned off
  (`hold_gestures`, when the panel is made and again at each press,
  since WebKit turns its recognizer off and on again to reset it), and
  those it turned off are turned back on when the panel goes
  (`release_gestures`). With no dialog, nothing changes.
- A drag ends wherever AppKit finds the frontmost view under the pointer
  that is registered for one of the drag's types. The panel, a subview of
  the page's view, was registered for the page's types, and in M5's Mac
  run a file dropped on it still reached the page, and opened there once
  the dialog was answered (D97 says it shouldn't): WKWebView finds the
  drag's destination itself (its `_hitTest:dragTypes:`, WebKit's source),
  so a view inside it isn't asked (likely; unchecked). So the drags are
  refused by a view of ours beside the page's view, laid over it in its
  superview (`DragShield`, `Over`, below), for as long as the panel is
  over the page: registered for every type the page's view is, it
  answers no operation as a drag enters and moves (the cursor shows no
  "+"), and no drop (`prepareForDragOperation:`). It lets presses, the
  wheel and the pointer through (`hitTest:` answers none), so they reach
  the panel as before. A drag that entered the page before the dialog
  came is then over the shield, and AppKit tells the page's view it has
  left (`draggingExited:`, which wry's handler passes on to WebKit,
  `watch_drop`), so WebKit isn't left in a drag (unchecked on a Mac). A
  drag entering the shield is logged (`drag-on-dialog-shield`), so the Mac
  run sees which path a drop took; the page's own drag handler keeps
  one that reaches the page's view all the same (`watch_drop`).
- WebKit follows the pointer over the page with a tracking area of its
  own (an `NSTrackingArea` on the page's view), whose events AppKit sends
  straight to the area's owner, not through the views over it, so the
  page saw the pointer move (`mousemove`) and changed the cursor while a
  dialog showed (B58; T13: mousemove went from 4 to 6 under a box). So
  while the panel is over its page, the page view's tracking areas that
  follow the pointer are taken off it (`hold_tracking`, with the
  gestures), and those it took off are put back when the panel goes
  (`release_tracking`).
- OK and Cancel are buttons whose target is the panel.
- The dimming is drawn only within the panel's own bounds, never over
  all of the area AppKit asks to be drawn (`drawRect:`'s rectangle): since
  macOS 14 a view doesn't clip its drawing to its bounds by default
  (`clipsToBounds`), and the rectangle can reach past them, so in M5's
  Mac run a dialog greyed the other page of a pair and, from a hidden
  row, the page shown (the two rectangles' intersection, `NSIntersectionRect`).

The field that has the keyboard changes with a press (`hitTest:` is
asked first for every press, and a field's own press moves the keyboard)
or a Tab (a field's `insertTab:` and `insertBacktab:` commands, which
AppKit then carries out), so both have the panel drawn again, and with
it the grey frame, once AppKit has handled them: every press, and every
command a field passes on to AppKit, Tab among them (drawing it again
after any other command changes nothing).

```rust
define_class!(
    #[unsafe(super(NSView))]
    #[name = "MakoDialogPanel"]
    #[ivars = PanelIvars]
    struct DialogPanel;

    impl DialogPanel {
        #[unsafe(method(drawRect:))]
        fn draw_rect(&self, dirty: NSRect) {
            NSColor::colorWithWhite_alpha(0.0, DIMMING).set();
            NSRectFillUsingOperation(objc2_foundation::NSIntersectionRect(dirty, self.bounds()), NSCompositingOperation::SourceOver);
            if let Some(shown) = &*self.ivars().shown.borrow() {
                let frame = shown.dialog.frame();
                NSColor::windowBackgroundColor().set();
                NSRectFill(frame);
                NSColor::separatorColor().set();
                NSFrameRect(frame);
                if let Some(field) = shown.fields.iter().find(|f| holds_focus(f)) {
                    let f = field.frame();
                    let around = NSRect::new(
                        NSPoint::new(frame.origin.x + f.origin.x - FOCUS_OUTSET, frame.origin.y + f.origin.y - FOCUS_OUTSET),
                        NSSize::new(f.size.width + 2.0 * FOCUS_OUTSET, f.size.height + 2.0 * FOCUS_OUTSET),
                    );
                    NSColor::secondaryLabelColor().set();
                    NSFrameRectWithWidth(around, FOCUS_WIDTH);
                }
            }
        }

        #[unsafe(method(hitTest:))]
        fn hit_test(&self, point: NSPoint) -> *mut NSView {
            self.hold_gestures();
            self.hold_tracking();
            self.setNeedsDisplay(true);
            unsafe { msg_send![super(self), hitTest: point] }
        }

        #[unsafe(method(resizeSubviewsWithOldSize:))]
        fn resize_subviews(&self, _old: NSSize) {
            self.centre();
        }

        #[unsafe(method(acceptsFirstResponder))]
        fn accepts_first_responder(&self) -> bool {
            true
        }

        #[unsafe(method(keyDown:))]
        fn key_down(&self, event: &NSEvent) {
            match event.keyCode() {
                KEY_RETURN | KEY_ENTER => self.answer(Pressed::Ok),
                KEY_ESCAPE => self.answer(Pressed::Cancel),
                _ => {}
            }
        }

        #[unsafe(method(control:textView:doCommandBySelector:))]
        fn field_command(&self, _control: &AnyObject, _text_view: &AnyObject, command: Sel) -> bool {
            if command == sel!(insertNewline:) {
                self.answer(Pressed::Ok);
                true
            } else if command == sel!(cancelOperation:) {
                self.answer(Pressed::Cancel);
                true
            } else {
                self.setNeedsDisplay(true);
                false
            }
        }

        #[unsafe(method(answerOK:))]
        fn answer_ok(&self, _sender: Option<&AnyObject>) {
            self.answer(Pressed::Ok);
        }

        #[unsafe(method(answerCancel:))]
        fn answer_cancel(&self, _sender: Option<&AnyObject>) {
            self.answer(Pressed::Cancel);
        }

        #[unsafe(method(answerOther:))]
        fn answer_other(&self, _sender: Option<&AnyObject>) {
            self.answer(Pressed::Other);
        }

        #[unsafe(method(mouseDown:))]
        fn mouse_down(&self, _event: &NSEvent) {
            self.take_focus();
        }

        #[unsafe(method(keyUp:))]
        fn key_up(&self, _event: &NSEvent) {}

        #[unsafe(method(flagsChanged:))]
        fn flags_changed(&self, _event: &NSEvent) {}

        #[unsafe(method(mouseUp:))]
        fn mouse_up(&self, _event: &NSEvent) {}

        #[unsafe(method(mouseDragged:))]
        fn mouse_dragged(&self, _event: &NSEvent) {}

        #[unsafe(method(mouseMoved:))]
        fn mouse_moved(&self, _event: &NSEvent) {}

        #[unsafe(method(rightMouseDown:))]
        fn right_mouse_down(&self, _event: &NSEvent) {}

        #[unsafe(method(rightMouseUp:))]
        fn right_mouse_up(&self, _event: &NSEvent) {}

        #[unsafe(method(rightMouseDragged:))]
        fn right_mouse_dragged(&self, _event: &NSEvent) {}

        #[unsafe(method(otherMouseDown:))]
        fn other_mouse_down(&self, _event: &NSEvent) {}

        #[unsafe(method(otherMouseUp:))]
        fn other_mouse_up(&self, _event: &NSEvent) {}

        #[unsafe(method(otherMouseDragged:))]
        fn other_mouse_dragged(&self, _event: &NSEvent) {}

        #[unsafe(method(scrollWheel:))]
        fn scroll_wheel(&self, _event: &NSEvent) {}

        #[unsafe(method(magnifyWithEvent:))]
        fn magnify(&self, _event: &NSEvent) {}

        #[unsafe(method(smartMagnifyWithEvent:))]
        fn smart_magnify(&self, _event: &NSEvent) {}

        #[unsafe(method(swipeWithEvent:))]
        fn swipe(&self, _event: &NSEvent) {}

        #[unsafe(method(rotateWithEvent:))]
        fn rotate(&self, _event: &NSEvent) {}

        #[unsafe(method(pressureChangeWithEvent:))]
        fn pressure_change(&self, _event: &NSEvent) {}

        #[unsafe(method(quickLookWithEvent:))]
        fn quick_look(&self, _event: &NSEvent) {}

    }
);
```

The key codes are AppKit's virtual key codes, the same on every keyboard
layout.

```rust
const KEY_RETURN: u16 = 36;
const KEY_ENTER: u16 = 76;
const KEY_ESCAPE: u16 = 53;
```

The dimming's darkness, and the grey frame around the field that has the
keyboard: its width, and how far outside the field it is drawn.

```rust
const DIMMING: f64 = 0.33;
const FOCUS_WIDTH: f64 = 2.0;
const FOCUS_OUTSET: f64 = 3.0;
```

A new panel covers its view and follows its size (`autoresizingMask`),
holds the view's gestures and pointer tracking, and has the drag shield
laid over the view (`DragShield`, below), which it keeps until it goes.

```rust
impl DialogPanel {
    fn new(mtm: MainThreadMarker, webview: &NSView) -> Retained<DialogPanel> {
        let ivars = PanelIvars {
            queue: RefCell::default(),
            shown: RefCell::new(None),
            held: RefCell::default(),
            tracking: RefCell::default(),
            shield: RefCell::new(None),
        };
        let panel = mtm.alloc::<DialogPanel>().set_ivars(ivars);
        let panel: Retained<DialogPanel> = unsafe { msg_send![super(panel), initWithFrame: webview.bounds()] };
        panel.setAutoresizingMask(NSAutoresizingMaskOptions::ViewWidthSizable | NSAutoresizingMaskOptions::ViewHeightSizable);
        webview.addSubview(&panel);
        panel.hold_gestures();
        panel.hold_tracking();
        *panel.ivars().shield.borrow_mut() = DragShield::over(mtm, webview);
        panel
    }
}
```

`DragShield` refuses every drag over the page while the panel is over it
(above, "The panel"): no operation as a drag enters and moves, so the
cursor shows none, and no drop. It takes no press, wheel or pointer
event (`hitTest:` answers none, so AppKit goes on to the views below it,
the page's view and the panel in it). `over` makes one, registered for
the page view's own dragged types, and lays it over the page (`Over`).

```rust
define_class!(
    #[unsafe(super(NSView))]
    #[name = "MakoDragShield"]
    struct DragShield;

    impl DragShield {
        #[unsafe(method(hitTest:))]
        fn hit_test(&self, _point: NSPoint) -> *mut NSView {
            std::ptr::null_mut()
        }

        #[unsafe(method(accessibilityHitTest:))]
        fn accessibility_hit_test(&self, point: NSPoint) -> *mut AnyObject {
            accessibility_below(self, point)
        }

        #[unsafe(method(draggingEntered:))]
        fn dragging_entered(&self, _drag: &AnyObject) -> NSDragOperation {
            crate::testlog::event!("drag-on-dialog-shield", {});
            NSDragOperation::None
        }

        #[unsafe(method(draggingUpdated:))]
        fn dragging_updated(&self, _drag: &AnyObject) -> NSDragOperation {
            NSDragOperation::None
        }

        #[unsafe(method(prepareForDragOperation:))]
        fn prepare_for_drag(&self, _drag: &AnyObject) -> bool {
            false
        }
    }
);
```

```rust
impl DragShield {
    fn over(mtm: MainThreadMarker, webview: &NSView) -> Option<Over> {
        let shield = mtm.alloc::<DragShield>().set_ivars(());
        let shield: Retained<DragShield> = unsafe { msg_send![super(shield), initWithFrame: webview.frame()] };
        shield.registerForDraggedTypes(&webview.registeredDraggedTypes());
        hidden_from_assistive(&shield);
        Over::lay(webview, Retained::into_super(shield))
    }
}
```

`Over` is a view of ours laid over a web view as its sibling: in the web
view's superview, just above it, with the web view's frame, which it
follows. A subview of the web view wouldn't be asked for drags
(WKWebView finds a drag's destination itself), and the web view's own
dragging methods are wry's. wry places each view by setting its frame
(`set_bounds`, D30's moving a hidden row off the window among them), and
AppKit posts `NSViewFrameDidChangeNotification` for each change
(`postsFrameChangedNotifications`, on), so an observer sets the sibling's
frame from the web view's each time (`follow`); it holds both views
weakly. Should the web view be in another superview by then (WebKit's
full-screen window, "Full screen"), the sibling is moved there first,
just above it. A web
view not yet in a superview gets none (`None`). Dropping the `Over` takes
the observer off and the view out of the superview. AppKit's drag lookup
takes a view with no `hitTest:` (it goes by the views' frames and
registered types, `-[NSView _hitTest:dragTypes:]`, not by `hitTest:`):
seen on a Mac, where drags onto the launcher and the address field
reached the drop target (M5's session of 2026-11-21, steps 139 and 144).
Unchecked on a Mac: that a later view added to the window (a new row's)
above the sibling never covers the web view it is over (views don't
overlap here, D30).

```rust
struct Over {
    view: Retained<NSView>,
    observer: Retained<objc2::runtime::ProtocolObject<dyn NSObjectProtocol>>,
}

impl Over {
    fn lay(webview: &NSView, view: Retained<NSView>) -> Option<Over> {
        let parent = unsafe { webview.superview() }?;
        view.setFrame(webview.frame());
        parent.addSubview_positioned_relativeTo(&view, objc2_app_kit::NSWindowOrderingMode::Above, Some(webview));
        webview.setPostsFrameChangedNotifications(true);
        let follower = objc2::rc::Weak::from_retained(&view);
        let followed = objc2::rc::Weak::from_retained(&webview.retain());
        let block = RcBlock::new(move |_: NonNull<objc2_foundation::NSNotification>| {
            if let (Some(v), Some(w)) = (follower.load(), followed.load()) {
                follow(&v, &w);
            }
        });
        let object: &AnyObject = webview;
        let center = objc2_foundation::NSNotificationCenter::defaultCenter();
        let observer = unsafe {
            center.addObserverForName_object_queue_usingBlock(
                Some(objc2_app_kit::NSViewFrameDidChangeNotification),
                Some(object),
                None,
                &block,
            )
        };
        Some(Over { view, observer })
    }
}

fn follow(follower: &NSView, followed: &NSView) {
    if let Some(now) = unsafe { followed.superview() } {
        let was = unsafe { follower.superview() };
        if !was.is_some_and(|was| std::ptr::eq(&*was, &*now)) {
            follower.removeFromSuperview();
            now.addSubview_positioned_relativeTo(follower, objc2_app_kit::NSWindowOrderingMode::Above, Some(followed));
        }
    }
    follower.setFrame(followed.frame());
}

impl Drop for Over {
    fn drop(&mut self) {
        let center = objc2_foundation::NSNotificationCenter::defaultCenter();
        let _: () = unsafe { msg_send![&*center, removeObserver: &*self.observer] };
        self.view.removeFromSuperview();
    }
}
```

A box is only ever shown for the first dialog in the queue. So one rule
sets the panel right after any change to the queue (`settle`): with no
dialog queued, the panel goes (`close`); with one queued and none shown,
the first is laid out and shown, and takes the keyboard if `focus` says
so; otherwise nothing changes. A dialog is pushed (`push`), answered
(`answer`) or ended with its page or load (`end_dialogs`), and each then
settles the panel, and only then is any reply given.

```rust
impl DialogPanel {
    fn settle(&self, focus: bool) {
        let next = match self.ivars().queue.borrow().front() {
            None => None,
            Some(asked) if self.ivars().shown.borrow().is_none() => Some(lay_out(self.mtm(), self, asked)),
            Some(_) => return,
        };
        let Some(shown) = next else { return self.close(focus) };
        self.addSubview(&shown.dialog);
        *self.ivars().shown.borrow_mut() = Some(shown);
        self.centre();
        if focus {
            self.take_focus();
        }
    }
}
```

`push` queues a dialog and settles the panel, which shows it if none is
showing. The keyboard goes into it only if it was in its page already: a
dialog from a row that isn't shown, or from another page of the row,
doesn't take the keyboard from the page the user is in. It gets the
keyboard when its page is focused (`focus`).

```rust
impl DialogPanel {
    fn push(&self, asked: Asked) {
        self.ivars().queue.borrow_mut().push_back(asked);
        let page = unsafe { self.superview() };
        self.settle(page.is_some_and(|p| holds_focus(&p)));
    }
}
```

`centre` puts the box in the middle of the panel, which `lay_out` leaves
to it: when the box is shown, and each time the panel's size changes
with its view's (`resizeSubviewsWithOldSize:`), so the box stays in the
middle as the view grows or shrinks. A box larger than the page is put
at its bottom left corner, and cut off at its top and right.

```rust
impl DialogPanel {
    fn centre(&self) {
        if let Some(shown) = &*self.ivars().shown.borrow() {
            let area = self.bounds();
            let size = shown.dialog.frame().size;
            let x = ((area.size.width - size.width) / 2.0).max(0.0).floor();
            let y = ((area.size.height - size.height) / 2.0).max(0.0).floor();
            shown.dialog.setFrameOrigin(NSPoint::new(x, y));
        }
        self.setNeedsDisplay(true);
    }
}
```

`take_focus` gives the keyboard to the shown dialog's first field, or to
the panel if it has none, unless the keyboard is in the dialog's box
already: then it stays where it is, in the field the user was typing
into. (The panel itself having the keyboard doesn't count: an alert just
answered leaves it there, and the next dialog's field must get it.)

```rust
impl DialogPanel {
    fn take_focus(&self) {
        let Some(window) = self.window() else { return };
        let in_box = self.ivars().shown.borrow().as_ref().is_some_and(|s| holds_focus(&s.dialog));
        if in_box {
            return;
        }
        let field = self.ivars().shown.borrow().as_ref().and_then(|s| s.fields.first().cloned());
        let _ = match &field {
            Some(field) => {
                let to: &NSResponder = field;
                window.makeFirstResponder(Some(to))
            }
            None => {
                let to: &NSResponder = self;
                window.makeFirstResponder(Some(to))
            }
        };
        self.setNeedsDisplay(true);
    }
}
```

The field being typed into is edited by a field editor, a text view that
AppKit puts inside the field while it has the keyboard: the window's
shared one for a plain field, and a secure one of AppKit's own for the
password field. Its selected text is drawn on the system's accent colour
and its caret in it, which D152's dialogs don't take (B56). So each of a
dialog's fields is one of ours (`DialogField`, `DialogSecureField`,
below), which, each time it takes the keyboard (by a click, a Tab, or
`take_focus`), greys the editor it is then being edited by
(`grey_editor`): the selection in the system's grey for selected text in
a window that isn't key (`unemphasizedSelectedTextBackgroundColor`) and
the caret in the text's own colour. It is done after AppKit has set the
editor up for the field (inside `becomeFirstResponder`, `selectText:`),
so whatever AppKit sets there for the field is greyed after it, and the
password field's own editor too, which the window's shared one never
reached. A field's focus ring, the accent colour too, is turned off
(`text_field`), and the panel draws a grey frame instead (`drawRect:`).
Unchecked on a Mac: that the editor is the field's `currentEditor` once
`becomeFirstResponder` has returned.

```rust
fn grey_editor(field: &NSTextField) {
    let editor: Option<Retained<AnyObject>> = unsafe { msg_send![field, currentEditor] };
    let Some(editor) = editor else { return };
    let grey = NSColor::unemphasizedSelectedTextBackgroundColor();
    let grey: &AnyObject = &grey;
    let key = unsafe { objc2_app_kit::NSBackgroundColorAttributeName };
    let attributes = NSDictionary::<NSString, AnyObject>::from_slices(&[key], &[grey]);
    unsafe {
        let _: () = msg_send![&*editor, setSelectedTextAttributes: &*attributes];
        let _: () = msg_send![&*editor, setInsertionPointColor: &*NSColor::textColor()];
    }
}
```

`DialogField` and `DialogSecureField` are AppKit's text field and secure
text field, which grey their editor whenever they take the keyboard. They
hold nothing of their own.

```rust
define_class!(
    #[unsafe(super(NSTextField))]
    #[name = "MakoDialogField"]
    struct DialogField;

    impl DialogField {
        #[unsafe(method(becomeFirstResponder))]
        fn become_first_responder(&self) -> bool {
            let became: bool = unsafe { msg_send![super(self), becomeFirstResponder] };
            if became {
                grey_editor(self);
            }
            became
        }
    }
);
```

```rust
define_class!(
    #[unsafe(super(NSSecureTextField))]
    #[name = "MakoDialogSecureField"]
    struct DialogSecureField;

    impl DialogSecureField {
        #[unsafe(method(becomeFirstResponder))]
        fn become_first_responder(&self) -> bool {
            let became: bool = unsafe { msg_send![super(self), becomeFirstResponder] };
            if became {
                grey_editor(self);
            }
            became
        }
    }
);
```

`answer` answers the shown dialog, by the button pressed: it reads the fields,
takes the box down and the dialog out of the queue, and settles the
panel, which shows the next, or, with none left, takes the panel off its
view, which ends it; if the keyboard was in the panel, it goes back to
the page, or to the next dialog. Only then is the reply given, as
`end_dialogs` gives its replies (below): the panel is right before WebKit
hears of the answer, and nothing is borrowed while it does. A dialog
WebKit or the page asks in reply is queued on the panel as it now is, or
gets a new one (`ask`).

A dialog answered by a key (Return, Enter, Esc, or Space on a button)
is answered as the key goes down, as AppKit's own dialogs are, and so
its release came after the box had gone, to whatever had the keyboard
then, the page (B57: the page saw Esc's `keyup`). The key's press was the
dialog's, so its release is too: `hold_key_up` keeps it from everyone
(below).

This runs inside a call to the panel itself, or to one of its fields (a
button's action, a field's command), which AppKit goes on with after it
returns. So the panel and the box it took down are handed to the current
autorelease pool, which keeps them until AppKit has finished with the
event, rather than being freed under it.

```rust
impl DialogPanel {
    fn answer(&self, pressed: Pressed) {
        let _ = Retained::autorelease_ptr(self.retain());
        hold_key_up();
        let focused = holds_focus(self);
        let Some(shown) = self.ivars().shown.borrow_mut().take() else { return };
        let typed: Vec<Retained<NSString>> = shown.fields.iter().map(|f| f.stringValue()).collect();
        shown.dialog.removeFromSuperview();
        let _ = Retained::autorelease_ptr(shown.dialog);
        let asked = self.ivars().queue.borrow_mut().pop_front();
        self.settle(focused);
        if let Some(asked) = asked {
            asked.answer(pressed, typed);
        }
    }
}
```

`hold_key_up` looks at the event AppKit is handling (the application's
`currentEvent`): if it is a key going down, a local event monitor (as in
"Which view was clicked") swallows that key's next release, and its
repeats while it is held, and is then removed. If a press of the same key
comes first, not a repeat (its release went to another app, say), the
monitor is removed and that press goes on as usual. An answer by the
pointer (OK, Cancel) has no key to hold. A monitor sees the events of
every window of the browser, before AppKit sends them on; a key that is
never pressed again leaves it waiting, at one check per key event.
Seen on a Mac (M5's session of 2026-11-21, step 124): after Esc closed
a sign-in box the page saw no key-up, and holding Esc on a confirm gave
it no key-downs (the Return on a confirm wasn't recorded), so the field's command
and the panel's `keyDown:` are called with the key-down as the current
event.

```rust
fn hold_key_up() {
    let app: Retained<AnyObject> = unsafe { msg_send![objc2::class!(NSApplication), sharedApplication] };
    let event: Option<Retained<NSEvent>> = unsafe { msg_send![&*app, currentEvent] };
    let Some(key) = event.filter(|e| e.r#type() == objc2_app_kit::NSEventType::KeyDown).map(|e| e.keyCode()) else {
        return;
    };
    let monitor: Rc<Cell<*mut AnyObject>> = Rc::new(Cell::new(std::ptr::null_mut()));
    let mine = monitor.clone();
    let block = RcBlock::new(move |event: NonNull<AnyObject>| -> *mut AnyObject {
        let e: &NSEvent = unsafe { event.cast::<NSEvent>().as_ref() };
        if e.keyCode() != key {
            return event.as_ptr();
        }
        let down = e.r#type() == objc2_app_kit::NSEventType::KeyDown;
        if down && e.isARepeat() {
            return std::ptr::null_mut();
        }
        let m = mine.replace(std::ptr::null_mut());
        if !m.is_null() {
            let _: () = unsafe { msg_send![objc2::class!(NSEvent), removeMonitor: m] };
        }
        if down { event.as_ptr() } else { std::ptr::null_mut() }
    });
    let keys: u64 = (1 << 10) | (1 << 11);
    monitor.set(unsafe { msg_send![objc2::class!(NSEvent), addLocalMonitorForEventsMatchingMask: keys, handler: &*block] });
}
```

`close` takes the panel off its view, with the page's gestures and pointer
tracking given back (`release_gestures`, `release_tracking`) and its drag
shield taken away, and gives the keyboard back to the page if the
panel had it (`focused`, read before anything was taken down). A panel
already off its view is left as it is: a check at run time that it has
a `superview`, though `settle` is only asked of a panel on its view.

```rust
impl DialogPanel {
    fn close(&self, focused: bool) {
        let Some(page) = (unsafe { self.superview() }) else { return };
        let window = self.window();
        self.release_gestures(&page);
        self.release_tracking(&page);
        self.ivars().shield.take();
        self.removeFromSuperview();
        if let (true, Some(window)) = (focused, window) {
            let to: &NSResponder = &page;
            let _ = window.makeFirstResponder(Some(to));
        }
    }
}
```

`hold_gestures` turns off each of the page view's gesture recognizers that
is on, and keeps it in `held`, once. `release_gestures` turns back on
only a recognizer the panel turned off that is still off and still on
the page's view: one WebKit turned back on meanwhile, or took off the
view, is left as WebKit left it. A recognizer WebKit turns off and on
again (to reset it) while the panel is over the page is turned off again
at the next press, as AppKit asks the panel's `hitTest:` before it hands
the press to any recognizer; that order is unchecked on a Mac.

```rust
impl DialogPanel {
    fn hold_gestures(&self) {
        let Some(page) = (unsafe { self.superview() }) else { return };
        let on: Vec<Retained<NSGestureRecognizer>> = page.gestureRecognizers().iter().filter(|g| g.isEnabled()).collect();
        for recognizer in &on {
            recognizer.setEnabled(false);
        }
        let mut held = self.ivars().held.borrow_mut();
        for recognizer in on {
            if !held.iter().any(|h| std::ptr::eq(&**h, &*recognizer)) {
                held.push(recognizer);
            }
        }
    }

    fn release_gestures(&self, page: &NSView) {
        let attached = page.gestureRecognizers();
        for recognizer in self.ivars().held.take() {
            let on_page = attached.iter().any(|g| std::ptr::eq(&*g, &*recognizer));
            if on_page && !recognizer.isEnabled() {
                recognizer.setEnabled(true);
            }
        }
    }
}
```

`hold_tracking` takes off the page's view each of its tracking areas
that follows the pointer (one whose options hold mouse moves, entering
and leaving, or cursor updates: `NSTrackingMouseMoved`,
`NSTrackingMouseEnteredAndExited`, `NSTrackingCursorUpdate`), and keeps
it in `tracking`. It is asked when the panel is made and at each press,
as `hold_gestures` is, so an area WebKit puts back meanwhile is taken
off again. `release_tracking` puts back each area it took off, unless
the view has a tracking area with the same owner by then (WebKit made a
new one in its place, which is left as it is, so the page isn't followed
twice). The areas are AppKit's objects, read and changed through
NSView's public `trackingAreas`, `removeTrackingArea:` and
`addTrackingArea:`. Seen on a Mac (M5's session of 2026-11-21, step
124): while a box showed, the page counted no pointer moves and the
pointer over its link was the arrow, and once the box had gone the page
counted moves again and the link showed the hand. That fits WebKit's
tracking being all in areas of the page's own view (WebKit's source
shows one, owned by an object of its own that hands the events to the
page).

```rust
const TRACKS_POINTER: usize = 0x01 | 0x02 | 0x04;

impl DialogPanel {
    fn hold_tracking(&self) {
        let Some(page) = (unsafe { self.superview() }) else { return };
        let areas: Retained<objc2_foundation::NSArray<AnyObject>> = unsafe { msg_send![&*page, trackingAreas] };
        let follow: Vec<Retained<AnyObject>> = areas
            .iter()
            .filter(|a| {
                let options: usize = unsafe { msg_send![&**a, options] };
                options & TRACKS_POINTER != 0
            })
            .collect();
        let mut tracking = self.ivars().tracking.borrow_mut();
        for area in follow {
            let _: () = unsafe { msg_send![&*page, removeTrackingArea: &*area] };
            tracking.push(area);
        }
    }

    fn release_tracking(&self, page: &NSView) {
        let owner = |a: &AnyObject| -> *const AnyObject { unsafe { msg_send![a, owner] } };
        for area in self.ivars().tracking.take() {
            let areas: Retained<objc2_foundation::NSArray<AnyObject>> = unsafe { msg_send![page, trackingAreas] };
            let replaced = areas.iter().any(|a| owner(&a) == owner(&area));
            if !replaced {
                let _: () = unsafe { msg_send![page, addTrackingArea: &*area] };
            }
        }
    }
}
```

A dialog ends with what it belongs to. A page's dialog (alert, confirm,
prompt) belongs to its page, and ends when the page is left or goes: at
the start of a main-frame navigation in its view (the user pressed
Reload, Back or Forward, or typed an address, or the page went
somewhere), at the commit of a navigation that replaces it, or when the
web process ends; not when a load fails, so a page whose load fails
keeps its dialogs (the Human, 2026-11-18). A page's dialog holds its web
process, so a navigation the user starts in the same process would
otherwise wait behind the dialog, and the browser would look stuck; and
Safari and Chrome close a page's dialogs when the user navigates away. A
sign-in box belongs to its load, and ends with the load: at the start of
another navigation, when a navigation fails before or after it commits
(Stop among the reasons), at the commit, or when the web process ends.
So a sign-in box ends at each of these, and a page's dialog at each but
a failure (`ends_with`): what has gone is either a load, or the page with
its loads (the start of a navigation counts as the page's end, since the
page is being left). WebKit doesn't tell of a navigation's start
(`webView:didStartProvisionalNavigation:`) while a page's dialog holds
its process: in M4's Mac run a Reload under an alert waited until the
alert was answered. So the navigations the user starts end the page's
dialogs themselves, first (`end_page_dialogs`, below; M5 T17).
The front piece says which has gone (`Gone`, from `end_dialogs_of`, "In
front of wry's delegates"), and `end_dialogs` closes every dialog of the
view, shown or queued, that belonged to it, and answers it as cancelled:
an alert goes on, a confirm is answered false, a prompt `null`, and a
sign-in is rejected as Cancel rejects it (for a sign-in box, what
WebKitGTK does). The rest stay, in their order.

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

A page can't ask while it is being unloaded: WebKit refuses `alert`,
`confirm` and `prompt` while it runs a page's `beforeunload`, `pagehide`
and `unload` handlers (`ForbidPromptsScope` in WebCore's `FrameLoader`;
the page gets no dialog, `false` or `null` at once, and nothing reaches
the front piece). And the "leave this page?" panel of `beforeunload` is
asked of the app only through a private UI-delegate call that neither
wry nor the front piece answers, so WebKit doesn't ask it, and the page
leaves.

Each reply is given exactly once. The dialogs that end are all taken out
of the panel (the shown one's box taken down if it is one of them) and
the panel settled, before any is answered: the next dialog left is
shown, or, with none left, the panel is taken off its view. Then each is
answered by being dropped (`Asked`'s `Drop`), in the order asked. Nothing
is borrowed while WebKit hears of the answers, so a dialog WebKit or the
page asks in reply is queued on the panel as it now is, or gets a new
one (`ask`), never one being taken apart.

A page that starts a navigation itself from inside its handler
(`if (confirm("Leave?")) location = "/next"`) is answered by `answer`,
with the panel already settled. Its process goes on only once the answer
reaches it, so the navigation's calls come later, each in a call of its
own to the front piece, and each closes only what belongs to what has
gone. Were WebKit to call the front piece back from inside a reply, it
would find the panel as it now is, as for a reply `end_dialogs` gives:
neither `answer` nor `end_dialogs` does anything after its replies.

`end_dialogs` runs inside a call from WebKit, or from `main.rs` as the
user navigates (`end_page_dialogs`, below), not from the panel's own
calls, but the panel and the box it takes down are handed to the
autorelease pool, as in `answer`, in case a call of the panel's own is
under way.

```rust
impl DialogPanel {
    fn end_dialogs(&self, gone: Gone) {
        let _ = Retained::autorelease_ptr(self.retain());
        let focused = holds_focus(self);
        let front_ends = self.ivars().queue.borrow().front().is_some_and(|a| a.ends_with(gone));
        if front_ends {
            if let Some(shown) = self.ivars().shown.borrow_mut().take() {
                shown.dialog.removeFromSuperview();
                let _ = Retained::autorelease_ptr(shown.dialog);
            }
        }
        let ended: Vec<Asked> = {
            let mut queue = self.ivars().queue.borrow_mut();
            let (ended, kept): (Vec<Asked>, Vec<Asked>) = queue.drain(..).partition(|a| a.ends_with(gone));
            *queue = kept.into();
            ended
        };
        self.settle(focused);
        drop(ended);
    }
}
```

`end_dialogs_of` does it for a view, if it has a panel.

**The browser's own question** (`main.md`, "Closing with unsaved
edits"), as on Linux (`linux.md`, "A view's dialogs"): `ask_unsaved` puts
it on the view's panel, a Markdown page's editor or preview, as WebKit's
dialogs are put (`ask`): Save As… as OK (Return), Cancel (Esc), Discard
at the box's other end, which no key answers (AppKit's save sheet takes
⌘D for Don't Save; this box doesn't). Neither view's delegate ends its
dialogs (only a content view's front piece calls `end_dialogs_of`), so a
preview's render leaves the question up; a view that goes takes its
panel, and the question, unanswered, with it: dropped, it answers
Cancel, to a page main has already closed. A panel needs nothing made
with the view, so `watch_questions` does nothing here. All unchecked on
a Mac.

```rust
fn end_dialogs_of(webview: &NSView, gone: Gone) {
    if let Some(panel) = panel_of(webview) {
        panel.end_dialogs(gone);
    }
}
```

`end_page_dialogs` is how `main.rs` ends them when the user navigates
the page (Reload, Back, Forward, an address typed), before it asks
WebKit to navigate (D159): a page's dialog holds its web process, so the
navigation would otherwise wait behind it, and WebKit would tell of its
start (`webView:didStartProvisionalNavigation:`) only once the dialog
was answered. The page is being left, so everything it shows or has
queued goes, sign-in boxes too, as at a navigation's start. A dialog the
page asks after this, before its process reaches the navigation (a
script's `alert(2)` right after the `alert(1)` ended here), is shown, and
the navigation waits behind it: a known limit (M5 T17, to the Human). This runs as `main.rs` handles the
user's action (the bar's message, a key), not inside a call from the
page's view; the panel is handed to the autorelease pool all the same
(`end_dialogs`), so a call of the panel's own under way would find it
still there.

```rust
pub fn end_page_dialogs(view: &WebView) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    end_dialogs_of(&webview, Gone::Page);
}
```

```rust
pub fn watch_questions(_container: &Container, _view: &WebView) {}

pub fn ask_unsaved(view: &WebView, question: &Question, answered: Box<dyn FnOnce(Unsaved)>) -> bool {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let asked = Asked {
        heading: NSString::from_str(&question.heading),
        text: NSString::from_str(&question.text),
        fields: Vec::new(),
        ok: mako::viewer::editor::SAVE_AS,
        other: Some(mako::viewer::editor::DISCARD),
        reply: Some(Reply::Unsaved(answered)),
    };
    ask(&webview, asked);
    true
}
```

`holds_focus` says whether the keyboard is in `view` or anything inside
it (a field being typed into is edited by the window's field editor, put
inside the field for the time).

```rust
fn holds_focus(view: &NSView) -> bool {
    view.window()
        .and_then(|w| w.firstResponder())
        .and_then(|r| r.downcast::<NSView>().ok())
        .is_some_and(|r| r.isDescendantOf(view))
}
```

`focus` gives a view the keyboard, as `main.rs` asks for whenever a page
is focused. If a dialog shows on the view, the dialog takes the keyboard
instead, and the page's view is never given it (the page sees no focus and
blur); a row selected again goes straight back to its dialog. wry's
`focus` returns a result but never an error (wry 0.57.1), so it is
dropped.

```rust
pub fn focus(view: &WebView) {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    let Some(panel) = panel_of(&webview) else {
        let _ = view.focus();
        return;
    };
    panel.take_focus();
}
```

`has_keyboard` says whether a view has the keyboard, for main's ready
terminal (`main.md`, "Terminal messages") and the tests' focus probe
("Live steps"): whether the window's first responder is the view or
inside it, a dialog's panel included (`holds_focus`). Unchecked on a Mac.

```rust
pub fn has_keyboard(view: &WebView) -> bool {
    let webview: Retained<WKWebView> = Retained::into_super(view.webview());
    holds_focus(&webview)
}
```

### The box

The box is a fixed width, as tall as what it holds, and put in the
middle of the panel by `centre`. From the top: the heading in bold and
the page's words (left out if there are none), each wrapped to the box's
width, so the whole of a long heading (the question about unsaved edits
names its file) is shown within the box's width; AppKit's word wrapping
breaks at spaces, and a word longer than a line anywhere (seen on the
Mac at c8c13bf with an 80-character name). A window smaller than the box
still clips it: `centre` then puts the box at the panel's bottom-left
corner and does not shrink it. The heading can't be
selected, as a one-line label's can't. Then the fields, and at the
bottom right OK, with Cancel to its left, and a third button, if any (the
question about unsaved edits' Discard), at the bottom left, where the
Mac's save question puts Don't Save. The heading, the words and the
fields are one list of rows, each of known height, placed from the top
by one loop, `GAP` apart, with `PADDING` around them and above the
buttons. None of the buttons is the default button (drawn in the accent
colour): Return is read by the panel itself. The buttons are AppKit's own
push buttons as they come, with no colour set on them: the no-colour rule
is that the browser adds no colour, and what it uses keeps its own (the
Human, M5). So a button AppKit draws in the accent colour while pressed
(from macOS 11 on, B56, "probably", unchecked) is left so;
`tests/no_colour.rs` checks only the colours we name.

```rust
const BOX_WIDTH: f64 = 360.0;
const PADDING: f64 = 16.0;
const GAP: f64 = 8.0;
const FIELD_HEIGHT: f64 = 24.0;
const BUTTON_MIN_WIDTH: f64 = 80.0;
```

```rust
fn lay_out(mtm: MainThreadMarker, panel: &DialogPanel, asked: &Asked) -> Shown {
    let inner = BOX_WIDTH - 2.0 * PADDING;
    let heading = NSTextField::wrappingLabelWithString(&asked.heading, mtm);
    heading.setFont(Some(&NSFont::boldSystemFontOfSize(NSFont::systemFontSize())));
    heading.setSelectable(false);
    heading.setPreferredMaxLayoutWidth(inner);
    let words = (asked.text.length() > 0).then(|| NSTextField::wrappingLabelWithString(&asked.text, mtm));
    if let Some(w) = &words {
        w.setPreferredMaxLayoutWidth(inner);
    }
    let fields: Vec<Retained<NSTextField>> = asked.fields.iter().map(|spec| text_field(mtm, panel, spec)).collect();
    let target: &AnyObject = panel;
    let ok = unsafe { NSButton::buttonWithTitle_target_action(&NSString::from_str(asked.ok), Some(target), Some(sel!(answerOK:)), mtm) };
    let cancel = asked.cancellable().then(|| unsafe {
        NSButton::buttonWithTitle_target_action(ns_string!("Cancel"), Some(target), Some(sel!(answerCancel:)), mtm)
    });
    let other = asked.other.map(|title| unsafe {
        NSButton::buttonWithTitle_target_action(&NSString::from_str(title), Some(target), Some(sel!(answerOther:)), mtm)
    });

    let mut rows: Vec<(&NSView, f64)> = vec![(&heading, heading.fittingSize().height)];
    rows.extend(words.iter().map(|w| -> (&NSView, f64) { (w, w.fittingSize().height) }));
    rows.extend(fields.iter().map(|f| -> (&NSView, f64) { (f, FIELD_HEIGHT) }));
    let button = ok.fittingSize();
    let content: f64 = rows.iter().map(|(_, h)| h).sum::<f64>() + GAP * (rows.len() - 1) as f64;
    let height = PADDING + content + PADDING + button.height + PADDING;

    let dialog = NSView::initWithFrame(mtm.alloc(), NSRect::new(NSPoint::new(0.0, 0.0), NSSize::new(BOX_WIDTH, height)));
    let mut top = height - PADDING;
    for (row, row_height) in rows {
        top -= row_height;
        put(&dialog, row, PADDING, top, inner, row_height);
        top -= GAP;
    }
    let ok_width = button.width.max(BUTTON_MIN_WIDTH);
    let right = BOX_WIDTH - PADDING - ok_width;
    put(&dialog, &ok, right, PADDING, ok_width, button.height);
    if let Some(cancel) = &cancel {
        let width = cancel.fittingSize().width.max(BUTTON_MIN_WIDTH);
        put(&dialog, cancel, right - GAP - width, PADDING, width, button.height);
    }
    if let Some(other) = &other {
        let width = other.fittingSize().width.max(BUTTON_MIN_WIDTH);
        put(&dialog, other, PADDING, PADDING, width, button.height);
    }
    // The fields are kept by the box, which `Shown` keeps, as long as the links.
    for (i, field) in fields.iter().enumerate() {
        let next: &NSView = &fields[(i + 1) % fields.len()];
        unsafe { field.setNextKeyView(Some(next)) };
    }
    Shown { dialog, fields }
}
```

`put` places a control in the box, at `x`, `y` from the box's bottom left.

```rust
fn put(dialog: &NSView, control: &NSView, x: f64, y: f64, width: f64, height: f64) {
    control.setFrame(NSRect::new(NSPoint::new(x, y), NSSize::new(width, height)));
    dialog.addSubview(control);
}
```

`text_field` makes one of a dialog's fields, one of ours that greys its
editor (above), holding its first text, with
no focus ring (in the accent colour; the panel draws a grey frame), and
with the panel as its delegate, which reads its Return and Esc. A field holds
its delegate weakly; the panel outlives its fields.

```rust
fn text_field(mtm: MainThreadMarker, panel: &DialogPanel, spec: &FieldSpec) -> Retained<NSTextField> {
    let frame = NSRect::new(NSPoint::new(0.0, 0.0), NSSize::new(BOX_WIDTH, FIELD_HEIGHT));
    let field: Retained<NSTextField> = if spec.secure {
        let secure = mtm.alloc::<DialogSecureField>().set_ivars(());
        let secure: Retained<DialogSecureField> = unsafe { msg_send![super(secure), initWithFrame: frame] };
        Retained::into_super(Retained::into_super(secure))
    } else {
        let plain = mtm.alloc::<DialogField>().set_ivars(());
        let plain: Retained<DialogField> = unsafe { msg_send![super(plain), initWithFrame: frame] };
        Retained::into_super(plain)
    };
    field.setStringValue(&spec.text);
    field.setPlaceholderString(spec.placeholder);
    field.setFocusRingType(NSFocusRingType::None);
    let _: () = unsafe { msg_send![&*field, setDelegate: panel] };
    field
}
```

### The sign-in box

The sign-in box is drawn only for the challenges a person answers with a
name and password: HTTP Basic and Digest, and NTLM (B60), for which
Foundation takes a name and password as for the others (a credential made
with `credentialWithUser:password:persistence:`; Apple's documentation of
`NSURLAuthenticationMethodNTLM`). WebKitGTK shows its box for NTLM too
(libsoup asks its app for a name and password). Negotiate (Kerberos) gets
no box, on either system: it is the system's own sign-in, from the
tickets the user already holds, which Foundation's default handling uses
(as libsoup does with GSSAPI on Linux); a server that offers NTLM or
Basic beside it, as most do, asks for that next, which gets the box.
Every other challenge, the server's certificate (server trust) and a
client certificate among them, and Negotiate,
is answered `PerformDefaultHandling`, which is what WebKit does by itself
when its delegate doesn't answer challenges at all, so those are handled
exactly as without the front. Unchecked on a Mac: an NTLM server's box
and sign-in, and Negotiate with and without a ticket. A sign-in box says the server's realm (its
own name for what is behind the box), under the heading. A name WebKit
proposes (from an earlier try) is filled in. A wrong password is answered
by the server with another challenge, which WebKit brings here again.

```rust
fn is_sign_in(challenge: &NSURLAuthenticationChallenge) -> bool {
    let method = challenge.protectionSpace().authenticationMethod();
    let methods =
        unsafe { [NSURLAuthenticationMethodHTTPBasic, NSURLAuthenticationMethodHTTPDigest, NSURLAuthenticationMethodNTLM] };
    methods.iter().any(|m| method.isEqualToString(m))
}
```

**Kept** (M5 T18; the review's R1): a name and password entered in a
sign-in box are used again for the same protection space, with no box,
by the rule written once for both systems (`mod.md`, "The kept
sign-ins"): a trusted view's until quit, in any trusted view, as Safari
does with one entered without "Remember", but that clearing cookies
forgets them; an untrusted view's only on its own store, and so at the
first of its row closing, quit and a flip, as its cookies go. They are
never written anywhere. A protection space is Foundation's own name for
what a credential is for: the server's protocol, host and port, its
realm, the sign-in method, and whether it is a proxy
(`NSURLProtectionSpace`, compared with its own `isEqual:`). Where it may
be answered is whether the view keeps its site data (`FrontDelegate`'s `keeps_site_data`, which
never changes in a living view, D154) and, when it keeps nothing, its store: the
view's configuration's website data store (held weakly), the view's own,
non-persistent one, which a page it opened is given with the
configuration WebKit hands for it (unchecked on a Mac: that the pop-up's
store is the same object).

Within one view, WebKit also sends a password it has been given before
any box, on its own (ruled by the Human, 2026-11-21, F5: kept as
WebKit does it). Answered with ForSession persistence, WebKit keeps a
copy in the view's store and attaches it, without waiting to be asked,
to every request whose path is in the signed-in page's folder or below,
whatever realm that page's server names: signed in at `/auth`, a first
request to `/auth-strict` on the same server carries it. So "for that
server and realm" is what our keeping means across views; inside one
view WebKit's own goes further, within the one server. Seen on macOS at
M5's Mac session of 2026-11-21 (step 121) and probed on Linux (WebKitGTK
2.52.6).

```rust
type DataStore = objc2::rc::Weak<AnyObject>;
type SignInKey = super::SignInKey<Retained<NSURLProtectionSpace>, DataStore>;

impl super::SignInSpace for Retained<NSURLProtectionSpace> {
    fn same_as(&self, other: &Self) -> bool {
        let other: &AnyObject = other;
        self.isEqual(Some(other))
    }
}

impl super::SignInStore for DataStore {
    fn alive(&self) -> bool {
        self.load().is_some()
    }

    fn same_as(&self, other: &Self) -> bool {
        matches!((self.load(), other.load()), (Some(a), Some(b)) if Retained::as_ptr(&a) == Retained::as_ptr(&b))
    }
}

thread_local! {
    static KEPT_SIGN_INS: super::KeptSignIns<Retained<NSURLProtectionSpace>, DataStore, Retained<NSURLCredential>> =
        const { super::KeptSignIns::new() };
}
```

`sign_in_key` is a challenge's key in `webview`, for a view that keeps its site data or not (`keeps_site_data`);
`keep` keeps a credential the user gave in a box; `answer_from_kept` is
the credential the challenge is answered with, if one is kept (`mod.md`'s
`answer`): a challenge after a failure (WebKit counts them,
`previousFailureCount`) is taken as the kept one's failure if WebKit
proposes that very credential, or none, and then the box is shown, the
name filled in. `forget_sign_ins` is `mod.md`'s `forget`, for the saved
store's clear. Whether WebKit's own session copy of a sign-in survives
the clear on macOS is unchecked.

```rust
fn sign_in_key(webview: &WKWebView, keeps_site_data: bool, challenge: &NSURLAuthenticationChallenge) -> SignInKey {
    let holder = if keeps_site_data {
        super::SignInHolder::Trusted
    } else {
        let configuration: Retained<AnyObject> = unsafe { msg_send![webview, configuration] };
        let store: Retained<AnyObject> = unsafe { msg_send![&*configuration, websiteDataStore] };
        super::SignInHolder::Untrusted(objc2::rc::Weak::from_retained(&store))
    };
    super::SignInKey { holder, space: challenge.protectionSpace() }
}

impl SignInKey {
    fn keep(self, credential: &NSURLCredential) {
        KEPT_SIGN_INS.with(|k| k.keep(self, credential.retain()));
    }

    fn answer_from_kept(&self, challenge: &NSURLAuthenticationChallenge) -> Option<Retained<NSURLCredential>> {
        let failed = |kept: &Retained<NSURLCredential>| {
            challenge.previousFailureCount() > 0 && challenge.proposedCredential().is_none_or(|p| same_credential(&p, kept))
        };
        KEPT_SIGN_INS.with(|k| k.answer(self, failed))
    }
}

pub fn forget_sign_ins(trusted: bool) {
    KEPT_SIGN_INS.with(|k| k.forget(trusted));
}

fn same_credential(a: &NSURLCredential, b: &NSURLCredential) -> bool {
    let same = |x: Option<Retained<NSString>>, y: Option<Retained<NSString>>| match (x, y) {
        (Some(x), Some(y)) => x.isEqualToString(&y),
        (None, None) => true,
        _ => false,
    };
    same(a.user(), b.user()) && same(a.password(), b.password())
}
```

`answer_typed` is the name and password typed in the address the view is
loading, as a credential for the session, if the challenge is the first
for a sign-in from the origin they were typed for
(`ViewNavigator::typed_sign_in`): its protection space's protocol, host
and port, never a proxy's, and not after a failure
(`previousFailureCount`). It is then kept as one typed in the box is
(`keep`), the answer is logged (`typed-sign-in`, with the host), never
with the name or password, and main is told at once for its notice
(`FrontDelegate`'s `sent`, with the site and the user name). As on
Linux; unchecked on a Mac.

```rust
fn answer_typed(
    challenge: &NSURLAuthenticationChallenge,
    nav: &RefCell<mako::ui::ViewNavigator>,
) -> Option<(mako::ui::TypedSignIn, Retained<NSURLCredential>)> {
    let space = challenge.protectionSpace();
    if space.isProxy() {
        return None;
    }
    let scheme = space.protocol().map(|p| p.to_string()).unwrap_or_default();
    let host = space.host().to_string();
    let port = u16::try_from(space.port()).ok().filter(|p| *p != 0);
    let typed = nav.borrow_mut().typed_sign_in(&scheme, &host, port, challenge.previousFailureCount() > 0)?;
    crate::testlog::event!("typed-sign-in", { "host": host });
    let credential = NSURLCredential::credentialWithUser_password_persistence(
        &NSString::from_str(&typed.name),
        &NSString::from_str(&typed.password),
        NSURLCredentialPersistence::ForSession,
    );
    Some((typed, credential))
}
```

A known limit: two challenges for the same space that come before the
first is answered (two protected images at once) show two boxes, one
after the other; a third that comes after the first box's OK is
answered from what it kept.

## Downloading

`fetch` downloads one file with the system's networking: an ephemeral
`NSURLSession` of its own, which keeps nothing of the web views' and
sends no WebKit User-Agent. It sends back the list's validators
(`Validators`, `wrapper/mod.md`) as the headers of a conditional request;
the session is new for each download and ephemeral, and the request
ignores any cached copy, so a 304 is the server's own answer and reaches
the delegate as one (expected of the URL loading system for a request
that carries its own conditional headers; unchecked). It returns at once;
`done` is called with what the server gave, or what went wrong, from the
session's own queue, which is why it must be `Send` (it only sends an
event to the event loop). As on Linux, the session's delegate
(`ListFetch`) refuses a redirect to anything but HTTPS before it is
followed, takes a 304 as the list as it was (`Fetched::Unchanged`) and a
200 as a changed list, with the `ETag` and `Last-Modified` the server
gave, refuses any other response, and reads the body as it arrives,
cancelling the task as soon as it passes `MAX_LIST_BYTES`. The session
keeps its delegate until it is invalidated, which
`finishTasksAndInvalidate` does once the task has ended. Seen on a Mac
(M5's session of 2026-11-21, step 182): the lists were downloaded and
installed. Unchecked on a Mac: the conditional request, and a 304 (step
188, not run).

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
    let fetch = ListFetch::alloc().set_ivars(FetchIvars {
        state: std::sync::Mutex::new(Fetch {
            body: Vec::new(),
            answer: None,
            failed: None,
            done: Some(Box::new(done)),
        }),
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
    session.dataTaskWithRequest(&request).resume();
    session.finishTasksAndInvalidate();
}
```

What a download has so far: the body, what the response said (none
until it comes: `Unchanged` for a 304, or the validators of a 200), why it
failed if it has, and `done`, taken out once the task ends.

```rust
type FetchDone = Box<dyn FnOnce(Result<super::Fetched, String>) + Send>;

struct Fetch {
    body: Vec<u8>,
    answer: Option<super::Fetched>,
    failed: Option<String>,
    done: Option<FetchDone>,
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
    #[name = "MakoListFetch"]
    #[ivars = FetchIvars]
    struct ListFetch;

    unsafe impl NSObjectProtocol for ListFetch {}

    unsafe impl NSURLSessionDelegate for ListFetch {}

    unsafe impl NSURLSessionTaskDelegate for ListFetch {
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
            let body = std::mem::take(&mut state.body);
            let outcome = match (state.failed.take(), error, state.answer.take()) {
                (Some(why), _, _) => Err(why),
                (None, Some(error), _) => Err(error.localizedDescription().to_string()),
                (None, None, Some(super::Fetched::Changed { validators, .. })) => {
                    Ok(super::Fetched::Changed { body, validators })
                }
                (None, None, Some(super::Fetched::Unchanged)) => Ok(super::Fetched::Unchanged),
                (None, None, None) => Err("no response".to_string()),
            };
            drop(state);
            done(outcome);
        }
    }

    unsafe impl NSURLSessionDataDelegate for ListFetch {
        #[unsafe(method(URLSession:dataTask:didReceiveResponse:completionHandler:))]
        unsafe fn response(
            &self,
            _session: &NSURLSession,
            _task: &objc2_foundation::NSURLSessionDataTask,
            response: &NSURLResponse,
            handler: &block2::DynBlock<dyn Fn(objc2_foundation::NSURLSessionResponseDisposition)>,
        ) {
            let http = response.downcast_ref::<NSHTTPURLResponse>();
            let status = http.map(|r| r.statusCode());
            let header = |name: &NSString| http.and_then(|r| r.valueForHTTPHeaderField(name)).map(|v| v.to_string());
            let answer = match status {
                Some(200) => Some(super::Fetched::Changed {
                    body: Vec::new(),
                    validators: super::Validators {
                        etag: header(ns_string!("ETag")),
                        last_modified: header(ns_string!("Last-Modified")),
                    },
                }),
                Some(304) => Some(super::Fetched::Unchanged),
                _ => None,
            };
            if let Some(answer) = answer {
                if let Ok(mut state) = self.ivars().state.lock() {
                    state.answer = Some(answer);
                }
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

## Ending a page at once

When the trust switch flips, every web page ends (D154), and on Linux its
web process is ended first, since a dropped view's page runs on until its
process handles the close (`linux.md`, "Ending a page at once"). WKWebView
has no public call that does it: `stopLoading` ends only loads, not
scripts (on Linux its counterpart changed nothing measured), a load of
`about:blank` replaces the page only when it commits, after the view is
gone, and the call that ends the web content process
(`_killWebContentProcess`) is private. So nothing is done here.

On macOS a page ends when its view is freed: WKWebView closes its page as
it goes (WebKit's `-[WKWebView dealloc]`), and the page's process then
drops it. The view is freed when `main.rs` drops wry's `WebView`, since
nothing of ours holds it past that ("In front of wry's delegates", "Who
holds it"). Before that was so (M5's Mac session of 2026-11-22, F8), no
page view was ever freed, and a page whose view a trust flip replaced, or
whose row was closed, ran on until quit, which by reading the code
explains the request a second "without end" of the 2026-11-21 session.
At M5's Mac session of 2026-11-22 (a test-hooks build of this design,
with a probe of each dropped view since removed), each view replaced by a
trust flip or whose row was closed was freed (`view-freed`, "Freed
views"): a flipped view 35 to 60 ms after it was dropped, a closed row's
at once: the flood page's requests (the manual check's step 190) stopped
in the second its row was closed, and a flipped page's view was freed
within about 60 ms. A row closed with a
prompt showing, and a trust flip under a prompt, ended the dialog with no
crash (step 135); and a download whose row was closed went on to the end
(Finished, the whole file). D154's claim that a page asks for nothing
once the switch flips holds on Linux (measured: `trust-switch-loads`);
on macOS a page may still ask for requests in the moment before its view
is freed and its process handles the close. Q33 still open: how many
it asks for after a flip, before its view goes, wasn't counted.

```rust
pub fn end_page(_view: &WebView) {}
```

`on_process_ended` hears nothing on macOS, as built: WebKit tells a
view's navigation delegate when its web content process ends
(`webViewWebContentProcessDidTerminate:`), and the delegate of one of
the browser's own views (the bar, the pane, the popup) is wry's own,
which the browser doesn't take over (a content view's, trusted or not,
is the front piece, "Building a content view"). So on the Mac a popup
whose process ends stays open and unanswering until the window loses
the keyboard or a press outside it closes it, where Linux closes it.
Known limit; it needs the browser's own views' delegate to be ours.

```rust
pub fn on_process_ended(_view: &WebView, _ended: impl Fn() + 'static) {}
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

Seen on a Mac (M5's session of 2026-11-22,
step 138, run with a confirm showing where the step asks for an alert): a
`kill -TERM` sent to the running browser made
it save (`navigator-saved`, then `quit`) and end within half a second.
Unchecked on a Mac: its exit status (step 138 started it with `open`, so
none was seen); and that a signal arriving before the event loop runs
works too, which relies on tao queuing the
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

## The appearance

The appearance the user chose (`ui::Appearance`, M6 T34) is the
application's `NSAppearance`, which every window inherits, and with it
each window's title bar, menus and sheets, every WKWebView's
`prefers-color-scheme`, and the system colours our own drawing uses
(`NSColor`'s, resolved as each view draws): `NSAppearanceNameAqua` for
light, `NSAppearanceNameDarkAqua` for dark, and none (nil) for the
system's, which the application then follows live, as before the
setting. tao 0.37 sets it so (`Window::set_theme`, whose macOS code sets
`NSApp.appearance`, public since macOS 10.14; tao's own words: the theme
"is app-wide and not specific to this window"), so the window passed
only reaches it. `system_appearance_changed` (tao's `ThemeChanged`,
which on the Mac comes as a window's effective appearance changes, by
the system or by this setting) does nothing: an appearance set holds
over the system's, and with none the application follows the system by
itself. `appearance_is_dark` is tao's reading of the theme now:
the one set, or for the system's the application's effective
appearance as tao read it then.

Unchecked on a Mac (not run here): that each of our pages, the title
bars and the menus turn at once with no restart, and that "the system's"
follows a later change of the system's own.

```rust
pub fn set_appearance(window: &Window, appearance: mako::ui::Appearance) {
    use tao::window::Theme;
    window.set_theme(match appearance {
        mako::ui::Appearance::System => None,
        mako::ui::Appearance::Light => Some(Theme::Light),
        mako::ui::Appearance::Dark => Some(Theme::Dark),
    });
}

pub fn system_appearance_changed(_window: &Window, _dark: bool, _appearance: mako::ui::Appearance) {}

pub fn appearance_is_dark(window: &Window) -> bool {
    window.theme() == tao::window::Theme::Dark
}
```

## The installed monospace fonts

`monospace_families` lists the font families `NSFontManager` has
(`availableFontFamilies`) of which a face is fixed-pitch
(`availableMembersOfFontFamily`, each member's first item its face's
name, asked `fontNamed:hasTraits:` with `NSFixedPitchFontMask`), for the
Settings window's Terminal font (`ui::font_families`, which puts
the families in order). The font manager answers from its own lists,
so no font is made to ask. It is the main thread's, where the Settings
window opens. The binding is `objc2-app-kit`'s `NSFontManager` feature
(Cargo.toml).

Unchecked on a Mac: which families it lists (whether SF Mono, which the
system keeps out of the font panel, is among them).

```rust
pub fn monospace_families() -> Vec<String> {
    use objc2_app_kit::{NSFontManager, NSFontTraitMask};
    use objc2_foundation::NSString;
    let Some(mtm) = MainThreadMarker::new() else { return Vec::new() };
    let manager = NSFontManager::sharedFontManager(mtm);
    let fixed_pitch = |family: &NSString| {
        manager.availableMembersOfFontFamily(family).is_some_and(|members| {
            members.iter().any(|member| {
                member
                    .firstObject()
                    .and_then(|name| name.downcast::<NSString>().ok())
                    .is_some_and(|name| manager.fontNamed_hasTraits(&name, NSFontTraitMask::FixedPitchFontMask))
            })
        })
    };
    manager.availableFontFamilies().iter().filter(|family| fixed_pitch(family)).map(|family| family.to_string()).collect()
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

Waking a Mac from sleep ran each registered check once
(M5's session of 2026-11-21, steps 180 and 181).

```rust
pub fn watch_wake(woke: impl Fn() + Send + 'static, listening: impl FnOnce(&'static str, bool) + 'static) {
    use objc2_app_kit::{NSWorkspace, NSWorkspaceDidWakeNotification};
    use objc2_foundation::{NSNotification, NSOperationQueue};
    let block: RcBlock<dyn Fn(NonNull<NSNotification>)> = RcBlock::new(move |_: NonNull<NSNotification>| woke());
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

## The menu bar

A Mac app's keyboard commands are its menus' key equivalents. AppKit
offers a key pressed with ⌘ to the window's views first
(`performKeyEquivalent:`), and only if none takes it, to the main menu,
whose matching item sends its action down the responder chain, to
whichever view has the keyboard. Every view here is built as a child of
the window (`build_as_child`), and wry's web view then refuses every key
equivalent (its `performKeyEquivalent:` answers NO for a child view, a
workaround of wry's for menu shortcuts), so the window hands each ⌘ key
to the main menu. With no main menu, ⌘C, ⌘V and ⌘Q did nothing (B40).
A side effect of wry's: a ⌘ key that a menu item takes never reaches the
page as a key press; one no item takes goes on to the view as a normal
key press.

So the browser has a menu bar, D180's, made with `muda`, Tauri's menu
crate (trusted after M5's T10 review): the app menu, then File, Edit,
View, History, Develop, Window and Help, Develop only while Show Develop
menu is on (below). The Mac's own items in it (the app
menu's, and Edit's Undo, Redo, Cut, Copy, Paste and Select All) are
muda's predefined items, which are AppKit's own: each editing item sends
AppKit's standard action (`undo:`, `redo:`,
`cut:`, `copy:`, `paste:`, `selectAll:`) with no target, so it goes to
the first responder, under the standard keys (⌘Z, ⇧⌘Z, ⌘X, ⌘C, ⌘V,
⌘A). The first responder is the view the browser gave the keyboard to
(`focus`): a page's WKWebView, the bar's (the address field) or the
terminal's, or a dialog's text field, and each does what the action asks
the way it does in any Mac app; WebKit turns `copy:` and `paste:` into
the page's own `copy` and `paste` events, so the terminal's paste still
goes through its check (D11, D36). These items are always enabled: muda
turns AppKit's automatic enabling off (`setAutoenablesItems(false)`), so
AppKit greys nothing itself. An item with nothing to act on (Copy with
nothing selected, say) does nothing, and AppKit beeps where no view in
the chain takes the action.
These predefined items handle their actions
themselves, so no menu event of theirs reaches the browser; the
browser's own items, below, send theirs.

Quit (⌘Q) is the browser's own item, not muda's predefined one (W5
task 10): it sends the browser's Quit command, which closes the window as
its close button does, asking about each file with unsaved edits first
(`main.md`, "Closing with unsaved edits"), and ends the loop once none is
left. AppKit's predefined Quit sends `terminate:` to the application,
which tao's application delegate carries out at once: the browser hears
of it only as the loop's end, too late to ask. Teaching tao's delegate
to ask (`applicationShouldTerminate:`) would mean adding a method to
another library's class, which the browser doesn't do (the Human,
2026-12-05). `terminate:` still comes from outside the menu (the Dock's
Quit, logging out): tao's delegate ends the loop, and the browser saves
there, asking nothing (`main.md`, "The event loop"). About
opens AppKit's standard About panel (`orderFrontStandardAboutPanelWithOptions:`)
with the browser's name and the version Cargo gives the package. The
items are titled with the name ("About Mako", "Quit Mako": `show` gives
Quit the title `ui::Ui::menu_items` does), since
muda would otherwise take the running program's name, which for a binary
outside an app bundle is its file's name. The app menu's own title is
never shown: macOS puts the application's name there.

The app menu is D180's: About, Settings… (below), then Services
(AppKit's own submenu, `services`), Hide Mako, Hide Others and Show All,
and Quit, each but Settings… and Quit muda's predefined item, AppKit's
own action. With AppKit's Quit, AppKit added Quit and Keep Windows
itself, as its alternate shown with Option (seen on a Mac: the record,
2026-11-22, requests 28 to 30); whether it still adds it beside the
browser's own Quit is unchecked on a Mac.

The browser's own commands (D166, D180) are items too, in the menus
D180 lists them in, after the app menu: File, Edit, View, History,
Develop (D289), Window and Help, as `ui::menus` lists them for the Mac, in the menu
bar's order; the Edit menu's (Find… and the rest) after the Mac's own
editing items and a separator, each item titled as the UI says and with its
command's key (`ui::chord`, as muda's accelerator, `accelerator`), and
its menu id the command's name (`ui::Command::name`). Choosing one, by
its key or the pointer, sends muda's menu event, which the handler set
here turns into the command (`Command::from_name`) and sends to the
event loop (`AppEvent::Command`), through the loop's proxy (muda wants a
handler it can call from any thread, so the proxy is held in a mutex,
though AppKit calls it on the main thread). `show` sets each item's title
and whether it is enabled, from `ui::Ui::menu_items`, which `main.rs`
calls after every change: greyed where it doesn't apply to the active
viewer (D180). A greyed item takes no key: AppKit passes a key whose item
is disabled on to the window's views.

Next and Previous row have two keys each (`ui::second_key`): the item
shows its first, ⇧⌘] and ⇧⌘[, and a hidden item after it carries the
second, ⌃Tab and ⌃⇧Tab, with the same id, so it sends the same command.
Safari's keyboard shortcuts page gives both keys for its tabs; that its
Window menu shows ⇧⌘] is the Human's ruling (2026-11-25), unchecked on a
Mac. AppKit draws no hidden item, but matches its key while
`allowsKeyEquivalentWhenHidden` is set (macOS 10.13 and later):
`hide_second_keys` sets it and hides them, after the menu bar is the
application's, since muda makes the menu bar's own copies of a
submenu's items only as the submenu is added to it. It finds them by
their keys: the menu's only items with ⌃ and Tab (`tests/mac_keys.rs`
checks that every Mac second key is one and no first key is). `show`
enables each hidden item while its second key is the browser's
(`MenuItemState::second_key`): greyed while a terminal is active, so ⌃Tab
goes on to the terminal, while ⇧⌘], whose item stays enabled, changes
rows from it; a ⌘ key an item takes never reaches the terminal or page
(above). Unchecked on a Mac. The Window menu is also
AppKit's windows menu (`set_as_windows_menu_for_nsapp`), so AppKit adds
its own items (the window list, and Minimize and the rest where it puts
them, unchecked); Minimize and Zoom are muda's predefined items before
Next and Previous row, and Bring All to Front after them. Two more of
the Mac's own: Paste and Match Style in Edit (muda's predefined, AppKit's
`pasteAsPlainText:`, which WebKit takes), and Enter Full Screen at the end of
View (muda's predefined, AppKit's `toggleFullScreen:`; if AppKit adds its
own as well, one goes: unchecked on a Mac), Clear Browsing Data… in
History, and the Help menu, which is AppKit's help menu
(`set_as_help_menu_for_nsapp`), so AppKit puts its menu search first in
it, with Keyboard Shortcuts below. The two items without a key open
their panels in the popup view (`main.md`, "The popup"), as on Linux.

The Develop menu (D289) sits between History and Window, Safari's
place for it, and is in the menu bar only while Show Develop menu is
on: it is built with the others but not added, and `show`, told the
setting each time, adds it at its place (`Menu::insert`) or takes it
out (`Menu::remove`), so while it is off its items' keys (⌥⌘I, ⌥⌘C,
⌥⌘U, ⌥⌘E, ⌥⌘T) are no item's, and go on to the view as any key no item
takes does. Its User Agent is a submenu of its own, its seven items in
it (`ui::level_rows`, `ui::nested_menus`, as the ☰ menu nests it). The
marked items (`ui::Command::marked`: Disable Caches and the User
Agent's) are muda's check items, `show` setting each one's check from
`MenuItemState::checked`; muda toggles a check item's mark itself as it
is chosen, so main tells the menus their state again after each such
command (`main.md`, "The browser's commands"). The three inspector items
are greyed while the active viewer isn't a web page (`ui::Ui::menu_items`,
D220). Unchecked on a Mac: all of it (written to match the other items
here, never compiled or run on a Mac), and whether muda's insert after
`init_for_nsapp` shows the menu in the running menu bar at once.

Settings… and Quit (D180, W5 task 10) are the app menu's own items
(`ui::APP_MENU`): Settings… after About and a separator, with ⌘,
(`ui::chord`), then a separator and AppKit's own items (above), then a
separator and Quit, with ⌘Q, last, where AppKit's was; each titled and
greyed as the others are (`show`; Quit always applies).

`muda` is in `Cargo.toml` for macOS only, with none of its features: its
one default feature is its GTK backend, for Linux, and its AppKit backend
is always on, on macOS. Linux has no menu bar: its menu is the bar's ☰
menu, a view of the browser's own (D180; `main.md`, "The popup"). The
Mac's bar has the ☰ button too, but its menus are this menu bar's: there
☰ opens the Settings window, as Settings… here does (`ui::MenuButton`).
While the Settings window has the keyboard, the menu bar still sends
its commands to main, which acts on the browser's window, bringing it
to the front, but for Close row's ⌘W, which closes the Settings window,
as Safari's ⌘W closes its Settings, and does nothing while its folder
chooser's sheet is up (`ui::settings_route`; unchecked on a Mac).

The Window and Help menus are made AppKit's windows menu and help menu
only once the menu bar is the application's (`init_for_nsapp`): muda
finds the submenu's menu through the application's main menu
(`resolve_ns_menu_for_nsapp`, in muda's AppKit backend), and before
then does nothing, silently. The window's automatic tabs are off
(`NSWindow`'s `allowsAutomaticWindowTabbing`, public API, set before the
window is made): with them on AppKit adds Show Tab Bar, Show All Tabs,
Merge All Windows and the rest to the View and Window menus, items D180
doesn't list, for windows Mako doesn't have (its rows are its tabs).
tao offers the same switch on its window builder; set here, it sits with
the menus it is for.

`menu_bar` is called once, from `main` on the main thread, after the
event loop and its proxy are made (so tao has set up the application),
and before it runs. The menu bar lasts as long as the `MenuBar` it
returns, and its clones (the browser holds one, to grey its items): muda
takes the menu off the application when its last handle goes, and
About's panel reads the item's details through a weak reference. `main`
keeps it until the process ends. A failure to build the menus is the
browser failing to start, as for the window: muda fails only on a key it
can't parse, and every key here is one its table maps (`accelerator`).

Seen on a Mac, with AppKit's predefined Quit before W5 task 10: the
menu's Quit saved and quit, with no crash report (M5's session of
2026-11-21, step 164: the hop row's changed address was kept); ⌘A, ⌘C,
⌘X, ⌘V and ⌘Z work in a prompt's field, and in a sign-in box's password
field ⌘C copied nothing (2026-11-22, step 162); ⌘A and ⌘V work in
the address field (2026-11-21, step 106); the keys work in a page's
field and in the terminal (2026-11-22, steps 159 and 161); and the app
menu reads "About Mako" and "Quit Mako" (2026-11-22, requests 28 to 30).
Unchecked on a Mac: the browser's own Quit item (W5 task 10: written to
match the other items here, never compiled or run on a Mac), its ⌘Q,
its question about unsaved edits, Cancel keeping the browser, and
quitting at once with none; and the browser's own items: their
accelerators, their greying, their events reaching the loop, and a
greyed item's key going on to the view (step 217).

```rust
#[derive(Clone)]
pub struct MenuBar {
    menu: muda::Menu,
    items: Vec<(mako::ui::Command, muda::MenuItem)>,
    checks: Vec<(mako::ui::Command, muda::CheckMenuItem)>,
    seconds: Vec<(mako::ui::Command, muda::MenuItem)>,
    develop: Option<(muda::Submenu, usize)>,
    develop_shown: std::rc::Rc<std::cell::Cell<bool>>,
}

pub fn menu_bar(name: &str, proxy: tao::event_loop::EventLoopProxy<super::AppEvent>) -> MenuBar {
    use mako::ui::{MenuRow, System};
    use muda::{AboutMetadataBuilder, CheckMenuItem, Menu, MenuItem, PredefinedMenuItem, Submenu};
    let about = AboutMetadataBuilder::new()
        .name(Some(name))
        .version(Some(env!("CARGO_PKG_VERSION")))
        .build();
    let (mut items, mut checks, mut seconds) = (Vec::new(), Vec::new(), Vec::new());
    let app = Submenu::with_items(
        name,
        true,
        &[&PredefinedMenuItem::about(Some(&format!("About {name}")), Some(about)), &PredefinedMenuItem::separator()],
    )
    .expect("app menu");
    let quit = mako::ui::Command::Quit;
    let mut own = |command: mako::ui::Command| {
        let item = MenuItem::with_id(command.name(), command.name(), false, mako::ui::chord(System::Mac, command).map(accelerator));
        app.append(&item).expect("menu item");
        items.push((command, item));
    };
    for command in mako::ui::APP_MENU.iter().filter(|&&c| c != quit) {
        own(*command);
    }
    for item in [
        PredefinedMenuItem::separator(),
        PredefinedMenuItem::services(None),
        PredefinedMenuItem::separator(),
        PredefinedMenuItem::hide(Some(&format!("Hide {name}"))),
        PredefinedMenuItem::hide_others(None),
        PredefinedMenuItem::show_all(None),
        PredefinedMenuItem::separator(),
    ] {
        app.append(&item).expect("app menu item");
    }
    if mako::ui::APP_MENU.contains(&quit) {
        own(quit);
    }
    let edit = Submenu::with_items(
        "Edit",
        true,
        &[
            &PredefinedMenuItem::undo(None),
            &PredefinedMenuItem::redo(None),
            &PredefinedMenuItem::separator(),
            &PredefinedMenuItem::cut(None),
            &PredefinedMenuItem::copy(None),
            &PredefinedMenuItem::paste(None),
            &PredefinedMenuItem::paste_and_match_style(None),
            &PredefinedMenuItem::select_all(None),
        ],
    )
    .expect("Edit menu");
    let menu = Menu::with_items(&[&app]).expect("menu bar");
    let (mut windows, mut help, mut develop) = (None, None, None);
    let mut add = |submenu: &Submenu, command: mako::ui::Command| {
        let key = mako::ui::chord(System::Mac, command).map(accelerator);
        if command.marked() {
            let item = CheckMenuItem::with_id(command.name(), command.name(), false, false, key);
            submenu.append(&item).expect("menu item");
            checks.push((command, item));
            return;
        }
        let item = MenuItem::with_id(command.name(), command.name(), false, key);
        submenu.append(&item).expect("menu item");
        items.push((command, item));
        if let Some(key) = mako::ui::second_key(System::Mac, command) {
            let hidden = MenuItem::with_id(command.name(), command.name(), false, Some(accelerator(key)));
            submenu.append(&hidden).expect("menu item");
            seconds.push((command, hidden));
        }
    };
    for (title, entries) in mako::ui::menus(System::Mac) {
        let submenu = if *title == "Edit" { edit.clone() } else { Submenu::new(*title, true) };
        if *title == "Edit" {
            submenu.append(&PredefinedMenuItem::separator()).expect("separator");
        }
        if *title == "Window" {
            submenu.append(&PredefinedMenuItem::minimize(None)).expect("Minimize");
            submenu.append(&PredefinedMenuItem::maximize(None)).expect("Zoom");
            submenu.append(&PredefinedMenuItem::separator()).expect("separator");
        }
        let nested = mako::ui::nested_menus(entries);
        for row in mako::ui::level_rows(entries) {
            match row {
                None => submenu.append(&PredefinedMenuItem::separator()).expect("separator"),
                Some(MenuRow::Item(command)) => add(&submenu, command),
                Some(MenuRow::Opens(inner)) => {
                    let own = Submenu::new(inner, true);
                    for &command in nested.iter().filter(|(t, _)| *t == inner).flat_map(|(_, commands)| commands) {
                        add(&own, command);
                    }
                    submenu.append(&own).expect("submenu");
                }
            }
        }
        if *title == "View" {
            submenu.append(&PredefinedMenuItem::separator()).expect("separator");
            submenu.append(&PredefinedMenuItem::fullscreen(None)).expect("Enter Full Screen");
        }
        if *title == "Window" {
            submenu.append(&PredefinedMenuItem::separator()).expect("separator");
            submenu.append(&PredefinedMenuItem::bring_all_to_front(None)).expect("Bring All to Front");
        }
        if *title == "Develop" {
            // Added by `show` while Show Develop menu is on, at its place.
            develop = Some((submenu, menu.items().len()));
            continue;
        }
        menu.append(&submenu).expect("menu");
        match *title {
            "Window" => windows = Some(submenu),
            "Help" => help = Some(submenu),
            _ => {}
        }
    }
    let proxy = std::sync::Mutex::new(proxy);
    muda::MenuEvent::set_event_handler(Some(move |event: muda::MenuEvent| {
        if let Some(command) = mako::ui::Command::from_name(event.id().as_ref()) {
            if let Ok(proxy) = proxy.lock() {
                let _ = proxy.send_event(super::AppEvent::Command(command));
            }
        }
    }));
    menu.init_for_nsapp();
    hide_second_keys();
    if let Some(windows) = windows {
        windows.set_as_windows_menu_for_nsapp();
    }
    if let Some(help) = help {
        help.set_as_help_menu_for_nsapp();
    }
    if let Some(mtm) = MainThreadMarker::new() {
        objc2_app_kit::NSWindow::setAllowsAutomaticWindowTabbing(false, mtm);
    }
    MenuBar { menu, items, checks, seconds, develop, develop_shown: std::rc::Rc::new(std::cell::Cell::new(false)) }
}

fn hide_second_keys() {
    use objc2_app_kit::NSEventModifierFlags as F;
    unsafe {
        let app: *mut AnyObject = msg_send![objc2::class!(NSApplication), sharedApplication];
        let bar: *mut AnyObject = msg_send![app, mainMenu];
        if bar.is_null() {
            return;
        }
        let menus: isize = msg_send![bar, numberOfItems];
        for m in 0..menus {
            let top: *mut AnyObject = msg_send![bar, itemAtIndex: m];
            let menu: *mut AnyObject = msg_send![top, submenu];
            if menu.is_null() {
                continue;
            }
            let count: isize = msg_send![menu, numberOfItems];
            for i in 0..count {
                let item: *mut AnyObject = msg_send![menu, itemAtIndex: i];
                let key: *mut NSString = msg_send![item, keyEquivalent];
                let mask: F = msg_send![item, keyEquivalentModifierMask];
                if !key.is_null() && (*key).to_string() == "\t" && mask.contains(F::Control) {
                    let _: () = msg_send![item, setHidden: true];
                    let _: () = msg_send![item, setAllowsKeyEquivalentWhenHidden: true];
                }
            }
        }
    }
}

impl MenuBar {
    pub fn show(&self, states: &[mako::ui::MenuItemState], develop: bool) {
        if let Some((submenu, at)) = self.develop.as_ref().filter(|_| self.develop_shown.get() != develop) {
            let done = if develop { self.menu.insert(submenu, *at) } else { self.menu.remove(submenu) };
            if done.is_ok() {
                self.develop_shown.set(develop);
            }
        }
        for state in states {
            if let Some((_, item)) = self.checks.iter().find(|(c, _)| *c == state.command) {
                if item.text() != state.title {
                    item.set_text(state.title);
                }
                if item.is_enabled() != state.enabled {
                    item.set_enabled(state.enabled);
                }
                if item.is_checked() != state.checked.unwrap_or(false) {
                    item.set_checked(state.checked.unwrap_or(false));
                }
            }
            if let Some((_, item)) = self.items.iter().find(|(c, _)| *c == state.command) {
                if item.text() != state.title {
                    item.set_text(state.title);
                }
                if item.is_enabled() != state.enabled {
                    item.set_enabled(state.enabled);
                }
            }
            if let Some((_, hidden)) = self.seconds.iter().find(|(c, _)| *c == state.command) {
                if hidden.is_enabled() != state.second_key {
                    hidden.set_enabled(state.second_key);
                }
            }
        }
    }
}
```

`accelerator` is a key as muda's accelerator: a command's key (every
command has one on the Mac but Clear Browsing Data… and Keyboard
Shortcuts, as in Safari; `ui::chord`, the Mac's) or its second key
(`ui::second_key`). Its modifiers are muda's (⌘ is `META`, muda's name
for it), its key the physical key that types it on a US layout (muda's
`Code`; muda gives AppKit the character, so AppKit matches it on the
user's layout). A key with Shift keeps it as a modifier: ⇧⌘] is
`BracketRight` with Shift and ⌘, which muda gives AppKit as the key
equivalent `]` with the ⇧⌘ mask (muda 0.21.2's AppKit backend, read),
and AppKit draws it as ⇧⌘], as `ui::key_label` writes it. The other way
AppKit takes it, `}` with ⌘ alone (what ⇧] types on a US layout),
AppKit draws as ⌘}, and on a layout where `}` isn't ⇧] it would be
another key. Whether AppKit matches `]` with ⇧⌘ when ⇧] types `}` is
unchecked on a Mac; if it doesn't, muda's key accelerator
(`KeyAccelerator`, `}` with ⌘) is the fallback. Every character a Mac
key uses has its arm here: a missing one would end the browser at
launch as the menu bar is built, so `tests/mac_keys.rs` reads this
block on any system and checks it against `ui::chord` and
`ui::second_key` (M6 T16's review: ⌘D had none).

```rust
fn accelerator(chord: mako::ui::Chord) -> muda::accelerator::Accelerator {
    use mako::ui::Key;
    use muda::accelerator::{Accelerator, Code, Modifiers};
    let mut mods = Modifiers::empty();
    for (on, m) in [
        (chord.mods.ctrl, Modifiers::CONTROL),
        (chord.mods.shift, Modifiers::SHIFT),
        (chord.mods.alt, Modifiers::ALT),
        (chord.mods.command, Modifiers::META),
    ] {
        if on {
            mods |= m;
        }
    }
    let code = match chord.key {
        Key::Tab => Code::Tab,
        Key::Escape => Code::Escape,
        Key::Left => Code::ArrowLeft,
        Key::Right => Code::ArrowRight,
        Key::Home => Code::Home,
        Key::PageUp => Code::PageUp,
        Key::PageDown => Code::PageDown,
        Key::Char('t') => Code::KeyT,
        Key::Char('o') => Code::KeyO,
        Key::Char('i') => Code::KeyI,
        Key::Char('c') => Code::KeyC,
        Key::Char('u') => Code::KeyU,
        Key::Char('l') => Code::KeyL,
        Key::Char('w') => Code::KeyW,
        Key::Char('r') => Code::KeyR,
        Key::Char('h') => Code::KeyH,
        Key::Char('p') => Code::KeyP,
        Key::Char('s') => Code::KeyS,
        Key::Char('q') => Code::KeyQ,
        Key::Char('f') => Code::KeyF,
        Key::Char('g') => Code::KeyG,
        Key::Char('e') => Code::KeyE,
        Key::Char('d') => Code::KeyD,
        Key::Char('y') => Code::KeyY,
        Key::Char('b') => Code::KeyB,
        Key::Char('=') => Code::Equal,
        Key::Char('-') => Code::Minus,
        Key::Char('0') => Code::Digit0,
        Key::Char('.') => Code::Period,
        Key::Char('[') => Code::BracketLeft,
        Key::Char(']') => Code::BracketRight,
        Key::Char(',') => Code::Comma,
        Key::Char(other) => unreachable!("no Mac key is {other:?} (ui::chord)"),
    };
    Accelerator::new(mods, code)
}
```
