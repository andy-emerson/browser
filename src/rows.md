# Rows: the navigator's model

The navigator is the list in the menu pane: rows, in the user's order, each
holding one or two pages, a page being a web page or a terminal (D37). This
module is that list as data, together with the rules for which row is
selected, which half of it has the focus, and how the user rearranges it.
It holds no views, and it replaces `entries` once M3 wires it in.

The rules it implements:

- **Rows.** A row holds one or two pages, never more. Its left page is
  always there; its right page is optional, so a row can't be empty either.
  Left in the row is left on screen (D37).
- **Selection.** At most one row is selected and shown. A new navigator, and
  one loaded from the file, has none selected: the empty view (D54).
- **Focus.** The focus is the left or right half of the selected row, the
  half clicked last. A single-page row counts as both sides. Selecting
  another row puts the focus on its left. The focus is runtime state only and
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

An operation given an id it doesn't know changes nothing and reports false.

The tests are in `rows.tests.md`.

## Pages and rows

A page is a web page or a terminal. In the file, the kind is written in lower
case, as in `entries`.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Page,
    Terminal,
}
```

The two halves of a row.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Side {
    Left,
    Right,
}
```

A page has an id, a title, a URL and its kind. A row has an id, its folder
(a folder's name, or empty for the top level), and one or two pages. They
are written to the file as they are, so every field is required but the
right page, and a key the format doesn't define makes the file damaged
(`deny_unknown_fields`), as in `entries`.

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

A new id is `e` and the next number, for rows and pages alike, so it is
always one `ipc` accepts (`entries::valid_id`). Loaded, `next` starts above
the highest number among the ids of that form, so no new id repeats a
present one; ids of other forms can't collide with it. Past `e999999999` the
ids would no longer be valid, which a billion new pages would take.

```rust
impl Navigator {
    pub fn new() -> Self {
        Navigator::from_rows(Vec::new())
    }

    pub fn from_rows(rows: Vec<Row>) -> Self {
        let next = rows
            .iter()
            .flat_map(|r| [&r.id, &r.left.id].into_iter().chain(r.right.as_ref().map(|p| &p.id)))
            .filter(|id| crate::entries::valid_id(id))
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
        self.rows.iter().position(|r| r.left.id == page || r.right.as_ref().is_some_and(|p| p.id == page))
    }

    fn is_selected(&self, row: &str) -> bool {
        self.selected.as_ref().is_some_and(|(s, _)| s == row)
    }
```

What is shown. With the focus on the right of a single-page row, its only
page is the focused one.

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
        let (row, side) = self.selected.as_ref()?;
        let r = &self.rows[self.index(row)?];
        Some(match (side, &r.right) {
            (Side::Right, Some(p)) => p,
            _ => &r.left,
        })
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
    }
```

New and a typed URL with nothing selected both add a single row at the end,
at the top level, selected, and return its page's id. A navigated page keeps
its id; the same match as in `focused_page` picks it.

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
        let Some((row, side)) = &self.selected else {
            return Typed::NewRow { page: self.push(Kind::Page, url) };
        };
        let r = self.rows.iter_mut().find(|r| &r.id == row).expect("the selected row exists");
        let p = match (side, &mut r.right) {
            (Side::Right, Some(p)) => p,
            _ => &mut r.left,
        };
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
left behind ends up on the left; from a single-page row, the row goes.

```rust
    fn take(&mut self, i: usize, page: &str) -> Page {
        let row = &mut self.rows[i];
        match row.right.take() {
            Some(p) if p.id == page => p,
            Some(p) => std::mem::replace(&mut row.left, p),
            None => self.rows.remove(i).left,
        }
    }
```

Pairing. If the page's old row was selected, the selection follows the page
when that row disappears, and stays on the row, focused on Left, when it was
a pair. Removing the old row moves the target up by one if it came after.

```rust
    pub fn pair(&mut self, page: &str, into_row: &str, side: Side) -> bool {
        let (Some(from), Some(into)) = (self.row_of(page), self.index(into_row)) else { return false };
        if from == into || self.rows[into].right.is_some() || self.rows[from].folder != self.rows[into].folder {
            return false;
        }
        let from_id = self.rows[from].id.clone();
        let single = self.rows[from].right.is_none();
        let p = self.take(from, page);
        let t = &mut self.rows[into - usize::from(single && from < into)];
        t.right = Some(match side {
            Side::Left => std::mem::replace(&mut t.left, p),
            Side::Right => p,
        });
        if self.is_selected(&from_id) {
            self.selected = Some(if single { (into_row.to_string(), side) } else { (from_id, Side::Left) });
        }
        true
    }

    pub fn unpair(&mut self, row: &str) -> bool {
        let Some(i) = self.index(row) else { return false };
        let Some(right) = self.rows[i].right.take() else { return false };
        let new = Row { id: self.new_id(), folder: self.rows[i].folder.clone(), left: right, right: None };
        self.rows.insert(i + 1, new);
        if self.is_selected(row) {
            self.selected = Some((row.to_string(), Side::Left));
        }
        true
    }

    pub fn close(&mut self, page: &str) -> bool {
        let Some(i) = self.row_of(page) else { return false };
        if self.rows[i].right.is_none() && self.is_selected(&self.rows[i].id) {
            self.selected = None;
        }
        self.take(i, page);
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

A version-1 file (D31) is read as one row per entry, the entry becoming the
row's left page, with the entry's folder as the row's. Its entries are
checked as `entries` checks them. Each converted row gets a fresh id.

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

`from_toml` reads version 1 through `entries::Entries::from_toml`, so it is
checked exactly as `entries` checks it, and gives the rows ids only after
`from_rows` has counted the page ids, so a row's new id is no page's. For
version 2, besides what serde checks, every id, row or page, must be one
`entries::valid_id` accepts and used once, since every operation finds rows
and pages by id. `from_rows` leaves nothing selected.

```rust
impl Navigator {
    pub fn from_toml(text: &str) -> Result<Navigator, Damaged> {
        match toml::from_str::<Version>(text).map_err(damaged)?.version {
            1 => {
                let entries = crate::entries::Entries::from_toml(text).map_err(|e| Damaged(e.0))?;
                let rows = entries.list().iter().map(|e| {
                    let kind = match e.kind {
                        crate::entries::Kind::Page => Kind::Page,
                        crate::entries::Kind::Terminal => Kind::Terminal,
                    };
                    let left = Page { id: e.id.clone(), title: e.title.clone(), url: e.url.clone(), kind };
                    Row { id: String::new(), folder: e.folder.clone(), left, right: None }
                });
                let mut n = Navigator::from_rows(rows.collect());
                for i in 0..n.rows.len() {
                    n.rows[i].id = n.new_id();
                }
                Ok(n)
            }
            2 => {
                let file: File = toml::from_str(text).map_err(damaged)?;
                let mut ids = std::collections::HashSet::new();
                for r in &file.rows {
                    for id in [&r.id, &r.left.id].into_iter().chain(r.right.as_ref().map(|p| &p.id)) {
                        if !crate::entries::valid_id(id) || !ids.insert(id) {
                            return Err(Damaged(format!("bad or repeated id {id:?}")));
                        }
                    }
                }
                Ok(Navigator::from_rows(file.rows))
            }
            v => Err(Damaged(format!("unknown format version {v}"))),
        }
    }
```

`to_toml` writes version 2, version first, and only the rows. The data is
only strings and an enum, so the `expect` treats a failure as a bug.

```rust
    pub fn to_toml(&self) -> String {
        toml::to_string(&File { version: 2, rows: self.rows.clone() }).expect("navigator serializes")
    }
}
```
