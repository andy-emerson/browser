# Content rules: the request policy for what a page loads

The request policy (D20, in `policy.md`) has two halves. Top-level
navigations of a content view are checked in Rust, by `policy::classify`.
Everything a page loads for itself (images, style sheets, scripts, fonts,
fetches, WebSockets, frames) is checked by WebKit, against content-blocking
rules that this module generates. No Rust code checks those requests, so
for them the rules are the policy.

The rules are a list of JSON objects in WebKit's content-blocker format. Each
has a trigger (a regular expression on the URL, plus conditions such as the
kind of load) and an action (here, block the load, or undo earlier blocks).
The same JSON is compiled by WebKitGTK's user content filters on Linux and by
`WKContentRuleListStore` on macOS (`platform::compile_content_rules`).
`main.rs` compiles it once at startup and exits rather than show web content
without it, since without the rules the policy can't hold for subresources.

The rules must say the same thing as `classify`. They are built from the same
host lists where they can be (`policy::LOCAL_SUFFIXES`), and the tests in
`content_rules.tests.md` run every rule against a grid of pages and targets
and compare the result with `classify`.

```rust
use serde_json::{json, Value};
```

## Writing hosts as patterns

WebKit's rule regexes are a small subset of regular expressions. In
particular they have no alternation (`|`), so a pattern can't say "this host
or that one", and each host pattern below becomes a rule of its own. WebKit
matches them against the URL case-insensitively, which is its default.

Every host pattern is matched just after a scheme, so each rule's URL filter
is this prefix followed by a host pattern. A pattern that starts right after
`://` assumes there is no username or password before the host. That is safe
because URLs carrying credentials are blocked by the last rule in the list
whatever their host.

```rust
const ANY_SCHEME: &str = r"^[a-z]+://";
```

### The local network

These are the patterns for hosts on the local machine or the local network.
They mirror `policy::is_local_network`, whose section in `policy.md` explains
the ranges.
Loopback `localhost` and names ending in one of `policy::LOCAL_SUFFIXES` are
added to them when the rules are built, below.

- Single-label names, the intranet names such as `router`: a host with no dot
  (or only a trailing one), followed by a port or path. The character class
  also excludes `@` and `[`, so the pattern can't run into credentials or an
  IPv6 address.
- IPv4: `127/8`, `10/8`, `192.168/16`, `169.254/16`, `172.16/12` (as three
  patterns, 16 to 19, 20 to 29 and 30 to 31), carrier-grade NAT `100.64/10`
  (as four patterns, 64 to 69, 70 to 99, 100 to 119 and 120 to 127), and
  `0.0.0.0`. Splitting a range across several patterns is how a range is
  written without alternation. Each numeric pattern allows only digits and
  dots up to the port or path, so a name that merely begins like an address,
  such as `127.example.com`, doesn't match. WebKit hands the rules URLs in
  their standard form, so an IPv4 address is always four decimal numbers.
- IPv6: loopback `[::1]`, unspecified `[::]`, every IPv4-mapped address
  (`[::ffff:`), unique local `fc00::/7` (`[fc` or `[fd`), and link local
  `fe80::/10` (`[fe8` to `[feb`).

The IPv6 patterns are tests on the text, and they are wider than the policy
in two ways. `[::ffff:` matches every IPv4-mapped address, where the policy
counts one as local only when its IPv4 address is local, and `[fc` or `[fe8`
also match short forms such as `[fc::1]` (which is `00fc::1`), outside the
ranges. So for such addresses the rules block from a public page what
`classify` would allow. The agreement test doesn't include these addresses.

```rust
const LOCAL_NETWORK: &[&str] = &[
    r"[^./:@\[]+\.?[:/]",
    r"127\.[0-9.]*[:/]",
    r"10\.[0-9.]*[:/]",
    r"192\.168\.[0-9.]*[:/]",
    r"169\.254\.[0-9.]*[:/]",
    r"172\.1[6-9]\.[0-9.]*[:/]",
    r"172\.2[0-9]\.[0-9.]*[:/]",
    r"172\.3[01]\.[0-9.]*[:/]",
    r"100\.6[4-9]\.[0-9.]*[:/]",
    r"100\.[7-9][0-9]\.[0-9.]*[:/]",
    r"100\.1[01][0-9]\.[0-9.]*[:/]",
    r"100\.12[0-7]\.[0-9.]*[:/]",
    r"0\.0\.0\.0[:/]",
    r"\[::1\]",
    r"\[::\]",
    r"\[::ffff:",
    r"\[f[cd]",
    r"\[fe[89ab]",
];
```

### Loopback

These are the hosts a local app is served from (D20), as `policy::is_loopback`
defines them: `localhost` (with an optional trailing dot), `127.0.0.1`,
`[::1]`, and `[::ffff:7f00:1]`, which is `[::ffff:127.0.0.1]` in the hex form
that the standard URL serializer writes.

`localhost` must stay first in this list: `rules` also uses `LOOPBACK[0]` as
the first local-network pattern.

```rust
const LOOPBACK: &[&str] = &[r"localhost\.?[:/]", r"127\.0\.0\.1[:/]", r"\[::1\][:/]", r"\[::ffff:7f00:1\][:/]"];
```

A page counts as a local app when its URL is a loopback host after one of
these schemes. Each scheme pattern is joined with each loopback host to make
the `if-top-url` list of the exception rule below.

```rust
const LOOPBACK_PAGES: &[&str] = &[r"^https?://"];
```

The schemes a local app may use to reach the local machine, for the
exception rule below.

```rust
const LOOPBACK_SCHEMES: &[&str] = &[r"^https?://", r"^wss?://"];
```

