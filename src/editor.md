# The Markdown editor: the text, held in Rust

A Markdown page can be edited (W5, D226): its text in a plain text area
in a page of our own (E1, the Human, 2026-12-04: monospace, Tab to
indent, the engine's own undo), `assets/editor/editor.html`. That page is
a trusted view, as the terminal's is: bundled, with a message bridge whose
every message is read into a closed set before Rust acts on it (D7). Its
top is the Markdown page's bar (E3, E6): Edit · Preview, Split and
Save As…. This module is what Rust holds and decides: a file's text,
each editor page's copy of it, the page's messages and what is sent back,
and when a split's preview renders. It uses nothing of GTK and WebKit, so
its tests (`editor.tests.md`) run without a display.

**One text per file** (E4, the Human, 2026-12-05). A file's edits are
one `Buffer`, shared by every page showing that file (main holds them by
the file's address, `main.md`, "The Markdown editor"). Each editor page
has its own `PageText`: what Rust knows of the text that page shows. The
pages never talk to each other: each talks to Rust, and Rust sends each
the text when another changed it.

**The text is Rust's.** A page shows the text and sends each change as
an edit; Rust applies it to the buffer, which is the one the preview
renders and a Save As writes. The page's copy is a view of it: when Rust
refuses an edit, it sends the page the buffer's text, and the page shows
that (`PageText::answer`).

**The document never touches disk.** Nothing here reads or writes a file:
the text comes in as the bytes main had read on the view's reader
(`Buffer::from_file`) and goes out as a string. Saving is Save As
through the system's panel, never over the file opened (D226), which is
not this module's (`main.md`, "Save As").

**The cap** is the viewer's (`markdown::MAX_BYTES`, 4 MiB, of UTF-8): the
viewer shows no file larger, and the editor holds no text larger, so
whatever the editor holds the preview can render. An edit that would make
the text larger is refused.

```rust
use serde::{Deserialize, Serialize};

use crate::ui::Mode;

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
- `epoch`: which of Rust's texts the change was made on (below).

A position is a `u32`: the cap is 4 MiB of UTF-8, at most 4 Mi code units,
so a larger number, a negative one or a fraction is no position, and the
message doesn't read.

Its bar's buttons are messages too, naming nothing: Edit and Preview
(`show-edit`, `show-preview`), Split (`split`) and Save As…
(`save-as`). Whether a button may act now (Edit and Preview are greyed
in a split; Save As… always acts) is main's to check, by the page's
mode, not the page's to say.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum EditorMessage {
    Ready {},
    Edit { epoch: u64, at: u32, remove: u32, insert: String, length: u32 },
    ShowEdit {},
    ShowPreview {},
    Split {},
    SaveAs {},
}
```

An edit's message is sized as a terminal's paste is (`viewer.md`, "The
terminal's messages"): the limit is on the text, not on its JSON, where
one byte can take six (`\u0001`). So a whole message may be six times the
cap and 1 KiB more, and an insert written all in escapes at the cap still
reads. The insert itself is held to the cap by the buffer, not here
(`Buffer::edit`, `TooLarge`): a refusal there is answered, so the page
takes Rust's text back, where a message dropped here would leave the
page's copy ahead of Rust's with nothing said.

```rust
pub fn parse_editor(raw: &str) -> Option<EditorMessage> {
    crate::ui::parse_within(raw, 6 * MAX_BYTES + 1024)
}
```

## The buffer

`Buffer` is a file's text and its length in UTF-16 code units (`units`,
kept as edits come, so no edit counts the whole text), and what it knows
of its edits being saved (`identity`, `revision` and `saved`,
"Unsaved edits", below).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Buffer {
    text: String,
    units: usize,
    identity: u64,
    revision: u64,
    saved: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Dropped {
    Outside,
    Split,
    TooLarge,
    Mismatch,
}
```

A buffer is made from a text within the cap; a larger one makes none.

```rust
impl Buffer {
    pub fn new(text: String) -> Option<Buffer> {
        if text.len() > MAX_BYTES {
            return None;
        }
        Some(Buffer { units: utf16_len(&text), text, identity: next_identity(), revision: 0, saved: 0 })
    }

    pub fn text(&self) -> &str {
        &self.text
    }
}

fn utf16_len(text: &str) -> usize {
    text.chars().map(char::len_utf16).sum()
}
```

### A file's line endings

The text is edited with line feeds alone (E9, the Human, 2026-12-05).
A text area holds only line feeds: the engine turns a carriage return and
line feed, and a carriage return alone, into one line feed as it takes a
text (the HTML standard's "normalize newlines"), so a page given a file
of `\r\n` lines would hold a shorter text than Rust's, and every edit it
sent would be refused as drifted, and answered, and refused again. So
`from_file` makes the text as the page will hold it: the bytes read as
UTF-8, each bad byte as U+FFFD, as the viewer reads them; every `\r\n`,
then every `\r` left, made `\n`. It remembers whether the file had
`\r\n` lines (`LineEndings::Crlf`), for a save to write them back
(task 3); a file with none is `Lf`. A text over the cap once read
(U+FFFD takes three bytes where a bad byte took one) makes none.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LineEndings {
    Lf,
    Crlf,
}

impl Buffer {
    pub fn from_file(bytes: &[u8]) -> Option<(Buffer, LineEndings)> {
        let read = String::from_utf8_lossy(bytes);
        let endings = if read.contains("\r\n") { LineEndings::Crlf } else { LineEndings::Lf };
        let text = if read.contains('\r') { read.replace("\r\n", "\n").replace('\r', "\n") } else { read.into_owned() };
        Some((Buffer::new(text)?, endings))
    }
}
```

`bytes` is the text as a save writes it (task 3): with the file's
line endings put back, every line feed a carriage return and line feed
for a file that had them (E9), and as it is otherwise. So a file of
`\r\n` lines, saved unedited, is the same bytes again; what reading
changed for good stays changed: a bad byte is U+FFFD, a lone `\r` a
line feed, and a file of mixed endings has `\r\n` throughout.

```rust
impl Buffer {
    pub fn bytes(&self, endings: LineEndings) -> Vec<u8> {
        match endings {
            LineEndings::Lf => self.text.clone().into_bytes(),
            LineEndings::Crlf => self.text.replace('\n', "\r\n").into_bytes(),
        }
    }
}
```

### An edit

`edit` applies one edit, or refuses it and changes nothing:

- **Outside:** what it removes runs past the end of the text.
- **Split:** it starts or ends inside a character that takes two code
  units (a surrogate pair, as an emoji is): the page's script can't make
  such an edit from what the user typed, and Rust's text, as UTF-8, has
  no place there.
- **TooLarge:** the text after it would be over the cap (an insert over
  the cap always is).
- **Mismatch:** the text after it wouldn't be as long as the page says
  its own is, so the two copies have drifted.

The checks come before the change, so a refused edit leaves the text as
it was.

```rust
impl Buffer {
    pub fn edit(&mut self, at: u32, remove: u32, insert: &str, length: u32) -> Result<(), Dropped> {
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
        self.revision += 1;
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

### Unsaved edits

A file's text has **unsaved edits** when an edit has been applied to it
since it was read, or since the last save of it that succeeded
(W5 task 4). This is the one place that says so; main asks before closing
the last page showing such a text, before quitting, and before a Reload
(`main.md`, "Closing with unsaved edits").

Each applied edit is a new `revision` (a refused one changes nothing, so
it isn't). A save writes the text as it is at one revision: main
notes that revision as the save starts (`Revision`, which names the
text too), and tells the buffer when it has succeeded (`saved_up_to`).
A text replaced by another (its edits discarded, or its last page closed
and the file opened again) is a new `Buffer`, whose revisions count from
0 again; so each buffer has an identity of its own (`identity`, never
reused in a run), and a save of another buffer's text, ending late,
marks nothing of this one's saved, however its revisions compare. The edits are saved up to the newest
revision a successful save wrote (`saved`), so a save that
succeeds after a later one doesn't make the later one's edits unsaved
again, and an edit made while a save runs is still unsaved when it
ends. A failed or refused save changes nothing. Undoing every edit is more
edits: the text is the file's again, but nothing compares them, so it is
unsaved, as a text editor's document is after typing and deleting.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Revision {
    identity: u64,
    revision: u64,
}

fn next_identity() -> u64 {
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
    NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed)
}

impl Buffer {
    pub fn revision(&self) -> Revision {
        Revision { identity: self.identity, revision: self.revision }
    }

    pub fn saved_up_to(&mut self, written: Revision) {
        if written.identity == self.identity {
            self.saved = self.saved.max(written.revision);
        }
    }

    pub fn unsaved(&self) -> bool {
        self.saved < self.revision
    }
}
```

### Asking about them

The question asked is the Mac's save question (TextEdit's "Do you want to
save the changes made to the document…?"), with Save As… for Save, as
Save As is Mako's one way to save (D226): the file's name in the heading,
which wraps in the box, so a long name is shown whole, and under it what
Discard does. Its answers (`Unsaved`) are Save As…, the
default (Return), Discard, and Cancel (Escape); the dialog that asks it
is a page's dialog box (`wrapper::ask_unsaved`). A box whose view goes
before it is answered goes with it: on Linux it is never answered (the
view's dialogs are forgotten as it is destroyed); on the Mac it is
dropped with its panel and answers Cancel, to a view already gone, which
main drops as stale. Either way main's hold on the page ends once the
page's running view is no longer the one that asked (`main.md`, "Closing
with unsaved edits").

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Unsaved {
    SaveAs,
    Discard,
    Cancel,
}

pub struct Question {
    pub heading: String,
    pub text: String,
}

impl Question {
    pub fn of(name: &str) -> Question {
        Question {
            heading: format!("Do you want to save the changes made to \u{201c}{name}\u{201d}?"),
            text: "Your changes will be lost if you don't save them.".to_string(),
        }
    }
}

pub const SAVE_AS: &str = "Save As…";
pub const DISCARD: &str = "Discard";
pub const CANCEL: &str = "Cancel";
```

## A page's copy

`PageText` is what Rust knows of one editor page's text: its `epoch`, the
number of the last whole text Rust sent it.

**Epochs.** A page's edits come in the order it made them, each made on
the text as the page had it after the one before. While Rust applies
every one, the page's text and the buffer stay the same. When Rust
sends the page the whole text (it loaded, Rust refused one of its edits,
or another page changed the file), the edits the page made before that
text came were made on a text Rust no longer has, so they must be
refused, however well-formed each is. So every whole text Rust sends
starts a new epoch (`text`), and the page's later edits carry it. An edit
of an older epoch is stale: it is dropped with no answer, since the text
that replaces it is already on its way. No edit is applied to a text it
wasn't made on. A page that has had no text yet is at epoch 0, which no
text Rust sends has, so nothing it sends before its first text applies.

**What is lost by design.** The page replaces its text with Rust's when
it comes. Whatever the user typed between the refused edit (or another
page's change) and that text arriving, the round trip to Rust and back,
is discarded with it. A refusal comes only from a paste over the cap or
a fault, and another page's change only from editing one file in two
places at once, so this is rare; the page never sends half a character
(`assets/editor/editor.html`, `whole`).

```rust
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct PageText {
    epoch: u64,
}

impl PageText {
    pub fn epoch(&self) -> u64 {
        self.epoch
    }

    pub fn text(&mut self, buffer: &Buffer) -> ToEditor {
        self.epoch += 1;
        ToEditor::Text { text: buffer.text.clone(), epoch: self.epoch }
    }
}
```

## Answering the page

`answer` is what Rust does with one of the page's messages, given as it
was read: `None` for one that didn't read.

- `ready`: the page has loaded, and is sent the text (a page loaded
  again, after its web process ended, is sent it again);
- an edit applied: `Changed`, since the page already shows it, but the
  file's other pages and its split preview don't;
- a stale edit: nothing (above);
- any other refused edit, and a message that didn't read: the text,
  in a new epoch. The page sends only edits, `ready` and its buttons, so
  a message that doesn't read was meant as one of them, whatever made it
  unreadable: over the size a message may have, or not JSON that reads
  as text (a string holding half of a character of two code units, which
  JSON allows and serde refuses). Dropping it with no answer would leave
  the page's text changed and Rust's not, and edits after it could pass
  every check while the two differ (an edit that changes no length, a
  paste over a selection as long as itself). So anything from the page
  is applied, stale, or answered with Rust's text;
- a button: `Asked`, for main. `ask` is which a message is, if it is
  one: main asks it of a message that comes before there is a text.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Answer {
    Nothing,
    Changed,
    Send(ToEditor),
    Asked(Ask),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Ask {
    Edit,
    Preview,
    Split,
    SaveAs,
}

impl PageText {
    pub fn answer(&mut self, buffer: &mut Buffer, message: Option<EditorMessage>) -> Answer {
        let Some(message) = message else { return Answer::Send(self.text(buffer)) };
        if let Some(ask) = message.ask() {
            return Answer::Asked(ask);
        }
        match message {
            EditorMessage::Edit { epoch, .. } if epoch != self.epoch || self.epoch == 0 => Answer::Nothing,
            EditorMessage::Edit { at, remove, insert, length, .. } => match buffer.edit(at, remove, &insert, length) {
                Ok(()) => Answer::Changed,
                Err(_) => Answer::Send(self.text(buffer)),
            },
            _ => Answer::Send(self.text(buffer)),
        }
    }
}

impl EditorMessage {
    pub fn ask(&self) -> Option<Ask> {
        match self {
            EditorMessage::ShowEdit {} => Some(Ask::Edit),
            EditorMessage::ShowPreview {} => Some(Ask::Preview),
            EditorMessage::Split {} => Some(Ask::Split),
            EditorMessage::SaveAs {} => Some(Ask::SaveAs),
            EditorMessage::Ready {} | EditorMessage::Edit { .. } => None,
        }
    }
}
```

## What the page is sent

The page is sent the text (`Text`, above) and its bar's state (`Bar`):
which mode its page is in (`edit`, `preview`, or `split` for a split's
editor, E7), and which buttons act. In a split, Edit and Preview are
greyed and Split unsplits (E7). Split is greyed when the lane holds three
pages already (E7), unless it would unsplit. Save As… acts in every
mode (`save_as`), a file whose text couldn't be read included, since
pressing it reads the file again, as ⌘S / Ctrl+S and the menus' item do
(`main.md`, "Save As"); it is greyed only until the page is first sent
its bar.
`notice` is a line the bar shows, or empty: that the file is too large to
edit, or couldn't be read.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Bar {
    pub mode: &'static str,
    pub toggle: bool,
    pub split: bool,
    pub save_as: bool,
    pub notice: String,
}

impl Bar {
    pub fn of(mode: Mode, room: bool, notice: &str) -> Bar {
        let (name, toggle, split) = match mode {
            Mode::Edit => ("edit", true, room),
            Mode::Preview | Mode::SplitPreview => ("preview", true, room),
            Mode::SplitEdit => ("split", false, true),
        };
        Bar { mode: name, toggle, split, save_as: true, notice: notice.to_string() }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ToEditor {
    Text { text: String, epoch: u64 },
    Bar(Bar),
}
```

`script` is each as the page's own call, `window.makoEditor.text` or
`.bar`. The text goes as a JSON string, which is a JavaScript string
literal too (JSON is a subset of JavaScript since ES2019, line and
paragraph separators included), so nothing in the text can end it.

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
            ToEditor::Bar(bar) => {
                let call = serde_json::to_string(bar).expect("strings and booleans");
                format!("window.makoEditor && window.makoEditor.bar({call});")
            }
        }
    }
}
```

## When a split's preview renders

The preview beside an editor in a split redraws as the text changes (E2,
the Human, 2026-12-04, kept for the split on 2026-12-05): on every
change, with at most one render running; changes made while one runs
make exactly one more render when it ends, of the text as it is then; and
no timer, no pause, no debounce (D57). `Renders` is that rule for one
preview. `changed` says whether to start a render now; `ended`, called
when a render ends, whether to start the one more. Each is the whole
state: a render running, and whether a change came during it.

An unsplit preview renders when the user switches to it (E7), never as
the text changes, so it has no `Renders`.

```rust
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct Renders {
    running: bool,
    again: bool,
}

impl Renders {
    pub fn changed(&mut self) -> bool {
        if self.running {
            self.again = true;
            return false;
        }
        self.running = true;
        true
    }

    pub fn ended(&mut self) -> bool {
        if self.again {
            self.again = false;
            return true;
        }
        self.running = false;
        false
    }

    pub fn running(&self) -> bool {
        self.running
    }
}
```
