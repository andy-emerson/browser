# Content rules: tests

These tests check that the rules in `content_rules.md` agree with
`policy::classify` for subresources, and that the rule list keeps the shape
WebKit needs. They are the body of the `tests` module inside
`content_rules`, so `super::*` is that module. The `regex` crate is a
dev-dependency, used to run the rules' patterns.

```rust
use super::*;
use crate::policy::{classify, Decision, Kind};
use regex::RegexBuilder;
```

## A model of WebKit

The agreement test can't run WebKit, so it applies the rules with a small
model of how WebKit does. `host` is the comparison the model uses for
first- and third-party: the lowercased host without a trailing dot, or the
empty string for a URL with no host.

```rust
fn host(url: &str) -> String {
    url::Url::parse(url)
        .ok()
        .and_then(|u| u.host_str().map(|h| h.trim_end_matches('.').to_ascii_lowercase()))
        .unwrap_or_default()
}
```

`blocked` decides whether an image that the page `top` loads from `target`
is blocked. It goes through the rules in order, as WebKit does, skipping
those whose resource types don't include images, whose URL filter doesn't
match (case-insensitively), whose `load-type: third-party` doesn't apply
because target and top share a host, or whose `if-top-url` doesn't match the
top page. A `block` sets the result and an `ignore-previous-rules` clears it.
Only images are modelled; every other subresource type gets the same rules.

```rust
fn blocked(target: &str, top: &str) -> bool {
    let mut blocked = false;
    for rule in rules() {
        let t = &rule["trigger"];
        let types: Vec<&str> = t["resource-type"].as_array().map_or(vec![], |a| a.iter().filter_map(|v| v.as_str()).collect());
        if !types.is_empty() && !types.contains(&"image") {
            continue;
        }
        let re = RegexBuilder::new(t["url-filter"].as_str().unwrap()).case_insensitive(true).build().unwrap();
        if !re.is_match(target) {
            continue;
        }
        if t["load-type"] == json!(["third-party"]) && host(target) == host(top) {
            continue;
        }
        if let Some(tops) = t["if-top-url"].as_array() {
            let any = tops.iter().any(|p| RegexBuilder::new(p.as_str().unwrap()).case_insensitive(true).build().unwrap().is_match(top));
            if !any {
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

## Agreement with the policy

Every target is loaded from every top page: a public page, two local apps, a
LAN device's page and a `.local` device's page. The targets cover each
scheme the rules handle, each loopback form, each local range and suffix,
names that only look local, credentials and `file:`. For each pair, the
rules must block exactly when `classify` refuses; all disagreements are
collected and reported together.

```rust
#[test]
fn rules_agree_with_the_policy_for_subresources() {
    let tops = [
        "https://public.example/page",
        "http://localhost:5173/",
        "http://127.0.0.1:8000/",
        "https://192.168.1.1/",
        "https://printer.local/",
    ];
    let targets = [
        "https://cdn.example/x.png",
        "http://cdn.example/x.png",
        "ws://cdn.example/s",
        "wss://cdn.example/s",
        "http://localhost:5173/a.js",
        "ws://localhost:5173/hmr",
        "http://127.0.0.1:8000/x",
        "https://localhost:8443/x",
        "https://LOCALHOST:8443/x",
        "https://localhost.:8443/x",
        "https://[::1]:8443/x",
        "https://[::ffff:7f00:1]:8443/x",
        "https://[::ffff:c0a8:101]/x",
        "https://[::]:8443/x",
        "https://[fd00::1]/x",
        "https://[fe80::1]/x",
        "https://192.168.1.1/style.css",
        "https://192.168.1.2/x",
        "https://10.0.0.5/x",
        "https://172.16.0.1/x",
        "https://172.32.0.1/x",
        "https://100.64.0.1/x",
        "https://169.254.1.1/x",
        "https://0.0.0.0:8080/x",
        "https://printer.local/x",
        "https://printer.local./x",
        "https://foo.localhost/x",
        "https://router/x",
        "https://nas.lan/x",
        "https://db.internal/x",
        "https://box.home.arpa/x",
        "https://127.example.com/x",
        "https://10.cdn.example/x",
        "https://user:pw@cdn.example/x",
        "https://user@localhost:8443/x",
        "file:///etc/passwd",
    ];
    let mut mismatches = Vec::new();
    for top in tops {
        for target in targets {
            let policy_refuses = classify(target, Kind::Subresource, Some(top)) != Decision::Allow;
            if policy_refuses != blocked(target, top) {
                mismatches.push(format!("{target} from {top}: policy refuses={policy_refuses}, rules block={}", !policy_refuses));
            }
        }
    }
    assert!(mismatches.is_empty(), "rules and policy disagree:\n{}", mismatches.join("\n"));
}
```

## The shape of the list

The JSON text handed to WebKit parses back to exactly the rule list, and the
list is not trivially short. No pattern uses alternation, which WebKit's
rule regexes don't support. The credentials rule is a block and comes last, so no
`ignore-previous-rules` can lift it.

```rust
#[test]
fn the_json_handed_to_webkit_is_the_rule_list() {
    let parsed: Value = serde_json::from_str(&rules_json()).expect("rules_json is JSON");
    assert_eq!(parsed, Value::Array(rules()));
    assert!(parsed.as_array().unwrap().len() > 10);
}

