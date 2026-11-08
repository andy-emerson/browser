//! Untitled Browser: window, views and the event loop.

mod platform;
mod testlog;
mod views;

use std::cell::RefCell;
use std::path::PathBuf;
use std::rc::Rc;
use std::time::{Duration, Instant};

use tao::dpi::{LogicalSize, PhysicalSize};
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::window::WindowBuilder;
use wry::{WebContext, WebView};

use untitled::ipc::{ChromeMessage, ChromeState};
use untitled::{address, content_rules, layout, policy};
use untitled::navigation::{self, Navigator};

/// Events delivered to the event loop from view callbacks.
#[derive(Debug)]
pub enum AppEvent {
    /// A validated message from the chrome view.
    Chrome(ChromeMessage),
    /// The content view started or finished loading.
    PageLoad { started: bool, url: String },
    /// The request policy refused a navigation.
    Refused { url: String, reason: policy::Reason },
    /// A page asked to open a new window, and it was refused.
    PopupRefused,
    /// A download was refused (until G9 decides where downloads go).
    DownloadRefused,
    /// The main frame started loading (Linux; before the commit).
    LoadBegan,
}

/// How often the engine's URL and history are re-read, to catch changes
/// pages make without loading (such as history.pushState).
const POLL: Duration = Duration::from_millis(250);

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

struct Browser {
    chrome: WebView,
    content: WebView,
    nav: Rc<RefCell<Navigator>>,
    loading: bool,
    last_url: String,
    last_history: (bool, bool),
}

