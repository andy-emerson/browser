# Viewer: what's inside each view

This is the viewer part of the browser (`WHAT.md`, "The four parts"): what's
inside each view on screen. It is the library module `viewer`, in two
halves.

- **Pages** are drawn by the engine, and the viewer adds the few rules the
  engine doesn't give: the check every navigation passes, typed or not, and
  the local-network guard's content rules, which WebKit enforces on a page's
  own requests.
- **The terminal** is ours: its page's messages, the paste guard at its
  door, the session between the page and the shell, and the user's shell in
  a pseudo-terminal.

Everything here is plain Rust with no view or window, so it is tested
directly; the tests are in `viewer.tests.md`, in the same order.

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
  it.
- **A typed `javascript:` URL.** A typed address never runs as code. A page's
  own `javascript:` link runs inside that page, as in every browser.
- **The local-network guard.** A public page's own requests (images,
  scripts, fetches, frames, WebSockets) to the local machine or the local
  network are refused. That is done by WebKit's content rules, which
  `rules_json` (below) writes from the hosts defined here (D60). Going to a
  local page is allowed: a link, a redirect, a script or a form opens it as
  its own untrusted page.

Everything else is allowed: a typed `file:` URL opens, as WebKit opens it,
and a local page is an ordinary untrusted page.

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
`javascript:` URL is refused; a URL with a username or password is refused,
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
    if !url.username().is_empty() || url.password().is_some() {
        return Decision::Refuse(Reason::Credentials);
    }
    if url.scheme() == "http" && !url.host().is_some_and(|h| is_local_network(&h)) {
        return Decision::Refuse(Reason::PlainHttp);
    }
    Decision::Allow
}
```

Both callers act on the same answer, so a typed address and a page's
navigation can't be judged by different rules: a refused navigation doesn't
go ahead, typed or not, and either way the refusal's reason becomes the
notice in the bar.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    Allow,
    Refuse(Reason),
}
```

A refusal carries a reason, which becomes the notice the user sees. The reasons are:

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
```

Each reason's sentence for the bar is the UI's (`Reason::notice`, in
`ui.md`).

### Which hosts are local

`is_local_network` recognises hosts on the local machine or the local
network: the hosts plain HTTP may go to (D9), and the hosts a public page's
own requests may not reach (D20), which is what stops a web page from
probing a router's admin page or a development server. It covers:

- every loopback host (`is_loopback`, below);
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
lookup, and nothing here resolves names.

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
give a typed local app's address `http://` instead of `https://`, since
local apps mostly serve plain HTTP.

It is deliberately narrower than "the local machine": only `127.0.0.1`, not
the rest of `127.0.0.0/8`, and only the name `localhost`, not names under it
such as `app.localhost`. Those still count as the local machine for
`is_local_network`.

```rust
pub fn is_loopback(host: &Host<&str>) -> bool {
    match host {
        Host::Domain(d) => domain_key(d) == "localhost",
        Host::Ipv4(ip) => ip.octets() == [127, 0, 0, 1],
        Host::Ipv6(ip) => ip.is_loopback() || ip.to_ipv4_mapped().map_or(false, |v4| v4.octets() == [127, 0, 0, 1]),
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

A request's URL is matched with each host pattern twice. The first time,
the host pattern starts right after the scheme.

```rust
const ANY_SCHEME: &str = r"^[a-z]+://";
```

The second time, it starts after a username or password (anything up to an
`@` before the first `/`, `?` or `#`), so credentials can't carry a request
past the guard.

