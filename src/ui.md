# UI: where the viewers are, how they look, and what the user controls

This is the UI part of the browser (`WHAT.md`, "The four parts"). It decides
where the viewers are, how they look and what the user controls, and never
what is inside a viewer. It is the library module `ui`: plain Rust with no
window and no web view, so all of it is tested directly (`ui.tests.md`), and
`main.md` wires it to the views.

What the user does arrives in main as an event, and main asks this part
what it means:

1. **The navigator** is the list of rows in the menu pane and the rules for
   changing it: which row is selected, which half has the focus, and how
   rows are made, rearranged and closed. Main calls its operations and
   builds and places the views from what it then holds.
2. **The address field** goes both ways. Text the user typed is shaped
   into a URL to load (`normalize_input`), and the URL the engine reports is
   split for display, with its registrable domain emphasized (`display`).
3. **The layout** turns the window's size, whether the pane is open, and
   what the selected row holds into a rectangle for each view
   (`arrange`), and turns a drag of the divider into the split's new ratio
   (`ratio_at`).
4. **The messages** from the navigation bar and the menu pane are parsed
   into a closed set before main acts on them (`parse`, `parse_pane`,
   `parse_launcher`). A
   terminal's messages are the viewer's (`viewer.md`), read the same way.
5. **The state sent back** to the bar and the pane is what they display
   (`ChromeState`, `PaneState`). `Ui` holds the rows with the rest of what
   the user controls (the pane, the divider's split, the pane's notice, the
   downloads list) and computes the layout and that state from it.
   **The downloads list** (`DownloadList`) is this run's downloads, as the
   engine reports them, kept in memory only (D104).
6. **The user's navigation** is marked on each content view
   (`ViewNavigator`), so that main saves the navigator when a navigation the
   user started commits (D58).
7. **The file** is `navigator.toml`, which the rows are saved in and read
   back from (`to_toml`, `from_toml`), and which `NavigatorFile` reads at
   launch, sets aside when damaged, and writes when the rows change.
8. **Trust** is the set of sites the user has trusted (D106), by origin,
   which the bar's shield shows and toggles for the focused page, kept in
   `trust.toml` beside the navigator's file (`Trust`, `TrustFile`, D111),
   and the hold on a click just after the address changed (`TrustHold`,
   D130).
9. **The clock** is the one place the browser reads the time (`Clock`,
   `Moment`; D138).

The sections below follow that order.

## The navigator

The navigator is the list in the menu pane: rows, in the user's order, each
holding one or two pages, a page being a web page or a terminal (D37). This
section is that list as data, together with the rules for which row is
selected, which half of it has the focus, and how the user rearranges it.
It holds no views.

The rules it implements:

- **Rows.** A row holds one or two pages, never more. Its left page is
  always there; its right page is optional, so a row can't be empty either.
  Left in the row is left on screen (D37).
- **Selection.** At most one row is selected and shown. A new navigator, and
  one loaded from the file, has none selected: the empty view (D54).
- **Focus.** The focus is the left or right half of the selected row, the
  half clicked last. A single-page row counts as both sides, and its focus
  is Left. Selecting another row puts the focus on its left; pairing a page
  into the selected row puts it on the dropped page. The focus is runtime
  state only and is never saved (D38).
- **New.** New makes a launcher in a new row at the end, selects it, and
  focuses it (D118). The launcher is a page with no address yet; from it
  the user makes the row a terminal, or types an address in the bar, which
  makes it that web page. Either keeps the page's id.
- **A typed URL.** With a row selected, a typed URL navigates the focused
  page, even a terminal, which then becomes a web page (D42). With none
  selected, it makes a new page row at the end, selected and focused.
- **Rearranging.** A row can be moved to another place in the list. A page
  can be paired into a single-page row on either side, leaving its old row;
  a pair can be unpaired into two rows, left first (D40). Pairing works only
  within a folder until folders are managed (G15).
- **Closing.** Closing removes a page. A row left empty disappears, and if it
  was the selected row nothing is selected afterwards (D41, D54).
- **Ids.** Every page and every row has an id unique among the current rows.
  A new id never repeats one already present.
- **Titles and URLs** come from web pages, so they are bounded before they
  are kept.

An operation given an id it doesn't know changes nothing and reports false.

### Pages and rows

Pages and rows are saved in the file as they are, so they derive serde's
traits.

```rust
use serde::{Deserialize, Serialize};
```

A page is a web page or a terminal. In the file, the kind is written in lower
case.

The launcher New opens (D118) is not a kind of its own: it is a web page
with no address yet, which is how the file has always held a page that was
never given one (`kind = "page"`, `url = ""`). So the file's format is
unchanged, and a launcher saved before the user chose stays a launcher when
read again. Main shows our own view for it, not a web page (`main.md`,
"The launcher").

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Page,
    Terminal,
}
```

The two halves of a row, which the focus and pairing name. The pane names a
side in lower case (`PaneMessage::Pair`, under the messages below).

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Side {
    Left,
    Right,
}
```

A page has an id, a title, a URL and its kind. Every field is required in
the file, and a key the format doesn't define makes the file damaged
(`deny_unknown_fields`).

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Page {
    pub id: String,
    pub title: String,
    pub url: String,
    pub kind: Kind,
}
```

`is_launcher` says whether a page is the launcher: a web page with no
address. A page that has an address never loses it (`set_url`, under
"Titles and URLs"), so a page that has shown anything is never taken for
the launcher.

```rust
impl Page {
    pub fn is_launcher(&self) -> bool {
        self.kind == Kind::Page && self.url.is_empty()
    }
}
```

A row has an id, its folder (a folder's name, or empty for the top level),
and one or two pages. The left page is a field, not an option, which is what
makes an empty row impossible; the right page is the only field the file
may leave out.

```rust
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
own first. The searches that read a page by id (`page`, `row_of`) and the
id count in `from_rows` go through them, so those can't forget the right
half.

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

### The navigator itself

The navigator holds the rows, the selected row's id with the side that has
the focus, and where new ids come from (`Ids`). The selection and the
focus are one `Option`, so with nothing selected there is no focus to go
stale. The fields are private, so every change goes
through the operations below and their rules.

```rust
#[derive(Debug)]
pub struct Navigator {
    rows: Vec<Row>,
    selected: Option<(String, Side)>,
    next: Ids,
}
```

`Ids` holds the number the next new id will use. Main shares it (`ids`):
a page that opens a new page by script needs the new page's id at once,
before main can be asked (`wrapper/mod.md`, D126), and taking it from the
same counter keeps every id new, and taken only when it is used.

```rust
#[derive(Debug, Clone)]
pub struct Ids(std::rc::Rc<std::cell::Cell<u64>>);
```

```rust
impl Ids {
    pub fn take(&self) -> String {
        let n = self.0.get();
        self.0.set(n + 1);
        format!("e{n}")
    }
}
```

A navigator is made empty, or from rows (as the file is read), with nothing
selected either way. `next` starts above the highest number among the ids of
the form `valid_id` accepts, so no new id repeats a present one; ids of
other forms can't collide with it.

```rust
impl Navigator {
    // Not `Default`: nothing uses one, and a derived one would start ids at 0.
    #[allow(clippy::new_without_default)]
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
        Navigator { rows, selected: None, next: Ids(std::rc::Rc::new(std::cell::Cell::new(next))) }
    }
}
```

What is shown: the rows in order, the selected row, the focused page, a
page by id, and `shown`, the ids of the pages on screen: the selected row's,
left first, none, one or two. Arranging, routing a click to a side and
dragging the divider all go by `shown`, so they agree on what the user sees.

```rust
impl Navigator {
    pub fn rows(&self) -> &[Row] {
        &self.rows
    }

    pub fn selected(&self) -> Option<&str> {
        self.selected.as_ref().map(|(row, _)| row.as_str())
    }

    pub fn focused_page(&self) -> Option<&Page> {
        let (i, side) = self.focus_at()?;
        let r = &self.rows[i];
        Some(half(side, &r.left, r.right.as_ref()))
    }

    pub fn page(&self, id: &str) -> Option<&Page> {
        self.rows.iter().flat_map(Row::pages).find(|p| p.id == id)
    }

    pub fn shown(&self) -> Vec<String> {
        let row = self.selected().and_then(|s| self.index(s));
        row.map_or(Vec::new(), |i| self.rows[i].pages().map(|p| p.id.clone()).collect())
    }
}
```

### Selecting and clicking

`select` shows a row, with the focus on its left, and says whether the row
exists. `click` moves the focus to the half clicked; `refocus` then puts a
single row's focus back on Left, so a click on the right of a single row
leaves nothing behind to decide the focus later.

```rust
impl Navigator {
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
}
```

### New, the launcher's choice, and a typed URL

New adds a launcher row (D118). A typed URL with a row selected replaces the
focused page with a web page of that URL, keeping its id so its view and its
place stay, and with an empty title until the engine reports one; `half`
picks the page, as in `focused_page`. Typed over the launcher, that makes the
launcher's row the page typed. With nothing selected it adds a page
row. Both add a single row the same way (`push`): at the end, at the top
level, selected and focused, and return its page's id. `typed` returns the id of
the page the URL went to, so main knows which view to load it in. The page's id is
taken first, then the row's.

`choose_terminal` is the launcher's Terminal button: it makes the launcher
`id` a terminal, keeping its id and its place. Only the launcher can be
chosen from; any other page, a web page that has an address or a terminal,
is left as it is and the call reports false, so nothing turns a page into a
terminal (D118).

```rust
impl Navigator {
    pub fn new_launcher(&mut self) -> String {
        self.push(Kind::Page, "")
    }

    pub fn choose_terminal(&mut self, id: &str) -> bool {
        match self.page_mut(id) {
            Some(p) if p.is_launcher() => {
                *p = Page { id: p.id.clone(), title: String::new(), url: String::new(), kind: Kind::Terminal };
                true
            }
            _ => false,
        }
    }

    pub fn typed(&mut self, url: &str) -> String {
        let Some((i, side)) = self.focus_at() else { return self.push(Kind::Page, url) };
        let r = &mut self.rows[i];
        let p = half(side, &mut r.left, r.right.as_mut());
        *p = Page { id: p.id.clone(), title: String::new(), url: url.to_string(), kind: Kind::Page };
        p.id.clone()
    }

    fn push(&mut self, kind: Kind, url: &str) -> String {
        let page = self.new_id();
        let id = self.new_id();
        let left = Page { id: page.clone(), title: String::new(), url: url.to_string(), kind };
        self.rows.push(Row { id: id.clone(), folder: String::new(), left, right: None });
        self.selected = Some((id, Side::Left));
        page
    }
}
```

### New pages from a page

