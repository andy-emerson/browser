# Viewer: what's inside each view

This is the viewer part of the browser (`WHAT.md`, "The four parts"): what's
inside each view on screen. It is the library module `viewer`, in two
halves.

- **Pages** are drawn by the engine, and the viewer adds the few rules the
  engine doesn't give: the check every navigation passes, typed or not, and
  the local-network guard's content rules, which WebKit enforces on a page's
  own requests.
- **The terminal** is ours: its page's messages, the paste guard at its
  door, what a drop onto it types, the session between the page and the
  shell, and the user's shell in a pseudo-terminal.

Everything here is plain Rust with no view or window, so it is tested
directly; the tests are in `viewer.tests.md`, in the same order, except
that the session's tests come last.

## Pages: what the browser itself refuses

This half is the request policy for content views (D20). A content view is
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
  it. An address typed with a password that the trust switch's
  passwords-in-addresses member opens never comes here with it: the
  browser loads it without its name and password, which answer the
  server's sign-in instead (`ui.md`, "What the trust switch switches").
- **A typed `javascript:` URL.** A typed address never runs as code. A page's
  own `javascript:` link runs inside that page, as in every browser.
- **The local-network guard.** A public page's own requests (images,
  scripts, fetches, frames, WebSockets) to the local machine or the local
  network are refused. That is done by WebKit's content rules, which
  `rules_json` (below) writes from the hosts defined here (D60). Going to a
  local page is allowed: a link, a redirect, a script or a form opens it as
  its own untrusted page.

Everything else is allowed: a typed `file:` URL opens, as WebKit opens it,
and a local page is an ordinary untrusted page. One of WebKit's own
refusals is turned into a question (the Human's ruling of
2026-12-08): a web page's `file:` link the user clicks asks before it
opens (`main.md`, "Terminal messages"); a page's script navigation to
`file:` is still WebKit's refusal.

### Checking a navigation

Hosts are taken from the `url` crate's parser, which follows the WHATWG URL
standard that WebKit follows too. So a host is judged in the form the engine
will use: `http://127.1/` has already become the IPv4 address `127.0.0.1`,
and an IPv4-mapped IPv6 address is an IPv6 host.

```rust
use url::{Host, Url};
```

`check` judges a navigation: an address the user typed (by `main.md`,
before loading it) and every navigation of a content view (by the wrapper,
`wrapper/mod.md`, from the engine's navigation hook). It takes the target
URL and whether the user typed it. A page's navigation and the user's are
judged alike, except for `javascript:`: typed, it is refused; started by a
page, it runs in that page, so it is allowed if the engine's hook is asked
about it. Back, forward and reload go to addresses the view has already been
allowed, and are judged as a page's navigation would be, by the hook.

The checks, in order: a target that doesn't parse is refused; a typed
`javascript:` URL is refused; a new document's address (`mako-new:`,
`markdown.md`, "A new document") is refused, typed or not: only the
browser's own New Markdown makes one, never through a navigation; a URL with a username or password is refused,
whatever its scheme; plain `http:` is refused unless its host is on the
local machine or the local network. Everything else is allowed, and left to
WebKit.

The engine's hook can't tell a frame's navigation from the page's, so a
frame is judged the same way: a local app can't frame a public site over
plain HTTP. A public page framing a local one is refused by the content
rules instead (`rules_json`, below).

```rust
pub fn check(target: &str, typed: bool) -> Decision {
    let Ok(url) = Url::parse(target) else {
        return Decision::Refuse(Reason::Unparseable);
    };
    if typed && url.scheme() == "javascript" {
        return Decision::Refuse(Reason::Script);
    }
    if url.scheme() == markdown::NEW_DOCUMENT {
        return Decision::Refuse(Reason::NewDocument);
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

Both callers act on the same answer: a refused navigation doesn't go ahead,
typed or not, and either way the refusal's reason is what the user reads:
on the error page for an address the user asked for, in a notice for a
page's own navigation (D141; `main.md`, "The notices").

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    Allow,
    Refuse(Reason),
}
```

A refusal carries a reason, which the user is shown. The reasons are:

- `Unparseable`: the target is not a URL at all.
- `Credentials`: the URL carries a username or password
  (`https://bank.example@evil.example/`).
- `Script`: a typed `javascript:` URL.
- `PlainHttp`: `http:` to a host that isn't on the local machine or the
  local network.
- `NewDocument`: a new document's address, which only the browser makes.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Unparseable,
    Credentials,
    Script,
    PlainHttp,
    NewDocument,
}
```

Each reason's sentence for the bar is the UI's (`Reason::notice`, in
`ui.md`).

### Which hosts are local

`is_local_network` recognises hosts on the local machine or the local
network: the hosts plain HTTP may go to (D9), and the hosts a public page's
own requests may not reach (D20), which is what stops a web page from
probing a router's admin page or a development server. It covers:

- names: a single-label name with no dot (an intranet name such as
  `router`, and `localhost`), and names ending in one of the local suffixes;
- IPv4: all of loopback `127.0.0.0/8`, the private ranges (`10/8`, `172.16/12`,
  `192.168/16`), link-local `169.254/16`, the unspecified `0.0.0.0` (which
  reaches the local machine on common systems), and carrier-grade NAT
  `100.64.0.0/10`, which the standard library has no test for;
- IPv6: loopback `[::1]`, the unspecified `[::]`, unique local `fc00::/7`,
  link local `fe80::/10`, and an IPv4-mapped address whose IPv4 address is local by the
  rules above.

Names are judged by their form only. A public name whose DNS points at a
private address is not caught here (B4); the check happens before any
lookup, and nothing here resolves names.

```rust
pub fn is_local_network(host: &Host<&str>) -> bool {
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
            ip.is_loopback()
                || ip.is_unspecified()
                || (s[0] & 0xfe00) == 0xfc00 // unique local
                || (s[0] & 0xffc0) == 0xfe80 // link local
                || ip.to_ipv4_mapped().is_some_and(|v4| is_local_network(&Host::Ipv4(v4)))
        }
    }
}
```

These name suffixes are used only on local networks: `.localhost` names the
local machine, `.local` is multicast DNS, and `.internal`, `.lan` and
`.home.arpa` are used for home and company networks. The content rules
build their suffix patterns from this same list (`local_hosts`, below), so
the two can't disagree about names.

```rust
const LOCAL_SUFFIXES: &[&str] = &[".localhost", ".local", ".internal", ".lan", ".home.arpa"];
```

`is_loopback` recognises the usual names of the local machine itself: the
name `localhost`, the IPv4 address `127.0.0.1`, and the IPv6 loopback
`[::1]` or its IPv4-mapped form `[::ffff:127.0.0.1]`. `ui.md` uses it to
accept a loopback name, such as `localhost`, typed alone as an address.

It is deliberately narrower than "the local machine": only `127.0.0.1`, not
the rest of `127.0.0.0/8`, and only the name `localhost`, not names under it
such as `app.localhost`. Those still count as the local machine for
`is_local_network`.

```rust
pub fn is_loopback(host: &Host<&str>) -> bool {
    match host {
        Host::Domain(d) => domain_key(d) == "localhost",
        Host::Ipv4(ip) => ip.octets() == [127, 0, 0, 1],
        Host::Ipv6(ip) => ip.is_loopback() || ip.to_ipv4_mapped().is_some_and(|v4| v4.octets() == [127, 0, 0, 1]),
    }
}
```

Host names are compared as keys: lowercased and without a trailing dot, so
`LOCALHOST.` and `localhost` are the same host. A trailing dot makes a name
absolute in DNS but names the same machine, so without this a page could
slip past a check by adding one.

```rust
fn domain_key(d: &str) -> String {
    d.trim_end_matches('.').to_ascii_lowercase()
}
```

### The local-network guard's content rules

A public page may not reach the local machine or the local network with its
own requests: images, style sheets, scripts, fonts, fetches, WebSockets and
frames (D20). No Rust code sees those requests, so WebKit refuses them,
against content-blocking rules written here (D60). The rules do that one
job, and nothing else: what else a page may load is WebKit's to decide.

The rules are a list of JSON objects in WebKit's content-blocker format. Each
has a trigger (a regular expression on the URL, plus conditions such as the
kind of load) and an action (here, block the load, or undo earlier blocks).
The same JSON is compiled by WebKitGTK's user content filters on Linux and by
`WKContentRuleListStore` on macOS (`wrapper::compile_content_rules`).
`main.md` compiles it once at startup and exits rather than show web content
without it, since without the rules the guard doesn't hold.

The rules must say the same thing as `is_local_network`. They are built from
the same suffix list, and the tests run every rule against a grid of pages
and targets and compare the result with `is_local_network`.

```rust
use serde_json::{json, Value};
```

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
of rules for each host pattern.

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
        rules.extend(block(&format!("{PREFIX}{h}")));
    }
    let local_pages: Vec<String> = hosts.iter().map(|h| format!("{LOCAL_PAGE}{h}")).collect();
    rules.push(json!({
        "trigger": { "url-filter": ".*", "if-top-url": local_pages },
        "action": { "type": "ignore-previous-rules" }
    }));
    rules
}
```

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

