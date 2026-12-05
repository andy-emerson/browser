# The Markdown editor: the text, held in Rust

A Markdown page can be edited (W5, D226): its text in a plain text area
in a page of our own (E1, the Human, 2026-12-04: monospace, Tab to
indent, the engine's own undo), `assets/editor/editor.html`. That page is
a trusted view, as the terminal's is: bundled, with a message bridge whose
every message is read into a closed set before Rust acts on it (D7). This
module is what Rust holds and reads: the document's text, the editor
page's messages, and what is sent back to the page. It uses nothing of GTK
and WebKit, so its tests (`editor.tests.md`) run without a display.

**The text is Rust's.** The page shows the text and sends each change as
an edit; Rust applies it to its own copy (`Buffer`), which is the one the
preview renders and a download writes. The page's copy is a view of it:
when Rust refuses an edit, it sends the page its own text, and the page
shows that (`Buffer::message`).

**The document never touches disk.** Nothing here reads or writes a file:
the text comes in as a string (`Buffer::new`, from the file main had read
on the view's reader) and goes out as one. Saving is downloading
(D226), which is not this module's.

**The cap** is the viewer's (`markdown::MAX_BYTES`, 4 MiB, of UTF-8): the
viewer shows no file larger, and the editor holds no text larger, so
whatever the editor holds the preview can render. An edit that would make
the text larger is refused.

```rust
use serde::{Deserialize, Serialize};

pub const MAX_BYTES: usize = super::markdown::MAX_BYTES as usize;
```

## The page's messages

The editor page's messages are read as every trusted view's are (`ui.md`,
"The messages from the trusted views"): a JSON object whose `type` names
one of a closed set, with nothing unknown, malformed or oversized
accepted. The page may say it has loaded and wants the text (`ready`),
and send an edit (`edit`):

- `at` and `remove`: where the change starts and how much of the old text
  it replaces, in UTF-16 code units, which is how the page's script counts
  a string;
- `insert`: the text put in its place;
- `length`: the page's whole text's length after the change, in the same
  units, so that a page whose copy has drifted from Rust's is caught
  (`Dropped::Mismatch`);
- `epoch`: which of Rust's copies the change was made on (below).

A position is a `u32`: the cap is 4 MiB of UTF-8, at most 4 Mi code units,
so a larger number, a negative one or a fraction is no position, and the
message is dropped as it is read.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum EditorMessage {
    Ready {},
    Edit { epoch: u64, at: u32, remove: u32, insert: String, length: u32 },
}
```

An edit's text is sized as a terminal's paste is (`viewer.md`, "The
terminal's messages"): the limit is on the text, not on its JSON, where
one byte can take six (`\u0001`). So a whole message may be six times the
cap and 1 KiB more, and once read, its `insert` is held to the cap as
UTF-8. A paste of the whole cap at once is one message.

```rust
pub fn parse_editor(raw: &str) -> Option<EditorMessage> {
    let message: EditorMessage = crate::ui::parse_within(raw, 6 * MAX_BYTES + 1024)?;
    match &message {
        EditorMessage::Edit { insert, .. } if insert.len() > MAX_BYTES => None,
        _ => Some(message),
    }
}
```

## The buffer

`Buffer` is a document's text, its length in UTF-16 code units (`units`,
kept as edits come, so no edit counts the whole text), and its `epoch`.

**Epochs.** Edits come in the order the page made them, each made on the
text as the page had it after the one before. While Rust applies every
one, the two copies stay the same. When Rust refuses one, the edits the
page made after it were made on a text Rust never had, so they must be
refused too, however well-formed each is. So every refusal (but of a
stale edit) starts a new epoch, and sends the page Rust's text with it
(`message`); the page takes that text, and its later edits carry the new
epoch. An edit of an older epoch is stale (`Dropped::Stale`): it was made
before the page had Rust's text, so it is dropped with no answer, since
the text that replaces it is already on its way. No edit is applied to a
text it wasn't made on.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Buffer {
    text: String,
    units: usize,
    epoch: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Dropped {
    Stale,
    Outside,
    Split,
    TooLarge,
    Mismatch,
}
```

A buffer is made from a text within the cap, at epoch 0; a larger one
makes none.

```rust
impl Buffer {
    pub fn new(text: String) -> Option<Buffer> {
        if text.len() > MAX_BYTES {
            return None;
        }
        Some(Buffer { units: utf16_len(&text), text, epoch: 0 })
    }

    pub fn text(&self) -> &str {
        &self.text
    }

    pub fn epoch(&self) -> u64 {
        self.epoch
    }
}

fn utf16_len(text: &str) -> usize {
    text.chars().map(char::len_utf16).sum()
}
```

`edit` applies one edit, or refuses it and changes nothing:

- **Stale:** made on an older epoch's text (above).
- **Outside:** what it removes runs past the end of the text.
- **Split:** it starts or ends inside a character that takes two code
  units (a surrogate pair, as an emoji is): the page's script can't make
  such an edit from what the user typed, and Rust's text, as UTF-8, has
  no place there.
- **TooLarge:** the text after it would be over the cap.
- **Mismatch:** the text after it wouldn't be as long as the page says
  its own is, so the two copies have drifted.

The checks come before the change, so a refused edit leaves the text as
it was.

```rust
impl Buffer {
    pub fn edit(&mut self, epoch: u64, at: u32, remove: u32, insert: &str, length: u32) -> Result<(), Dropped> {
        if epoch != self.epoch {
            return Err(Dropped::Stale);
        }
        let (at, remove) = (at as usize, remove as usize);
        if at.checked_add(remove).is_none_or(|end| end > self.units) {
            return Err(Dropped::Outside);
        }
        let start = byte_at(&self.text, at).ok_or(Dropped::Split)?;
        let end = start + byte_at(&self.text[start..], remove).ok_or(Dropped::Split)?;
        if self.text.len() - (end - start) + insert.len() > MAX_BYTES {
            return Err(Dropped::TooLarge);
        }
        let units = self.units - remove + utf16_len(insert);
        if units != length as usize {
            return Err(Dropped::Mismatch);
        }
        self.text.replace_range(start..end, insert);
        self.units = units;
        Ok(())
    }
}
```

`byte_at` is the byte where the text's `units`th code unit starts, or
`None` if that is inside a character, or past the end.

```rust
fn byte_at(text: &str, units: usize) -> Option<usize> {
    let mut seen = 0;
    for (at, c) in text.char_indices() {
        if seen == units {
            return Some(at);
        }
        seen += c.len_utf16();
    }
    (seen == units).then_some(text.len())
}
```

## Answering the page

`message` is what Rust does with one of the page's messages, and what it
sends back, if anything:

- `ready`: the page has loaded, and is sent the text and its epoch, which
  it shows (a page loaded again, after its web process ended, is sent it
  again);
- an edit applied: nothing, since the page already shows it;
- a stale edit: nothing (above);
- any other refused edit: a new epoch, and the text with it.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ToEditor {
    Text { text: String, epoch: u64 },
}

impl Buffer {
    pub fn message(&mut self, message: EditorMessage) -> Option<ToEditor> {
        match message {
            EditorMessage::Ready {} => Some(self.whole()),
            EditorMessage::Edit { epoch, at, remove, insert, length } => match self.edit(epoch, at, remove, &insert, length) {
                Ok(()) | Err(Dropped::Stale) => None,
                Err(_) => {
                    self.epoch += 1;
                    Some(self.whole())
                }
            },
        }
    }

    fn whole(&self) -> ToEditor {
        ToEditor::Text { text: self.text.clone(), epoch: self.epoch }
    }
}
```

`script` is each as the page's own call, `window.makoEditor.text`. The
text goes as a JSON string, which is a JavaScript string literal too (JSON
is a subset of JavaScript since ES2019, line and paragraph separators
included), so nothing in the text can end it.

```rust
#[derive(Serialize)]
struct TextCall<'a> {
    text: &'a str,
    epoch: u64,
}

impl ToEditor {
    pub fn script(&self) -> String {
        match self {
            ToEditor::Text { text, epoch } => {
                let call = serde_json::to_string(&TextCall { text, epoch: *epoch }).expect("a string and a number");
                format!("window.makoEditor && window.makoEditor.text({call});")
            }
        }
    }
}
```
