# Rows: the navigator's model

The navigator is the list in the menu pane: rows, in the user's order, each
holding one or two pages, a page being a web page or a terminal (D37). This
module is that list as data, together with the rules for which row is
selected, which half of it has the focus, and how the user rearranges it.
It holds no views: `main.rs` builds and places them from what it says.

The rules it implements:

- **Rows.** A row holds one or two pages, never more. Its left page is
  always there; its right page is optional, so a row can't be empty either.
  Left in the row is left on screen (D37).
- **Selection.** At most one row is selected and shown. A new navigator, and
  one loaded from the file, has none selected: the empty view (D54).
- **Focus.** The focus is the left or right half of the selected row, the
  half clicked last. A single-page row counts as both sides, and its focus
  is Left. Selecting another row puts the focus on its left; pairing a page
  into the selected row puts it on the dropped page. The focus is runtime state only and
  is never saved (D38).
- **New.** New makes a terminal in a new row at the end, selects it, and
  focuses it (D43).
- **A typed URL.** With a row selected, a typed URL navigates the focused
  page, even a terminal, which then becomes a web page (D42). With none
  selected, it makes a new page row at the end, selected and focused.
- **Rearranging.** A row can be moved to another place in the list. A page can
  be paired into a single-page row on either side, leaving its old row; a
  pair can be unpaired into two rows, left first (D40). Pairing works only
  within a folder until folders are managed (G15).
- **Closing.** Closing removes a page. A row left empty disappears, and if it
  was the selected row nothing is selected afterwards (D41, D54).
- **Ids.** Every page and every row has an id unique among the current rows.
  A new id never repeats one already present.
- **Titles and URLs** come from web pages, so they are bounded before they
  are kept.

An operation given an id it doesn't know changes nothing and reports false.

The tests are in `rows.tests.md`.

## Pages and rows

A page is a web page or a terminal. In the file, the kind is written in lower
case.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Page,
    Terminal,
}
```

The two halves of a row. The pane names a side in lower case (`ipc.md`).

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Side {
    Left,
    Right,
}
```