These are WebKit's names for the kinds of load a page makes itself. The
`document` type is left out: a top-level document is a navigation, and
going to a local page is allowed. Frames are documents too, and are covered
by the second rule `block` writes.

```rust
const SUBRESOURCE_TYPES: &[&str] = &[
    "image", "style-sheet", "script", "font", "raw", "svg-document", "media", "popup", "ping", "fetch",
    "websocket", "other", "csp-report",
];
```

#### Where a host pattern starts

A host pattern starts after the scheme and after any username or password
(anything up to an `@` before the first `/`, `?` or `#`), so credentials
can't carry a request past the guard. The credentials are an optional
group, which WebKit's subset has, as the port's `(:[0-9]+)?` is.

```rust
const PREFIX: &str = r"^[a-z]+://([^/?#]*@)?";
```

A page is a local app when its own URL is `http:` or `https:` on a local
host. Its URL never carries credentials, since a navigation to one is
refused (`check`). A page from `file:`, `data:` or `about:` is not a local
app: it counts as public (D20).

```rust
const LOCAL_PAGE: &str = r"^https?://";
```

#### Writing hosts as patterns

WebKit's rule regexes are a small subset of regular expressions. In
particular they have no alternation (`|`) and no counted repeats (`{2}`),
so a pattern can't say "this host or that one", and each host pattern
becomes a rule of its own. WebKit matches them against the URL
case-insensitively, which is its default, and hands them URLs in their
standard form: an IPv4 address is always four decimal numbers, and an IPv6
address is written in lowercase hex with its longest run of zeros
shortened to `::`.

