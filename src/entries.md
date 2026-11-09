# Entries: the navigator's model

The navigator is the list in the menu pane: the user's pages and terminals,
in the user's order, some of them in folders. This module is that list as
data, together with the rules for which entry is shown, which entries are
running, and how the list is saved (D25, D29 to D33). It holds no views.
`main.rs` calls into it when the user clicks, closes, deletes or types
something, and gets back a description of what to do to the views, which it
then carries out.

The rules it implements:

- **Shown.** The shown entry is the one clicked last (D29). One entry is shown
  at a time.
- **Open.** An entry clicked since launch keeps running while hidden (D30).
  An entry not clicked since launch is listed but not loaded.
- **Close and delete.** Closing stops an entry and keeps it in the list;
  deleting removes it from the list.
- **Ending by itself.** An entry can also end by itself, as a terminal does
  when its shell ends. It stops as on close, but nothing is opened or made to
  replace it, so afterwards nothing may be shown (D53).
- **Terminals.** There can be several (D32). At launch one is made if none
  exists, and a terminal is shown (D23).
- **Typing a URL over a terminal.** A URL typed while a terminal is shown
  makes a new page entry rather than replacing the terminal (D33).
- **The file.** The list is saved as `navigator.toml` (D31): a format version,
  then one `[[entry]]` table per entry, in the user's order.

The model is plain Rust with serde and toml, so every rule above is tested
without a window (the tests are in `entries.tests.md`).

```rust
use std::collections::HashSet;

use serde::{Deserialize, Serialize};
```

## Limits

`FORMAT_VERSION` is the only version this code reads or writes. A file with
any other version is reported as damaged rather than guessed at.

Titles and URLs come from web pages, so they are bounded before they are
kept: a title to 200 characters and a URL to 8 KiB. The title limit counts
characters, so truncating it never splits one; the URL limit counts bytes.
What happens at each limit differs, and is described with `set_title` and
`set_url` below.

```rust
pub const FORMAT_VERSION: u32 = 1;
pub const MAX_TITLE_CHARS: usize = 200;
pub const MAX_URL: usize = 8 * 1024;
```

## An entry

An entry is a page or a terminal. In the file, the kind is written in lower
case (`kind = "page"`, `kind = "terminal"`).

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Page,
    Terminal,
}
```

Each entry has an id, a title, a URL, its kind and its folder. The id is how
every other part of the browser refers to the entry, in messages from the
pane as much as here; its format is fixed by `valid_id` at the end of this
file. The URL may be left out of the file (a terminal has none, and a new
page starts without one) and so may the folder, which is a folder's name, or
empty for the top level. The id, title and kind are required. A key the
format doesn't define makes the entry, and so the file, damaged
(`deny_unknown_fields`), rather than being dropped on the next save.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Entry {
    pub id: String,
    pub title: String,
    #[serde(default)]
    pub url: String,
    pub kind: Kind,
    #[serde(default)]
    pub folder: String,
}
```

## The file

The file is a version and the entries, in order. Each entry is written as an
`[[entry]]` table, so the field is renamed from the plural; a file with no
entries at all is a valid, empty navigator. Unknown top-level keys are
refused, as for entries.

```rust
#[derive(Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct File {
    version: u32,
    #[serde(default, rename = "entry")]
    entries: Vec<Entry>,
}
```

