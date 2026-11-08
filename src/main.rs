//! Untitled Browser: window, views and the event loop.
//!
//! The navigator (`untitled::entries`) decides which entries are open and
//! which is shown; this file turns that into views. Every open entry has a
//! running view: a content view for a page, or a terminal view with its own
//! shell. The shown entry is placed beside the menu pane; the rest are hidden
//! and keep running (D30).

mod platform;
mod testlog;
mod views;

use std::cell::RefCell;
use std::collections::HashMap;
use std::path::PathBuf;
use std::rc::Rc;
use std::time::{Duration, Instant};

use base64::Engine as _;
use tao::dpi::{LogicalSize, PhysicalSize};
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder, EventLoopProxy};
use tao::window::WindowBuilder;
use wry::{WebContext, WebView};

use untitled::entries::{Effects, Entries, Kind};
use untitled::ipc::{self, ChromeMessage, ChromeState, PaneEntry, PaneMessage, PaneState, TerminalMessage};
use untitled::navigation::{self, Navigator};
use untitled::pty::Pty;
use untitled::{address, content_rules, layout, paste, policy};

/// Events delivered to the event loop from view callbacks and shells.
///
/// The `id` of an event from a view or shell is that view's key,
/// `<entry>#<generation>`, so an event from a view already stopped never
/// reaches the view that replaced it (see `Browser::resolve`).
#[derive(Debug)]
pub enum AppEvent {
    /// A validated message from the navigation bar.
    Chrome(ChromeMessage),
    /// A validated message from the menu pane.
    Pane(PaneMessage),
    /// A validated message from a terminal view.
    Terminal { id: String, message: TerminalMessage },
    /// A page's load committed (`started`) or finished.
    PageLoad { id: String, started: bool, url: String },
    /// The request policy refused a navigation.
    Refused { id: String, url: String, reason: policy::Reason },
    /// A page asked to open a new window, and it was refused.
    PopupRefused { id: String },
    /// A download was refused (until G9 decides where downloads go).
    DownloadRefused { id: String },
    /// A page's main frame started loading (Linux; before the commit).
    LoadBegan { id: String },
    /// A page's title changed.
    Title { id: String, title: String },
    /// A shell wrote output.
    PtyOutput { id: String, bytes: Vec<u8> },
    /// A shell ended.
    PtyExited { id: String },
}

/// How often the shown page's URL and history are re-read, to catch changes
/// pages make without loading (such as history.pushState).
const POLL: Duration = Duration::from_millis(250);

/// Changes a page makes (its address, its title) are saved at most this often.
const SAVE_EVERY: Duration = Duration::from_secs(1);

fn data_dir() -> PathBuf {
    if let Ok(dir) = std::env::var("UB_DATA_DIR") {
        return PathBuf::from(dir);
    }
    dirs::data_dir().unwrap_or_else(|| PathBuf::from(".")).join("untitled-browser")
}

fn reason_text(reason: policy::Reason) -> &'static str {
    use policy::Reason::*;
    match reason {
        Unparseable => "Not a valid address",
        Credentials => "Refused: address contains a username or password",
        File => "Refused: local files can't be opened",
        DataOrJavascript => "Refused: data and script addresses can't be opened",
        OtherScheme => "Refused: this kind of link opens another app",
        PlainHttp => "Refused: plain HTTP is only allowed for local apps",
        LocalFromPublic => "Refused: a website tried to reach your local network",
    }
}

/// A page entry's running view.
struct PageView {
    gen: u64,
    view: WebView,
    nav: Rc<RefCell<Navigator>>,
    loading: bool,
    /// An address was asked for, so the page isn't an empty new page even
    /// before anything commits.
    requested: bool,
}

impl PageView {
    /// The URL to show: the committed page, or the engine's current URL when
    /// it is the same origin (a page changing its own address with
    /// history.pushState). A URL still loading, or refused, is never shown
    /// as if it were the page.
    fn shown_url(&self) -> String {
        let engine = self.view.url().unwrap_or_default();
        let committed = self.nav.borrow().committed().map(str::to_string);
        match committed {
            None => {
                if engine == "about:blank" {
                    String::new()
                } else {
                    engine
                }
            }
            Some(c) => {
                let origin = |u: &str| url::Url::parse(u).ok().map(|u| u.origin());
                if !self.loading && origin(&engine).is_some() && origin(&engine) == origin(&c) {
                    engine
                } else {
                    c
                }
            }
        }
    }
}