A name or IPv4 pattern ends where the host does: an optional port, written
as digits (a group, which WebKit's subset has), and the `/` that starts the
path, which every URL these rules see has. A pattern that ended at any `:`
would also match a username, as `user` in `user:pw@cdn.example`.

`local_hosts` is the list of local host patterns: the fixed ones below,
and one pattern per local suffix, matching any host ending in the suffix,
with an optional trailing dot.

```rust
fn local_hosts() -> Vec<String> {
    let suffixes = LOCAL_SUFFIXES.iter().map(|s| format!(r"[^/:@]*{}\.?(:[0-9]+)?/", s.replace('.', r"\.")));
    LOCAL_NETWORK.iter().map(|p| p.to_string()).chain(suffixes).collect()
}
```

The fixed patterns mirror `is_local_network`, whose prose above explains
the ranges:

- Single-label names, the intranet names such as `router`, and `localhost`:
  a host with no dot (or only a trailing one). The character class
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

### The block lists' content rules

Ads and trackers are blocked by WebKit's content rules too, while the
browser is untrusted (D154), written from EasyList and EasyPrivacy (D102,
D103). Turning a list into rules is `blocklist` (`blocklist.md`), the
browser's own converter (D110). It writes two rule lists, one for blocking
and one for hiding, which WebKit compiles and applies apart (T21 part C).
It is a module of its own, in a file of its own, because it uses nothing
of the viewer, or of GTK and WebKit: text in, rule lists out. So its tests
run without a display, and `tests/blocklists.sh` can build an earlier
version of it from the repository's history, alone, to compare with.

```rust
#[path = "blocklist.rs"]
pub mod blocklist;
```

### Markdown pages

A `.md` file opens as a rendered page (D47, D225). Turning its text into
HTML is `markdown` (`markdown.md`), a module of its own for the same
reason as the converter's: it uses nothing of the viewer, or of GTK and
WebKit, so its tests run without a display.

```rust
#[path = "markdown.rs"]
pub mod markdown;
```

A Markdown page can be edited too (W5, D226): the text, held in Rust,
and the editor page's messages are `editor` (`editor.md`), a module of
its own for the same reason.

```rust
#[path = "editor.rs"]
pub mod editor;
```

### A page's icon

A page's icon is shown in its pill (D170). On Linux WebKitGTK finds it
and fetches it by itself, into its favicon database (`wrapper/linux.md`).
WebKit on macOS fetches no icon by itself (M5 part 2's T0 probe), so the
browser chooses its address there from the page's `<link>` elements, as
the page has them once it has loaded, each as its `rel` and its `href` as
the page resolved it (`wrapper/macos.md`, "A page's icon"), and WebKit
then fetches it as an image of the page (D170's B3).

`icon_address` chooses, for a page at `page`: the first link whose `rel`
holds the word `icon` (its words are split at whitespace and compared
without regard to case, as HTML compares them), which covers both
`icon` and the old `shortcut icon`; and with none, `/favicon.ico` at the
page's own origin, the address every browser tries. Only a web address
(`http` or `https`) is an icon: a link to anything else (a `data:` or
`javascript:` address, or one that doesn't parse) is passed over, so the
next icon link, or `/favicon.ico`, is tried; an `href` the page left
relative is resolved against the page. A page that isn't on the web (a
local file, `about:blank`, our own `app:` pages) has no icon: it has no
origin to ask, and a local file's folder is the user's, not a site's.

The choice is the browser's own, and kept simple: `apple-touch-icon` and
the `sizes` attribute are not read, so a site's first icon link wins
whatever its size (WebKit on Linux has its own rules, which may differ).

```rust
pub fn icon_address(page: &str, links: &[(String, String)]) -> Option<String> {
    let page = Url::parse(page).ok().filter(|u| matches!(u.scheme(), "http" | "https"))?;
    let web = |u: &Url| matches!(u.scheme(), "http" | "https");
    let chosen = links
        .iter()
        .filter(|(rel, _)| rel.split_ascii_whitespace().any(|w| w.eq_ignore_ascii_case("icon")))
        .filter(|(_, href)| !href.is_empty())
        .filter_map(|(_, href)| page.join(href).ok())
        .find(web);
    chosen.or_else(|| page.join("/favicon.ico").ok()).map(String::from)
}
```

On macOS a trusted page's icon is kept on disk, by its address (D170;
`wrapper/macos.md`). `icon_file` is the name of the file it is kept in:
the address's 64-bit FNV-1a hash, in hex, then `.png`. It is the same in
every run and on every system, as a kept file must be found again; it is
a plain file name whatever the address holds, so it can't leave its
folder; and two addresses share one only by a collision of the hash, when
one icon shows for the other's page until it is fetched again.

```rust
pub fn icon_file(icon: &str) -> String {
    let hash = icon.bytes().fold(0xcbf2_9ce4_8422_2325_u64, |h, b| (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3));
    format!("{hash:016x}.png")
}
```

### How a page sees the browser

Some sites read the user agent to decide whether a browser is supported.
WKWebView's own user agent on macOS ends at `(KHTML, like Gecko)`, without
Safari's `Version/… Safari/…` words, and Google's sites then warn that the
browser is no longer supported (Gmail, seen on the Mac, 2026-11-25). The
engine is Safari's own, so on macOS the browser says what Safari on the same
Mac says: Safari's user agent, with the version of the Safari installed
(`wrapper/macos.md`). Linux keeps WebKitGTK's own user agent, which ends
with those words too (WebKitGTK writes them itself; the 2.52 library holds
`Safari/605.1.15`; its run-time string is unchecked).

`safari_user_agent` writes it for a Safari version as Safari's bundle gives
it (`26.1`, say). Safari fixes everything but the version: the system part
has read `Intel Mac OS X 10_15_7` and the engine `605.1.15` on every Mac
since 2020, whatever the real ones. A version that isn't digits and dots
gives none, so a damaged bundle can't put text of its own into every
request.

```rust
pub fn safari_user_agent(version: &str) -> Option<String> {
    let numeric = !version.is_empty()
        && version.split('.').all(|part| !part.is_empty() && part.bytes().all(|b| b.is_ascii_digit()));
    numeric.then(|| {
        format!(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/{version} Safari/605.1.15"
        )
    })
}
```

## The terminal

A terminal entry runs a real shell (D11), and two things stand between it
and the browser: the paste guard, which decides what of pasted text
reaches the shell, and the pseudo-terminal the shell runs in. The
terminal's page talks to the session (below) through its messages.

### The terminal's messages

A terminal view's messages are read as the bar's and the pane's are
(`ui.md`, "The messages from the trusted views"): a closed set, each a JSON
object whose `type` names it, with nothing unknown, malformed or oversized
accepted (D7). A terminal view may say it is ready, and send:

- `input`: keystrokes, written to the shell as they are;
- `resize`: its new size in columns and rows;
- `paste`: text the user pasted, and whether the shell has bracketed
  paste on (`bracketed`, as the page's xterm.js tracks it), which the
  paste guard (below) cleans, and wraps while the mode is on, before it
  reaches the shell. A paste from the clipboard, a drop (D221) and a
  middle-click's primary selection (D222) all come as this one message;
- `paste-selection`: the user middle-clicked, asking for the primary
  selection to be pasted (D222). It carries no text: the page can't read
  the selection, so main does (`main.md`, "Terminal messages") and hands
  its text back to the page to paste, as a `paste`; the session ignores
  it;
- `open-link`: the address of a link the user ⌘-clicked (Mac) or
  Ctrl-clicked (Linux) in the terminal (D249, below), which main opens
  or asks about (`main.md`, "Terminal messages"); the session ignores it
  too;
- `hover-link`: the address of a link the pointer is over, with the
  hover's number (`n`), for main to say how to show it (below); the
  session ignores it;
- `open-asked` and `ask-dismissed`: the user's answer to the question a
  link asked (Open, or Dismiss, Escape or a click elsewhere), with the
  question's number (`seq`) and no address: main acts on the address it
  kept for that question, if it is still the terminal's current one;
  the session ignores them;
- `ack`: how many bytes of output the view has drawn. The shell's output is
  paused while too much of it is sent but not yet drawn (below), and
  these acknowledgements let it continue.

Only pastes are cleaned; keystrokes go to the shell unchanged. The field
types do part of the checking: `bracketed` must be there, and be `true` or
`false`, so a page that forgot it has its pastes dropped, not run; and a
negative or fractional size or byte count doesn't fit `u16` or `u32`, and
the message is dropped. A byte count has no other limit: the reader's
count of bytes in flight saturates at zero (`Pty::ack`), so a count larger
than what was sent only empties it.

```rust
#[derive(Debug, Clone, PartialEq, Eq, serde::Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum TerminalMessage {
    Ready {},
    Input { data: String },
    Resize { cols: u16, rows: u16 },
    Paste { data: String, bracketed: bool },
    PasteSelection {},
    OpenLink { url: String },
    HoverLink { url: String, n: u32 },
    OpenAsked { seq: u64 },
    AskDismissed { seq: u64 },
    Ack { bytes: u32 },
}
```

A terminal sends two kinds of text, typed (keystrokes) and pasted, with
one limit: at most 1 MiB. The limit is also given to the terminal
page itself (`wrapper::build_terminal` puts it in
`window.makoLimits.maxPaste`), so the page knows the largest paste Rust will
take.

```rust
pub const MAX_PASTE_BYTES: usize = 1024 * 1024;
```

A terminal's messages are sized differently from the bar's and the pane's
(`ui::parse_within` reads them all), because the limit on typed and
pasted text is a limit on the text, not on its JSON. In JSON one byte of
text can take six bytes (`\u0001`), so the whole message may be up to six
times the largest paste, plus 1 KiB for the rest of the object; a paste at
the limit then parses even if every character in it is escaped. Once the
message is parsed, the limits are applied to what it holds:

- typed text, a paste and a link's address each at most
  `MAX_PASTE_BYTES`, measured as UTF-8 after unescaping;
- a size of 1 to 1000 columns and 1 to 500 rows.

```rust
pub fn parse_terminal(raw: &str) -> Option<TerminalMessage> {
    let message: TerminalMessage = crate::ui::parse_within(raw, 6 * MAX_PASTE_BYTES + 1024)?;
    match &message {
        TerminalMessage::Input { data }
        | TerminalMessage::Paste { data, .. }
        | TerminalMessage::OpenLink { url: data }
        | TerminalMessage::HoverLink { url: data, .. }
            if data.len() > MAX_PASTE_BYTES =>
        {
            None
        }
        TerminalMessage::Resize { cols, rows } if *cols == 0 || *rows == 0 || *cols > 1000 || *rows > 500 => None,
        _ => Some(message),
    }
}
```

### A terminal's links

Links in a terminal open (D249): those a program marks (OSC 8
hyperlinks) and URLs found in its text, each with ⌘-click on the Mac or
Ctrl-click on Linux, in a new lane that is selected; a plain click still
selects text. The page finds them with xterm.js's own link support
(`assets/terminal/terminal.html`) and sends the address; main opens it
by the path every typed address takes, so the trust switch, the
local-file rules (D88) and every refusal apply as they do to an address
typed. Hovering a link shows its target address, so an OSC 8 link whose
text says one thing and leads to another can be read before a click;
and a link that would reach what a page's link may not, a `file:`
address or this machine or the local network, asks before it opens
(the Human, 2026-12-08; `main.md`, "Terminal messages").

Only web and file addresses are links: `http://`, `https://` and
`file://`, the scheme in any letter case (`terminal_link`), with no
hidden or bidi character anywhere in them. Anything
else a program marks (`javascript:`, `data:`, `mailto:`, …) is not made
a link: the page never sends it, and main, which can't trust the page
to have checked, refuses it again and opens nothing. The `//` is
required: `https:x.test` and `https:bob@x.test`, which the address
field reads in ways of its own (a host; a name and password, refused
while the trust switch's Passwords in addresses member is at its safer
form), are no links. An address holding white space or a control
character isn't a link either: the address field reads text with a
space as a search (`https://x.test/a b`), and a link is never searched
for; the URL parser drops a tab or a line break and percent-encodes
other control characters, so the address opened wouldn't be the one
the terminal showed.

A `file://` link names a host, or none. With none it opens as given.
`localhost`, and this machine's own name (`own_host_name`, compared
without letter case), which is how `ls --hyperlink` writes its links,
are this machine: the link opens as the plain local address,
`file:///` and its path, query and fragment kept, so the local-file
checks read it as any typed local address. Any other host is refused,
and opens nothing: GIO would open the same path on this machine, while
the address's own checks (`Url::to_file_path`, which a folder's check
uses) read it as another machine's. The host is read up to the first
`/`, so a local host written with nothing after it but a query or a
fragment (`file://localhost?q`, `file://myhost#x`), or with a trailing
dot (`file://localhost./tmp`), is taken as another host and refused:
safe, if stricter than a typed address. The page can't know the
machine's name, so such a link still shows as one on hover; only Rust
refuses it.

A refusal says why (`LinkRefused`), in the order the checks run: a
space, control, hidden or bidi character anywhere; not a web or file
address; no `//` after a web or file scheme; a file on another
computer. Its words (`reason`) are what the hover shows after "Won't
open:" (`main.md`, `hover_link`), so the hover and the refusal can't
tell different reasons.

```rust
pub const TERMINAL_LINK_SCHEMES: [&str; 3] = ["http", "https", "file"];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LinkRefused {
    Characters,
    NotWebOrFile,
    NoSlashes,
    OtherComputer,
}

impl LinkRefused {
    pub fn reason(self) -> &'static str {
        match self {
            LinkRefused::Characters => "It holds a space, a control character, or a hidden or bidi character.",
            LinkRefused::NotWebOrFile => "Only web and file addresses open from a terminal.",
            LinkRefused::NoSlashes => "It has no // after its scheme.",
            LinkRefused::OtherComputer => "It names a file on another computer.",
        }
    }
}

pub fn terminal_link(url: &str, own_host: Option<&str>) -> Result<String, LinkRefused> {
    if url.chars().any(|c| c.is_whitespace() || c.is_control() || is_hidden(c)) {
        return Err(LinkRefused::Characters);
    }
    let Some((scheme, rest)) = url.split_once(':') else { return Err(LinkRefused::NotWebOrFile) };
    if !TERMINAL_LINK_SCHEMES.iter().any(|s| scheme.eq_ignore_ascii_case(s)) {
        return Err(LinkRefused::NotWebOrFile);
    }
    let Some(after) = rest.strip_prefix("//") else { return Err(LinkRefused::NoSlashes) };
    if !scheme.eq_ignore_ascii_case("file") {
        return Ok(url.to_string());
    }
    let (host, path) = after.find('/').map_or((after, ""), |at| after.split_at(at));
    if host.is_empty() {
        return Ok(url.to_string());
    }
    let local = host.eq_ignore_ascii_case("localhost")
        || own_host.is_some_and(|own| !own.is_empty() && host.eq_ignore_ascii_case(own));
    if local {
        Ok(format!("file://{}", if path.is_empty() { "/" } else { path }))
    } else {
        Err(LinkRefused::OtherComputer)
    }
}
```

What a terminal shows of a link, on hover and in its question, is
`link_display`, made here so both show the same thing. The address is
the URL parser's, so the host reads as the engine will read it
(`http://2130706433/` shows `http://127.0.0.1/`, and a name as its
`xn--` form). The authority, scheme, user name, host and port, is
shown whole, however long: a long chain of names can't push the real
host out of sight. A password is shown as `•••` (the logs keep it, as
they keep every address). Only the rest, path, query and fragment, is
cut, in the middle, past `LINK_REST_SHOWN` characters, between
characters. Every control, hidden or bidi character
(`is_hidden`) is shown as its code, `⟨U+202E⟩`, so a right-to-left
override can't reorder what is read; the parser already writes most of
them as `%` escapes, and where it can't parse the address (a bidi
override in a host, say), its own text is shown that way, the
authority still whole. Masking such text can't trust where the parser
would end the authority, so it is conservative: everything from the
first colon after `://` to the last `@` is masked, wherever a `/`, `?`
or `#` falls in it (`https://u:p#w@x/` shows `https://u:•••@x/`), and
the host shown is what follows that `@`. Such a link opens nothing
(`terminal_link`), and its hover says so, and why (`LinkRefused`: a
space, a control, hidden or bidi character, which a masked password
may hold out of sight; a file on another computer; or not a web or
file address).

