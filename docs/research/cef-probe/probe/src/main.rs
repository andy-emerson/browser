//! CEF probe: throwaway. Alloy style, Views framework, Linux first.
//!
//! Every handler logs a line starting `PROBE ` to stdout; the run scripts read them.
//!
//! Switches (all optional):
//!   --url=<u>          window 1 (default about:blank)
//!   --url2=<u>         a second window, in the other request context
//!   --ctx1=saved|mem   request context of window 1 (default saved); window 2 gets the other
//!   --block-ctx=saved|mem|none   which context gets the content-blocking handler (default none)
//!   --rule=<easylist rule>       default `||localhost^$script`
//!   --root=<dir>       root_cache_path (default /home/claude/cef-probe-run/root)
//!   --port=<n>         remote_debugging_port
//!   --devtools         ShowDevTools for window 1 after its first load
//!   --find=<text>      Find for window 1 after its first load
//!   --dl-dir=<dir>     where downloads go (default /home/claude/cef-probe-run/dl)
//!   --pause-at=<pct>   pause a download once it passes this percentage, resume 3 s later (default 30)

use cef::*;
use std::cell::RefCell;
use std::io::Write;
use std::sync::{Mutex, OnceLock};

fn log(s: &str) {
    let mut o = std::io::stdout().lock();
    let _ = writeln!(o, "PROBE {s}");
    let _ = o.flush();
}

fn switch(name: &str) -> String {
    let cl = command_line_get_global().unwrap();
    CefString::from(&cl.switch_value(Some(&CefString::from(name)))).to_string()
}
fn has_switch(name: &str) -> bool {
    command_line_get_global().unwrap().has_switch(Some(&CefString::from(name))) != 0
}

// ---- a one-rule EasyList matcher: `||host^` with optional `$script`, `$image`, `$third-party`
#[derive(Clone, Debug)]
struct Rule {
    host: String,
    script_only: bool,
    image_only: bool,
}
fn parse_rule(r: &str) -> Rule {
    let (pat, opts) = r.split_once('$').unwrap_or((r, ""));
    let host = pat.trim_start_matches("||").trim_end_matches('^').to_string();
    Rule {
        host,
        script_only: opts.split(',').any(|o| o == "script"),
        image_only: opts.split(',').any(|o| o == "image"),
    }
}
fn rule_matches(rule: &Rule, url: &str, rt: ResourceType) -> bool {
    let after = url.split_once("://").map(|x| x.1).unwrap_or("");
    let hostport = after.split(['/', '?', '#']).next().unwrap_or("");
    let host = hostport.rsplit_once(':').map(|x| x.0).unwrap_or(hostport);
    let host_ok = host == rule.host || host.ends_with(&format!(".{}", rule.host));
    let type_ok = (!rule.script_only || rt == ResourceType::SCRIPT)
        && (!rule.image_only || rt == ResourceType::IMAGE);
    host_ok && type_ok
}

static RULE: OnceLock<Rule> = OnceLock::new();
static FIRST_LOAD_DONE: Mutex<bool> = Mutex::new(false);
static PAUSED_ONCE: Mutex<bool> = Mutex::new(false);

fn rt_name(rt: ResourceType) -> String {
    format!("{:?}", sys::cef_resource_type_t::from(rt))
}

// ---- resource request handler: logs every request; cancels matches when `block` is set
wrap_resource_request_handler! {
    struct ProbeResourceHandler {
        profile: String,
        block: bool,
    }

    impl ResourceRequestHandler {
        fn on_before_resource_load(
            &self,
            _browser: Option<&mut Browser>,
            _frame: Option<&mut Frame>,
            request: Option<&mut Request>,
            _callback: Option<&mut Callback>,
        ) -> ReturnValue {
            let Some(req) = request else { return ReturnValue::CONTINUE };
            let url = CefString::from(&req.url()).to_string();
            let rt = req.resource_type();
            let blocked = self.block && RULE.get().is_some_and(|r| rule_matches(r, &url, rt));
            log(&format!(
                "request profile={} type={} blocked={} url={}",
                self.profile, rt_name(rt), blocked, url
            ));
            if blocked { ReturnValue::CANCEL } else { ReturnValue::CONTINUE }
        }
    }
}