/// A terminal entry's running view and shell.
struct TerminalView {
    gen: u64,
    view: WebView,
    pty: Option<Pty>,
    /// The page has loaded and can be written to.
    ready: bool,
    /// Output from before the page was ready. The shell pauses once
    /// `pty::MAX_IN_FLIGHT` bytes are unacknowledged, which bounds it.
    pending: Vec<u8>,
    /// The shell has ended.
    exited: bool,
    /// Why the shell couldn't start, if it couldn't.
    failed: Option<String>,
}

enum Running {
    Page(PageView),
    Terminal(TerminalView),
}

impl Running {
    fn gen(&self) -> u64 {
        match self {
            Running::Page(p) => p.gen,
            Running::Terminal(t) => t.gen,
        }
    }

    fn view(&self) -> &WebView {
        match self {
            Running::Page(p) => &p.view,
            Running::Terminal(t) => &t.view,
        }
    }
}

struct Browser {
    window: Rc<tao::window::Window>,
    container: platform::Container,
    context: WebContext,
    rules: platform::ContentRules,
    proxy: EventLoopProxy<AppEvent>,
    data: PathBuf,
    bar: WebView,
    pane: WebView,
    pane_open: bool,
    entries: Entries,
    running: HashMap<String, Running>,
    /// A notice for the pane (a damaged navigator file), until the user acts.
    pane_notice: String,
    last_bar: String,
    /// The generation the next view gets.
    next_gen: u64,
    /// The navigator has changes not yet written.
    dirty: bool,
    last_save: Instant,
    /// The navigator file couldn't be moved aside, so it isn't written over.
    no_save: bool,
    save_failure_reported: bool,
}

impl Browser {
    fn size(&self) -> (u32, u32) {
        let s: LogicalSize<u32> = self.window.inner_size().to_logical(self.window.scale_factor());
        (s.width, s.height)
    }

    fn layout(&self) -> layout::Layout {
        let (w, h) = self.size();
        layout::compute(w, h, self.pane_open)
    }

    /// Places every view: the bar, the pane if open, and the shown entry.
    /// Other running entries are moved off the window to the left rather
    /// than hidden: WebKit throttles a hidden page until it all but stops,
    /// and hidden entries must keep running (D30). A position left of the
    /// window doesn't make GTK's container ask for a larger window.
    fn arrange(&mut self) {
        let l = self.layout();
        views::set_bounds(&self.bar, l.bar);
        match l.pane {
            Some(r) => {
                views::set_bounds(&self.pane, r);
                let _ = self.pane.set_visible(true);
            }
            None => {
                let _ = self.pane.set_visible(false);
            }
        }
        let shown = self.entries.shown().map(|e| e.id.clone());
        for (id, running) in &self.running {
            let view = running.view();
            if Some(id) == shown.as_ref() {
                views::set_bounds(view, l.content);
            } else {
                views::set_bounds_offscreen(view, l.content);
            }
            let _ = view.set_visible(true);
        }
        if let Some(Running::Terminal(t)) = shown.as_ref().and_then(|id| self.running.get(id)) {
            let _ = t.view.focus();
            let _ = t.view.evaluate_script("window.ub && window.ub.focus();");
        }
        testlog::event(
            "arrange",
            serde_json::json!({
                "pane": self.pane_open, "shown": shown,
                "running": self.running.keys().collect::<Vec<_>>(),
                "content": [l.content.x, l.content.y, l.content.width, l.content.height],
            }),
        );
    }

    /// The entry id of a view key, if that view is still the entry's
    /// running view.
    fn resolve(&self, key: &str) -> Option<String> {
        let (id, gen) = key.split_once('#')?;
        let gen: u64 = gen.parse().ok()?;
        match self.running.get(id) {
            Some(r) if r.gen() == gen => Some(id.to_string()),
            _ => {
                testlog::event("stale-event", serde_json::json!({ "key": key }));
                None
            }
        }
    }

    /// Notes a change to save; it is written by the next `flush` due.
    fn save_soon(&mut self) {
        self.dirty = true;
    }

    /// Writes the navigator now: whole, synced, then renamed over the old
    /// file, so a crash leaves the old file or the new one.
    fn save(&mut self) {
        self.dirty = true;
        self.flush();
    }

