# Policy: what the browser itself refuses

This module is the request policy for content views (D20). A content view is
a web view showing a page from the web or from a local app; it is untrusted.

Most of what a page must not do, WebKit already refuses by itself: a page
can't open `file:` or `data:` URLs, launch other apps, open pop-ups without
a click, or load plain-HTTP parts on an HTTPS page. The browser adds no code
for these (D20). What is left here is what WebKit doesn't refuse:

- **Plain HTTP to public sites** (D9). Plain HTTP is allowed to the local
  machine and the local network, typed or linked, since routers, printers
  and local apps usually serve it. Every public site needs HTTPS.
- **URLs carrying credentials** (`user:pass@host`), typed or navigated to by
  a page (a link, a script or a form). WebKit opens them, and the part
  before the `@` disguises where a link goes. A server's redirect to one is
  followed: WebKit strips the credentials before it asks the navigation
  hook, so the address it goes to has nothing before its host to disguise
  it.
- **A typed `javascript:` URL.** A typed address never runs as code. A page's
  own `javascript:` link runs inside that page, as in every browser.
- **The local-network guard.** A public page's own requests (images,
  scripts, fetches, frames, WebSockets) to the local machine or the local
  network are refused. That is done by WebKit's content rules, which
  `content_rules` writes from the hosts defined here (D60). Going to a local
  page is allowed: a link, a redirect, a script or a form opens it as its
  own untrusted page.

Everything else is allowed: a typed `file:` URL opens, as WebKit opens it,
and a local page is an ordinary untrusted page.

`check`, at the end of this file, judges a navigation: an address the user
typed (by `main.rs`, before loading it) and every navigation of a content
view (by `views.rs`, from the engine's navigation hook). Everything here is
plain Rust with no view or window, so it is tested directly (the tests are
in `policy.tests.md`).

Hosts are taken from the `url` crate's parser, which follows the WHATWG URL
standard that WebKit follows too. So a host is judged in the form the engine
will use: `http://127.1/` has already become the IPv4 address `127.0.0.1`,
and an IPv4-mapped IPv6 address is an IPv6 host.

```rust
use url::{Host, Url};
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

### Loopback

`is_loopback` recognises the usual names of the local machine itself: the
name `localhost`, the IPv4 address `127.0.0.1`, and the IPv6 loopback
`[::1]` or its IPv4-mapped form `[::ffff:127.0.0.1]`. `address.md` uses it to
give a typed local app's address `http://` instead of `https://`, since
local apps mostly serve plain HTTP.

It is deliberately narrower than "the local machine": only `127.0.0.1`, not
the rest of `127.0.0.0/8`, and only the name `localhost`, not names under it
such as `app.localhost`. Those still count as the local machine for
`is_local_network` below.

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
network: the hosts plain HTTP may go to (D9), and the hosts a public page's
own requests may not reach (D20), which is what stops a web page from
probing a router's admin page or a development server. It covers:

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
private address is not caught here (B4); the check happens before any
lookup, and nothing in this module resolves names.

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

## The answer

A refusal carries a reason, which `main.rs` turns into the notice the user
sees. The reasons are:

- `Unparseable`: the target is not a URL at all.
- `Credentials`: the URL carries a username or password
  (`https://bank.example@evil.example/`).
- `Script`: a typed `javascript:` URL.
- `PlainHttp`: `http:` to a host that isn't on the local machine or the
  local network.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Unparseable,
    Credentials,
    Script,
    PlainHttp,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    Allow,
    Refuse(Reason),
}
```

## Checking a navigation

`check` takes the target URL and whether the user typed it. A page's
navigation and the user's are judged alike, except for `javascript:`: typed,
it is refused; started by a page, it runs in that page, so it is allowed if
the engine's hook is asked about it. Back, forward and reload go to
addresses the view has already been allowed, and are judged as a page's
navigation would be, by the hook.

The checks, in order: a target that doesn't parse is refused; a typed
`javascript:` URL is refused; a URL with a username or password is refused,
whatever its scheme; plain `http:` is refused unless its host is on the
local machine or the local network. Everything else is allowed, and left to
WebKit.

The engine's hook can't tell a frame's navigation from the page's, so a
frame is judged the same way: a local app can't frame a public site over
plain HTTP. A public page framing a local one is refused by the content
rules instead (`content_rules`).

```rust
pub fn check(target: &str, typed: bool) -> Decision {
    let Ok(url) = Url::parse(target) else {
        return Decision::Refuse(Reason::Unparseable);
    };
    if typed && url.scheme() == "javascript" {
        return Decision::Refuse(Reason::Script);
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Decision::Refuse(Reason::Credentials);
    }
    if url.scheme() == "http" && !url.host().is_some_and(|h| is_local_network(&h)) {
        return Decision::Refuse(Reason::PlainHttp);
    }
    Decision::Allow
}
```
