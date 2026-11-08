//! Messages between the trusted chrome view and Rust.
//!
//! Every message from a trusted view is parsed into a closed set before Rust
//! acts on it (WHY.md D7). Anything unknown, malformed or oversized is dropped.
//! Content views have no bridge at all, so nothing here is reachable from a
//! website.

use serde::{Deserialize, Serialize};

/// Largest message accepted from the chrome view, in bytes.
pub const MAX_MESSAGE_BYTES: usize = 16 * 1024;
/// Largest URL accepted in a navigate message, in bytes: the longest an
/// entry keeps.
pub const MAX_URL_BYTES: usize = crate::entries::MAX_URL;

/// Largest typed text accepted from the terminal view, in bytes.
pub const MAX_TERMINAL_INPUT_BYTES: usize = 64 * 1024;
/// Largest pasted text accepted from the terminal view, in bytes. The
/// terminal page is given it (`views::build_terminal`).
pub const MAX_PASTE_BYTES: usize = 1024 * 1024;

/// Everything the navigation bar may ask Rust to do.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum ChromeMessage {
    /// The chrome view has loaded and wants the current state.
    #[serde(deserialize_with = "no_fields")]
    Ready,
    #[serde(deserialize_with = "no_fields")]
    Back,
    #[serde(deserialize_with = "no_fields")]
    Forward,
    #[serde(deserialize_with = "no_fields")]
    Reload,
    #[serde(deserialize_with = "no_fields")]
    Stop,
    /// Open or close the menu pane.
    #[serde(deserialize_with = "no_fields")]
    TogglePane,
    /// Navigate to what the user typed.
    Navigate { input: String },
}

/// Everything the menu pane may ask Rust to do. Entry ids are checked
/// against the navigator by the receiver.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum PaneMessage {
    #[serde(deserialize_with = "no_fields")]
    Ready,
    Show { id: String },
    #[serde(deserialize_with = "no_fields")]
    NewPage,
    #[serde(deserialize_with = "no_fields")]
    NewTerminal,
    Close { id: String },
    Delete { id: String },
}

/// Everything a terminal view may ask Rust to do.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum TerminalMessage {
    #[serde(deserialize_with = "no_fields")]
    Ready,
    /// Keystrokes.
    Input { data: String },
    Resize { cols: u16, rows: u16 },
    /// Text the user pasted, to be checked before it reaches the shell.
    Paste { data: String },
    /// The view has drawn this many bytes of output.
    Ack { bytes: u32 },
}

/// Reads a payload-less message: anything besides `type` drops it. serde's
/// `deny_unknown_fields` covers only variants with fields, so payload-less
/// variants are read through this.
fn no_fields<'de, D: serde::Deserializer<'de>>(d: D) -> Result<(), D::Error> {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct NoFields {}
    NoFields::deserialize(d).map(|_| ())
}

/// Parses a message no larger than `max` bytes, or `None` to drop it.
///
/// A message must be a JSON object with a string `type`. serde's internally
/// tagged enums also accept other shapes, such as the array `["ready"]`, so
/// the shape is checked before the message is read into `T`.
fn parse_within<T: serde::de::DeserializeOwned>(raw: &str, max: usize) -> Option<T> {
    if raw.len() > max {
        return None;
    }
    let value: serde_json::Value = serde_json::from_str(raw).ok()?;
    if !value.get("type").is_some_and(serde_json::Value::is_string) {
        return None;
    }
    // Read from the text, not the value, so that what serde rejects in the
    // text (such as a repeated key) is still rejected.
    serde_json::from_str(raw).ok()
}

/// Parses a message from the navigation bar, or `None` to drop it.
pub fn parse(raw: &str) -> Option<ChromeMessage> {
    let message: ChromeMessage = parse_within(raw, MAX_MESSAGE_BYTES)?;
    if let ChromeMessage::Navigate { input } = &message {
        if input.len() > MAX_URL_BYTES || input.trim().is_empty() {
            return None;
        }
    }
    Some(message)
}

/// Parses a message from the menu pane, or `None` to drop it.
pub fn parse_pane(raw: &str) -> Option<PaneMessage> {
    let message: PaneMessage = parse_within(raw, MAX_MESSAGE_BYTES)?;
    match &message {
        PaneMessage::Show { id } | PaneMessage::Close { id } | PaneMessage::Delete { id } if !crate::entries::valid_id(id) => None,
        _ => Some(message),
    }
}

/// Parses a message from a terminal view, or `None` to drop it.
pub fn parse_terminal(raw: &str) -> Option<TerminalMessage> {
    // JSON escapes can take six bytes for one.
    let message: TerminalMessage = parse_within(raw, 6 * MAX_PASTE_BYTES + 1024)?;
    match &message {
        TerminalMessage::Input { data } if data.len() > MAX_TERMINAL_INPUT_BYTES => None,
        TerminalMessage::Paste { data } if data.len() > MAX_PASTE_BYTES => None,
        TerminalMessage::Ack { bytes } if *bytes as usize > MAX_PASTE_BYTES => None,
        TerminalMessage::Resize { cols, rows } if *cols == 0 || *rows == 0 || *cols > 1000 || *rows > 500 => None,
        _ => Some(message),
    }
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
    pub pane_open: bool,
    /// A terminal is shown: there is no page address.
    pub terminal: bool,
    /// An empty new page is shown: the address field asks for an address.
    pub empty_page: bool,
    /// No entry is shown (D53, provisional): the address field asks for an
    /// address, with a hint.
    pub nothing_shown: bool,
}