A new page a page opens (D126) goes in a new single row right after the
row of the page that opened it, its opener, in the same folder, and is
shown at once: selected and focused. A new page gets its view before main
knows where it goes, so its id is taken first, from `ids`, and given to
`open_after` later; the row's id is taken then. `open_after` returns
false, changing nothing, if the opener is gone.

```rust
impl Navigator {
    pub fn ids(&self) -> Ids {
        self.next.clone()
    }

    pub fn open_after(&mut self, opener: &str, page: String, url: &str) -> bool {
        let Some(i) = self.row_of(opener) else { return false };
        let id = self.new_id();
        let left = Page { id: page, title: String::new(), url: url.to_string(), kind: Kind::Page };
        let folder = self.rows[i].folder.clone();
        self.rows.insert(i + 1, Row { id: id.clone(), folder, left, right: None });
        self.selected = Some((id, Side::Left));
        true
    }
}
```

`dropped` opens what was dropped on the launcher `id` (D143): the first URL
in the launcher's place, keeping its id and its place, as `typed` does
over the launcher, and each of the others in a new single row of its own,
right after the launcher's row and in the order given, in the same folder.
The new rows take their ids as `push` does, page first. The selection
stays where it was, on the launcher's row if that was selected, so the
first URL is the one shown. Only the launcher takes a drop: any other page,
or no URL at all, is left as it is and the call reports false. Checking
the URLs is main's, as for a typed address.

```rust
impl Navigator {
    pub fn dropped(&mut self, id: &str, urls: &[String]) -> bool {
        let Some((first, rest)) = urls.split_first() else { return false };
        match self.page_mut(id) {
            Some(p) if p.is_launcher() => p.url = first.clone(),
            _ => return false,
        }
        let at = self.row_of(id).expect("the launcher's row exists");
        for (n, url) in rest.iter().enumerate() {
            let left = Page { id: self.new_id(), title: String::new(), url: url.clone(), kind: Kind::Page };
            let row = Row { id: self.new_id(), folder: self.rows[at].folder.clone(), left, right: None };
            self.rows.insert(at + 1 + n, row);
        }
        true
    }
}
```

### Rearranging and closing

`move_row` puts a row at place `to` in the list after the move, clamped to
the last place. The selection names the row by id, so it follows the row.

```rust
impl Navigator {
    pub fn move_row(&mut self, row: &str, to: usize) -> bool {
        let Some(i) = self.index(row) else { return false };
        let r = self.rows.remove(i);
        self.rows.insert(to.min(self.rows.len()), r);
        true
    }
}
```

Pairing drops a page into a single-page row, on the side given, and is
refused into a pair, into the page's own row, and across folders (G15). If
the target row is selected, or the page's old row was selected and
disappears, the selection is the target, focused on the dropped page. If
the old row was a selected pair, the selection stays on it, now a single
row. Removing the old row moves the target up by one if it came after.
Unpairing splits a pair into two rows in its place, left first. The left
page stays in the original row, which keeps its id, so a selected pair
stays selected; the right page goes into a new row, with a new id, in the
same folder.

```rust
impl Navigator {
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
}
```

Closing removes a page, and with it a row left empty; `refocus` then
leaves nothing selected if that row was the selected one. `take` takes a
page out of row `i`, for pairing and closing: from a pair, the page left
behind ends up on the left; from a single-page row, the row goes. It
returns the page and whether the row went; nothing else works that out.

```rust
impl Navigator {
    pub fn close(&mut self, page: &str) -> bool {
        let Some(i) = self.row_of(page) else { return false };
        self.take(i, page);
        self.refocus();
        true
    }

    fn take(&mut self, i: usize, page: &str) -> (Page, bool) {
        let row = &mut self.rows[i];
        match row.right.take() {
            Some(p) if p.id == page => (p, false),
            Some(p) => (std::mem::replace(&mut row.left, p), false),
            None => (self.rows.remove(i).left, true),
        }
    }
}
```

### The focus rule

After any change to the rows or the focus, `refocus` applies the focus rule
in one place: a selected row that has gone leaves nothing selected, and a
selected single row is focused on Left. So the selected row always exists,
which `focus_at` relies on, and Right is focused only in a pair.
`focus_at` gives the selected row's place in the list and the focused
side, for the operations that act on the focused page.

