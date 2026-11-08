//! WebKit content-blocking rules that enforce the request policy (WHY.md
//! D20) for everything a page loads: images, scripts, fetches, WebSockets
//! and frames. Top-level navigations are checked by `policy::classify`
//! instead.
//!
//! The same JSON format is compiled by WebKitGTK's user content filters on
//! Linux and by `WKContentRuleListStore` on macOS. WebKit's rule regexes have
//! no alternation (`|`), so each pattern is its own rule.

use serde_json::{json, Value};

/// Local-machine and local-network host patterns, each matching from the
/// start of a URL. Numeric patterns end at the port or path, so names like
/// `127.example.com` don't match. Mirrors `policy::is_local_network`.
const LOCAL_NETWORK: &[&str] = &[
    r"^[a-z]+://localhost\.?[:/]",
    r"^[a-z]+://[^/:@]*\.localhost\.?[:/]",
    r"^[a-z]+://[^/:@]*\.local\.?[:/]",
    r"^[a-z]+://[^/:@]*\.internal\.?[:/]",
    r"^[a-z]+://[^/:@]*\.lan\.?[:/]",
    r"^[a-z]+://[^/:@]*\.home\.arpa\.?[:/]",
    // Single-label (intranet) names: no dot in the host.
    r"^[a-z]+://[^./:@\[]+\.?[:/]",
    r"^[a-z]+://127\.[0-9.]*[:/]",
    r"^[a-z]+://10\.[0-9.]*[:/]",
    r"^[a-z]+://192\.168\.[0-9.]*[:/]",
    r"^[a-z]+://169\.254\.[0-9.]*[:/]",
    r"^[a-z]+://172\.1[6-9]\.[0-9.]*[:/]",
    r"^[a-z]+://172\.2[0-9]\.[0-9.]*[:/]",
    r"^[a-z]+://172\.3[01]\.[0-9.]*[:/]",
    r"^[a-z]+://100\.6[4-9]\.[0-9.]*[:/]",
    r"^[a-z]+://100\.[7-9][0-9]\.[0-9.]*[:/]",
    r"^[a-z]+://100\.1[01][0-9]\.[0-9.]*[:/]",
    r"^[a-z]+://100\.12[0-7]\.[0-9.]*[:/]",
    r"^[a-z]+://0\.0\.0\.0[:/]",
    r"^[a-z]+://\[::1\]",
    r"^[a-z]+://\[::\]",
    r"^[a-z]+://\[::ffff:",
    r"^[a-z]+://\[f[cd]",
    r"^[a-z]+://\[fe[89ab]",
];

/// Loopback addresses a local app is served from (D20).
const LOOPBACK: &[&str] = &[
    r"^[a-z]+://localhost\.?[:/]",
    r"^[a-z]+://127\.0\.0\.1[:/]",
    r"^[a-z]+://\[::1\][:/]",
    r"^[a-z]+://\[::ffff:7f00:1\][:/]",
];

/// Pages served from loopback, for `if-top-url`.
const LOOPBACK_PAGES: &[&str] = &[
    r"^https?://localhost\.?[:/]",
    r"^https?://127\.0\.0\.1[:/]",
    r"^https?://\[::1\][:/]",
    r"^https?://\[::ffff:7f00:1\][:/]",
];

/// Resource types a page loads itself. Top-level documents are left to the
/// navigation check; frames are covered separately below.
const SUBRESOURCE_TYPES: &[&str] = &[
    "image", "style-sheet", "script", "font", "raw", "svg-document", "media", "popup", "ping", "fetch",
    "websocket", "other", "csp-report",
];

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

/// The rule list, as JSON text.
pub fn rules_json() -> String {
    serde_json::to_string(&rules()).expect("rules serialize")
}

fn rules() -> Vec<Value> {
    let mut rules = Vec::new();
    // Plain HTTP and unencrypted WebSockets.
    rules.extend(block(r"^http:", false));
    rules.extend(block(r"^ws:", false));
    // The local machine and local network, except a page's own host (a
    // device's page loading its own files).
    for p in LOCAL_NETWORK {
        rules.extend(block(p, true));
    }
    rules.extend(block(r"^file:", false));
    // Exception: a local app's own requests back to the local machine. Rules
    // apply in order, so this lifts the blocks above for that case only.
    for p in LOOPBACK {
        rules.push(json!({
            "trigger": { "url-filter": p, "if-top-url": LOOPBACK_PAGES },
            "action": { "type": "ignore-previous-rules" }
        }));
    }
    // Credentials in URLs are refused everywhere, so this comes last.
    rules.extend(block(r"^[a-z]+://[^/?#]*@", false));
    rules
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::policy::{classify, Decision, Kind};
    use regex::RegexBuilder;

    fn host(url: &str) -> String {
        url::Url::parse(url)
            .ok()
            .and_then(|u| u.host_str().map(|h| h.trim_end_matches('.').to_ascii_lowercase()))
            .unwrap_or_default()
    }

    /// Applies the rules the way WebKit does, for an image a page loads:
    /// in order, case-insensitive, `ignore-previous-rules` undoing earlier
    /// blocks, `load-type: third-party` meaning a different host from the
    /// top page, and `if-top-url` restricting by the top page.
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
}