/// One navigator entry, as the menu pane displays it.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneEntry {
    pub id: String,
    pub title: String,
    /// The page's host, or "Terminal".
    pub detail: String,
    pub folder: String,
    pub open: bool,
    pub shown: bool,
}

/// State Rust pushes to the menu pane.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneState {
    pub entries: Vec<PaneEntry>,
    pub notice: String,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pane_messages_are_a_closed_set() {
        assert_eq!(parse_pane(r#"{"type":"show","id":"e3"}"#), Some(PaneMessage::Show { id: "e3".into() }));
        assert_eq!(parse_pane(r#"{"type":"new-terminal"}"#), Some(PaneMessage::NewTerminal));
        assert_eq!(parse_pane(r#"{"type":"show","id":"../etc"}"#), None);
        assert_eq!(parse_pane(r#"{"type":"show"}"#), None);
        assert_eq!(parse_pane(r#"{"type":"new-page","url":"x"}"#), None);
        assert_eq!(parse_pane(r#"{"type":"navigate","input":"x"}"#), None);
        assert_eq!(parse(r#"{"type":"show","id":"e1"}"#), None, "the bar can't send pane messages");
    }

    #[test]
    fn terminal_messages_are_a_closed_set_with_limits() {
        assert_eq!(parse_terminal(r#"{"type":"input","data":"ls\r"}"#), Some(TerminalMessage::Input { data: "ls\r".into() }));
        assert_eq!(parse_terminal(r#"{"type":"resize","cols":80,"rows":24}"#), Some(TerminalMessage::Resize { cols: 80, rows: 24 }));
        assert_eq!(parse_terminal(r#"{"type":"resize","cols":0,"rows":24}"#), None);
        assert_eq!(parse_terminal(r#"{"type":"resize","cols":-1,"rows":24}"#), None);
        assert_eq!(parse_terminal(r#"{"type":"resize","cols":80,"rows":99999}"#), None);
        assert_eq!(parse_terminal(r#"{"type":"input","data":"x","extra":1}"#), None);
        let big = format!(r#"{{"type":"input","data":"{}"}}"#, "a".repeat(MAX_TERMINAL_INPUT_BYTES + 1));
        assert_eq!(parse_terminal(&big), None);
        let paste = format!(r#"{{"type":"paste","data":"{}"}}"#, "a".repeat(MAX_TERMINAL_INPUT_BYTES + 1));
        assert!(parse_terminal(&paste).is_some(), "pastes may be larger than keystrokes");
        let escaped = format!(r#"{{"type":"paste","data":"{}"}}"#, "\\n".repeat(MAX_PASTE_BYTES / 2));
        assert!(parse_terminal(&escaped).is_some(), "escapes don't count against the paste's size");
        assert_eq!(parse_terminal(r#"{"type":"paste","data":"x","bracketed":true}"#), None);
        assert_eq!(parse_terminal(r#"{"type":"ack","bytes":4096}"#), Some(TerminalMessage::Ack { bytes: 4096 }));
        assert_eq!(parse_terminal(r#"{"type":"ack","bytes":-1}"#), None);
        assert_eq!(parse_terminal(r#"{"type":"back"}"#), None);
    }

    #[test]
    fn realistic_sizes_are_accepted() {
        // A long but ordinary address, and a large paste.
        let url = format!("https://example.com/?q={}", "a".repeat(4000));
        let raw = format!(r#"{{"type":"navigate","input":"{url}"}}"#);
        assert_eq!(parse(&raw), Some(ChromeMessage::Navigate { input: url }));
        let paste = format!(r#"{{"type":"paste","data":"{}"}}"#, "a".repeat(200 * 1024));
        assert!(parse_terminal(&paste).is_some());
    }

    #[test]
    fn the_largest_paste_parses_even_with_every_character_escaped() {
        let at_limit = format!(r#"{{"type":"paste","data":"{}"}}"#, "a".repeat(MAX_PASTE_BYTES));
        assert!(parse_terminal(&at_limit).is_some(), "a paste of exactly the limit");
        let over = format!(r#"{{"type":"paste","data":"{}"}}"#, "a".repeat(MAX_PASTE_BYTES + 1));
        assert_eq!(parse_terminal(&over), None, "a paste over the limit");
        // Six bytes of JSON for each byte of text.
        let escaped = format!(r#"{{"type":"paste","data":"{}"}}"#, "\\u0001".repeat(MAX_PASTE_BYTES));
        assert!(escaped.len() > 6 * MAX_PASTE_BYTES);
        assert!(parse_terminal(&escaped).is_some());
    }

    #[test]
    fn oversized_terminal_messages_are_dropped_before_parsing() {
        // Valid JSON with a tiny payload, but far larger than any message may be.
        let huge = format!(r#"{{"type":"ack","bytes":1}}{}"#, " ".repeat(7 * MAX_PASTE_BYTES));
        assert!(serde_json::from_str::<serde_json::Value>(&huge).is_ok());
        assert_eq!(parse_terminal(&huge), None);
    }

    #[test]
    fn acknowledgements_and_sizes_are_bounded() {
        let ack = |n: usize| parse_terminal(&format!(r#"{{"type":"ack","bytes":{n}}}"#));
        assert_eq!(ack(MAX_PASTE_BYTES), Some(TerminalMessage::Ack { bytes: MAX_PASTE_BYTES as u32 }));
        assert_eq!(ack(MAX_PASTE_BYTES + 1), None);
        let resize = |c: u32, r: u32| parse_terminal(&format!(r#"{{"type":"resize","cols":{c},"rows":{r}}}"#));
        assert_eq!(resize(1000, 500), Some(TerminalMessage::Resize { cols: 1000, rows: 500 }));
        assert_eq!(resize(1001, 24), None);
        assert_eq!(resize(80, 501), None);
        assert_eq!(resize(80, 0), None);
        assert_eq!(resize(1001, 501), None);
    }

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

    /// Shapes other than a JSON object with a string `type`: arrays (which
    /// serde's internally tagged enums would read as `[type, fields...]`),
    /// scalars, null, and objects whose `type` is not a string.
    const NOT_AN_OBJECT_WITH_A_STRING_TYPE: &[&str] = &[
        "\"ready\"",
        "42",
        "null",
        "true",
        "false",
        "[]",
        r#"{"type":1}"#,
        r#"{"type":null}"#,
        r#"{"type":true}"#,
        r#"{"type":["ready"]}"#,
        r#"{"type":{"ready":null}}"#,
    ];

    #[test]
    fn bar_drops_messages_that_are_not_objects_with_a_string_type() {
        // Positive control: the object forms of the same messages parse.
        assert_eq!(parse(r#"{"type":"ready"}"#), Some(ChromeMessage::Ready));
        assert_eq!(parse(r#"{"type":"navigate","input":"example.com"}"#), Some(ChromeMessage::Navigate { input: "example.com".into() }));
        for raw in [r#"["ready"]"#, r#"["back"]"#, r#"["toggle-pane"]"#, r#"["navigate","example.com"]"#] {
            assert_eq!(parse(raw), None, "array form must be dropped: {raw}");
        }
        for raw in NOT_AN_OBJECT_WITH_A_STRING_TYPE {
            assert_eq!(parse(raw), None, "{raw}");
        }
    }

    #[test]
    fn pane_drops_messages_that_are_not_objects_with_a_string_type() {
        // Positive control: the object forms of the same messages parse.
        assert_eq!(parse_pane(r#"{"type":"ready"}"#), Some(PaneMessage::Ready));
        assert_eq!(parse_pane(r#"{"type":"show","id":"e1"}"#), Some(PaneMessage::Show { id: "e1".into() }));
        assert_eq!(parse_pane(r#"{"type":"close","id":"e1"}"#), Some(PaneMessage::Close { id: "e1".into() }));
        for raw in [r#"["ready"]"#, r#"["new-terminal"]"#, r#"["show","e1"]"#, r#"["close","e1"]"#, r#"["delete","e1"]"#] {
            assert_eq!(parse_pane(raw), None, "array form must be dropped: {raw}");
        }
        for raw in NOT_AN_OBJECT_WITH_A_STRING_TYPE {
            assert_eq!(parse_pane(raw), None, "{raw}");
        }
    }

    #[test]
    fn terminal_drops_messages_that_are_not_objects_with_a_string_type() {
        // Positive control: the object forms of the same messages parse.
        assert_eq!(parse_terminal(r#"{"type":"ready"}"#), Some(TerminalMessage::Ready));
        assert_eq!(parse_terminal(r#"{"type":"resize","cols":80,"rows":24}"#), Some(TerminalMessage::Resize { cols: 80, rows: 24 }));
        assert_eq!(parse_terminal(r#"{"type":"input","data":"ls\n"}"#), Some(TerminalMessage::Input { data: "ls\n".into() }));
        assert_eq!(parse_terminal(r#"{"type":"paste","data":"x"}"#), Some(TerminalMessage::Paste { data: "x".into() }));
        assert_eq!(parse_terminal(r#"{"type":"ack","bytes":5}"#), Some(TerminalMessage::Ack { bytes: 5 }));
        for raw in [r#"["ready"]"#, r#"["resize",80,24]"#, r#"["input","ls\n"]"#, r#"["paste","x"]"#, r#"["ack",5]"#] {
            assert_eq!(parse_terminal(raw), None, "array form must be dropped: {raw}");
        }
        for raw in NOT_AN_OBJECT_WITH_A_STRING_TYPE {
            assert_eq!(parse_terminal(raw), None, "{raw}");
        }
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
