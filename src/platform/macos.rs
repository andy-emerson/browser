//! macOS (WKWebView) specifics.
//!
//! Views are children of the tao window. Content rules use
//! `WKContentRuleListStore`, which compiles the same JSON as WebKitGTK.

use std::cell::{Cell, RefCell};
use std::path::Path;
use std::rc::Rc;

use block2::RcBlock;
use objc2::rc::Retained;
use objc2::MainThreadMarker;
use objc2_foundation::{NSDate, NSError, NSRunLoop, NSString};
use objc2_web_kit::{WKContentRuleList, WKContentRuleListStore};
use tao::window::Window;
use wry::{WebView, WebViewBuilder, WebViewExtMacOS};

/// The container the views are placed in: the window itself.
pub struct Container<'w> {
    window: &'w Window,
}

impl<'w> Container<'w> {
    pub fn new(window: &'w Window) -> Container<'w> {
        Container { window }
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        builder.build_as_child(self.window)
    }
}

/// Settings every content view gets: no page-requested full screen (D20).
pub fn harden_content_view(view: &WebView) {
    let webview = view.webview();
    unsafe {
        let preferences = webview.configuration().preferences();
        preferences.setElementFullscreenEnabled(false);
    }
}

/// Stops the current load.
pub fn stop(view: &WebView) {
    unsafe { view.webview().stopLoading() };
}

/// Compiles the content rules and adds them to a content view. Blocks until
/// WebKit has compiled them, so no page loads before the rules apply.
/// `store_dir` is unused on macOS: WebKit keeps compiled lists itself.
pub fn install_content_rules(view: &WebView, rules_json: &str, _store_dir: &Path) -> Result<(), String> {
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
    while !done.get() {
        let until = NSDate::dateWithTimeIntervalSinceNow(0.02);
        run_loop.runUntilDate(&until);
    }
    let list = result.borrow_mut().take().unwrap_or(Err("no result".into()))?;
    unsafe {
        view.webview().configuration().userContentController().addContentRuleList(&list);
    }
    Ok(())
}