#[test]
fn no_pattern_uses_alternation() {
    for p in LOCAL_NETWORK.iter().chain(LOOPBACK).chain(LOOPBACK_PAGES) {
        assert!(!p.contains('|'), "{p}");
    }
}

#[test]
fn credentials_rule_comes_last() {
    let v = rules();
    assert_eq!(v.last().unwrap()["action"]["type"], "block");
    assert!(v.last().unwrap()["trigger"]["url-filter"].as_str().unwrap().contains('@'));
}
```

## Never looser than the policy

The rules may block more than the policy refuses, but never less: a
subresource the policy refuses must be blocked. The grid here is wider than
the agreement test's: IPv6 in every local range and in short and mapped
forms, numeric IPv4 forms the parser rewrites, local names in odd case and
with trailing dots, credentials, and the schemes the policy refuses as
subresources (`javascript:`, `ftp:`, `file:`, `about:` pages other than
blank and srcdoc, `mailto:`, `tel:`, app schemes), with `data:` and `blob:`,
which it allows, alongside.

WebKit hands the rules a URL in its standard form, so the model matches the
rules against the parsed URL's text (`[::ffff:127.0.0.1]` becomes
`[::ffff:7f00:1]`, `127.1` becomes `127.0.0.1`). A target that doesn't parse
can't be loaded at all, so the grid has none.

`subresource_grid` lists every (target, top) pair with the policy's answer
and the rules'. Its first check is a control: the grid really holds
refusals of each kind (so a grid of allowed URLs can't pass vacuously), and
the model blocks some of them.

```rust
const WIDE_TOPS: &[&str] = &[
    "https://public.example/page",
    "https://other.public.example/",
    "http://localhost:5173/",
    "http://127.0.0.1:8000/",
    "http://[::1]:3000/",
    "https://192.168.1.1/",
    "https://printer.local/",
];

const WIDE_TARGETS: &[&str] = &[
    // Public, and plain HTTP or WebSocket to public hosts.
    "https://cdn.example/x.png",
    "wss://cdn.example/s",
    "http://cdn.example/x.png",
    "ws://cdn.example/s",
    // Loopback, in every form.
    "https://localhost/x",
    "https://LocalHost.:8443/x",
    "http://localhost:5173/a.js",
    "ws://localhost:5173/hmr",
    "https://127.0.0.1/x",
    "http://127.0.0.1:8000/x",
    "https://127.1/x",
    "https://2130706433/x",
    "https://0x7f.0.0.1/x",
    "https://127.0.0.2/x",
    "http://127.0.0.2/x",
    "https://[::1]/x",
    "http://[::1]:3000/x",
    "ws://[::1]:3000/x",
    "https://[0:0:0:0:0:0:0:1]/x",
    "https://[::ffff:127.0.0.1]/x",
    "http://[::ffff:127.0.0.1]/x",
    "https://[::ffff:7f00:1]/x",
    // Local IPv6.
    "https://[::]/x",
    "https://[fc00::1]/x",
    "https://[fd12:3456::1]/x",
    "https://[fe80::1]/x",
    "https://[febf::1]/x",
    "https://[::ffff:192.168.1.1]/x",
    "https://[::ffff:a00:1]/x",
    // Public IPv6 that only look local to a text pattern.
    "https://[fc::1]/x",
    "https://[fe8::1]/x",
    "https://[::ffff:808:808]/x",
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
    "https://ROUTER/x",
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
    // Credentials.
    "https://user:pw@cdn.example/x",
    "https://user@cdn.example/x",
    "https://user@localhost/x",
    "ftp://user:pw@cdn.example/x",
    // Other schemes.
    "file:///etc/passwd",
    "FILE:///etc/passwd",
    "file://localhost/etc/passwd",
    "javascript:alert(1)",
    "JavaScript:alert(1)",
    "ftp://cdn.example/f",
    "ftp://localhost/f",
    "ftp://192.168.1.1/f",
    "about:config",
    "about:blank",
    "about:srcdoc",
    "mailto:someone@example.com",
    "tel:+15550100",
    "sms:+15550100",
    "chrome://settings/",
    "gopher://cdn.example/x",
    "view-source:https://cdn.example/",
    "steam://run/1",
    "data:image/png;base64,AAAA",
    "blob:https://public.example/0f0e",
];

struct Pair {
    target: &'static str,
    top: &'static str,
    refused: Decision,
    blocked: bool,
}

