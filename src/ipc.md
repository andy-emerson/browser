# IPC: messages between the trusted views and Rust

The browser's own interface is made of web views: the navigation bar, the
menu pane, and each terminal. These trusted views talk to Rust by posting
JSON strings, and Rust talks back by pushing state to them. This module
defines both directions: the messages each view may send, how they are
parsed, and the state Rust sends.

The rule it implements is D7: every message from a trusted view is parsed
into a closed set before Rust acts on it. A message is either one of the
variants listed here, with fields of the right types and within their
limits, or it is dropped. Anything unknown, malformed or oversized is
dropped silently; the parsers return `None` and the caller does nothing.

Content views, which show websites, have no message bridge at all, so
nothing here is reachable from a website. (That is checked by
`tests/no_bridge.rs`, not here.)

```rust
use serde::{Deserialize, Serialize};
```

## Limits

Every message has a size limit, checked before it is parsed, so a view can't
make Rust parse an arbitrarily large string.

- Messages from the navigation bar and the menu pane are at most 16 KiB.
- A URL in a navigate message is at most the longest URL a page keeps
  (`rows::MAX_URL`).

```rust
pub const MAX_MESSAGE_BYTES: usize = 16 * 1024;
pub const MAX_URL_BYTES: usize = crate::rows::MAX_URL;
```

A terminal sends two kinds of text, with separate limits: typed text
(keystrokes) up to 64 KiB, and pasted text up to 1 MiB. The paste limit is
also given to the terminal page itself (`views::build_terminal` puts it in
`window.ubLimits.maxPaste`), so the page knows the largest paste Rust will
take.

```rust
pub const MAX_TERMINAL_INPUT_BYTES: usize = 64 * 1024;
pub const MAX_PASTE_BYTES: usize = 1024 * 1024;
```

## The messages

Each view has its own enum, so a message one view may send is not accepted
from another: the bar can't send a pane message, and a terminal can't
navigate. All three are read the same way. A message is a JSON object whose
`type` field names the variant in kebab case (`toggle-pane`, `new`),
with the variant's fields beside it. `deny_unknown_fields` drops a message
with any field the variant doesn't have.

### The navigation bar

The bar may say it has loaded and wants the current state (`ready`), ask
for back, forward, reload or stop, open or close the menu pane
(`toggle-pane`), or ask to navigate to what the user typed (`navigate`, with
the typed text as `input`). What the user typed is not yet a URL; turning it
into one is the `address` module's job.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum ChromeMessage {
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
    #[serde(deserialize_with = "no_fields")]
    TogglePane,
    Navigate { input: String },
}
```

### The menu pane

The pane's messages are the navigator's operations on rows (`rows.md`): it
may say it is ready, `select` a row, ask for a `new` terminal, `move` a row
to a place, `pair` a page into a row on a side, `unpair` a row, or `close` a
page. Rows and pages are named by id. Here an id is only checked for its
form; whether it names a row or a page is the navigator's to say.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum PaneMessage {
    #[serde(deserialize_with = "no_fields")]
    Ready,
    Select { row: String },
    #[serde(deserialize_with = "no_fields")]
    New,
    Move { row: String, to: usize },
    Pair { page: String, row: String, side: crate::rows::Side },
    Unpair { row: String },
    Close { page: String },
}
```

### A terminal

A terminal view may say it is ready, and send:

- `input`: keystrokes, written to the shell as they are;
- `resize`: its new size in columns and rows;
- `paste`: text the user pasted, which is checked by `paste.md` before it
  reaches the shell, and refused if it fails;
- `ack`: how many bytes of output the view has drawn. The shell's output is
  paused while too much of it is sent but not yet drawn (the `pty` module), and
  these acknowledgements let it continue.