```rust
const AFTER_CREDENTIALS: &str = r"^[a-z]+://[^/?#]*@";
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

## The terminal

A terminal entry runs a real shell (D11), and two things stand between it
and the browser: the paste guard, which decides whether pasted text may
reach the shell at all, and the pseudo-terminal the shell runs in. The
terminal's page talks to the session (below) through its messages.

### The terminal's messages

A terminal view's messages are read as the bar's and the pane's are
(`ui.md`, "The messages from the trusted views"): a closed set, each a JSON
object whose `type` names it, with nothing unknown, malformed or oversized
accepted (D7). A terminal view may say it is ready, and send:

- `input`: keystrokes, written to the shell as they are;
- `resize`: its new size in columns and rows;
- `paste`: text the user pasted, which is checked by the paste guard
  (below) before it reaches the shell, and refused if it fails;
- `ack`: how many bytes of output the view has drawn. The shell's output is
  paused while too much of it is sent but not yet drawn (below), and
  these acknowledgements let it continue.

Only pastes are checked; keystrokes go to the shell unchecked. The field
types do part of the checking: a negative or fractional size or byte count
doesn't fit `u16` or `u32` and the message is dropped.

```rust
#[derive(Debug, Clone, PartialEq, Eq, serde::Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum TerminalMessage {
    #[serde(deserialize_with = "crate::ui::no_fields")]
    Ready,
    Input { data: String },
    Resize { cols: u16, rows: u16 },
    Paste { data: String },
    Ack { bytes: u32 },
}
```

A terminal sends two kinds of text, with separate limits. Typed text
(keystrokes) is at most 64 KiB.

```rust
pub const MAX_TERMINAL_INPUT_BYTES: usize = 64 * 1024;
```

Pasted text is at most 1 MiB. The paste limit is also given to the terminal
page itself (`wrapper::build_terminal` puts it in
`window.ubLimits.maxPaste`), so the page knows the largest paste Rust will
take.

```rust
pub const MAX_PASTE_BYTES: usize = 1024 * 1024;
```

A terminal's messages are sized differently from the bar's and the pane's
(`ui::parse_within` reads them all), because the limits on typed and
pasted text are limits on the text, not on its JSON. In JSON one byte of
text can take six bytes (`\u0001`), so the whole message may be up to six
times the largest paste, plus 1 KiB for the rest of the object; a paste at
the limit then parses even if every character in it is escaped. Once the
message is parsed, the limits are applied to what it holds:

- typed text at most `MAX_TERMINAL_INPUT_BYTES`, and a paste at most
  `MAX_PASTE_BYTES`, measured as UTF-8 after unescaping;
- an acknowledgement of at most `MAX_PASTE_BYTES`;
- a size of 1 to 1000 columns and 1 to 500 rows.

```rust
pub fn parse_terminal(raw: &str) -> Option<TerminalMessage> {
    let message: TerminalMessage = crate::ui::parse_within(raw, 6 * MAX_PASTE_BYTES + 1024)?;
    match &message {
        TerminalMessage::Input { data } if data.len() > MAX_TERMINAL_INPUT_BYTES => None,
        TerminalMessage::Paste { data } if data.len() > MAX_PASTE_BYTES => None,
        TerminalMessage::Ack { bytes } if *bytes as usize > MAX_PASTE_BYTES => None,
        TerminalMessage::Resize { cols, rows } if *cols == 0 || *rows == 0 || *cols > 1000 || *rows > 500 => None,
        _ => Some(message),
    }
}
```

### The paste guard

Pasting into a shell is a common way to be tricked: text copied from a web
page can hold more than it shows, and a shell runs whatever reaches it. The
paste guard decides whether a paste may reach the shell at all (D36). The
terminal view sends a paste to Rust as its own message
(`TerminalMessage::Paste`, above), separately from keystrokes, and the
session (below) asks `check_paste` about it before writing anything to the
shell.

The rules are:

- **A paste never runs anything.** A paste holding a line break is refused,
  because the shell would treat the line break as Enter and run the text
  before the user had a chance to read it.
- **A paste shows everything it does.** Text with control characters, or with
  characters that are invisible, reorder the text around them, or look like
  an ordinary space, is refused.
- Tab is the only control character allowed.

Accepted text is sent to the shell exactly as it is, as if typed. Bracketed
paste (the terminal convention of wrapping a paste in escape sequences so the
shell knows it was pasted) is not used: the shell gets plain text. Since an
accepted paste has no line break, the user still has to press Enter to run it.

The paste check refuses rather than cleans: it never strips the offending
characters and sends the rest, so what reaches the shell is always exactly
the text that was pasted.

`check_paste` looks at each character in turn and refuses at the first one
that breaks a rule; `Ok` means the paste may go to the terminal, and an
empty paste passes. The order of the arms matters:

1. Tab is allowed before anything else, since it is a control character.
2. Line breaks are caught next, so they are reported as `LineBreak` rather
   than as control characters. The line breaks are newline, carriage return,
   the Unicode line and paragraph separators (U+2028, U+2029), next line
   (U+0085), vertical tab (U+000B) and form feed (U+000C). Several of these
   are also control characters; the two separators are not, which is why
   they are listed here by name.
3. Any other control character (C0, delete, and C1) is refused. This is
   what stops escape sequences, which begin with the escape character
   (U+001B), or with U+009B in its one-character form.
4. Hidden characters are refused last.

```rust
pub fn check_paste(text: &str) -> Result<(), Refusal> {
    for c in text.chars() {
        match c {
            '\t' => {}
            '\n' | '\r' | '\u{2028}' | '\u{2029}' | '\u{85}' | '\u{0B}' | '\u{0C}' => return Err(Refusal::LineBreak),
            c if c.is_control() => return Err(Refusal::ControlCharacter(c)),
            c if is_hidden(c) => return Err(Refusal::HiddenCharacter(c)),
            _ => {}
        }
    }
    Ok(())
}
```

A refusal names one of three reasons, carrying the offending character where
there is one:

- `LineBreak`: one of the characters that end a line, listed above. This
  would run the paste.
- `ControlCharacter`: a control character other than tab, such as escape.
- `HiddenCharacter`: a character that takes up no space, reorders text, or
  looks like an ordinary space but isn't one.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refusal {
    LineBreak,
    ControlCharacter(char),
    HiddenCharacter(char),
}
```

