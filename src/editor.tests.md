# The Markdown editor: tests

The tests of the editor module (`editor.md`), in the order of its
sections. They are the body of the `tests` module inside `editor`, so
`super::*` is the module.

```rust
use super::*;
```

## The page's messages

The closed set: each message reads as itself, and anything else is
dropped. Fails if a message gains a field, loses `deny_unknown_fields`,
or a position takes a negative, fractional or too-large number.

```rust
#[test]
fn the_editors_messages_are_a_closed_set() {
    assert_eq!(parse_editor(r#"{"type":"ready"}"#), Some(EditorMessage::Ready {}));
    assert_eq!(
        parse_editor(r#"{"type":"edit","epoch":2,"at":3,"remove":1,"insert":"é","length":9}"#),
        Some(EditorMessage::Edit { epoch: 2, at: 3, remove: 1, insert: "é".into(), length: 9 })
    );
    for dropped in [
        "",
        "not json",
        r#"["ready"]"#,
        r#"{"type":"ready","extra":1}"#,
        r#"{"type":"save"}"#,
        r#"{"type":"navigate","input":"https://example.com"}"#,
        r#"{"type":"edit","epoch":0,"at":0,"remove":0,"insert":"x"}"#,
        r#"{"type":"edit","epoch":0,"at":-1,"remove":0,"insert":"x","length":1}"#,
        r#"{"type":"edit","epoch":0,"at":0.5,"remove":0,"insert":"x","length":1}"#,
        r#"{"type":"edit","epoch":0,"at":4294967296,"remove":0,"insert":"x","length":1}"#,
        r#"{"type":"edit","epoch":0,"at":0,"remove":0,"insert":7,"length":1}"#,
        r#"{"type":"edit","epoch":0,"at":0,"remove":0,"insert":"x","length":1,"length":2}"#,
    ] {
        assert_eq!(parse_editor(dropped), None, "{dropped:?}");
    }
}
```

The cap on an edit's text: an insert of exactly `MAX_BYTES` is read, one
byte more is dropped, and an insert at the cap written all in escapes
(six bytes of JSON for each byte of text) still parses, so the message's
own limit is never what refuses a paste the cap allows. Fails if the
message limit is cut below six times the cap, or the text's limit is
lost or off by one.

```rust
fn edit_of(insert_json: &str) -> String {
    format!(r#"{{"type":"edit","epoch":0,"at":0,"remove":0,"insert":"{insert_json}","length":0}}"#)
}

#[test]
fn an_edits_text_is_held_to_the_cap_however_it_is_written() {
    let at_cap = "a".repeat(MAX_BYTES);
    assert!(matches!(parse_editor(&edit_of(&at_cap)), Some(EditorMessage::Edit { insert, .. }) if insert.len() == MAX_BYTES));
    assert_eq!(parse_editor(&edit_of(&"a".repeat(MAX_BYTES + 1))), None);
    let escaped = r"\u0001".repeat(MAX_BYTES);
    assert!(matches!(parse_editor(&edit_of(&escaped)), Some(EditorMessage::Edit { insert, .. }) if insert.len() == MAX_BYTES));
    assert_eq!(parse_editor(&edit_of(&r"\u0001".repeat(MAX_BYTES + 1))), None);
}
```

## The buffer

A buffer is made only from a text within the cap. Fails if the cap is
off by one or not checked.

```rust
#[test]
fn a_buffer_holds_at_most_the_cap() {
    assert_eq!(Buffer::new("a".repeat(MAX_BYTES)).map(|b| b.text().len()), Some(MAX_BYTES));
    assert_eq!(Buffer::new("a".repeat(MAX_BYTES + 1)), None);
    assert_eq!(MAX_BYTES as u64, crate::viewer::markdown::MAX_BYTES, "the viewer's cap");
}
```

Edits in UTF-16 code units, as the page counts: an insert, a removal and
a replacement, at the start, the middle and the end, past characters of
one, two, three and four bytes of UTF-8 (the last two code units). Fails
if positions are read as bytes or as characters.

```rust
#[test]
fn edits_count_positions_as_the_pages_script_does() {
    let mut b = Buffer::new("aé€😀z".to_string()).unwrap();
    // a=1, é=1, €=1, 😀=2, z=1: 6 code units.
    b.edit(0, 5, 0, "!", 7).unwrap();
    assert_eq!(b.text(), "aé€😀!z");
    b.edit(0, 3, 2, "", 5).unwrap();
    assert_eq!(b.text(), "aé€!z");
    b.edit(0, 0, 1, "A", 5).unwrap();
    assert_eq!(b.text(), "Aé€!z");
    b.edit(0, 5, 0, "\n", 6).unwrap();
    assert_eq!(b.text(), "Aé€!z\n");
    b.edit(0, 1, 2, "😀😀", 8).unwrap();
    assert_eq!(b.text(), "A😀😀!z\n");
}
```