```rust
impl Navigator {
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

`half` picks a row's page on a side, for reading and for writing alike, so
both agree that a single row's only page is on either side.

```rust
fn half<T>(side: Side, left: T, right: Option<T>) -> T {
    match (side, right) {
        (Side::Right, Some(p)) => p,
        _ => left,
    }
}
```

### Ids

An id is `e` followed by 1 to 9 decimal digits, without a leading zero, so
no two spellings name the same number, and the number always fits a `u64`.
The file is refused with any other id, and the pane's messages use the same
check on the ids they carry.

```rust
pub fn valid_id(id: &str) -> bool {
    let digits = id.strip_prefix('e').unwrap_or("");
    (1..=9).contains(&digits.len()) && digits.chars().all(|c| c.is_ascii_digit()) && !digits.starts_with('0')
}
```

A new id is `e` and the next number, for rows and pages alike. An id is
valid only while its number has at most nine digits, so it is the highest
loaded id that decides how far new ids stay valid; a file whose highest id
leaves no room for a new row's two ids is refused when it is read
(`continues`, under the file below, B12). Every operation finds rows and
pages by id: a row's place by its id, the place of the row holding a page,
and whether a row is the selected one.

```rust
impl Navigator {
    fn new_id(&mut self) -> String {
        self.next.take()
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
}
```

### Titles and URLs

A page's title and URL come from the page, through its view, so both are
bounded before they are kept. A title is kept to 200 characters, counted as
characters so cutting never splits one.

```rust
pub const MAX_TITLE_CHARS: usize = 200;
```

A URL is kept to 8 KiB, counted in bytes. The same number bounds the text
the bar sends for a typed address (`parse`, under the messages below).

```rust
pub const MAX_URL: usize = 8 * 1024;
```

Both setters return whether anything changed, which main uses to know the
pane needs its state again. An unknown id is no change. A URL over the limit is
refused whole, not cut, and the page keeps its old one. So is an empty URL,
so that a page with an address never becomes the launcher (`is_launcher`). A title is trimmed
and cut before it is compared, so a long title that keeps arriving counts as
changed only once, and one that is empty after trimming is ignored. Both
find the page with an id, on either side of any row, with `page_mut`.

```rust
impl Navigator {
    pub fn set_url(&mut self, id: &str, url: &str) -> bool {
        match self.page_mut(id) {
            Some(p) if !url.is_empty() && url.len() <= MAX_URL && p.url != url => {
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

    fn page_mut(&mut self, id: &str) -> Option<&mut Page> {
        self.rows.iter_mut().flat_map(|r| std::iter::once(&mut r.left).chain(&mut r.right)).find(|p| p.id == id)
    }
}
```

## The address field

The address field in the navigation bar works in two directions, and this
section holds the text handling for both.

- **In, from typing.** When the user types an address and presses Enter,
  `normalize_input` turns the text into a URL to load, or says it isn't an
  address at all. Main then checks the URL with the request policy
  (`viewer::check`), as a navigation the user asked for, before loading it.
- **Out, for display.** The field shows the URL the engine reports for the
  shown page, never one a page supplies (D8), with the registrable domain
  emphasized and the rest de-emphasized (D35). `display` splits the URL into
  those three runs of text, which go to the bar in its state.

Both are plain functions on strings. The URL parser and its host type come
from the `url` crate.

```rust
use url::{Host, Url};
```

### Typed input

`normalize_input` turns what the user typed into a URL to load, or `None` if
it isn't an address. v1 has no search, so text that isn't an address is not
sent anywhere; it is simply not loaded.

This function only shapes the text. It doesn't decide whether the URL may be
loaded: a scheme is kept as typed, and a URL with credentials is kept with
them, because the request policy (D9, D20) decides on those itself, and when
it refuses, the navigation bar tells the user why.

It reads as these steps. Surrounding whitespace is trimmed, and text that is
empty, or has whitespace inside it, is not an address. Text that starts
with a scheme is parsed as it is, and returned in the parser's standard
form. Text without one is parsed as if it followed `http://`, to read its
host the way the engine would; text that doesn't parse that way, has no
host, or doesn't look like an address, is not one. Then the scheme is
chosen: an address on the local machine or the local network (by
`viewer::is_local_network`) gets `http://`, as in other browsers, since
local apps, routers, printers and NAS boxes mostly serve plain HTTP and D9
allows it to them. Everything else, every public site, gets `https://`.

```rust
pub fn normalize_input(input: &str) -> Option<String> {
    let input = input.trim();
    if input.is_empty() || input.contains(char::is_whitespace) {
        return None;
    }
    if has_scheme(input) {
        return Url::parse(input).ok().map(|u| u.to_string());
    }
    let local = Url::parse(&format!("http://{input}")).ok()?;
    let host = local.host()?;
    if !looks_like_host(input, &host) {
        return None;
    }
    if crate::viewer::is_local_network(&host) {
        return Some(local.to_string());
    }
    Url::parse(&format!("https://{input}")).ok().map(|u| u.to_string())
}
```

A link dragged from one of the browser's web pages onto the launcher may
not be a `file:`, `data:` or `blob:` address (D147): a page mustn't steer
the user into opening their own files, or content it made, with a typed
address's standing. `page_may_hand` says whether a page may hand the launcher an
address (one `normalize_input` gave, so its scheme is in lower case).
Drops from outside the browser and typed addresses aren't asked.

```rust
pub fn page_may_hand(url: &str) -> bool {
    !["file:", "data:", "blob:"].iter().any(|s| url.starts_with(s))
}
```

The typed authority is the text up to the first `/`, `\`, `?` or `#`: the
part that can hold credentials and the host. An `@` after one of those is in
the path, query or fragment, and is part of the address, as in
`youtube.com/@channel`. A `\` counts as a `/`, because the URL parser and
the engine read it as one in a web address.

```rust
fn typed_authority(input: &str) -> &str {
    input.split(['/', '\\', '?', '#']).next().unwrap_or("")
}
```

Whether the text starts with a scheme. Text with a colon and an `@` may
start with a scheme (`mailto:a@b.c`) or with a username and password
(`user:pass@host`). Text without a colon has no scheme. Text with one is
read as starting with credentials, and so as having no scheme, when both of
these hold:

- its typed authority has an `@`; and
- the text before the first colon is not one of the schemes known to take
  an `@` after it (`AT_SCHEMES`), and the text after that colon doesn't
  start with `//`.

`user@example.com:8080` passes this test too, which is harmless: it has no
scheme either.

Otherwise, it has a scheme when the part before the first colon has the
form of one (a letter, then letters, digits, `+`, `-` or `.`) and what
follows the colon doesn't start with a digit. The digit test is what keeps
`localhost:3000` and `example.com:8443` a host and port rather than a
scheme.

```rust
fn has_scheme(input: &str) -> bool {
    const AT_SCHEMES: &[&str] = &["mailto", "sms", "tel", "xmpp", "data", "javascript", "about", "blob", "file"];
    let Some((s, rest)) = input.split_once(':') else { return false };
    let credentials_first = typed_authority(input).contains('@')
        && !rest.starts_with("//")
        && !AT_SCHEMES.contains(&s.to_ascii_lowercase().as_str());
    !credentials_first
        && s.chars().next().is_some_and(|c| c.is_ascii_alphabetic())
        && s.chars().all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c))
        && !rest.chars().next().is_some_and(|c| c.is_ascii_digit())
}
```

Whether text without a scheme looks like an address. The parsed host isn't
enough to judge, because the URL parser is generous: it reads `42`, `1.2.3`
and `2130706433` as IPv4 addresses. So the host is also cut out of the text
as typed (`typed_host`), and, without a trailing dot, split into labels. It
looks like an address when:

- it is a bracketed IPv6 address; or
- no label is empty or starts or ends with `-`, and
  - for an IPv4 host, it was typed as exactly four numbers;
  - for a name, it is a loopback name (by `viewer::is_loopback`), a single
    label typed with a port (an intranet name such as `nas:8080`), or it
    has more than one label and some letter in it.

So a single word such as `hello`, or an intranet name such as `router`, is
not an address when typed alone; it has to be typed with a port or a
scheme. An IPv6 host can only come from brackets, so the `Ipv6` arm, reached
only without them, is never true.

```rust
fn looks_like_host(input: &str, host: &Host<&str>) -> bool {
    let loopback = crate::viewer::is_loopback(host);
    let (typed_host, with_port) = typed_host(input);
    let labels: Vec<&str> = typed_host.trim_end_matches('.').split('.').collect();
    let well_formed = !labels.iter().any(|l| l.is_empty() || l.starts_with('-') || l.ends_with('-'));
    typed_host.starts_with('[')
        || (well_formed
            && match host {
                Host::Ipv4(_) => labels.len() == 4 && labels.iter().all(|l| l.chars().all(|c| c.is_ascii_digit())),
                Host::Ipv6(_) => false,
                Host::Domain(_) => {
                    loopback
                        || (labels.len() == 1 && with_port)
                        || (labels.len() > 1 && labels.iter().any(|l| l.chars().any(|c| c.is_ascii_alphabetic())))
                }
            })
}
```

The host as typed: the typed authority, after its last `@`, and without its
port, noting whether one was typed. (A bracketed IPv6 host is cut at its `]`
instead, since its colons are not a port.) The `@` is searched for only in
the authority, so in `a.example/@evil.example` the typed host is
`a.example`, and the text after the `@` is only a path. The URL parser,
given `http://` and the same text, ends the host at the same characters, a
`\` included, so the host checked here is the host the parsed URL has: in
`a.example\@evil.example` both are `a.example`.

```rust
fn typed_host(input: &str) -> (&str, bool) {
    let authority = typed_authority(input);
    let typed_host = authority.rsplit_once('@').map_or(authority, |(_, h)| h);
    if typed_host.starts_with('[') {
        (typed_host.split(']').next().unwrap_or(""), typed_host.contains("]:"))
    } else {
        (typed_host.split(':').next().unwrap_or(""), typed_host.contains(':'))
    }
}
```

### Display

A URL for display is three runs of text: `domain` is emphasized, `before`
and `after` are de-emphasized. Joined, they are exactly the URL, character
for character. That is the invariant everything below protects: the field
must show the engine's URL as it is, so splitting it may only add emphasis,
never change, drop or reorder text.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Display {
    pub before: String,
    pub domain: String,
    pub after: String,
}
```

`display` emphasizes the registrable domain, as Chrome does (D35): in
`https://mail.example.com/inbox` it is `example.com`, and in
`https://www.bbc.co.uk/` it is `bbc.co.uk`. The registrable domain is the
part of the host that someone registered, and so shows who controls the
page. A lookalike host such as `paypal.com.login.evil.example` puts a
familiar name in front of it, and emphasis on `evil.example` shows what it
hides.

The emphasis has to land on the URL's own text, so `display` parses the URL
to learn the host, finds where the host is in the text (`host_in_text`),
and chooses the part of it to emphasize (`emphasized`). The three runs are
then cut from the original text, so letter case is shown as the engine
reported it.

Whenever this can't be done, the whole URL is shown de-emphasized, with an
empty domain: when it doesn't parse, when it has no host (`about:blank`,
`data:`), and when the host can't be found in the text. De-emphasizing
everything is the safe failure: it emphasizes nothing that might be wrong.

```rust
pub fn display(url: &str) -> Display {
    let whole = || Display { before: url.to_string(), domain: String::new(), after: String::new() };
    let Ok(parsed) = Url::parse(url) else { return whole() };
    let Some(host) = parsed.host_str() else { return whole() };
    let Some(host_start) = host_in_text(url, host) else { return whole() };
    let (domain_start, domain_end) = emphasized(&parsed, host, host_start);
    Display {
        before: url[..domain_start].to_string(),
        domain: url[domain_start..domain_end].to_string(),
        after: url[domain_end..].to_string(),
    }
}
```

Where the parsed host starts in the URL's text: after `scheme://`, inside
the authority (up to the first `/`, `?` or `#`), and after the last `@`, so
that a name before an `@` (`https://bank.example@evil.example/`) is never
taken for the host. The search ignores ASCII letter case; lowercasing ASCII
doesn't change byte lengths, so a position found in the lowercased text is
valid in the original. It finds nothing when the URL has no `://`, or when
the parsed host isn't in the text as written, which can happen if the
parser rewrote it (for example a Unicode name into its ASCII form).

```rust
fn host_in_text(url: &str, host: &str) -> Option<usize> {
    let scheme_end = url.find("://")? + 3;
    let rest = &url[scheme_end..];
    let authority = &rest[..rest.find(['/', '?', '#']).unwrap_or(rest.len())];
    let after_at = authority.rfind('@').map_or(0, |i| i + 1);
    let found = authority[after_at..].to_ascii_lowercase().find(&host.to_ascii_lowercase())?;
    Some(scheme_end + after_at + found)
}
```

The emphasized part of the host, as the start and end of its text in the
URL. A trailing dot is part of the host's text but not of its domain, so it
is left out of the emphasis and falls into `after` (a host that is only a
dot keeps it). For a name, the emphasis is its registrable domain, from the
public suffix list of the `psl` crate; when there is none, as for
`localhost`, a single-label name or a bare public suffix, it is the whole
host. For an IP address it is the whole host, brackets included for IPv6. A
port is outside the host, so it is never emphasized. The registrable domain
is always the tail of the host, so it ends where the host ends and starts
its own length before that.

```rust
fn emphasized(parsed: &Url, host: &str, host_start: usize) -> (usize, usize) {
    let dot = usize::from(host.ends_with('.') && host.len() > 1);
    let bare = &host[..host.len() - dot];
    let domain = match parsed.host() {
        Some(Host::Domain(_)) => psl::domain_str(bare).unwrap_or(bare),
        _ => bare,
    };
    let end = host_start + bare.len();
    (end - domain.len(), end)
}
```

## The layout

The window holds several views: the navigation bar across the top, and
below it the menu pane and the selected row's pages, side by side. This
section decides the rectangle each of them gets. Main asks for an
arrangement whenever the window is resized, the pane opens or closes, or
the selection or its divider changes, and moves the views to match.

The layout is a pure function of its inputs. Nothing here touches a window
or a view, so the geometry is tested without starting one.

All coordinates are logical pixels, with the origin at the window's top
left. The views are placed in logical pixels too (`wrapper/mod.md` hands
them to wry as logical sizes), so the scale factor of a high-density screen
never enters here.

### Rectangles

A rectangle is a position and a size. Unsigned integers are enough: every
rectangle the layout gives lies inside the window; the wrapper's off-screen
position for hidden pages is worked out separately, so a `Rect` never needs
a negative coordinate, and a size can't be negative.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rect {
    pub x: u32,
    pub y: u32,
    pub width: u32,
    pub height: u32,
}
```

### Arranging the window

What the content area holds: no row, a single page, or a split of two. A
selected row shows one page full width, or two pages side by side with left
on the left (D37). With no row selected there are no content views, and the
empty view shows (D54). A split's `ratio` is the left page's share of the
width the two pages have between them (the area less the divider). It
starts at 0.5 (D39), and any value, even NaN, is accepted and clamped when
laid out.

```rust
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Content {
    None,
    Single,
    Split { ratio: f64 },
}
```

An arrangement is a rectangle for every view on screen:

- `bar`: the navigation bar, a trusted view.
- `pane`: the menu pane, or `None` when it is closed. A closed pane takes no
  space and leaves no edge or strip on screen (D14), so there is no
  rectangle to give it; main hides the pane's view instead.
- `area`: the whole content area, where the empty view shows when nothing
  is selected.
- `left`, `divider` and `right`: the views placed in the area, `left` alone
  for a single page, all three for a split, and none for no row. Pages not
  shown are not laid out here; main moves them off the window.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Arrangement {
    pub bar: Rect,
    pub pane: Option<Rect>,
    pub area: Rect,
    pub left: Option<Rect>,
    pub divider: Option<Rect>,
    pub right: Option<Rect>,
}
```

`arrange` is what main calls. The bar spans the full width at the top.
Everything below the bar is split between the pane, if open, and the
content area, which takes all that remains. So the views never overlap, and
together they cover the window exactly: the bar's height plus the area's
height is the window's height, and the pane's width plus the area's width
is the window's width. Then the views are placed in the area: a single page
fills it, and a split is divided by `split_area`.

A window smaller than the minimum is laid out as if it were the minimum. The
views then extend past the window's edge and are clipped, which is better
than the alternative: the subtractions below would otherwise underflow, and
the content view could be given a zero size. This relies on the minimum
being larger than the fixed sizes it is reduced by: `MIN_HEIGHT` must exceed
`BAR_HEIGHT`, and `MIN_WIDTH` must exceed `PANE_WIDTH` with room to spare
for a usable page (220 pixels at the minimum width).

```rust
pub fn arrange(window_width: u32, window_height: u32, pane_open: bool, content: Content) -> Arrangement {
    arrange_under(BAR_HEIGHT, window_width, window_height, pane_open, content)
}
```

While the downloads list is open, it shows in the bar's own view, under
the bar's buttons, so the bar's view is taller (`bar_height`) and
everything else starts below it, as `arrange_under` lays it out: the same
rules, with the bar `bar` pixels tall. It is never taller than half of what
is below the bar at the minimum height, so `MIN_HEIGHT` still exceeds it.

```rust
fn arrange_under(bar: u32, window_width: u32, window_height: u32, pane_open: bool, content: Content) -> Arrangement {
    let width = window_width.max(MIN_WIDTH);
    let height = window_height.max(MIN_HEIGHT);
    let below = height - bar;
    let pane_width = if pane_open { PANE_WIDTH } else { 0 };
    let area = Rect { x: pane_width, y: bar, width: width - pane_width, height: below };
    let (left, divider, right) = match content {
        Content::None => (None, None, None),
        Content::Single => (Some(area), None, None),
        Content::Split { ratio } => {
            let (left, divider, right) = split_area(area, ratio);
            (Some(left), Some(divider), Some(right))
        }
    };
    let pane = pane_open.then_some(Rect { x: 0, y: bar, width: PANE_WIDTH, height: below });
    let bar = Rect { x: 0, y: 0, width, height: bar };
    Arrangement { bar, pane, area, left, divider, right }
}
```

### The bar, the pane and the content area

The navigation bar runs across the top of the window at a fixed height. This
number must agree with the height the bar's own page gives itself (the `nav`
rule in `assets/chrome/index.html`, also 44px); if the two drift apart, the
bar's view either clips the bar or shows a strip of empty view below it.

```rust
pub const BAR_HEIGHT: u32 = 44;
```

The open downloads list adds up to `DOWNLOADS_HEIGHT` to the bar's view,
and never more than half the height below the bar, so a short window keeps
half of it for the pages. The bar's page fills whatever is below its
buttons with the list (`assets/chrome/index.html`), so the two can't
disagree.

```rust
pub const DOWNLOADS_HEIGHT: u32 = 240;

pub fn bar_height(window_height: u32, downloads_open: bool) -> u32 {
    let below = window_height.max(MIN_HEIGHT) - BAR_HEIGHT;
    BAR_HEIGHT + if downloads_open { DOWNLOADS_HEIGHT.min(below / 2) } else { 0 }
}
```

When open, the menu pane is a fixed-width column on the left, below the bar.
Its width is fixed: it doesn't grow with the window, so a wider window gives
all its extra width to the content.

```rust
pub const PANE_WIDTH: u32 = 260;
```

The layout is designed for windows no smaller than 480 by 320. Main gives
the window this as its minimum size, but a minimum size is only a request
to the window system (on X11 a hint a window manager may ignore), so
`arrange` lays out any smaller window as described above rather than rely
on it.

```rust
pub const MIN_WIDTH: u32 = 480;
pub const MIN_HEIGHT: u32 = 320;
```

### A split and its divider

Between the two pages of a split is the divider, a thin native strip that
the user drags (D39; spike T3).

```rust
pub const DIVIDER_WIDTH: u32 = 6;
```

Each page of a split keeps at least this width wherever the area has room
for two, so a drag can't squeeze a page to nothing.

```rust
pub const MIN_PAGE_WIDTH: u32 = 200;
```

`split_area` divides the area into the left page, the divider and the right
page. It rounds the left page's share to whole pixels and gives the right
page the rest, so the views tile the area with no pixel lost, and neither
page narrows as the window widens. The left page is clamped so both pages
keep `MIN_PAGE_WIDTH`; the float-to-integer cast saturates (NaN becomes 0,
infinities the ends), so every ratio lands somewhere in range. An area too
narrow for two minimum pages is split equally instead.

```rust
fn split_area(area: Rect, ratio: f64) -> (Rect, Rect, Rect) {
    let page = |x, width| Rect { x, width, ..area };
    let available = area.width - DIVIDER_WIDTH;
    let left = if available < 2 * MIN_PAGE_WIDTH {
        available / 2
    } else {
        ((ratio * available as f64).round() as u32).clamp(MIN_PAGE_WIDTH, available - MIN_PAGE_WIDTH)
    };
    let divider_x = area.x + left;
    (page(area.x, left), page(divider_x, DIVIDER_WIDTH), page(divider_x + DIVIDER_WIDTH, available - left))
}
```

`ratio_at` turns a drag into a ratio: given the pointer's x in window
coordinates, the ratio whose split centres the divider on it. The left page
would end half a divider left of x, and its share of the available width is
the ratio. That share is clamped to the range the minimum widths allow here,
from a minimum left page to a minimum right page, so the ratio kept is the
one on screen; an infinite or huge x gives an end of the range. An area too
narrow for two minimum pages has no range and is split equally whatever the
ratio, so it gets 0.5, as does a NaN x. The height and the content play no
part, so any are passed to `arrange`.

```rust
pub fn ratio_at(window_width: u32, pane_open: bool, x: f64) -> f64 {
    let area = arrange(window_width, 0, pane_open, Content::None).area;
    let available = area.width - DIVIDER_WIDTH;
    if available < 2 * MIN_PAGE_WIDTH || x.is_nan() {
        return 0.5;
    }
    let (available, min) = (available as f64, MIN_PAGE_WIDTH as f64);
    let left = x - area.x as f64 - DIVIDER_WIDTH as f64 / 2.0;
    (left / available).clamp(min / available, (available - min) / available)
}
```

## The messages from the trusted views

The browser's own interface is made of web views: the navigation bar, the
menu pane, the launcher (D118) and each terminal. These trusted views talk
to Rust by posting JSON strings. This section defines the messages the bar,
the pane and the launcher may send and how they are parsed, and the first step every view's parser
takes, the terminal's included (`viewer.md`); the state sent back to them
is the next section.

The rule it implements is D7: every message from a trusted view is parsed
into a closed set before Rust acts on it. A message is either one of the
variants listed here, with fields of the right types and within their
limits, or it is dropped. Anything unknown, malformed or oversized is
dropped silently; the parsers return `None` and the caller does nothing.

Content views, which show websites, have no message bridge at all, so
nothing here is reachable from a website. (That is checked by
`tests/no_bridge.rs`, not here.)

### The messages

Each view has its own enum, so a message one view may send is not accepted
from another: the bar can't send a pane message, and a terminal can't
navigate. All of them are read the same way. A message is a JSON object whose
`type` field names the variant in kebab case (`toggle-pane`, `new`), with
the variant's fields beside it. `deny_unknown_fields` drops a message with
any field the variant doesn't have. It covers only variants written with
braces, so a variant without fields is written `Back {}`, not `Back`:
a unit variant would accept `{"type":"back","extra":1}` and ignore the
extra field.

The navigation bar may say it has loaded and wants the current state
(`ready`), ask for back, forward, reload or stop, open or close the menu
pane (`toggle-pane`), ask to navigate to what the user typed
(`navigate`, with the typed text as `input`), or toggle whether the focused
page's site is trusted (`toggle-trust`, from the shield). What the user
typed is not yet a URL; turning it into one is `normalize_input`'s job.
`toggle-trust` names no site (D111): which origin it toggles is that of the
address the bar last confirmed it shows, so the bar can't be made to trust
a site the user isn't looking at. The bar confirms each state it has
applied (`shown`, with the state's number and nothing else), and a change
holds the shield from then (D130). It may also open or close the
downloads list (`toggle-downloads`), and cancel, pause or resume a
download by its id in the list (`cancel-download`, `pause-download`,
`resume-download`, D101; pausing is macOS's).

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum ChromeMessage {
    Ready {},
    Back {},
    Forward {},
    Reload {},
    Stop {},
    TogglePane {},
    Navigate { input: String },
    ToggleTrust {},
    Shown { seq: u64 },
    ToggleDownloads {},
    CancelDownload { id: String },
    PauseDownload { id: String },
    ResumeDownload { id: String },
}
```

The menu pane's messages are the navigator's operations: it may say it is
ready, `select` a row, ask for a `new` row (which opens the launcher, D118), `move` a row to a place,
`pair` a page into a row on a side, `unpair` a row, or `close` a page. Rows
and pages are named by id. Here an id is only checked for its form; whether
it names a row or a page is the navigator's to say.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum PaneMessage {
    Ready {},
    Select { row: String },
    New {},
    Move { row: String, to: usize },
    Pair { page: String, row: String, side: Side },
    Unpair { row: String },
    Close { page: String },
}
```

The launcher (D118) may say it has loaded (`ready`), or that the user chose
`terminal`, which makes its row a terminal. It names no page: main knows
which launcher sent the message from the view it came through, so the
launcher can't name another page to turn into a terminal.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum LauncherMessage {
    Ready {},
    Terminal {},
}
```

### Parsing

Every message has a size limit, checked before it is parsed, so a view can't
make Rust parse an arbitrarily large string. Messages from the navigation
bar and the menu pane are at most 16 KiB; a terminal's limits are the
viewer's.

```rust
pub const MAX_MESSAGE_BYTES: usize = 16 * 1024;
```

Each view has its own parser, which reads the message with `parse_within`
and then adds the checks its fields need. The bar's `navigate` is dropped
if its input is longer than a URL may be (`MAX_URL`, the longest URL a
page keeps), or is empty or only whitespace. A message naming a download
is dropped unless its id has the form the list gives ids (`download_id`).

```rust
pub fn parse(raw: &str) -> Option<ChromeMessage> {
    let message: ChromeMessage = parse_within(raw, MAX_MESSAGE_BYTES)?;
    match &message {
        ChromeMessage::Navigate { input } if input.len() > MAX_URL || input.trim().is_empty() => None,
        ChromeMessage::CancelDownload { id } | ChromeMessage::PauseDownload { id } | ChromeMessage::ResumeDownload { id }
            if download_id(id).is_none() =>
        {
            None
        }
        _ => Some(message),
    }
}
```

A pane message is dropped unless every id it carries has the form the
navigator gives ids (`valid_id`: `e` followed by a number), so it can't
carry a path or other text into Rust as an id.

```rust
pub fn parse_pane(raw: &str) -> Option<PaneMessage> {
    let message: PaneMessage = parse_within(raw, MAX_MESSAGE_BYTES)?;
    let ids: &[&String] = match &message {
        PaneMessage::Ready {} | PaneMessage::New {} => &[],
        PaneMessage::Select { row } | PaneMessage::Move { row, .. } | PaneMessage::Unpair { row } => &[row],
        PaneMessage::Pair { page, row, .. } => &[page, row],
        PaneMessage::Close { page } => &[page],
    };
    ids.iter().all(|id| valid_id(id)).then_some(message)
}
```

A launcher message carries no field, so reading it is all its check: within
the same 16 KiB as the bar's and the pane's, of its closed set, with no
field beside the type.

```rust
pub fn parse_launcher(raw: &str) -> Option<LauncherMessage> {
    parse_within(raw, MAX_MESSAGE_BYTES)
}
```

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
pub(crate) fn parse_within<T: serde::de::DeserializeOwned>(raw: &str, max: usize) -> Option<T> {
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

## The state sent to the views

Rust pushes state to the bar and the pane as JSON. They only display it;
nothing in it is a request. Since these types go out and never come in,
they are only `Serialize`.

The bar's state uses camelCase names (`canGoBack`), the names the bar's
page reads (`assets/chrome/index.html`).

- `url` is the URL the engine reports, in full. `display` is the same URL
  split for display, so the bar can set the domain apart from the rest
  (D35; the split is made by `display`). Its `before`, `domain` and `after`
  are sent as fields of the bar's state itself.
- `loading`, `can_go_back` and `can_go_forward` set the bar's buttons.
- `notice` is a short message, such as why a navigation was refused, or
  empty for none.
- `pane_open` is whether the menu pane is open.
- `terminal` is set when the focused page is a terminal, so there is no
  address to display.
- `empty_page` is set when the focused page is the launcher (D118), an
  empty new page, so the address field asks for an address.
- `nothing_shown` is set when no row is selected, the empty view (D54): the
  address field asks for an address, with a hint.
- `trusted` is whether the focused page's site is trusted (D106), which the
  shield at the left end of the address field shows (D131), or `null` when
  there is nothing to trust: only an `http` or `https` page has an origin
  (D111), so the empty view, a terminal and a page with no such address
  have none. The shield never hides (D121): with `null` it is greyed out
  and can't be clicked.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ChromeState {
    pub url: String,
    #[serde(flatten)]
    pub display: Display,
    pub loading: bool,
    pub can_go_back: bool,
    pub can_go_forward: bool,
    pub notice: String,
    pub pane_open: bool,
    pub terminal: bool,
    pub empty_page: bool,
    pub nothing_shown: bool,
    pub trusted: Option<bool>,
}
```

The pane is sent the navigator's rows, each as the pane displays it, and a
notice. The field names here are single words, so they need no renaming.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneState {
    pub rows: Vec<PaneRow>,
    pub notice: String,
}
```

A row has its id, its folder (empty for the top level), whether it is
selected, and its left page and right page (`null` for a single row).

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneRow {
    pub id: String,
    pub folder: String,
    pub selected: bool,
    pub left: PanePage,
    pub right: Option<PanePage>,
}
```

A page has its id, its title, a `detail` line (the page's host, "Local
file" for a `file:` page, "Empty" for any other page with no host, or
"Terminal" for a terminal), and whether it is running, which the pane
shows as a dot.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PanePage {
    pub id: String,
    pub title: String,
    pub detail: String,
    pub running: bool,
}
```

A refused navigation's reason (`viewer::Reason`) becomes the bar's notice
as a sentence for the user.

```rust
impl crate::viewer::Reason {
    pub fn notice(self) -> &'static str {
        use crate::viewer::Reason;
        match self {
            Reason::Unparseable => "Not a valid address",
            Reason::Credentials => "Refused: address contains a username or password",
            Reason::Script => "Refused: a typed address can't run a script",
            Reason::PlainHttp => "Refused: plain HTTP is only allowed on your local network",
        }
    }
}
```

## The UI's state

`Ui` is what the UI holds for main between events: the rows, whether the
pane is open, the pane's notice (a damaged navigator file, or a save that
failed), kept until the user acts in the pane, and what the layout and the
bar's state are computed with:

- `ratio`, the split a pair's divider was dragged to, and `split_of`, the
  pair that split belongs to: the selected row's id followed by its shown
  pages' ids, left first. The split is not part of the navigator, and is
  never saved (D39);
- `last_bar`, the last state sent to the bar, so an unchanged state isn't
  sent again;
- `downloads`, the downloads list (below), which main changes directly.

A `Ui` starts from the navigator as read, with the notice reading it left;
if there is one, the pane opens so that the user sees it. Main changes the
fields only through the methods below: `toggle_pane` opens or closes the
pane and says whether it is now open; `set_pane_notice` sets the pane's
notice, or drops it when given an empty one; and `forget_bar`
forgets the last state sent, when the bar's page has just loaded and has
to be sent its state whatever it is.

```rust
pub struct Ui {
    pub rows: Navigator,
    pub downloads: DownloadList,
    pane_open: bool,
    pane_notice: String,
    ratio: f64,
    split_of: Vec<String>,
    last_bar: Option<ChromeState>,
}

impl Ui {
    pub fn new(rows: Navigator, notice: String) -> Ui {
        Ui {
            rows,
            downloads: DownloadList::default(),
            pane_open: !notice.is_empty(),
            pane_notice: notice,
            ratio: 0.5,
            split_of: Vec::new(),
            last_bar: None,
        }
    }

