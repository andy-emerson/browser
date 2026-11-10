# Content rules: tests

These tests check that the rules in `content_rules.md` block exactly what
the local-network guard refuses (D20, D60), and that the rule list keeps the
shape WebKit needs. They are the body of the `tests` module inside
`content_rules`, so `super::*` is that module. The `regex` crate is a
dev-dependency, used to run the rules' patterns.

```rust
use super::*;
use crate::policy::is_local_network;
use regex::RegexBuilder;
```

## A model of WebKit

The tests can't run WebKit, so they apply the rules with a small model of
how WebKit does. `matches` runs one of the rules' patterns, ignoring case
as WebKit does by default.

```rust
fn matches(pattern: &str, url: &str) -> bool {
    RegexBuilder::new(pattern).case_insensitive(true).build().unwrap().is_match(url)
}
```

`blocked` decides whether an image that the page `top` loads from `target`
is blocked. It goes through the rules in order, as WebKit does, skipping
those whose resource types don't include images, whose URL filter doesn't
match, or whose `if-top-url` patterns don't match the top page. A `block`
sets the result and an `ignore-previous-rules` clears it. Images stand for
every subresource type, which the same patterns cover.

```rust
fn blocked(target: &str, top: &str) -> bool {
    let mut blocked = false;
    for rule in rules() {
        let t = &rule["trigger"];
        let types: Vec<&str> = t["resource-type"].as_array().map_or(vec![], |a| a.iter().filter_map(|v| v.as_str()).collect());
        if !types.is_empty() && !types.contains(&"image") {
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

## What the guard refuses

`guard_refuses` is the guard as D20 states it, in Rust: a request is
refused when its host is on the local machine or the local network and the
top page is not a local app, that is, not an `http:` or `https:` page on a
local host. A `file:`, `data:` or `about:` page counts as public.

```rust
fn host_is_local(url: &url::Url) -> bool {
    url.host().map_or(false, |h| is_local_network(&h))
}

fn guard_refuses(target: &url::Url, top: &url::Url) -> bool {
    let local_app = matches!(top.scheme(), "http" | "https") && host_is_local(top);
    host_is_local(target) && !local_app
}
```

## Agreement over a wide grid

Every target is loaded from every top page. The tops are public pages, a
file page and a blank one, and local apps on loopback, on the LAN and on
local names. The targets cover each scheme a subresource uses, loopback in
every form, each local range and suffix in odd case and with trailing dots,
IPv6 in every local range and in short and mapped forms, numeric IPv4 forms
the parser rewrites, names and addresses that only begin like local ones,
and credentials before public and local hosts.

WebKit hands the rules a URL in its standard form, so the model matches the
rules against the parsed URL's text (`[::ffff:127.0.0.1]` becomes
`[::ffff:7f00:1]`, `127.1` becomes `127.0.0.1`).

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
            if want != blocked(t.as_str(), top_url.as_str()) {
                mismatches.push(format!("{} from {top}: guard refuses={want}, rules block={}", t.as_str(), !want));
            }
        }
    }
    assert!(refused > 100 && allowed > 100, "the grid is lopsided: {refused} refused, {allowed} allowed");
    assert!(mismatches.is_empty(), "rules and guard disagree in {} pairs:\n{}", mismatches.len(), mismatches.join("\n"));
}
```

The first assertion is the control: the grid holds many requests of each
answer, so it can't pass by refusing everything or nothing. The second
fails on any pair where the rules block what the guard allows (a local app
cut off from its network, or a public site blocked), or let through what it
refuses.

## Frames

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

## The shape of the list

The JSON text handed to WebKit parses back to exactly the rule list. No
pattern uses alternation or counted repeats, which WebKit's rule regexes
don't support. The local-app exception comes last, so it lifts every block
before it. This fails if the list stops being valid for WebKit in these
ways, or the exception moves before a block it should lift.

```rust
#[test]
fn the_json_handed_to_webkit_is_the_rule_list() {
    let parsed: Value = serde_json::from_str(&rules_json()).expect("rules_json is JSON");
    assert_eq!(parsed, Value::Array(rules()));
}

#[test]
fn no_pattern_uses_alternation_or_counted_repeats() {
    for p in local_hosts() {
        assert!(!p.contains('|') && !p.contains('{'), "{p}");
    }
}

#[test]
fn the_local_app_exception_comes_last() {
    let v = rules();
    let last = v.last().unwrap();
    assert_eq!(last["action"]["type"], "ignore-previous-rules");
    assert!(last["trigger"]["if-top-url"].as_array().is_some_and(|a| !a.is_empty()));
    assert!(v[..v.len() - 1].iter().all(|r| r["action"]["type"] == "block"));
}
```
