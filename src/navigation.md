# Navigation: judging a content view's navigations

A content view shows a website, and a website may try to navigate: follow a
link, submit a form, redirect, or run a script that sets `location`. Every
such navigation is checked before the engine is allowed to make it. The
rules themselves are the request policy of D20, in the `policy` module:
`policy::classify` takes the URL, whether the user asked for it, and the
initiator (the page the navigation comes from), and returns allow or refuse.
The rule that matters most here is that a public page may not reach the
local machine or local network, while a local app may.

What this module adds is the initiator. The engine reports a navigation as
a URL, and on Linux also whether it is a redirect and whether it is a form
submission. It doesn't say which page or frame started it. So to judge a
navigation soundly, something has to remember which pages could have
started it. That is the `Navigator`, one per content view, fed by the
view's engine callbacks (in `views.rs` and `platform/linux.rs`) and asked
to judge each navigation as it happens.

It keeps five pieces of state:

- **The committed page**: the document actually showing. It is updated from
  inside the engine's commit callback, so there is no window in which a new
  page is judged as the old one.
- **The main frame's load in flight** (Linux): the URL the main frame is
  loading, followed through its redirects. A redirect is judged against it:
  the server that answered with the redirect. A frame's redirect is judged
  the same way, since the engine doesn't tell them apart; frame loads to the
  local network are also blocked by the content rules whenever the top page
  is public (`content_rules`).
- **Everything allowed since the last commit**: used when the engine gives
  no redirect information (macOS), and as the fallback when the main frame's
  load isn't known. Every one of them must allow the navigation, which is
  conservative: any page that might have started it can veto it. Frames
  starting at `about:blank` or `about:srcdoc` make no requests and are left
  out.
- **A user action**: the exact URL the user typed, or chose with back,
  forward or reload. It is used once, only for that URL, never for a form
  submission. It is dropped when it is used, when a page commits, when the
  user stops the load, and, on Linux only, when the engine reports that the
  main frame's load started or failed. On macOS the engine reports neither, so there the
  action ends only at a commit, at stop, or when it is used.
- **A user load**: whether a navigation judged as the user's was allowed
  and hasn't yet committed. The commit reports it, so `main.rs` can save
  the navigator when a navigation the user started commits.

The design aims to fail closed. Where the module can't tell who started a
navigation, it judges it against every candidate, and refuses if any of
them would be refused.

```rust
use url::Url;

use crate::policy::{self, Decision, Kind};
```

## The user's action

When the user types an address or presses back, forward or reload, `main.rs`
records the URL that should load as a user action. The navigation the
engine then reports for that URL is judged as the user's: the policy lets
the user go where a page may not, such as to a local app from a public page.

The action is a token for one navigation: it matches only its own URL, and
is used up by the first navigation it matches. It is not ended by time,
since no clock says how long the engine takes to report a navigation, and
so the functions that record and judge it take no time argument. It is ended
instead by the engine's reports that a navigation began (a commit; on
Linux also the main frame's load starting) or failed (Linux), and by the
user's own stop: after any of these, the navigation the user asked for has
either happened or won't, so the token has nothing left to stand for.

The URL the user gave and the URL the engine reports may be written
differently (`http://localhost:8080` against `http://localhost:8080/`). Both
are put in the canonical form the `url` crate prints before they are
compared. Text that doesn't parse as a URL is kept as is, so it can match
only itself.

```rust
pub fn canonical(url: &str) -> String {
    Url::parse(url).map(|u| u.to_string()).unwrap_or_else(|_| url.to_string())
}
```

## What the engine says

`NavInfo` is what the engine says about a navigation besides its URL:
whether it is a redirect, and whether it is a form submission (by GET or
POST). On Linux WebKitGTK's policy hook reports both. On macOS wry's hook
reports only the URL, so both fields are `None` there, and
`NavInfo::default()` is what macOS passes.

```rust
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct NavInfo {
    pub is_redirect: Option<bool>,
    pub is_form: Option<bool>,
}
```

## The navigator's state

The fields are the five pieces of state above, plus one more,
`last_allowed_start`: the latest allowed navigation that wasn't a redirect.
It exists for a quirk of WebKitGTK, explained under `main_load_started`
below: when the main frame starts loading, this is the URL it is loading.

A new navigator knows nothing: no page committed, nothing in flight, no
user action, and no user load.

```rust
#[derive(Default)]
pub struct Navigator {
    committed: Option<String>,
    main_in_flight: Option<String>,
    last_allowed_start: Option<String>,
    since_commit: Vec<String>,
    user_action: Option<String>,
    user_load: bool,
}
```

## The judgement

