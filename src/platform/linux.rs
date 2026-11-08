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
        // A navigation the engine doesn't describe is refused.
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

/// Keeps the handlers that report a view's address and history changes;
/// they live as long as the view, so there is nothing to hold.
pub struct UrlWatch;

/// Calls `on_change` when the view's address changes, including changes a
/// page makes without loading (history.pushState, a hash change), and when
/// its history changes (a pushState to the same address).
///
/// WebKit changes the address and history before it reports the load start
/// or commit that goes with them, so changes are reported once GTK is idle,
/// after those reports (see `install_main_load_hook` and wry's page-load
/// handler): a page still loading is never shown as if it had committed.
pub fn install_url_watch(view: &WebView, on_change: impl Fn() + 'static) -> UrlWatch {
    let webview = view.webview();
    let on_change = Rc::new(on_change);
    let later = move || {
        let on_change = on_change.clone();
        glib::idle_add_local_once(move || on_change());
    };
    let on_uri = later.clone();
    webview.connect_uri_notify(move |_| on_uri());
    // The webkit2gtk crate doesn't bind the list's "changed" signal.
    if let Some(list) = webview.back_forward_list() {
        list.connect_local("changed", false, move |_| {
            later();
            None
        });
    }
    UrlWatch
}

/// Wakes the event loop at `deadline`. tao's GTK loop doesn't: for
/// `ControlFlow::WaitUntil` it blocks in GTK until the next GTK event, which
/// on an idle window can be seconds away. A one-shot GLib timeout is that
/// event. Calls with the deadline already armed add nothing.
///
/// If the timeout fires before the deadline, tao doesn't call the handler (it
/// blocks again), so the timeout itself arms the next one for what remains.
/// A timeout for a deadline since replaced does nothing: the replacement has
/// its own.
pub fn wake_at(deadline: std::time::Instant) {
    use std::time::{Duration, Instant};
    thread_local! {
        /// The deadline whose timeout is armed and hasn't yet fired.
        static ARMED: Cell<Option<Instant>> = const { Cell::new(None) };
    }
    fn arm(deadline: Instant) {
        // GLib counts whole milliseconds; rounding up usually saves a second
        // timeout, but an early one is handled either way.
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

/// Stops the current load.
pub fn stop(view: &WebView) {
    view.webview().stop_loading();
}

/// The compiled filter, or why it didn't compile, once WebKit has finished.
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
        let deadline = std::time::Instant::now() + super::RULES_TIMEOUT;
        let outcome = loop {
            if let Some(outcome) = state.take() {
                break outcome;
            }
            if std::time::Instant::now() > deadline {
                // The callback still holds a pointer to `state`; leak it so
                // a late callback writes to live memory. The browser exits.
                std::mem::forget(state);
                glib::gobject_ffi::g_object_unref(store as *mut _);
                return Err("content rules took too long to compile".into());
            }
            context.iteration(false);
            std::thread::sleep(std::time::Duration::from_millis(1));
        };
        glib::gobject_ffi::g_object_unref(store as *mut _);
        let filter = outcome?;
        if filter.is_null() {
            return Err("content rules did not compile".into());
        }
        Ok(ContentRules { filter })
    }
}
