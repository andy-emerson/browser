# IPC: tests

These tests check that each view's messages are a closed set: the known
messages parse, and anything else (unknown types or fields, wrong types,
other JSON shapes, oversized text) is dropped.

```rust
use super::*;
```

## The pane

The pane's messages are the navigator's rows operations (D37, D40, D41,
D43): `ready`, `select` a row, `new`, `move` a row to a place, `pair` a page
into a row on a side, `unpair` a row, and `close` a page. Each shape parses
into its variant, with its fields as given. A side is `left` or `right`,
read into the navigator's own `rows::Side`.

```rust
use crate::rows::Side;

#[test]
fn each_pane_message_parses() {
    assert_eq!(parse_pane(r#"{"type":"ready"}"#), Some(PaneMessage::Ready));
    assert_eq!(parse_pane(r#"{"type":"select","row":"e2"}"#), Some(PaneMessage::Select { row: "e2".into() }));
    assert_eq!(parse_pane(r#"{"type":"new"}"#), Some(PaneMessage::New));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e4","to":0}"#), Some(PaneMessage::Move { row: "e4".into(), to: 0 }));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e4","to":7}"#), Some(PaneMessage::Move { row: "e4".into(), to: 7 }));
    assert_eq!(
        parse_pane(r#"{"type":"pair","page":"e3","row":"e2","side":"left"}"#),
        Some(PaneMessage::Pair { page: "e3".into(), row: "e2".into(), side: Side::Left })
    );
    assert_eq!(
        parse_pane(r#"{"type":"pair","page":"e3","row":"e2","side":"right"}"#),
        Some(PaneMessage::Pair { page: "e3".into(), row: "e2".into(), side: Side::Right })
    );
    assert_eq!(parse_pane(r#"{"type":"unpair","row":"e2"}"#), Some(PaneMessage::Unpair { row: "e2".into() }));
    assert_eq!(parse_pane(r#"{"type":"close","page":"e1"}"#), Some(PaneMessage::Close { page: "e1".into() }));
    // Fields in another order are the same message.
    assert_eq!(
        parse_pane(r#"{"side":"right","row":"e2","page":"e3","type":"pair"}"#),
        Some(PaneMessage::Pair { page: "e3".into(), row: "e2".into(), side: Side::Right })
    );
    // The longest id `valid_id` takes: nine digits.
    assert_eq!(parse_pane(r#"{"type":"close","page":"e999999999"}"#), Some(PaneMessage::Close { page: "e999999999".into() }));
}
```

Every id a pane message carries, a row's or a page's, is checked by
`valid_id`: `e` and one to nine digits, not starting with 0. Each field that
holds an id is tried with each bad id, while the message's other fields are
good, so a check left off any one field fails here.

```rust
// Ids `valid_id` refuses: empty, no digits, no `e`, a leading zero, ten
// digits, a capital, a sign, a path, spaces, other characters after the
// digits, and a non-ASCII digit.
const BAD_IDS: &[&str] =
    &["", "e", "1", "x1", "e0", "e01", "e1234567890", "E1", "e-1", "e+1", "../etc", " e1", "e1 ", "e1x", "e1/2", "e١"];

#[test]
fn every_id_field_is_checked() {
    for bad in BAD_IDS {
        let id = serde_json::to_string(bad).unwrap();
        let messages = [
            format!(r#"{{"type":"select","row":{id}}}"#),
            format!(r#"{{"type":"move","row":{id},"to":0}}"#),
            format!(r#"{{"type":"pair","page":{id},"row":"e2","side":"left"}}"#),
            format!(r#"{{"type":"pair","page":"e3","row":{id},"side":"left"}}"#),
            format!(r#"{{"type":"unpair","row":{id}}}"#),
            format!(r#"{{"type":"close","page":{id}}}"#),
        ];
        for raw in &messages {
            assert_eq!(parse_pane(raw), None, "{raw}");
        }
    }
    // An id must be a string.
    assert_eq!(parse_pane(r#"{"type":"select","row":2}"#), None);
    assert_eq!(parse_pane(r#"{"type":"close","page":null}"#), None);
    assert_eq!(parse_pane(r#"{"type":"close","page":["e1"]}"#), None);
}
```

A side is exactly `left` or `right`; anything else, in another case or of
another type, is refused. A place to move a row to is a non-negative
integer; a negative number, a fraction, a number written as a float, a
string or a missing place is refused.

```rust
#[test]
fn a_bad_side_is_refused() {
    for side in [r#""Left""#, r#""RIGHT""#, r#""middle""#, r#""""#, r#""l""#, "0", "1", "true", "null", r#"["left"]"#] {
        let raw = format!(r#"{{"type":"pair","page":"e3","row":"e2","side":{side}}}"#);
        assert_eq!(parse_pane(&raw), None, "{raw}");
    }
    assert_eq!(parse_pane(r#"{"type":"pair","page":"e3","row":"e2"}"#), None, "a missing side");
}

#[test]
fn a_bad_place_is_refused() {
    for to in ["-1", "-0.5", "1.5", "1.0", "1e2", r#""1""#, "null", "true", "[1]"] {
        let raw = format!(r#"{{"type":"move","row":"e2","to":{to}}}"#);
        assert_eq!(parse_pane(&raw), None, "{raw}");
    }
    assert_eq!(parse_pane(r#"{"type":"move","row":"e2"}"#), None, "a missing place");
}
```

A message with a field its variant doesn't have is refused, the field-less
`ready` and `new` included, and so is one missing a field it needs.