Judging a navigation gives the policy's decision, and whether the user's
action was used for it. `user` is reported even when the decision is a
refusal (a typed `file:` URL is the user's and is still refused); the
caller logs it.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Judgement {
    pub decision: Decision,
    pub user: bool,
}
```

## Following the engine

The methods below are called from the engine's callbacks and from the
user's actions, and keep the state current.

`committed` gives the page showing, if any. `user_action` records the URL
the user asked for, in canonical form. `stop` is called when the user stops
the load: their pending action no longer applies, the load in flight is
forgotten, and no user load is pending any more. `load_failed` is called
when the engine reports that the main frame's load failed (Linux), and
clears the same state.

```rust
impl Navigator {
    pub fn committed(&self) -> Option<&str> {
        self.committed.as_deref()
    }

    pub fn user_action(&mut self, url: &str) {
        self.user_action = Some(canonical(url));
    }

    pub fn stop(&mut self) {
        self.user_action = None;
        self.main_in_flight = None;
        self.user_load = false;
    }

    pub fn load_failed(&mut self) {
        self.user_action = None;
        self.main_in_flight = None;
        self.user_load = false;
    }
```

On Linux, `main_load_started` is called when the main frame starts loading.
WebKitGTK still reports the old page's URL at that point when a page starts
the navigation, so the URL being loaded is taken from the navigation just
allowed (`last_allowed_start`, which is used up here). The URL the engine
gives is used only if there is none. A navigation has now begun, so the
user's pending action, if it is still there, is dropped: if this load was
the user's, the action was already used when it was judged.

```rust
    pub fn main_load_started(&mut self, engine_url: &str) {
        self.main_in_flight = Some(self.last_allowed_start.take().unwrap_or_else(|| engine_url.to_string()));
        self.user_action = None;
    }
```

When the main frame's load is redirected (Linux), the load in flight
becomes the redirect's target: that is the server that will answer next, so
a further redirect is judged against it, not against where the load began.

```rust
    pub fn main_redirected(&mut self, url: &str) {
        self.main_in_flight = Some(url.to_string());
    }
```

When a load commits, its URL is the page showing. Everything that belonged
to the load before it ends there: the load in flight, the navigations
allowed since the last commit, the user's action and the user load.
`commit` returns whether a user load was pending, that is, whether this is
most likely the commit of a navigation the user started. A page's own
navigation that commits while the user's is still pending is reported as
the user's too; the caller only saves the navigator for it, which is
harmless.

```rust
    pub fn commit(&mut self, url: &str) -> bool {
        self.committed = Some(url.to_string());
        self.main_in_flight = None;
        self.since_commit.clear();
        self.user_action = None;
        std::mem::take(&mut self.user_load)
    }
```

## Who may have started a navigation

`initiators` lists the pages a navigation is judged against. An entry of
`None` stands for an unknown initiator, which the policy treats as a page
that is not a local app. Which list is used depends on what the engine
said:

- **A redirect (Linux).** The redirect came from the server answering the
  main frame's load, so it is judged against that load alone. If no main
  frame load is in flight (none has started since the last commit, or the
  user stopped it), every navigation allowed since the last commit is used
  instead.
- **Not a redirect (Linux).** The navigation is judged against the
  committed page alone (`None` if nothing has committed yet), whichever
  frame started it. Navigations allowed since the commit are not used, so a
  frame loaded since then does not affect the judgement.
- **Nothing said (macOS).** The navigation could be anything: a redirect
  from any load since the commit, or a navigation by the committed page. So
  it is judged against the committed page and every navigation allowed
  since. There is one exception: if nothing has committed yet but some
  navigation has been allowed, the committed page (`None`) is left out.
  Before the first commit, the only navigations are the user's and their
  redirects, so only those are judged.

```rust
    fn initiators(&self, info: NavInfo) -> Vec<Option<&str>> {
        let since = self.since_commit.iter().map(|s| Some(s.as_str()));
        match info.is_redirect {
            Some(true) => match &self.main_in_flight {
                Some(url) => vec![Some(url.as_str())],
                None => since.collect(),
            },
            Some(false) => vec![self.committed.as_deref()],
            None => {
                let committed = if self.committed.is_none() && !self.since_commit.is_empty() {
                    None
                } else {
                    Some(self.committed.as_deref())
                };
                committed.into_iter().chain(since).collect()
            }
        }
    }
```

## Judging

`decide` judges one navigation and updates the state for it.

First, whether it is the user's. It is if a user action is pending for this
exact URL (in canonical form), and the engine hasn't said it is a form
submission. A form is
excluded because a page can submit a form to any URL, including the one the
user just typed, and would then borrow the user's permission. Only a form
the engine reports as one is excluded: on macOS, where `is_form` is `None`,
the check can't see forms.

If it is the user's, the action is used up, and the navigation is judged as
the user's with no initiator: what the user asked for doesn't depend on the
page it replaces. If the policy allows it, a user load is now pending.

Otherwise it is judged as a page's, against each initiator in turn, and
the first refusal is the decision. If there are no initiators at all (a
redirect with no load in flight and nothing allowed since the commit), it
is judged against an unknown initiator rather than allowed unjudged.

A navigation that is allowed is remembered as one that might start a later
navigation, and, if it isn't a redirect, as the latest start, for
`main_load_started`. `about:` URLs are not remembered: the only ones the
policy allows are `about:blank` and `about:srcdoc`, the empty documents a
frame starts as, and they make no requests. A refused navigation changes
nothing.

```rust
    pub fn decide(&mut self, url: &str, info: NavInfo) -> Judgement {
        let target = canonical(url);
        let user = info.is_form != Some(true) && self.user_action.as_deref() == Some(target.as_str());
        let decision = if user {
            self.user_action = None;
            policy::classify(url, Kind::TopLevel { user_initiated: true }, None)
        } else {
            let mut initiators = self.initiators(info);
            if initiators.is_empty() {
                initiators.push(None);
            }
            initiators
                .into_iter()
                .map(|i| policy::classify(url, Kind::TopLevel { user_initiated: false }, i))
                .find(|d| *d != Decision::Allow)
                .unwrap_or(Decision::Allow)
        };
        if user && decision == Decision::Allow {
            self.user_load = true;
        }
        if decision == Decision::Allow && !url.starts_with("about:") {
            self.since_commit.push(url.to_string());
            if info.is_redirect != Some(true) {
                self.last_allowed_start = Some(url.to_string());
            }
        }
        Judgement { decision, user }
    }
}
```

Every navigation is classified as `Kind::TopLevel`, frames' included,
since the engine doesn't say which frame a navigation is for.

The macOS rule has a cost, which the tests record. When a local app embeds
a public frame, that frame's URL is among the navigations allowed since the
commit, so it vetoes the app's own links to the local machine until the
app's next commit: safe, at the cost of those links. On Linux the frame
doesn't matter, because a navigation that isn't a redirect is judged
against the committed page only.