Each refusal, and that a refused edit changes nothing. Fails if a check
is lost, or a refused edit is half applied.

```rust
#[test]
fn a_refused_edit_changes_nothing() {
    let start = Buffer::new("ab😀".to_string()).unwrap();
    let cases: [(u64, u32, u32, &str, u32, Dropped); 7] = [
        (1, 0, 0, "x", 5, Dropped::Stale),
        (0, 5, 0, "x", 6, Dropped::Outside),
        (0, 3, 3, "", 1, Dropped::Outside),
        (0, u32::MAX, 1, "", 0, Dropped::Outside),
        (0, 3, 0, "x", 5, Dropped::Split),
        (0, 2, 1, "", 3, Dropped::Split),
        (0, 0, 0, "x", 4, Dropped::Mismatch),
    ];
    for (epoch, at, remove, insert, length, why) in cases {
        let mut b = start.clone();
        assert_eq!(b.edit(epoch, at, remove, insert, length), Err(why), "{at} {remove} {insert:?}");
        assert_eq!(b, start, "{why:?} left the buffer as it was");
    }
}
```

The cap holds for edits: a text at the cap takes a replacement of the
same size and refuses one byte more, whose refusal leaves it as it was.
Fails if the size after an edit isn't checked, or is checked without the
removed part.

```rust
#[test]
fn an_edit_may_bring_the_text_to_the_cap_but_not_past_it() {
    let mut b = Buffer::new("a".repeat(MAX_BYTES - 1)).unwrap();
    let units = (MAX_BYTES - 1) as u32;
    b.edit(0, units, 0, "b", units + 1).unwrap();
    assert_eq!(b.text().len(), MAX_BYTES);
    let full = b.clone();
    assert_eq!(b.edit(0, 0, 0, "c", units + 2), Err(Dropped::TooLarge));
    assert_eq!(b, full);
    b.edit(0, 0, 1, "c", units + 1).unwrap();
    assert_eq!(b.text().len(), MAX_BYTES);
    assert_eq!(b.edit(0, 0, 1, "éé", units + 2), Err(Dropped::TooLarge));
}
```

## Answering the page

`ready` gets the text; an edit applied or stale gets nothing; any other
refusal starts a new epoch and sends the text with it, after which the
page's edits made before it are stale and its edits on the new epoch
apply. Fails if a refusal doesn't move the epoch (so the page's later
edits would land on a text they weren't made on), or a stale edit is
answered (so a burst of them would send the whole text again for each).

```rust
#[test]
fn a_refusal_starts_an_epoch_and_sends_the_text() {
    let mut b = Buffer::new("ab".to_string()).unwrap();
    let edit = |epoch, at, insert: &str, length| EditorMessage::Edit { epoch, at, remove: 0, insert: insert.into(), length };
    assert_eq!(b.message(EditorMessage::Ready {}), Some(ToEditor::Text { text: "ab".into(), epoch: 0 }));
    assert_eq!(b.message(edit(0, 2, "c", 3)), None);
    // The page's next edit is refused, and the one it made after on its own copy is stale.
    assert_eq!(b.message(edit(0, 9, "d", 4)), Some(ToEditor::Text { text: "abc".into(), epoch: 1 }));
    assert_eq!(b.message(edit(0, 4, "e", 5)), None);
    assert_eq!(b.text(), "abc");
    assert_eq!(b.message(edit(1, 3, "d", 4)), None);
    assert_eq!((b.text(), b.epoch()), ("abcd", 1));
}
```

The text goes to the page as a string literal its script reads as the
same text, whatever it holds: a quote, a backslash, a `</script>`, a
line break and the line and paragraph separators. Read back here as JSON,
which the call's argument is. Fails if the text is pasted in unescaped.

```rust
#[test]
fn the_text_reaches_the_page_as_it_is() {
    let text = "a\"b\\c</script>\n\u{2028}\u{2029}'`${x}";
    let script = ToEditor::Text { text: text.into(), epoch: 7 }.script();
    let call = script
        .strip_prefix("window.makoEditor && window.makoEditor.text(")
        .and_then(|s| s.strip_suffix(");"))
        .expect(&script);
    let value: serde_json::Value = serde_json::from_str(call).unwrap();
    assert_eq!(value["text"], text);
    assert_eq!(value["epoch"], 7);
}
```