impl Browser {
    /// The URL to show: the committed page, or the engine's current URL
    /// when it is the same origin (a page changing its own address with
    /// history.pushState). A URL the engine is still loading, or one that was
    /// refused, is never shown as if it were the page.
    fn shown_url(&self) -> String {
        let engine = self.content.url().unwrap_or_default();
        let committed = self.nav.borrow().committed().map(str::to_string);
        match committed {
            None => engine,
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

    fn push(&mut self, notice: &str) {
        let url = self.shown_url();
        let d = address::display(&url);
        let state = ChromeState {
            url: url.clone(),
            before: d.before,
            domain: d.domain,
            after: d.after,
            loading: self.loading,
            can_go_back: self.content.can_go_back().unwrap_or(false),
            can_go_forward: self.content.can_go_forward().unwrap_or(false),
            notice: notice.to_string(),
        };
        self.last_url = url;
        self.last_history = (state.can_go_back, state.can_go_forward);
        testlog::event("address", serde_json::json!({ "url": state.url, "domain": state.domain, "notice": notice }));
        if let Ok(json) = serde_json::to_string(&state) {
            let _ = self.chrome.evaluate_script(&format!("window.ub && window.ub.update({json});"));
        }
    }

    /// Re-reads the engine's state and pushes it if anything changed.
    fn poll(&mut self) {
        let url = self.shown_url();
        let history = (
            self.content.can_go_back().unwrap_or(false),
            self.content.can_go_forward().unwrap_or(false),
        );
        if url != self.last_url || history != self.last_history {
            self.push("");
        }
    }

    /// Loads what the user asked for. It is checked here first, because
    /// some addresses (`javascript:`) never reach the engine's navigation
    /// check at all.
    fn navigate_user(&mut self, url: &str) {
        let committed = self.nav.borrow().committed().map(str::to_string);
        let decision = policy::classify(url, policy::Kind::TopLevel { user_initiated: true }, committed.as_deref());
        if let policy::Decision::Refuse(reason) = decision {
            testlog::event("navigation", serde_json::json!({ "url": url, "user": true, "decision": format!("{decision:?}") }));
            self.push(reason_text(reason));
            return;
        }
        self.nav.borrow_mut().user_action(url, Instant::now());
        let _ = self.content.load_url(url);
    }

    /// Marks back, forward or reload as the user's own action, for the exact
    /// URL it will go to.
    fn user_history_action(&mut self, url: Option<String>) {
        if let Some(url) = url {
            self.nav.borrow_mut().user_action(&url, Instant::now());
        }
    }

    fn handle_chrome(&mut self, message: ChromeMessage) {
        testlog::event("chrome-message", serde_json::json!({ "message": format!("{message:?}") }));
        match message {
            ChromeMessage::Ready => self.push(""),
            // Back, forward and reload are the user's own actions, like typing.
            ChromeMessage::Back => {
                self.user_history_action(platform::history_url(&self.content, true));
                let _ = self.content.go_back();
            }
            ChromeMessage::Forward => {
                self.user_history_action(platform::history_url(&self.content, false));
                let _ = self.content.go_forward();
            }
            ChromeMessage::Reload => {
                // The page being reloaded: what the address field shows.
                let shown = self.shown_url();
                self.user_history_action(Some(shown));
                let _ = self.content.reload();
            }
            ChromeMessage::Stop => {
                self.nav.borrow_mut().stop();
                platform::stop(&self.content);
                self.loading = false;
                self.push("");
            }
            ChromeMessage::Navigate { input } => match address::normalize_input(&input) {
                Some(url) => self.navigate_user(&navigation::canonical(&url)),
                None => self.push("Not an address. Type a web address, such as example.com"),
            },
        }
    }
}

/// Test hook: when `UB_TEST_COOKIE_PROBE` names a URL, log the cookies each
/// view would send to it, after every finished load. The chrome view must
/// never see the content view's cookies (D28).
fn probe_cookies(browser: &Browser) {
    let Ok(url) = std::env::var("UB_TEST_COOKIE_PROBE") else { return };
    let names = |v: &WebView| -> Vec<String> {
        v.cookies_for_url(&url).map(|c| c.iter().map(|c| c.name().to_string()).collect()).unwrap_or_default()
    };
    testlog::event(
        "cookie-probe",
        serde_json::json!({ "content": names(&browser.content), "chrome": names(&browser.chrome) }),
    );
}

fn main() {
    let event_loop = EventLoopBuilder::<AppEvent>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    let window = WindowBuilder::new()
        .with_title("Untitled Browser")
        .with_inner_size(LogicalSize::new(1200.0, 800.0))
        .with_min_inner_size(LogicalSize::new(layout::MIN_WIDTH as f64, layout::MIN_HEIGHT as f64))
        .build(&event_loop)
        .expect("window");

    let size: LogicalSize<u32> = window.inner_size().to_logical(window.scale_factor());
    let l = layout::compute(size.width, size.height);
    let container = platform::Container::new(&window);

    let data = data_dir();
    let mut context = WebContext::new(Some(data.join("site-data")));
    let nav = Rc::new(RefCell::new(Navigator::default()));

    let content = views::build_content_view(&container, &mut context, l.content, nav.clone(), proxy.clone())
        .expect("content view");
    platform::harden_content_view(&content);
    if let Err(e) = platform::install_content_rules(&content, &content_rules::rules_json(), &data.join("content-rules")) {
        // Without the rules the request policy can't hold for subresources;
        // refuse to show web content rather than run without them.
        eprintln!("content rules failed to compile: {e}");
        testlog::event("content-rules-failed", serde_json::json!({ "error": e }));
        std::process::exit(2);
    }
    testlog::event("content-rules-installed", serde_json::json!({}));
    let chrome = views::build_chrome_view(&container, l.bar, proxy.clone()).expect("chrome view");

    let mut browser = Browser {
        chrome,
        content,
        nav,
        loading: false,
        last_url: String::new(),
        last_history: (false, false),
    };
    if let Ok(start) = std::env::var("UB_START_URL") {
        browser.navigate_user(&navigation::canonical(&start));
    }
    // Test hook: try to move the chrome view off its bundled page. Its
    // navigation handler must refuse (D7).
    if let Ok(url) = std::env::var("UB_TEST_CHROME_NAV") {
        let _ = browser.chrome.load_url(&url);
    }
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
            next_poll = Instant::now() + POLL;
        }
        *control_flow = ControlFlow::WaitUntil(next_poll);
        if exit_at.map_or(false, |t| Instant::now() >= t) {
            testlog::event("exit", serde_json::json!({}));
            *control_flow = ControlFlow::Exit;
            return;
        }
        match event {
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => *control_flow = ControlFlow::Exit,
            Event::WindowEvent { event: WindowEvent::Resized(physical), .. } => {
                let physical: PhysicalSize<u32> = physical;
                let logical: LogicalSize<u32> = physical.to_logical(window.scale_factor());
                let l = layout::compute(logical.width, logical.height);
                views::set_bounds(&browser.chrome, l.bar);
                views::set_bounds(&browser.content, l.content);
                // What the engine reports back, not what was asked for.
                let applied = |v: &WebView| {
                    v.bounds().ok().map(|b| {
                        let size = b.size.to_logical::<f64>(window.scale_factor());
                        let pos = b.position.to_logical::<f64>(window.scale_factor());
                        serde_json::json!([pos.x, pos.y, size.width, size.height])
                    })
                };
                testlog::event(
                    "layout",
                    serde_json::json!({
                        "width": logical.width, "height": logical.height,
                        "bar": applied(&browser.chrome), "content": applied(&browser.content),
                    }),
                );
            }
            Event::UserEvent(AppEvent::Chrome(message)) => browser.handle_chrome(message),
            Event::UserEvent(AppEvent::PageLoad { started, url }) => {
                // "Started" is reported when a load commits (already recorded
                // by the view's callback); loading continues until "finished".
                browser.loading = started;
                testlog::event("page-load", serde_json::json!({ "started": started, "url": url }));
                if !started {
                    probe_cookies(&browser);
                }
                browser.push("");
            }
            Event::UserEvent(AppEvent::Refused { reason, .. }) => browser.push(reason_text(reason)),
            Event::UserEvent(AppEvent::PopupRefused) => browser.push("Refused: the page tried to open a new window"),
            Event::UserEvent(AppEvent::LoadBegan) => {
                browser.loading = true;
                browser.push("");
            }
            Event::UserEvent(AppEvent::DownloadRefused) => browser.push("Refused: downloads aren't available yet"),
            _ => {}
        }
    });
}
