# The Markdown editor: tests

The tests of the editor module (`editor.md`), in the order of its
sections. They are the body of the `tests` module inside `editor`, so
`super::*` is the module.

```rust
use super::*;
```

## The page's messages

The closed set: each message reads as itself, and anything else doesn't.
Fails if a message gains a field, loses `deny_unknown_fields`, or a
position takes a negative, fractional or too-large number.

```rust
#[test]
fn the_editors_messages_are_a_closed_set() {
    assert_eq!(parse_editor(r#"{"type":"ready"}"#), Some(EditorMessage::Ready {}));
    assert_eq!(
        parse_editor(r#"{"type":"edit","epoch":2,"at":3,"remove":1,"insert":"é","length":9}"#),
        Some(EditorMessage::Edit { epoch: 2, at: 3, remove: 1, insert: "é".into(), length: 9 })
    );
    assert_eq!(parse_editor(r#"{"type":"show-edit"}"#), Some(EditorMessage::ShowEdit {}));
    assert_eq!(parse_editor(r#"{"type":"show-preview"}"#), Some(EditorMessage::ShowPreview {}));
    assert_eq!(parse_editor(r#"{"type":"split"}"#), Some(EditorMessage::Split {}));
    assert_eq!(parse_editor(r#"{"type":"save-as"}"#), Some(EditorMessage::SaveAs {}));
    for dropped in [
        "",
        "not json",
        r#"["ready"]"#,
        r#"{"type":"ready","extra":1}"#,
        r#"{"type":"split","page":"e1"}"#,
        r#"{"type":"save"}"#,
        r#"{"type":"navigate","input":"https://example.com"}"#,
        r#"{"type":"edit","epoch":0,"at":0,"remove":0,"insert":"x"}"#,
        r#"{"type":"edit","epoch":0,"at":-1,"remove":0,"insert":"x","length":1}"#,
        r#"{"type":"edit","epoch":0,"at":0.5,"remove":0,"insert":"x","length":1}"#,
        r#"{"type":"edit","epoch":0,"at":4294967296,"remove":0,"insert":"x","length":1}"#,
        r#"{"type":"edit","epoch":0,"at":0,"remove":0,"insert":7,"length":1}"#,
        r#"{"type":"edit","epoch":0,"at":0,"remove":0,"insert":"x","length":1,"length":2}"#,
        r#"{"type":"edit","epoch":0,"at":0,"remove":0,"insert":"\ud800","length":1}"#,
    ] {
        assert_eq!(parse_editor(dropped), None, "{dropped:?}");
    }
}
```

The size a message may have: an insert of the cap written all in escapes
(six bytes of JSON for each byte of text) still reads, so the message's
own limit never refuses a paste the cap allows; a larger message doesn't
read. An insert over the cap reads here, and is the buffer's to refuse
(below), so it is answered. Fails if the message limit is cut below six
times the cap, or lost.

