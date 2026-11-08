//! Judging the content view's navigations (WHY.md D20).
//!
//! The engine reports a navigation as a URL, and on Linux also whether it is
//! a redirect and what kind it is. It doesn't say which page or frame started
//! it. This module keeps the state needed to judge it soundly:
//!
//! - **The committed page**: the document actually showing. It is updated
//!   from inside the engine's commit callback, so there is no window in which
//!   a new page is judged as the old one.
//! - **The main frame's load in flight** (Linux): the URL the main frame is
//!   loading, followed through its redirects. A redirect is judged against it:
//!   the server that answered with the redirect. (A frame's redirect is judged
//!   the same way here; frame loads to the local network are also blocked by
//!   the content rules whenever the top page is public.)
//! - **Everything allowed since the last commit**: used when the engine
//!   gives no redirect information (macOS), and as the fallback: every one of
//!   them must allow the navigation, which is conservative. Frames starting
//!   at `about:blank` or `about:srcdoc` make no requests and are left out.
//! - **A user action**: the exact URL the user typed or chose with back,
//!   forward or reload. It is used once, only for that URL, never for a form
//!   submission, and is dropped when a page commits or the user stops.

use std::time::{Duration, Instant};

use url::Url;

use crate::policy::{self, Decision, Kind};

/// How long a user action stays valid for the navigation it starts.
pub const USER_ACTION_WINDOW: Duration = Duration::from_secs(5);

/// The canonical form of a URL, so the user's URL and the engine's compare
/// equal. Unparseable text is kept as is.
pub fn canonical(url: &str) -> String {
    Url::parse(url).map(|u| u.to_string()).unwrap_or_else(|_| url.to_string())
}

/// What the engine says about a navigation. Every field is `None` when the
/// engine doesn't say (macOS).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct NavInfo {
    pub is_redirect: Option<bool>,
    /// True for a form submission (GET or POST).
    pub is_form: Option<bool>,
}

#[derive(Default)]
pub struct Navigator {
    committed: Option<String>,
    main_in_flight: Option<String>,
    /// The latest navigation allowed that wasn't a redirect: when the main
    /// frame starts loading, this is what it loads.
    last_allowed_start: Option<String>,
    since_commit: Vec<String>,
    user_action: Option<(String, Instant)>,
}

/// The outcome of a navigation check.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Judgement {
    pub decision: Decision,
    pub user: bool,
}

impl Navigator {
    /// The page actually showing, if any.
    pub fn committed(&self) -> Option<&str> {
        self.committed.as_deref()
    }

    /// The user asked for this exact URL.
    pub fn user_action(&mut self, url: &str, now: Instant) {
        self.user_action = Some((canonical(url), now));
    }

    /// The user stopped the load: their pending action no longer applies.
    pub fn stop(&mut self) {
        self.user_action = None;
        self.main_in_flight = None;
    }

    /// The main frame started loading (Linux). WebKitGTK still reports the
    /// old page's URL at this point when a page starts the navigation, so the
    /// URL loading is taken from the navigation just allowed; `engine_url` is
    /// used only if there is none.
    pub fn main_load_started(&mut self, engine_url: &str) {
        self.main_in_flight = Some(self.last_allowed_start.take().unwrap_or_else(|| engine_url.to_string()));
    }

    /// The main frame's load was redirected to `url` (Linux).
    pub fn main_redirected(&mut self, url: &str) {
        self.main_in_flight = Some(url.to_string());
    }

    /// A load committed: `url` is now the page showing.
    pub fn commit(&mut self, url: &str) {
        self.committed = Some(url.to_string());
        self.main_in_flight = None;
        self.since_commit.clear();
        self.user_action = None;
    }

    fn initiators(&self, info: NavInfo) -> Vec<Option<&str>> {
        let since = self.since_commit.iter().map(|s| Some(s.as_str()));
        match info.is_redirect {
            Some(true) => match &self.main_in_flight {
                Some(url) => vec![Some(url.as_str())],
                None => since.collect(),
            },
            Some(false) => vec![self.committed.as_deref()],
            None => {
                // Nothing has loaded yet: the only navigations are the
                // user's and their redirects, so only those are judged.
                let committed = if self.committed.is_none() && !self.since_commit.is_empty() {
                    None
                } else {
                    Some(self.committed.as_deref())
                };
                committed.into_iter().chain(since).collect()
            }
        }
    }

