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
/// start of a URL.
const LOCAL_NETWORK: &[&str] = &[
    r"^[a-z]+://localhost[:/]",
    r"^[a-z]+://[^/:]*\.localhost[:/]",
    r"^[a-z]+://[^/:]*\.local[:/]",
    r"^[a-z]+://127\.",
    r"^[a-z]+://10\.",
    r"^[a-z]+://192\.168\.",
    r"^[a-z]+://169\.254\.",
    r"^[a-z]+://172\.1[6-9]\.",
    r"^[a-z]+://172\.2[0-9]\.",
    r"^[a-z]+://172\.3[01]\.",
    r"^[a-z]+://100\.6[4-9]\.",
    r"^[a-z]+://100\.[7-9][0-9]\.",
    r"^[a-z]+://100\.1[01][0-9]\.",
    r"^[a-z]+://100\.12[0-7]\.",
    r"^[a-z]+://0\.0\.0\.0",
    r"^[a-z]+://\[::1\]",
    r"^[a-z]+://\[f[cd]",
    r"^[a-z]+://\[fe[89ab]",
];

/// Loopback addresses a local app is served from (D20).
const LOOPBACK: &[&str] = &[
    r"^[a-z]+://localhost[:/]",
    r"^[a-z]+://127\.0\.0\.1[:/]",
    r"^[a-z]+://\[::1\][:/]",
];

/// Pages served from loopback, for `if-top-url`.
const LOOPBACK_PAGES: &[&str] = &[
    r"^https?://localhost[:/]",
    r"^https?://127\.0\.0\.1[:/]",
    r"^https?://\[::1\][:/]",
];

/// Resource types a page loads itself. Top-level documents are left to the
/// navigation check; frames are covered separately below.
const SUBRESOURCE_TYPES: &[&str] =
    &["image", "style-sheet", "script", "font", "raw", "svg-document", "media", "popup", "ping", "fetch", "websocket", "other"];

fn block(pattern: &str) -> Vec<Value> {
    vec![
        json!({
            "trigger": { "url-filter": pattern, "resource-type": SUBRESOURCE_TYPES },
            "action": { "type": "block" }
        }),
        json!({
            "trigger": { "url-filter": pattern, "resource-type": ["document"], "load-context": ["child-frame"] },
            "action": { "type": "block" }
        }),
    ]
}

/// The rule list, as JSON text.
pub fn rules_json() -> String {
    let mut rules = Vec::new();
    // Plain HTTP and unencrypted WebSockets.
    rules.extend(block(r"^http:"));
    rules.extend(block(r"^ws:"));
    // The local machine and local network.
    for p in LOCAL_NETWORK {
        rules.extend(block(p));
    }
    // Credentials in URLs, and local files.
    rules.extend(block(r"^[a-z]+://[^/?#]*@"));
    rules.extend(block(r"^file:"));
    // Exception: a local app's own requests back to the local machine. Rules
    // apply in order, so this lifts the blocks above for that case only.
    for p in LOOPBACK {
        rules.push(json!({
            "trigger": { "url-filter": p, "if-top-url": LOOPBACK_PAGES },
            "action": { "type": "ignore-previous-rules" }
        }));
    }
    // Credentials stay refused even for local apps.
    rules.extend(block(r"^[a-z]+://[^/?#]*@"));
    serde_json::to_string(&rules).expect("rules serialize")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rules_are_valid_json_with_triggers_and_actions() {
        let v: Vec<Value> = serde_json::from_str(&rules_json()).unwrap();
        assert!(v.len() > 20);
        for r in &v {
            assert!(r["trigger"]["url-filter"].is_string());
            assert!(r["action"]["type"].is_string());
        }
    }

    #[test]
    fn no_pattern_uses_alternation() {
        for p in LOCAL_NETWORK.iter().chain(LOOPBACK).chain(LOOPBACK_PAGES) {
            assert!(!p.contains('|'), "{p}");
        }
    }

    #[test]
    fn exception_comes_after_the_blocks_it_lifts() {
        let v: Vec<Value> = serde_json::from_str(&rules_json()).unwrap();
        let first_ignore = v.iter().position(|r| r["action"]["type"] == "ignore-previous-rules").unwrap();
        let last_http_block = v.iter().rposition(|r| r["trigger"]["url-filter"] == "^http:").unwrap();
        assert!(first_ignore > last_http_block);
        assert_eq!(v.last().unwrap()["action"]["type"], "block");
    }
}
