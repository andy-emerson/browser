//! Judging the content view's navigations (WHY.md D20).
//!
//! The engine reports a navigation as a URL (and, on Linux, whether it is a
//! redirect). It doesn't say which page started it. This module keeps the
//! state needed to judge that soundly:
//!
//! - **The committed page**, the document actually showing, updated only
//!   when a load commits. A page that is still showing while another loads
//!   is still the one making its own navigations.
//! - **The last allowed navigation**, which a redirect comes from: the server
//!   that answered with the redirect, not the page before it.
//! - **Everything allowed since the last commit**, used when the engine can't
//!   say whether a navigation is a redirect (macOS): every one of them must
//!   allow the navigation, which is conservative.
//! - **A user action**: the exact URL the user typed or chose with back,
//!   forward or reload, used once and only for that URL.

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

#[derive(Default)]
pub struct Navigator {
    committed: Option<String>,
    last_allowed: Option<String>,
    since_commit: Vec<String>,
    user_action: Option<(String, Instant)>,
}

/// The outcome of a navigation check, with what it was judged against.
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

    /// The user asked for this exact URL (typed it, or chose it with back,
    /// forward or reload).
    pub fn user_action(&mut self, url: &str, now: Instant) {
        self.user_action = Some((canonical(url), now));
    }

    /// A load committed: `url` is now the page showing.
    pub fn commit(&mut self, url: &str) {
        self.committed = Some(url.to_string());
        self.since_commit.clear();
    }

    /// Judges a navigation. `is_redirect` is `None` when the engine can't
    /// say.
    pub fn decide(&mut self, url: &str, is_redirect: Option<bool>, now: Instant) -> Judgement {
        let target = canonical(url);
        let user = match &self.user_action {
            Some((u, at)) if *u == target && now.duration_since(*at) <= USER_ACTION_WINDOW => true,
            _ => false,
        };
        let decision = if user {
            self.user_action = None;
            policy::classify(url, Kind::TopLevel { user_initiated: true }, self.committed.as_deref())
        } else {
            let initiators: Vec<Option<&str>> = match is_redirect {
                Some(true) => vec![self.last_allowed.as_deref()],
                Some(false) => vec![self.committed.as_deref()],
                None => std::iter::once(self.committed.as_deref())
                    .chain(self.since_commit.iter().map(|s| Some(s.as_str())))
                    .collect(),
            };
            initiators
                .into_iter()
                .map(|i| policy::classify(url, Kind::TopLevel { user_initiated: false }, i))
                .find(|d| *d != Decision::Allow)
                .unwrap_or(Decision::Allow)
        };
        if decision == Decision::Allow {
            self.last_allowed = Some(url.to_string());
            self.since_commit.push(url.to_string());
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

    fn t0() -> Instant {
        Instant::now()
    }

    #[test]
    fn a_public_page_linked_from_a_local_app_cannot_redirect_back_to_localhost() {
        for redirect_known in [Some(true), None] {
            let mut n = Navigator::default();
            n.commit(LOCAL);
            // The local app links to a public page...
            let first = n.decide("https://public.example/redir", redirect_known.map(|_| false), t0());
            assert_eq!(first.decision, Decision::Allow);
            // ...which answers with a redirect to the local app.
            let hop = n.decide("http://localhost:9080/PWNED", redirect_known, t0());
            assert_eq!(hop.decision, Decision::Refuse(Reason::LocalFromPublic), "{redirect_known:?}");
        }
    }

    #[test]
    fn back_forward_and_reload_tokens_only_cover_their_own_url() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        // The user clicks Back; the back item is a pushState entry of the
        // same page, so the engine asks nothing. The page then navigates.
        n.user_action("https://public.example/page#state", t0());
        let page = n.decide("http://localhost:9080/PWNED", Some(false), t0());
        assert_eq!(page.decision, Decision::Refuse(Reason::LocalFromPublic));
        assert!(!page.user);
    }

    #[test]
    fn a_page_still_showing_cannot_borrow_the_users_typed_address() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action("http://localhost:9080/slow", t0());
        assert_eq!(n.decide("http://localhost:9080/slow", Some(false), t0()).decision, Decision::Allow);
        // The old page keeps running until the new one commits.
        let racer = n.decide("http://localhost:9080/PWNED", Some(false), t0());
        assert_eq!(racer.decision, Decision::Refuse(Reason::LocalFromPublic));
    }

    #[test]
    fn a_page_cannot_use_up_the_users_token() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        n.user_action("http://localhost:9080/mine", t0());
        // The page tries something else first; the token is kept.
        assert_ne!(n.decide("http://localhost:9080/other", Some(false), t0()).decision, Decision::Allow);
        assert_eq!(n.decide("http://localhost:9080/mine", Some(false), t0()).decision, Decision::Allow);
    }

    #[test]
    fn user_tokens_expire_and_are_used_once() {
        let mut n = Navigator::default();
        n.commit(PUBLIC);
        let then = t0();
        n.user_action("http://localhost:9080/x", then);
        let late = then + USER_ACTION_WINDOW + Duration::from_millis(1);
        assert_ne!(n.decide("http://localhost:9080/x", Some(false), late).decision, Decision::Allow);
        n.user_action("http://localhost:9080/x", then);
        assert_eq!(n.decide("http://localhost:9080/x", Some(false), then).decision, Decision::Allow);
        assert_ne!(n.decide("http://localhost:9080/x", Some(false), then).decision, Decision::Allow);
    }

    #[test]
    fn the_users_url_matches_in_canonical_form() {
        let mut n = Navigator::default();
        n.user_action("http://localhost:8080", t0());
        assert_eq!(n.decide("http://localhost:8080/", Some(false), t0()).decision, Decision::Allow);
    }

    #[test]
    fn a_local_app_works_normally() {
        let mut n = Navigator::default();
        n.commit(LOCAL);
        assert_eq!(n.decide("http://localhost:9080/next", Some(false), t0()).decision, Decision::Allow);
        assert_eq!(n.decide("http://localhost:9080/after-redirect", Some(true), t0()).decision, Decision::Allow);
    }

    #[test]
    fn with_redirects_known_a_public_frame_does_not_block_a_local_apps_links() {
        let mut n = Navigator::default();
        n.commit(LOCAL);
        // A public iframe inside the local app.
        assert_eq!(n.decide("https://video.example/embed", Some(false), t0()).decision, Decision::Allow);
        assert_eq!(n.decide("http://localhost:9080/about", Some(false), t0()).decision, Decision::Allow);
    }

    #[test]
    fn without_redirect_information_the_check_is_conservative() {
        // On macOS the same sequence refuses the local link until the next
        // commit: safe, at the cost of that link.
        let mut n = Navigator::default();
        n.commit(LOCAL);
        n.decide("https://video.example/embed", None, t0());
        assert_ne!(n.decide("http://localhost:9080/about", None, t0()).decision, Decision::Allow);
        n.commit("http://localhost:9080/app");
        assert_eq!(n.decide("http://localhost:9080/about", None, t0()).decision, Decision::Allow);
    }
}