    pub fn pane_open(&self) -> bool {
        self.pane_open
    }

    pub fn toggle_pane(&mut self) -> bool {
        self.pane_open = !self.pane_open;
        self.pane_open
    }

    pub fn set_pane_notice(&mut self, notice: String) {
        self.pane_notice = notice;
    }

    pub fn forget_bar(&mut self) {
        self.last_bar = None;
    }
}
```

`layout` is the arrangement (`arrange`) for a window of this size: the bar,
taller while the downloads list is open (`bar_height`),
the pane if open, and the selected row's page, full width, or its two pages
side by side at `ratio`, with the divider between them (D37, D39). The
split starts at 50/50, and goes back to it whenever what is shown changes:
the selected row, or its pages or their order. So selecting another row and
this one again resets it, as does a pair formed again in the same row, or a
restart.

Each motion of a drag of the divider (`drag_divider`) moves the split so
the divider is centred on the pointer, as far as both pages keep their
minimum width (`ratio_at`), and says whether the split moved, so that main
arranges the views again. Without a pair on screen nothing moves.

```rust
impl Ui {
    pub fn layout(&mut self, window_width: u32, window_height: u32) -> Arrangement {
        let shown = self.rows.shown();
        let split_of: Vec<String> = self.rows.selected().map(str::to_string).into_iter().chain(shown.iter().cloned()).collect();
        if split_of != self.split_of {
            self.ratio = 0.5;
            self.split_of = split_of;
        }
        let content = match shown.len() {
            0 => Content::None,
            1 => Content::Single,
            _ => Content::Split { ratio: self.ratio },
        };
        let bar = bar_height(window_height, self.downloads.is_open());
        arrange_under(bar, window_width, window_height, self.pane_open, content)
    }

