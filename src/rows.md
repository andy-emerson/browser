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

A page is a web page or a terminal.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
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
(a folder's name, or empty for the top level), and one or two pages.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Page {
    pub id: String,
    pub title: String,
    pub url: String,
    pub kind: Kind,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Row {
    pub id: String,
    pub folder: String,
    pub left: Page,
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

```rust
#[derive(Debug)]
pub struct Navigator {}

impl Navigator {
    pub fn new() -> Self {
        todo!()
    }

    pub fn from_rows(rows: Vec<Row>) -> Self {
        todo!()
    }

    pub fn rows(&self) -> &[Row] {
        todo!()
    }

    pub fn selected(&self) -> Option<&str> {
        todo!()
    }

    pub fn focus(&self) -> Side {
        todo!()
    }

    pub fn focused_page(&self) -> Option<&Page> {
        todo!()
    }

    pub fn select(&mut self, row: &str) -> bool {
        todo!()
    }

    pub fn click(&mut self, side: Side) {
        todo!()
    }

    pub fn new_terminal(&mut self) -> String {
        todo!()
    }

    pub fn typed(&mut self, url: &str) -> Typed {
        todo!()
    }

    pub fn move_row(&mut self, row: &str, to: usize) -> bool {
        todo!()
    }

    pub fn pair(&mut self, page: &str, into_row: &str, side: Side) -> bool {
        todo!()
    }

    pub fn unpair(&mut self, row: &str) -> bool {
        todo!()
    }

    pub fn close(&mut self, page: &str) -> bool {
        todo!()
    }
}
```
