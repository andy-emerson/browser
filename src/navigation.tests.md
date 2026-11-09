# Navigation: tests

These tests play the engine's part: they commit pages, record user actions
and report navigations as each platform would, and check what the navigator
decides. Most are attacks a public page might try against a local app, each
with the case it must not break.

The constants are a local app and a public page, and the `NavInfo` each
kind of navigation carries: an ordinary navigation, a redirect and a form
submission as Linux reports them, and the nothing macOS reports. `main_nav`
reports a navigation and, if it is allowed, starts the main frame's load
the way WebKitGTK does, with the old page's URL.

The clock types are imported here, not taken from `super::*`, so the
tests don't depend on what the module itself imports.

```rust
use super::*;
use crate::policy::Reason;
use std::time::{Duration, Instant};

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

// Simulates the engine starting the main frame's load (Linux).
fn main_nav(n: &mut Navigator, url: &str) -> bool {
    let ok = allowed(n, url, NAV);
    if ok {
        // As WebKitGTK does: the engine still reports the old page here.
        let old = n.committed().unwrap_or("about:blank").to_string();
        n.main_load_started(&old);
    }
    ok
}
```

## Redirects

A public page a local app links to can't redirect back to the local
machine, on either platform. A redirect is judged by the main frame's load,
not by whatever navigation came last, so a later navigation by the local app
can't vouch for a public server's redirect, and a public embed can't block
the local app's own redirect. A new page is judged as itself from the moment
it commits.

```rust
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
```

## The user's token

A token covers only its own URL, so a page can't borrow it for another, or
borrow the user's typed address while the old page is still showing (on
Linux or macOS). The committed page is the last one committed. A redirect
after earlier redirects is judged by the server that answered last. A page
can't use up the token by navigating elsewhere first; a form submission
never counts as the user and leaves the token in place; tokens end at a
commit and at stop, are used once, and match in canonical form. A typed address the policy refuses is refused even though
it is the user's.

```rust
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
fn user_tokens_are_used_once() {
    let mut n = Navigator::default();
    n.commit(PUBLIC);
    let then = t0();
    n.user_action("http://localhost:9080/x", then);
    let first = n.decide("http://localhost:9080/x", NAV, then);
    assert!(first.user && first.decision == Decision::Allow, "control: the first use is the user's: {first:?}");
    let again = n.decide("http://localhost:9080/x", NAV, then);
    assert!(!again.user, "a used token was used again: {again:?}");
    assert_eq!(again.decision, Decision::Refuse(Reason::LocalFromPublic));
}

```

## The token is not cleared by time

The token says "the user asked for this address". Time doesn't end it:
only the engine's report that a navigation began (the main frame's load
started, or a page committed), or the user stopping the load. A token
recorded long ago is still honoured if nothing else happened. Each test that
an event clears the token first shows, at the same instant and with nothing
else changed, that without the event the token is honoured; so the event
alone makes the difference. The navigation judged is one a public page could
not make by itself (to a local app), so `user` and the decision both show
whether the token was used.

```rust
fn token_at(then: Instant) -> Navigator {
    let mut n = Navigator::default();
    n.commit(PUBLIC);
    n.user_action(LOCAL, then);
    n
}

#[test]
fn a_token_older_than_five_seconds_is_still_honoured() {
    let then = t0();
    for later in [Duration::from_secs(5) + Duration::from_millis(1), Duration::from_secs(60), Duration::from_secs(3600)] {
        let mut n = token_at(then);
        let j = n.decide(LOCAL, NAV, then + later);
        assert!(j.user, "a token {later:?} old was not honoured: {j:?}");
        assert_eq!(j.decision, Decision::Allow, "{later:?}");
    }
    // Control: the same navigation with no token is refused.
    let mut n = Navigator::default();
    n.commit(PUBLIC);
    assert_eq!(n.decide(LOCAL, NAV, then).decision, Decision::Refuse(Reason::LocalFromPublic));
}

#[test]
fn an_old_token_is_still_used_once() {
    let then = t0();
    let late = then + Duration::from_secs(60);
    let mut n = token_at(then);
    assert!(n.decide(LOCAL, NAV, late).user, "control: the old token is honoured once");
    let again = n.decide(LOCAL, NAV, late);
    assert!(!again.user && again.decision != Decision::Allow, "an old token was used twice: {again:?}");
}

#[test]
fn the_main_loads_start_clears_the_token() {
    let then = t0();
    // Control: the page navigates somewhere else first; the token survives that.
    let mut n = token_at(then);
    assert!(allowed(&mut n, "https://public.example/next", NAV));
    assert!(n.decide(LOCAL, NAV, then).user, "control: the token survives a page's own navigation");
    // With the main frame's load starting for that navigation, it is gone.
    let mut n = token_at(then);
    assert!(main_nav(&mut n, "https://public.example/next"));
    let j = n.decide(LOCAL, NAV, then);
    assert!(!j.user, "the token outlived the main load's start: {j:?}");
    assert_ne!(j.decision, Decision::Allow);
    // The same when the load that started is for the user's own address but
    // was never judged as theirs (the engine reports it as started).
    let mut n = token_at(then);
    n.main_load_started(LOCAL);
    assert!(!n.decide(LOCAL, NAV, then).user, "the token outlived the start of a load of its own URL");
}

#[test]
fn a_commit_clears_the_token() {
    let then = t0();
    let mut n = token_at(then);
    n.commit(PUBLIC);
    let j = n.decide(LOCAL, NAV, then);
    assert!(!j.user && j.decision != Decision::Allow, "the token outlived a commit: {j:?}");
}

#[test]
fn stop_clears_the_token() {
    let then = t0();
    let mut n = token_at(then);
    n.stop();
    let j = n.decide(LOCAL, NAV, then);
    assert!(!j.user && j.decision != Decision::Allow, "the token outlived stop: {j:?}");
}
```

## Canonical form and refused schemes

```rust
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
```

## What must keep working

A typed local app may redirect within itself, whether or not a page was
showing before, and on macOS as the first load. A local app works normally,
and its blank and srcdoc frames don't block it. On macOS a public frame in
a local app does block the app's links until the next commit, which is the
conservative cost; on Linux it doesn't. A refused navigation changes
nothing.

```rust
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
```
