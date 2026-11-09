# Policy: what a content view may request

This module is the request policy for content views (D20). A content view is
a web view showing a page from the web or from a local app; it is untrusted.
Every request such a view makes is either allowed or refused, and this module
decides which.

The rule is Default by trust: a content view gets the page the user asked
for, over HTTPS, and everything else is refused unless it is listed here as an
exception. The one broad exception is local apps. A local app is a page served
from the local machine itself, at `localhost`, `127.0.0.1` or `[::1]`. It may
use plain HTTP and unencrypted WebSockets, including for its own requests back
to the local machine, which is how development servers usually serve. A local
app is still an untrusted content view: the exception widens what it may
load, not what it may do (D20 records why making local apps trusted was
rejected). Plain HTTP anywhere else is refused, which is the HTTPS-only rule
(D9).

`classify`, at the end of this file, is the single source of truth. It is
called directly for top-level navigations, by `navigation.rs` (which works
out whether the user asked for the page and which page the navigation comes
from) and by `main.rs`. The many requests a page makes for its own parts
(images, scripts, fetches, frames) are not checked by Rust code; WebKit
refuses them using
content-blocking rules that `content_rules` generates from the same host
lists, and its tests check that the rules and `classify` agree. Everything
here is plain Rust with no view or window, so it is tested directly (the
tests are in `policy.tests.md`).

Hosts are taken from the `url` crate's parser, which follows the WHATWG URL
standard that WebKit follows too. So a host is judged in the form the engine
will use: `http://127.1/` has already become the IPv4 address `127.0.0.1`,
and an IPv4-mapped IPv6 address is an IPv6 host.

```rust
use url::{Host, Url};
```

## What is being checked

A request is either a top-level navigation of the content view's main frame,
or a subresource: anything a page loads itself, such as an image, script,
fetch, WebSocket or frame.

A top-level navigation carries whether the user asked for it. It is
user-initiated when the user typed the address, or when no page is loaded
yet, so nothing but the user can have started it. A navigation started by a
page (a link the page follows by itself, a script, a redirect) is not.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    TopLevel {
        user_initiated: bool,
    },
    Subresource,
}
```

## The answer

A refusal carries a reason, which `main.rs` turns into the message the user
sees when a page they asked for is refused. The reasons are:

- `Unparseable`: the target is not a URL at all.
- `Credentials`: the URL carries a username or password
  (`https://bank.example@evil.example/`). These are refused for every scheme
  and every kind of request, since the part before the `@` is a classic way
  to make a URL look like it goes somewhere else.
- `File`: a `file:` URL. Content views never read local files.
- `DataOrJavascript`: a `data:`, `javascript:` or `blob:` URL where it would
  become a page of its own (see below).
- `OtherScheme`: any other scheme, such as `mailto:`, `tel:`, `ftp:` or the
  custom schemes that launch other apps; also `about:` pages other than the
  two a frame starts on.
- `PlainHttp`: `http:` or `ws:` to anywhere but the local machine.
- `LocalFromPublic`: a request to the local machine or local network that
  none of the exceptions covers. Despite the name, the initiator need not be
  a public page: the same reason is given when the initiator is unknown or
  has no host, and when a local app reaches past the local machine to the
  local network.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Unparseable,
    Credentials,
    File,
    DataOrJavascript,
    OtherScheme,
    PlainHttp,
    LocalFromPublic,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    Allow,
    Refuse(Reason),
}
```

## Hosts

Host names are compared as keys: lowercased and without a trailing dot, so
`LOCALHOST.` and `localhost` are the same host. A trailing dot makes a name
absolute in DNS but names the same machine, so without this a page could
slip past a check by adding one.

```rust
fn domain_key(d: &str) -> String {
    d.trim_end_matches('.').to_ascii_lowercase()
}
```

### Loopback: where a local app is served from

`is_loopback` recognises the hosts a local app may be served from over plain
HTTP: the name `localhost`, the IPv4 address `127.0.0.1`, and the IPv6
loopback `[::1]` or its IPv4-mapped form `[::ffff:127.0.0.1]`.

This is deliberately narrower than "the local machine". Only `127.0.0.1` is
accepted, not the rest of `127.0.0.0/8`, and only the name `localhost`, not
names under it such as `app.localhost`. Those still count as the local
machine for `is_local_network` below, so public pages may not reach them,
but they don't get the local-app exception. `address.md` also uses this
function, to give typed local addresses `http://` instead of `https://`.

