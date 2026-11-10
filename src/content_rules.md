# Content rules: the local-network guard

A public page may not reach the local machine or the local network with its
own requests: images, style sheets, scripts, fonts, fetches, WebSockets and
frames (D20). No Rust code sees those requests, so WebKit refuses them,
against content-blocking rules that this module writes (D60). The rules do
that one job, and nothing else: what else a page may load is WebKit's to
decide.

The rules are a list of JSON objects in WebKit's content-blocker format. Each
has a trigger (a regular expression on the URL, plus conditions such as the
kind of load) and an action (here, block the load, or undo earlier blocks).
The same JSON is compiled by WebKitGTK's user content filters on Linux and by
`WKContentRuleListStore` on macOS (`platform::compile_content_rules`).
`main.rs` compiles it once at startup and exits rather than show web content
without it, since without the rules the guard doesn't hold.

The rules must say the same thing as `policy::is_local_network`. They are
built from the same suffix list (`policy::LOCAL_SUFFIXES`), and the tests in
`content_rules.tests.md` run every rule against a grid of pages and targets
and compare the result with `is_local_network`.

```rust
use serde_json::{json, Value};
```

## Writing hosts as patterns

WebKit's rule regexes are a small subset of regular expressions. In
particular they have no alternation (`|`) and no counted repeats (`{2}`),
so a pattern can't say "this host or that one", and each host pattern below
becomes a rule of its own. WebKit matches them against the URL
case-insensitively, which is its default, and hands them URLs in their
standard form: an IPv4 address is always four decimal numbers, and an IPv6
address is written in lowercase hex with its longest run of zeros
shortened to `::`.