```rust
#[test]
fn extra_or_missing_fields_are_refused() {
    for raw in [
        r#"{"type":"ready","row":"e2"}"#,
        r#"{"type":"new","kind":"page"}"#,
        r#"{"type":"new","url":"https://example.com"}"#,
        r#"{"type":"select","row":"e2","side":"left"}"#,
        r#"{"type":"select","row":"e2","page":"e1"}"#,
        r#"{"type":"move","row":"e2","to":0,"folder":"x"}"#,
        r#"{"type":"pair","page":"e3","row":"e2","side":"left","to":0}"#,
        r#"{"type":"unpair","row":"e2","side":"left"}"#,
        r#"{"type":"close","page":"e1","row":"e2"}"#,
        r#"{"type":"close","page":"e1","id":"e1"}"#,
        r#"{"type":"select"}"#,
        r#"{"type":"select","page":"e1"}"#,
        r#"{"type":"move","to":0}"#,
        r#"{"type":"pair","row":"e2","side":"left"}"#,
        r#"{"type":"pair","page":"e3","side":"left"}"#,
        r#"{"type":"unpair"}"#,
        r#"{"type":"close"}"#,
        r#"{"type":"close","row":"e2"}"#,
    ] {
        assert_eq!(parse_pane(raw), None, "{raw}");
    }
}
```

The pane's old messages are gone: `show`, `new-page`, `new-terminal`,
`delete`, and `close` by `id`. Their names in other cases, and the variant
names as Rust spells them, are refused too, as are other views' messages:
the bar's are not accepted from the pane, nor the pane's from the bar.

```rust
#[test]
fn old_and_other_messages_are_refused() {
    for raw in [
        r#"{"type":"show","id":"e3"}"#,
        r#"{"type":"new-page"}"#,
        r#"{"type":"new-terminal"}"#,
        r#"{"type":"delete","id":"e3"}"#,
        r#"{"type":"close","id":"e3"}"#,
        r#"{"type":"New"}"#,
        r#"{"type":"Select","row":"e2"}"#,
        r#"{"type":"SELECT","row":"e2"}"#,
        r#"{"type":"new_terminal"}"#,
        r#"{"type":"navigate","input":"x"}"#,
        r#"{"type":"toggle-pane"}"#,
        r#"{"type":"input","data":"x"}"#,
    ] {
        assert_eq!(parse_pane(raw), None, "{raw}");
    }
    for raw in [r#"{"type":"select","row":"e2"}"#, r#"{"type":"new"}"#, r#"{"type":"close","page":"e1"}"#] {
        assert_eq!(parse(raw), None, "the bar can't send pane messages: {raw}");
        assert_eq!(parse_terminal(raw), None, "a terminal can't send pane messages: {raw}");
    }
}
```

## The terminal

A terminal's messages parse, and sizes, extra fields, negative numbers and
other views' messages are dropped. Pastes may be larger than keystrokes,
and escapes in a paste don't count against its size.

```rust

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
```

## Sizes

Realistic sizes are accepted: a long address, a large paste. A paste of
exactly the limit parses, even with every character escaped, and one byte
over is dropped. A terminal message far larger than any paste could be is
dropped by its size alone, though it is valid JSON. Acknowledgements and
terminal sizes are accepted up to their limits and dropped past them.

```rust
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
```

## The navigation bar

Each of the bar's messages parses. Malformed JSON, unknown types, extra
fields, a missing `type`, a non-string or missing `input`, and a blank
`input` are dropped.

```rust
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
```

## Shapes other than an object with a string `type`

For each view, the array forms serde's tagged enums would otherwise accept
are dropped, as are scalars, `null`, and objects whose `type` is not a
string. Each test first checks that the object form of the same messages
parses, so a test can't pass by dropping everything. The list of shapes is
shared; its comment says what it holds.

```rust
// Shapes other than a JSON object with a string `type`: arrays (which
// serde's internally tagged enums would read as `[type, fields...]`),
// scalars, null, and objects whose `type` is not a string.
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
    assert_eq!(parse_pane(r#"{"type":"new"}"#), Some(PaneMessage::New));
    assert_eq!(parse_pane(r#"{"type":"select","row":"e2"}"#), Some(PaneMessage::Select { row: "e2".into() }));
    assert_eq!(parse_pane(r#"{"type":"close","page":"e1"}"#), Some(PaneMessage::Close { page: "e1".into() }));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e2","to":0}"#), Some(PaneMessage::Move { row: "e2".into(), to: 0 }));
    assert_eq!(
        parse_pane(r#"{"type":"pair","page":"e1","row":"e2","side":"left"}"#),
        Some(PaneMessage::Pair { page: "e1".into(), row: "e2".into(), side: Side::Left })
    );
    for raw in [
        r#"["ready"]"#,
        r#"["new"]"#,
        r#"["select","e2"]"#,
        r#"["close","e1"]"#,
        r#"["move","e2",0]"#,
        r#"["pair","e1","e2","left"]"#,
        r#"["unpair","e2"]"#,
    ] {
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
```

## Oversized bar messages

A navigate whose input is longer than a URL may be is dropped, and so is a
message that is valid apart from its size.

```rust
#[test]
fn drops_oversized_input() {
    let long_url = format!(r#"{{"type":"navigate","input":"{}"}}"#, "a".repeat(MAX_URL_BYTES + 1));
    assert_eq!(parse(&long_url), None);
    // Valid apart from its size: only the size check can drop it.
    let huge = format!(r#"{{"type":"back"}}{}"#, " ".repeat(MAX_MESSAGE_BYTES));
    assert_eq!(serde_json::from_str::<serde_json::Value>(&huge).is_ok(), true);
    assert_eq!(parse(&huge), None);
}
```