```rust
fn edit_of(insert_json: &str) -> String {
    format!(r#"{{"type":"edit","epoch":0,"at":0,"remove":0,"insert":"{insert_json}","length":0}}"#)
}

#[test]
fn a_message_may_hold_the_cap_however_it_is_written() {
    let escaped = r"\u0001".repeat(MAX_BYTES);
    assert!(matches!(parse_editor(&edit_of(&escaped)), Some(EditorMessage::Edit { insert, .. }) if insert.len() == MAX_BYTES));
    assert_eq!(parse_editor(&edit_of(&r"\u0001".repeat(MAX_BYTES + 200))), None);
    assert!(matches!(parse_editor(&edit_of(&"a".repeat(MAX_BYTES + 1))), Some(EditorMessage::Edit { insert, .. }) if insert.len() == MAX_BYTES + 1));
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

### A file's line endings

A file is made the text a text area holds (E9): `\r\n` and a `\r` alone
are each one `\n`, and whether the file had `\r\n` lines is remembered.
Bad UTF-8 reads as U+FFFD, and a file that would be over the cap once
read makes no buffer. Fails if a carriage return is left in the text, or
the file's endings are forgotten.

```rust
#[test]
fn a_file_is_read_with_line_feeds_alone_and_its_endings_kept() {
    let (b, endings) = Buffer::from_file(b"# A\r\n\r\nb\rc\n").unwrap();
    assert_eq!((b.text(), endings), ("# A\n\nb\nc\n", LineEndings::Crlf));
    let (b, endings) = Buffer::from_file(b"# A\n\nb\n").unwrap();
    assert_eq!((b.text(), endings), ("# A\n\nb\n", LineEndings::Lf));
    let (b, endings) = Buffer::from_file(b"a\rb").unwrap();
    assert_eq!((b.text(), endings), ("a\nb", LineEndings::Lf), "a lone \\r is a line feed, and the file had no \\r\\n");
    assert_eq!(Buffer::from_file(b"a\xffb").map(|(b, _)| b.text().to_string()), Some("a\u{fffd}b".into()));
    assert!(Buffer::from_file(&vec![0xff; MAX_BYTES / 2]).is_none(), "three bytes of U+FFFD for each bad one");
}
```

The refusal loop a CRLF file made (the review of 9a71d7a): the page's
text area holds the text with line feeds alone, so its every edit gave a
length Rust's `\r\n` text didn't have, and was refused, and answered
with the `\r\n` text, which the page made line feeds again. `Page` (below)
stands for the page; its text area's own change to the text Rust sends
is `normalize`. Read with `from_file`, a CRLF file's edits apply, with no
answer; the control, the same file made a buffer as it was, refuses the
page's first edit. Fails if the file's text is given to the page with its
carriage returns.

```rust
#[test]
fn a_crlf_file_edits_with_no_refusal() {
    let file = b"# Notes\r\n\r\nOne line.\r\nTwo.\r\n";
    let (mut rust, _) = Buffer::from_file(file).unwrap();
    let mut page = Page::new(&mut rust);
    for n in 0..5 {
        let end = page.text.len();
        assert_eq!(page.send(&mut rust, end, 0, &units("x\n")), Answer::Changed, "edit {n}");
    }
    assert!(page.same_as(&rust));
    assert_eq!(rust.text(), "# Notes\n\nOne line.\nTwo.\nx\nx\nx\nx\nx\n");

    let mut raw = Buffer::new(String::from_utf8(file.to_vec()).unwrap()).unwrap();
    let mut page = Page::new(&mut raw);
    let end = page.text.len();
    assert!(matches!(page.send(&mut raw, end, 0, &units("x")), Answer::Send(_)), "control: the CRLF text refuses it");
}
```

### An edit

Edits in UTF-16 code units, as the page counts: an insert, a removal and
a replacement, at the start, the middle and the end, past characters of
one, two, three and four bytes of UTF-8 (the last two code units). Fails
if positions are read as bytes or as characters.

```rust
#[test]
fn edits_count_positions_as_the_pages_script_does() {
    let mut b = Buffer::new("aé€😀z".to_string()).unwrap();
    // a=1, é=1, €=1, 😀=2, z=1: 6 code units.
    b.edit(5, 0, "!", 7).unwrap();
    assert_eq!(b.text(), "aé€😀!z");
    b.edit(3, 2, "", 5).unwrap();
    assert_eq!(b.text(), "aé€!z");
    b.edit(0, 1, "A", 5).unwrap();
    assert_eq!(b.text(), "Aé€!z");
    b.edit(5, 0, "\n", 6).unwrap();
    assert_eq!(b.text(), "Aé€!z\n");
    b.edit(1, 2, "😀😀", 8).unwrap();
    assert_eq!(b.text(), "A😀😀!z\n");
}
```

Each refusal, and that a refused edit changes nothing. Fails if a check
is lost, or a refused edit is half applied.

```rust
#[test]
fn a_refused_edit_changes_nothing() {
    let start = Buffer::new("ab😀".to_string()).unwrap();
    let cases: [(u32, u32, &str, u32, Dropped); 6] = [
        (5, 0, "x", 6, Dropped::Outside),
        (3, 3, "", 1, Dropped::Outside),
        (u32::MAX, 1, "", 0, Dropped::Outside),
        (3, 0, "x", 5, Dropped::Split),
        (2, 1, "", 3, Dropped::Split),
        (0, 0, "x", 4, Dropped::Mismatch),
    ];
    for (at, remove, insert, length, why) in cases {
        let mut b = start.clone();
        assert_eq!(b.edit(at, remove, insert, length), Err(why), "{at} {remove} {insert:?}");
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
    b.edit(units, 0, "b", units + 1).unwrap();
    assert_eq!(b.text().len(), MAX_BYTES);
    let full = b.clone();
    assert_eq!(b.edit(0, 0, "c", units + 2), Err(Dropped::TooLarge));
    assert_eq!(b, full);
    b.edit(0, 1, "c", units + 1).unwrap();
    assert_eq!(b.text().len(), MAX_BYTES);
    assert_eq!(b.edit(0, 1, "éé", units + 2), Err(Dropped::TooLarge));
}
```

### Unsaved edits

A text just read has none; an applied edit makes them, a refused one
doesn't; a download of the text as it is saves them, and an edit after
it makes them again. Fails if unsaved is kept by anything but applied
edits and successful downloads, or a refused edit counts.

```rust
#[test]
fn edits_are_unsaved_until_a_save_of_them_succeeds() {
    let (mut b, _) = Buffer::from_file(b"# A\r\n").unwrap();
    assert!(!b.unsaved(), "a text just read");
    assert_eq!(b.edit(9, 0, "x", 5), Err(Dropped::Outside));
    assert!(!b.unsaved(), "a refused edit");
    b.edit(4, 0, "x", 5).unwrap();
    assert!(b.unsaved(), "an applied edit");
    b.saved_up_to(b.revision());
    assert!(!b.unsaved(), "downloaded as it is");
    b.edit(5, 0, "y", 6).unwrap();
    b.edit(5, 1, "", 5).unwrap();
    assert_eq!(b.text(), "# A\nx");
    assert!(b.unsaved(), "edits after the download, the text the same as downloaded");
}
```

A download that started before an edit saves only what it wrote: the
edit made while it ran is still unsaved when it succeeds. Two downloads
that end out of order leave the newer one's revision saved. A failed
download is never told to the buffer, so it saves nothing. Fails if a
download saves the text as it is when it ends, or an older download's end
takes a newer one's back.

```rust
#[test]
fn a_save_saves_the_revision_it_wrote_and_no_later_one() {
    let mut b = Buffer::new(String::new()).unwrap();
    b.edit(0, 0, "a", 1).unwrap();
    let first = b.revision();
    b.edit(1, 0, "b", 2).unwrap();
    b.saved_up_to(first);
    assert!(b.unsaved(), "the edit made while the download ran");
    let second = b.revision();
    b.saved_up_to(second);
    assert!(!b.unsaved());
    b.saved_up_to(first);
    assert!(!b.unsaved(), "an older download ending later takes nothing back");
    b.edit(2, 0, "c", 3).unwrap();
    assert!(b.unsaved());
}
```

A download of a text that has since been replaced (Discard, or the file
closed and opened again: a new buffer, its revisions from 0 again) marks
nothing of the new text saved when it ends, even with the old revision
at or past the new one's. Two buffers of the same text are two texts.
Fails if a download is matched by its revision alone.

```rust
#[test]
fn a_save_of_a_replaced_text_saves_nothing_of_the_new_one() {
    let mut old = Buffer::new(String::new()).unwrap();
    for (i, c) in ["a", "b", "c", "d"].into_iter().enumerate() {
        old.edit(i as u32, 0, c, i as u32 + 1).unwrap();
    }
    let pending = old.revision();
    let mut new = Buffer::new(String::new()).unwrap();
    assert_ne!(new.revision(), Buffer::new(String::new()).unwrap().revision(), "each buffer its own identity");
    for (i, c) in ["x", "y", "z"].into_iter().enumerate() {
        new.edit(i as u32, 0, c, i as u32 + 1).unwrap();
    }
    new.saved_up_to(pending);
    assert!(new.unsaved(), "the old text's download, ending late, saves nothing of the new one");
    new.saved_up_to(new.revision());
    assert!(!new.unsaved(), "control: its own download saves it");
}
```

The question names the file, and says what Discard does. Fails if the
words change without this test.

```rust
#[test]
fn the_question_names_the_file() {
    let q = Question::of("notes.md");
    assert_eq!(q.heading, "Do you want to save the changes made to \u{201c}notes.md\u{201d}?");
    assert_eq!(q.text, "Your changes will be lost if you don't save them.");
    assert_eq!((SAVE_AS, DISCARD, CANCEL), ("Save As\u{2026}", "Discard", "Cancel"));
}
```

## A page's copy and its answers

`Page` stands for an editor page: its text in UTF-16 code units, as its
script holds it (so it can hold half a character), changed by each edit
it makes, and replaced by the text Rust sends as its text area takes a
text (`normalize`: every `\r\n`, then every `\r`, a `\n`); and Rust's
`PageText` for it. Its edits are written as its script's
`JSON.stringify` writes them: every unit past ASCII as an escape, half a
character included. Each is read as the bridge reads it
(`parse_editor`), and answered.

```rust
struct Page {
    text: Vec<u16>,
    epoch: u64,
    rust: PageText,
}

fn normalize(text: &str) -> Vec<u16> {
    units(&text.replace("\r\n", "\n").replace('\r', "\n"))
}

impl Page {
    fn new(buffer: &mut Buffer) -> Page {
        let mut page = Page { text: Vec::new(), epoch: 0, rust: PageText::default() };
        let answer = page.rust.answer(buffer, parse_editor(r#"{"type":"ready"}"#));
        page.take(answer);
        page
    }

    fn take(&mut self, answer: Answer) {
        if let Answer::Send(ToEditor::Text { text, epoch }) = answer {
            self.text = normalize(&text);
            self.epoch = epoch;
        }
    }

    fn take_text(&mut self, text: ToEditor) {
        self.take(Answer::Send(text));
    }

    fn edit(&mut self, buffer: &mut Buffer, at: usize, remove: usize, insert: &[u16]) {
        let answer = self.send(buffer, at, remove, insert);
        self.take(answer);
    }

    // The edit, with Rust's answer not yet taken.
    fn send(&mut self, buffer: &mut Buffer, at: usize, remove: usize, insert: &[u16]) -> Answer {
        self.text.splice(at..at + remove, insert.iter().copied());
        let plain = |u: u16| (0x20..0x80).contains(&u) && u != u16::from(b'"') && u != u16::from(b'\\');
        let json: String = insert.iter().map(|&u| if plain(u) { (u as u8 as char).to_string() } else { format!("\\u{u:04x}") }).collect();
        let raw = format!(
            r#"{{"type":"edit","epoch":{},"at":{at},"remove":{remove},"insert":"{json}","length":{}}}"#,
            self.epoch,
            self.text.len()
        );
        self.rust.answer(buffer, parse_editor(&raw))
    }

    fn same_as(&self, buffer: &Buffer) -> bool {
        String::from_utf16(&self.text).ok().as_deref() == Some(buffer.text())
    }
}

fn units(s: &str) -> Vec<u16> {
    s.encode_utf16().collect()
}
```

`ready` is answered with the text in a new epoch; an edit applied is
`Changed`, with nothing sent; a refused one is answered with the text in
the next epoch, after which an edit the page made before that text came
is stale and dropped with no answer, and its edits on the new text
apply. An edit from a page that has had no text yet never applies. The
buttons are asked of main. Fails if a refusal doesn't move the epoch (so
the page's later edits would land on a text they weren't made on), or a
stale edit is answered (so a burst of them would send the whole text
again for each).

```rust
#[test]
fn every_whole_text_starts_an_epoch() {
    let mut buffer = Buffer::new("ab".to_string()).unwrap();
    let mut rust = PageText::default();
    let edit = |epoch, at, insert: &str, length| Some(EditorMessage::Edit { epoch, at, remove: 0, insert: insert.into(), length });
    assert_eq!(rust.answer(&mut buffer, edit(0, 2, "c", 3)), Answer::Nothing, "before the page has a text");
    assert_eq!(rust.answer(&mut buffer, Some(EditorMessage::Ready {})), Answer::Send(ToEditor::Text { text: "ab".into(), epoch: 1 }));
    assert_eq!(rust.answer(&mut buffer, edit(1, 2, "c", 3)), Answer::Changed);
    assert_eq!(rust.answer(&mut buffer, edit(1, 9, "d", 4)), Answer::Send(ToEditor::Text { text: "abc".into(), epoch: 2 }));
    assert_eq!(rust.answer(&mut buffer, edit(1, 4, "e", 5)), Answer::Nothing, "made before the text came");
    assert_eq!(buffer.text(), "abc");
    assert_eq!(rust.answer(&mut buffer, edit(2, 3, "d", 4)), Answer::Changed);
    assert_eq!((buffer.text(), rust.epoch()), ("abcd", 2));
    for (message, ask) in [
        (EditorMessage::ShowEdit {}, Ask::Edit),
        (EditorMessage::ShowPreview {}, Ask::Preview),
        (EditorMessage::Split {}, Ask::Split),
        (EditorMessage::SaveAs {}, Ask::SaveAs),
    ] {
        assert_eq!(rust.answer(&mut buffer, Some(message)), Answer::Asked(ask));
    }
}
```

One text per file (E4): two pages of one file share one buffer, and
neither talks to the other. A's edit is `Changed`; Rust sends B the text,
in B's next epoch, and an edit B made before it came is dropped; B's
edits on it apply, and A is sent them in turn. The two pages and the
buffer end the same. Fails if the pages' epochs are shared, or B's stale
edit lands on the text.

```rust
#[test]
fn two_pages_of_one_file_share_its_text_through_rust() {
    let mut buffer = Buffer::new("ab".to_string()).unwrap();
    let mut a = Page::new(&mut buffer);
    let mut b = Page::new(&mut buffer);
    assert_eq!(a.send(&mut buffer, 2, 0, &units("c")), Answer::Changed);
    let to_b = b.rust.text(&buffer);
    assert_eq!(b.send(&mut buffer, 1, 1, &units("z")), Answer::Nothing, "B's edit made before A's text came");
    assert_eq!(buffer.text(), "abc");
    b.take_text(to_b);
    b.edit(&mut buffer, 0, 0, &units("z"));
    let to_a = a.rust.text(&buffer);
    a.take_text(to_a);
    assert_eq!(buffer.text(), "zabc");
    assert!(a.same_as(&buffer) && b.same_as(&buffer));
}
```

### Nothing from the page goes unanswered

The review of a5e7fe7: an edit Rust couldn't read was dropped with no
answer, leaving the page's copy changed and Rust's not; an edit after it
that changed no length then passed every check while the texts differed.
Each case ends with the page's copy and Rust's the same. Fails if any
message Rust can't read, or an insert over the cap, is dropped without
Rust's text being sent.

```rust
#[test]
fn an_insert_over_the_cap_is_answered_with_rusts_text() {
    let mut buffer = Buffer::new("abc".to_string()).unwrap();
    let mut page = Page::new(&mut buffer);
    page.edit(&mut buffer, 1, 0, &units(&"x".repeat(MAX_BYTES + 1)));
    assert!(page.same_as(&buffer) && buffer.text() == "abc" && page.epoch == 2);
}

#[test]
fn a_message_too_large_to_read_is_answered_with_rusts_text() {
    let mut buffer = Buffer::new("abc".to_string()).unwrap();
    let mut page = Page::new(&mut buffer);
    // All in escapes, past the size a message may have.
    page.edit(&mut buffer, 0, 0, &vec![0x00e9; MAX_BYTES + 200]);
    assert!(page.same_as(&buffer) && buffer.text() == "abc" && page.epoch == 2);
}

#[test]
fn half_a_character_is_answered_with_rusts_text() {
    let mut buffer = Buffer::new("abc".to_string()).unwrap();
    let mut page = Page::new(&mut buffer);
    page.edit(&mut buffer, 1, 0, &[0xd800]);
    assert!(page.same_as(&buffer) && page.epoch == 2);
}

#[test]
fn a_paste_over_a_selection_of_its_own_length_never_drifts() {
    let mut buffer = Buffer::new("abcd".to_string()).unwrap();
    let mut page = Page::new(&mut buffer);
    // "b" pasted over by half a character: one unit for one, so the length holds.
    let first = page.send(&mut buffer, 1, 1, &[0xdc00]);
    // Then, before Rust's answer comes, an edit that changes no length,
    // which would pass on a drifted copy.
    let second = page.send(&mut buffer, 3, 1, &units("e"));
    page.take(first);
    page.take(second);
    assert!(page.same_as(&buffer), "{:?} / {:?}", String::from_utf16_lossy(&page.text), buffer.text());
    assert_eq!(buffer.text(), "abcd");
    page.edit(&mut buffer, 3, 1, &units("e"));
    assert_eq!((buffer.text(), page.same_as(&buffer)), ("abce", true));
}

#[test]
fn any_message_that_does_not_read_is_answered() {
    for raw in ["", "not json", r#"{"type":"save"}"#, r#"{"type":"ready","extra":1}"#] {
        let mut buffer = Buffer::new("ab".to_string()).unwrap();
        let mut rust = PageText::default();
        assert_eq!(rust.answer(&mut buffer, parse_editor(raw)), Answer::Send(ToEditor::Text { text: "ab".into(), epoch: 1 }), "{raw:?}");
    }
}
```

## What the page is sent

The text goes to the page as a string literal its script reads as the
same text, whatever it holds: a quote, a backslash, a `</script>`, a
line break and the line and paragraph separators. Read back here as JSON,
which the call's argument is. The bar's state goes the same way. Fails
if the text is pasted in unescaped.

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
    let script = ToEditor::Bar(Bar::of(Mode::Edit, true, "it's \"big\"")).script();
    let call = script.strip_prefix("window.makoEditor && window.makoEditor.bar(").and_then(|s| s.strip_suffix(");")).expect(&script);
    let value: serde_json::Value = serde_json::from_str(call).unwrap();
    assert_eq!(value["notice"], "it's \"big\"");
}
```

The bar's buttons by mode (E7): unsplit, Edit · Preview act and Split
does while the lane has room; a split's editor has Edit · Preview greyed
and Split acting, to unsplit, whatever the room; Download acts in every
mode, a notice (a text that couldn't be read) or none, since pressing it
reads the file again. Fails if a split's editor can toggle, Split is
offered in a full lane, or Download is greyed anywhere.

```rust
#[test]
fn the_bars_buttons_follow_the_mode() {
    let b = |mode, room, notice| {
        let bar = Bar::of(mode, room, notice);
        (bar.mode, bar.toggle, bar.split, bar.save_as)
    };
    assert_eq!(b(Mode::Edit, true, ""), ("edit", true, true, true));
    assert_eq!(b(Mode::Preview, true, ""), ("preview", true, true, true));
    assert_eq!(b(Mode::Edit, false, ""), ("edit", true, false, true), "a full lane");
    assert_eq!(b(Mode::SplitEdit, false, ""), ("split", false, true, true), "a split unsplits, full or not");
    assert_eq!(b(Mode::SplitPreview, true, ""), ("preview", true, true, true));
    assert_eq!(b(Mode::Edit, true, "This file couldn't be read."), ("edit", true, true, true), "a text that couldn't be read");
}
```

## When a split's preview renders

E2's rule: a change with no render running starts one; changes while one
runs start none, and its end starts exactly one more, however many came;
an end with no change during it starts nothing. Never two at once:
across a run of changes and ends, a render is started only when none is
running. Fails if a burst during a render makes more than one render
after it, or none, or a render starts while one runs.

```rust
#[test]
fn a_burst_during_a_render_makes_exactly_one_more() {
    let mut r = Renders::default();
    assert!(r.changed(), "the first change starts a render");
    for _ in 0..50 {
        assert!(!r.changed(), "no render starts while one runs");
    }
    assert!(r.ended(), "its end starts one more");
    assert!(r.running());
    assert!(!r.ended(), "that one's end, with no change during it, starts nothing");
    assert!(!r.running());
    assert!(!r.ended(), "an end with none running starts nothing");

    let mut running = false;
    let mut starts = 0;
    for step in 0..1000 {
        let ending = step % 7 == 3;
        let start = if ending { r.ended() } else { r.changed() };
        if ending {
            running = start;
        } else if start {
            assert!(!running, "step {step}: a render started while one ran");
            running = true;
        }
        starts += usize::from(start);
        assert_eq!(r.running(), running, "step {step}");
    }
    assert!(starts > 100, "control: renders were started ({starts})");
}
```

## What a download writes

A file's text goes out with its own line endings (E9): a CRLF file read
and written unedited is its bytes again, and an edit's line feed is a
`\r\n` there; an LF file is its bytes; a file of mixed endings comes
out all `\r\n`. Fails if a download writes line feeds alone for a CRLF
file, or adds carriage returns to an LF one.

```rust
#[test]
fn a_save_writes_the_files_own_line_endings() {
    let crlf = b"# A\r\n\r\nOne.\r\n";
    let (mut b, endings) = Buffer::from_file(crlf).unwrap();
    assert_eq!(b.bytes(endings), crlf.to_vec());
    let end = b.text().encode_utf16().count() as u32;
    b.edit(end, 0, "Two.\n", end + 5).unwrap();
    assert_eq!(b.bytes(endings), b"# A\r\n\r\nOne.\r\nTwo.\r\n".to_vec());
    let lf = b"# A\n\nOne.\n";
    let (b, endings) = Buffer::from_file(lf).unwrap();
    assert_eq!(b.bytes(endings), lf.to_vec());
    let (b, endings) = Buffer::from_file(b"a\r\nb\nc").unwrap();
    assert_eq!(b.bytes(endings), b"a\r\nb\r\nc".to_vec());
}
```