    fn flush(&mut self) {
        if !self.dirty || self.no_save {
            return;
        }
        self.dirty = false;
        self.last_save = Instant::now();
        let path = self.data.join("navigator.toml");
        let tmp = self.data.join(format!("navigator.toml.tmp-{}", std::process::id()));
        let write = || -> std::io::Result<()> {
            use std::io::Write as _;
            std::fs::create_dir_all(&self.data)?;
            let mut f = std::fs::File::create(&tmp)?;
            f.write_all(self.entries.to_toml().as_bytes())?;
            f.sync_all()?;
            std::fs::rename(&tmp, &path)
        };
        match write() {
            Ok(()) => testlog::event("navigator-saved", serde_json::json!({})),
            Err(e) => {
                let _ = std::fs::remove_file(&tmp);
                eprintln!("navigator couldn't be saved: {e}");
                testlog::event("navigator-save-failed", serde_json::json!({ "error": e.to_string() }));
                if !self.save_failure_reported {
                    self.save_failure_reported = true;
                    self.pane_notice = format!("The navigator couldn't be saved ({e}).");
                    self.push_pane();
                }
            }
        }
    }

    /// Turns the navigator's effects into views.
    fn apply(&mut self, fx: Effects) {
        for id in &fx.stop {
            // Dropping a view destroys it; dropping a shell ends it.
            self.running.remove(id);
            testlog::event("entry-stopped", serde_json::json!({ "entry": id }));
        }
        let mut failed = false;
        for id in &fx.open {
            if !self.open(id) {
                // Not running, so a later click tries again.
                self.entries.failed_to_open(id);
                failed = true;
            }
        }
        self.arrange();
        self.save();
        self.push_pane();
        self.push_bar(if failed { "This entry couldn't be opened. Click it to try again." } else { "" });
    }

    /// Starts an entry's view; false if it couldn't be built.
    fn open(&mut self, id: &str) -> bool {
        let Some(entry) = self.entries.get(id).cloned() else { return false };
        let l = self.layout();
        let gen = self.next_gen;
        self.next_gen += 1;
        let key = format!("{id}#{gen}");
        match entry.kind {
            Kind::Page => {
                let nav = Rc::new(RefCell::new(Navigator::default()));
                let view = match views::build_content_view(
                    &self.container,
                    &mut self.context,
                    key,
                    l.content,
                    nav.clone(),
                    self.proxy.clone(),
                ) {
                    Ok(v) => v,
                    Err(e) => {
                        eprintln!("content view failed: {e}");
                        testlog::event("entry-open-failed", serde_json::json!({ "entry": id }));
                        return false;
                    }
                };
                platform::harden_content_view(&view);
                // The rules apply before the view loads anything.
                if let Err(e) = self.rules.apply(&view) {
                    eprintln!("content rules failed to apply: {e}");
                    testlog::event("entry-open-failed", serde_json::json!({ "entry": id }));
                    return false;
                }
                let _ = view.set_visible(false);
                self.running.insert(
                    id.to_string(),
                    Running::Page(PageView { gen, view, nav, loading: false, requested: false }),
                );
                testlog::event("entry-opened", serde_json::json!({ "entry": id, "kind": "page" }));
                // Clicking a saved page is the user asking for it.
                if !entry.url.is_empty() {
                    self.navigate_user(id, &entry.url);
                }
            }
            Kind::Terminal => {
                let view = match views::build_terminal(&self.container, key.clone(), l.content, self.proxy.clone()) {
                    Ok(v) => v,
                    Err(e) => {
                        eprintln!("terminal view failed: {e}");
                        testlog::event("entry-open-failed", serde_json::json!({ "entry": id }));
                        return false;
                    }
                };
                let _ = view.set_visible(false);
                let (out_proxy, exit_proxy) = (self.proxy.clone(), self.proxy.clone());
                let (out_id, exit_id) = (key.clone(), key);
                let program = std::env::var("UB_TEST_SHELL").ok();
                let argv: Option<Vec<&str>> = program.as_deref().map(|p| p.split(' ').collect());
                let pty = Pty::spawn(
                    argv.as_deref(),
                    80,
                    24,
                    move |bytes| {
                        let _ = out_proxy.send_event(AppEvent::PtyOutput { id: out_id.clone(), bytes });
                    },
                    move || {
                        let _ = exit_proxy.send_event(AppEvent::PtyExited { id: exit_id });
                    },
                );
                let (pty, failed) = match pty {
                    Ok(p) => (Some(p), None),
                    Err(e) => {
                        eprintln!("shell failed to start: {e}");
                        testlog::event("shell-failed", serde_json::json!({ "entry": id, "error": e.to_string() }));
                        (None, Some(e.to_string()))
                    }
                };
                self.running.insert(
                    id.to_string(),
                    Running::Terminal(TerminalView {
                        gen,
                        view,
                        pty,
                        ready: false,
                        pending: Vec::new(),
                        exited: false,
                        failed,
                    }),
                );
                testlog::event("entry-opened", serde_json::json!({ "entry": id, "kind": "terminal" }));
            }
        }
        true
    }