A file that can't be used is reported as `Damaged`, with a description of
what is wrong. This module only reports it; `main.rs` decides what to do,
which is to keep the damaged file aside under another name and start with an
empty navigator, so nothing the user saved is overwritten (D31).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Damaged(pub String);
```

## Effects

Every change that can affect the views returns `Effects`, a description of
what the browser must do to its views:

- `open`: entries whose view must be created, because they were clicked for
  the first time since launch, or clicked again after being closed.
- `stop`: entries whose view must be destroyed.
- `show`: the entry to show, only if the shown entry changed. `None` means
  "leave what is shown alone", not "show nothing".

```rust
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Effects {
    pub open: Vec<String>,
    pub stop: Vec<String>,
    pub show: Option<String>,
}
```

## The navigator

`Entries` is the whole model. Besides the list, which is all that is saved,
it keeps what exists only while the browser runs:

- `next`: the number the next new id will use.
- `shown`: the shown entry's id, if any.
- `open`: the ids of the entries that are running.
- `history`: the ids of clicked entries, each at most once, most recent last.
  It is how the model finds what to show when the shown entry stops.

`Default` gives an empty navigator with nothing shown; `next` then starts at
0, which `new_id` treats as 1.

```rust
#[derive(Debug, Default)]
pub struct Entries {
    list: Vec<Entry>,
    next: u64,
    shown: Option<String>,
    open: HashSet<String>,
    history: Vec<String>,
}
```

### Reading and writing the file

`from_toml` reads the text of `navigator.toml`. Besides what serde checks (the
TOML syntax, the fields and the kinds), it refuses an unknown version, and an
id that is malformed or used twice, since every other operation finds entries
by id.

New ids continue from the highest number in the file, so a new entry never
takes the id of an entry in the file. The ids are known to be valid by then,
so slicing off the `e` and parsing the rest always succeeds; `filter_map`
only makes that explicit. An empty file gives `next = 1`. An entry deleted
before the file was last saved is not in it, so its id can be given out again
after the browser restarts.

Nothing is open or shown after reading; that is `launch`'s job.

```rust
impl Entries {
    pub fn from_toml(text: &str) -> Result<Entries, Damaged> {
        let file: File = toml::from_str(text).map_err(|e| Damaged(e.message().to_string()))?;
        if file.version != FORMAT_VERSION {
            return Err(Damaged(format!("unknown format version {}", file.version)));
        }
        let mut ids = HashSet::new();
        for e in &file.entries {
            if !valid_id(&e.id) || !ids.insert(e.id.clone()) {
                return Err(Damaged(format!("bad or repeated entry id {:?}", e.id)));
            }
        }
        let next = file.entries.iter().filter_map(|e| e.id[1..].parse::<u64>().ok()).max().map_or(1, |n| n + 1);
        Ok(Entries { list: file.entries, next, ..Default::default() })
    }
```

`to_toml` writes the list back in the same format, version first. The data
is only strings and an enum, so serializing it is not expected to fail, and
the `expect` treats a failure as a bug. Only the
list is saved: which entries were open or shown is not, so every launch
starts with nothing running but the terminal `launch` shows.

```rust
    pub fn to_toml(&self) -> String {
        let file = File { version: FORMAT_VERSION, entries: self.list.clone() };
        toml::to_string(&file).expect("navigator serializes")
    }
```

### Looking things up

The list in order, one entry by id, the shown entry, and whether an entry is
running.

```rust
    pub fn list(&self) -> &[Entry] {
        &self.list
    }

    pub fn get(&self, id: &str) -> Option<&Entry> {
        self.list.iter().find(|e| e.id == id)
    }

    pub fn shown(&self) -> Option<&Entry> {
        self.shown.as_deref().and_then(|id| self.get(id))
    }