Only pastes are checked; keystrokes go to the shell unchecked.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum TerminalMessage {
    #[serde(deserialize_with = "no_fields")]
    Ready,
    Input { data: String },
    Resize { cols: u16, rows: u16 },
    Paste { data: String },
    Ack { bytes: u32 },
}
```

The field types do part of the checking: a negative or fractional size or
byte count doesn't fit `u16` or `u32` and the message is dropped.

### Messages without fields

serde's `deny_unknown_fields` on an internally tagged enum covers only the
variants that have fields. A unit variant such as `Ready` would otherwise
accept `{"type":"back","extra":1}` and ignore the extra field. So every
unit variant above is read through `no_fields`, which accepts only an
object with nothing in it besides `type` (serde has already taken `type`
out).

```rust
fn no_fields<'de, D: serde::Deserializer<'de>>(d: D) -> Result<(), D::Error> {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct NoFields {}
    NoFields::deserialize(d).map(|_| ())
}
```

## Parsing

`parse_within` is the common first step for every view. It reads a message
no larger than `max` bytes, or returns `None` to drop it, in three steps:

1. **The size.** A message longer than `max` is dropped before any parsing.
2. **The shape.** A message must be a JSON object with a string `type`.
   serde's internally tagged enums also accept other shapes, such as the
   array `["ready"]` (read as the tag followed by the fields), so the text is
   first parsed into a `serde_json::Value` and its shape checked.
3. **The message.** The message itself is then read from the text again,
   not from the `Value`. Parsing into a `Value` loses things serde would
   reject in the text, such as a repeated key; reading from the text keeps
   those rejections.

```rust
fn parse_within<T: serde::de::DeserializeOwned>(raw: &str, max: usize) -> Option<T> {
    if raw.len() > max {
        return None;
    }
    let value: serde_json::Value = serde_json::from_str(raw).ok()?;
    if !value.get("type").is_some_and(serde_json::Value::is_string) {
        return None;
    }
    serde_json::from_str(raw).ok()
}
```

Each view then has its own parser, which adds the checks its fields need.

The bar's `navigate` is dropped if its input is longer than a URL may be, or
is empty or only whitespace.

```rust
pub fn parse(raw: &str) -> Option<ChromeMessage> {
    let message: ChromeMessage = parse_within(raw, MAX_MESSAGE_BYTES)?;
    if let ChromeMessage::Navigate { input } = &message {
        if input.len() > MAX_URL_BYTES || input.trim().is_empty() {
            return None;
        }
    }
    Some(message)
}
```

A pane message is dropped unless every id it carries has the form the
navigator gives ids (`rows::valid_id`: `e` followed by a number), so it can't
carry a path or other text into Rust as an id.

```rust
pub fn parse_pane(raw: &str) -> Option<PaneMessage> {
    let message: PaneMessage = parse_within(raw, MAX_MESSAGE_BYTES)?;
    let ids: &[&String] = match &message {
        PaneMessage::Ready | PaneMessage::New => &[],
        PaneMessage::Select { row } | PaneMessage::Move { row, .. } | PaneMessage::Unpair { row } => &[row],
        PaneMessage::Pair { page, row, .. } => &[page, row],
        PaneMessage::Close { page } => &[page],
    };
    ids.iter().all(|id| crate::rows::valid_id(id)).then_some(message)
}
```

A terminal's messages are sized differently, because the limits on typed and
pasted text are limits on the text, not on its JSON. In JSON one byte of
text can take six bytes (`\u0001`), so the whole message may be up to six
times the largest paste, plus 1 KiB for the rest of the object; a paste at
the limit then parses even if every character in it is escaped. Once the
message is parsed, the limits are applied to what it holds:

- typed text at most `MAX_TERMINAL_INPUT_BYTES`, and a paste at most
  `MAX_PASTE_BYTES`, measured as UTF-8 after unescaping;
- an acknowledgement of at most `MAX_PASTE_BYTES`;
- a size of 1 to 1000 columns and 1 to 500 rows.

```rust
pub fn parse_terminal(raw: &str) -> Option<TerminalMessage> {
    let message: TerminalMessage = parse_within(raw, 6 * MAX_PASTE_BYTES + 1024)?;
    match &message {
        TerminalMessage::Input { data } if data.len() > MAX_TERMINAL_INPUT_BYTES => None,
        TerminalMessage::Paste { data } if data.len() > MAX_PASTE_BYTES => None,
        TerminalMessage::Ack { bytes } if *bytes as usize > MAX_PASTE_BYTES => None,
        TerminalMessage::Resize { cols, rows } if *cols == 0 || *rows == 0 || *cols > 1000 || *rows > 500 => None,
        _ => Some(message),
    }
}
```

## State pushed to the views

Rust pushes state to the bar and the pane as JSON. They only display it;
nothing in it is a request. Since these types go out and never come in,
they are only `Serialize`.

### The navigation bar

The bar's state uses camelCase names (`canGoBack`), the names the bar's
page reads (`assets/chrome/index.html`).

- `url` is the URL the engine reports, in full. `before`, `domain` and
  `after` are the same URL split for display, so the bar can set the domain
  apart from the rest (D35; the split is made in the `address` module).
- `loading`, `can_go_back` and `can_go_forward` set the bar's buttons.
- `notice` is a short message, such as why a navigation was refused, or
  empty for none.
- `pane_open` is whether the menu pane is open.
- `terminal` is set when the focused page is a terminal, so there is no
  address to display.
- `empty_page` is set when the focused page is an empty new page, so the
  address field asks for an address.
- `nothing_shown` is set when no row is selected, the empty view (D54): the
  address field asks for an address, with a hint.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ChromeState {
    pub url: String,
    pub before: String,
    pub domain: String,
    pub after: String,
    pub loading: bool,
    pub can_go_back: bool,
    pub can_go_forward: bool,
    pub notice: String,
    pub pane_open: bool,
    pub terminal: bool,
    pub empty_page: bool,
    pub nothing_shown: bool,
}
```

### The menu pane

The pane is sent the navigator's rows, each as the pane displays it, and a
notice. A row has its id, its folder (empty for the top level), whether it
is selected, and its left page and right page (`null` for a single row). A
page has its id, its title, a `detail` line (the page's host, or
"Terminal" for a terminal; `main.rs` uses "Empty" for a page with no host
yet), and whether it is running, which the pane shows as a dot. These field
names are single words, so they need no renaming.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PanePage {
    pub id: String,
    pub title: String,
    pub detail: String,
    pub running: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneRow {
    pub id: String,
    pub folder: String,
    pub selected: bool,
    pub left: PanePage,
    pub right: Option<PanePage>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneState {
    pub rows: Vec<PaneRow>,
    pub notice: String,
}
```