```rust
pub const LINK_REST_SHOWN: usize = 200;

pub fn link_display(url: &str) -> String {
    let (authority, rest) = match Url::parse(url) {
        Ok(u) if u.has_authority() => {
            let mut a = format!("{}://", u.scheme());
            if !u.username().is_empty() || u.password().is_some() {
                a.push_str(u.username());
                if u.password().is_some() {
                    a.push_str(":•••");
                }
                a.push('@');
            }
            a.push_str(u.host_str().unwrap_or(""));
            if let Some(port) = u.port() {
                a.push_str(&format!(":{port}"));
            }
            (a, u[url::Position::BeforePath..].to_string())
        }
        _ => {
            let after = url.find("://").map_or(0, |at| at + 3);
            let (shown, from) = match url[after..].rfind('@') {
                Some(at) => {
                    let user = &url[after..after + at];
                    let user = user.find(':').map_or(user.to_string(), |colon| format!("{}:•••", &user[..colon]));
                    (format!("{}{user}@", &url[..after]), after + at + 1)
                }
                None => (url[..after].to_string(), after),
            };
            let end = url[from..].find(['/', '?', '#']).map_or(url.len(), |at| from + at);
            (format!("{shown}{}", &url[from..end]), url[end..].to_string())
        }
    };
    let rest: Vec<char> = rest.chars().collect();
    let rest: String = if rest.len() > LINK_REST_SHOWN {
        let head = LINK_REST_SHOWN * 3 / 5;
        let tail = LINK_REST_SHOWN - head - 1;
        rest[..head].iter().chain(std::iter::once(&'…')).chain(&rest[rest.len() - tail..]).collect()
    } else {
        rest.into_iter().collect()
    };
    let mut shown = String::new();
    for c in authority.chars().chain(rest.chars()) {
        if c.is_control() || is_hidden(c) {
            shown.push_str(&format!("⟨U+{:04X}⟩", c as u32));
        } else {
            shown.push(c);
        }
    }
    shown
}
```

A terminal's question about a link (`main.md`, "Terminal messages") is
`link_question`: where the link leads, by the address's scheme as the
URL parser reads it (a `file:` address a file on this computer, any
other this computer or the local network, the only other addresses a
terminal asks about), then the address as `link_display` shows it. The
page shows the text as it is given.

```rust
pub fn link_question(url: &str) -> String {
    let file = Url::parse(url).is_ok_and(|u| u.scheme() == "file");
    let leads = if file { "a file on this computer" } else { "this computer or your local network" };
    format!("This link leads to {leads}:\n{}", link_display(url))
}
```

The machine's own name is asked of the system by the wrapper
(`own_host_name`, in `wrapper/unix.md`), and is the viewer's to give.

```rust
pub use unix::own_host_name;
```

### The paste guard

Pasting into a shell is a common way to be tricked: text copied from a web
page can hold more than it shows, and a shell runs whatever reaches it. The
paste guard decides what of a paste reaches the shell (D11, D36). The
terminal view sends a paste to Rust as its own message
(`TerminalMessage::Paste`, above), separately from keystrokes, with
whether the shell has bracketed paste on, and the session (below) writes
to the shell what `prepare_paste` makes of it.

Every paste goes through. The rules are:

- **What reaches the shell is what the user sees.** Characters that are
  invisible, reorder the text around them, or are control characters are
  removed, and spaces that look like an ordinary space become one. The
  rest is sent as it is, as if typed. One kind is removed by the page, not
  here: a lone surrogate (half of a UTF-16 pair with no other half), which
  a page's string can hold and a Rust string can't, so a paste holding one
  wouldn't parse, and would be lost (`terminal.html`).
- **Bracketed paste is used whenever the shell has it on.** Bracketed
  paste is the terminal convention of wrapping a paste in two markers,
  `ESC[200~` before and `ESC[201~` after, so the shell knows it was pasted.
  A shell turns it on by writing `ESC[?2004h` to the terminal (DECSET
  2004); the terminal view's xterm.js keeps track of it, and the page
  sends what it says with each paste. While it is on, every paste is
  wrapped, a single line included: a shell that has it on takes the paste
  as one block, so a paste with line breaks waits at the prompt until the
  user presses Enter, and zsh doesn't read a large paste one keystroke at
  a time. While it is off, the paste is sent bare, and its line breaks run
  its lines, as they would in any terminal.
- **A paste can't end bracketed paste early.** Escape characters are
  control characters, so a paste holding the end marker loses its escape
  character, and the shell sees only the end marker the guard adds.

Line breaks are kept, and sent as a terminal sends Enter: as a carriage
return. That is what xterm.js does with a paste of its own (it turns
`\r?\n` into `\r`), so a carriage return and newline together are one line
break, and a newline or a carriage return alone is one too. xterm.js
leaves the other line breaks as they are; here they become a carriage
return each, since Unicode counts each as the end of a line (a mandatory
break, in its line-breaking rules), and two of them, vertical tab and form feed, are the control characters
Ctrl-K and Ctrl-L, which a shell's line editor would act on.

**A known risk.** Whether a paste runs is the shell's choice, made through
the mode, and anything that writes to the terminal can change it: a
program's output can switch bracketed paste off (`ESC[?2004l`), and a
multi-line paste after that runs its lines. So can a shell that never
turns it on. The Human ruled (2026-11-20) that a paste then runs. The
page reads the mode from the output it has written into its screen, so
output still on its way, such as a prompt that turns the mode on again,
isn't counted yet.

The same holds the other way, just after the mode goes off. A program that
doesn't read bracketed paste usually starts by the shell writing
`ESC[?2004l` as it runs the program. A paste made before the page has
drawn that output is still wrapped, so the program gets the markers
(`ESC[200~`, `ESC[201~`) in its input, around the pasted text: it reads
them as text or keys, a stray `[200~` say, though the paste's line breaks
are still carriage returns and nothing in the paste itself is changed.
xterm.js's own paste handling does the same, since it reads the mode the
same way. This is known and not handled; no ruling covers it yet.

`prepare_paste` works in two stages, so that what it removes can't change
how the line breaks around it are read.

First, every character to be removed is taken out (`is_removed`): any
control character (C0, delete, and C1) other than tab and the line breaks,
and the hidden characters (`is_hidden`). Removing control characters is
what removes escape sequences' power, since they begin with the escape
character (U+001B), or with U+009B in its one-character form; the rest of
a sequence is ordinary text, and stays as the user sees it.

Then each character left is looked at in turn, with what follows it:

1. Line breaks become carriage returns. A carriage return followed by a
   newline is dropped, and the newline then gives the one carriage return.
   Since removed characters are already gone, a carriage return and a
   newline with only removed characters between them (an escape
   character, a zero-width space) are one line break too, as the user sees
   them, not two. The line breaks are newline, carriage return, the
   Unicode line and paragraph separators (U+2028, U+2029), next line
   (U+0085), vertical tab (U+000B) and form feed (U+000C)
   (`is_line_break`). Several of these are also control characters, which
   is why the first stage keeps them; the two separators are not, which
   is why they are listed by name.
2. Tab is kept, as it is: it is White_Space, so it is taken before the
   spaces.
3. A space other than the plain space (no-break, en, em, thin, ideographic
   and the rest) becomes a plain space: it would make an argument look
   like two when it is one, or the reverse. These are Unicode's
   White_Space characters (`char::is_whitespace`) that the arms above
   haven't taken, so the set is Unicode's, not a list kept here.
4. Anything else is sent as it is.

The markers are added only around the cleaned text, so nothing in the
paste can come before the start marker or after the end marker.

```rust
const PASTE_START: &str = "\u{1B}[200~";
const PASTE_END: &str = "\u{1B}[201~";

pub fn prepare_paste(text: &str, bracketed: bool) -> String {
    let mut sent = String::with_capacity(text.len() + PASTE_START.len() + PASTE_END.len());
    if bracketed {
        sent.push_str(PASTE_START);
    }
    let mut chars = text.chars().filter(|&c| !is_removed(c)).peekable();
    while let Some(c) = chars.next() {
        match c {
            '\r' if chars.peek() == Some(&'\n') => {}
            c if is_line_break(c) => sent.push('\r'),
            '\t' => sent.push('\t'),
            c if c.is_whitespace() => sent.push(' '),
            c => sent.push(c),
        }
    }
    if bracketed {
        sent.push_str(PASTE_END);
    }
    sent
}

fn is_removed(c: char) -> bool {
    c != '\t' && !is_line_break(c) && (c.is_control() || is_hidden(c))
}

fn is_line_break(c: char) -> bool {
    matches!(c, '\n' | '\r' | '\u{2028}' | '\u{2029}' | '\u{85}' | '\u{0B}' | '\u{0C}')
}
```

`is_hidden` says whether a character is one of the others that are
invisible or change how the text around them displays. `HIDDEN` is a
hand-kept table of them, each entry a range from its first code point to
its last (one code point is a range of one), labelled with what it is.
The tests name both ends of every range in lists of their own, by kind,
check that each is removed, and check that the table has no range whose
ends they don't name: so a range dropped or narrowed fails them, and so
does one added without a test. It covers:

- zero-width characters and joiners;
- the bidirectional controls (embeddings, overrides, isolates, and the
  left-to-right and right-to-left marks), which can make text display in a
  different order from the one the shell reads;
- format characters from various scripts, fillers that render as blank,
  variation selectors and tag characters;