    pub fn is_open(&self, id: &str) -> bool {
        self.open.contains(id)
    }
```

### Making entries

A new id is `e` and the next number. The `max(1)` makes a navigator made with
`Default` start at `e1` rather than `e0`, which `valid_id` would refuse.

```rust
    fn new_id(&mut self) -> String {
        self.next = self.next.max(1);
        let id = format!("e{}", self.next);
        self.next += 1;
        id
    }
```

A new entry always goes at the end of the list, at the top level.

```rust
    fn add(&mut self, kind: Kind, title: &str, url: &str) -> String {
        let id = self.new_id();
        self.list.push(Entry { id: id.clone(), title: title.to_string(), url: url.to_string(), kind, folder: String::new() });
        id
    }
```

### Launch

At launch a terminal is shown (D23): the first terminal in the list, or a new
one if the list has none. Nothing else is opened.

```rust
    pub fn launch(&mut self) -> Effects {
        let terminal = match self.list.iter().find(|e| e.kind == Kind::Terminal) {
            Some(e) => e.id.clone(),
            None => {
                let title = self.terminal_title();
                self.add(Kind::Terminal, &title, "")
            }
        };
        self.show(&terminal)
    }
```

### Showing an entry

`show` is what a click does. An unknown id changes nothing. Otherwise the
entry is opened if it isn't running (and only then is it in `open` of the
effects), moved to the end of the history, and made the shown entry. Clicking
the entry that is already shown and running returns no effects at all.

```rust
    pub fn show(&mut self, id: &str) -> Effects {
        let mut fx = Effects::default();
        if self.get(id).is_none() {
            return fx;
        }
        if self.open.insert(id.to_string()) {
            fx.open.push(id.to_string());
        }
        self.history.retain(|h| h != id);
        self.history.push(id.to_string());
        if self.shown.as_deref() != Some(id) {
            self.shown = Some(id.to_string());
            fx.show = Some(id.to_string());
        }
        fx
    }
```

A new page starts empty, titled "New page", and is shown. A new terminal gets
the next free terminal name and is shown. Both return the new id with the
effects, since the caller needs to know which entry it made.

```rust
    pub fn new_page(&mut self) -> (String, Effects) {
        let id = self.add(Kind::Page, "New page", "");
        let fx = self.show(&id);
        (id, fx)
    }