    fn shown_page(&self) -> Option<(&str, &PageView)> {
        let id = self.entries.shown()?.id.as_str();
        match self.running.get(id)? {
            Running::Page(p) => Some((id, p)),
            _ => None,
        }
    }

    fn push_bar(&mut self, notice: &str) {
        let terminal = matches!(self.entries.shown().map(|e| e.kind), Some(Kind::Terminal));
        let (url, loading, requested, back, forward) = match self.shown_page() {
            Some((_, p)) => (
                p.shown_url(),
                p.loading,
                p.requested,
                p.view.can_go_back().unwrap_or(false),
                p.view.can_go_forward().unwrap_or(false),
            ),
            None => (String::new(), false, false, false, false),
        };
        let d = address::display(&url);
        let state = ChromeState {
            empty_page: !terminal && url.is_empty() && !loading && !requested,
            url,
            before: d.before,
            domain: d.domain,
            after: d.after,
            loading,
            can_go_back: back,
            can_go_forward: forward,
            notice: notice.to_string(),
            pane_open: self.pane_open,
            terminal,
        };
        let Ok(json) = serde_json::to_string(&state) else { return };
        if notice.is_empty() && json == self.last_bar {
            return;
        }
        testlog::event(
            "address",
            serde_json::json!({ "url": state.url, "domain": state.domain, "notice": notice, "terminal": terminal }),
        );
        self.last_bar = json.clone();
        let _ = self.bar.evaluate_script(&format!("window.ub && window.ub.update({json});"));
    }

    fn push_pane(&self) {
        let shown = self.entries.shown().map(|e| e.id.clone());
        let entries = self
            .entries
            .list()
            .iter()
            .map(|e| PaneEntry {
                id: e.id.clone(),
                title: e.title.clone(),
                detail: match e.kind {
                    Kind::Terminal => "Terminal".to_string(),
                    Kind::Page => url::Url::parse(&e.url)
                        .ok()
                        .and_then(|u| u.host_str().map(str::to_string))
                        .unwrap_or_else(|| "Empty".to_string()),
                },
                folder: e.folder.clone(),
                open: self.entries.is_open(&e.id),
                shown: Some(&e.id) == shown.as_ref(),
            })
            .collect();
        let state = PaneState { entries, notice: self.pane_notice.clone() };
        testlog::event("pane", serde_json::to_value(&state).unwrap_or_default());
        if let Ok(json) = serde_json::to_string(&state) {
            let _ = self.pane.evaluate_script(&format!("window.ub && window.ub.update({json});"));
        }
    }

    /// Loads what the user asked for in a page entry. It is checked here
    /// first, because some addresses (`javascript:`) never reach the
    /// engine's navigation check.
    fn navigate_user(&mut self, id: &str, url: &str) {
        let Some(Running::Page(page)) = self.running.get_mut(id) else { return };
        let committed = page.nav.borrow().committed().map(str::to_string);
        let decision = policy::classify(url, policy::Kind::TopLevel { user_initiated: true }, committed.as_deref());
        if let policy::Decision::Refuse(reason) = decision {
            testlog::event(
                "navigation",
                serde_json::json!({ "entry": id, "url": url, "user": true, "decision": format!("{decision:?}") }),
            );
            self.push_bar(reason_text(reason));
            return;
        }
        page.nav.borrow_mut().user_action(url, Instant::now());
        page.requested = true;
        let _ = page.view.load_url(url);
    }

