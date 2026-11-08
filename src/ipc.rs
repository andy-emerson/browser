//! Messages between the trusted chrome view and Rust.
//!
//! Every message from a trusted view is parsed into a closed set before Rust
//! acts on it (WHY.md D7). Anything unknown, malformed or oversized is dropped.
//! Content views have no bridge at all, so nothing here is reachable from a
//! website.

use serde::{Deserialize, Serialize};

/// Largest message accepted from the chrome view, in bytes.
pub const MAX_MESSAGE_BYTES: usize = 16 * 1024;
/// Largest URL accepted in a navigate message, in bytes.
pub const MAX_URL_BYTES: usize = 8 * 1024;

/// Everything the chrome view may ask Rust to do.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum ChromeMessage {
    /// The chrome view has loaded and wants the current state.
    Ready,
    Back,
    Forward,
    Reload,
    Stop,
    /// Navigate the content view to what the user typed.
    Navigate { input: String },
}

/// Parses a raw message, or returns `None` if it must be dropped.
pub fn parse(raw: &str) -> Option<ChromeMessage> {
    if raw.len() > MAX_MESSAGE_BYTES {
        return None;
    }
    // serde's `deny_unknown_fields` doesn't cover payload-less variants of a
    // tagged enum, so the field set is checked explicitly.
    let value: serde_json::Value = serde_json::from_str(raw).ok()?;
    let object = value.as_object()?;
    let allowed: &[&str] = match object.get("type")?.as_str()? {
        "navigate" => &["type", "input"],
        _ => &["type"],
    };
    if object.keys().any(|k| !allowed.contains(&k.as_str())) {
        return None;
    }
    let message: ChromeMessage = serde_json::from_value(value).ok()?;
    if let ChromeMessage::Navigate { input } = &message {
        if input.len() > MAX_URL_BYTES || input.trim().is_empty() {
            return None;
        }
    }
    Some(message)
}

/// State Rust pushes to the chrome view. The chrome view only displays it.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ChromeState {
    /// The engine-reported URL, in full.
    pub url: String,
    /// The URL split for display (WHY.md D35).
    pub before: String,
    pub domain: String,
    pub after: String,
    pub loading: bool,
    pub can_go_back: bool,
    pub can_go_forward: bool,
    /// A short notice, such as a refused navigation, or empty.
    pub notice: String,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_each_known_message() {
        assert_eq!(parse(r#"{"type":"ready"}"#), Some(ChromeMessage::Ready));
        assert_eq!(parse(r#"{"type":"back"}"#), Some(ChromeMessage::Back));
        assert_eq!(parse(r#"{"type":"forward"}"#), Some(ChromeMessage::Forward));
        assert_eq!(parse(r#"{"type":"reload"}"#), Some(ChromeMessage::Reload));
        assert_eq!(parse(r#"{"type":"stop"}"#), Some(ChromeMessage::Stop));
        assert_eq!(
            parse(r#"{"type":"navigate","input":"example.com"}"#),
            Some(ChromeMessage::Navigate { input: "example.com".into() })
        );
    }

    #[test]
    fn drops_malformed_json() {
        for raw in ["", "{", "null", "[]", "\"back\"", "{\"type\":", "{type:'back'}"] {
            assert_eq!(parse(raw), None, "{raw}");
        }
    }

    #[test]
    fn drops_unknown_types_and_fields() {
        assert_eq!(parse(r#"{"type":"run-shell","cmd":"rm -rf /"}"#), None);
        assert_eq!(parse(r#"{"type":"back","extra":1}"#), None);
        assert_eq!(parse(r#"{"type":"navigate","input":"a","target":"x"}"#), None);
        assert_eq!(parse(r#"{"kind":"back"}"#), None);
    }

    #[test]
    fn drops_wrong_types() {
        assert_eq!(parse(r#"{"type":"navigate","input":42}"#), None);
        assert_eq!(parse(r#"{"type":"navigate"}"#), None);
        assert_eq!(parse(r#"{"type":"navigate","input":"   "}"#), None);
    }

    #[test]
    fn drops_oversized_input() {
        let long_url = format!(r#"{{"type":"navigate","input":"{}"}}"#, "a".repeat(MAX_URL_BYTES + 1));
        assert_eq!(parse(&long_url), None);
        // Valid apart from its size: only the size check can drop it.
        let huge = format!(r#"{{"type":"back"}}{}"#, " ".repeat(MAX_MESSAGE_BYTES));
        assert_eq!(serde_json::from_str::<serde_json::Value>(&huge).is_ok(), true);
        assert_eq!(parse(&huge), None);
    }
}