Each refusal has a message for the user, which the terminal view shows as a
notice. The messages for characters name the character by its code
point (`U+001B`), since by definition the user can't see it.

```rust
impl Refusal {
    pub fn message(&self) -> String {
        match self {
            Refusal::LineBreak => {
                "Paste refused: it contains a line break, which would run it. Paste one line at a time.".to_string()
            }
            Refusal::ControlCharacter(c) => {
                format!("Paste refused: it contains a hidden control character (U+{:04X}).", *c as u32)
            }
            Refusal::HiddenCharacter(c) => {
                format!("Paste refused: it contains an invisible or look-alike character (U+{:04X}).", *c as u32)
            }
        }
    }
}
```

`is_hidden` lists the characters that are invisible, change how the text
around them displays, or look like a plain space. It is a hand-kept list of
code points and ranges, each labelled with what it is. It covers:

- spaces other than the plain space (no-break, en, em, thin, ideographic and
  the rest), which can make an argument look like two when it is one, or the
  reverse;
- zero-width characters and joiners;
- the bidirectional controls (embeddings, overrides, isolates, and the
  left-to-right and right-to-left marks), which can make text display in a
  different order from the one the shell reads;
- format characters from various scripts, fillers that render as blank,
  variation selectors, tag characters and noncharacters;
- private-use characters, whose appearance depends on the font.

Unassigned code points are not caught. Control characters are not in this
list; `check_paste` tests them separately with `char::is_control`.

One consequence is deliberate: emoji built from several emoji with
zero-width joiners (a family, say) are refused, because the joiner is
invisible and a shell command has no need for one.