    fn handle_chrome(&mut self, message: ChromeMessage) {
        testlog::event("chrome-message", serde_json::json!({ "message": format!("{message:?}") }));
        match message {
            ChromeMessage::Ready => {
                self.last_bar.clear();
                self.push_bar("");
            }
            ChromeMessage::TogglePane => {
                self.pane_open = !self.pane_open;
                self.arrange();
                self.push_bar("");
                if self.pane_open {
                    self.push_pane();
                }
            }
            ChromeMessage::Navigate { input } => match address::normalize_input(&input) {
                Some(url) => {
                    let url = navigation::canonical(&url);
                    // An address the policy refuses never becomes an entry.
                    let decision = policy::classify(&url, policy::Kind::TopLevel { user_initiated: true }, None);
                    if let policy::Decision::Refuse(reason) = decision {
                        testlog::event(
                            "navigation",
                            serde_json::json!({ "url": url, "user": true, "decision": format!("{decision:?}") }),
                        );
                        self.push_bar(reason_text(reason));
                        return;
                    }
                    let (id, fx) = self.entries.typed(&url);
                    let created = !fx.open.is_empty();
                    // A new entry loads its URL when it opens.
                    self.apply(fx);
                    if !created {
                        self.navigate_user(&id, &url);
                    }
                }
                None => self.push_bar("Not an address. Type a web address, such as example.com"),
            },
            other => {
                let Some((_, page)) = self.shown_page() else { return };
                let (view, nav) = (&page.view, page.nav.clone());
                match other {
                    // Back, forward and reload are the user's own actions.
                    ChromeMessage::Back => {
                        if let Some(url) = platform::history_url(view, true) {
                            nav.borrow_mut().user_action(&url, Instant::now());
                        }
                        let _ = view.go_back();
                    }
                    ChromeMessage::Forward => {
                        if let Some(url) = platform::history_url(view, false) {
                            nav.borrow_mut().user_action(&url, Instant::now());
                        }
                        let _ = view.go_forward();
                    }
                    ChromeMessage::Reload => {
                        nav.borrow_mut().user_action(&page.shown_url(), Instant::now());
                        let _ = view.reload();
                    }
                    ChromeMessage::Stop => {
                        nav.borrow_mut().stop();
                        platform::stop(view);
                        let id = self.entries.shown().map(|e| e.id.clone()).unwrap_or_default();
                        if let Some(Running::Page(p)) = self.running.get_mut(&id) {
                            p.loading = false;
                        }
                        self.push_bar("");
                    }
                    _ => {}
                }
            }
        }
    }

    fn handle_pane(&mut self, message: PaneMessage) {
        testlog::event("pane-message", serde_json::json!({ "message": format!("{message:?}") }));
        if !matches!(message, PaneMessage::Ready) {
            self.pane_notice.clear();
        }
        let fx = match message {
            PaneMessage::Ready => {
                self.push_pane();
                return;
            }
            PaneMessage::Show { id } => self.entries.show(&id),
            PaneMessage::NewPage => self.entries.new_page().1,
            PaneMessage::NewTerminal => self.entries.new_terminal().1,
            PaneMessage::Close { id } => self.entries.close(&id),
            PaneMessage::Delete { id } => self.entries.delete(&id),
        };
        self.apply(fx);
    }

    fn handle_terminal(&mut self, id: &str, message: TerminalMessage) {
        let Some(Running::Terminal(t)) = self.running.get_mut(id) else { return };
        match message {
            TerminalMessage::Ready => {
                t.ready = true;
                if !t.pending.is_empty() {
                    let b64 = base64::engine::general_purpose::STANDARD.encode(std::mem::take(&mut t.pending));
                    let _ = t.view.evaluate_script(&format!("window.ub.write('{b64}');"));
                }
                // An end that came before the page could show it.
                if let Some(why) = &t.failed {
                    if let Ok(json) = serde_json::to_string(why) {
                        let _ = t.view.evaluate_script(&format!("window.ub.failed({json});"));
                    }
                } else if t.exited {
                    let _ = t.view.evaluate_script("window.ub.exited();");
                }
                if self.entries.shown().map(|e| e.id.as_str()) == Some(id) {
                    let _ = t.view.focus();
                    let _ = t.view.evaluate_script("window.ub.focus();");
                }
            }
            TerminalMessage::Input { data } => {
                if let Some(pty) = &t.pty {
                    let _ = pty.write(data.as_bytes());
                }
            }
            TerminalMessage::Resize { cols, rows } => {
                if let Some(pty) = &t.pty {
                    pty.resize(cols, rows);
                }
            }
            TerminalMessage::Ack { bytes } => {
                if let Some(pty) = &t.pty {
                    pty.ack(bytes as usize);
                }
            }
            TerminalMessage::Paste { data, bracketed } => match paste::prepare(&data, bracketed) {
                Ok(bytes) => {
                    testlog::event("paste", serde_json::json!({ "entry": id, "accepted": true, "bytes": bytes.len() }));
                    if let Some(pty) = &t.pty {
                        let _ = pty.write(&bytes);
                    }
                    let _ = t.view.evaluate_script("window.ub.pasteAccepted();");
                }
                Err(refusal) => {
                    testlog::event("paste", serde_json::json!({ "entry": id, "accepted": false, "why": refusal.message() }));
                    if let Ok(json) = serde_json::to_string(&refusal.message()) {
                        let _ = t.view.evaluate_script(&format!("window.ub.notice({json});"));
                    }
                }
            },
        }
    }