    pub fn drag_divider(&mut self, window_width: u32, x: f64) -> bool {
        if self.rows.shown().len() != 2 {
            return false;
        }
        let ratio = ratio_at(window_width, self.pane_open, x);
        let moved = ratio != self.ratio;
        self.ratio = ratio;
        moved
    }
}
```

What main reads of the focused page's view for the bar: the address to
show (`ViewNavigator::shown`), whether it is loading, whether it was ever
asked for an address, whether back and forward are possible, and whether
the address's site is trusted (`None` when it has no origin to trust). With
no web page focused, it is the default: nothing, and nothing to trust.

```rust
#[derive(Default)]
pub struct BarPage {
    pub url: String,
    pub loading: bool,
    pub requested: bool,
    pub can_go_back: bool,
    pub can_go_forward: bool,
    pub trusted: Option<bool>,
}
```

`bar` and `pane` are the state the bar and the pane are sent. `bar` is the
bar's state, with a notice, or `None` when it is the same as the last one
sent and has no notice, so it isn't sent again. A notice is always sent, so
the same notice twice still shows. The address is split for display by
`display`. Two states are for when there is no address to show:

- `empty_page`: the focused page is an empty new page, the launcher
  (D118). It has no address, isn't loading, and was never asked for one.
  The bar then opens its address field, ready for typing, and main gives
  the bar the keyboard, so typing needs no click.
- `nothing_shown`: no row is selected, the empty view (D54). The bar then
  shows a hint instead of an address.

`pane` is the pane's state: every row, with its folder, whether it is
selected, and its pages; and the pane's notice. Each page has its title, a
detail line (the page's host; "Local file" for any `file:` page, whatever
its host, so that it doesn't read as a page with nothing loaded (D90);
"Empty" for any other page with no host; or "Terminal") and whether it
has a running view, which only main knows (`running`).

```rust
impl Ui {
    pub fn bar(&mut self, page: BarPage, notice: &str) -> Option<ChromeState> {
        let terminal = self.rows.focused_page().is_some_and(|p| p.kind == Kind::Terminal);
        let nothing_shown = self.rows.selected().is_none();
        let state = ChromeState {
            empty_page: !terminal && !nothing_shown && page.url.is_empty() && !page.loading && !page.requested,
            display: display(&page.url),
            url: page.url,
            loading: page.loading,
            can_go_back: page.can_go_back,
            can_go_forward: page.can_go_forward,
            notice: notice.to_string(),
            pane_open: self.pane_open,
            terminal,
            nothing_shown,
            trusted: page.trusted,
        };
        if notice.is_empty() && self.last_bar.as_ref() == Some(&state) {
            return None;
        }
        self.last_bar = Some(state.clone());
        Some(state)
    }