    /// Judges a navigation.
    pub fn decide(&mut self, url: &str, info: NavInfo, now: Instant) -> Judgement {
        let target = canonical(url);
        let user = info.is_form != Some(true)
            && matches!(&self.user_action, Some((u, at)) if *u == target && now.saturating_duration_since(*at) <= USER_ACTION_WINDOW);
        let decision = if user {
            self.user_action = None;
            policy::classify(url, Kind::TopLevel { user_initiated: true }, self.committed.as_deref())
        } else {
            let initiators = self.initiators(info);
            if initiators.is_empty() {
                policy::classify(url, Kind::TopLevel { user_initiated: false }, None)
            } else {
                initiators
                    .into_iter()
                    .map(|i| policy::classify(url, Kind::TopLevel { user_initiated: false }, i))
                    .find(|d| *d != Decision::Allow)
                    .unwrap_or(Decision::Allow)
            }
        };
        if decision == Decision::Allow && !url.starts_with("about:") {
            self.since_commit.push(url.to_string());
            if info.is_redirect != Some(true) {
                self.last_allowed_start = Some(url.to_string());
            }
        }
        Judgement { decision, user }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::policy::Reason;

    const LOCAL: &str = "http://localhost:9080/app";
    const PUBLIC: &str = "https://public.example/page";
    const NAV: NavInfo = NavInfo { is_redirect: Some(false), is_form: Some(false) };
    const REDIRECT: NavInfo = NavInfo { is_redirect: Some(true), is_form: Some(false) };
    const FORM: NavInfo = NavInfo { is_redirect: Some(false), is_form: Some(true) };
    const MAC: NavInfo = NavInfo { is_redirect: None, is_form: None };

    fn t0() -> Instant {
        Instant::now()
    }

    fn allowed(n: &mut Navigator, url: &str, info: NavInfo) -> bool {
        n.decide(url, info, t0()).decision == Decision::Allow
    }

    /// Simulates the engine starting the main frame's load (Linux).
    fn main_nav(n: &mut Navigator, url: &str) -> bool {
        let ok = allowed(n, url, NAV);
        if ok {
            // As WebKitGTK does: the engine still reports the old page here.
            let old = n.committed().unwrap_or("about:blank").to_string();
            n.main_load_started(&old);
        }
        ok
    }

    #[test]
    fn a_public_page_linked_from_a_local_app_cannot_redirect_back_to_localhost() {
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(main_nav(&mut n, "https://public.example/redir"));
        assert_eq!(n.decide("http://localhost:9080/PWNED", REDIRECT, t0()).decision, Decision::Refuse(Reason::LocalFromPublic));
        // Without redirect information (macOS), the same.
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(allowed(&mut n, "https://public.example/redir", MAC));
        assert!(!allowed(&mut n, "http://localhost:9080/PWNED", MAC));
    }

    #[test]
    fn a_redirect_is_judged_by_the_main_frames_load_not_the_last_frame() {
        // The local app navigates to a slow public page, then makes another
        // navigation of its own before the public server redirects.
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(main_nav(&mut n, "https://evil.example/slow-redirect"));
        assert!(allowed(&mut n, "http://localhost:9080/frame", NAV));
        assert!(!allowed(&mut n, "http://localhost:9080/PWNED", REDIRECT));
        // And a local app's own login redirect works beside a public embed.
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(allowed(&mut n, "https://video.example/embed", NAV));
        assert!(main_nav(&mut n, "http://localhost:9080/login"));
        assert!(allowed(&mut n, "http://localhost:9080/dashboard", REDIRECT));
    }

    #[test]
    fn a_new_page_is_judged_as_itself_from_the_moment_it_commits() {
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(main_nav(&mut n, "https://evil.example/"));
        n.commit("https://evil.example/");
        assert!(!allowed(&mut n, "http://localhost:9080/PWNED-js", NAV));
    }

    #[test]
    fn back_forward_and_reload_tokens_only_cover_their_own_url() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action("https://public.example/page#state", t0());
        let page = n.decide("http://localhost:9080/PWNED", NAV, t0());
        assert_eq!(page.decision, Decision::Refuse(Reason::LocalFromPublic));
        assert!(!page.user);
    }