wrap_request_context_handler! {
    struct ProbeContextHandler {
        profile: String,
        block: bool,
        url: String,
    }

    impl RequestContextHandler {
        fn on_request_context_initialized(&self, request_context: Option<&mut RequestContext>) {
            log(&format!("context_initialized profile={}", self.profile));
            if has_switch("prefs-off") {
                if let Some(ctx) = request_context.as_deref() {
                    context_prefs_off(ctx);
                }
            }
            // A browser view made before this point is refused (browser_view_create gives None).
            open_window(&self.url, request_context.cloned());
        }
        fn resource_request_handler(
            &self,
            _browser: Option<&mut Browser>,
            _frame: Option<&mut Frame>,
            _request: Option<&mut Request>,
            _is_navigation: i32,
            _is_download: i32,
            _request_initiator: Option<&CefString>,
            _disable_default_handling: Option<&mut i32>,
        ) -> Option<ResourceRequestHandler> {
            Some(ProbeResourceHandler::new(self.profile.clone(), self.block))
        }
    }
}


// ---- P8: preferences that switch off Chromium's own network use (--prefs-off)
fn set_pref<P: ImplPreferenceManager>(pm: &P, scope: &str, name: &str, v: PrefVal) {
    let mut value = value_create().unwrap();
    match v {
        PrefVal::Bool(b) => { value.set_bool(b as i32); }
        PrefVal::Str(s) => { value.set_string(Some(&CefString::from(s))); }
    }
    let n = CefString::from(name);
    let cur = pm.preference(Some(&n)).map(|v| format!("{:?}", sys::cef_value_type_t::from(v.get_type()))).unwrap_or("none".into());
    log(&format!("pref {name} has={} can_set={} current_type={cur}", pm.has_preference(Some(&n)), pm.can_set_preference(Some(&n))));
    let mut err = CefString::from("");
    let ok = pm.set_preference(Some(&CefString::from(name)), Some(&mut value), Some(&mut err));
    log(&format!("set_pref scope={scope} {name} ok={ok} err='{}'", err.to_string()));
}
enum PrefVal { Bool(bool), Str(&'static str) }

fn global_prefs_off() {
    let pm = preference_manager_get_global().unwrap();
    set_pref(&pm, "global", "component_updates.component_updates_enabled", PrefVal::Bool(false));
    set_pref(&pm, "global", "network_time.network_time_queries_enabled", PrefVal::Bool(false));
    set_pref(&pm, "global", "dns_over_https.mode", PrefVal::Str("off"));
}
fn context_prefs_off(ctx: &RequestContext) {
    set_pref(ctx, "context", "browser.enable_spellchecking", PrefVal::Bool(false));
    set_pref(ctx, "context", "translate.enabled", PrefVal::Bool(false));
    set_pref(ctx, "context", "safebrowsing.enabled", PrefVal::Bool(false));
    set_pref(ctx, "context", "default_search_provider.enabled", PrefVal::Bool(false));
}

// ---- Phase 2: can a host be blocked while the browser runs? (--proxy-plan=<block_s>,<unblock_s>)
// The global ("Local State") preference `proxy` is set at start to the logging proxy, then to a
// PAC script that sends one host to a refused port, then back. Throwaway: timers are fine here.
const PLAN_PROXY: &str = "127.0.0.1:8888";
const PLAN_HOST: &str = "update.googleapis.com";
fn set_global_proxy(block: bool) {
    let pm = preference_manager_get_global().unwrap();
    let mut d = dictionary_value_create().unwrap();
    if block {
        let pac = format!(
            "function FindProxyForURL(u, h) {{ if (dnsDomainIs(h, \"{PLAN_HOST}\")) return \"PROXY 127.0.0.1:9\"; return \"PROXY {PLAN_PROXY}\"; }}"
        );
        let url = format!("data:application/x-ns-proxy-autoconfig,{}", pac.replace(' ', "%20").replace('"', "%22"));
        d.set_string(Some(&CefString::from("mode")), Some(&CefString::from("pac_script")));
        d.set_string(Some(&CefString::from("pac_url")), Some(&CefString::from(url.as_str())));
        d.set_bool(Some(&CefString::from("pac_mandatory")), 1);
    } else {
        d.set_string(Some(&CefString::from("mode")), Some(&CefString::from("fixed_servers")));
        d.set_string(Some(&CefString::from("server")), Some(&CefString::from(PLAN_PROXY)));
    }
    let mut v = value_create().unwrap();
    v.set_dictionary(Some(&mut d));
    let n = CefString::from("proxy");
    let mut err = CefString::from("");
    let ok = pm.set_preference(Some(&n), Some(&mut v), Some(&mut err));
    log(&format!("proxy_plan block={block} can_set={} ok={ok} err='{}'", pm.can_set_preference(Some(&n)), err.to_string()));
}
wrap_task! {
    struct ProxyTask { block: bool }
    impl Task {
        fn execute(&self) { set_global_proxy(self.block); }
    }
}

// ---- windows
wrap_window_delegate! {
    struct ProbeWindowDelegate {
        browser_view: RefCell<Option<BrowserView>>,
        size: (i32, i32),
    }

    impl ViewDelegate {
        fn preferred_size(&self, _view: Option<&mut View>) -> Size {
            Size { width: self.size.0, height: self.size.1 }
        }
        // Without these the window's minimum and maximum both become the preferred size,
        // so the window manager cannot resize it (full screen kept 620x700).
        fn minimum_size(&self, _view: Option<&mut View>) -> Size {
            Size { width: 200, height: 200 }
        }
        fn maximum_size(&self, _view: Option<&mut View>) -> Size {
            Size { width: 10000, height: 10000 }
        }
    }

    impl PanelDelegate {}

    impl WindowDelegate {
        fn on_window_created(&self, window: Option<&mut Window>) {
            let bv = self.browser_view.borrow();
            let (Some(window), Some(bv)) = (window, bv.as_ref()) else { return };
            let mut view = View::from(bv);
            window.add_child_view(Some(&mut view));
            // Windows side by side: the n-th at x = 640 n.
            let n = WINDOWS.fetch_add(1, std::sync::atomic::Ordering::SeqCst) as i32;
            window.set_position(Some(&Point { x: 640 * n, y: 0 }));
            window.show();
        }
        fn on_window_destroyed(&self, _window: Option<&mut Window>) {
            *self.browser_view.borrow_mut() = None;
        }
        fn can_close(&self, _window: Option<&mut Window>) -> i32 {
            let bv = self.browser_view.borrow();
            match bv.as_ref().and_then(|b| b.browser()) {
                Some(b) => b.host().unwrap().try_close_browser(),
                None => 1,
            }
        }
        fn window_runtime_style(&self) -> RuntimeStyle {
            RuntimeStyle::ALLOY
        }
        // cef-rs's defaults for these return 0 (CEF's C++ defaults return true): without
        // them the window cannot be resized, maximized or minimized.
        fn can_resize(&self, _window: Option<&mut Window>) -> i32 { 1 }
        fn can_maximize(&self, _window: Option<&mut Window>) -> i32 { 1 }
        fn can_minimize(&self, _window: Option<&mut Window>) -> i32 { 1 }
    }
}

wrap_browser_view_delegate! {
    struct ProbeBrowserViewDelegate {}

    impl ViewDelegate {}

    impl BrowserViewDelegate {
        fn on_popup_browser_view_created(
            &self,
            _browser_view: Option<&mut BrowserView>,
            popup_browser_view: Option<&mut BrowserView>,
            is_devtools: i32,
        ) -> i32 {
            log(&format!("popup_browser_view_created is_devtools={is_devtools}"));
            if has_switch("default-popup-window") {
                return 0;
            }
            let mut wd = ProbeWindowDelegate::new(RefCell::new(popup_browser_view.cloned()), (900, 600));
            window_create_top_level(Some(&mut wd));
            1
        }
        fn browser_runtime_style(&self) -> RuntimeStyle {
            RuntimeStyle::ALLOY
        }
    }
}

// ---- client handlers
static WINDOWS: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
static OPEN_BROWSERS: Mutex<i32> = Mutex::new(0);

thread_local! {
    // Browsers, for an orderly quit (UI thread only).
    static BROWSERS: RefCell<Vec<Browser>> = const { RefCell::new(Vec::new()) };
}

wrap_task! {
    // --quit-after=<s>: close every browser (not forced), so CEF shuts down in order.
    struct QuitTask {}

    impl Task {
        fn execute(&self) {
            log("quit: close_browser(0) on each browser");
            BROWSERS.with(|b| for br in b.borrow().iter() {
                if let Some(h) = br.host() { h.close_browser(0); }
            });
        }
    }
}

wrap_life_span_handler! {
    struct ProbeLifeSpan {}

    impl LifeSpanHandler {
        fn on_after_created(&self, browser: Option<&mut Browser>) {
            *OPEN_BROWSERS.lock().unwrap() += 1;
            if let Some(b) = browser {
                log(&format!("after_created id={}", b.identifier()));
                BROWSERS.with(|v| v.borrow_mut().push(b.clone()));
            }
        }
        fn on_before_close(&self, browser: Option<&mut Browser>) {
            if let Some(b) = browser {
                let id = b.identifier();
                BROWSERS.with(|v| v.borrow_mut().retain(|x| x.identifier() != id));
                log(&format!("before_close id={id}"));
            }
            let mut n = OPEN_BROWSERS.lock().unwrap();
            *n -= 1;
            if *n <= 0 {
                log("quit_message_loop");
                quit_message_loop();
            }
        }
    }
}

wrap_load_handler! {
    struct ProbeLoad {}

    impl LoadHandler {
        fn on_load_end(&self, browser: Option<&mut Browser>, frame: Option<&mut Frame>, status: i32) {
            let Some(f) = frame else { return };
            if f.is_main() == 0 { return; }
            let Some(b) = browser else { return };
            log(&format!("load_end id={} status={status} url={}", b.identifier(), CefString::from(&f.url())));
            // The first main-frame load of the first browser triggers --find and --devtools.
            let mut done = FIRST_LOAD_DONE.lock().unwrap();
            if *done { return; }
            *done = true;
            drop(done);
            let host = b.host().unwrap();
            let needle = switch("find");
            if !needle.is_empty() {
                log(&format!("find start text={needle}"));
                host.find(Some(&CefString::from(needle.as_str())), 1, 0, 0);
            }
            if has_switch("devtools") {
                log("show_dev_tools");
                let wi = WindowInfo { runtime_style: RuntimeStyle::ALLOY, ..Default::default() };
                let mut c = ProbeClient::new();
                host.show_dev_tools(Some(&wi), Some(&mut c), Some(&BrowserSettings::default()), None);
                log(&format!("has_dev_tools={}", host.has_dev_tools()));
            }
        }
        fn on_load_error(
            &self,
            _browser: Option<&mut Browser>,
            _frame: Option<&mut Frame>,
            error_code: Errorcode,
            error_text: Option<&CefString>,
            failed_url: Option<&CefString>,
        ) {
            log(&format!(
                "load_error code={:?} text={} url={}",
                sys::cef_errorcode_t::from(error_code),
                error_text.map(|s| s.to_string()).unwrap_or_default(),
                failed_url.map(|s| s.to_string()).unwrap_or_default()
            ));
        }
    }
}

wrap_download_image_callback! {
    struct ProbeImageCb {}

    impl DownloadImageCallback {
        fn on_download_image_finished(&self, image_url: Option<&CefString>, http_status_code: i32, image: Option<&mut Image>) {
            let (w, h) = image.map(|i| (i.width(), i.height())).unwrap_or((0, 0));
            log(&format!(
                "favicon_downloaded status={http_status_code} size={w}x{h} url={}",
                image_url.map(|s| s.to_string()).unwrap_or_default()
            ));
        }
    }
}

wrap_display_handler! {
    struct ProbeDisplay {}

    impl DisplayHandler {
        fn on_title_change(&self, browser: Option<&mut Browser>, title: Option<&CefString>) {
            let id = browser.map(|b| b.identifier()).unwrap_or(-1);
            log(&format!("title id={id} {}", title.map(|s| s.to_string()).unwrap_or_default()));
        }
        fn on_favicon_urlchange(&self, browser: Option<&mut Browser>, icon_urls: Option<&mut CefStringList>) {
            // CefStringList's IntoIterator yields nothing for the borrowed list CEF passes here
            // (cef-rs 156.7.0), so read it through the C API.
            let urls: Vec<String> = icon_urls
                .map(|l| {
                    let raw: *mut sys::_cef_string_list_t = l.into();
                    let n = unsafe { sys::cef_string_list_size(raw) };
                    let iter_before: Vec<String> = l.clone().into_iter().collect();
                    log(&format!("favicon_urls via IntoIterator: {:?}; C size={n}", iter_before));
                    (0..n)
                        .filter_map(|i| unsafe {
                            let mut v: sys::_cef_string_utf16_t = std::mem::zeroed();
                            (sys::cef_string_list_value(raw, i, &mut v) > 0).then(|| CefString::from(&v as *const sys::_cef_string_utf16_t).to_string())
                        })
                        .collect()
                })
                .unwrap_or_default();
            log(&format!("favicon_urls {:?}", urls));
            if let (Some(b), Some(u)) = (browser, urls.first()) {
                let mut cb = ProbeImageCb::new();
                b.host().unwrap().download_image(Some(&CefString::from(u.as_str())), 1, 16, 0, Some(&mut cb));
            }
        }
        fn on_fullscreen_mode_change(&self, browser: Option<&mut Browser>, fullscreen: i32) {
            log(&format!("fullscreen_mode_change fullscreen={fullscreen}"));
            // Alloy style: the client makes the transition.
            let mut b = browser.cloned();
            if let Some(bv) = browser_view_get_for_browser(b.as_mut()) {
                if let Some(w) = bv.window() {
                    w.set_fullscreen(fullscreen);
                    log(&format!("window set_fullscreen({fullscreen}); is_fullscreen={}", w.is_fullscreen()));
                }
            }
        }
        fn on_console_message(
            &self,
            browser: Option<&mut Browser>,
            _level: LogSeverity,
            message: Option<&CefString>,
            _source: Option<&CefString>,
            _line: i32,
        ) -> i32 {
            let id = browser.map(|b| b.identifier()).unwrap_or(-1);
            log(&format!("console id={id} {}", message.map(|s| s.to_string()).unwrap_or_default()));
            0
        }
    }
}

wrap_find_handler! {
    struct ProbeFind {}

    impl FindHandler {
        fn on_find_result(
            &self,
            _browser: Option<&mut Browser>,
            identifier: i32,
            count: i32,
            _selection_rect: Option<&Rect>,
            active_match_ordinal: i32,
            final_update: i32,
        ) {
            log(&format!("find_result id={identifier} count={count} active={active_match_ordinal} final={final_update}"));
        }
    }
}

wrap_jsdialog_handler! {
    struct ProbeJsDialog {}

    impl JsdialogHandler {
        fn on_jsdialog(
            &self,
            _browser: Option<&mut Browser>,
            origin_url: Option<&CefString>,
            dialog_type: JsdialogType,
            message_text: Option<&CefString>,
            default_prompt_text: Option<&CefString>,
            callback: Option<&mut JsdialogCallback>,
            _suppress_message: Option<&mut i32>,
        ) -> i32 {
            log(&format!(
                "jsdialog type={:?} origin={} message={} default={}",
                sys::cef_jsdialog_type_t::from(dialog_type),
                origin_url.map(|s| s.to_string()).unwrap_or_default(),
                message_text.map(|s| s.to_string()).unwrap_or_default(),
                default_prompt_text.map(|s| s.to_string()).unwrap_or_default()
            ));
            // Our own handler answers: OK, and "from-probe" for a prompt.
            if let Some(cb) = callback {
                cb.cont(1, Some(&CefString::from("from-probe")));
            }
            1
        }
    }
}

wrap_task! {
    struct ResumeTask {
        cb: DownloadItemCallback,
    }

    impl Task {
        fn execute(&self) {
            log("download resume()");
            self.cb.resume();
        }
    }
}

wrap_download_handler! {
    struct ProbeDownload {}

    impl DownloadHandler {
        fn can_download(&self, _browser: Option<&mut Browser>, url: Option<&CefString>, method: Option<&CefString>) -> i32 {
            log(&format!(
                "can_download url={} method={}",
                url.map(|s| s.to_string()).unwrap_or_default(),
                method.map(|s| s.to_string()).unwrap_or_default()
            ));
            1
        }
        fn on_before_download(
            &self,
            _browser: Option<&mut Browser>,
            _item: Option<&mut DownloadItem>,
            suggested_name: Option<&CefString>,
            callback: Option<&mut BeforeDownloadCallback>,
        ) -> i32 {
            let mut dir = switch("dl-dir");
            if dir.is_empty() { dir = "/home/claude/cef-probe-run/dl".into(); }
            let _ = std::fs::create_dir_all(&dir);
            let name = suggested_name.map(|s| s.to_string()).unwrap_or("download".into());
            let path = format!("{dir}/{name}");
            log(&format!("before_download path={path}"));
            if let Some(cb) = callback {
                cb.cont(Some(&CefString::from(path.as_str())), 0);
            }
            1
        }
        fn on_download_updated(
            &self,
            _browser: Option<&mut Browser>,
            item: Option<&mut DownloadItem>,
            callback: Option<&mut DownloadItemCallback>,
        ) {
            let Some(it) = item else { return };
            log(&format!(
                "download_updated id={} received={} total={} pct={} in_progress={} paused={} complete={} canceled={} interrupted={} path={}",
                it.id(), it.received_bytes(), it.total_bytes(), it.percent_complete(),
                it.is_in_progress(), it.is_paused(), it.is_complete(), it.is_canceled(), it.is_interrupted(),
                CefString::from(&it.full_path())
            ));
            let pause_at: i32 = switch("pause-at").parse().unwrap_or(30);
            let mut paused = PAUSED_ONCE.lock().unwrap();
            if !*paused && it.is_in_progress() != 0 && it.percent_complete() >= pause_at {
                *paused = true;
                if let Some(cb) = callback {
                    log("download pause()");
                    cb.pause();
                    let mut t = ResumeTask::new(cb.clone());
                    post_delayed_task(ThreadId::UI, Some(&mut t), 3000);
                }
            }
        }
    }
}

wrap_drag_handler! {
    struct ProbeDrag {}

    impl DragHandler {
        fn on_drag_enter(&self, browser: Option<&mut Browser>, drag_data: Option<&mut DragData>, _mask: DragOperationsMask) -> i32 {
            let id = browser.map(|b| b.identifier()).unwrap_or(-1);
            let (link, text) = drag_data
                .map(|d| (CefString::from(&d.link_url()).to_string(), CefString::from(&d.fragment_text()).to_string()))
                .unwrap_or_default();
            log(&format!("drag_enter id={id} link={link} text={text}"));
            0
        }
    }
}

wrap_client! {
    struct ProbeClient {}

    impl Client {
        fn life_span_handler(&self) -> Option<LifeSpanHandler> { Some(ProbeLifeSpan::new()) }
        fn load_handler(&self) -> Option<LoadHandler> { Some(ProbeLoad::new()) }
        fn display_handler(&self) -> Option<DisplayHandler> { Some(ProbeDisplay::new()) }
        fn find_handler(&self) -> Option<FindHandler> { Some(ProbeFind::new()) }
        fn jsdialog_handler(&self) -> Option<JsdialogHandler> { Some(ProbeJsDialog::new()) }
        fn download_handler(&self) -> Option<DownloadHandler> { Some(ProbeDownload::new()) }
        fn drag_handler(&self) -> Option<DragHandler> { Some(ProbeDrag::new()) }
    }
}

fn make_context(profile: &str, root: &str, block_ctx: &str, url: &str) -> Option<RequestContext> {
    let cache_path = if profile == "saved" { format!("{root}/saved") } else { String::new() };
    let settings = RequestContextSettings {
        cache_path: CefString::from(cache_path.as_str()),
        persist_session_cookies: 1,
        ..Default::default()
    };
    let mut handler = ProbeContextHandler::new(profile.to_string(), block_ctx == profile, url.to_string());
    let ctx = request_context_create_context(Some(&settings), Some(&mut handler));
    log(&format!("context profile={profile} cache_path='{cache_path}' block={}", block_ctx == profile));
    ctx
}

fn open_window(url: &str, ctx: Option<RequestContext>) {
    let mut client = ProbeClient::new();
    let mut bvd = ProbeBrowserViewDelegate::new();
    let mut ctx = ctx;
    let bv = browser_view_create(
        Some(&mut client),
        Some(&CefString::from(url)),
        Some(&BrowserSettings::default()),
        None,
        ctx.as_mut(),
        Some(&mut bvd),
    );
    log(&format!("browser_view_create some={}", bv.is_some()));
    let mut wd = ProbeWindowDelegate::new(RefCell::new(bv), (620, 700));
    let w = window_create_top_level(Some(&mut wd));
    log(&format!("window_create_top_level some={}", w.is_some()));
}

wrap_browser_process_handler! {
    struct ProbeBrowserProcessHandler {}

    impl BrowserProcessHandler {
        fn on_context_initialized(&self) {
            if has_switch("prefs-off") {
                global_prefs_off();
                if let Some(g) = request_context_get_global_context() {
                    context_prefs_off(&g);
                }
            }
            // --proxy-plan=block,<s>: blocked from start, unblocked at s; open,<s>: the reverse.
            if let Some((start, secs)) = switch("proxy-plan").split_once(',') {
                let blocked = start == "block";
                set_global_proxy(blocked);
                let mut t = ProxyTask::new(!blocked);
                post_delayed_task(ThreadId::UI, Some(&mut t), secs.parse::<i64>().unwrap() * 1000);
            }
            let rule = switch("rule");
            let rule = if rule.is_empty() { "||localhost^$script".to_string() } else { rule };
            let _ = RULE.set(parse_rule(&rule));
            log(&format!("rule {rule} -> {:?}", RULE.get().unwrap()));
            let root = root_dir();
            let block = switch("block-ctx");
            let ctx1 = if switch("ctx1") == "mem" { "mem" } else { "saved" };
            let ctx2 = if ctx1 == "saved" { "mem" } else { "saved" };
            let url = switch("url");
            let url = if url.is_empty() { "about:blank".to_string() } else { url };
            if let Ok(secs) = switch("quit-after").parse::<i64>() {
                let mut t = QuitTask::new();
                post_delayed_task(ThreadId::UI, Some(&mut t), secs * 1000);
            }
            if has_switch("noctx") {
                open_window(&url, None);
                return;
            }
            // Each window opens once its context is initialized.
            let _ = make_context(ctx1, &root, &block, &url);
            let url2 = switch("url2");
            if !url2.is_empty() {
                let _ = make_context(ctx2, &root, &block, &url2);
            }
        }
    }
}

wrap_app! {
    struct ProbeApp;

    impl App {
        fn browser_process_handler(&self) -> Option<BrowserProcessHandler> {
            Some(ProbeBrowserProcessHandler::new())
        }
        // macOS: never touch the login Keychain. Each ad-hoc-signed rebuild is a new identity,
        // so macOS asks the user again for "Chromium Safe Storage" on every launch.
        fn on_before_command_line_processing(&self, _process_type: Option<&CefString>, command_line: Option<&mut CommandLine>) {
            #[cfg(target_os = "macos")]
            if let Some(cl) = command_line {
                cl.append_switch(Some(&CefString::from("use-mock-keychain")));
            }
            #[cfg(not(target_os = "macos"))]
            let _ = command_line;
        }
    }
}

fn root_dir() -> String {
    let r = switch("root");
    if r.is_empty() { "/home/claude/cef-probe-run/root".into() } else { r }
}

#[cfg(target_os = "macos")]
mod mac;

fn main() {
    // macOS: the framework is loaded at run time from Contents/Frameworks.
    #[cfg(target_os = "macos")]
    let _loader = {
        let loader = library_loader::LibraryLoader::new(&std::env::current_exe().unwrap(), false);
        assert!(loader.load());
        loader
    };
    let _ = api_hash(sys::CEF_API_VERSION_LAST, 0);
    #[cfg(target_os = "macos")]
    mac::setup_application();
    let args = args::Args::new();
    let cmd_line = args.as_cmd_line().expect("command line");
    let is_browser = cmd_line.has_switch(Some(&CefString::from("type"))) != 1;
    let mut app = ProbeApp::new();
    let ret = execute_process(Some(args.as_main_args()), Some(&mut app), std::ptr::null_mut());
    if !is_browser {
        std::process::exit(ret);
    }
    let root = {
        let v = CefString::from(&cmd_line.switch_value(Some(&CefString::from("root")))).to_string();
        if v.is_empty() { "/home/claude/cef-probe-run/root".to_string() } else { v }
    };
    let port: i32 = CefString::from(&cmd_line.switch_value(Some(&CefString::from("port"))))
        .to_string()
        .parse()
        .unwrap_or(0);
    // --seed-prefs: write profile preferences before the first launch, so services that start
    // before OnContextInitialized (the spell checker) already see them. Only where none exist.
    if cmd_line.has_switch(Some(&CefString::from("seed-prefs"))) != 0 {
        // "Default" is the profile the Chrome bootstrap creates for itself.
        for dir in [format!("{root}/Default"), format!("{root}/default"), format!("{root}/saved")] {
            let f = format!("{dir}/Preferences");
            if !std::path::Path::new(&f).exists() {
                let _ = std::fs::create_dir_all(&dir);
                // --seed-file=<json> replaces the built-in seed (for one-change-at-a-time runs).
                let seed_file = CefString::from(&cmd_line.switch_value(Some(&CefString::from("seed-file")))).to_string();
                let seed = if seed_file.is_empty() {
                    r#"{"browser":{"enable_spellchecking":false},"spellcheck":{"dictionaries":[]},"translate":{"enabled":false},"safebrowsing":{"enabled":false}}"#.to_string()
                } else {
                    std::fs::read_to_string(&seed_file).expect("seed file")
                };
                let _ = std::fs::write(&f, seed);
                log(&format!("seeded {f}"));
            }
        }
    }
    // --seed-local-state=<json>: the browser-wide "Local State" file, written before the first launch.
    let ls = CefString::from(&cmd_line.switch_value(Some(&CefString::from("seed-local-state")))).to_string();
    if !ls.is_empty() {
        let f = format!("{root}/Local State");
        if !std::path::Path::new(&f).exists() {
            let _ = std::fs::create_dir_all(&root);
            let _ = std::fs::write(&f, std::fs::read_to_string(&ls).expect("local state seed"));
            log(&format!("seeded {f}"));
        }
    }
    let settings = Settings {
        no_sandbox: 1,
        root_cache_path: CefString::from(root.as_str()),
        cache_path: CefString::from(format!("{root}/default").as_str()),
        remote_debugging_port: port,
        ..Default::default()
    };
    assert_eq!(
        initialize(Some(args.as_main_args()), Some(&settings), Some(&mut app), std::ptr::null_mut()),
        1
    );
    log("initialized");
    run_message_loop();
    shutdown();
    log("shutdown done");
}