```rust
fn is_hidden(c: char) -> bool {
    matches!(c,
        '\u{00A0}'                      // no-break space
        | '\u{00AD}'                    // soft hyphen
        | '\u{034F}'                    // combining grapheme joiner
        | '\u{0600}'..='\u{0605}'       // Arabic number signs (format characters)
        | '\u{061C}'                    // Arabic letter mark
        | '\u{06DD}' | '\u{070F}'       // end of ayah, Syriac abbreviation mark
        | '\u{0890}' | '\u{0891}' | '\u{08E2}' // Arabic format characters
        | '\u{1680}'                    // Ogham space mark
        | '\u{115F}' | '\u{1160}'       // Hangul fillers
        | '\u{17B4}' | '\u{17B5}'       // Khmer inherent vowels
        | '\u{180B}'..='\u{180F}'       // Mongolian variation selectors and vowel separator
        | '\u{2000}'..='\u{200A}'       // en, em, thin, hair and other spaces
        | '\u{200B}'..='\u{200F}'       // zero-width space, joiners, LRM, RLM
        | '\u{202A}'..='\u{202E}'       // bidirectional embeddings and overrides
        | '\u{202F}' | '\u{205F}'       // narrow no-break and math spaces
        | '\u{2060}'..='\u{206F}'       // word joiner, invisible operators, bidi isolates
        | '\u{2800}'                    // braille blank
        | '\u{3000}'                    // ideographic space
        | '\u{3164}'                    // Hangul filler
        | '\u{E000}'..='\u{F8FF}'       // private use
        | '\u{FE00}'..='\u{FE0F}'       // variation selectors
        | '\u{FEFF}'                    // zero-width no-break space
        | '\u{FFA0}'                    // halfwidth Hangul filler
        | '\u{FFF9}'..='\u{FFFC}'       // interlinear annotation, object replacement
        | '\u{FFFE}' | '\u{FFFF}'       // noncharacters
        | '\u{110BD}' | '\u{110CD}'     // Kaithi number signs
        | '\u{13430}'..='\u{1345F}'     // Egyptian hieroglyph format controls
        | '\u{1BCA0}'..='\u{1BCA3}'     // shorthand format controls
        | '\u{1D173}'..='\u{1D17A}'     // musical symbol format controls
        | '\u{E0000}'..='\u{E007F}'     // tags
        | '\u{E0100}'..='\u{E01EF}'     // variation selectors supplement
        | '\u{F0000}'..='\u{10FFFF}'    // private use planes
    )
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
`None` once the page is ready. This needs no limit of its own: the shell
pauses once `MAX_IN_FLIGHT` bytes are unacknowledged by the page, which
bounds what can pile up.

```rust
pub struct Terminal {
    pty: Option<Pty>,
    pending: Option<Vec<u8>>,
}
```

What the session tells the page: output to write, to give the keyboard to
the terminal inside it, or that a paste was accepted or refused. `script`
is each as the page's own call: output goes as base64 text to
`window.ub.write`, since base64 has no character that could end the
script's string, whatever bytes the shell writes; a refusal's message goes
as a JSON string to `window.ub.notice`.

```rust
use base64::Engine as _;

pub enum ToPage {
    Write(Vec<u8>),
    Focus,
    PasteAccepted { bytes: usize },
    PasteRefused(Refusal),
}

impl ToPage {
    pub fn script(&self) -> String {
        match self {
            ToPage::Write(bytes) => format!("window.ub.write('{}');", base64::engine::general_purpose::STANDARD.encode(bytes)),
            ToPage::Focus => "window.ub && window.ub.focus();".to_string(),
            ToPage::PasteAccepted { .. } => "window.ub.pasteAccepted();".to_string(),
            ToPage::PasteRefused(refusal) => format!("window.ub.notice({});", Value::from(refusal.message())),
        }
    }
}
```

A session starts holding output for its page. When the page is ready
(`message`), the output held for it is written, and it takes the keyboard
if it is focused. Keystrokes go to the shell, as do resizes and
acknowledgements of the output the page has written. A paste is checked by
the paste guard first: an accepted paste is written to the shell and the
page told so; a refused one is not written, and the page shows why. Shell
output (`output`) is held until the page is ready, and written straight to
the page after that.

```rust
impl Terminal {
    pub fn new(pty: Option<Pty>) -> Terminal {
        Terminal { pty, pending: Some(Vec::new()) }
    }

