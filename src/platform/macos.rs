//! macOS (WKWebView) specifics.
//!
//! Views are children of the tao window. Content rules use
//! `WKContentRuleListStore`, which compiles the same JSON as WebKitGTK.

use std::cell::{Cell, RefCell};
use std::path::Path;
use std::rc::Rc;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::runtime::NSObjectProtocol;
use objc2::{sel, MainThreadMarker};
use objc2_foundation::{ns_string, NSDate, NSError, NSKeyValueCoding, NSNumber, NSRunLoop, NSString};
use objc2_web_kit::{WKContentRuleList, WKContentRuleListStore};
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
    let done = Rc::new(Cell::new(false));
    let result: Rc<RefCell<Option<Result<Retained<WKContentRuleList>, String>>>> = Rc::new(RefCell::new(None));
    let block: RcBlock<dyn Fn(*mut WKContentRuleList, *mut NSError)> = {
        let done = done.clone();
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
            done.set(true);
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
    while !done.get() {
        if std::time::Instant::now() > deadline {
            return Err("content rules took too long to compile".into());
        }
        let until = NSDate::dateWithTimeIntervalSinceNow(0.02);
        run_loop.runUntilDate(&until);
    }
    let list = result.borrow_mut().take().unwrap_or(Err("no result".into()))?;
    Ok(ContentRules { list })
}
