//! Linux (WebKitGTK) specifics.
//!
//! Views are placed in a `gtk::Fixed` inside tao's window, which wry
//! positions with `set_bounds`. Content rules use WebKitGTK's user content
//! filters, which have no safe binding in the webkit2gtk crate, so a small,
//! contained amount of FFI is used here.

use std::cell::Cell;
use std::ffi::{c_void, CString};
use std::path::Path;
use std::ptr;
use std::rc::Rc;

use gtk::glib::translate::ToGlibPtr;
use gtk::glib::object::{Cast, ObjectType};
use gtk::prelude::*;
use gtk::{gio, glib};
use tao::platform::unix::WindowExtUnix;
use tao::window::Window;
use untitled::navigation::NavInfo;
use webkit2gtk::{
    LoadEvent, NavigationType, BackForwardListExt, BackForwardListItemExt, NavigationPolicyDecision, NavigationPolicyDecisionExt,
    PolicyDecisionExt, PolicyDecisionType, SettingsExt, URIRequestExt, WebViewExt,
};
use wry::{WebView, WebViewBuilder, WebViewBuilderExtUnix, WebViewExtUnix};

/// The container the views are placed in.
pub struct Container {
    fixed: gtk::Fixed,
}

impl Container {
    pub fn new(window: &std::rc::Rc<Window>) -> Container {
        let fixed = gtk::Fixed::new();
        let vbox = window.default_vbox().expect("tao provides a default vbox");
        vbox.pack_start(&fixed, true, true, 0);
        fixed.show_all();
        Container { fixed }
    }

    pub fn build(&self, builder: WebViewBuilder) -> wry::Result<WebView> {
        builder.build_gtk(&self.fixed)
    }
}

/// Settings every content view gets: no page-requested full screen (D20),
/// and `window.close()` can't destroy the view.
pub fn harden_content_view(view: &WebView) {
    let webview = view.webview();
    if let Some(settings) = WebViewExt::settings(&webview) {
        settings.set_enable_fullscreen(false);
    }
    // wry answers a page's window.close() by destroying the view. Remove
    // every handler of the view's "close" signal so the request is ignored.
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

/// Puts the browser's own navigation check on the view, using WebKit's
/// policy hook directly because it says whether a navigation is a redirect.
/// Applies to every frame's navigations; new-window requests are left to
/// wry's handler.
pub fn install_navigation_hook(view: &WebView, check: impl Fn(String, NavInfo) -> bool + 'static) {
    view.webview().connect_decide_policy(move |_webview, decision, kind| {
        if kind != PolicyDecisionType::NavigationAction {
            return false;
        }
        let Some(navigation) = decision.dynamic_cast_ref::<NavigationPolicyDecision>() else {
            decision.ignore();
            return true;
        };
        let Some(mut action) = navigation.navigation_action() else {
            decision.ignore();
            return true;
        };
        let Some(uri) = action.request().and_then(|r| r.uri()) else {
            decision.ignore();
            return true;
        };
        let is_form = matches!(
            action.navigation_type(),
            NavigationType::FormSubmitted | NavigationType::FormResubmitted
        );
        let info = NavInfo { is_redirect: Some(action.is_redirect()), is_form: Some(is_form) };
        if check(uri.to_string(), info) {
            decision.use_();
        } else {
            decision.ignore();
        }
        true
    });
}

/// The main frame's load events the navigation check follows.
pub enum MainLoad {
    Started(String),
    Redirected(String),
}

/// Follows the main frame's load (WebKitGTK reports load-changed for the
/// main frame only).
pub fn install_main_load_hook(view: &WebView, on: impl Fn(MainLoad) + 'static) {
    view.webview().connect_load_changed(move |webview, event| {
        let uri = webview.uri().map(|u| u.to_string()).unwrap_or_default();
        match event {
            LoadEvent::Started => on(MainLoad::Started(uri)),
            LoadEvent::Redirected => on(MainLoad::Redirected(uri)),
            _ => {}
        }
    });
}

/// The URL back (or forward) would go to, if any.
pub fn history_url(view: &WebView, back: bool) -> Option<String> {
    let list = view.webview().back_forward_list()?;
    let item = if back { list.back_item() } else { list.forward_item() }?;
    item.uri().map(|u| u.to_string())
}

/// Places a view in its `gtk::Fixed` parent. wry's `set_bounds` only gives
/// the view a temporary allocation there, which GTK's next layout pass
/// undoes, so the position and size request are set here.
pub fn place(view: &WebView, x: i32, y: i32, width: i32, height: i32) {
    let webview = view.webview();
    if let Some(fixed) = webview.parent().and_then(|p| p.downcast::<gtk::Fixed>().ok()) {
        fixed.move_(&webview, x, y);
    }
    webview.set_size_request(width, height);
    webview.queue_resize();
}

/// Stops the current load.
pub fn stop(view: &WebView) {
    view.webview().stop_loading();
}

struct SaveState {
    done: Cell<bool>,
    filter: Cell<*mut webkit2gtk_sys::WebKitUserContentFilter>,
    error: Cell<Option<String>>,
}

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
    if !error.is_null() {
        let message = std::ffi::CStr::from_ptr((*error).message).to_string_lossy().into_owned();
        state.error.set(Some(message));
        glib::ffi::g_error_free(error);
    }
    state.filter.set(filter);
    state.done.set(true);
}

/// The compiled content rules, applied to every content view before it
/// loads anything.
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

/// Compiles the content rules once. Blocks until WebKit has compiled them.
pub fn compile_content_rules(rules_json: &str, store_dir: &Path) -> Result<ContentRules, String> {
    std::fs::create_dir_all(store_dir).map_err(|e| e.to_string())?;
    let path = CString::new(store_dir.to_string_lossy().as_bytes()).map_err(|e| e.to_string())?;
    let identifier = CString::new("untitled-request-policy").unwrap();
    let bytes = glib::Bytes::from(rules_json.as_bytes());
    let state = Rc::new(SaveState { done: Cell::new(false), filter: Cell::new(ptr::null_mut()), error: Cell::new(None) });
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
        let deadline = std::time::Instant::now() + super::RULES_TIMEOUT;
        while !state.done.get() {
            if std::time::Instant::now() > deadline {
                // The callback still holds a pointer to `state`; leak it so
                // a late callback writes to live memory. The browser exits.
                std::mem::forget(state);
                glib::gobject_ffi::g_object_unref(store as *mut _);
                return Err("content rules took too long to compile".into());
            }
            context.iteration(false);
            std::thread::sleep(std::time::Duration::from_millis(1));
        }
        glib::gobject_ffi::g_object_unref(store as *mut _);
        if let Some(message) = state.error.take() {
            return Err(message);
        }
        let filter = state.filter.get();
        if filter.is_null() {
            return Err("content rules did not compile".into());
        }
        Ok(ContentRules { filter })
    }
}