    pub fn new_terminal(&mut self) -> (String, Effects) {
        let title = self.terminal_title();
        let id = self.add(Kind::Terminal, &title, "");
        let fx = self.show(&id);
        (id, fx)
    }
```

### Where a typed URL goes

When a page is shown, a typed URL navigates that page: the page's id comes
back with no effects, and the caller loads the URL into it. When a terminal
is shown, or nothing is, the URL goes to a new page entry instead, so the
terminal is never replaced (D33). The new page is given the URL here, so
that it loads it when it opens; `set_url`'s length limit applies, so an
over-long URL leaves the new page empty.

```rust
    pub fn typed(&mut self, url: &str) -> (String, Effects) {
        match self.shown() {
            Some(e) if e.kind == Kind::Page => (e.id.clone(), Effects::default()),
            _ => {
                let (id, fx) = self.new_page();
                self.set_url(&id, url);
                (id, fx)
            }
        }
    }
```

### Stopping an entry

There are two ways an entry stops, and they differ only in what is shown
afterwards when the stopped entry was the shown one.

When the user closes an entry, something always replaces it: see
`next_to_show` below.

```rust
    pub fn close(&mut self, id: &str) -> Effects {
        self.stop(id, true)
    }
```

When an entry ends by itself, such as a terminal whose shell ended (D53), the
most recent other entry that is still running is shown, if there is one.
Nothing is opened or made to replace it, so the window may be left showing
nothing.

```rust
    pub fn ended(&mut self, id: &str) -> Effects {
        self.stop(id, false)
    }
```

Both keep the entry in the list and stop it: if it was running, its view is
to be destroyed. It leaves the history, so it is never chosen as the
replacement, and a closed entry stays closed until it is clicked again. If it
was shown, the replacement is shown, which may also open it; the effects of
that `show` are merged into those of the stop.

```rust
    fn stop(&mut self, id: &str, replace: bool) -> Effects {
        let mut fx = Effects::default();
        if self.open.remove(id) {
            fx.stop.push(id.to_string());
        }
        self.history.retain(|h| h != id);
        if self.shown.as_deref() == Some(id) {
            self.shown = None;
            let next = if replace { Some(self.next_to_show(id)) } else { self.last_open(id) };
            if let Some(next) = next {
                let more = self.show(&next);
                fx.open.extend(more.open);
                fx.show = more.show;
            }
        }
        fx
    }
```

### Deleting an entry

Deleting an entry closes it, with everything closing does, and then removes
it from the list. An unknown id changes nothing.

The removals from `open` and the history repeat what `close` already did.

If nothing is shown afterwards, the effects are those of `launch` (a terminal
is shown, made if need be, D23) together with the stop. Closing a shown entry
always shows another, so this happens only when nothing was shown before the
delete, as after a terminal ended by itself with nothing to replace it.

```rust
    pub fn delete(&mut self, id: &str) -> Effects {
        if self.get(id).is_none() {
            return Effects::default();
        }
        let fx = self.close(id);
        self.list.retain(|e| e.id != id);
        self.open.remove(id);
        self.history.retain(|h| h != id);
        if self.shown().is_none() {
            let mut more = self.launch();
            more.stop = fx.stop;
            return more;
        }
        fx
    }
```

### What replaces a closed entry

After the user closes the shown entry, the replacement is, in order of
preference:

1. the most recently clicked other entry that is still running;
2. otherwise another terminal from the list, which is then opened;
3. otherwise a new terminal.

It is never the entry being closed: a closed entry stays closed. Nor is it a
page that hasn't been clicked since launch, since only a terminal is ever
opened to replace one; a page is shown only if it is already running.

```rust
    fn next_to_show(&mut self, leaving: &str) -> String {
        if let Some(prev) = self.last_open(leaving) {
            return prev;
        }
        match self.list.iter().find(|e| e.kind == Kind::Terminal && e.id != leaving) {
            Some(e) => e.id.clone(),
            None => {
                let title = self.terminal_title();
                self.add(Kind::Terminal, &title, "")
            }
        }
    }
```

Searching the history from its end finds the most recent click. An entry is
in the history only once, but it can be there and not running, after
`failed_to_open`, so being in `open` is checked too.

```rust
    fn last_open(&self, leaving: &str) -> Option<String> {
        self.history.iter().rev().find(|h| *h != leaving && self.open.contains(*h)).cloned()
    }
```

### Naming terminals

A terminal is called "Terminal", or "Terminal N" with the smallest N from 2
up that no entry's title already uses. The check is against the current list
only, so the name of a deleted terminal is given out again. Any entry's title
counts, a page's too.

```rust
    fn terminal_title(&self) -> String {
        let used = |t: &str| self.list.iter().any(|e| e.title == t);
        if !used("Terminal") {
            return "Terminal".to_string();
        }
        (2..).map(|n| format!("Terminal {n}")).find(|t| !used(t)).expect("a free name")
    }
```

### When a view couldn't be built

If the browser couldn't build an entry's view, the entry isn't running.
Removing it from `open` means a later click tries again (it comes back in
`open` of the effects), and it is not picked as the replacement for a closed
entry. It stays shown, and stays in the history.

```rust
    pub fn failed_to_open(&mut self, id: &str) {
        self.open.remove(id);
    }
```

### Updating a URL or a title

Both setters return whether anything changed, which is what the caller uses to
decide whether the navigator needs saving. An unknown id is no change.

A URL longer than `MAX_URL` bytes is refused whole, not cut off, and the
entry keeps its old URL. Setting the URL the entry
already has is no change.

```rust
    pub fn set_url(&mut self, id: &str, url: &str) -> bool {
        if url.len() > MAX_URL {
            return false;
        }
        match self.list.iter_mut().find(|e| e.id == id) {
            Some(e) if e.url != url => {
                e.url = url.to_string();
                true
            }
            _ => false,
        }
    }
```

A title is trimmed of surrounding white space and cut to `MAX_TITLE_CHARS`
characters before it is compared, so a long title that keeps arriving counts
as changed only once. A title that is empty after trimming is ignored, and
the entry keeps the title it had.

```rust
    pub fn set_title(&mut self, id: &str, title: &str) -> bool {
        let title: String = title.trim().chars().take(MAX_TITLE_CHARS).collect();
        match self.list.iter_mut().find(|e| e.id == id) {
            Some(e) if !title.is_empty() && e.title != title => {
                e.title = title;
                true
            }
            _ => false,
        }
    }
}
```

## Entry ids

An entry id is `e` followed by 1 to 9 decimal digits, without a leading zero.
So no two spellings name the same number, and the number always fits a
`u64`.
`from_toml` refuses a file with any other id, and `ipc.rs` uses the same
check on ids in messages from the menu pane.

```rust
pub fn valid_id(id: &str) -> bool {
    let digits = id.strip_prefix('e').unwrap_or("");
    (1..=9).contains(&digits.len()) && digits.chars().all(|c| c.is_ascii_digit()) && !digits.starts_with('0')
}
```