fn subresource_grid() -> Vec<Pair> {
    let mut grid = Vec::new();
    for &top in WIDE_TOPS {
        for &target in WIDE_TARGETS {
            let standard = url::Url::parse(target).unwrap_or_else(|e| panic!("grid target {target} doesn't parse: {e}"));
            grid.push(Pair {
                target,
                top,
                refused: classify(target, Kind::Subresource, Some(top)),
                blocked: blocked(standard.as_str(), top),
            });
        }
    }
    grid
}

#[test]
fn the_wide_grid_holds_every_kind_of_refusal() {
    use crate::policy::Reason::*;
    let grid = subresource_grid();
    for reason in [Credentials, File, DataOrJavascript, OtherScheme, PlainHttp, LocalFromPublic] {
        assert!(
            grid.iter().any(|p| p.refused == Decision::Refuse(reason)),
            "the grid has no subresource the policy refuses for {reason:?}"
        );
    }
    assert!(grid.iter().any(|p| p.refused == Decision::Allow), "the grid has nothing the policy allows");
    assert!(grid.iter().any(|p| p.blocked), "the model blocks nothing");
    assert!(grid.iter().any(|p| !p.blocked), "the model blocks everything");
}

#[test]
fn the_rules_block_every_subresource_the_policy_refuses() {
    let looser: Vec<String> = subresource_grid()
        .iter()
        .filter(|p| p.refused != Decision::Allow && !p.blocked)
        .map(|p| format!("{} from {}: policy {:?}, rules allow", p.target, p.top, p.refused))
        .collect();
    assert!(looser.is_empty(), "the rules are looser than the policy for {} pairs:\n{}", looser.len(), looser.join("\n"));
}
```

## Where the rules are stricter

The rules' text patterns block some addresses the policy allows; the
module's prose names them: an IPv4-mapped address whose IPv4 address is
public, and short IPv6 forms such as `[fc::1]` that begin with the text of
a local range but are outside it. They are blocked from every top page,
local apps included. This is that list, pinned exactly for the wide grid
above: every pair the rules block that the policy allows. A change to
the rules or to the policy that adds or removes one fails here, and the
list is then updated on purpose.

```rust
const KNOWN_OVER_BLOCKS: &[(&str, &str)] = &[
    // [fc::1] is 00fc::1, outside fc00::/7; the pattern [fc matches its text.
    ("https://[fc::1]/x", "https://public.example/page"),
    ("https://[fc::1]/x", "https://other.public.example/"),
    ("https://[fc::1]/x", "http://localhost:5173/"),
    ("https://[fc::1]/x", "http://127.0.0.1:8000/"),
    ("https://[fc::1]/x", "http://[::1]:3000/"),
    ("https://[fc::1]/x", "https://192.168.1.1/"),
    ("https://[fc::1]/x", "https://printer.local/"),
    // [fe8::1] is 0fe8::1, outside fe80::/10; the pattern [fe8 matches its text.
    ("https://[fe8::1]/x", "https://public.example/page"),
    ("https://[fe8::1]/x", "https://other.public.example/"),
    ("https://[fe8::1]/x", "http://localhost:5173/"),
    ("https://[fe8::1]/x", "http://127.0.0.1:8000/"),
    ("https://[fe8::1]/x", "http://[::1]:3000/"),
    ("https://[fe8::1]/x", "https://192.168.1.1/"),
    ("https://[fe8::1]/x", "https://printer.local/"),
    // IPv4-mapped 8.8.8.8, a public address; the pattern [::ffff: matches every mapped address.
    ("https://[::ffff:808:808]/x", "https://public.example/page"),
    ("https://[::ffff:808:808]/x", "https://other.public.example/"),
    ("https://[::ffff:808:808]/x", "http://localhost:5173/"),
    ("https://[::ffff:808:808]/x", "http://127.0.0.1:8000/"),
    ("https://[::ffff:808:808]/x", "http://[::1]:3000/"),
    ("https://[::ffff:808:808]/x", "https://192.168.1.1/"),
    ("https://[::ffff:808:808]/x", "https://printer.local/"),
];

#[test]
fn the_rules_over_block_exactly_the_known_cases() {
    let mut found: Vec<(&str, &str)> = subresource_grid()
        .iter()
        .filter(|p| p.refused == Decision::Allow && p.blocked)
        .map(|p| (p.target, p.top))
        .collect();
    found.sort();
    let mut want = KNOWN_OVER_BLOCKS.to_vec();
    want.sort();
    let added: Vec<_> = found.iter().filter(|f| !want.contains(f)).collect();
    let gone: Vec<_> = want.iter().filter(|w| !found.contains(w)).collect();
    assert!(
        added.is_empty() && gone.is_empty(),
        "the over-blocks changed.\nnew: {added:#?}\nno longer over-blocked: {gone:#?}"
    );
}
```