A name or IPv4 pattern ends where the host does: an optional port, written
as digits (a group, which WebKit's subset has), and the `/` that starts the
path, which every URL these rules see has. A pattern that ended at any `:`
would also match a username, as `user` in `user:pw@cdn.example`.

### The local network

These are the patterns for hosts on the local machine or the local network.
They mirror `policy::is_local_network`, whose section in `policy.md` explains
the ranges. Names ending in one of `policy::LOCAL_SUFFIXES` are added to them
when the rules are built, below.

- `localhost`, with an optional trailing dot.
- Single-label names, the intranet names such as `router`: a host with no dot
  (or only a trailing one). The character class
  also excludes `@` and `[`, so the pattern can't run into credentials or an
  IPv6 address.
- IPv4: `127/8`, `10/8`, `192.168/16`, `169.254/16`, `172.16/12` (as three
  patterns, 16 to 19, 20 to 29 and 30 to 31), carrier-grade NAT `100.64/10`
  (as four patterns, 64 to 69, 70 to 99, 100 to 119 and 120 to 127), and
  `0.0.0.0`. Splitting a range across several patterns is how a range is
  written without alternation. Each numeric pattern allows only digits and
  dots up to the port or path, so a name that merely begins like an address,
  such as `127.example.com`, doesn't match.
- IPv6: loopback `[::1]`, unspecified `[::]`, unique local `fc00::/7` and
  link local `fe80::/10`. A range is matched on the first group of four hex
  digits followed by its colon, so a short form such as `[fc::1]` (which is
  `00fc::1`, outside the range) doesn't match.
- IPv4-mapped IPv6 (`[::ffff:…]`) whose IPv4 address is local: the standard
  form writes the IPv4 address as two hex groups, so `127/8` is `7f` and two
  more hex digits, `10/8` is `a` and two more, `192.168/16` is `c0a8`,
  `169.254/16` is `a9fe`, `172.16/12` is `ac1` and one more, `100.64/10` is
  `64` followed by `4` to `7` and one more, and `0.0.0.0` is `[::ffff:0:0]`.

```rust
const LOCAL_NETWORK: &[&str] = &[
    r"localhost\.?(:[0-9]+)?/",
    r"[^./:@\[]+\.?(:[0-9]+)?/",
    r"127\.[0-9.]*(:[0-9]+)?/",
    r"10\.[0-9.]*(:[0-9]+)?/",
    r"192\.168\.[0-9.]*(:[0-9]+)?/",
    r"169\.254\.[0-9.]*(:[0-9]+)?/",
    r"172\.1[6-9]\.[0-9.]*(:[0-9]+)?/",
    r"172\.2[0-9]\.[0-9.]*(:[0-9]+)?/",
    r"172\.3[01]\.[0-9.]*(:[0-9]+)?/",
    r"100\.6[4-9]\.[0-9.]*(:[0-9]+)?/",
    r"100\.[7-9][0-9]\.[0-9.]*(:[0-9]+)?/",
    r"100\.1[01][0-9]\.[0-9.]*(:[0-9]+)?/",
    r"100\.12[0-7]\.[0-9.]*(:[0-9]+)?/",
    r"0\.0\.0\.0(:[0-9]+)?/",
    r"\[::1\]",
    r"\[::\]",
    r"\[f[cd][0-9a-f][0-9a-f]:",
    r"\[fe[89ab][0-9a-f]:",
    r"\[::ffff:7f[0-9a-f][0-9a-f]:",
    r"\[::ffff:a[0-9a-f][0-9a-f]:",
    r"\[::ffff:c0a8:",
    r"\[::ffff:a9fe:",
    r"\[::ffff:ac1[0-9a-f]:",
    r"\[::ffff:64[4-7][0-9a-f]:",
    r"\[::ffff:0:0\]",
];
```

`local_hosts` is that list with one pattern per local suffix added: any
host ending in the suffix, with an optional trailing dot.

```rust
fn local_hosts() -> Vec<String> {
    let suffixes = crate::policy::LOCAL_SUFFIXES.iter().map(|s| format!(r"[^/:@]*{}\.?(:[0-9]+)?/", s.replace('.', r"\.")));
    LOCAL_NETWORK.iter().map(|p| p.to_string()).chain(suffixes).collect()
}
```

### Where a host pattern starts

A request's URL is matched with a host pattern right after its scheme
(`ANY_SCHEME`), and again after a username or password (`AFTER_CREDENTIALS`:
anything up to an `@` before the first `/`, `?` or `#`), so credentials
can't carry a request past the guard.

A page is a local app when its own URL is `http:` or `https:` on a local
host (`LOCAL_PAGE`). Its URL never carries credentials, since a navigation
to one is refused (`policy::check`). A page from `file:`, `data:` or
`about:` is not a local app: it counts as public (D20).

```rust
const ANY_SCHEME: &str = r"^[a-z]+://";
const AFTER_CREDENTIALS: &str = r"^[a-z]+://[^/?#]*@";
const LOCAL_PAGE: &str = r"^https?://";
```

## Kinds of load

These are WebKit's names for the kinds of load a page makes itself. The
`document` type is left out: a top-level document is a navigation, and
going to a local page is allowed. Frames are documents too, and are covered
by a second rule for each pattern, below.

```rust
const SUBRESOURCE_TYPES: &[&str] = &[
    "image", "style-sheet", "script", "font", "raw", "svg-document", "media", "popup", "ping", "fetch",
    "websocket", "other", "csp-report",
];
```

## A blocking rule

`block` turns one URL pattern into two blocking rules: one for every
subresource type, and one for documents loaded in a child frame.

```rust
fn block(pattern: &str) -> Vec<Value> {
    let sub = json!({ "url-filter": pattern, "resource-type": SUBRESOURCE_TYPES });
    let frame = json!({ "url-filter": pattern, "resource-type": ["document"], "load-context": ["child-frame"] });
    vec![
        json!({ "trigger": sub, "action": { "type": "block" } }),
        json!({ "trigger": frame, "action": { "type": "block" } }),
    ]
}
```

## The rule list

`rules_json` is what the platform code compiles. Serializing a JSON value
can't fail, so the `expect` never fires.

```rust
pub fn rules_json() -> String {
    serde_json::to_string(&rules()).expect("rules serialize")
}
```

WebKit applies the rules in order, and order is how an exception is
written: an `ignore-previous-rules` action undoes the blocks of the rules
before it that matched. So the list is in two parts.

First, every request to a local host is blocked, for every page: one pair
of rules for each host pattern, after the scheme and after credentials.

Last, the exception for local apps: a rule that matches every request, but
only when the top page is a local app (`if-top-url`, one pattern for each
local host), and ignores the previous rules. So a local app reaches the
local network, and what it may reach beyond is WebKit's to decide.

The guard judges by the top page, the page in the address field. A frame
inside a local app is judged as the local app, whatever its own address:
a public page the local app frames is not stopped from reaching the local
network.

```rust
fn rules() -> Vec<Value> {
    let hosts = local_hosts();
    let mut rules = Vec::new();
    for h in &hosts {
        rules.extend(block(&format!("{ANY_SCHEME}{h}")));
        rules.extend(block(&format!("{AFTER_CREDENTIALS}{h}")));
    }
    let local_pages: Vec<String> = hosts.iter().map(|h| format!("{LOCAL_PAGE}{h}")).collect();
    rules.push(json!({
        "trigger": { "url-filter": ".*", "if-top-url": local_pages },
        "action": { "type": "ignore-previous-rules" }
    }));
    rules
}
```