```rust
pub fn is_loopback(host: &Host<&str>) -> bool {
    match host {
        Host::Domain(d) => domain_key(d) == "localhost",
        Host::Ipv4(ip) => ip.octets() == [127, 0, 0, 1],
        Host::Ipv6(ip) => ip.is_loopback() || ip.to_ipv4_mapped().map_or(false, |v4| v4.octets() == [127, 0, 0, 1]),
    }
}
```

### The local network

These name suffixes are used only on local networks: `.localhost` names the
local machine, `.local` is multicast DNS, and `.internal`, `.lan` and
`.home.arpa` are used for home and company networks. `content_rules` builds
its suffix patterns from this same list, which is why it is visible to the
crate.

```rust
pub(crate) const LOCAL_SUFFIXES: &[&str] = &[".localhost", ".local", ".internal", ".lan", ".home.arpa"];
```

`is_local_network` recognises hosts on the local machine or the local
network. Public pages may not reach these (D20); this is what stops a web
page from probing a router's admin page or a development server. It covers:

- every loopback host, as above;
- names: a single-label name with no dot (an intranet name such as
  `router`), and names ending in one of the local suffixes;
- IPv4: all of `127.0.0.0/8`, the private ranges (`10/8`, `172.16/12`,
  `192.168/16`), link-local `169.254/16`, the unspecified `0.0.0.0` (which
  reaches the local machine on common systems), and carrier-grade NAT
  `100.64.0.0/10`, which the standard library has no test for;
- IPv6: the unspecified `[::]`, unique local `fc00::/7`, link local
  `fe80::/10`, and an IPv4-mapped address whose IPv4 address is local by the
  rules above.

Names are judged by their form only. A public name whose DNS points at a
private address is not caught here; the check happens before any lookup, and
nothing in this module resolves names.

The short comments in the IPv4 and IPv6 arms label the range each bit test
stands for.

```rust
pub fn is_local_network(host: &Host<&str>) -> bool {
    if is_loopback(host) {
        return true;
    }
    match host {
        Host::Domain(d) => {
            let d = domain_key(d);
            !d.contains('.') || LOCAL_SUFFIXES.iter().any(|s| d.ends_with(s))
        }
        Host::Ipv4(ip) => {
            let o = ip.octets();
            ip.is_loopback()
                || ip.is_private()
                || ip.is_link_local()
                || ip.is_unspecified()
                || (o[0] == 100 && (64..128).contains(&o[1])) // carrier-grade NAT
        }
        Host::Ipv6(ip) => {
            let s = ip.segments();
            ip.is_unspecified()
                || (s[0] & 0xfe00) == 0xfc00 // unique local
                || (s[0] & 0xffc0) == 0xfe80 // link local
                || ip.to_ipv4_mapped().map_or(false, |v4| is_local_network(&Host::Ipv4(v4)))
        }
    }
}
```

Two helpers work on whole URLs. `is_loopback_url` asks whether a URL's host
is loopback; a URL with no host (`about:blank`, `data:`, `blob:`) is not.
`host_key` turns a URL's host into a string that can be compared: a name
becomes its key as above, and an IP address its standard text form, which
the parser has already made canonical. The port is not part of it, so
`192.168.1.1:8443` and `192.168.1.1` are the same host.

```rust
fn is_loopback_url(url: &Url) -> bool {
    url.host().map_or(false, |h| is_loopback(&h))
}

fn host_key(url: &Url) -> Option<String> {
    match url.host()? {
        Host::Domain(d) => Some(domain_key(d)),
        other => Some(other.to_string()),
    }
}
```