A page has an id, a title, a URL and its kind. A row has an id, its folder
(a folder's name, or empty for the top level), and one or two pages. They
are written to the file as they are, so every field is required but the
right page, and a key the format doesn't define makes the file damaged
(`deny_unknown_fields`).

```rust
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Page {
    pub id: String,
    pub title: String,
    pub url: String,
    pub kind: Kind,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Row {
    pub id: String,
    pub folder: String,
    pub left: Page,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub right: Option<Page>,
}
```

`pages` gives a row's pages, left first, and `ids` every id a row holds, its
own first.

```rust
impl Row {
    pub fn pages(&self) -> impl Iterator<Item = &Page> {
        std::iter::once(&self.left).chain(&self.right)
    }

    fn ids(&self) -> impl Iterator<Item = &String> {
        std::iter::once(&self.id).chain(self.pages().map(|p| &p.id))
    }
}
```

## Ids

An id is `e` followed by 1 to 9 decimal digits, without a leading zero, so
no two spellings name the same number, and the number always fits a `u64`.
The file is refused with any other id, and `ipc.rs` uses the same check on
ids in messages from the menu pane.

```rust
pub fn valid_id(id: &str) -> bool {
    let digits = id.strip_prefix('e').unwrap_or("");
    (1..=9).contains(&digits.len()) && digits.chars().all(|c| c.is_ascii_digit()) && !digits.starts_with('0')
}
```

## Where a typed URL went

`typed` says which page the URL went to: the focused page, or a new page in a
new row.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Typed {
    Navigated { page: String },
    NewRow { page: String },
}
```

## The navigator

The navigator holds the rows, the selected row's id with the side that has
the focus, and the number the next new id will use. The selection and the
focus are one `Option`, so with nothing selected there is no focus to go
stale, and `focus()` says Left.

```rust
#[derive(Debug)]
pub struct Navigator {
    rows: Vec<Row>,
    selected: Option<(String, Side)>,
    next: u64,
}
```

A new id is `e` and the next number, for rows and pages alike. Loaded,
`next` starts above the highest number among the ids of that form, so no new
id repeats a present one; ids of other forms can't collide with it. `ipc`
accepts an id (`valid_id`) only while its number has at most nine digits,
so it is the highest loaded id that decides how far new ids stay valid. A
file whose highest id leaves no room for a new row's two ids is refused
when it is read (`from_toml`, B12).

```rust
impl Navigator {
    pub fn new() -> Self {
        Navigator::from_rows(Vec::new())
    }

    pub fn from_rows(rows: Vec<Row>) -> Self {
        let next = rows
            .iter()
            .flat_map(Row::ids)
            .filter(|id| valid_id(id))
            .filter_map(|id| id[1..].parse::<u64>().ok())
            .max()
            .map_or(1, |n| n + 1);
        Navigator { rows, selected: None, next }
    }

    fn new_id(&mut self) -> String {
        self.next += 1;
        format!("e{}", self.next - 1)
    }

    fn index(&self, row: &str) -> Option<usize> {
        self.rows.iter().position(|r| r.id == row)
    }

    fn row_of(&self, page: &str) -> Option<usize> {
        self.rows.iter().position(|r| r.pages().any(|p| p.id == page))
    }

    fn is_selected(&self, row: &str) -> bool {
        self.selected.as_ref().is_some_and(|(s, _)| s == row)
    }
```

After any change to the rows or the focus, `refocus` applies the focus rule
in one place: a selected row that has gone leaves nothing selected, and a
selected single row is focused on Left. So the selected row always exists,
which `focus_at` relies on, and Right is focused only in a pair.

```rust
    fn refocus(&mut self) {
        self.selected = self.selected.take().and_then(|(row, side)| {
            let pair = self.rows[self.index(&row)?].right.is_some();
            Some((row, if pair { side } else { Side::Left }))
        });
    }

    fn focus_at(&self) -> Option<(usize, Side)> {
        let (row, side) = self.selected.as_ref()?;
        Some((self.index(row).expect("the selected row exists"), *side))
    }
}
```

`half` picks a row's page on a side, for reading and for writing alike.

```rust
fn half<T>(side: Side, left: T, right: Option<T>) -> T {
    match (side, right) {
        (Side::Right, Some(p)) => p,
        _ => left,
    }
}

impl Navigator {
```

What is shown.

```rust
    pub fn rows(&self) -> &[Row] {
        &self.rows
    }

    pub fn selected(&self) -> Option<&str> {
        self.selected.as_ref().map(|(row, _)| row.as_str())
    }

    pub fn focus(&self) -> Side {
        self.selected.as_ref().map_or(Side::Left, |(_, side)| *side)
    }

    pub fn focused_page(&self) -> Option<&Page> {
        let (i, side) = self.focus_at()?;
        let r = &self.rows[i];
        Some(half(side, &r.left, r.right.as_ref()))
    }

    pub fn select(&mut self, row: &str) -> bool {
        let known = self.index(row).is_some();
        if known {
            self.selected = Some((row.to_string(), Side::Left));
        }
        known
    }

    pub fn click(&mut self, side: Side) {
        if let Some((_, focus)) = &mut self.selected {
            *focus = side;
        }
        self.refocus();
    }

    pub fn page(&self, id: &str) -> Option<&Page> {
        self.rows.iter().flat_map(Row::pages).find(|p| p.id == id)
    }
}
```

## Titles and URLs

A page's title and URL come from the page, through its view. A title is
kept to 200 characters, counted as characters so cutting never splits one,
and a URL to 8 KiB, counted in bytes.

```rust
pub const MAX_TITLE_CHARS: usize = 200;
pub const MAX_URL: usize = 8 * 1024;
```

Both setters return whether anything changed. An unknown id is no change. A
URL over the limit is refused whole, not cut, and the page keeps its old
one. A title is trimmed and cut before it is compared, so a long title that
keeps arriving counts as changed only once, and one that is empty after
trimming is ignored.

```rust
impl Navigator {
    fn page_mut(&mut self, id: &str) -> Option<&mut Page> {
        self.rows.iter_mut().flat_map(|r| std::iter::once(&mut r.left).chain(&mut r.right)).find(|p| p.id == id)
    }

    pub fn set_url(&mut self, id: &str, url: &str) -> bool {
        match self.page_mut(id) {
            Some(p) if url.len() <= MAX_URL && p.url != url => {
                p.url = url.to_string();
                true
            }
            _ => false,
        }
    }

    pub fn set_title(&mut self, id: &str, title: &str) -> bool {
        let title: String = title.trim().chars().take(MAX_TITLE_CHARS).collect();
        match self.page_mut(id) {
            Some(p) if !title.is_empty() && p.title != title => {
                p.title = title;
                true
            }
            _ => false,
        }
    }
```

New and a typed URL with nothing selected both add a single row at the end,
at the top level, selected, and return its page's id. A navigated page keeps
its id; `half` picks it, as in `focused_page`.

```rust
    fn push(&mut self, kind: Kind, url: &str) -> String {
        let page = self.new_id();
        let id = self.new_id();
        let left = Page { id: page.clone(), title: String::new(), url: url.to_string(), kind };
        self.rows.push(Row { id: id.clone(), folder: String::new(), left, right: None });
        self.selected = Some((id, Side::Left));
        page
    }

    pub fn new_terminal(&mut self) -> String {
        self.push(Kind::Terminal, "")
    }

    pub fn typed(&mut self, url: &str) -> Typed {
        let Some((i, side)) = self.focus_at() else {
            return Typed::NewRow { page: self.push(Kind::Page, url) };
        };
        let r = &mut self.rows[i];
        let p = half(side, &mut r.left, r.right.as_mut());
        *p = Page { id: p.id.clone(), title: String::new(), url: url.to_string(), kind: Kind::Page };
        Typed::Navigated { page: p.id.clone() }
    }

    pub fn move_row(&mut self, row: &str, to: usize) -> bool {
        let Some(i) = self.index(row) else { return false };
        let r = self.rows.remove(i);
        self.rows.insert(to.min(self.rows.len()), r);
        true
    }
```

Taking a page out of row `i`, for pairing and closing: from a pair, the page
left behind ends up on the left; from a single-page row, the row goes. It
returns the page and whether the row went; nothing else works that out.

```rust
    fn take(&mut self, i: usize, page: &str) -> (Page, bool) {
        let row = &mut self.rows[i];
        match row.right.take() {
            Some(p) if p.id == page => (p, false),
            Some(p) => (std::mem::replace(&mut row.left, p), false),
            None => (self.rows.remove(i).left, true),
        }
    }
```

Pairing. If the target row is selected, or the page's old row was selected
and disappears, the selection is the target, focused on the dropped page. If
the old row was a selected pair, the selection stays on it, now a single
row. Removing the old row moves the target up by one if it came after.

```rust
    pub fn pair(&mut self, page: &str, into_row: &str, side: Side) -> bool {
        let (Some(from), Some(into)) = (self.row_of(page), self.index(into_row)) else { return false };
        if from == into || self.rows[into].right.is_some() || self.rows[from].folder != self.rows[into].folder {
            return false;
        }
        let from_id = self.rows[from].id.clone();
        let (p, gone) = self.take(from, page);
        let t = &mut self.rows[into - usize::from(gone && from < into)];
        t.right = Some(match side {
            Side::Left => std::mem::replace(&mut t.left, p),
            Side::Right => p,
        });
        if self.is_selected(into_row) || (gone && self.is_selected(&from_id)) {
            self.selected = Some((into_row.to_string(), side));
        }
        self.refocus();
        true
    }

    pub fn unpair(&mut self, row: &str) -> bool {
        let Some(i) = self.index(row) else { return false };
        let Some(right) = self.rows[i].right.take() else { return false };
        let new = Row { id: self.new_id(), folder: self.rows[i].folder.clone(), left: right, right: None };
        self.rows.insert(i + 1, new);
        self.refocus();
        true
    }

    pub fn close(&mut self, page: &str) -> bool {
        let Some(i) = self.row_of(page) else { return false };
        self.take(i, page);
        self.refocus();
        true
    }
}
```

## The file

The rows are saved as `navigator.toml`, version 2 (D44): a `version`, then
one `[[row]]` table per row, in order, each with an `id`, a `folder`, a
`left` page and an optional `right` page, a page being an `id`, a `title`, a
`url` and a `kind` (`page` or `terminal`). The selection, the focus and the
divider are not saved, so the file changes only when the rows do.

A version-1 file (D31), from before M3, is read as one row per entry, the
entry becoming the row's left page, with the entry's folder as the row's.
Each converted row gets a fresh id: the lowest numbers no entry uses, so
the conversion itself never brings the ids nearer their last valid one.
Nothing writes version 1 any more.

A file that can't be used is `Damaged`, with what is wrong. This module only
reports it; `main.rs` keeps the file aside (D31).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Damaged(pub String);
```

The version is read first, ignoring the rest, to choose the format. A
version-2 file is the version and the rows, each written as a `[[row]]`
table; unknown top-level keys are refused.

```rust
pub const FORMAT_VERSION: u32 = 2;

#[derive(Deserialize)]
struct Version {
    version: u32,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct File {
    version: u32,
    #[serde(default, rename = "row")]
    rows: Vec<Row>,
}

fn damaged(e: toml::de::Error) -> Damaged {
    Damaged(e.message().to_string())
}
```

A version-1 file is the version and its entries, each an `[[entry]]`
table. An entry has an id, a title, a URL, its kind and its folder; the URL
and the folder may be left out, and are then empty. Unknown keys are refused
here too. The version is already known when this is read, so its field is
not kept.

```rust
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Version1 {
    #[serde(rename = "version")]
    _version: u32,
    #[serde(default, rename = "entry")]
    entries: Vec<Entry>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Entry {
    id: String,
    title: String,
    #[serde(default)]
    url: String,
    kind: Kind,
    #[serde(default)]
    folder: String,
}
```

Besides what serde checks, every id read must be one `valid_id` accepts and
used once, since every operation finds rows and pages by id.

```rust
fn check_ids<'a>(ids: impl Iterator<Item = &'a String>) -> Result<(), Damaged> {
    let mut seen = std::collections::HashSet::new();
    for id in ids {
        if !valid_id(id) || !seen.insert(id) {
            return Err(Damaged(format!("bad or repeated id {id:?}")));
        }
    }
    Ok(())
}
```

A navigator must be able to go on from what it read: a new row takes two
ids, its page's and its own, and both must be ones `valid_id` accepts, or
the saved file would not read again (B12). `continues` refuses a navigator
whose next two ids would not both be valid, which is a file holding
`e999999998` or `e999999999`. Such a file is damaged, like any other the
browser can't use (D31).

```rust
const LAST_ID: u64 = 999_999_999;

fn continues(n: Navigator) -> Result<Navigator, Damaged> {
    if n.next + 1 > LAST_ID {
        return Err(Damaged(format!("id e{} leaves no room for new ids", n.next - 1)));
    }
    Ok(n)
}
```

`from_toml` checks a version-1 file's page ids, then gives each converted
row the lowest number no page and no earlier row uses, so a row's new id is
no page's. A version-2 file has every id checked, row or page. `from_rows`
leaves nothing selected.

```rust
impl Navigator {
    pub fn from_toml(text: &str) -> Result<Navigator, Damaged> {
        match toml::from_str::<Version>(text).map_err(damaged)?.version {
            1 => {
                let file: Version1 = toml::from_str(text).map_err(damaged)?;
                let mut rows: Vec<Row> = file
                    .entries
                    .into_iter()
                    .map(|e| {
                        let left = Page { id: e.id, title: e.title, url: e.url, kind: e.kind };
                        Row { id: String::new(), folder: e.folder, left, right: None }
                    })
                    .collect();
                check_ids(rows.iter().map(|r| &r.left.id))?;
                let used: std::collections::HashSet<u64> =
                    rows.iter().filter_map(|r| r.left.id[1..].parse().ok()).collect();
                let mut free = (1..).filter(|n| !used.contains(n));
                for row in &mut rows {
                    row.id = format!("e{}", free.next().expect("unbounded"));
                }
                continues(Navigator::from_rows(rows))
            }
            FORMAT_VERSION => {
                let file: File = toml::from_str(text).map_err(damaged)?;
                check_ids(file.rows.iter().flat_map(Row::ids))?;
                continues(Navigator::from_rows(file.rows))
            }
            v => Err(Damaged(format!("unknown format version {v}"))),
        }
    }
```

`to_toml` writes version 2, version first, and only the rows. The data is
only strings and an enum, so the `expect` treats a failure as a bug.

```rust
    pub fn to_toml(&self) -> String {
        toml::to_string(&File { version: FORMAT_VERSION, rows: self.rows.clone() }).expect("navigator serializes")
    }
}
```