    fn handle_output(&mut self, id: &str, bytes: Vec<u8>) {
        let Some(Running::Terminal(t)) = self.running.get_mut(id) else { return };
        if t.ready {
            let b64 = base64::engine::general_purpose::STANDARD.encode(&bytes);
            let _ = t.view.evaluate_script(&format!("window.ub.write('{b64}');"));
        } else {
            t.pending.extend(bytes);
        }
    }

    /// Re-reads the shown page's engine state and pushes it if it changed,
    /// and writes the navigator if a change is due.
    fn poll(&mut self) {
        self.push_bar("");
        let shown = self.shown_page().map(|(id, p)| (id.to_string(), p.shown_url()));
        if let Some((id, url)) = shown {
            if !url.is_empty() && self.entries.set_url(&id, &url) {
                self.save_soon();
                self.push_pane();
            }
        }
        if self.last_save.elapsed() >= SAVE_EVERY {
            self.flush();
        }
    }
}

/// Test hook: when `UB_TEST_COOKIE_PROBE` names a URL, log the cookies a
/// page view and the bar would send to it. The bar must never see a page's
/// cookies (D28).
fn probe_cookies(browser: &Browser, id: &str) {
    let Ok(url) = std::env::var("UB_TEST_COOKIE_PROBE") else { return };
    let names = |v: &WebView| -> Vec<String> {
        v.cookies_for_url(&url).map(|c| c.iter().map(|c| c.name().to_string()).collect()).unwrap_or_default()
    };
    let Some(running) = browser.running.get(id) else { return };
    testlog::event(
        "cookie-probe",
        serde_json::json!({ "content": names(running.view()), "chrome": names(&browser.bar), "pane": names(&browser.pane) }),
    );
}

/// Test hook: `UB_TEST_SCRIPT` is a JSON list of `[ms, target, message]`.
/// Each message is sent as raw text through the same validation as a real
/// view's message, `ms` after start. Targets: "bar", "pane", "paste" (text
/// pasted into the shown terminal through its page), "screen" (log the shown
/// terminal's text), "type" (keystrokes to the shown terminal through its
/// page).
struct Script {
    start: Instant,
    steps: Vec<(u64, String, serde_json::Value)>,
}

impl Script {
    fn from_env() -> Script {
        let steps = std::env::var("UB_TEST_SCRIPT")
            .ok()
            .and_then(|s| serde_json::from_str::<Vec<(u64, String, serde_json::Value)>>(&s).ok())
            .unwrap_or_default();
        Script { start: Instant::now(), steps }
    }

    fn due(&mut self) -> Vec<(String, serde_json::Value)> {
        let elapsed = self.start.elapsed().as_millis() as u64;
        let (due, later): (Vec<_>, Vec<_>) = self.steps.drain(..).partition(|(ms, _, _)| *ms <= elapsed);
        self.steps = later;
        due.into_iter().map(|(_, t, m)| (t, m)).collect()
    }
}

fn run_script_step(browser: &mut Browser, target: &str, message: serde_json::Value) {
    let raw = message.to_string();
    match target {
        "bar" => {
            if let Some(m) = ipc::parse(&raw) {
                browser.handle_chrome(m);
            }
        }
        "pane" => {
            if let Some(m) = ipc::parse_pane(&raw) {
                browser.handle_pane(m);
            }
        }
        "paste" | "type" | "screen" => {
            let Some(id) = browser.entries.shown().map(|e| e.id.clone()) else { return };
            let Some(Running::Terminal(t)) = browser.running.get(&id) else { return };
            let text = serde_json::to_string(message.as_str().unwrap_or("")).unwrap_or_default();
            match target {
                // A real paste event, through the page's own paste handling.
                "paste" => {
                    let _ = t.view.evaluate_script(&format!(
                        "(() => {{ const dt = new DataTransfer(); dt.setData('text/plain', {text}); \
                         document.querySelector('.xterm-helper-textarea').dispatchEvent(\
                         new ClipboardEvent('paste', {{ clipboardData: dt, bubbles: true, cancelable: true }})); }})();"
                    ));
                }
                "type" => {
                    let _ = t.view.evaluate_script(&format!(
                        "window.ipc.postMessage(JSON.stringify({{ type: 'input', data: {text} }}));"
                    ));
                }
                _ => {
                    let id = id.clone();
                    let _ = t.view.evaluate_script_with_callback("window.ub.screen()", move |screen| {
                        let text: String = serde_json::from_str(&screen).unwrap_or(screen);
                        testlog::event("screen", serde_json::json!({ "entry": id, "text": text }));
                    });
                }
            }
        }
        _ => {}
    }
}