## Kinds of load

These are WebKit's names for the kinds of load a page makes itself. The
`document` type is left out: a top-level document is a navigation, which
`classify` checks instead. Frames are documents too, and are covered by a
second rule for each pattern, below.

```rust
const SUBRESOURCE_TYPES: &[&str] = &[
    "image", "style-sheet", "script", "font", "raw", "svg-document", "media", "popup", "ping", "fetch",
    "websocket", "other", "csp-report",
];
```

## A blocking rule

`block` turns one URL pattern into two blocking rules: one for every
subresource type, and one for documents loaded in a child frame. With
`third_party_only`, both apply only to third-party loads: loads from a
different origin or site than the top page. The tests model it as a
different host; which comparison WebKit makes exactly is not checked by any
test in this module. That is how the rules express the policy's
same-host case: a device's page loading its own files from its own local
address is first-party, so it is not blocked.

```rust
fn block(pattern: &str, third_party_only: bool) -> Vec<Value> {
    let mut sub = json!({ "url-filter": pattern, "resource-type": SUBRESOURCE_TYPES });
    let mut frame = json!({ "url-filter": pattern, "resource-type": ["document"], "load-context": ["child-frame"] });
    if third_party_only {
        sub["load-type"] = json!(["third-party"]);
        frame["load-type"] = json!(["third-party"]);
    }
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

WebKit applies the rules in order, and order is how exceptions are written:
an `ignore-previous-rules` action undoes the blocks of the rules before it
that matched, and has no effect on rules after it. So the list is built in
five parts.

First, every scheme is blocked except the ones the policy can allow for a
subresource. The policy refuses every scheme it doesn't name (`ftp:`,
`mailto:`, app schemes and the rest), along with `javascript:`, `file:` and
`about:` pages other than `about:blank` and `about:srcdoc`, and the rules
must never be looser than the policy. A list of schemes to block could
never be complete, so instead everything is blocked, by a URL filter that
matches every URL, and the schemes the policy can allow are let through by
an `ignore-previous-rules` rule each: `http:` and `https:` (one pattern,
`^https?:`), `ws:` and `wss:`, `data:` and `blob:`, and the two `about:`
pages, matched as the whole URL, as the policy matches them. These
exceptions come before every other rule, so they lift only this first
block; whatever the later rules block for these schemes stays blocked.
WebKit's rule regexes have no alternation, so each exception is a rule of
its own.

```rust
const ALLOWED_SCHEMES: &[&str] = &[r"^https?:", r"^wss?:", r"^data:", r"^blob:", r"^about:blank$", r"^about:srcdoc$"];
```

Second, plain HTTP and unencrypted WebSockets are blocked for every page,
first- or third-party (D9, D20).

Third, the local machine and local network are blocked for third-party
loads only, so a page's own host stays reachable. The patterns are
`localhost`, then one pattern per local suffix (any host ending in the
suffix, with an optional trailing dot), then the `LOCAL_NETWORK` list.

```rust
fn rules() -> Vec<Value> {
    let mut rules = block(".*", false);
    for p in ALLOWED_SCHEMES {
        rules.push(json!({ "trigger": { "url-filter": p }, "action": { "type": "ignore-previous-rules" } }));
    }
    rules.extend(block(r"^http:", false));
    rules.extend(block(r"^ws:", false));
    let suffixes = crate::policy::LOCAL_SUFFIXES.iter().map(|s| format!(r"[^/:@]*{}\.?[:/]", s.replace('.', r"\.")));
    let local = std::iter::once(LOOPBACK[0].to_string()).chain(suffixes).chain(LOCAL_NETWORK.iter().map(|p| p.to_string()));
    for p in local {
        rules.extend(block(&format!("{ANY_SCHEME}{p}"), true));
    }
```

Fourth, the one exception: a local app's own requests back to the local
machine. For each loopback host there is a rule that matches requests to that
host, but only when the top page is itself on a loopback host
(`if-top-url`), and that ignores the previous rules. This lifts the plain
HTTP, WebSocket and local-network blocks above for that case alone. It names
no resource type, so it covers every kind of load the blocks did. It does not
lift the block on the LAN: a local app's request to `192.168.1.1` matches no
loopback pattern, so it stays blocked.

Because it ignores every previous rule, it would also lift the first block,
on schemes the policy refuses. So it matches only the schemes the policy
lets a local app use to reach the local machine, `http:`, `https:`, `ws:`
and `wss:` (`LOOPBACK_SCHEMES`), and not any scheme: a local app's request
to `ftp://localhost/` stays blocked, as the policy refuses it. Without
alternation that is two scheme patterns, each joined with each loopback
host.

The policy judges this case by the initiator, the page making the request;
the rules can only judge it by the top page. For a request made from inside
a frame, the two can be different pages.

```rust
    let pages: Vec<String> = LOOPBACK_PAGES.iter().flat_map(|s| LOOPBACK.iter().map(move |h| format!("{s}{h}"))).collect();
    for s in LOOPBACK_SCHEMES {
        for p in LOOPBACK {
            rules.push(json!({
                "trigger": { "url-filter": format!("{s}{p}"), "if-top-url": pages },
                "action": { "type": "ignore-previous-rules" }
            }));
        }
    }
```

Last, URLs carrying credentials (anything before an `@` in the part after
the scheme, up to the first `/`, `?` or `#`) are blocked for every page. They
are refused everywhere, so this rule comes after the exception, where nothing
can undo it.

```rust
    rules.extend(block(r"^[a-z]+://[^/?#]*@", false));
    rules
}
```
