//! macOS (WKWebView) specifics.
//!
//! Views are children of the tao window. Content rules use
//! `WKContentRuleListStore`, which compiles the same JSON as WebKitGTK.

use std::cell::RefCell;
use std::ffi::c_void;
use std::path::Path;
use std::rc::Rc;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::runtime::{AnyObject, NSObject, NSObjectProtocol};
use objc2::{define_class, msg_send, sel, AllocAnyThread, DefinedClass, MainThreadMarker};
use objc2_foundation::{
    ns_string, NSDate, NSDictionary, NSError, NSKeyValueChangeKey, NSKeyValueCoding, NSKeyValueObservingOptions,
    NSNumber, NSObjectNSKeyValueObserverRegistration, NSRunLoop, NSString,
};
use objc2_web_kit::{WKContentRuleList, WKContentRuleListStore, WKWebView};
use tao::window::Window;
use wry::{WebView, WebViewBuilder, WebViewExtMacOS};

/// The container the views are placed in: the window itself.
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

/// Settings every content view gets: no page-requested full screen (D20).
///
/// wry turns element full screen on for every view, so this turns it off
/// again, the same way wry set it: the public setter on macOS 12.3 and later,
/// the `fullScreenEnabled` key before that. Unchecked on a Mac: whether the
/// preferences reached through `configuration()` are the view's live ones.
/// The manual check covers it.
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

/// The URL back (or forward) would go to, if any.
pub fn history_url(view: &WebView, back: bool) -> Option<String> {
    unsafe {
        let list = view.webview().backForwardList();
        let item = if back { list.backItem() } else { list.forwardItem() }?;
        Some(item.URL().absoluteString()?.to_string())
    }
}

/// On macOS wry's `set_bounds` places the view; nothing more is needed.
pub fn place(_view: &WebView, _x: i32, _y: i32, _width: i32, _height: i32) {}

/// The WKWebView properties whose changes `install_url_watch` reports.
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

    /// NSKeyValueObserving: only `WATCHED` keys of `webview` are observed.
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

/// Observes a view's address and history while it lives; dropping it stops
/// the observation (KVO doesn't retain its observers).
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

/// Calls `on_change` when the view's address changes, including changes a
/// page makes without loading (history.pushState, a hash change), and when
/// it can newly go back or forward. Uses key-value observation of
/// WKWebView's `URL`, `canGoBack` and `canGoForward`. Unchecked on a Mac.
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

/// Nothing to do on macOS: tao's loop wakes itself for
/// `ControlFlow::WaitUntil`.
pub fn wake_at(_deadline: std::time::Instant) {}

/// Stops the current load.
pub fn stop(view: &WebView) {
    unsafe { view.webview().stopLoading() };
}

/// The compiled content rules, applied to every content view before it
/// loads anything.
pub struct ContentRules {
    list: Retained<WKContentRuleList>,
}

impl ContentRules {
    pub fn apply(&self, view: &WebView) -> Result<(), String> {
        // wry's handle on the view's live user content controller.
        unsafe { view.manager().addContentRuleList(&self.list) };
        Ok(())
    }
}

/// Compiles the content rules once. Blocks until WebKit has compiled them.
/// `store_dir` is unused on macOS: WebKit keeps compiled lists itself.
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
    let deadline = std::time::Instant::now() + super::RULES_TIMEOUT;
    loop {
        if let Some(outcome) = result.take() {
            return Ok(ContentRules { list: outcome? });
        }
        if std::time::Instant::now() > deadline {
            return Err("content rules took too long to compile".into());
        }
        let until = NSDate::dateWithTimeIntervalSinceNow(0.02);
        run_loop.runUntilDate(&until);
    }
}