    #[test]
    fn a_page_still_showing_cannot_borrow_the_users_typed_address() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action("http://localhost:9080/slow", t0());
        assert!(main_nav(&mut n, "http://localhost:9080/slow"));
        assert!(!allowed(&mut n, "http://localhost:9080/PWNED", NAV));
    }

    #[test]
    fn the_committed_page_is_the_one_last_committed() {
        let mut n = Navigator::default();
        assert_eq!(n.committed(), None);
        n.commit(PUBLIC);
        n.commit(LOCAL);
        assert_eq!(n.committed(), Some(LOCAL));
    }

    #[test]
    fn a_redirect_is_judged_by_the_server_that_answered_after_earlier_redirects() {
        // The user opens a local app, which redirects to a public sign-in
        // page; that public server's redirect back to localhost is judged
        // as coming from it, not from the local app the load started at.
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action(LOCAL, t0());
        assert!(main_nav(&mut n, LOCAL));
        assert!(allowed(&mut n, "https://sso.example/login", REDIRECT));
        n.main_redirected("https://sso.example/login");
        assert_eq!(
            n.decide("http://localhost:9080/PWNED-callback", REDIRECT, t0()).decision,
            Decision::Refuse(Reason::LocalFromPublic)
        );
    }

    #[test]
    fn without_redirect_information_a_page_still_showing_cannot_borrow_the_users_address() {
        // macOS: the user's local app was allowed, but the public page is
        // still the one showing, so its own navigation to localhost is refused.
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action("http://localhost:9080/slow", t0());
        assert!(allowed(&mut n, "http://localhost:9080/slow", MAC));
        assert!(!allowed(&mut n, "http://localhost:9080/PWNED", MAC));
    }

    #[test]
    fn a_page_cannot_use_up_the_users_token() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action("http://localhost:9080/mine", t0());
        assert!(!allowed(&mut n, "http://localhost:9080/other", NAV));
        assert!(allowed(&mut n, "http://localhost:9080/mine", NAV));
    }

    #[test]
    fn a_form_submission_never_counts_as_the_user() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action(LOCAL, t0());
        let form = n.decide(LOCAL, FORM, t0());
        assert!(!form.user);
        assert_ne!(form.decision, Decision::Allow);
        // The token is still there for the user's own navigation.
        assert!(allowed(&mut n, LOCAL, NAV));
    }

    #[test]
    fn tokens_end_at_commit_and_stop() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action(LOCAL, t0());
        n.commit("https://public.example/other");
        assert!(!allowed(&mut n, LOCAL, NAV));
        n.user_action(LOCAL, t0());
        n.stop();
        assert!(!allowed(&mut n, LOCAL, NAV));
    }

    #[test]
    fn user_tokens_expire_and_are_used_once() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        let then = t0();
        n.user_action("http://localhost:9080/x", then);
        assert_eq!(n.decide("http://localhost:9080/x", NAV, then + USER_ACTION_WINDOW).decision, Decision::Allow);
        n.user_action("http://localhost:9080/x", then);
        let late = then + USER_ACTION_WINDOW + Duration::from_millis(1);
        assert_ne!(n.decide("http://localhost:9080/x", NAV, late).decision, Decision::Allow);
    }

    #[test]
    fn the_users_url_matches_in_canonical_form() {
        let mut n = Navigator::default();
        n.user_action("http://localhost:8080", t0());
        assert!(allowed(&mut n, "http://localhost:8080/", NAV));
    }

    #[test]
    fn a_typed_refused_scheme_is_refused_even_as_the_user() {
        let mut n = Navigator::default();
        n.user_action("file:///etc/passwd", t0());
        let j = n.decide("file:///etc/passwd", NAV, t0());
        assert!(j.user);
        assert_eq!(j.decision, Decision::Refuse(Reason::File));
    }

    #[test]
    fn a_typed_local_app_may_redirect_within_itself() {
        for start in [None, Some(PUBLIC)] {
            // Linux.
            let mut n = Navigator::default();
            if let Some(p) = start {
                n.commit(p);
            }
            n.user_action("http://localhost:9080/", t0());
            assert!(main_nav(&mut n, "http://localhost:9080/"));
            assert!(allowed(&mut n, "http://localhost:9080/login", REDIRECT));
        }
        // macOS, as the first load.
        let mut n = Navigator::default();
        n.user_action("http://localhost:9080/", t0());
        assert!(allowed(&mut n, "http://localhost:9080/", MAC));
        assert!(allowed(&mut n, "http://localhost:9080/login", MAC));
    }

    #[test]
    fn a_local_app_works_normally() {
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(main_nav(&mut n, "http://localhost:9080/next"));
        assert!(allowed(&mut n, "http://localhost:9080/after-redirect", REDIRECT));
    }

    #[test]
    fn blank_and_srcdoc_frames_do_not_block_a_local_app() {
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(allowed(&mut n, "about:blank", MAC));
        assert!(allowed(&mut n, "about:srcdoc", MAC));
        assert!(allowed(&mut n, "http://localhost:9080/next", MAC));
    }

    #[test]
    fn without_redirect_information_a_public_frame_is_conservative() {
        // On macOS a public frame in a local app refuses the app's own links
        // until the next commit: safe, at the cost of those links.
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(allowed(&mut n, "https://video.example/embed", MAC));
        assert!(!allowed(&mut n, "http://localhost:9080/about", MAC));
        n.commit("http://localhost:9080/app");
        assert!(allowed(&mut n, "http://localhost:9080/about", MAC));
        // On Linux the frame doesn't matter.
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert!(allowed(&mut n, "https://video.example/embed", NAV));
        assert!(allowed(&mut n, "http://localhost:9080/about", NAV));
    }

    #[test]
    fn a_refused_navigation_changes_nothing() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        assert!(!allowed(&mut n, "http://localhost:9080/a", NAV));
        assert!(!allowed(&mut n, "http://localhost:9080/b", REDIRECT));
    }
}