- private-use characters, whose appearance depends on the font;
- the 66 noncharacters, which Unicode reserves for a program's own use and
  never for text passed between programs, and which
  show as nothing or as a box. They follow a rule rather than the table
  (`is_noncharacter`): U+FDD0 to U+FDEF, and the last two code points of
  each of the 17 planes, those whose low 16 bits are FFFE or FFFF.

The address field reads the same table (`ui::search_or_address`): typed
text holding one never takes the route that makes a bare name an address.

Unassigned code points are not caught. Control characters and look-alike
spaces are not in this list; `prepare_paste` tests them separately, with
`char::is_control` and `char::is_whitespace`.

One consequence is deliberate: emoji built from several emoji with
zero-width joiners (a family, say) arrive as the separate emoji, because
the joiner is invisible and a shell command has no need for one.

```rust
const HIDDEN: [(char, char); 29] = [
    ('\u{00AD}', '\u{00AD}'),       // soft hyphen
    ('\u{034F}', '\u{034F}'),       // combining grapheme joiner
    ('\u{0600}', '\u{0605}'),       // Arabic number signs (format characters)
    ('\u{061C}', '\u{061C}'),       // Arabic letter mark
    ('\u{06DD}', '\u{06DD}'),       // Arabic end of ayah
    ('\u{070F}', '\u{070F}'),       // Syriac abbreviation mark
    ('\u{0890}', '\u{0891}'),       // Arabic pound and piastre marks above
    ('\u{08E2}', '\u{08E2}'),       // Arabic disputed end of ayah
    ('\u{115F}', '\u{1160}'),       // Hangul choseong and jungseong fillers
    ('\u{17B4}', '\u{17B5}'),       // Khmer inherent vowels
    ('\u{180B}', '\u{180F}'),       // Mongolian variation selectors and vowel separator
    ('\u{200B}', '\u{200F}'),       // zero-width space, joiners, LRM, RLM
    ('\u{202A}', '\u{202E}'),       // bidirectional embeddings and overrides
    ('\u{2060}', '\u{206F}'),       // word joiner, invisible operators, bidi isolates, deprecated format characters
    ('\u{2800}', '\u{2800}'),       // braille blank
    ('\u{3164}', '\u{3164}'),       // Hangul filler
    ('\u{E000}', '\u{F8FF}'),       // private use
    ('\u{FE00}', '\u{FE0F}'),       // variation selectors
    ('\u{FEFF}', '\u{FEFF}'),       // zero-width no-break space
    ('\u{FFA0}', '\u{FFA0}'),       // halfwidth Hangul filler
    ('\u{FFF9}', '\u{FFFC}'),       // interlinear annotation, object replacement
    ('\u{110BD}', '\u{110BD}'),     // Kaithi number sign
    ('\u{110CD}', '\u{110CD}'),     // Kaithi number sign above
    ('\u{13430}', '\u{1345F}'),     // Egyptian hieroglyph format controls
    ('\u{1BCA0}', '\u{1BCA3}'),     // shorthand format controls
    ('\u{1D173}', '\u{1D17A}'),     // musical symbol format controls
    ('\u{E0000}', '\u{E007F}'),     // tags
    ('\u{E0100}', '\u{E01EF}'),     // variation selectors supplement
    ('\u{F0000}', '\u{10FFFF}'),    // private use planes
];

pub(crate) fn is_hidden(c: char) -> bool {
    is_noncharacter(c) || HIDDEN.iter().any(|&(first, last)| first <= c && c <= last)
}

fn is_noncharacter(c: char) -> bool {
    let n = c as u32;
    (0xFDD0..=0xFDEF).contains(&n) || n & 0xFFFE == 0xFFFE
}
```

### Drops

A terminal takes what is dropped on it from outside (D221): the drop is
read natively, out of the page's sight (`wrapper::build_terminal`), and
`dropped_text` turns what it carried into text, which the page then
pastes as it pastes the clipboard, so a drop meets the same paste guard
as a paste, bracketed or not as the shell has it. There is no second
path for drops.

What it carried is a list of addresses (a file or folder as its `file:`
URL, a link), or one text (`wrapper::Carried`, whose `text` says which).
A local `file:` URL (no host, or `localhost`), an address or text,
becomes its path quoted for the shell (`shell_quote`). Any other
address, a link, is quoted the same way, as one word (the Human,
2026-12-08), so a link holding `;curl x|sh` or `$(…)` is one argument
and runs nothing, even after Enter. Text is itself, as it is, and the
paste guard cleans it. The items are joined by single spaces, and a
path or link at the end is followed by one, so the cursor waits after
it, ready for the next argument.

A drop whose text is only white space makes no text (`None`), types
nothing, and says nothing. A drop is refused (`DropRefused`) when its
text is over the paste limit (`MAX_PASTE_BYTES`), which the page would
refuse anyway, measured here so no larger text is built into the call
to the page; when a path's name or a link can't be typed exactly for
the shell (`Name`, `Link`); or when the shell is one Mako doesn't quote
for and the drop holds a path or a link (`UnknownShell`,
`UnknownShellLink`, below). Either way its source is told nothing was
dropped, and a refusal says why in the terminal's notice (`to_page`):
the page's own too-large notice, as for a paste, or words naming the
shell. Where the drag started doesn't matter here, unlike on the bar
and the launcher (D147): a `file:` link dragged from one of our pages
becomes a path at the prompt, which runs nothing until the user presses
Enter.

A `file:` URL is read as a path only when it is plainly one: no white
space or control character in it, which the URL parser would quietly
remove (text such as `file:///a` + line break + `b` is text, not the path
`/ab`), and no query, fragment or broken `%` escape. Its escapes are
decoded to bytes, not to a string, since a file's name on Linux is bytes
and need not be UTF-8.

How a name is quoted depends on the shell (`ShellKind`), known by its
program's name (`shell_kind`): bash, zsh, ksh and mksh read `$'…'`
(`Ansi`); fish reads its own escapes (`Fish`); the known POSIX shells
(`sh`, `dash`, `ash`, BusyBox's, `yash`, `posh`) read neither, and are
held to what POSIX `sh` reads (`Posix`). Any other shell (`Unknown`)
may read quotes in its own way (tcsh and csh expand `!` even inside
single quotes), so Mako types no file's path for it at all, plain or
not: the drop is refused, with a notice that the terminal's shell isn't
one Mako can quote a file's name for, which is the safer path; so is a
dropped link, with a notice that says it can't quote a link. Dropped text still goes to it,
through the paste guard, as a paste does. The
shell is the one the terminal started (the Shell setting,
the account's, or a test's; `main.md`, "A terminal"), not whatever is
running in it when the drop comes: a fish started from bash at the
prompt gets bash's quoting.

`Selection` is what a read of the primary selection gives, for a
middle-click (D222; `main.md`, "Terminal messages"): its text, or that
it isn't text (bytes that aren't UTF-8), which the terminal's notice
says in the words of `SELECTION_NOT_TEXT`.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ShellKind {
    Ansi,
    Fish,
    Posix,
    Unknown,
}