    pub fn pane(&self, running: impl Fn(&str) -> bool) -> PaneState {
        let page = |p: &Page| PanePage {
            id: p.id.clone(),
            title: p.title.clone(),
            detail: match p.kind {
                Kind::Terminal => "Terminal".to_string(),
                Kind::Page => match Url::parse(&p.url) {
                    Ok(u) if u.scheme() == "file" => "Local file".to_string(),
                    Ok(u) => u.host_str().map_or_else(|| "Empty".to_string(), str::to_string),
                    Err(_) => "Empty".to_string(),
                },
            },
            running: running(&p.id),
        };
        let rows = self
            .rows
            .rows()
            .iter()
            .map(|r| PaneRow {
                id: r.id.clone(),
                folder: r.folder.clone(),
                selected: Some(r.id.as_str()) == self.rows.selected(),
                left: page(&r.left),
                right: r.right.as_ref().map(page),
            })
            .collect();
        PaneState { rows, notice: self.pane_notice.clone() }
    }
}
```

## The downloads list

The downloads list is this run's downloads, newest first, each as the
engine last reported it: where it is saved, how much has arrived of how
much, and whether it is running, finished, failed or cancelled (D101,
D104). The engine decides all of that; the list only keeps what it was
told, and is shown on the bar (`assets/chrome/index.html`) behind a button
that never hides. It is kept in memory only, so quitting clears it, and
nothing of it is saved (D50: no history).

The wrapper reports each download by a number it gives it, unique in the
run, as `DownloadEvent`s:

- `Started`: the engine has begun a download;
- `Saving`: it decided the file the download is saved to;
- `Progress`: how many bytes have arrived, and of how many, if the server
  said;
- `State`: it was paused or runs again (macOS), or it ended: finished,
  failed or cancelled.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DownloadEvent {
    Started,
    Saving(std::path::PathBuf),
    Progress { received: u64, total: Option<u64> },
    State(DownloadState),
}
```

A download's state, as the bar shows it and the test log writes it:
`running`, `paused` (macOS only, D101), `finished`, `failed` or
`cancelled`. The last three are its end.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum DownloadState {
    Running,
    Paused,
    Finished,
    Failed,
    Cancelled,
}

impl DownloadState {
    pub fn ended(self) -> bool {
        matches!(self, DownloadState::Finished | DownloadState::Failed | DownloadState::Cancelled)
    }
}
```

An item of the list: its id (`d` and the wrapper's number), the file's
name as saved and its whole path (both `None` until the engine has
decided it), its state, the bytes received, and the bytes expected, `None`
when the server didn't say.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct DownloadItem {
    pub id: String,
    pub name: Option<String>,
    pub path: Option<String>,
    pub state: DownloadState,
    pub received: u64,
    pub total: Option<u64>,
}
```

What the bar is sent: whether the list is open, whether a download can be
cancelled here (`cancel`) and paused and resumed (`pause`), which the
platform says, and the items, newest first.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct DownloadsState {
    pub open: bool,
    pub cancel: bool,
    pub pause: bool,
    pub items: Vec<DownloadItem>,
}
```

The list itself: whether it is open, and its items, newest first.

```rust
#[derive(Debug, Default)]
pub struct DownloadList {
    open: bool,
    items: Vec<DownloadItem>,
}
```

`apply` takes one of the wrapper's events for download `n`, and says
whether the list changed, so main tells the bar only then. A started
download goes first in the list. Any other event for a download the list
doesn't hold changes nothing, and so does any event after a download's end:
an ended download stays as it ended. A path names the item by its last
part, as the file's name; a path without one (never given by the engine)
keeps the name unset.

```rust
impl DownloadList {
    pub fn apply(&mut self, n: u64, event: DownloadEvent) -> bool {
        let id = format!("d{n}");
        if event == DownloadEvent::Started {
            if self.items.iter().any(|i| i.id == id) {
                return false;
            }
            let item = DownloadItem { id, name: None, path: None, state: DownloadState::Running, received: 0, total: None };
            self.items.insert(0, item);
            return true;
        }
        let Some(item) = self.items.iter_mut().find(|i| i.id == id && !i.state.ended()) else { return false };
        let before = item.clone();
        match event {
            DownloadEvent::Started => {}
            DownloadEvent::Saving(path) => {
                item.name = path.file_name().map(|n| n.to_string_lossy().into_owned());
                item.path = Some(path.to_string_lossy().into_owned());
            }
            DownloadEvent::Progress { received, total } => {
                item.received = received;
                item.total = total;
            }
            DownloadEvent::State(state) => item.state = state,
        }
        *item != before
    }
}
```

The list opens and closes with the bar's button (`toggle`, which says
whether it is now open). `state` is what the bar is sent, with whether the
platform can cancel a download, and pause and resume one.

```rust
impl DownloadList {
    pub fn is_open(&self) -> bool {
        self.open
    }

    pub fn toggle(&mut self) -> bool {
        self.open = !self.open;
        self.open
    }

    pub fn state(&self, cancel: bool, pause: bool) -> DownloadsState {
        DownloadsState { open: self.open, cancel, pause, items: self.items.clone() }
    }
}
```

A download's id in a message from the bar is `d` followed by 1 to 19
decimal digits, without a leading zero, the form `apply` gives ids;
`download_id` gives its number, or `None` for any other text, so a message
can't name anything else.

```rust
pub fn download_id(id: &str) -> Option<u64> {
    let digits = id.strip_prefix('d')?;
    let valid = (1..=19).contains(&digits.len()) && digits.bytes().all(|c| c.is_ascii_digit()) && !digits.starts_with('0');
    valid.then(|| digits.parse().ok()).flatten()
}
```

A download's file name is plain when it names one file directly in its
folder: not empty, not `.` or `..`, and with no path separator or NUL in
it. The wrapper holds every download's final name to this (D123), since a
path whose last part isn't plain can still read, part by part, as if it
were in the folder (`x/.`, `x/`).

```rust
pub fn plain_file_name(name: &std::ffi::OsStr) -> bool {
    let bytes = name.as_encoded_bytes();
    !bytes.is_empty()
        && name != "."
        && name != ".."
        && !bytes.contains(&0)
        && !name.to_string_lossy().chars().any(std::path::is_separator)
}
```

## The user's navigation

Each content view has a `ViewNavigator` (not to be confused with the rows the
user sees, `Navigator`), shared by main and the view's engine callbacks in
the wrapper (`wrapper/mod.md`). It judges nothing of the policy's: every
navigation is checked by `viewer::check` alone, the same whoever started
it, except that a typed `javascript:` URL is refused (D20), and except a
dropped address's (below). It keeps
three things the browser needs to know about a view:

- **The committed page**: the document actually showing. The address field
  shows it (D8), so a URL still loading, or one that was refused, is never
  shown as if it were the page (`shown`, below). It is updated from inside
  the engine's commit callback.
- **The mark of a navigation the user started**: an address typed, back,
  forward or reload, or a saved page selected. When the next load commits,
  the mark says the commit is most likely the user's, and main saves the
  rows' navigator then (D58). The first commit of a view is always taken as
  the user's: nothing has loaded yet, so nothing but the user can have
  started it.

The mark isn't ended by time (D57), since no clock says how long the engine
takes. It ends at the next commit, when the user stops the load, and, on
Linux, when the engine reports that the main frame's load failed. macOS
reports no failure, so there a load that fails leaves the mark until the
next commit. Either way a mark left over only makes the next commit save the
navigator, as the user's action would have; a page's own commit with no mark
waits for the next save.

- **The address last dropped on the page** (D97, D144). A drop on a web
  page works only on an element that takes it. WebKit itself navigates the
  page to a link or file dropped anywhere else, and no engine marks that
  navigation as a drop's. So the platform's drop handling marks the
  address it sees dropped (`dropped`), and a navigation of the view to
  exactly that address, and to no other, is refused, once
  (`refuses_drop`). Other navigations leave the mark: the engine doesn't
  say which frame a navigation is for, so an iframe's navigation, which
  may come between the drop and the engine's load of what was dropped,
  must neither use it up nor be judged by it unless it is to that very
  address. The mark ends at that refusal, when the user starts a
  navigation (`user_started`), or when the user gives the view any input,
  a mouse button or a key (`pressed`), so a page that took the drop can
  still be sent to that address by the user's click or keys.

```rust
#[derive(Default)]
pub struct ViewNavigator {
    committed: Option<String>,
    user: bool,
    dropped: Option<String>,
}
```

When a load commits, its URL is the page showing, and the mark is used up.
`commit` returns whether the commit is taken as the user's: the mark was
set, or this is the view's first commit. A page's own navigation that
commits while the user's is still pending is reported as the user's too;
the caller only saves the navigator for it, which is harmless.
`user_started` sets the mark, and `cancel` clears it, for a stopped or
failed load. `committed` gives the page showing, if any.

```rust
impl ViewNavigator {
    pub fn commit(&mut self, url: &str) -> bool {
        let first = self.committed.is_none();
        self.committed = Some(url.to_string());
        std::mem::take(&mut self.user) || first
    }

    pub fn user_started(&mut self) {
        self.user = true;
        self.dropped = None;
    }

    pub fn cancel(&mut self) {
        self.user = false;
    }

    pub fn committed(&self) -> Option<&str> {
        self.committed.as_deref()
    }
}
```

`dropped` marks the address of a drop on the page, `pressed` ends the
mark, and `refuses_drop` is asked of every navigation the view makes: it
says whether the navigation is to the marked address, and if so uses the
mark up.
Both addresses are compared in the URL parser's standard form, the form
the engine reports, so the same address written two ways is still the
same; text that doesn't parse is compared as it is.

```rust
impl ViewNavigator {
    pub fn dropped(&mut self, url: &str) {
        self.dropped = Some(standard(url));
    }

    pub fn pressed(&mut self) {
        self.dropped = None;
    }