    pub fn message(&mut self, message: TerminalMessage, focused: bool) -> Vec<ToPage> {
        let pty = self.pty.as_ref();
        match message {
            TerminalMessage::Ready => {
                let held = self.pending.take().filter(|p| !p.is_empty()).map(ToPage::Write);
                return held.into_iter().chain(focused.then_some(ToPage::Focus)).collect();
            }
            TerminalMessage::Input { data } => {
                if let Some(pty) = pty {
                    let _ = pty.write(data.as_bytes());
                }
            }
            TerminalMessage::Resize { cols, rows } => {
                if let Some(pty) = pty {
                    pty.resize(cols, rows);
                }
            }
            TerminalMessage::Ack { bytes } => {
                if let Some(pty) = pty {
                    pty.ack(bytes as usize);
                }
            }
            TerminalMessage::Paste { data } => match check_paste(&data) {
                Ok(()) => {
                    if let Some(pty) = pty {
                        let _ = pty.write(data.as_bytes());
                    }
                    return vec![ToPage::PasteAccepted { bytes: data.len() }];
                }
                Err(refusal) => return vec![ToPage::PasteRefused(refusal)],
            },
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

A terminal entry runs a shell in a pseudo-terminal (D11). This code starts
the shell, carries its output to the browser and the user's input to it, and
closes the terminal when the entry stops. It uses portable-pty to open the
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
use std::sync::mpsc;
use std::sync::{Arc, Condvar, Mutex};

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

`spawn` starts a shell in a new terminal of `cols` by `rows`. `program` is
`None` for the user's default shell, which portable-pty starts as a login
shell, or a program and its arguments, which the tests use (and `main.md`
too, when a test run names a shell in `UB_TEST_SHELL`).

`on_output` receives everything the shell writes while the terminal is open,
in chunks; each chunk counts as in flight until it is acknowledged with
`ack`. `on_exit` is called once, from another thread, when the shell has
ended, with how it ended. Output written just before the end may arrive after
it, since output and the end come from different threads.

Everything that can fail is done before the shell starts, so a failed
`spawn` leaves no shell behind: the reader's and writer's handles are made
first (`open_pty_handles`, at the end of this document), and only then is the
shell started on the terminal's other side. The browser's own handle on that
side is closed straight away. Only the shell and its programs then hold the
terminal open, so it hangs up once they have all closed it. Then the three
threads start.

```rust
impl Pty {
    pub fn spawn(
        program: Option<&[&str]>,
        cols: u16,
        rows: u16,
        on_output: impl Fn(Vec<u8>) + Send + 'static,
        on_exit: impl FnOnce(Ended) + Send + 'static,
    ) -> std::io::Result<Pty> {
        let pair = native_pty_system().openpty(size(cols, rows)).map_err(to_io)?;
        let cmd = shell_command(program);
        let (reader, writer, closing) = open_pty_handles(&*pair.master)?;
        let child = pair.slave.spawn_command(cmd).map_err(to_io)?;
        drop(pair.slave);
        start_waiter(child, on_exit);
        let flow: Flow = Arc::new((Mutex::new((0, false)), Condvar::new()));
        start_reader(reader, flow.clone(), on_output);
        let input = start_writer(writer);
        Ok(Pty { _closing: closing, input, flow, master: pair.master })
    }
}
```

`shell_command` says what to run: the default shell or the given program.
The shell is told it runs in an xterm-compatible terminal with 256 colours
and 24-bit colour, which is what the terminal view (xterm.js) draws, and it
starts in the user's home folder when there is one.

```rust
fn shell_command(program: Option<&[&str]>) -> CommandBuilder {
    let mut cmd = match program {
        None => CommandBuilder::new_default_prog(),
        Some(argv) => {
            let mut c = CommandBuilder::new(argv[0]);
            c.args(&argv[1..]);
            c
        }
    };
    cmd.env("TERM", "xterm-256color");
    cmd.env("COLORTERM", "truecolor");
    if let Some(home) = dirs::home_dir() {
        cmd.cwd(home);
    }
    cmd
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
count can exceed `MAX_IN_FLIGHT` by up to one read.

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
            if state.1 {
                break;
            }
        }
    });
}
```

The writer thread writes each queued piece of input in full, and
`start_writer` returns the queue's sending end, which the `Pty` holds. The
thread stops at the first write that fails, and since every write fails at
once after the terminal closes, input still queued then is dropped. It also
stops when the sending end is dropped.

```rust
fn start_writer(mut writer: PtyHandle) -> mpsc::Sender<Vec<u8>> {
    let (tx, rx) = mpsc::channel::<Vec<u8>>();
    std::thread::spawn(move || {
        for data in rx {
            if writer.write_all(&data).is_err() {
                break;
            }
        }
    });
    tx
}
```

#### Input, size and acknowledgements

`write` queues input for the shell and never blocks. It fails only once the
writer thread has stopped, which happens after a write to the terminal has
failed. `resize` sets the terminal's size when the view's size changes. A
failed resize changes nothing else: the terminal keeps its old size, the
shell keeps running, and the next size change tries again. So there is
nothing for the caller to do about it, and nothing is reported. `ack`
records that the view has drawn `bytes` of output and wakes the reader if
it is paused. The subtraction saturates, so acknowledging more than is in
flight brings the count to zero rather than wrapping it round.

```rust
impl Pty {
    pub fn write(&self, data: &[u8]) -> std::io::Result<()> {
        self.input.send(data.to_vec()).map_err(|_| std::io::Error::other("the shell has ended"))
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

#### Two small helpers

portable-pty reports errors as `anyhow` errors, which `to_io` turns into
`std::io::Error`s carrying the same message.

```rust
fn to_io(e: impl std::fmt::Display) -> std::io::Error {
    std::io::Error::other(e.to_string())
}
```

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

When a shell ends, its terminal entry ends with it (D53), and `main.md`
shows `notice` in the navigation bar. A clean exit gives no notice; any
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

This is the terminal's master side as the reader and writer threads use it.
There is only a Unix version, so each item below is compiled only on Unix
(`#[cfg(unix)]`).

Each thread has its own handle: a duplicate of the master's file
descriptor. portable-pty offers a writer of its own for the master, but that
writer types a newline and the end-of-input character into the terminal when
it is dropped, and closing must type nothing (D53). Using duplicated
descriptors means portable-pty's writer is never made.

Each handle waits on two things at once: its descriptor, and one end of a
socket pair whose other end `PtyClosing` holds. Dropping `PtyClosing` closes
that end, which wakes both threads, and they end and close their handles.
The waiting is done with `filedescriptor::poll`, portable-pty's own: `poll`
on Linux, and `select` on macOS, whose `poll` doesn't support devices such
as a terminal.

The handles read and write the master as a file, and wait on it and on the
socket by their raw descriptors. `Arc` and `MasterPty` are imported above,
with the rest of the pty code.

```rust
#[cfg(unix)]
use std::fs::File;
#[cfg(unix)]
use std::io::{Error, ErrorKind, Read, Write};
#[cfg(unix)]
use std::os::fd::{AsRawFd, BorrowedFd, RawFd};
#[cfg(unix)]
use std::os::unix::net::UnixStream;

#[cfg(unix)]
use filedescriptor::{pollfd, Error as FdError, POLLERR, POLLHUP, POLLIN, POLLOUT};
```

`PtyClosing` is what the `Pty` drops to close both handles. It holds the
socket only so that dropping it closes it; nothing reads the field, hence
the `allow`.

```rust
#[cfg(unix)]
struct PtyClosing(#[allow(dead_code)] UnixStream);
```

A `PtyHandle` is one thread's own descriptor on the master, and a shared
reference to the socket end it watches for the close.

```rust
#[cfg(unix)]
struct PtyHandle {
    file: File,
    closing: Arc<UnixStream>,
}
```

Waiting ends in one of two ways: the master is ready, or the terminal has
been closed. When the master is ready it may also report that it has hung
up, which it does once no program has the terminal open any longer; the
reader and writer each decide what a hangup means for them.

```rust
#[cfg(unix)]
enum PtyReady {
    Master { hung_up: bool },
    Closed,
}
```

`open_pty_handles` makes the two handles on `master`, one for reading and
one for writing, and the `PtyClosing` that closes them.

The descriptor is borrowed, not owned: it belongs to `master`, which stays
open while it is borrowed here, and is only duplicated. Before duplicating,
the descriptor is made non-blocking, so that a thread waits only in `wait`,
where the close can wake it, never in a `read` or `write`. The flag belongs
to the open file the descriptors share, so it applies to the duplicates and
to `master`'s own descriptor alike.

```rust
#[cfg(unix)]
fn open_pty_handles(master: &dyn MasterPty) -> std::io::Result<(PtyHandle, PtyHandle, PtyClosing)> {
    let fd = master.as_raw_fd().ok_or_else(|| Error::other("the terminal has no file descriptor"))?;
    // SAFETY: `fd` is the master's, which stays open while `master` is borrowed.
    let master_fd = unsafe { BorrowedFd::borrow_raw(fd) };
    // SAFETY: fcntl on an open descriptor has no memory-safety requirements.
    unsafe {
        let flags = libc::fcntl(fd, libc::F_GETFL);
        if flags == -1 || libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) == -1 {
            return Err(Error::last_os_error());
        }
    }
    let (closer, closing) = UnixStream::pair()?;
    let closing = Arc::new(closing);
    let handle = || -> std::io::Result<PtyHandle> {
        Ok(PtyHandle { file: File::from(master_fd.try_clone_to_owned()?), closing: closing.clone() })
    };
    Ok((handle()?, handle()?, PtyClosing(closer)))
}
```

`wait` blocks, with no timeout, until the master is ready for `events` or
the terminal is closed. The close is checked first, so a busy shell whose
master is always ready can't hold it off. A wait interrupted by a signal is
retried. An invalid descriptor is an error. If neither is ready, it waits
again.

```rust
#[cfg(unix)]
impl PtyHandle {
    fn wait(&self, events: libc::c_short) -> std::io::Result<PtyReady> {
        loop {
            let pollfd = |fd: RawFd, events| pollfd { fd, events, revents: 0 };
            let mut fds = [pollfd(self.file.as_raw_fd(), events), pollfd(self.closing.as_raw_fd(), POLLIN)];
            if let Err(e) = filedescriptor::poll(&mut fds, None) {
                let e = match e {
                    FdError::Poll(e) | FdError::Io(e) => e,
                    e => Error::other(e),
                };
                if e.kind() == ErrorKind::Interrupted {
                    continue;
                }
                return Err(e);
            }
            if fds[1].revents != 0 {
                return Ok(PtyReady::Closed);
            }
            let got = fds[0].revents;
            if got & libc::POLLNVAL != 0 {
                return Err(Error::other("the terminal's descriptor is invalid"));
            }
            if got != 0 {
                return Ok(PtyReady::Master { hung_up: got & (POLLHUP | POLLERR) != 0 });
            }
        }
    }
}
```

`read` returns output, or `Ok(0)` at end-of-file or once the terminal is
closed, which is what ends the reader thread's loop. Two errors also mean
end-of-file here. The master's read fails with `EIO` once the terminal's
programs have all closed it. And a read that would block on a master that
has hung up means there is nothing left to read; on a master that hasn't,
the wait reported it ready with nothing to read yet, and the read waits
again. A read is never interrupted by a signal: the descriptor is
non-blocking (`open_pty_handles`), so `read` returns at once and never
sleeps where a signal could interrupt it, and there is no `EINTR` to
retry. Only the wait can be interrupted, and it retries itself. `write_all` writes all of `data`, waiting for room as often as it
needs to, and fails once the terminal is closed or has hung up, which is
what stops the writer thread. A write that is interrupted or would block
is retried after the next wait.

```rust
#[cfg(unix)]
impl PtyHandle {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        loop {
            let hung_up = match self.wait(POLLIN)? {
                PtyReady::Closed => return Ok(0),
                PtyReady::Master { hung_up } => hung_up,
            };
            match self.file.read(buf) {
                Ok(n) => return Ok(n),
                Err(e) if e.raw_os_error() == Some(libc::EIO) => return Ok(0),
                Err(e) if e.kind() == ErrorKind::WouldBlock => {
                    if hung_up {
                        return Ok(0);
                    }
                }
                Err(e) => return Err(e),
            }
        }
    }

    fn write_all(&mut self, mut data: &[u8]) -> std::io::Result<()> {
        while !data.is_empty() {
            match self.wait(POLLOUT)? {
                PtyReady::Closed => return Err(Error::other("the terminal is closed")),
                PtyReady::Master { hung_up: true } => return Err(Error::other("the terminal is hung up")),
                PtyReady::Master { hung_up: false } => {}
            }
            match self.file.write(data) {
                Ok(0) => return Err(ErrorKind::WriteZero.into()),
                Ok(n) => data = &data[n..],
                Err(e) if matches!(e.kind(), ErrorKind::Interrupted | ErrorKind::WouldBlock) => {}
                Err(e) => return Err(e),
            }
        }
        Ok(())
    }
}
```