/// Turns the view key in an event into its entry id, or drops the event if
/// its view has been stopped.
fn resolve_event(browser: &Browser, event: AppEvent) -> Option<AppEvent> {
    use AppEvent::*;
    let r = |key: String| browser.resolve(&key);
    Some(match event {
        Chrome(m) => Chrome(m),
        Pane(m) => Pane(m),
        Terminal { id, message } => Terminal { id: r(id)?, message },
        PageLoad { id, started, url } => PageLoad { id: r(id)?, started, url },
        Refused { id, url, reason } => Refused { id: r(id)?, url, reason },
        PopupRefused { id } => PopupRefused { id: r(id)? },
        DownloadRefused { id } => DownloadRefused { id: r(id)? },
        LoadBegan { id } => LoadBegan { id: r(id)? },
        Title { id, title } => Title { id: r(id)?, title },
        PtyOutput { id, bytes } => PtyOutput { id: r(id)?, bytes },
        PtyExited { id } => PtyExited { id: r(id)? },
    })
}

fn main() {
    let event_loop = EventLoopBuilder::<AppEvent>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    let window = Rc::new(
        WindowBuilder::new()
            .with_title("Untitled Browser")
            .with_inner_size(LogicalSize::new(1200.0, 800.0))
            .with_min_inner_size(LogicalSize::new(layout::MIN_WIDTH as f64, layout::MIN_HEIGHT as f64))
            .build(&event_loop)
            .expect("window"),
    );
    let container = platform::Container::new(&window);
    let data = data_dir();

    // Without the rules the request policy can't hold for subresources;
    // refuse to show web content rather than run without them.
    let rules = match platform::compile_content_rules(&content_rules::rules_json(), &data.join("content-rules")) {
        Ok(r) => r,
        Err(e) => {
            eprintln!("content rules failed to compile: {e}");
            testlog::event("content-rules-failed", serde_json::json!({ "error": e }));
            std::process::exit(2);
        }
    };
    testlog::event("content-rules-installed", serde_json::json!({}));

    // The navigator. A file that can't be read is kept aside, not lost (D31).
    let path = data.join("navigator.toml");
    let mut pane_notice = String::new();
    let mut no_save = false;
    let read = match std::fs::read_to_string(&path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(Entries::default()),
        Err(e) => Err(e.to_string()),
        Ok(text) => Entries::from_toml(&text).map_err(|damaged| damaged.0),
    };
    let entries = match read {
        Ok(e) => e,
        Err(why) => {
            let stamp = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(0);
            let kept = data.join(format!("navigator.toml.damaged-{stamp}"));
            let kept_name = kept.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
            pane_notice = match std::fs::rename(&path, &kept) {
                Ok(()) => format!(
                    "Your saved navigator couldn't be read ({why}). It was kept as {kept_name}, and the navigator starts empty."
                ),
                Err(e) => {
                    // Never write over a file that couldn't be kept.
                    no_save = true;
                    format!(
                        "Your saved navigator couldn't be read ({why}) or moved aside ({e}). \
                         The navigator starts empty, and changes won't be saved until the browser restarts."
                    )
                }
            };
            testlog::event("navigator-damaged", serde_json::json!({ "kept": kept, "saving": !no_save }));
            Entries::default()
        }
    };

    let (w, h): (u32, u32) = {
        let s: LogicalSize<u32> = window.inner_size().to_logical(window.scale_factor());
        (s.width, s.height)
    };
    let l = layout::compute(w, h, false);
    let bar = views::build_bar(&container, l.bar, proxy.clone()).expect("navigation bar");
    let pane_rect = layout::compute(w, h, true).pane.expect("pane");
    let pane = views::build_pane(&container, pane_rect, proxy.clone()).expect("menu pane");
    let _ = pane.set_visible(false);

    let mut browser = Browser {
        window: window.clone(),
        container,
        context: WebContext::new(Some(data.join("site-data"))),
        rules,
        proxy: proxy.clone(),
        data,
        bar,
        pane,
        pane_open: false,
        entries,
        running: HashMap::new(),
        pane_notice,
        last_bar: String::new(),
        next_gen: 1,
        dirty: false,
        last_save: Instant::now(),
        no_save,
        save_failure_reported: false,
    };
    // At launch the terminal is shown (D23).
    let fx = browser.entries.launch();
    browser.apply(fx);
    if !browser.pane_notice.is_empty() {
        browser.pane_open = true;
        browser.arrange();
        browser.push_pane();
        browser.push_bar("");
    }

    // Test hooks.
    if let Ok(start) = std::env::var("UB_START_URL") {
        browser.handle_chrome(ChromeMessage::Navigate { input: start });
    }
    if let Ok(url) = std::env::var("UB_TEST_CHROME_NAV") {
        let _ = browser.bar.load_url(&url);
    }
    let mut script = Script::from_env();
    let exit_at = std::env::var("UB_EXIT_AFTER_MS")
        .ok()
        .and_then(|ms| ms.parse::<u64>().ok())
        .map(|ms| Instant::now() + Duration::from_millis(ms));

    let mut next_poll = Instant::now() + POLL;
    event_loop.run(move |event, _target, control_flow| {
        // Polls run on a fixed clock: a stream of other events must not keep
        // pushing them back.
        if Instant::now() >= next_poll {
            browser.poll();
            for (target, message) in script.due() {
                run_script_step(&mut browser, &target, message);
            }
            next_poll = Instant::now() + POLL;
        }
        *control_flow = ControlFlow::WaitUntil(next_poll);
        if exit_at.map_or(false, |t| Instant::now() >= t) {
            browser.flush();
            testlog::event("exit", serde_json::json!({}));
            *control_flow = ControlFlow::Exit;
            return;
        }
        match event {
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => {
                browser.flush();
                *control_flow = ControlFlow::Exit
            }
            Event::WindowEvent { event: WindowEvent::Resized(physical), .. } => {
                let physical: PhysicalSize<u32> = physical;
                let logical: LogicalSize<u32> = physical.to_logical(browser.window.scale_factor());
                browser.arrange();
                let applied = |v: &WebView| {
                    v.bounds().ok().map(|b| {
                        let size = b.size.to_logical::<f64>(browser.window.scale_factor());
                        let pos = b.position.to_logical::<f64>(browser.window.scale_factor());
                        serde_json::json!([pos.x, pos.y, size.width, size.height])
                    })
                };
                let shown = browser.entries.shown().and_then(|e| browser.running.get(&e.id)).map(|r| applied(r.view()));
                testlog::event(
                    "layout",
                    serde_json::json!({
                        "width": logical.width, "height": logical.height,
                        "bar": applied(&browser.bar), "content": shown,
                    }),
                );
            }
            Event::UserEvent(event) => match resolve_event(&browser, event) {
                None => {}
                Some(AppEvent::Chrome(message)) => browser.handle_chrome(message),
                Some(AppEvent::Pane(message)) => browser.handle_pane(message),
                Some(AppEvent::Terminal { id, message }) => browser.handle_terminal(&id, message),
                Some(AppEvent::PtyOutput { id, bytes }) => browser.handle_output(&id, bytes),
                Some(AppEvent::PtyExited { id }) => {
                    testlog::event("shell-exited", serde_json::json!({ "entry": id }));
                    if let Some(Running::Terminal(t)) = browser.running.get_mut(&id) {
                        t.pty = None;
                        t.exited = true;
                        if t.ready {
                            let _ = t.view.evaluate_script("window.ub.exited();");
                        }
                    }
                }
                Some(AppEvent::PageLoad { id, started, url }) => {
                    if let Some(Running::Page(p)) = browser.running.get_mut(&id) {
                        p.loading = started;
                    }
                    testlog::event("page-load", serde_json::json!({ "entry": id, "started": started, "url": url }));
                    if started && browser.entries.set_url(&id, &url) {
                        browser.save_soon();
                        browser.push_pane();
                    }
                    if !started {
                        probe_cookies(&browser, &id);
                    }
                    browser.push_bar("");
                }
                Some(AppEvent::LoadBegan { id }) => {
                    if let Some(Running::Page(p)) = browser.running.get_mut(&id) {
                        p.loading = true;
                    }
                    browser.push_bar("");
                }
                Some(AppEvent::Title { id, title }) => {
                    if browser.entries.set_title(&id, &title) {
                        browser.save_soon();
                        browser.push_pane();
                    }
                }
                Some(AppEvent::Refused { id, reason, .. }) => {
                    if browser.entries.shown().map(|e| e.id == id).unwrap_or(false) {
                        browser.push_bar(reason_text(reason));
                    }
                }
                Some(AppEvent::PopupRefused { id }) => {
                    if browser.entries.shown().map(|e| e.id == id).unwrap_or(false) {
                        browser.push_bar("Refused: the page tried to open a new window");
                    }
                }
                Some(AppEvent::DownloadRefused { id }) => {
                    if browser.entries.shown().map(|e| e.id == id).unwrap_or(false) {
                        browser.push_bar("Refused: downloads aren't available yet");
                    }
                }
            },
            _ => {}
        }
    });
}