    pub fn refuses_drop(&mut self, url: &str) -> bool {
        let refused = self.dropped.as_deref().is_some_and(|d| d == standard(url));
        if refused {
            self.dropped = None;
        }
        refused
    }
}

fn standard(url: &str) -> String {
    Url::parse(url).map_or_else(|_| url.to_string(), String::from)
}
```

`shown` is the address the bar shows for the page, given the engine's
current URL and whether the engine says a load is under way: the committed
page, or the engine's URL when that has the same origin as the committed
one, which is a page changing its own address with `history.pushState`.
The engine's URL is not used while a load is under way, so a URL still
loading, or one that was refused, is never shown as if it were the page.
Before anything commits, the engine's URL is shown, except for
`about:blank`, which shows as an empty address.

```rust
impl ViewNavigator {
    pub fn shown(&self, engine: &str, loading: bool) -> String {
        let Some(c) = &self.committed else {
            return if engine == "about:blank" { String::new() } else { engine.to_string() };
        };
        let origin = |u: &str| Url::parse(u).ok().map(|u| u.origin());
        if !loading && origin(engine).is_some() && origin(engine) == origin(c) {
            engine.to_string()
        } else {
            c.clone()
        }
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
Each converted row gets a fresh id. Nothing writes version 1 any more.

A file that can't be used is `Damaged`, with what is wrong; `NavigatorFile`,
below, keeps it aside (D31).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Damaged(pub String);
```

The version written, and the only one besides version 1 that is read.

```rust
pub const FORMAT_VERSION: u32 = 2;
```

`to_toml` writes version 2, version first, and only the rows. The data is
only strings and an enum, so the `expect` treats a failure as a bug.

```rust
impl Navigator {
    pub fn to_toml(&self) -> String {
        toml::to_string(&File { version: FORMAT_VERSION, rows: self.rows.clone() }).expect("navigator serializes")
    }
}
```

`from_toml` reads the version first, ignoring the rest, to choose the
format, and refuses any version it doesn't know. A version-2 file has
every id checked, row or page. `from_rows` leaves nothing selected, and
`continues` checks last that the navigator can make new ids. A version-1
file has its page ids checked, and gives the converted rows their ids only
after `from_rows` has counted the page ids, so a row's new id is no
page's. `continues` checks the navigator last, so the converted rows' ids
count too.

```rust
impl Navigator {
    pub fn from_toml(text: &str) -> Result<Navigator, Damaged> {
        match toml::from_str::<Version>(text).map_err(damaged)?.version {
            1 => Navigator::from_version_1(text),
            FORMAT_VERSION => Navigator::from_version_2(text),
            v => Err(Damaged(format!("unknown format version {v}"))),
        }
    }

    fn from_version_2(text: &str) -> Result<Navigator, Damaged> {
        let file: File = toml::from_str(text).map_err(damaged)?;
        check_ids(file.rows.iter().flat_map(Row::ids))?;
        continues(Navigator::from_rows(file.rows))
    }

    fn from_version_1(text: &str) -> Result<Navigator, Damaged> {
        let file: Version1 = toml::from_str(text).map_err(damaged)?;
        let rows: Vec<Row> = file
            .entries
            .into_iter()
            .map(|e| {
                let left = Page { id: e.id, title: e.title, url: e.url, kind: e.kind };
                Row { id: String::new(), folder: e.folder, left, right: None }
            })
            .collect();
        check_ids(rows.iter().map(|r| &r.left.id))?;
        let mut n = Navigator::from_rows(rows);
        for i in 0..n.rows.len() {
            n.rows[i].id = n.new_id();
        }
        continues(n)
    }
}
```

### The formats

The version alone, read first to choose the format.

```rust
#[derive(Deserialize)]
struct Version {
    version: u32,
}
```

A version-2 file is the version and the rows, each written as a `[[row]]`
table; unknown top-level keys are refused.

```rust
#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct File {
    version: u32,
    #[serde(default, rename = "row")]
    rows: Vec<Row>,
}
```

A version-1 file is the version and its entries, each an `[[entry]]` table.
Unknown keys are refused here too. The version is already known when this
is read, so its field is not kept.

```rust
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Version1 {
    #[serde(rename = "version")]
    _version: u32,
    #[serde(default, rename = "entry")]
    entries: Vec<Entry>,
}
```

An entry has an id, a title, a URL, its kind and its folder; the URL and the
folder may be left out, and are then empty.

```rust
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

### Checks beyond the format

A TOML error becomes `Damaged` with the parser's message as the reason.

```rust
fn damaged(e: toml::de::Error) -> Damaged {
    Damaged(e.message().to_string())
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

The number of the last id `valid_id` accepts: nine digits.

```rust
const LAST_ID: u64 = 999_999_999;
```

A navigator must be able to go on from what it read: a new row takes two
ids, its page's and its own, and both must be ones `valid_id` accepts, or
the saved file would not read again (B12). `continues` refuses a navigator
whose next two ids would not both be valid: one holding `e999999998` or
`e999999999`, or a version-1 file whose converted rows take them. Such a
file is damaged, like any other the browser can't use (D31).

```rust
fn continues(n: Navigator) -> Result<Navigator, Damaged> {
    let next = n.next.0.get();
    if next + 1 > LAST_ID {
        return Err(Damaged(format!("id e{} leaves no room for new ids", next - 1)));
    }
    Ok(n)
}
```

### Reading and saving the file

`NavigatorFile` is the file on disk, in the data folder main names: a
`StoredFile` named `navigator.toml`, which holds what reading and saving a
file of the browser's own takes, the trust file's included (below). The
library has no test log, so what happened is returned, and main logs it.

```rust
use std::path::{Path, PathBuf};

pub struct NavigatorFile(StoredFile);
```

A `StoredFile` holds the folder, or `None` when saving is off for this run
(a damaged file that couldn't be moved aside, so it is never written over);
the file's name; what it holds, as the start of a sentence for a notice
("The navigator"); `saved`, the text as the file last held it, read at
launch or written since, so an unchanged file is never rewritten; and
whether a failed save has been reported yet.

```rust
struct StoredFile {
    dir: Option<PathBuf>,
    name: &'static str,
    what: &'static str,
    saved: Option<String>,
    failure_reported: bool,
}
```

A damaged file that was set aside: where it was kept, whether saving is
still on, and the notice for the pane.

```rust
pub struct SetAside {
    pub kept: PathBuf,
    pub saving: bool,
    pub notice: String,
}
```

`read` reads the navigator from `navigator.toml` (`from_toml`, which also
reads version 1). No file is an empty navigator, and nothing saved yet. A
file that can't be read, or can't be parsed, is damaged, and `set_aside`
keeps it aside, not lost (D31): it is renamed with a timestamp, the
navigator starts empty, and the pane says so. If it can't even be moved
aside, saving is off, so the file is never written over.

```rust
impl NavigatorFile {
    pub fn read(dir: &Path) -> (NavigatorFile, Navigator, Option<SetAside>) {
        let file = |saved, saving| {
            NavigatorFile(StoredFile::new(dir, saving, "navigator.toml", "The navigator", saved))
        };
        let why = match std::fs::read_to_string(dir.join("navigator.toml")).map(|text| Navigator::from_toml(&text)) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return (file(None, true), Navigator::new(), None),
            Err(e) => e.to_string(),
            Ok(Err(damaged)) => damaged.0,
            Ok(Ok(rows)) => return (file(Some(rows.to_toml()), true), rows, None),
        };
        let aside = set_aside(dir, "navigator.toml", &why, "Your saved navigator", "the navigator starts empty");
        (file(None, aside.saving), Navigator::new(), Some(aside))
    }
}
```

`StoredFile::new` is a file in `dir`, or with saving off, none, holding
`saved` as far as is known.

```rust
impl StoredFile {
    fn new(dir: &Path, saving: bool, name: &'static str, what: &'static str, saved: Option<String>) -> StoredFile {
        StoredFile { dir: saving.then(|| dir.to_path_buf()), name, what, saved, failure_reported: false }
    }
}
```

`set_aside` renames a damaged file `<name>.damaged-<stamp>`, and gives the
notice for it: that `what` couldn't be read and why, where it was kept,
and what the browser does instead (`instead`). When the rename fails,
saving goes off, and the notice says that it couldn't be moved aside
either.

```rust
fn set_aside(dir: &Path, name: &str, why: &str, what: &str, instead: &str) -> SetAside {
    let stamp = Clock::unix_nanos();
    let kept_name = format!("{name}.damaged-{stamp}");
    let kept = dir.join(&kept_name);
    let (notice, saving) = match std::fs::rename(dir.join(name), &kept) {
        Ok(()) => (format!("{what} couldn't be read ({why}). The file was kept as {kept_name}, and {instead}."), true),
        Err(e) => (
            format!(
                "{what} couldn't be read ({why}) or moved aside ({e}): \
                 {instead}, and changes won't be saved until the browser restarts."
            ),
            false,
        ),
    };
    SetAside { kept, saving, notice }
}
```

What a save did: nothing (saving is off, or the text is as the file holds
it), wrote the file, or failed. A failure carries the error and, the
first time in a run, the notice for the pane.

```rust
pub enum Saved {
    Unchanged,
    Written,
    Failed { error: std::io::Error, notice: Option<String> },
}
```

`save` writes the rows only when they changed (`StoredFile::save`).

```rust
impl NavigatorFile {
    pub fn save(&mut self, rows: &Navigator) -> Saved {
        self.0.save(rows.to_toml())
    }
}
```

`StoredFile::save` writes the text only when it changed: it is compared
with `saved`. A write that fails leaves the change unsaved in memory, and
the next save tries again.

```rust
impl StoredFile {
    fn save(&mut self, text: String) -> Saved {
        let Some(dir) = &self.dir else { return Saved::Unchanged };
        if self.saved.as_ref() == Some(&text) {
            return Saved::Unchanged;
        }
        match write_file(dir, self.name, &text) {
            Ok(()) => {
                self.saved = Some(text);
                Saved::Written
            }
            Err(error) => {
                let notice = (!self.failure_reported).then(|| format!("{} couldn't be saved ({error}).", self.what));
                self.failure_reported = true;
                Saved::Failed { error, notice }
            }
        }
    }
}
```

The file is written whole to a temporary file beside it, then renamed over
the old file (`replace_file`), so a crash leaves the old file or the new
one, never part of one. A temporary file left by a failed write is removed.
The temporary file is synced before the rename, so its contents are on the
disk before it is renamed into place. The folder is not synced, so this
says nothing about whether the rename itself survives a crash.

```rust
fn write_file(dir: &Path, name: &str, text: &str) -> std::io::Result<()> {
    let path = dir.join(name);
    let tmp = dir.join(format!("{name}.tmp-{}", std::process::id()));
    let written = replace_file(dir, &tmp, &path, text);
    if written.is_err() {
        let _ = std::fs::remove_file(&tmp);
    }
    written
}

fn replace_file(dir: &Path, tmp: &Path, path: &Path, text: &str) -> std::io::Result<()> {
    use std::io::Write as _;
    std::fs::create_dir_all(dir)?;
    let mut f = std::fs::File::create(tmp)?;
    f.write_all(text.as_bytes())?;
    f.sync_all()?;
    std::fs::rename(tmp, path)
}
```

## Trust

Every site is untrusted, level 3, until the user trusts it, which moves it
to level 2 (D106); our own interface is level 1, and nothing here can put
anything there. `Trust` is the set of sites the user has trusted, kept by
origin: the scheme, host and port, so trusting a page trusts every page of
its site, and nothing else, not the same host on another port or scheme,
not a subdomain. Local apps are no exception: each is trusted only when the
user toggles it, by name and by address being two origins. In M4, being
trusted changes nothing but the shield; what reads it (the blocking, D107)
asks `is_trusted`.

An origin is kept as the URL standard writes it
(`Origin::ascii_serialization`: lower case, the host in punycode, the
scheme's default port left out), so two spellings of one origin are one
key. A set keeps them sorted, so the file written depends only on which
origins are trusted, not the order they were toggled in, and an unchanged
trust is never rewritten.

```rust
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Trust {
    trusted: std::collections::BTreeSet<String>,
}
```

`origin_of` is the origin a page's URL is trusted by. Only `http` and
`https` URLs have one (D111); anything else (a local file, a blank or data
page, a script URL, text that isn't a URL) has none, and so no shield.

```rust
impl Trust {
    pub fn new() -> Trust {
        Trust::default()
    }

    pub fn origin_of(url: &str) -> Option<String> {
        let url = Url::parse(url).ok()?;
        matches!(url.scheme(), "http" | "https").then(|| url.origin().ascii_serialization())
    }
}
```

`is_trusted` says whether a URL's origin is trusted; a URL with none never
is. `toggle` moves the URL's origin from untrusted to trusted or back, and
returns its new state, or `None`, changing nothing, for a URL with no
origin.

```rust
impl Trust {
    pub fn is_trusted(&self, url: &str) -> bool {
        Trust::origin_of(url).is_some_and(|o| self.trusted.contains(&o))
    }