## Classifying a request

`classify` takes the target URL, the kind of request, and the initiator: the
URL of the page making the request, or for a navigation the page being
navigated away from, if known. It works on strings, so callers can pass the
engine's URLs as they come.

Two checks come before anything else. A target that doesn't parse is
refused, and so is one carrying credentials, whatever its scheme or kind.

Then three facts about the request are worked out, all of which only ever
widen what is allowed:

- `from_local_app`: the initiator is a loopback URL, so the request comes
  from a local app. Its scheme doesn't matter, only its host.
- `same_host`: the initiator and the target have the same host. This is the
  case of a device's own page (a router's or printer's page the user opened)
  loading its own files.
- `user`: this is a top-level navigation the user asked for.

An initiator that doesn't parse, or has no host, gives none of these, so an
unusual initiator (`about:blank`, a `data:` or `blob:` URL, garbage) can
never open the local network.

```rust
pub fn classify(target: &str, kind: Kind, initiator: Option<&str>) -> Decision {
    let Ok(url) = Url::parse(target) else {
        return Decision::Refuse(Reason::Unparseable);
    };
    if !url.username().is_empty() || url.password().is_some() {
        return Decision::Refuse(Reason::Credentials);
    }
    let initiator = initiator.and_then(|i| Url::parse(i).ok());
    let from_local_app = initiator.as_ref().map_or(false, is_loopback_url);
    let same_host = match (&initiator, host_key(&url)) {
        (Some(i), Some(t)) => host_key(i).as_deref() == Some(t.as_str()),
        _ => false,
    };
    let user = matches!(kind, Kind::TopLevel { user_initiated: true });
```

The decision then goes by scheme:

- `about:` is allowed only as `about:blank` and `about:srcdoc`, the two
  documents a frame starts as. Every other `about:` page is refused.
- `data:` and `blob:` are allowed as subresources: inline images, generated
  media and the like are part of a page. As a top-level navigation they are
  refused: D20 refuses top-level `data:` and `javascript:` URLs, and `blob:`
  is treated the same way, as page content rather than a destination.
  `javascript:` is refused for every kind of request. The arm order matters here: the subresource arm comes first, so
  only what it doesn't take reaches the refusal.
- `file:` is always refused.
- `https:` and `wss:` are allowed unless the target is on the local machine
  or local network. A local target is still allowed when the user asked for
  it, when it is the initiator's own host, or when a local app reaches back to
  the local machine (loopback to loopback). A local app reaching the local
  network beyond its own machine is refused.
- `http:` and `ws:` are refused outright unless the target is loopback: a
  LAN device or `127.0.0.2` over plain HTTP is refused even when typed. A
  loopback target is then allowed when the user asked for it or a local app
  reaches back to the local machine, and refused otherwise. `same_host` plays
  no part here, since the only hosts left are loopback ones, and a loopback
  initiator is already a local app.
- Any other scheme is refused.

```rust
    match url.scheme() {
        "about" => match url.as_str() {
            "about:blank" | "about:srcdoc" => Decision::Allow,
            _ => Decision::Refuse(Reason::OtherScheme),
        },
        "data" | "blob" if kind == Kind::Subresource => Decision::Allow,
        "data" | "javascript" | "blob" => Decision::Refuse(Reason::DataOrJavascript),
        "file" => Decision::Refuse(Reason::File),
        "https" | "wss" => {
            let local = url.host().map_or(false, |h| is_local_network(&h));
            let to_loopback = is_loopback_url(&url);
            if !local || user || same_host || (to_loopback && from_local_app) {
                Decision::Allow
            } else {
                Decision::Refuse(Reason::LocalFromPublic)
            }
        }
        "http" | "ws" => {
            if !is_loopback_url(&url) {
                Decision::Refuse(Reason::PlainHttp)
            } else if user || from_local_app {
                Decision::Allow
            } else {
                Decision::Refuse(Reason::LocalFromPublic)
            }
        }
        _ => Decision::Refuse(Reason::OtherScheme),
    }
}
```
