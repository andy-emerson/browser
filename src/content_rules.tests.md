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