    pub fn toggle(&mut self, url: &str) -> Option<bool> {
        let origin = Trust::origin_of(url)?;
        if self.trusted.remove(&origin) {
            return Some(false);
        }
        self.trusted.insert(origin);
        Some(true)
    }
}
```

### A click just after a change can't trust

What you click must be what you saw (D130): a click that arrives just
after the address field changed, under a still pointer, was most likely on
its way before the change could be seen. So for `TRUST_HOLD_MS` after a
change the bar has applied, a click can't trust a site, and until the bar
confirms it has applied the change (in the same script turn, before the next paint), no click can. Untrusting is never held
back, since it only adds protection; main applies that. A page that keeps
changing its own address can only stop itself being trusted.

Only changes the user didn't make count (D140's spirit: what the user does
simply happens): a new address or view in the field, and a notice
appearing. The user's own editing of the field, and a notice the user's
own action hides (the shield's click included), are the user's, so the
bar doesn't report them and they hold nothing. The bar's stylesheet greys
the shield over the same 500 ms on the same changes, run by the engine.
Moments come from the browser's one clock (`Clock`, below), only to be
compared.

```rust
pub const TRUST_HOLD_MS: u64 = 500;
```

`TrustHold` numbers each state sent to the bar and keeps what the field
was last sent showing (`latest`), the latest change sent and not yet
confirmed (`pending`, with its number), what the bar last confirmed it
shows (`shown`), and when it confirmed that change. Main tells it:

- `sent`, of each state sent to the bar, which it numbers (1 and up). It
  is a change when what the field shows differs from the last state sent,
  or when it carries a notice, since the bar shows a notice afresh each
  time, the same one included.
- `shown`, of the bar's confirmation that it has applied the state of that
  number. The bar applies states in the order sent, so a confirmation is
  also of every state before it: a change waiting is settled by its own
  number or any later one, and an older one settles nothing. The hold
  runs from the confirmation. Numbers rather than counting confirmations,
  since a state sent before the bar's page is ready is never applied, and
  so never confirmed.
- `forget`, when the bar's page starts again (`ready`): it shows nothing
  until it confirms a state, and its first state is a change.

`may_trust` says whether a click arriving at `now` may trust: only with
something shown, no change waiting for the bar, and `TRUST_HOLD_MS` or
more since the last confirmed change (a moment before it counts as
none). `shown_url` is the address the bar last confirmed, the only one a
click may toggle: never one sent but not yet applied, nor the engine's live
address, which may be a commit or redirect queued behind the click. A
terminal, the empty view and an empty page have none.

```rust
#[derive(Default)]
pub struct TrustHold {
    last_seq: u64,
    latest: Option<Field>,
    pending: Option<(u64, Field)>,
    shown: Option<Field>,
    changed_at: Option<Moment>,
}

impl TrustHold {
    pub fn sent(&mut self, state: &ChromeState) -> u64 {
        self.last_seq += 1;
        let field = Field::of(state);
        if self.latest.as_ref() != Some(&field) || !state.notice.is_empty() {
            self.pending = Some((self.last_seq, field.clone()));
        }
        self.latest = Some(field);
        self.last_seq
    }

    pub fn shown(&mut self, seq: u64, now: Moment) {
        if self.pending.as_ref().is_some_and(|(waiting, _)| seq >= *waiting) {
            self.shown = self.pending.take().map(|(_, field)| field);
            self.changed_at = Some(now);
        }
    }

    pub fn forget(&mut self) {
        self.latest = None;
        self.pending = None;
        self.shown = None;
        self.changed_at = None;
    }

    pub fn may_trust(&self, now: Moment) -> bool {
        self.pending.is_none()
            && self.shown.is_some()
            && self.changed_at.is_some_and(|at| now.millis_since(at) >= TRUST_HOLD_MS)
    }

    pub fn shown_url(&self) -> Option<&str> {
        self.shown.as_ref().map(|f| f.url.as_str()).filter(|u| !u.is_empty())
    }
}
```

What the address field shows: the address, and whether the field shows a
terminal's hint, the empty view's or an empty page's. A notice is told by
`sent` itself, above. The rest of the bar's state (loading, back and
forward, the pane, the shield itself) is not the field. The bar's page
restarts the shield's fading on the same changes.

```rust
#[derive(Clone, PartialEq, Eq)]
struct Field {
    url: String,
    terminal: bool,
    nothing_shown: bool,
    empty_page: bool,
}

impl Field {
    fn of(s: &ChromeState) -> Field {
        Field { url: s.url.clone(), terminal: s.terminal, nothing_shown: s.nothing_shown, empty_page: s.empty_page }
    }
}
```

### The trust file

`trust.toml` is `version = 1`, then `trusted`, the list of origins, each
as `origin_of` writes it (D111). `trusted` may be left out, and is then
empty; any other key is refused.

```rust
#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct TrustToml {
    version: i64,
    #[serde(default)]
    trusted: Vec<String>,
}
```

The version written, and the only one read.

```rust
pub const TRUST_VERSION: i64 = 1;
```

`to_toml` writes the version and the origins, sorted. The data is a number
and strings, so the `expect` treats a failure as a bug.

```rust
impl Trust {
    pub fn to_toml(&self) -> String {
        let file = TrustToml { version: TRUST_VERSION, trusted: self.trusted.iter().cloned().collect() };
        toml::to_string(&file).expect("trust serializes")
    }
}
```

`from_toml` reads the file whole or not at all: text that isn't TOML of
that shape, another version, or an entry that isn't an origin
(`tidy_origin`) makes it `Damaged`, and `TrustFile` sets it aside (D31).
Entries written another way, or repeated, become one origin each.

```rust
impl Trust {
    pub fn from_toml(text: &str) -> Result<Trust, Damaged> {
        let file: TrustToml = toml::from_str(text).map_err(damaged)?;
        if file.version != TRUST_VERSION {
            return Err(Damaged(format!("unknown trust file version {}", file.version)));
        }
        let trusted = file.trusted.iter().map(|e| tidy_origin(e)).collect::<Result<_, _>>()?;
        Ok(Trust { trusted })
    }
}
```

`tidy_origin` reads an entry as an origin (D111). One written another way
(capitals, a trailing `/`, the scheme's default port, a Unicode host) is
clearly meant as that origin, so it is tidied quietly into the standard
form, which the next save writes. An entry that is more than an origin (a
path other than `/`, a query or fragment, even an empty one, a user name or
password), or not one at all (not `http` or `https`, not a URL), is not
guessed at: it is damage.

```rust
fn tidy_origin(entry: &str) -> Result<String, Damaged> {
    let not = |why: &str| Damaged(format!("{entry:?} in trusted isn't an origin ({why})"));
    let url = Url::parse(entry).map_err(|e| not(&e.to_string()))?;
    if !matches!(url.scheme(), "http" | "https") {
        return Err(not("not http or https"));
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Err(not("it has a user name or password"));
    }
    if url.path() != "/" || url.query().is_some() || url.fragment().is_some() {
        return Err(not("it has a path, query or fragment"));
    }
    Ok(url.origin().ascii_serialization())
}
```

### Reading and saving the trust file

`TrustFile` is `trust.toml` in the data folder, read and saved as the
navigator's file is (D31), as a `StoredFile` of its own.

```rust
pub struct TrustFile(StoredFile);
```

`read` reads the trust from `trust.toml`. No file trusts nothing, which is
the default, so nothing is written until the user trusts a site (D111):
the empty trust counts as saved. A file that reads is saved as its tidy
text, so reading an untidy file writes nothing, and the next change writes
it whole and tidy. A file that can't be read, or is damaged, is set aside
as the navigator's is, nothing is trusted, and the pane says so.

```rust
impl TrustFile {
    pub fn read(dir: &Path) -> (TrustFile, Trust, Option<SetAside>) {
        let file = |saved: &Trust, saving| {
            TrustFile(StoredFile::new(dir, saving, "trust.toml", "Your trusted sites", Some(saved.to_toml())))
        };
        let why = match std::fs::read_to_string(dir.join("trust.toml")).map(|text| Trust::from_toml(&text)) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return (file(&Trust::new(), true), Trust::new(), None),
            Err(e) => e.to_string(),
            Ok(Err(damaged)) => damaged.0,
            Ok(Ok(trust)) => return (file(&trust, true), trust, None),
        };
        let aside = set_aside(dir, "trust.toml", &why, "Your trusted sites", "no site is trusted");
        (file(&Trust::new(), aside.saving), Trust::new(), Some(aside))
    }

    pub fn save(&mut self, trust: &Trust) -> Saved {
        self.0.save(trust.to_toml())
    }
}
```

## The clock

The browser reads a clock only to know the time, never to wait on it
(D57, D138), and every read is here, in this one small item, so that a
wait can't be written with a clock read anywhere else
(`tests/no_timers.rs` checks it, and lists the few functions that call
these reads). A `Moment` is a reading of the steady clock, which never
jumps; two are compared with `millis_since`, which counts a later one as
none, and `plus_millis` makes a later one, for the tests and the clock
hook. `unix_nanos` and `unix_secs` are wall-clock stamps since the Unix
epoch (0 for a clock set before it), for file names and the test log.

In a test-hooks build the tests can stop the steady clock and move it by
hand (`Clock::step`, the `clock` step in main), so whether a click comes
within 500 ms of a change is decided by the test's steps, not by how long
it took: the first step stops it where it then is, each moves it on by its
milliseconds, and `now` then reads it.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Moment(std::time::Instant);
```

```rust
pub struct Clock;
```

```rust
impl Clock {
    pub fn now() -> Moment {
        #[cfg(feature = "test-hooks")]
        if let Some(stopped) = Clock::stopped().lock().ok().and_then(|c| *c) {
            return stopped;
        }
        Moment(std::time::Instant::now())
    }

    pub fn unix_nanos() -> u128 {
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos())
    }

    pub fn unix_secs() -> f64 {
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64())
    }

    #[cfg(feature = "test-hooks")]
    pub fn step(ms: u64) {
        if let Ok(mut c) = Clock::stopped().lock() {
            *c = Some(c.unwrap_or_else(|| Moment(std::time::Instant::now())).plus_millis(ms));
        }
    }

    #[cfg(feature = "test-hooks")]
    fn stopped() -> &'static std::sync::Mutex<Option<Moment>> {
        static STOPPED: std::sync::Mutex<Option<Moment>> = std::sync::Mutex::new(None);
        &STOPPED
    }
}
```

```rust
impl Moment {
    pub fn millis_since(self, earlier: Moment) -> u64 {
        u64::try_from(self.0.saturating_duration_since(earlier.0).as_millis()).unwrap_or(u64::MAX)
    }

    pub fn plus_millis(self, ms: u64) -> Moment {
        Moment(self.0 + std::time::Duration::from_millis(ms))
    }
}
```