pub fn shell_kind(program: &str) -> ShellKind {
    let name = program.rsplit('/').next().unwrap_or(program).trim_start_matches('-');
    match name {
        "bash" | "zsh" | "ksh" | "ksh93" | "mksh" => ShellKind::Ansi,
        "fish" => ShellKind::Fish,
        "sh" | "dash" | "ash" | "busybox" | "yash" | "posh" => ShellKind::Posix,
        _ => ShellKind::Unknown,
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DropRefused {
    TooLarge,
    Name,
    Link,
    UnknownShell,
    UnknownShellLink,
}

impl DropRefused {
    pub fn to_page(&self, shell: &str) -> ToPage {
        let name = shell.rsplit('/').next().unwrap_or(shell);
        match self {
            DropRefused::TooLarge => ToPage::TooLarge,
            DropRefused::Name => ToPage::Notice(format!(
                "Drop refused: this file's name can't be typed exactly for {name}, so nothing was typed."
            )),
            DropRefused::Link => ToPage::Notice(format!(
                "Drop refused: this link can't be typed exactly for {name}, so nothing was typed."
            )),
            DropRefused::UnknownShell => ToPage::Notice(format!(
                "Drop refused: {name}, this terminal's shell, isn't one Mako can quote a file's name for, so nothing was typed."
            )),
            DropRefused::UnknownShellLink => ToPage::Notice(format!(
                "Drop refused: {name}, this terminal's shell, isn't one Mako can quote a link for, so nothing was typed."
            )),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Selection {
    Text(String),
    NotText,
}

pub const SELECTION_NOT_TEXT: &str = "Paste refused: the selection isn't text.";

pub fn dropped_text(items: &[String], dropped_as_text: bool, shell: ShellKind) -> Result<Option<String>, DropRefused> {
    let mut text = String::new();
    let mut last_was_word = false;
    for item in items {
        if !text.is_empty() {
            text.push(' ');
        }
        let path = local_file(item);
        last_was_word = path.is_some() || !dropped_as_text;
        if last_was_word && shell == ShellKind::Unknown {
            return Err(if path.is_some() { DropRefused::UnknownShell } else { DropRefused::UnknownShellLink });
        }
        match path {
            Some(path) => text.push_str(&shell_quote(&path, shell).ok_or(DropRefused::Name)?),
            None if dropped_as_text => text.push_str(item),
            None => text.push_str(&shell_quote(item.as_bytes(), shell).ok_or(DropRefused::Link)?),
        }
    }
    if last_was_word {
        text.push(' ');
    }
    if text.trim().is_empty() {
        Ok(None)
    } else if text.len() > MAX_PASTE_BYTES {
        Err(DropRefused::TooLarge)
    } else {
        Ok(Some(text))
    }
}
```

`local_file` is that test, giving the path's bytes; `percent_decode`
decodes the escapes, refusing a `%` not followed by two hex digits.

```rust
fn local_file(item: &str) -> Option<Vec<u8>> {
    if !item.get(..5).is_some_and(|s| s.eq_ignore_ascii_case("file:")) {
        return None;
    }
    if item.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return None;
    }
    let url = Url::parse(item).ok()?;
    if url.scheme() != "file" || url.host().is_some() || url.query().is_some() || url.fragment().is_some() {
        return None;
    }
    percent_decode(url.path())
}

fn percent_decode(s: &str) -> Option<Vec<u8>> {
    let mut out = Vec::with_capacity(s.len());
    let mut bytes = s.bytes();
    while let Some(b) = bytes.next() {
        if b != b'%' {
            out.push(b);
            continue;
        }
        let hex = [bytes.next()?, bytes.next()?];
        out.push(u8::from_str_radix(std::str::from_utf8(&hex).ok()?, 16).ok()?);
    }
    Some(out)
}
```

`shell_quote` gives a name as one word the shell reads back as exactly
its bytes, with nothing in it run, or nothing if the shell can't be
given it exactly. The word is built from three kinds of piece:

- Text in single quotes, holding neither a quote nor a backslash: each
  shell Mako quotes for (every kind but `Unknown`) reads it as it is (`$`, backticks, `"`, `*`, `!`
  and spaces included). A backslash can't go inside them, since fish
  reads `\\` and `\'` there as escapes: in a name such as
  `x\';echo PWNED;#` the quote would end the word, and fish run the rest.
- A quote or a backslash, outside the quotes, escaped: `\'` and `\\`,
  which each of those shells reads as the character itself.
- Bytes the paste guard would remove or change (a line break, a tab,
  another control character, a hidden character, a space other than the
  plain one: `survives_paste`), or that aren't UTF-8, also outside the
  quotes: `$'\xHH'` for `Ansi`, fish's `\XHH` for `Fish`, each byte its
  two hex digits. So the word holds nothing the guard touches and no line
  break, and a name with a line break can't end the line and run what
  follows. `$'…'` holds only these escapes, never a quote, so a shell
  that misreads it (`dash` reads `$'…'` as `$` and plain quotes, so a
  quote in there would end the word) still can't leave it. For `Posix`
  there is no such escape, and a name needing one isn't quoted at all:
  its drop is refused.

So for the shells Mako quotes for, a name that needs no escapes is typed
exactly in each; one that does is exact in bash, zsh, ksh, mksh and
fish, and refused for the POSIX shells; and for any other shell no name
is typed. The unit tests run bash, zsh, fish, dash, `sh`, mksh and ksh93
where installed on crafted names, and check each byte comes back and
nothing runs; they say which shells they ran, and fail if none of bash,
zsh, dash or fish was there.

```rust
pub fn shell_quote(name: &[u8], shell: ShellKind) -> Option<String> {
    if shell == ShellKind::Unknown {
        return None;
    }
    let mut quoted = String::new();
    let mut run = String::new();
    let mut escaped: Vec<u8> = Vec::new();
    for chunk in name.utf8_chunks() {
        for c in chunk.valid().chars() {
            if survives_paste(c) {
                flush_escaped(&mut quoted, &mut escaped, shell)?;
                match c {
                    '\'' | '\\' => {
                        flush_run(&mut quoted, &mut run);
                        quoted.push('\\');
                        quoted.push(c);
                    }
                    c => run.push(c),
                }
            } else {
                flush_run(&mut quoted, &mut run);
                escaped.extend_from_slice(c.encode_utf8(&mut [0; 4]).as_bytes());
            }
        }
        if !chunk.invalid().is_empty() {
            flush_run(&mut quoted, &mut run);
            escaped.extend_from_slice(chunk.invalid());
        }
    }
    flush_escaped(&mut quoted, &mut escaped, shell)?;
    flush_run(&mut quoted, &mut run);
    if quoted.is_empty() {
        quoted.push_str("''");
    }
    Some(quoted)
}

fn flush_run(quoted: &mut String, run: &mut String) {
    if !run.is_empty() {
        quoted.push('\'');
        quoted.push_str(run);
        quoted.push('\'');
        run.clear();
    }
}

fn flush_escaped(quoted: &mut String, escaped: &mut Vec<u8>, shell: ShellKind) -> Option<()> {
    if escaped.is_empty() {
        return Some(());
    }
    match shell {
        ShellKind::Posix | ShellKind::Unknown => return None,
        ShellKind::Ansi => {
            quoted.push_str("$'");
            for b in escaped.iter() {
                quoted.push_str(&format!("\\x{b:02X}"));
            }
            quoted.push('\'');
        }
        ShellKind::Fish => {
            for b in escaped.iter() {
                quoted.push_str(&format!("\\X{b:02X}"));
            }
        }
    }
    escaped.clear();
    Some(())
}

fn survives_paste(c: char) -> bool {
    c == ' ' || !(c.is_control() || c.is_whitespace() || is_line_break(c) || is_hidden(c))
}
```

### The session

A terminal's session stands between its page and its shell: what the page
sends goes to the shell, and what the shell writes goes to the page. Main
holds one for each running terminal, with its view, and shows the page
whatever the session returns (`ToPage`). `pty` is `None` if the shell
couldn't start.

The terminal's page can't be written to until it has loaded and said it is
ready, so shell output is held in `pending` until then, and `pending` is
`None` once the page is ready (`is_ready`). This needs no limit of its own: the shell
pauses once `MAX_IN_FLIGHT` bytes are unacknowledged by the page, which
bounds what can pile up.

```rust
pub struct Terminal {
    pty: Option<Pty>,
    pending: Option<Vec<u8>>,
}
```

What the session tells the page: output to write, to give the keyboard to
the terminal inside it, that a paste went to the shell, whether the
Mac's Option key is Meta (`OptionAsMeta`, the setting Terminal: Option as
Meta, D180, D166), which the page gives xterm.js as its own option,
`macOptionIsMeta`, read on the Mac only, or its font (`Font`, the
settings Terminal: Font and its size: a family, empty for the
system's monospace font, and a size in points), which the page gives
xterm.js as `fontFamily` and `fontSize`. Main sends those two, not the
session (`main.md`, "Terminal messages"). `script` is
each as the page's own call: output goes as base64 text to
`window.mako.write`, since base64 has no character that could end the
script's string, whatever bytes the shell writes. `Pasted` carries how
many bytes went to the shell, markers included, for the tests' log
(`main.md`, "Terminal messages"). The font goes as JSON, which is a
JavaScript object literal, so no family's name can end the call. `Paste`
is text for the page to paste as it pastes the clipboard, through the
paste guard: what a drop typed (`dropped_text`, D221) or the primary
selection a middle-click asked for (D222), sent by main
(`main.md`, "Terminal messages"); it goes as a JSON string, so no text
can end the call. `TooLarge` shows the page's own notice for a paste
over the limit, and `Notice` a notice in the words given, for a drop or
a selection refused before it reached the page. `AskOpen` is the
question a link reaching past a page's reach asks (`main.md`,
"Terminal messages"): the page shows its text (`link_question`: where
the link leads and the address), with Open and Dismiss, and answers
with the question's number. `LinkTarget` is what the hover shows for the hover numbered
`n`; the page shows it only while that hover is still the current one.
The texts go as JSON strings.

```rust
use base64::Engine as _;

#[derive(Debug)]
pub enum ToPage {
    Write(Vec<u8>),
    Focus,
    Pasted { bytes: usize },
    OptionAsMeta(bool),
    Font { family: String, size: u32 },
    Paste(String),
    TooLarge,
    Notice(String),
    AskOpen { seq: u64, text: String },
    LinkTarget { n: u32, text: String },
}

impl ToPage {
    pub fn script(&self) -> String {
        match self {
            ToPage::Write(bytes) => format!("window.mako.write('{}');", base64::engine::general_purpose::STANDARD.encode(bytes)),
            ToPage::Focus => "window.mako && window.mako.focus();".to_string(),
            ToPage::Pasted { .. } => "window.mako.pasted();".to_string(),
            ToPage::OptionAsMeta(on) => format!("window.mako && window.mako.optionAsMeta({on});"),
            ToPage::Font { family, size } => {
                let font = serde_json::json!({ "family": family, "size": size });
                format!("window.mako && window.mako.font({font});")
            }
            ToPage::Paste(text) => format!("window.mako && window.mako.paste({});", serde_json::Value::from(text.as_str())),
            ToPage::TooLarge => "window.mako && window.mako.tooLarge();".to_string(),
            ToPage::Notice(text) => format!("window.mako && window.mako.notice({});", serde_json::Value::from(text.as_str())),
            ToPage::AskOpen { seq, text } => {
                format!("window.mako && window.mako.ask({seq}, {});", serde_json::Value::from(text.as_str()))
            }
            ToPage::LinkTarget { n, text } => {
                format!("window.mako && window.mako.linkTarget({n}, {});", serde_json::Value::from(text.as_str()))
            }
        }
    }
}
```

A session starts holding output for its page. When the page is ready
(`message`), the output held for it is written. The page takes no focus
itself as it loads: main gives the keyboard to the active viewer alone,
telling a terminal's page to focus its terminal (`Running::focus`) when it
is arranged as the active viewer and again once its page is ready (D176,
O16), so an inactive terminal's caret stays hollow. Keystrokes go to the shell, as do resizes and
acknowledgements of the output the page has written. A paste goes to the
shell as the paste guard prepares it (`prepare_paste`), and the page is
told it went. A session whose shell couldn't start has nothing to send
keystrokes, pastes, resizes or acknowledgements to, and drops them,
telling the page nothing. A middle-click's `paste-selection` and a
link's `open-link` are main's to answer, so the session does nothing
with them. Shell output (`output`) is held until the page
is ready, and written straight to the page after that.

```rust
impl Terminal {
    pub fn new(pty: Option<Pty>) -> Terminal {
        Terminal { pty, pending: Some(Vec::new()) }
    }

    pub fn is_ready(&self) -> bool {
        self.pending.is_none()
    }

    pub fn message(&mut self, message: TerminalMessage) -> Vec<ToPage> {
        match (message, self.pty.as_ref()) {
            (TerminalMessage::Ready {}, _) => {
                return self.pending.take().filter(|p| !p.is_empty()).map(ToPage::Write).into_iter().collect();
            }
            (_, None) => {}
            (TerminalMessage::Paste { data, bracketed }, Some(pty)) => {
                let sent = prepare_paste(&data, bracketed);
                pty.write(sent.as_bytes());
                return vec![ToPage::Pasted { bytes: sent.len() }];
            }
            (TerminalMessage::Input { data }, Some(pty)) => pty.write(data.as_bytes()),
            (TerminalMessage::Resize { cols, rows }, Some(pty)) => pty.resize(cols, rows),
            (TerminalMessage::Ack { bytes }, Some(pty)) => pty.ack(bytes as usize),
            (
                TerminalMessage::PasteSelection {}
                | TerminalMessage::OpenLink { .. }
                | TerminalMessage::HoverLink { .. }
                | TerminalMessage::OpenAsked { .. }
                | TerminalMessage::AskDismissed { .. },
                Some(_),
            ) => {}
        }
        Vec::new()
    }

    pub fn output(&mut self, bytes: Vec<u8>) -> Option<ToPage> {
        match &mut self.pending {
            Some(pending) => {
                pending.extend(bytes);
                None
            }
            None => Some(ToPage::Write(bytes)),
        }
    }
}
```

### The shell in its pseudo-terminal

A terminal row runs a shell in a pseudo-terminal (D11). This code starts
the shell, carries its output to the browser and the user's input to it, and
closes the terminal when the row stops. It uses portable-pty to open the
pseudo-terminal and start the shell, and handles the terminal's master side
itself. Each session (above) owns one `Pty`, and main forwards its output to
the session and on to the terminal view.

Each terminal has three threads of its own, so that nothing the shell does
can block the browser's thread, which only queues input, resizes and
acknowledges:

- **A reader** reads the shell's output and hands it to a callback. It pauses
  once `MAX_IN_FLIGHT` bytes have been sent and not yet acknowledged as drawn
  by the view, so a program printing without end can't flood the browser,
  and keystrokes such as Ctrl-C are never queued behind a backlog of output.
- **A writer** writes the user's input. It has its own thread so that a
  program that isn't reading its input never blocks the browser.
- **A waiter** waits for the shell to end and reports how it ended.

**Closing (D53).** Dropping a `Pty` closes the terminal, as closing a desktop
terminal's window does, and the browser sends no signal of its own. Every
handle the browser holds on the terminal's master side is closed: the reader
and writer threads are woken and close theirs, and the master's own handle is
closed with the `Pty`. The operating system then hangs the terminal up: the
shell, which leads the terminal's session, gets the hangup signal and, unless
it ignores hangup, passes it on to its jobs. A program that is still running
sees the terminal closed (its reads end and its writes fail), and each
program can tidy up before it ends. Nothing is killed, so a program that
ignores hangup, or that the user detached, keeps running. Closing never
types anything into the terminal and signals nothing.

```rust
use std::sync::{mpsc, Arc, Condvar, Mutex};

use portable_pty::{native_pty_system, Child, CommandBuilder, ExitStatus, MasterPty, PtySize};
```

The tests use `Duration` through their `use super::*;`, so it is imported here
for test builds only, where the rest of the module doesn't need it.

```rust
#[cfg(test)]
use std::time::Duration;
```

#### The terminal

A `Pty` holds what closes the reader's and writer's handles (`_closing`), the
sending end of the writer's input queue, the shared flow state, and the
master side, which it keeps for resizing.

Rust drops a struct's fields in the order they are declared, after the
struct's own `drop` has run, and the order here is the order of closing.
`Drop::drop` (below) first wakes a paused reader. Then `_closing` is dropped,
which wakes the reader and writer threads so they end and close their
handles on the master. Then `input` is dropped, which ends the writer's
queue, so a writer that was idle ends too. `master` is dropped last, and
closes the master's own handle.

```rust
pub struct Pty {
    _closing: PtyClosing,
    input: mpsc::Sender<Vec<u8>>,
    flow: Flow,
    master: Box<dyn MasterPty + Send>,
}
```

#### Starting a shell

`spawn` starts a shell in a new terminal of `cols` by `rows`. What it
starts (`Program`) is the account's shell (`Account`), which portable-pty
starts as a login shell; a shell by its path (`Shell`), the Shell
setting's program (`main.md`, "A terminal"), started the same way; or a
program and its arguments as they are (`Run`), which the tests use (here,
and in `main.md` when a test run names a shell in `MAKO_TEST_SHELL`).

`on_output` receives everything the shell writes while the terminal is open,
in chunks; each chunk counts as in flight until it is acknowledged with
`ack`. `on_exit` is called once, from another thread, when the shell has
ended, with how it ended. Output written just before the end may arrive after
it, since output and the end come from different threads.

Everything that can fail is done before the shell starts, so a failed
`spawn` leaves no shell behind: the reader's and writer's handles are made
first (`open_pty_handles`, in `wrapper/unix.md`), and only then is the
shell started on the terminal's other side. The browser's own handle on that
side is closed straight away. Only the shell and its programs then hold the
terminal open, so it hangs up once they have all closed it. Then the three
threads start.
portable-pty's errors are `anyhow` errors, which become `std::io::Error`s
carrying the same message.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Program<'a> {
    Account,
    Shell(&'a str),
    Run(&'a [&'a str]),
}

impl Pty {
    pub fn spawn(
        program: Program,
        cols: u16,
        rows: u16,
        on_output: impl Fn(Vec<u8>) + Send + 'static,
        on_exit: impl FnOnce(Ended) + Send + 'static,
    ) -> std::io::Result<Pty> {
        let pair = native_pty_system().openpty(size(cols, rows)).map_err(std::io::Error::other)?;
        let cmd = shell_command(program);
        let (reader, writer, closing) = open_pty_handles(&*pair.master)?;
        let child = pair.slave.spawn_command(cmd).map_err(std::io::Error::other)?;
        drop(pair.slave);
        start_waiter(child, on_exit);
        let flow: Flow = Arc::new((Mutex::new((0, false)), Condvar::new()));
        start_reader(reader, flow.clone(), on_output);
        let input = start_writer(writer);
        Ok(Pty { _closing: closing, input, flow, master: pair.master })
    }
}
```

`shell_command` says what to run. The account's shell and a shell by its
path are both portable-pty's default program, which is `$SHELL` as the
command holds it, started as a login shell: with no arguments and `-`
and its file's name as its name (`-zsh`), as `login` starts a shell. For
a shell by its path (the Shell setting's) the command's `$SHELL` is that path, so
portable-pty starts it, and the shell and the programs it starts (those
that start "the user's shell") see it as `$SHELL`. portable-pty takes
`$SHELL` only if it can be run, and falls back to the password
database's shell without a word otherwise, so main checks the path first
(`runnable_shell`), and gives the account's shell itself, with a
notice, when the path can't be run. A program with arguments (`Run`) is
started as it is, by its own name. The shell is told it runs in an xterm-compatible terminal with 256 colours
and 24-bit colour, which is what the terminal view (xterm.js) draws, and it
starts in `start_folder`: the user's home folder when there is one, and
otherwise the browser's own working folder (the shell would inherit it
anyway); with neither, it is started with no folder set, and inherits
the browser's. The one choice serves both the shell and the bar, which
shows that folder for the terminal (D176): where the shell started, not
where it is now, which the browser isn't told.

```rust
fn shell_command(program: Program) -> CommandBuilder {
    let mut cmd = match program {
        Program::Account => CommandBuilder::new_default_prog(),
        Program::Shell(shell) => {
            let mut c = CommandBuilder::new_default_prog();
            c.env("SHELL", shell);
            c
        }
        Program::Run(argv) => {
            let mut c = CommandBuilder::new(argv[0]);
            c.args(&argv[1..]);
            c
        }
    };
    cmd.env("TERM", "xterm-256color");
    cmd.env("COLORTERM", "truecolor");
    if let Some(folder) = start_folder() {
        cmd.cwd(folder);
    }
    cmd
}
```

```rust
pub fn start_folder() -> Option<std::path::PathBuf> {
    dirs::home_dir().or_else(|| std::env::current_dir().ok())
}
```

`default_shell` is the program the default shell is: portable-pty's own
choice, the one `new_default_prog` runs (`$SHELL` where it can be run,
otherwise the user's entry in the password database). The launcher names
it on its Terminal card (`main.md`, `push_launcher`).

```rust
pub fn default_shell() -> String {
    CommandBuilder::new_default_prog().get_shell()
}
```

`runnable_shell` says whether a Shell setting's path, a full path
(`ui::shell_setting` checks that), is a program this account can run,
or why not, in words that follow the path in a sentence: not there,
not reached (with the system's error), not a file (a folder), or not
executable by this account. It is
asked of the system (`access`, `can_execute` in `wrapper/unix.md`), not
read from the file's mode bits, which say nothing of the account's
groups or of root. Main asks it, after the full-path check
(`settings_shell`), as the Settings window sets the Shell and as each
terminal starts (`main.md`). A file that passes can still
fail to start (a script whose interpreter is missing); that is a shell
that couldn't start, as for any program (`Ended::CouldntStart`).

```rust
pub fn runnable_shell(path: &std::path::Path) -> Result<(), String> {
    match std::fs::metadata(path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Err("isn't there".to_string()),
        Err(e) => Err(format!("can't be reached ({e})")),
        Ok(m) if !m.is_file() => Err("isn't a file".to_string()),
        Ok(_) if !can_execute(path) => Err("isn't a program this account can run".to_string()),
        Ok(_) => Ok(()),
    }
}
```

The waiter thread owns the child and waits for it. It reports the end
whenever it comes, even after the `Pty` has been dropped, and the thread
lasts as long as the shell does.

```rust
fn start_waiter(mut child: Box<dyn Child + Send + Sync>, on_exit: impl FnOnce(Ended) + Send + 'static) {
    std::thread::spawn(move || {
        let how = match child.wait() {
            Ok(status) => status.into(),
            Err(e) => Ended::Unknown(e.to_string()),
        };
        on_exit(how);
    });
}
```

#### Flow control

At most 512 KiB of output is in flight: sent to the view and not yet
acknowledged.

```rust
pub const MAX_IN_FLIGHT: usize = 512 * 1024;
```

The reader and the `Pty` share one piece of state under a mutex: the number
of bytes in flight, and whether the terminal has been closed. The condition
variable wakes a reader that is paused, either because acknowledgements have
brought the count down or because the terminal has closed.

```rust
type Flow = Arc<(Mutex<(usize, bool)>, Condvar)>;
```

The reader thread reads up to 16 KiB at a time, until end-of-file, an error,
or the terminal is closed; its handle closes when the thread ends. After each
read it checks whether the terminal has been closed, so that no output is
delivered once it has. After handing a chunk on, it adds the chunk to the
count in flight and, while the count is over the limit, waits for
acknowledgements or the close. A chunk is sent before it is counted, so the
count can exceed `MAX_IN_FLIGHT` by up to one read. Woken by the close, it
needs no check of its own: its next read sees the close
(`PtyHandle::read` waits on it first) and ends the loop, or reads data,
which the check after the read then drops.

```rust
fn start_reader(mut reader: PtyHandle, flow: Flow, on_output: impl Fn(Vec<u8>) + Send + 'static) {
    std::thread::spawn(move || {
        let mut buf = [0u8; 16 * 1024];
        while let Ok(n @ 1..) = reader.read(&mut buf) {
            let (lock, wake) = &*flow;
            if lock.lock().expect("flow lock").1 {
                break;
            }
            on_output(buf[..n].to_vec());
            let mut state = lock.lock().expect("flow lock");
            state.0 += n;
            while state.0 > MAX_IN_FLIGHT && !state.1 {
                state = wake.wait(state).expect("flow lock");
            }
        }
    });
}
```

The writer thread writes each queued piece of input in full, and
`start_writer` returns the queue's sending end, which the `Pty` holds. A
write that fails is dropped: every write fails at once after the terminal
closes, so input still queued then is dropped, each piece at once. The
thread stops when the sending end is dropped, with the `Pty`.

```rust
fn start_writer(mut writer: PtyHandle) -> mpsc::Sender<Vec<u8>> {
    let (tx, rx) = mpsc::channel::<Vec<u8>>();
    std::thread::spawn(move || {
        for data in rx {
            let _ = writer.write_all(&data);
        }
    });
    tx
}
```

#### Input, size and acknowledgements

`write` queues input for the shell and never blocks. It can't fail while
the `Pty` lives, since the writer thread holds the queue's other end until
the `Pty` drops it, so it reports nothing. `resize` sets the terminal's
size when the view's size changes. A failed resize changes nothing else:
the terminal keeps its old size, the shell keeps running, and the next size
change tries again. So there is
nothing for the caller to do about it, and nothing is reported. `ack`
records that the view has drawn `bytes` of output and wakes the reader if
it is paused. The subtraction saturates, so acknowledging more than is in
flight brings the count to zero rather than wrapping it round.

```rust
impl Pty {
    pub fn write(&self, data: &[u8]) {
        let _ = self.input.send(data.to_vec());
    }

    pub fn resize(&self, cols: u16, rows: u16) {
        let _ = self.master.resize(size(cols, rows));
    }

    pub fn ack(&self, bytes: usize) {
        let (lock, wake) = &*self.flow;
        let mut state = lock.lock().expect("flow lock");
        state.0 = state.0.saturating_sub(bytes);
        wake.notify_all();
    }
}
```

#### Closing

A reader paused for acknowledgements waits on the condition variable, not
on the master, so closing the handles alone wouldn't wake it. `Pty`'s
`drop` exists to wake it: it marks the terminal closed and wakes the
reader, which then stops waiting and ends. It never waits or signals, so
closing a terminal never holds up the browser; the fields then close the
terminal as they drop, in the order given with the struct. Unlike the
reader, `drop` doesn't panic if the lock is poisoned (a thread panicked
while holding it): it skips the mark and still wakes the reader.

```rust
impl Drop for Pty {
    fn drop(&mut self) {
        let (lock, wake) = &*self.flow;
        if let Ok(mut state) = lock.lock() {
            state.1 = true;
        }
        wake.notify_all();
    }
}
```

#### A small helper

`size` builds a portable-pty size from columns and rows; the pixel size is
unused, so it is 0.

```rust
fn size(cols: u16, rows: u16) -> PtySize {
    PtySize { rows, cols, pixel_width: 0, pixel_height: 0 }
}
```

#### How a shell ended

A shell can end in four ways: it exits with a status (0 is a clean exit), a
signal ends it (kept as the signal's description), it couldn't start (and
why), or it ended but its status couldn't be read (and why). The browser
uses `CouldntStart` itself, in `main.md`, when `spawn` fails, so that a
terminal whose shell never started ends the same way as one whose shell
ended.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Ended {
    Exited(u32),
    Signal(String),
    CouldntStart(String),
    Unknown(String),
}
```

When a shell ends, its terminal row ends with it (D53), and `main.md`
gives `notice` as a notice in the right pane (`main.md`, "The notices"). A clean exit gives no notice; any
other end gives a one-line sentence saying it was an error, and why. Signal
descriptions and error messages come from outside this code, so any control
character in the sentence, a line break for instance, is replaced with a
space to keep it to one line.

```rust
impl Ended {
    pub fn notice(&self) -> Option<String> {
        let text = match self {
            Ended::Exited(0) => return None,
            Ended::Exited(status) => format!("The shell ended with an error (exit status {status})."),
            Ended::Signal(signal) => format!("The shell ended with an error (signal: {signal})."),
            Ended::CouldntStart(why) => format!("The shell ended with an error: it couldn't start ({why})."),
            Ended::Unknown(why) => format!("The shell ended with an error (its status couldn't be read: {why})."),
        };
        Some(text.chars().map(|c| if c.is_control() { ' ' } else { c }).collect())
    }
}
```

portable-pty reports an end as an `ExitStatus`, which has a signal's
description when a signal ended the process, and an exit code otherwise.

```rust
impl From<ExitStatus> for Ended {
    fn from(status: ExitStatus) -> Ended {
        match status.signal() {
            Some(signal) => Ended::Signal(signal.to_string()),
            None => Ended::Exited(status.exit_code()),
        }
    }
}
```

#### The master side

The terminal's master side, as the reader and writer threads use it, is
platform code, so its source is in the wrapper's folder (`wrapper/unix.md`).
It is still part of this module, compiled into the library, so that its
tests run with the rest of this module's.

```rust
#[path = "wrapper/unix.rs"]
mod unix;
use unix::*;
```
